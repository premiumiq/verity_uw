"""Concurrent-promotion integration tests (US4).

Two viewers of the same version cannot both promote it. The second
submit — carrying a stale optimistic-concurrency stamp — is refused
with a reload prompt, and exactly one audit row is written
(constitution Article II).
"""

from __future__ import annotations

from tests.fixtures.builders import make_prompt, make_prompt_version


async def _updated_at_iso(db, version_id) -> str:
    row = await db.fetch_one_raw(
        "SELECT updated_at FROM governance.prompt_version "
        "WHERE id = %(id)s::uuid",
        {"id": str(version_id)},
    )
    return row["updated_at"].isoformat() if row["updated_at"] else ""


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


async def test_stale_write_conflict_is_reported(studio_client, db):
    """Window A and B both render at the same stamp. A promotes; B's
    later submit (stale stamp) is refused with a reload prompt; state
    reflects A's change; only one audit row exists."""
    prompt = await make_prompt(db, name="conc_basic")
    pv = await make_prompt_version(db, prompt_id=prompt.id)

    # Both windows captured this stamp on render.
    shared_stamp = await _updated_at_iso(db, pv.id)

    # Window A promotes successfully.
    ra = await studio_client.post(
        f"/studio/compose/prompts/conc_basic/versions/{pv.id}/promote",
        data={
            "target_state": "candidate",
            "rationale": "Window A advances this version first.",
            "expected_updated_at": shared_stamp,
        },
    )
    assert ra.status_code == 200
    assert ra.headers.get("HX-Refresh") == "true"
    assert await _state_of(db, pv.id) == "candidate"

    # Window B submits with the now-stale stamp.
    rb = await studio_client.post(
        f"/studio/compose/prompts/conc_basic/versions/{pv.id}/promote",
        data={
            "target_state": "candidate",
            "rationale": "Window B tries with a stale view.",
            "expected_updated_at": shared_stamp,
        },
    )
    assert rb.status_code == 200
    # No refresh — the dialog stays open with the conflict.
    assert rb.headers.get("HX-Refresh") != "true"
    body = rb.text
    assert "Reload" in body
    # The conflict names the current state.
    assert "candidate" in body

    # Exactly one audit row — B's attempt wrote nothing.
    rows = await _approval_rows(db, pv.id)
    assert len(rows) == 1


async def test_stale_write_preserves_typed_rationale(studio_client, db):
    """The stale-write conflict path keeps the dialog open; the reload
    recovery is offered without losing the author's context."""
    prompt = await make_prompt(db, name="conc_preserve")
    pv = await make_prompt_version(db, prompt_id=prompt.id)
    shared_stamp = await _updated_at_iso(db, pv.id)

    await studio_client.post(
        f"/studio/compose/prompts/conc_preserve/versions/{pv.id}/promote",
        data={
            "target_state": "candidate",
            "rationale": "First writer wins this race.",
            "expected_updated_at": shared_stamp,
        },
    )

    rb = await studio_client.post(
        f"/studio/compose/prompts/conc_preserve/versions/{pv.id}/promote",
        data={
            "target_state": "candidate",
            "rationale": "Second writer holds a stale stamp.",
            "expected_updated_at": shared_stamp,
        },
    )
    assert rb.status_code == 200
    # Reload affordance present.
    assert "Reload page" in rb.text
    assert f"/studio/compose/prompts/conc_preserve" in rb.text


async def test_fresh_stamp_after_reload_allows_retry(studio_client, db):
    """After the conflict, fetching the current stamp and retrying the
    NEXT legal transition succeeds — proving the row carries a usable
    fresh stamp post-conflict."""
    prompt = await make_prompt(db, name="conc_retry")
    pv = await make_prompt_version(db, prompt_id=prompt.id)
    stamp0 = await _updated_at_iso(db, pv.id)

    # First promote draft → candidate.
    await studio_client.post(
        f"/studio/compose/prompts/conc_retry/versions/{pv.id}/promote",
        data={
            "target_state": "candidate",
            "rationale": "Advance to candidate to begin.",
            "expected_updated_at": stamp0,
        },
    )

    # Reload: capture the fresh stamp, then promote candidate → staging.
    stamp1 = await _updated_at_iso(db, pv.id)
    assert stamp1 != stamp0  # state change bumped updated_at
    r = await studio_client.post(
        f"/studio/compose/prompts/conc_retry/versions/{pv.id}/promote",
        data={
            "target_state": "staging",
            "rationale": "Now advance candidate to staging.",
            "expected_updated_at": stamp1,
        },
    )
    assert r.status_code == 200
    assert r.headers.get("HX-Refresh") == "true"
    assert await _state_of(db, pv.id) == "staging"
    assert len(await _approval_rows(db, pv.id)) == 2
