# Phase 1 — Data Model

This feature is overwhelmingly read-from / write-through an existing schema. Only one additive column is introduced.

---

## Entities

### `prompt_version` (existing — unchanged)

Read by the Studio routes to render the version card and decide which promote actions are legal.

Relevant fields (no schema changes):

| Field | Type | Role in this feature |
|---|---|---|
| `id` | uuid | Path parameter `{version_id}` in all promote routes. |
| `prompt_id` | uuid | FK to parent `prompt`. |
| `lifecycle_state` | text | Drives which `Promote to <X>` / `Deprecate` buttons render. |
| `updated_at` | timestamptz | The optimistic-concurrency stamp (Article II). Captured on page render, echoed on submit as `expected_updated_at`. |
| `name` (via join to `prompt`) | text | Source of the champion confirmation token. |

### `approval_record` (existing — **+1 column**)

The audit substrate for every promotion. New column:

| Field | Type | Role |
|---|---|---|
| `champion_confirmation_satisfied` | `boolean NOT NULL DEFAULT false` | True iff the champion-confirmation step (name typeback + acknowledgement checkbox) was satisfied at submit time. For non-champion transitions, always `false`. Required by FR-003 and Article IX (audit by construction — do not encode in `rationale`). |

Existing fields used by this feature (no shape changes):

| Field | Type | Role |
|---|---|---|
| `id` | uuid | Audit record primary key. |
| `entity_type` | text | Always `"prompt"` for this feature. |
| `entity_version_id` | uuid | The promoted version's id. |
| `gate_type` | text | `{from_state}_to_{to_state}_promotion` per existing convention. |
| `from_state`, `to_state` | text | Rendered in the history strip. |
| `approver_name` | text | Resolved via `get_studio_actor()` (research.md § 1). |
| `approver_role` | text nullable | NULL in single-user mode. |
| `rationale` | text | Min length 10 after trim (FR-004). |
| `approved_at` | timestamptz | Server-side default; rendered in history strip. |

---

## Schema migration

Single additive statement, appended to `verity/src/verity/db/schema.sql` (next to the other `ALTER TABLE … ADD COLUMN IF NOT EXISTS` blocks):

```sql
ALTER TABLE approval_record
    ADD COLUMN IF NOT EXISTS champion_confirmation_satisfied boolean NOT NULL DEFAULT false;
```

Idempotent on re-apply (Article V). The `NOT NULL DEFAULT false` lets existing rows backfill safely.

---

## Named queries (in `verity/src/verity/db/queries/lifecycle.sql`)

### `create_approval_record` — **modified bind list**

Existing query gains one `%(champion_confirmation_satisfied)s::boolean` bind in the `VALUES` clause. The column list grows by one entry. Per Article VIII, all existing call sites must pass the parameter explicitly; they all pass `False` (only the new Studio promote path passes `True` when the confirmation was satisfied).

### `list_approvals_for_prompt_version` — **new**

```sql
-- name: list_approvals_for_prompt_version
-- Returns every approval_record row for a single prompt version,
-- chronologically ordered for rendering in the version's history strip.
SELECT
    id,
    gate_type,
    from_state,
    to_state,
    approver_name,
    approver_role,
    rationale,
    champion_confirmation_satisfied,
    approved_at
FROM approval_record
WHERE entity_type = 'prompt'
  AND entity_version_id = %(version_id)s::uuid
ORDER BY approved_at ASC;
```

---

## Pydantic models

### `verity/src/verity/models/lifecycle.py` — `PromotionRequest` (existing — **+1 field**)

```python
class PromotionRequest(BaseModel):
    target_state: LifecycleState
    approver_name: str
    approver_role: Optional[str] = None
    rationale: str
    staging_results_reviewed: bool = False
    ground_truth_reviewed: bool = False
    fairness_analysis_reviewed: bool = False
    shadow_metrics_reviewed: bool = False
    challenger_metrics_reviewed: bool = False
    model_card_reviewed: bool = False
    similarity_flags_reviewed: bool = False
    champion_confirmation_satisfied: bool = False  # NEW
```

Defaulted to `False` so existing callers compile-and-run without code changes (Article VIII).

### `verity/src/verity/web/studio_routes.py` — `StudioPromoteSubmit` (new)

```python
class StudioPromoteSubmit(BaseModel):
    target_state: LifecycleState
    rationale: str
    expected_updated_at: Optional[datetime] = None
    # Champion-only fields. Validated server-side on champion transitions:
    champion_name_typed: Optional[str] = None
    champion_acknowledgement: bool = False

    @field_validator("rationale")
    @classmethod
    def _rationale_min_len(cls, v: str) -> str:
        trimmed = v.strip()
        if len(trimmed) < 10:
            raise ValueError("Rationale must be at least 10 characters after trimming whitespace.")
        return trimmed
```

The route validates `champion_*` fields conditionally on `target_state == LifecycleState.CHAMPION`. The lifecycle service then sees a fully populated `PromotionRequest` (rationale validated; flag set).

---

## State transitions referenced (no changes)

This feature exposes — does not redefine — the existing `VALID_TRANSITIONS` table from `verity/src/verity/models/lifecycle.py`:

```
draft       → [candidate]
candidate   → [staging, champion, deprecated]
staging     → [shadow, deprecated]
shadow      → [challenger, deprecated]
challenger  → [champion, deprecated]
champion    → [deprecated]
deprecated  → []
```

The Studio UI renders one button per target in each row above. `deprecated` shows zero buttons (FR-010).

---

## Validation rules (consolidated)

| Rule | Source | Enforced at |
|---|---|---|
| Rationale ≥ 10 chars after trim | spec FR-004 / Q4 | `StudioPromoteSubmit.rationale` validator + integration test. |
| Target state in legal next set | spec FR-007 / constitution Art. I | `Lifecycle.promote()` (existing) — Studio reuses it. |
| Champion requires name typeback + ack | spec FR-003 / Q2 | Route handler (pre-service guard) and service (`PromotionRequest.champion_confirmation_satisfied` must be `True` when `to_state == champion`). |
| Stale-state rejection | spec FR-008 / constitution Art. II | SQL UPDATE guard on `prompt_version` (existing pattern) extended into the promote path. |
| Deprecated has no actions | spec FR-010 | Template renders zero buttons when `VALID_TRANSITIONS[state] == []`. |
| Identity captured | spec FR-005 | `get_studio_actor()` called at submit time; result passed as `approver_name`. |
