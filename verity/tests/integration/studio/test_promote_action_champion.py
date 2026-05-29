"""Champion-confirmation integration tests (US2).

Champion promotion must require BOTH a name typeback (exact,
case-sensitive, outer-trim) AND an acknowledgement checkbox. The
audit row must record that both were satisfied. The server is
authoritative: a forged wire flag does not bypass the check.

These use the candidate → champion fast-track (gate-free per the
lifecycle state machine) so the tests isolate the champion-
confirmation behaviour from unrelated promotion gates.
"""

from __future__ import annotations

from tests.fixtures.builders import make_prompt, make_prompt_version


async def _candidate_version(db, prompt_name: str):
    prompt = await make_prompt(db, name=prompt_name)
    pv = await make_prompt_version(db, prompt_id=prompt.id)
    await db.execute_raw(
        "UPDATE governance.prompt_version SET lifecycle_state = 'candidate' "
        "WHERE id = %(id)s::uuid",
        {"id": str(pv.id)},
    )
    return prompt, pv


async def _approval_rows(db, version_id):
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


async def test_champion_dialog_surfaces_confirmation_fields(studio_client, db):
    """The champion dialog includes the name typeback + acknowledgement
    checkbox, not present on a non-champion dialog."""
    prompt, pv = await _candidate_version(db, "champ_dialog")
    r = await studio_client.get(
        f"/studio/compose/prompts/champ_dialog/versions/{pv.id}"
        f"/promote-dialog?target=champion",
    )
    assert r.status_code == 200
    body = r.text
    assert 'name="champion_name_typed"' in body
    assert 'name="champion_acknowledgement"' in body
    # "live production champion" wraps across a line in the template,
    # so match the contiguous fragment.
    assert "live production" in body


async def test_champion_missing_confirmation_is_refused(studio_client, db):
    """Submitting champion with only a rationale (no name, no ack) is
    refused; state unchanged; no audit row."""
    prompt, pv = await _candidate_version(db, "champ_missing")
    expected = await _updated_at_iso(db, pv.id)
    r = await studio_client.post(
        f"/studio/compose/prompts/champ_missing/versions/{pv.id}/promote",
        data={
            "target_state": "champion",
            "rationale": "Promote straight to champion please.",
            "expected_updated_at": expected,
        },
    )
    assert r.status_code == 200
    # The apostrophe in "prompt's" is HTML-escaped in the rendered
    # partial, so match an apostrophe-free fragment of the message.
    assert "exact name" in r.text.lower()
    assert await _state_of(db, pv.id) == "candidate"
    assert await _approval_rows(db, pv.id) == []


async def test_champion_name_case_mismatch_is_refused(studio_client, db):
    """A wrong-case name typeback is refused (case-sensitive match)."""
    prompt, pv = await _candidate_version(db, "champ_case")
    expected = await _updated_at_iso(db, pv.id)
    r = await studio_client.post(
        f"/studio/compose/prompts/champ_case/versions/{pv.id}/promote",
        data={
            "target_state": "champion",
            "rationale": "Promote to champion with wrong-case name.",
            "expected_updated_at": expected,
            "champion_name_typed": "CHAMP_CASE",  # wrong case
            "champion_acknowledgement": "on",
        },
    )
    assert r.status_code == 200
    assert "case-sensitive" in r.text.lower()
    assert await _state_of(db, pv.id) == "candidate"
    assert await _approval_rows(db, pv.id) == []


async def test_champion_missing_acknowledgement_is_refused(studio_client, db):
    """Correct name but unticked acknowledgement is refused."""
    prompt, pv = await _candidate_version(db, "champ_noack")
    expected = await _updated_at_iso(db, pv.id)
    r = await studio_client.post(
        f"/studio/compose/prompts/champ_noack/versions/{pv.id}/promote",
        data={
            "target_state": "champion",
            "rationale": "Promote to champion without ticking the box.",
            "expected_updated_at": expected,
            "champion_name_typed": "champ_noack",
            # champion_acknowledgement omitted → false
        },
    )
    assert r.status_code == 200
    assert "acknowledg" in r.text.lower()
    assert await _state_of(db, pv.id) == "candidate"
    assert await _approval_rows(db, pv.id) == []


async def test_champion_happy_path_records_confirmation(studio_client, db):
    """Correct name + ticked acknowledgement promotes to champion; the
    audit row records champion_confirmation_satisfied = true."""
    prompt, pv = await _candidate_version(db, "champ_happy")
    expected = await _updated_at_iso(db, pv.id)
    r = await studio_client.post(
        f"/studio/compose/prompts/champ_happy/versions/{pv.id}/promote",
        data={
            "target_state": "champion",
            "rationale": "Validated and ready for production champion.",
            "expected_updated_at": expected,
            "champion_name_typed": "champ_happy",
            "champion_acknowledgement": "on",
        },
    )
    assert r.status_code == 200
    assert r.headers.get("HX-Refresh") == "true"
    assert await _state_of(db, pv.id) == "champion"

    rows = await _approval_rows(db, pv.id)
    assert len(rows) == 1
    assert rows[0]["to_state"] == "champion"
    assert rows[0]["champion_confirmation_satisfied"] is True


async def test_champion_promotion_deprecates_prior_champion(studio_client, db):
    """Promoting a candidate to champion deprecates the prior champion
    of the same prompt (SCD-style temporal management)."""
    prompt, pv = await _candidate_version(db, "champ_replace")
    # A prior champion on the same prompt.
    prior = await make_prompt_version(
        db, prompt_id=prompt.id,
        major_version=0, minor_version=9, patch_version=0,
    )
    await db.execute_raw(
        "UPDATE governance.prompt_version SET lifecycle_state = 'champion' "
        "WHERE id = %(id)s::uuid",
        {"id": str(prior.id)},
    )

    expected = await _updated_at_iso(db, pv.id)
    r = await studio_client.post(
        f"/studio/compose/prompts/champ_replace/versions/{pv.id}/promote",
        data={
            "target_state": "champion",
            "rationale": "New champion supersedes the prior one.",
            "expected_updated_at": expected,
            "champion_name_typed": "champ_replace",
            "champion_acknowledgement": "on",
        },
    )
    assert r.status_code == 200
    assert await _state_of(db, pv.id) == "champion"
    assert await _state_of(db, prior.id) == "deprecated"


async def test_champion_server_authority_over_wire_flag(studio_client, db):
    """A forged submit cannot bypass confirmation by setting fields it
    shouldn't: omitting the real name/ack form fields is refused even
    though the client 'intended' champion. The server re-checks; it
    does not trust intent."""
    prompt, pv = await _candidate_version(db, "champ_forge")
    expected = await _updated_at_iso(db, pv.id)
    # No champion_name_typed / champion_acknowledgement supplied.
    r = await studio_client.post(
        f"/studio/compose/prompts/champ_forge/versions/{pv.id}/promote",
        data={
            "target_state": "champion",
            "rationale": "Attempting to skip the confirmation gate.",
            "expected_updated_at": expected,
        },
    )
    assert r.status_code == 200
    assert await _state_of(db, pv.id) == "candidate"
    assert await _approval_rows(db, pv.id) == []
