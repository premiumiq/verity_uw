# Quickstart — Studio Promote Action

How to exercise the feature end-to-end locally once it lands. This is what manual QA (Constitution Quality Gate #7) looks like.

---

## Prerequisites

- Local Verity Docker stack running (`docker compose up`) with `postgres` + `app` services healthy.
- `verity_db` schema applied (`apply_schema()` will pick up the new `champion_confirmation_satisfied` column on first run).
- At least one prompt with at least one draft version in `governance.prompt_version`. The existing demo seed produces this.

Set the author identity for the local session:

```bash
export STUDIO_AUTHOR_NAME="Local Tester"
```

(If unset, audit records show `single-user-mode` — see `research.md` § 1.)

---

## Walkthrough — draft → candidate (happy path, P1)

1. Open `http://localhost:8000/studio/compose/prompts` and click into a prompt that has a draft version.
2. On the version detail card, observe the **Promote to candidate** button (and a **Deprecate** button if the lifecycle allows it for the current state — for `draft`, only candidate is legal).
3. Click **Promote to candidate**. The dialog opens with focus on the rationale textarea (FR-011 keyboard test starts here).
4. Type a rationale of at least 10 characters. The submit button enables.
5. Submit. The dialog closes; the state badge updates to `candidate`; the history strip below the metadata block grows by one row showing your `STUDIO_AUTHOR_NAME`, timestamp, and rationale.

**Verification**:

```sql
SELECT approver_name, from_state, to_state, rationale, champion_confirmation_satisfied
FROM approval_record
WHERE entity_type = 'prompt'
ORDER BY approved_at DESC
LIMIT 1;
```

Expect: `approver_name = 'Local Tester'`, `from_state = draft`, `to_state = candidate`, `champion_confirmation_satisfied = false`.

---

## Walkthrough — champion confirmation (P1 safety)

1. Drive a version up to `challenger` (the demo seed has a helper for this, or step through draft → candidate → staging → shadow → challenger).
2. On the challenger version, observe the **Promote to champion** button. Click it.
3. The dialog now shows: rationale textarea + champion name input + acknowledgement checkbox.
4. **Try to submit with only the rationale.** The submit button stays disabled. Server-side: forging a POST without the champion fields returns the error partial with "champion confirmation required".
5. Type the prompt's `name` into the confirmation field (exact case, no surrounding whitespace), tick the checkbox, type rationale. Submit.
6. State badge becomes `champion`; the prior champion (if any) becomes `deprecated`; the history strip shows the new entry with a "production confirmation given" badge.

**Verification**:

```sql
SELECT champion_confirmation_satisfied FROM approval_record
WHERE to_state = 'champion'
ORDER BY approved_at DESC LIMIT 1;
-- expect: t
```

---

## Walkthrough — stale-write conflict (P2)

1. Open the same draft version in two browser windows (A and B).
2. In A, promote draft → candidate successfully.
3. In B (which still shows `draft`), click **Promote to candidate** and submit any valid rationale.
4. B's dialog displays a stale-write error showing the current state (`candidate`) and a **Reload page** action.
5. `approval_record` shows exactly one row for this version — the one from window A.

---

## Walkthrough — deprecated terminal (edge case)

1. Find or create a version in `deprecated` state.
2. Confirm the version card shows **no** promote / deprecate buttons (FR-010). The action history strip continues to render past entries.

---

## Walkthrough — keyboard-only operation (SC-006)

1. From the version card, Tab to the **Promote to candidate** button → press Enter.
2. Dialog opens with focus inside; type rationale.
3. Tab to submit button → press Enter.
4. Dialog closes; focus returns to the version card (or its replacement).

For champion: same sequence with two extra Tab stops (name input, acknowledgement checkbox). Escape at any point closes the dialog and discards the typed rationale (FR-012, spec Q3).

---

## Running the test suite

```bash
# In the verity package venv:
pytest tests/integration/studio/test_promote_action.py -v
pytest tests/unit/models/test_studio_promote_submit.py -v
```

The integration suite uses per-test cloned template DBs (Article IV), so no manual reset is required between runs.

---

## What to look at if something goes wrong

| Symptom | First place to look |
|---|---|
| Buttons missing on a draft | `compose_prompt_detail.html` — make sure the buttons-row include is rendered for `lifecycle_state == 'draft'`. |
| Champion submit accepted without confirmation | Route guard in `studio_routes.py` — the `target_state == champion` branch must check both fields before calling `lifecycle.promote()`. |
| Audit row missing `champion_confirmation_satisfied` | Schema not re-applied — re-run `apply_schema()` to pick up the additive `ALTER TABLE`. |
| Stale-write not detected | The dialog must echo `expected_updated_at` as a hidden input; the route must pass it through to the UPDATE guard. |
| `approver_name` is `single-user-mode` when you expected your name | `STUDIO_AUTHOR_NAME` not exported in the env where `uvicorn` is running. |
