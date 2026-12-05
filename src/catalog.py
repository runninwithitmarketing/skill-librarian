"""Skill catalog loading and keyword search.

A skill is a folder with a SKILL.md file whose front matter carries `name` and
`description`. This is the same shape Hermes Agent and many agent frameworks
use, so the catalog can point at any folder of skills.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_NAME_IN_DESC = re.compile(r"[a-z0-9][a-z0-9\-]*[a-z0-9]")
_FRONT_MATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?", re.S)
_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "can",
    "for",
    "from",
    "how",
    "i",
    "in",
    "is",
    "it",
    "my",
    "of",
    "on",
    "or",
    "should",
    "the",
    "this",
    "to",
    "use",
    "what",
    "when",
    "which",
    "with",
    "write",
    "need",
}


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    folder: str

    @property
    def search_text(self) -> str:
        return f"{self.name.replace('-', ' ')} {self.description}"


@dataclass(frozen=True)
class SkillHit:
    skill: Skill
    score: int
    matched: tuple[str, ...]


def _tokens(text: str) -> list[str]:
    return [t for t in _NAME_IN_DESC.findall(text.lower()) if len(t) > 1]


def _singular(token: str) -> str:
    return token[:-1] if token.endswith("s") and len(token) > 3 else token


def _parse_front_matter(text: str) -> dict[str, str]:
    match = _FRONT_MATTER.match(text)
    if not match:
        return {}
    fields: dict[str, str] = {}
    current: str | None = None
    for line in match.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[0] not in " \t" and ":" in line:
            key, value = line.split(":", 1)
            current = key.strip()
            fields[current] = value.strip().lstrip(">|").strip()
        elif current and line[:1] in (" ", "\t"):
            fields[current] = (fields[current] + " " + line.strip()).strip()
    return fields


def load_catalog(root: str | Path) -> list[Skill]:
    """Load every SKILL.md under `root` at any depth, one folder per skill.

    Hermes Agent keeps skills in nested category folders such as
    skills/productivity/job-search/SKILL.md, so the walk is recursive."""
    root = Path(root).expanduser()
    skills: list[Skill] = []
    for path in sorted(root.rglob("SKILL.md")):
        fields = _parse_front_matter(path.read_text(encoding="utf-8"))
        name = fields.get("name") or path.parent.name
        description = fields.get("description", "").strip()
        if description:
            skills.append(
                Skill(
                    name=name,
                    description=description,
                    folder=str(path.parent.relative_to(root)),
                )
            )
    return skills


def search(
    query: str, skills: list[Skill], limit: int = 5, min_score: int = 2
) -> list[SkillHit]:
    """Rank skills by keyword overlap between the query and the skill text.

    Name matches count three times, description matches once. Plurals are folded
    so "reports" finds "report"."""
    query_tokens = {_singular(t) for t in _tokens(query)} - _STOPWORDS
    hits: list[SkillHit] = []
    for skill in skills:
        name_tokens = {_singular(t) for t in _tokens(skill.name)}
        desc_tokens = {_singular(t) for t in _tokens(skill.description)} - _STOPWORDS
        matched_name = sorted(query_tokens & name_tokens)
        matched_desc = sorted((query_tokens & desc_tokens) - set(matched_name))
        score = 3 * len(matched_name) + len(matched_desc)
        if score >= min_score:
            hits.append(
                SkillHit(
                    skill=skill, score=score, matched=tuple(matched_name + matched_desc)
                )
            )
    hits.sort(key=lambda h: (-h.score, h.skill.name))
    return hits[:limit]


def skill_details(
    name: str, skills: list[Skill], root: str | Path, max_chars: int = 500
) -> str | None:
    """Return the description plus the opening lines of the skill body."""
    wanted = name.lower().strip()
    for skill in skills:
        if wanted == skill.name.lower() or wanted in skill.name.lower():
            text = (Path(root).expanduser() / skill.folder / "SKILL.md").read_text(
                encoding="utf-8"
            )
            body = _FRONT_MATTER.sub("", text).strip()
            return f"{skill.name}: {skill.description}\n\n{body[:max_chars]}"
    return None
