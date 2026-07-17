"""
Unit tests for the pure name-matching helpers (no DB, no HTTP).
"""
from types import SimpleNamespace

from app.services.assignment_matcher import match_owner, normalize_action


def _emp(name: str):
    return SimpleNamespace(name=name, email=f"{name.split()[0].lower()}@test.com", id=None, department=None)


JOHN = _emp("John Smith")
SARAH = _emp("Sarah Connor")
JOHNSON = _emp("John Doe")


# ── match_owner ──────────────────────────────────────────────────────────────

def test_exact_full_name_match():
    result = match_owner("John Smith", [JOHN, SARAH])
    assert result["status"] == "matched"
    assert result["employee"] is JOHN


def test_case_insensitive():
    result = match_owner("jOhN sMiTh", [JOHN, SARAH])
    assert result["status"] == "matched"
    assert result["employee"] is JOHN


def test_whitespace_normalized():
    result = match_owner("  John   Smith  ", [JOHN, SARAH])
    assert result["status"] == "matched"


def test_first_name_match():
    result = match_owner("Sarah", [JOHN, SARAH])
    assert result["status"] == "matched"
    assert result["employee"] is SARAH


def test_prefix_match():
    # "john s" is a word-boundary prefix of "john smith"... but also of "john doe"? No —
    # "john doe" does not start with "john s", so only John Smith matches.
    result = match_owner("John S", [JOHN, JOHNSON, SARAH])
    assert result["status"] == "matched"
    assert result["employee"] is JOHN


def test_owner_longer_than_full_name():
    result = match_owner("Sarah Connor Jr", [JOHN, SARAH])
    assert result["status"] == "matched"
    assert result["employee"] is SARAH


def test_ambiguous_first_name():
    result = match_owner("John", [JOHN, JOHNSON])
    assert result["status"] == "ambiguous"
    assert result["employee"] is None
    assert len(result["candidates"]) == 2


def test_no_match():
    result = match_owner("Priya", [JOHN, SARAH])
    assert result["status"] == "unmatched"
    assert result["candidates"] == []


def test_empty_owner():
    assert match_owner("", [JOHN])["status"] == "unmatched"
    assert match_owner(None, [JOHN])["status"] == "unmatched"
    assert match_owner("   ", [JOHN])["status"] == "unmatched"


def test_empty_directory():
    assert match_owner("John", [])["status"] == "unmatched"


def test_no_partial_word_match():
    # "Jo" is not a word-boundary prefix of "John Smith" (no space after "Jo").
    result = match_owner("Jo", [JOHN])
    assert result["status"] == "unmatched"


# ── normalize_action ─────────────────────────────────────────────────────────

def test_normalize_string():
    assert normalize_action("Ship the release") == {
        "item": "Ship the release", "owner": None, "deadline": None,
    }


def test_normalize_standard_object():
    a = normalize_action({"item": "Ship it", "owner": "John", "deadline": "Friday"})
    assert a == {"item": "Ship it", "owner": "John", "deadline": "Friday"}


def test_normalize_alias_keys():
    a = normalize_action({"task": "Review PR", "assignee": "Sarah", "due": "Monday"})
    assert a == {"item": "Review PR", "owner": "Sarah", "deadline": "Monday"}


def test_normalize_missing_keys():
    a = normalize_action({"item": "Solo task"})
    assert a["item"] == "Solo task"
    assert a["owner"] is None
    assert a["deadline"] is None
