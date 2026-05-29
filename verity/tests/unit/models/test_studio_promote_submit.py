"""Unit tests for the Studio promote-action submit model.

``StudioPromoteSubmit`` lives in the web layer (it parses an HTMX
form body) but its validation logic is pure and DB-free, so it is
tested here at the unit level. Covers the rationale-length floor
(FR-004) and the champion-field defaults.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from verity.models.lifecycle import LifecycleState
from verity.web.studio_routes import StudioPromoteSubmit, _first_validation_message


def test_rationale_below_minimum_is_rejected():
    """A rationale under 10 chars (after trim) is refused (FR-004)."""
    with pytest.raises(ValidationError) as exc_info:
        StudioPromoteSubmit(target_state="candidate", rationale="too short")
    msg = _first_validation_message(exc_info.value)
    assert msg is not None
    assert "10 characters" in msg


def test_rationale_whitespace_only_is_rejected():
    """Whitespace padding cannot satisfy the minimum."""
    with pytest.raises(ValidationError):
        StudioPromoteSubmit(target_state="candidate", rationale="          ")


def test_rationale_exactly_ten_chars_is_accepted():
    """Boundary: exactly 10 non-whitespace chars passes."""
    s = StudioPromoteSubmit(target_state="candidate", rationale="1234567890")
    assert s.rationale == "1234567890"


def test_rationale_is_trimmed_on_the_way_through():
    """Outer whitespace is stripped so downstream callers get a clean
    value, but the trimmed length is what must clear the minimum."""
    s = StudioPromoteSubmit(
        target_state="candidate",
        rationale="   this is a valid rationale   ",
    )
    assert s.rationale == "this is a valid rationale"


def test_champion_fields_default_safely():
    """Non-champion submits parse without the champion fields, and the
    acknowledgement defaults to False (never silently True)."""
    s = StudioPromoteSubmit(target_state="staging", rationale="promote to staging please")
    assert s.champion_name_typed is None
    assert s.champion_acknowledgement is False


def test_target_state_must_be_a_real_lifecycle_state():
    """A bogus target state is refused at parse time."""
    with pytest.raises(ValidationError):
        StudioPromoteSubmit(target_state="not_a_state", rationale="a valid rationale here")


def test_target_state_coerces_to_enum():
    """A valid state string becomes the enum member."""
    s = StudioPromoteSubmit(target_state="champion", rationale="a valid rationale here")
    assert s.target_state is LifecycleState.CHAMPION


def test_first_validation_message_returns_none_for_non_pydantic():
    """The helper gracefully returns None for unrelated exceptions so
    callers fall back to str(exc)."""
    assert _first_validation_message(ValueError("boom")) is None
