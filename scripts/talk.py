"""Headless caller for the Skill Librarian. Speaks questions into a LiveKit room and records the agent's answers.

No microphone and no speakers are used. Each question is turned into audio with the macOS `say`
command, published to the room as a microphone track, and the agent's reply is saved as a WAV.

Usage (with a LiveKit server and the agent worker already running):
    .venv/bin/python scripts/talk.py --room demo --out out/demo \\
        --turn "Which skill should I use to write a weekly report for a client?" \\
        --turn "My landing page isn't converting. What should I use?"
"""

import argparse
import array
import asyncio
import json
import math
import os
import subprocess
import sys
import time
import wave
from pathlib import Path

from dotenv import load_dotenv
from livekit import api, rtc

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env.local")

AGENT_NAME = "skill-librarian"
VOICE = os.getenv("CALLER_VOICE", "Samantha")
SAMPLE_RATE = 48_000
FRAME_MS = 10


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def text_to_wav(text: str, out: Path) -> Path:
    """macOS `say` to AIFF, then ffmpeg to 48 kHz mono 16-bit WAV."""
    aiff = out.with_suffix(".aiff")
    subprocess.run(["say", "-v", VOICE, "-o", str(aiff), text], check=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(aiff),
            "-ar",
            str(SAMPLE_RATE),
            "-ac",
            "1",
            "-sample_fmt",
            "s16",
            str(out),
        ],
        check=True,
    )
    aiff.unlink()
    return out


def is_agent(participant: rtc.RemoteParticipant) -> bool:
    """The worker joins with an identity like agent-<job id>, so match on kind and prefix."""
    return (
        participant.identity.startswith("agent-")
        or participant.kind == rtc.ParticipantKind.PARTICIPANT_KIND_AGENT
    )


def rms(frame: rtc.AudioFrame) -> float:
    samples = array.array("h", bytes(frame.data))
    if not samples:
        return 0.0
    return math.sqrt(sum(s * s for s in samples) / len(samples))


def write_wav(path: Path, frames: list[rtc.AudioFrame]) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        for f in frames:
            w.writeframes(bytes(f.data))


