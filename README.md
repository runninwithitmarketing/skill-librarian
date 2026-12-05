# Skill Librarian, a voice agent built on LiveKit Agents

Ask it out loud which skill to use for a task, and it searches a folder of `SKILL.md` files and recommends one, in a couple of spoken sentences. If nothing in the catalog fits, it says so instead of guessing.

It is a small, complete example of the two things a voice agent has to get right. The conversation loop runs on [LiveKit Agents](https://docs.livekit.io/agents/) with the OpenAI Realtime API for speech in, reasoning, and speech out. The grounding lives in two plain Python functions, a keyword search over the catalog and a reader for one skill's details, which the model calls as tools.

It is also a voice companion to [Hermes Skill Deck](https://github.com/runninwithitmarketing/hermes-skill-deck), a Mac app for searching the skills an AI assistant can use. Pointed at a real Hermes skills folder through `SKILLS_DIR`, the same code loaded 302 skills and found the right one for spoken requests such as "find jobs and tailor a resume" and "cut the dead air from a screen recording".

## A recorded conversation

The caller below is a synthesized voice, not a person. `scripts/talk.py` speaks the questions into the room and records the agent. This run is from December 4, 2026 on a local self-hosted LiveKit server. Listen in `demo/conversation.mp3`.

| | Speaker | Said | Reply came after |
|---|---|---|---|
| | Agent | Hi there, what task do you need a skill for? | |
| 1 | Caller | Which skill should I use to write a weekly report for one of my clients? | |
| | Agent | I'll quickly scan the catalog for the best fit for that reporting task. Use the weekly client report skill. It pulls channel numbers, writes a plain English summary, and flags changes worth explaining. | 3.1 s |
| 2 | Caller | My landing page is getting traffic but it isn't converting. What should I use? | |
| | Agent | Let me check the catalog to find the best match for that conversion problem. Use the landing page review skill. It checks headline match, form friction, proof, and the call to action, then lists fixes in priority order. | 2.6 s |
| 3 | Caller | What does that one actually do? | |
| | Agent | I'll pull up the details of that skill so I can explain it clearly. It reviews a landing page that isn't converting, checking the headline match to the ad, form friction, proof, and the call to action, then listing fixes in priority order. It also confirms inputs and audience, drafts the output in the requested format, and checks it against the source before sending. | 3.1 s |
| 4 | Caller | Is there a skill for filing my business taxes? | |
| | Agent | Let me check what the catalog covers for that kind of task. No skill covers filing business taxes yet. | 2.3 s |

The agent's worker log for the same session shows what happened behind each answer.

```
search_skills     query='weekly client report writing report weekly status report client update'  hits=[weekly-client-report]
search_skills     query='landing page traffic not converting conversion optimization landing page' hits=[landing-page-review]
get_skill_details name='landing-page-review' found=True
search_skills     query='business taxes filing tax return'                                   hits=[]
```

Every recommendation traces to a tool result. On turn 4 the search returned nothing, and the agent said so. The short "let me check" line is the model filling the pause while the tool runs. It is told not to, and it mostly does not in the text tests, but the realtime voice model still does in live speech.

## How it works

```
caller speech ──► LiveKit room ──► AgentSession ──► OpenAI Realtime model
                                       │                     │
                                       │                     ├─► search_skills(query)     ─► catalog.search()
                                       │                     └─► get_skill_details(name)  ─► catalog.skill_details()
                                       ▼
agent speech  ◄── LiveKit room ◄── Realtime audio out
```

- `src/agent.py` holds the `SkillLibrarian` agent, its instructions, and the two tools. The tools return at most three matches, each with the words that matched, so the model can explain why it picked one.
- `src/catalog.py` loads every `SKILL.md` under a folder, reads `name` and `description` from the front matter, and ranks by keyword overlap. Name matches count three times, description matches once, plurals are folded so "reports" finds "report", and a single shared word such as "business" is not a match. No embeddings and no extra API, which keeps each search under a millisecond.
- `sample-skills/` is a catalog of twelve example skills in the same front matter shape many agent frameworks use. Point `SKILLS_DIR` at any folder of skills to serve your own.
- `scripts/talk.py` is a headless caller. It needs no microphone or speakers. It turns each question into audio with the macOS `say` command, publishes it as a microphone track, records the agent's reply to a WAV, and waits for speech followed by three seconds of quiet before the next turn.
- `tests/` has two layers. `test_catalog.py` checks the loader and ranking with no network. `test_agent.py` runs the real agent in process against a text model and asserts the tool calls and the shape of the answer.

## Run it

You need Python 3.10 to 3.14, [uv](https://docs.astral.sh/uv/), the LiveKit server and CLI (`brew install livekit livekit-cli` on macOS), and an OpenAI API key.

```bash
cp .env.example .env.local          # add OPENAI_API_KEY, keep the dev server values
uv sync                             # creates .venv from uv.lock
uv run pytest                       # 14 tests. The agent tests need the key and cost under a cent.

# terminal 1, a self-hosted server in dev mode
livekit-server --dev --bind 127.0.0.1

# terminal 2, the worker
uv run python src/agent.py start

# terminal 3, a scripted conversation saved to out/demo
uv run python scripts/talk.py --room demo --out out/demo \
  --turn "Which skill should I use to write a weekly report for a client?" \
  --turn "Is there a skill for filing my business taxes?"
```

To talk to it yourself, open the room in any LiveKit client, for example `lk room join --room demo` after creating a dispatch, or use the [Agent Console](https://docs.livekit.io/testing/agent-console/) on LiveKit Cloud.

## What I checked, and what I did not

Checked on December 4, 2026 with livekit-agents 1.9.1, livekit-server 1.13.11, and the default OpenAI realtime model.

- 14 tests pass. Ten cover the catalog, including one for nested category folders. Four run the agent in process and assert that it calls `search_skills` before recommending, that it calls `get_skill_details` when asked what a skill does, that it says no skill covers taxes, and that answers stay under 70 words with no markdown. One covers the minimum score rule.
- One live four-turn voice conversation ran end to end on a local server, recorded above. First agent audio arrived 2.3 to 3.1 seconds after the caller finished each question.

Not checked.

- Interruptions while the agent is speaking, and barge-in behavior.
- Deployment to LiveKit Cloud, Agent Builder, or telephony.
- Noise and far-field microphones. The caller here is a clean synthesized voice with no noise cancellation enabled.
- Other languages, and catalogs larger than a few hundred skills.

## Design notes

- **Why keyword search and not vector search.** The catalog is small and the names are descriptive, so exact words are the strongest signal. The in-process tests show the model choosing good queries on its own. A larger catalog with vaguer names would want embeddings, and the tool boundary would stay the same.
- **Why a minimum score.** The first live run returned a search engine audit skill for a tax question because both mention "business", and the agent dutifully offered it. Dropping single-word overlaps fixed the behavior at the source, so the model never sees the weak match.
- **Why the tool returns matched words.** With the matched words in the result, the model can justify its pick in one clause instead of restating the whole description.

## How it was built

The first working version was built in one session on December 4, 2026 with AI coding agents (Hermes, running on GLM) doing the typing and the debugging under the repository owner's direction. The tests and the live run above are the check that it works, independent of how it was written.

## License

MIT
