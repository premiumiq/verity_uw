"""Studio promote-action integration tests.

Drives the Studio sub-app over a per-test cloned DB. Covers the
in-Studio promote flow for prompt versions:

  US1 — happy path, invalid transition, short rationale, deprecated
        terminal, gate-blocked transition.
  US2 — champion confirmation (added in the champion-confirmation
        slice; see test_promote_action_champion below if present).
  US3 — history strip.
  US4 — concurrency / stale-write.

These tests assume a running Postgres reachable by the shared
``db`` fixture (per-test template clone). They exercise the real
SQL + lifecycle state machine — no mocks.
"""

from __future__ import annotations

from tests.fixtures.builders import make_prompt, make_prompt_version


async def _approval_rows(db, version_id):
    """Return all approval_record rows for a prompt version, oldest
    first — mirrors the production history-strip query."""
    return await db.fetch_all(
        "list_approvals_for_prompt_version",
        {"version_id": str(version_id)},
    )


async def _state_of(db, version_id) -> str:
    row = await db.fetch_one_raw(
        "SELECT lifecycle_state FROM governance.prompt_version "
        "WHERE id = %(id)s::uuid",
        {"id": str(version_id)},
    )
    return str(row["lifecycle_state"])


async def _updated_at_iso(db, version_id) -> str:
    row = await db.fetch_one_raw(
        "SELECT updated_at FROM governance.prompt_version "
        "WHERE id = %(id)s::uuid",
        {"id": str(version_id)},
    )
    return row["updated_at"].isoformat() if row["updated_at"] else ""


# ── US1: happy path ─────────────────────────────────────────────────────────


async def test_draft_to_candidate_happy_path(studio_client, db):
    """A draft prompt version promotes to candidate: state advances,
    an audit row is written with actor + rationale, and HTMX is told
    to refresh the page."""
    prompt = await make_prompt(db, name="promote_happy")
    pv = await make_prompt_version(db, prompt_id=prompt.id)

    expected = await _updated_at_iso(db, pv.id)
    r = await studio_client.post(
        f"/studio/compose/prompts/promote_happy/versions/{pv.id}/promote",
        data={
            "target_state": "candidate",
            "rationale": "Ready to advance toward production.",
            "expected_updated_at": expected,
        },
    )
    assert r.status_code == 200
    # Success path asks HTMX to refresh.
    assert r.headers.get("HX-Refresh") == "true"

    assert await _state_of(db, pv.id) == "candidate"

    rows = await _approval_rows(db, pv.id)
    assert len(rows) == 1
    assert rows[0]["from_state"] == "draft"
    assert rows[0]["to_state"] == "candidate"
    assert rows[0]["rationale"] == "Ready to advance toward production."
    assert rows[0]["champion_confirmation_satisfied"] is False
    # Actor falls back to the documented single-user default.
    assert rows[0]["approver_name"]


async def test_promote_dialog_opens_for_legal_target(studio_client, db):
    """GET promote-dialog returns the dialog body for a legal target."""
    prompt = await make_prompt(db, name="promote_dialog_ok")
    pv = await make_prompt_version(db, prompt_id=prompt.id)

    r = await studio_client.get(
        f"/studio/compose/prompts/promote_dialog_ok/versions/{pv.id}"
        f"/promote-dialog?target=candidate",
    )
    assert r.status_code == 200
    body = r.text
    assert "Rationale" in body
    assert 'name="target_state"' in body
    assert 'value="candidate"' in body


# ── US1: invalid transition ─────────────────────────────────────────────────


async def test_invalid_transition_refused(studio_client, db):
    """A forged POST for an illegal transition (draft → champion in one
    hop) is refused, leaves state unchanged, and writes no audit row."""
    prompt = await make_prompt(db, name="promote_illegal")
    pv = await make_prompt_version(db, prompt_id=prompt.id)

    expected = await _updated_at_iso(db, pv.id)
    r = await studio_client.post(
        f"/studio/compose/prompts/promote_illegal/versions/{pv.id}/promote",
        data={
            "target_state": "champion",
            "rationale": "Trying to skip the whole lifecycle.",
            "expected_updated_at": expected,
            # champion fields supplied so the refusal is about the
            # transition shape, not the confirmation step.
            "champion_name_typed": "promote_illegal",
            "champion_acknowledgement": "on",
        },
    )
    assert r.status_code == 200
    assert "does not allow that transition" in r.text
    assert await _state_of(db, pv.id) == "draft"
    assert await _approval_rows(db, pv.id) == []


