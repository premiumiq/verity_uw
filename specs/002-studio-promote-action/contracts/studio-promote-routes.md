# Contracts — Studio Promote HTMX Routes

Three new HTMX routes under `/studio/compose/prompts/{name}/versions/{version_id}/...`. All return HTML partials (Article III). The JSON API (`/api/v1/lifecycle/*`) is untouched (Article VIII).

URL parameters:
- `{name}` — parent prompt name (URL-encoded).
- `{version_id}` — `prompt_version.id`.

All routes call the in-process Verity SDK (Article X), never the HTTP API.

---

## 1. `GET /studio/compose/prompts/{name}/versions/{version_id}/promote-dialog`

**Purpose**: Open the rationale + (champion-only) confirmation dialog for one specific target state.

**Query parameters**:
- `target` (required) — one of `candidate | staging | shadow | challenger | champion | deprecated`. Must be a member of `VALID_TRANSITIONS[current_state]`; otherwise return a `promote_dialog_error.html` partial explaining the invalid request.

**Headers (request)**: standard HTMX (`HX-Request: true`).

**Response (200)**: `promote_dialog.html` partial. Contains:
- A hidden `<input name="expected_updated_at">` carrying the version's current `updated_at` ISO timestamp.
- A hidden `<input name="target_state">` carrying the validated `target`.
- A `<textarea name="rationale" required minlength="10">` (the 10-min is also enforced server-side; HTML attribute is hint-only).
- If `target == "champion"`: an additional `<input name="champion_name_typed" required>` with a `pattern` attribute reflecting the exact prompt name, AND a `<input type="checkbox" name="champion_acknowledgement" required>` carrying the acknowledgement text from `research.md` § 3.
- Submit button is disabled by Alpine until rationale ≥ 10 chars *and* (if champion) name matches *and* checkbox ticked.

**Response (4xx)**: `promote_dialog_error.html` partial with a human-readable reason. Cases: target not in legal set, version not found, version in `deprecated` state.

---

## 2. `POST /studio/compose/prompts/{name}/versions/{version_id}/promote`

**Purpose**: Execute one promotion. Server-side authority for all guards.

**Body (form-encoded, HTMX submit)**:
| Field | Type | Notes |
|---|---|---|
| `target_state` | string | Validated against `VALID_TRANSITIONS[current_state]`. |
| `rationale` | string | Length ≥ 10 after trim. |
| `expected_updated_at` | ISO timestamptz string | Echoed from the dialog; powers stale-write detection. |
| `champion_name_typed` | string, optional | Required iff `target_state == "champion"`. Must equal `prompt.name` exactly after outer-trim, case-sensitive. |
| `champion_acknowledgement` | `"on"` / absent | Required iff `target_state == "champion"`. HTML checkbox idiom; absent = false. |

**Server-side flow**:
1. Resolve actor via `get_studio_actor()`.
2. Validate body into `StudioPromoteSubmit`.
3. If `target_state == champion`: require both `champion_name_typed == prompt.name` and `champion_acknowledgement == True`. On failure, return `promote_dialog_error.html` with the missing-condition message; **no audit record written**.
4. Re-check `expected_updated_at` against the live row. On mismatch → `409 stale_write` rendered into `promote_dialog_error.html` with a "reload" recovery hint and the current state name (per Article II).
5. Build `PromotionRequest` (with `champion_confirmation_satisfied=True` only when both champion conditions passed).
6. Call `verity.lifecycle.promote(EntityType.PROMPT, version_id, request)`.
7. On `ValueError` from the service (invalid transition / gate failure / intake gate) → render `promote_dialog_error.html` with the service's message; **no state change**.

**Response (200, success)**:
- Body: re-rendered version-card partial (state badge updated).
- Header: `HX-Trigger: promote-success` — used by the page to fire a follow-up GET to route #3 below (history strip swap-in).
- Header: `HX-Reswap: outerHTML` targeted at the version card; `hx-swap-oob` on the dialog container closes it.

**Response (409 stale_write)**: 200 OK with `promote_dialog_error.html` partial; dialog stays open. (HTMX prefers 2xx for swap targets.) Body includes the current state and a "Reload page" button (`hx-get` to the version detail page).

**Response (422 / 400 validation)**: 200 OK with `promote_dialog_error.html` partial; dialog stays open; rationale textarea retains the typed value (the partial echoes it back).

---

## 3. `GET /studio/compose/prompts/{name}/versions/{version_id}/history-strip`

**Purpose**: Re-render the version's own promotion history strip (used as the HTMX swap-in after a successful promote, per Article II and SC-003).

**Response (200)**: `promote_history_strip.html` partial. Renders rows from `list_approvals_for_prompt_version`:

```
{approver_name} promoted {from_state} → {to_state} at {approved_at, formatted}
    rationale: "{rationale}"
    [if champion_confirmation_satisfied: "production confirmation given" badge]
```

Empty result set renders an empty strip (no "never promoted" placeholder per spec Story 3 Scenario 2).

**Response (4xx)**: returns an empty partial with a small inline error notice — never a 500 page (Article VI).

---

## Errors common to all routes

| Condition | Response shape |
|---|---|
| Version not found | `promote_dialog_error.html` with "This version no longer exists. Return to prompt list." |
| Version belongs to a different prompt name | Same partial as above; 404 semantics, 200 status. |
| Database transient failure | Same partial with "Temporary system error — retry. Your rationale has been preserved." (the rationale stays in the textarea because the dialog stays open.) |

---

## What is NOT in these contracts

- Promote actions for `agent_version` / `task_version` (out of scope per spec).
- Bulk promote (out of scope, constitutionally forbidden for champion regardless).
- Demote / rollback (out of scope; existing admin-side route stands).
- Cross-version (prompt-level) lineage view (out of scope per spec Q5).
- Any JSON response shape; this layer is HTML-only.
