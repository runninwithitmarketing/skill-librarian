#!/usr/bin/env python3
"""Create the sample skill catalog for the Skill Librarian demo.
Each skill is a SKILL.md file with name and description front matter, the same shape
Hermes Agent uses. These are short illustrative examples, not anyone's private skills."""

import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "sample-skills"
SKILLS = {
    "weekly-client-report": (
        "Use when a weekly or monthly client report is due. Pulls the channel numbers, writes a plain-English summary, and flags the changes worth explaining."
    ),
    "meeting-notes-to-actions": (
        "Use when a meeting transcript needs to become notes. Extracts decisions, owners, and follow-up tasks with due dates."
    ),
    "ad-copy-testing": (
        "Use when paid ad copy needs fresh variants and a test plan. Writes headline and primary text variations, sets the test structure, and records scale-or-cut rules."
    ),
    "email-drip-builder": (
        "Use when a welcome or abandoned-cart email series is needed. Drafts the sequence, timing, and segment rules."
    ),
    "local-seo-audit": (
        "Use when a local business site needs a search check. Reviews location pages, business listings, on-page basics, and internal linking."
    ),
    "competitor-teardown": (
        "Use when a competitor's positioning or funnel needs a structured breakdown. Captures offers, messaging, pages, and channels side by side."
    ),
    "landing-page-review": (
        "Use when a landing page is not converting. Checks the headline match to the ad, form friction, proof, and call to action, and lists fixes in priority order."
    ),
    "social-caption-writing": (
        "Use when captions are needed for a batch of posts. Writes platform-specific captions in the brand voice with hooks and calls to action."
    ),
    "invoice-chaser": (
        "Use when unpaid client invoices pile up. Drafts polite reminder emails by aging bucket and logs who was contacted when."
    ),
    "blog-outline-from-transcript": (
        "Use when a recorded talk or podcast clip should become an article. Turns the transcript into a section-by-section outline with quotes to keep."
    ),
    "dashboard-metric-check": (
        "Use when a KPI dashboard number looks wrong. Rebuilds the metric from the raw source, compares, and explains the gap."
    ),
    "travel-itinerary-planner": (
        "Use when a multi-city trip needs a plan. Builds a day-by-day itinerary with transit times, lodging, and buffer days."
    ),
}
for name, desc in SKILLS.items():
    d = ROOT / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text(
        textwrap.dedent(f"""\
        ---
        name: {name}
        description: {desc}
        ---

        # {name}

        {desc}

        ## Steps

        1. Confirm the inputs and the audience.
        2. Draft the work in the format the requester needs.
        3. Check the result against the source material before sending.
        """)
    )
print("wrote", len(SKILLS), "skills to", ROOT)
