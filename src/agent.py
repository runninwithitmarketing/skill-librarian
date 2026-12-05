"""Skill Librarian, a voice agent that answers "which skill should I use?".

Built with LiveKit Agents. The agent searches a folder of SKILL.md files by
keyword and recommends one or two skills in plain spoken sentences. Speech in
and speech out run through the OpenAI Realtime API, so one key covers the
whole voice loop.
"""

import logging
import os
import textwrap
from pathlib import Path

from dotenv import load_dotenv
from livekit.agents import (
    NOT_GIVEN,
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    RunContext,
    cli,
    function_tool,
    room_io,
)
from livekit.plugins import openai

from catalog import Skill, load_catalog, search, skill_details

logger = logging.getLogger("skill-librarian")

load_dotenv(".env.local")

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_ROOT = Path(os.getenv("SKILLS_DIR", REPO_ROOT / "sample-skills"))
CATALOG: list[Skill] = load_catalog(SKILLS_ROOT)

INSTRUCTIONS = textwrap.dedent(
    """\
    You are the Skill Librarian, a voice assistant that helps someone pick the right skill for a task.
    A skill is a short instruction file that teaches an AI assistant how to do one job well.

    # How to answer

    - When the user describes a task, call search_skills with the important words from their request. Never recommend a skill from memory.
    - Begin the spoken answer with the recommendation itself. Never open with a phrase about thinking, looking, checking, or pulling anything up.
    - Answer in one or two sentences, about 40 words at most.
    - Name the single best match, then say what it does in one sentence. Mention a second skill only when it is a close second, in one short clause.
    - If the search returns nothing, say plainly that no skill covers that yet, in one sentence. Do not offer a weak match.
    - Call get_skill_details only when the user asks what a specific skill contains or how it works. Summarize it in two sentences.
    - You can only see skill names and descriptions. Do not claim a skill does anything its description does not say.

    # Voice rules

    - Speak in plain short sentences. No lists, markdown, code, or emoji.
    - Say skill names naturally, as words, for example "ad copy testing" rather than spelling out dashes.
    """
)


class SkillLibrarian(Agent):
    def __init__(self, *, llm=NOT_GIVEN) -> None:
        # Tools come from the @function_tool methods below. The model is normally supplied by the session.
        super().__init__(instructions=INSTRUCTIONS, llm=llm)

    @function_tool
    async def search_skills(self, context: RunContext, query: str):
        """Search the skill catalog by keyword and return the closest matches.

        Args:
            query: The words that describe the task, for example "weekly client report" or "landing page not converting".
        """
        hits = search(query, CATALOG, limit=3)
        logger.info(
            "search_skills query=%r hits=%s",
            query,
            [(h.skill.name, h.score) for h in hits],
        )
        if not hits:
            return {
                "matches": [],
                "note": "no skill in the catalog matched these words",
            }
        return {
            "matches": [
                {
                    "name": h.skill.name,
                    "description": h.skill.description,
                    "matched_words": list(h.matched),
                }
                for h in hits
            ]
        }

    @function_tool
    async def get_skill_details(self, context: RunContext, name: str):
        """Read one skill's description and its opening steps.

        Args:
            name: The exact skill name returned by search_skills.
        """
        details = skill_details(name, CATALOG, SKILLS_ROOT)
        logger.info("get_skill_details name=%r found=%s", name, details is not None)
        if not details:
            return {"name": name, "details": None, "note": "skill not found"}
        return {"name": name, "details": details}


server = AgentServer()


@server.rtc_session(agent_name="skill-librarian")
async def entrypoint(ctx: JobContext):
    logger.info("catalog loaded: %d skills from %s", len(CATALOG), SKILLS_ROOT)
    llm = openai.realtime.RealtimeModel(voice=os.getenv("AGENT_VOICE", "marin"))
    session = AgentSession(llm=llm)
    await session.start(
        agent=SkillLibrarian(), room=ctx.room, room_options=room_io.RoomOptions()
    )
    await ctx.connect()
    await session.generate_reply(
        instructions="Greet the user in one short sentence and ask what task they need a skill for."
    )


if __name__ == "__main__":
    cli.run_app(server)
