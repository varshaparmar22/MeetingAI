"""
Pure name-matching helpers for action-item assignment.

No DB access — takes the owner string the LLM extracted and the workspace's
employee directory, and decides who (if anyone) the item belongs to.
Kept deliberately simple and deterministic (no LLM involved).
"""

import re
from typing import Optional


def _norm(s: Optional[str]) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _is_name_prefix(owner_tokens: list, name_tokens: list) -> bool:
    """True when a multi-token owner abbreviates the name: leading tokens must
    match whole words, the last may be a prefix ("john s" → "john smith")."""
    if len(owner_tokens) < 2 or len(owner_tokens) > len(name_tokens):
        return False
    *head, last = owner_tokens
    if head != name_tokens[: len(head)]:
        return False
    return name_tokens[len(head)].startswith(last)


def match_owner(owner: Optional[str], employees: list) -> dict:
    """Match an action-item owner string against the employee directory.

    Candidate rules (case/whitespace-insensitive):
      - owner equals the employee's full name
      - owner equals the employee's first name
      - multi-word owner abbreviates the name ("john s" → "John Smith");
        single tokens must match exactly, so "Jo" never matches "John"
      - full name is a word-boundary prefix of the owner ("John Smith Jr" → "John Smith")

    Returns {"status": "matched"|"ambiguous"|"unmatched",
             "employee": Employee|None, "candidates": [Employee]}.
    Exactly one candidate → matched; several → ambiguous (never guess).
    """
    o = _norm(owner)
    if not o:
        return {"status": "unmatched", "employee": None, "candidates": []}
    o_tokens = o.split(" ")

    candidates = []
    for emp in employees:
        full = _norm(emp.name)
        if not full:
            continue
        f_tokens = full.split(" ")
        first = f_tokens[0]
        if (
            o == full
            or o == first
            or _is_name_prefix(o_tokens, f_tokens)
            or o.startswith(full + " ")
        ):
            candidates.append(emp)

    if len(candidates) == 1:
        return {"status": "matched", "employee": candidates[0], "candidates": candidates}
    if len(candidates) > 1:
        return {"status": "ambiguous", "employee": None, "candidates": candidates}
    return {"status": "unmatched", "employee": None, "candidates": []}


def normalize_action(raw) -> dict:
    """Backend mirror of the frontend's normalizeAction().

    meeting.action_items entries can be plain strings or objects with
    item/task, owner/assignee, deadline/due keys depending on the LLM.
    """
    if isinstance(raw, str):
        return {"item": raw, "owner": None, "deadline": None}
    if isinstance(raw, dict):
        return {
            "item": raw.get("item") or raw.get("task") or "",
            "owner": raw.get("owner") or raw.get("assignee"),
            "deadline": raw.get("deadline") or raw.get("due"),
        }
    return {"item": str(raw), "owner": None, "deadline": None}
