"""Behavior tests for the Skill Librarian, run in process against a text chat model.

These check that the agent calls the search tool and stays inside the catalog.
They need OPENAI_API_KEY in .env.local and cost well under a cent per run.
The live voice session is covered by the end-to-end script in scripts/talk.py.
"""

import os
from pathlib import Path

import pytest
from dotenv import load_dotenv
from livekit.agents import AgentSession
from livekit.plugins import openai

from agent import SkillLibrarian

load_dotenv(Path(__file__).resolve().parent.parent / ".env.local")

pytestmark = pytest.mark.skipif(
    not os.getenv("OPENAI_API_KEY"), reason="OPENAI_API_KEY not set"
)


def _llm(model: str = "gpt-4.1-mini"):
    return openai.LLM(model=model)


def _final_text(result) -> str:
    texts = []
    for event in result.events:
        if event.type == "message" and event.item.role == "assistant":
            texts.append(
                "".join(
                    (c if isinstance(c, str) else getattr(c, "text", "") or "")
                    for c in event.item.content
                )
            )
    return " ".join(t for t in texts if t).strip()


def _tool_names(result) -> list[str]:
    return [e.item.name for e in result.events if e.type == "function_call"]


@pytest.mark.asyncio
async def test_searches_catalog_before_recommending():
    async with _llm() as llm, AgentSession(llm=llm) as session:
        await session.start(SkillLibrarian())
        result = await session.run(
            user_input="Which skill should I use to write a weekly report for one of my clients?"
        )
        assert _tool_names(result) == ["search_skills"], _tool_names(result)
        text = _final_text(result)
        assert "weekly client report" in text.lower(), text


@pytest.mark.asyncio
async def test_says_when_no_skill_covers_the_task():
    async with _llm() as llm, AgentSession(llm=llm) as session:
        await session.start(SkillLibrarian())
        result = await session.run(
            user_input="Which skill should I use to file my business taxes?"
        )
        assert "search_skills" in _tool_names(result), _tool_names(result)
        text = _final_text(result).lower()
        assert "tax" in text, text
        # It must not invent a catalog entry
        assert (
            "tax" not in " ".join(s.name for s in __import__("agent").CATALOG).lower()
        )
        assert any(
            phrase in text
            for phrase in (
                "no skill",
                "none of",
                "doesn't cover",
                "does not cover",
                "don't have",
                "do not have",
            )
        ), text


@pytest.mark.asyncio
async def test_reads_details_when_asked_what_a_skill_does():
    async with _llm() as llm, AgentSession(llm=llm) as session:
        await session.start(SkillLibrarian())
        result = await session.run(
            user_input="What does the ad copy testing skill actually do?"
        )
        assert "get_skill_details" in _tool_names(result), _tool_names(result)
        assert "ad" in _final_text(result).lower()


@pytest.mark.asyncio
async def test_answers_are_short_enough_for_voice():
    async with _llm() as llm, AgentSession(llm=llm) as session:
        await session.start(SkillLibrarian())
        result = await session.run(
            user_input="I need captions for a batch of Instagram posts. Which skill?"
        )
        text = _final_text(result)
        assert 0 < len(text.split()) <= 70, text
        assert not any(mark in text for mark in ("*", "#", "`", "- [")), text
