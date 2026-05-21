# Implementation Plan: Studio Promote Action for Prompt Versions

**Branch**: `feature/studio-initial` | **Date**: 2026-05-21 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/002-studio-promote-action/spec.md`

---

## Summary

Close the edit→promote half of the Studio authoring loop by adding an in-Studio promote action for prompt versions. The feature is a thin Studio UI + thin HTMX route layer on top of the existing `verity.governance.lifecycle.Lifecycle.promote()` service. No new state machine, no new audit store: the existing `approval_record` table is the audit substrate, and the existing optimistic-concurrency stamp (`prompt_version.updated_at`) is the stale-write guard.

Five spec clarifications shape the design:

1. **One labelled button per legal next state** rendered on the version card (e.g., "Promote to candidate", "Promote to shadow", "Deprecate"). No target picker in the dialog. Destructive moves (deprecate) are visually distinct.
2. **Champion confirmation requires both** typing the prompt's `name` back AND ticking an acknowledgement checkbox. Submit refused unless both satisfied; both facts captured in the audit record.
3. **Rationale is discarded on dialog dismiss.** Every dialog open starts empty.
4. **Rationale minimum 10 characters after trim**, no upper bound.
5. **History strip shows only this version's transitions** — no cross-version lineage in this slice.

Technical approach: extend `prompt_version`-rendering Studio routes with per-row promote-action buttons, add three new HTMX routes (open dialog / submit promote / render history strip), add one additive column to `approval_record` (`champion_confirmation_satisfied bool not null default false`) so Article IX's "audit by construction" holds for the new confirmation fact, and add one new named SQL query to list a version's approvals in chronological order. Identity comes from a new env var `STUDIO_AUTHOR_NAME` (with documented default `"single-user-mode"`), consistent with Article X / constitution single-user-mode posture.

---

## Technical Context

**Language/Version**: Python 3.11 (project standard; matches `verity/pyproject.toml`).

**Primary Dependencies**: FastAPI, Jinja2, HTMX, Tailwind via CDN, DaisyUI, `psycopg` v3 async, Pydantic v2. No new runtime dependencies.

**Storage**: PostgreSQL (`verity_db`, governance schema). One additive `ALTER TABLE approval_record ADD COLUMN IF NOT EXISTS champion_confirmation_satisfied boolean NOT NULL DEFAULT false`. No new tables.

**Testing**: pytest with per-test cloned template DBs (existing harness). Integration tests for: (a) draft→candidate happy path; (b) champion confirmation refusal/acceptance; (c) stale-state conflict; (d) invalid transition refusal; (e) deprecated terminal state; (f) history-strip rendering; (g) gate-flag failure surfaces readable message. Unit tests for the new Pydantic model `StudioPromoteSubmit`.

**Target Platform**: Linux server (single FastAPI process; Article X).

**Project Type**: Web application (server-rendered Jinja2 + HTMX), Article III compliant.

**Performance Goals**: Promote round-trip (open dialog → submit → see new state) under 1 s on local Docker; SC-001's 30 s end-to-end SME target is dominated by human typing.

**Constraints**:
- No SPA toolchain (Article III).
- No inline SQL outside `db/queries/*.sql` (Article V).
- All state transitions go through `Lifecycle.promote()` (Article I, IX).
- Per-version stale-write detection via `expected_updated_at` (Article II).
- Keyboard-operable; no color-only state cues (Article VI).
- No phase / slice labels in code (Article VII).
- Additive API only on `/api/v1/lifecycle/*` (Article VIII) — Studio HTMX routes live under `/studio/`, so the JSON API stays untouched.

**Scale/Scope**: Demo scale. Tens of prompts, hundreds of versions, single concurrent author typical. Two concurrent authors is the conflict-test ceiling, not a load target.

---

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Article | Relevant? | Compliance |
|---|---|---|
| I — Lifecycle Integrity (NON-NEGOTIABLE) | **Yes** | Pass. All transitions routed through `Lifecycle.promote()`. `deprecated` shows no action. Champion confirmation enforced server-side in addition to UI. Bulk / auto-promote explicitly out of scope. |
| II — Optimistic Concurrency Contract | **Yes** | Pass. `prompt_version.updated_at` captured on detail-card render, sent on promote submit as `expected_updated_at`. Stale-write surfaces as `409 stale_write` rendered into the dialog. |
| III — Server-First Rendering | **Yes** | Pass. Jinja2 partials + HTMX swaps; no JS framework. Alpine.js used only for dialog open/close + checkbox-and-name-match enablement state. |
| IV — Three-Layer Testing | **Yes** | Pass. Plan calls out unit tests on the new Pydantic submit model + integration tests covering happy/refusal/conflict/invalid/terminal/gate-flag. |
| V — Plain Tech Stack | **Yes** | Pass. New SQL goes in `db/queries/lifecycle.sql` (additive named queries) and `schema.sql` (additive `ADD COLUMN IF NOT EXISTS`). Pydantic v2 for `StudioPromoteSubmit`. |
| VI — Authoring Is for Humans | **Yes** | Pass. Button labels are business-vocabulary ("Promote to staging", "Deprecate"). Failures render as readable partials with recovery hint. Forms keyboard-navigable, focus trap inside dialog, color paired with text label. |
| VII — No Planning Labels in Code | **Yes** | Pass. No "slice A.1" / "002-..." strings in code, comments, or template strings. |
| VIII — Backward Compatibility in APIs | **Yes** | Pass. No changes to `/api/v1/*` shapes. New column on `approval_record` is additive and defaulted; existing reads continue to work. |
| IX — Auditability by Construction | **Yes** | Pass. Champion confirmation is captured as a column on `approval_record`, not encoded into rationale text. History strip reads existing rows via a new named query. |
| X — One Process, Two Mounts | **Yes** | Pass. Promote action lives at `/studio/compose/prompts/{name}/versions/{version_id}/promote*`. Calls in-process SDK directly. |

**Outcome**: No violations. Complexity Tracking section omitted.

---

## Project Structure

### Documentation (this feature)

```text
specs/002-studio-promote-action/
├── plan.md              # This file
├── spec.md              # Feature spec (post-clarify)
├── research.md          # Phase 0 output — decisions on identity sourcing, gate-flag UX, dialog mechanics
├── data-model.md        # Phase 1 output — entities touched, new column, named queries
├── quickstart.md        # Phase 1 output — how to test locally
├── contracts/
│   └── studio-promote-routes.md   # Phase 1 output — HTMX route contracts (request/response shapes)
├── checklists/          # Pre-existing (created earlier in this feature dir)
└── tasks.md             # Generated later by /speckit-tasks
```

### Source Code (repository root)

```text
verity/src/verity/
├── db/
│   ├── queries/
│   │   └── lifecycle.sql                 # +named queries: list_approvals_for_prompt_version, create_approval_record (add champion_confirmation_satisfied param)
│   └── schema.sql                        # +ALTER TABLE approval_record ADD COLUMN IF NOT EXISTS champion_confirmation_satisfied bool NOT NULL DEFAULT false
├── governance/
│   └── lifecycle.py                      # promote() signature gains champion_confirmation_satisfied; flows into create_approval_record bind
├── models/
│   └── lifecycle.py                      # PromotionRequest gains champion_confirmation_satisfied: bool = False
├── web/
│   ├── studio_routes.py                  # +3 routes: GET promote dialog, POST submit, GET history strip
│   ├── templates/studio/
│   │   ├── compose_prompt_detail.html    # +promote-action buttons row, +history strip include
│   │   └── _partials/
│   │       ├── promote_dialog.html       # NEW — dialog body returned by GET promote dialog
│   │       ├── promote_dialog_error.html # NEW — stale-write / gate-failure / invalid-rationale partial
│   │       ├── prompt_version_card.html  # (existing or extracted) updated to render promote action row
│   │       └── promote_history_strip.html# NEW — read-only chronological strip
│   └── static/
│       └── verity.css                    # +button variants for deprecate vs promote (visual distinction per FR-002)
└── utils/
    └── identity.py                       # NEW (tiny) — get_studio_actor() reads STUDIO_AUTHOR_NAME, defaults to "single-user-mode"

tests/integration/studio/
└── test_promote_action.py                # NEW — covers all 7 scenarios above
tests/unit/models/
└── test_studio_promote_submit.py         # NEW — rationale length, champion confirmation flags
```

**Structure Decision**: This is a web-application feature inside the existing single-process Verity package (Article X). No new top-level directories; all changes land inside `verity/src/verity/`. Templates extend the existing `studio/_base.html` chrome; static-asset changes are scoped to `verity.css`.

---

## Phase 0 — Research

See [research.md](./research.md). Resolves five plan-level questions raised but not pinned by the spec:

1. **Identity source.** New env var `STUDIO_AUTHOR_NAME`, default `"single-user-mode"`, read via `get_studio_actor()` helper. Single point of replacement when OIDC lands.
2. **Champion name-match semantics.** Case-sensitive, exact `name` field of the prompt; `version_label` is not included (avoids author having to look up the label they're already viewing). Whitespace trimmed before compare.
3. **Acknowledgement copy.** *"I understand this version becomes the live production champion. All consumers tracking champion will pick this up on their next call."*
4. **Gate-failure UX.** When a transition is technically legal per `VALID_TRANSITIONS` but blocked by a gate-requirement flag (e.g., `staging → shadow` without `staging_tests_passed`), the button is rendered disabled with a tooltip explaining the missing condition. The submit endpoint still defends against forged requests.
5. **History strip placement.** Lives below the version metadata block on `compose_prompt_detail.html`, scoped to the active version. Hydrated server-side on initial render; re-fetched as an HTMX swap after a successful promote so SC-003 ("appears on next render") holds.

---

## Phase 1 — Design & Contracts

### Data model

See [data-model.md](./data-model.md).

**Touched tables**:
- `approval_record` — **+1 column**: `champion_confirmation_satisfied boolean NOT NULL DEFAULT false`. Additive, Article V & VIII compliant.

**No changes** to `prompt_version` (its `updated_at` is already the stale-stamp).

**New named queries** (in `db/queries/lifecycle.sql`):
- `list_approvals_for_prompt_version` — returns approvals for one prompt version, ordered by `approved_at ASC`.
- `create_approval_record` — extended bind list (one new param). Article VIII: existing callers pass `False` explicitly.

### Contracts

See [contracts/studio-promote-routes.md](./contracts/studio-promote-routes.md). Three HTMX routes:

| Route | Method | Purpose | Returns |
|---|---|---|---|
| `/studio/compose/prompts/{name}/versions/{version_id}/promote-dialog?target={state}` | GET | Open dialog scoped to one target state | `promote_dialog.html` partial |
| `/studio/compose/prompts/{name}/versions/{version_id}/promote` | POST | Submit promotion; idempotent on conflict | On 2xx: full version card + history-strip swap. On stale/gate/invalid: `promote_dialog_error.html` partial inside the open dialog. |
| `/studio/compose/prompts/{name}/versions/{version_id}/history-strip` | GET | Read-only history strip (used for HTMX swap-in after a successful submit) | `promote_history_strip.html` partial |

JSON API (`/api/v1/lifecycle/promote`) is unchanged. Studio routes call the in-process SDK directly (Article X).

### Agent context update

The CLAUDE.md block between `<!-- SPECKIT START -->` / `<!-- SPECKIT END -->` is updated to point at this plan. (No such markers exist in `CLAUDE.md` today; this step is a no-op for this feature — recorded here so future plans know to add markers when the convention is introduced.)

---

## Post-Design Constitution Re-check

After Phase 1 design, all ten articles still pass with no new violations introduced. The additive schema column, the SDK-level capture of `champion_confirmation_satisfied`, and the Studio-only HTMX routes preserve every constitution gate.

---

## Complexity Tracking

*No violations to justify — section intentionally empty.*