async def speak_file(path: Path, source: rtc.AudioSource) -> None:
    with wave.open(str(path), "rb") as w:
        chunk = w.readframes(SAMPLE_RATE * FRAME_MS // 1000)
        while chunk:
            await source.capture_frame(
                rtc.AudioFrame(chunk, SAMPLE_RATE, 1, len(chunk) // 2)
            )
            await asyncio.sleep(FRAME_MS / 1000)
            chunk = w.readframes(SAMPLE_RATE * FRAME_MS // 1000)


class Recorder:
    """Collects the agent's audio and reports when a reply has started and then gone quiet."""

    def __init__(self) -> None:
        self.queue: asyncio.Queue[rtc.AudioFrame] = asyncio.Queue()
        self.frames: list[rtc.AudioFrame] = []
        self.task: asyncio.Task | None = None

    def attach(self, track: rtc.Track) -> None:
        self.frames = []
        self.task = asyncio.create_task(
            self._read(rtc.AudioStream(track, sample_rate=SAMPLE_RATE, num_channels=1))
        )

    async def _read(self, stream: rtc.AudioStream) -> None:
        async for event in stream:
            self.queue.put_nowait(event.frame)

    async def drain(self) -> None:
        while not self.queue.empty():
            self.frames.append(self.queue.get_nowait())

    async def wait_for_reply(
        self,
        speech_rms: float = 250,
        first_speech_timeout: float = 20.0,
        silence_s: float = 3.0,
    ) -> bool:
        """Return True when a reply was heard. Waits for speech, then for `silence_s` of quiet after it."""
        started = time.monotonic()
        spoke_at: float | None = None
        last_loud: float | None = None
        while True:
            try:
                frame = await asyncio.wait_for(self.queue.get(), timeout=0.25)
            except asyncio.TimeoutError:
                frame = None
            now = time.monotonic()
            if frame is not None:
                self.frames.append(frame)
                if rms(frame) >= speech_rms:
                    last_loud = now
                    if spoke_at is None:
                        spoke_at = now
                        log("agent started speaking")
            if (
                spoke_at is not None
                and last_loud is not None
                and now - last_loud >= silence_s
            ):
                return True
            if spoke_at is None and now - started >= first_speech_timeout:
                log("no reply heard before the timeout")
                return False


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--room", default="demo-" + time.strftime("%H%M%S"))
    parser.add_argument(
        "--turn",
        action="append",
        required=True,
        help="question to speak. Repeat for each turn.",
    )
    parser.add_argument("--out", default="out/demo")
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    url = os.environ["LIVEKIT_URL"]
    token = (
        api.AccessToken(os.environ["LIVEKIT_API_KEY"], os.environ["LIVEKIT_API_SECRET"])
        .with_identity("caller")
        .with_name("Caller")
        .with_grants(
            api.VideoGrants(
                room=args.room,
                room_join=True,
                room_create=True,
                can_publish=True,
                can_subscribe=True,
            )
        )
        .to_jwt()
    )

    room = rtc.Room()
    recorder = Recorder()
    agent_joined = asyncio.Event()

    @room.on("track_subscribed")
    def on_track(track: rtc.Track, pub, participant: rtc.RemoteParticipant):
        if track.kind == rtc.TrackKind.KIND_AUDIO and is_agent(participant):
            log(f"subscribed to agent audio from {participant.identity}")
            recorder.attach(track)

    @room.on("participant_connected")
    def on_participant(participant: rtc.RemoteParticipant):
        log(f"participant connected: {participant.identity} kind={participant.kind}")
        if is_agent(participant):
            agent_joined.set()

    log(f"connecting to room {args.room}")
    await room.connect(url, token)
    log("asking the server to dispatch the agent")
    async with api.LiveKitAPI() as lkapi:
        dispatch = await lkapi.agent_dispatch.create_dispatch(
            api.CreateAgentDispatchRequest(agent_name=AGENT_NAME, room=args.room)
        )
        log(f"dispatch created: {dispatch.id}")
    try:
        await asyncio.wait_for(agent_joined.wait(), timeout=60)
    except asyncio.TimeoutError:
        log("agent never joined. Is the worker running? (python src/agent.py start)")
        await room.disconnect()
        return 2
    await asyncio.sleep(1.5)

    source = rtc.AudioSource(SAMPLE_RATE, 1, loop=asyncio.get_running_loop())
    track = rtc.LocalAudioTrack.create_audio_track("caller-voice", source)
    await room.local_participant.publish_track(
        track, rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
    )

    timeline = []
    log("waiting for the greeting")
    if await recorder.wait_for_reply():
        write_wav(out / "00-greeting.wav", recorder.frames)
        timeline.append(
            {
                "file": "00-greeting.wav",
                "question": None,
                "seconds": round(len(recorder.frames) * FRAME_MS / 1000, 1),
            }
        )

    for i, question in enumerate(args.turn, 1):
        await recorder.drain()
        recorder.frames = []
        q = text_to_wav(question, out / f"{i:02d}-question.wav")
        log(f"asking: {question}")
        await speak_file(q, source)
        if await recorder.wait_for_reply():
            write_wav(out / f"{i:02d}-answer.wav", recorder.frames)
            timeline.append(
                {
                    "file": f"{i:02d}-answer.wav",
                    "question": question,
                    "seconds": round(len(recorder.frames) * FRAME_MS / 1000, 1),
                }
            )
        else:
            timeline.append({"file": None, "question": question, "seconds": 0})

    (out / "timeline.json").write_text(
        json.dumps({"room": args.room, "voice": VOICE, "turns": timeline}, indent=2)
    )
    await room.disconnect()
    log(f"done. files in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