# ── US1: short rationale ─────────────────────────────────────────────────────


async def test_rationale_too_short(studio_client, db):
    """A rationale under 10 chars is refused; state unchanged; the
    typed text is echoed back so the author can fix it."""
    prompt = await make_prompt(db, name="promote_shortr")
    pv = await make_prompt_version(db, prompt_id=prompt.id)

    expected = await _updated_at_iso(db, pv.id)
    r = await studio_client.post(
        f"/studio/compose/prompts/promote_shortr/versions/{pv.id}/promote",
        data={
            "target_state": "candidate",
            "rationale": "nope",
            "expected_updated_at": expected,
        },
    )
    assert r.status_code == 200
    assert "10 characters" in r.text
    # Echoed back for edit-and-retry.
    assert "nope" in r.text
    assert await _state_of(db, pv.id) == "draft"
    assert await _approval_rows(db, pv.id) == []


# ── US1: deprecated is terminal ──────────────────────────────────────────────


async def test_deprecated_shows_no_promote_actions(studio_client, db):
    """A deprecated version's detail card surfaces no promote/deprecate
    buttons (FR-010)."""
    prompt = await make_prompt(db, name="promote_terminal")
    pv = await make_prompt_version(db, prompt_id=prompt.id)
    await db.execute_raw(
        "UPDATE governance.prompt_version SET lifecycle_state = 'deprecated' "
        "WHERE id = %(id)s::uuid",
        {"id": str(pv.id)},
    )

    r = await studio_client.get("/studio/compose/prompts/promote_terminal")
    assert r.status_code == 200
    # No promote-dialog trigger for this version.
    assert f"/versions/{pv.id}/promote-dialog" not in r.text


async def test_promote_dialog_refused_for_deprecated(studio_client, db):
    """Even a forged GET promote-dialog against a deprecated version is
    refused — deprecated has no legal next state."""
    prompt = await make_prompt(db, name="promote_terminal_forge")
    pv = await make_prompt_version(db, prompt_id=prompt.id)
    await db.execute_raw(
        "UPDATE governance.prompt_version SET lifecycle_state = 'deprecated' "
        "WHERE id = %(id)s::uuid",
        {"id": str(pv.id)},
    )

    r = await studio_client.get(
        f"/studio/compose/prompts/promote_terminal_forge/versions/{pv.id}"
        f"/promote-dialog?target=candidate",
    )
    assert r.status_code == 200
    assert "does not allow that transition" in r.text


# ── US1: gate-blocked transition ─────────────────────────────────────────────


async def test_gate_blocked_transition_button_disabled(studio_client, db):
    """When a transition is legal by shape but blocked by a stored gate
    (staging → shadow without staging_tests_passed), the detail card
    renders the button disabled with the reason in a tooltip, and a
    forged POST is refused with that reason."""
    prompt = await make_prompt(db, name="promote_gated")
    pv = await make_prompt_version(db, prompt_id=prompt.id)
    await db.execute_raw(
        "UPDATE governance.prompt_version SET lifecycle_state = 'staging' "
        "WHERE id = %(id)s::uuid",
        {"id": str(pv.id)},
    )

    # Detail card: the shadow button is disabled with the reason.
    r = await studio_client.get("/studio/compose/prompts/promote_gated")
    assert r.status_code == 200
    assert "Staging tests have not passed" in r.text

    # Forged POST is refused server-side; state unchanged.
    expected = await _updated_at_iso(db, pv.id)
    r2 = await studio_client.post(
        f"/studio/compose/prompts/promote_gated/versions/{pv.id}/promote",
        data={
            "target_state": "shadow",
            "rationale": "Trying to skip the staging gate.",
            "expected_updated_at": expected,
        },
    )
    assert r2.status_code == 200
    assert "Staging tests have not passed" in r2.text
    assert await _state_of(db, pv.id) == "staging"
    assert await _approval_rows(db, pv.id) == []
