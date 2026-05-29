"""Promote-history strip integration tests (US3).

The history strip on a prompt version's detail card shows that
version's own promotions, oldest first. A never-promoted version
renders an empty strip (no "never promoted" placeholder).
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


async def _promote(studio_client, db, prompt_name, version_id, target):
    """Drive one promotion through the real route."""
    expected = await _updated_at_iso(db, version_id)
    return await studio_client.post(
        f"/studio/compose/prompts/{prompt_name}/versions/{version_id}/promote",
        data={
            "target_state": target,
            "rationale": f"Promoting to {target} for the history test.",
            "expected_updated_at": expected,
        },
    )


async def test_history_strip_two_rows_in_order(studio_client, db):
    """A version promoted twice (draft→candidate→staging) shows both
    transitions in chronological order with actor/rationale."""
    prompt = await make_prompt(db, name="hist_two")
    pv = await make_prompt_version(db, prompt_id=prompt.id)

    r1 = await _promote(studio_client, db, "hist_two", pv.id, "candidate")
    assert r1.status_code == 200
    r2 = await _promote(studio_client, db, "hist_two", pv.id, "staging")
    assert r2.status_code == 200

    r = await studio_client.get(
        f"/studio/compose/prompts/hist_two/versions/{pv.id}/history-strip",
    )
    assert r.status_code == 200
    body = r.text
    # Both transitions present.
    assert "draft" in body
    assert "candidate" in body
    assert "staging" in body
    # Chronological order: the draft→candidate row appears before the
    # candidate→staging row. We locate the two to-state codes and
    # assert ordering by index.
    idx_candidate = body.find(">candidate<")
    idx_staging = body.find(">staging<")
    assert idx_candidate != -1 and idx_staging != -1
    assert idx_candidate < idx_staging


async def test_history_strip_empty_for_never_promoted(studio_client, db):
    """A version with no promotions renders an empty strip — no
    placeholder line (spec Story 3, Scenario 2)."""
    prompt = await make_prompt(db, name="hist_empty")
    pv = await make_prompt_version(db, prompt_id=prompt.id)

    r = await studio_client.get(
        f"/studio/compose/prompts/hist_empty/versions/{pv.id}/history-strip",
    )
    assert r.status_code == 200
    body = r.text
    # The section renders but carries no history rows and no "Promotion
    # history" heading (heading only appears when rows exist).
    assert "Promotion history" not in body
    assert "promoted" not in body


async def test_history_strip_reflects_new_row_after_promote(studio_client, db):
    """After a promotion, the strip includes the new row on next fetch
    (SC-003 — the success path triggers a page refresh that re-loads
    this strip)."""
    prompt = await make_prompt(db, name="hist_after")
    pv = await make_prompt_version(db, prompt_id=prompt.id)

    # Before: empty.
    before = await studio_client.get(
        f"/studio/compose/prompts/hist_after/versions/{pv.id}/history-strip",
    )
    assert "Promotion history" not in before.text

    await _promote(studio_client, db, "hist_after", pv.id, "candidate")

    after = await studio_client.get(
        f"/studio/compose/prompts/hist_after/versions/{pv.id}/history-strip",
    )
    assert "Promotion history" in after.text
    assert "candidate" in after.text


async def test_detail_page_includes_history_strip_loader(studio_client, db):
    """The detail page wires an HTMX loader for each version's history
    strip so it hydrates on load."""
    prompt = await make_prompt(db, name="hist_loader")
    pv = await make_prompt_version(db, prompt_id=prompt.id)

    r = await studio_client.get("/studio/compose/prompts/hist_loader")
    assert r.status_code == 200
    assert f"/versions/{pv.id}/history-strip" in r.text
