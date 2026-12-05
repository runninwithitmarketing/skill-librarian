"""Unit tests for the catalog loader and keyword search. No network, no API key."""

from pathlib import Path

import pytest

from catalog import load_catalog, search, skill_details

ROOT = Path(__file__).resolve().parent.parent / "sample-skills"


@pytest.fixture(scope="module")
def skills():
    catalog = load_catalog(ROOT)
    assert len(catalog) == 12
    return catalog


def test_loads_name_and_description(skills):
    by_name = {s.name: s for s in skills}
    assert "weekly-client-report" in by_name
    assert by_name["weekly-client-report"].description.startswith(
        "Use when a weekly or monthly client report is due"
    )


def test_loads_nested_category_folders(tmp_path):
    """Hermes Agent keeps skills in category folders, so the walk must be recursive."""
    deep = tmp_path / "productivity" / "job-search"
    deep.mkdir(parents=True)
    (deep / "SKILL.md").write_text(
        "---\nname: job-search\ndescription: Use when finding jobs or tailoring a resume.\n---\n# job-search\n"
    )
    skills = load_catalog(tmp_path)
    assert [s.name for s in skills] == ["job-search"]
    assert skills[0].folder == "productivity/job-search"


def test_search_finds_the_report_skill(skills):
    hits = search("I need to write a weekly report for a client", skills)
    assert hits, "expected at least one match"
    assert hits[0].skill.name == "weekly-client-report"


def test_search_folds_plurals(skills):
    hits = search("captions for my social posts", skills)
    assert hits[0].skill.name == "social-caption-writing"


def test_search_ranks_landing_page_review_first(skills):
    hits = search("my landing page is not converting", skills)
    assert hits[0].skill.name == "landing-page-review"


def test_search_returns_empty_for_an_unrelated_task(skills):
    assert search("file my taxes", skills) == []


def test_a_single_shared_word_is_not_a_match(skills):
    assert search("business taxes", skills) == []


def test_search_limits_results(skills):
    assert len(search("write", skills, limit=3)) <= 3


def test_skill_details_reads_the_body(skills):
    details = skill_details("ad-copy-testing", skills, ROOT)
    assert details.startswith(
        "ad-copy-testing: Use when paid ad copy needs fresh variants"
    )
    assert "## Steps" in details


def test_skill_details_missing_name_is_none(skills):
    assert skill_details("rocket-launch", skills, ROOT) is None
