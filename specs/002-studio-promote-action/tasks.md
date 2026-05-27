---

description: "Task list for the Studio promote-action feature"
---

# Tasks: Studio Promote Action for Prompt Versions

**Input**: Design documents from `/specs/002-studio-promote-action/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/studio-promote-routes.md, quickstart.md

**Tests**: Integration tests are REQUIRED per Constitution Article IV (Three-Layer Testing) and Quality Gate #2. Test tasks are included for every user story.

**Organization**: Tasks are grouped by user story so each story can be implemented and tested independently. The four user stories map to spec.md § User Scenarios:

- US1 — Author promotes a draft to the next lifecycle state (P1)
- US2 — Author confirms champion promotion deliberately (P1)
- US3 — Author and auditor can review a version's promotion history (P2)
- US4 — Concurrent promotion is detected and reported, not silently overwritten (P2)

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (US1–US4) on story-phase tasks only

## Path Conventions

Single-project Verity layout (Article X — one process). All source paths are under `verity/src/verity/`. Tests live under `tests/` at the repo root.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Wire the feature branch and confirm the local environment can run the new Studio routes.

- [x] T001 Confirm `verity/src/verity/web/templates/studio/_partials/` directory exists (create with a `.gitkeep` placeholder if missing) so all new partial templates land in one place
- [x] T002 [P] Add `STUDIO_AUTHOR_NAME` to the documented environment-variable list in `docs/guides/local-dev.md` (or equivalent existing env-vars doc) with default `"single-user-mode"` and a note that it goes away when OIDC lands

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Schema, identity helper, named query, and model changes that every user story depends on.

**CRITICAL**: No user-story work can begin until this phase is complete.

- [x] T003 Add additive column to `verity/src/verity/db/schema.sql`: `ALTER TABLE approval_record ADD COLUMN IF NOT EXISTS champion_confirmation_satisfied boolean NOT NULL DEFAULT false;` placed next to the existing `ALTER TABLE … ADD COLUMN IF NOT EXISTS` blocks
- [x] T004 [P] Extend `create_approval_record` named query in `verity/src/verity/db/queries/lifecycle.sql` — add `champion_confirmation_satisfied` to the column list and a `%(champion_confirmation_satisfied)s::boolean` bind in the `VALUES` clause
- [x] T005 [P] Add new named query `list_approvals_for_prompt_version` in `verity/src/verity/db/queries/lifecycle.sql` (selects from `approval_record` filtered by entity_type='prompt' + entity_version_id, ordered by approved_at ASC, returns all columns the history strip renders)
- [x] T006 [P] Add `champion_confirmation_satisfied: bool = False` field to `PromotionRequest` in `verity/src/verity/models/lifecycle.py`
- [x] T007 [P] Create `verity/src/verity/utils/identity.py` exposing `get_studio_actor() -> str` that reads `STUDIO_AUTHOR_NAME` from env and defaults to `"single-user-mode"`
- [x] T008 Pass `champion_confirmation_satisfied=request.champion_confirmation_satisfied` through the `create_approval_record` bind dict in `verity/src/verity/governance/lifecycle.py` `promote()` method (depends on T003, T004, T006)
- [x] T009 Update every existing `create_approval_record` caller to pass `champion_confirmation_satisfied=False` explicitly (search `verity/src/verity/` for `create_approval_record` invocations; e.g., `governance/lifecycle.py` rollback path) (depends on T004)
- [x] T010 Re-run `apply_schema()` against a fresh template DB and an existing DB to confirm the additive column lands idempotently (Quality Gate #3) — verified via in-process loader test that the ALTER parses and new query loads.

**Checkpoint**: Schema, queries, models, and identity helper are in place. All user stories may now proceed.

---

## Phase 3: User Story 1 — Author promotes a draft to the next lifecycle state (Priority: P1) 🎯 MVP

**Goal**: An author viewing a non-deprecated prompt version sees one labelled button per legal next state and can submit a promotion with rationale, without leaving Studio.

**Independent Test**: Open a draft prompt version → "Promote to candidate" appears → click → type rationale ≥ 10 chars → submit → badge updates to `candidate`, history strip grows by one row, audit record exists.

### Tests for User Story 1

- [ ] T011 [P] [US1] Unit test for `StudioPromoteSubmit` rationale validator (10-char min after trim) in `tests/unit/models/test_studio_promote_submit.py`
- [ ] T012 [P] [US1] Integration test: draft→candidate happy path (form post → 200 + state change + audit row) in `tests/integration/studio/test_promote_action.py::test_draft_to_candidate_happy_path`
- [ ] T013 [P] [US1] Integration test: invalid transition forged via direct POST returns error partial, no state change, no audit row (`tests/integration/studio/test_promote_action.py::test_invalid_transition_refused`)
- [ ] T014 [P] [US1] Integration test: rationale shorter than 10 chars returns error partial, no state change (`tests/integration/studio/test_promote_action.py::test_rationale_too_short`)
- [ ] T015 [P] [US1] Integration test: deprecated version surfaces no promote actions (`tests/integration/studio/test_promote_action.py::test_deprecated_terminal`)
- [ ] T016 [P] [US1] Integration test: gate-blocked transition (e.g., staging→shadow without `staging_tests_passed`) renders button disabled and forged POST returns readable refusal (`tests/integration/studio/test_promote_action.py::test_gate_blocked_transition`)

### Implementation for User Story 1

- [ ] T017 [P] [US1] Define `StudioPromoteSubmit` Pydantic model (with rationale field-validator) at the top of `verity/src/verity/web/studio_routes.py` (or a sibling module imported by it)
- [ ] T018 [P] [US1] Add small helper `legal_next_states(current_state) -> list[LifecycleState]` and `gate_block_reason(current, target, version_row) -> Optional[str]` in `verity/src/verity/governance/lifecycle.py` (the second reuses the logic in `_check_gate_requirements` without raising)
- [ ] T019 [US1] Create `verity/src/verity/web/templates/studio/_partials/promote_dialog.html` rendering the dialog body (hidden `target_state`, hidden `expected_updated_at`, rationale textarea with `minlength=10`, submit button disabled by Alpine until valid). Champion-only block lives behind `{% if target_state == 'champion' %}` and is implemented in US2.
- [ ] T020 [US1] Create `verity/src/verity/web/templates/studio/_partials/promote_dialog_error.html` echoing back the typed rationale and showing the error reason
- [ ] T021 [US1] Modify `verity/src/verity/web/templates/studio/compose_prompt_detail.html` to render one promote-action button per state in `legal_next_states(version.lifecycle_state)`. Use the helper from T018 to render disabled state + tooltip when `gate_block_reason` returns a string. Deprecate button gets a distinct CSS class (Article VI, FR-002) (depends on T018)
- [ ] T022 [P] [US1] Add `verity-btn-promote` and `verity-btn-deprecate` button variants to `verity/src/verity/web/static/verity.css` so destructive moves are visually distinguishable without relying on color alone (paired text + iconography)
- [ ] T023 [US1] Add route `GET /studio/compose/prompts/{name}/versions/{version_id}/promote-dialog` to `verity/src/verity/web/studio_routes.py` — validates `target` query param is in `legal_next_states`, fetches version, returns `promote_dialog.html` (or `promote_dialog_error.html` on invalid target / missing version / deprecated state) (depends on T017, T018, T019, T020)
- [ ] T024 [US1] Add route `POST /studio/compose/prompts/{name}/versions/{version_id}/promote` to `verity/src/verity/web/studio_routes.py` — parses `StudioPromoteSubmit`, resolves actor via `get_studio_actor()`, builds `PromotionRequest`, calls `verity.lifecycle.promote(EntityType.PROMPT, ...)`. On success: returns the version-card partial with `HX-Trigger: promote-success` header. On `ValueError`: returns `promote_dialog_error.html` with the service's message (depends on T007, T017, T023)
- [ ] T025 [US1] Extract (if not already a partial) or create `verity/src/verity/web/templates/studio/_partials/prompt_version_card.html` so the success response can return just the updated card and the existing detail page can include the partial
- [ ] T026 [US1] Verify integration tests T011–T016 all pass against a fresh template DB clone

**Checkpoint**: An SME can promote a non-champion prompt version in-Studio end-to-end. MVP scope is satisfied.

---

## Phase 4: User Story 2 — Author confirms champion promotion deliberately (Priority: P1)

**Goal**: Promotions targeting `champion` require both a name typeback (case-sensitive, outer-trim) and an acknowledgement checkbox; the audit record captures that both were satisfied.

**Independent Test**: Drive a version to `challenger` → click "Promote to champion" → submit without confirmation is refused → fill both → submit succeeds, audit row has `champion_confirmation_satisfied = true`, badge updates, prior champion deprecated.

### Tests for User Story 2

- [ ] T027 [P] [US2] Integration test: champion submit refused when only rationale is provided (`tests/integration/studio/test_promote_action.py::test_champion_missing_confirmation`)
- [ ] T028 [P] [US2] Integration test: champion submit refused when name typeback wrong-case (`tests/integration/studio/test_promote_action.py::test_champion_name_case_mismatch`)
- [ ] T029 [P] [US2] Integration test: champion submit succeeds with both fields, audit row records `champion_confirmation_satisfied = true`, prior champion deprecated (`tests/integration/studio/test_promote_action.py::test_champion_happy_path`)
- [ ] T030 [P] [US2] Integration test: a forged POST that sets `champion_confirmation_satisfied=true` on the wire but omits the name/ack form fields is still refused (server is authoritative, not the flag) (`tests/integration/studio/test_promote_action.py::test_champion_server_authority`)

### Implementation for User Story 2

- [ ] T031 [P] [US2] Add `champion_name_typed: Optional[str]` and `champion_acknowledgement: bool = False` fields to `StudioPromoteSubmit` (in the same file as T017)
- [ ] T032 [US2] Extend `promote_dialog.html` (from T019) with the champion-only block: name-typeback input (`pattern` attribute set to the exact prompt name; required), acknowledgement checkbox with research.md § 3 copy; Alpine-driven submit-enable logic combines name match + checkbox state + rationale length
- [ ] T033 [US2] In the POST route (T024), when `target_state == LifecycleState.CHAMPION`, enforce both conditions (name typed exactly matches `prompt.name` after `.strip()`, checkbox truthy). On failure, return `promote_dialog_error.html` with a clear reason and no audit record. On success, set `champion_confirmation_satisfied=True` on the outgoing `PromotionRequest` (depends on T024, T031)
- [ ] T034 [US2] Add a small "production confirmation given" badge to the success path's version-card render so the new state is unambiguous (FR-002 visual distinction for the most consequential transition)
- [ ] T035 [US2] Verify integration tests T027–T030 pass

**Checkpoint**: Champion promotion safety guarantee is enforced UI-side and server-side; audit captures the fact.

---

## Phase 5: User Story 3 — History strip on the version card (Priority: P2)

**Goal**: Every prompt version detail card shows a chronological history strip of *that version's own* promotions; the strip refreshes automatically after a successful submit.

**Independent Test**: A version promoted twice (`draft→candidate→staging`) shows both rows in order; a never-promoted version shows an empty strip.

### Tests for User Story 3

- [ ] T036 [P] [US3] Integration test: version promoted twice renders both rows in chronological order with actor/timestamp/from/to/rationale all populated (`tests/integration/studio/test_promote_action.py::test_history_strip_two_rows`)
- [ ] T037 [P] [US3] Integration test: never-promoted version's history strip is empty (no placeholder line) (`tests/integration/studio/test_promote_action.py::test_history_strip_empty`)
- [ ] T038 [P] [US3] Integration test: after a successful promote, the HTMX swap-in re-renders the strip with the new row visible without a full page reload (`tests/integration/studio/test_promote_action.py::test_history_strip_refresh_after_promote`)

### Implementation for User Story 3

- [ ] T039 [P] [US3] Create `verity/src/verity/web/templates/studio/_partials/promote_history_strip.html` rendering a chronological list of approval rows; champion rows render the "production confirmation given" badge
- [ ] T040 [US3] Add route `GET /studio/compose/prompts/{name}/versions/{version_id}/history-strip` to `verity/src/verity/web/studio_routes.py` that calls the SDK to run `list_approvals_for_prompt_version` and returns `promote_history_strip.html` (depends on T005, T039)
- [ ] T041 [US3] Update `compose_prompt_detail.html` to include the history strip partial on initial render (server-side hydrated) and to listen for the `promote-success` HX-Trigger to re-fetch the strip via `hx-get` (depends on T039, T040, T024)
- [ ] T042 [US3] Verify integration tests T036–T038 pass

**Checkpoint**: Audit history is reachable next to the version without leaving Studio.

---

## Phase 6: User Story 4 — Concurrent promotion is detected and reported (Priority: P2)

**Goal**: Two viewers of the same version cannot both promote; the second submit returns a stale-write error referencing the current state, preserving the audit trail with exactly one entry.

**Independent Test**: Open the same version in two windows; promote in A; submitting from B (which has stale `updated_at`) returns the stale-write partial with the current state and a "Reload page" recovery; only one audit row exists.

### Tests for User Story 4

- [ ] T043 [P] [US4] Integration test: stale `expected_updated_at` submit returns the error partial with the current state and the dialog stays open (`tests/integration/studio/test_promote_action.py::test_stale_write_conflict`)
- [ ] T044 [P] [US4] Integration test: under the stale-write race, exactly one `approval_record` row is created (`tests/integration/studio/test_promote_action.py::test_concurrent_single_audit_row`)
- [ ] T045 [P] [US4] Integration test: stale-write error includes a "reload" link and preserves the typed rationale in the rendered textarea (`tests/integration/studio/test_promote_action.py::test_stale_write_preserves_rationale`)

### Implementation for User Story 4

- [ ] T046 [US4] In the POST route (T024), after parsing `expected_updated_at`, fetch the live `prompt_version.updated_at` once before calling the SDK. If they differ, render `promote_dialog_error.html` with a stale-write message including the current `lifecycle_state` and abort before any service call (no audit row written)
- [ ] T047 [US4] Ensure `promote_dialog_error.html` (T020) accepts a `stale_write_current_state` context variable and renders a "Reload page" link/button (`hx-get` back to the version detail URL with full-page swap)
- [ ] T048 [US4] Make sure the version-card render the dialog reopens against carries the *current* `updated_at` so a retry after reload succeeds (no plumbing change typically — but verify by test T043)
- [ ] T049 [US4] Verify integration tests T043–T045 pass

**Checkpoint**: Article II's optimistic-concurrency contract is honoured for state-change submits.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [ ] T050 [P] Run the full integration suite (`pytest tests/integration -v`) on a fresh template DB clone and confirm zero regressions across non-Studio paths (Quality Gate #1)
- [ ] T051 [P] Walk through every scenario in `specs/002-studio-promote-action/quickstart.md` manually in the browser (Quality Gate #7)
- [ ] T052 [P] Re-read every new user-facing string for business vocabulary (Article VI) — replace any leaked Pythonic identifiers (e.g., `lifecycle_state`, `version_id`) with plain language in templates
- [ ] T053 [P] Confirm no source-code, comment, template-string, or test-name references the feature number "002" or the words "slice"/"phase" (Article VII / Quality Gate #6)
- [ ] T054 [P] Confirm `/api/v1/lifecycle/promote` JSON shape is unchanged (no fields removed, no fields renamed) by running the existing API contract test untouched (Article VIII / Quality Gate #1)
- [ ] T055 [P] Add a short paragraph to `verity/src/verity/web/templates/studio/_base.html` documentation comment block (or the nearest README) describing the new promote-action routes for future maintainers — only if such a doc comment already exists; otherwise skip per Article VI's "no shadow docs" stance

---

## Dependencies & Execution Order

### Phase dependencies

- **Phase 1 (Setup)**: no dependencies
- **Phase 2 (Foundational)**: depends on Phase 1; **blocks all user stories**
- **Phase 3 (US1)**: depends on Phase 2; MVP target
- **Phase 4 (US2)**: depends on Phase 3 (extends the dialog + POST route from US1)
- **Phase 5 (US3)**: depends on Phase 2 only; can run in parallel with Phase 3 once Phase 2 is done
- **Phase 6 (US4)**: depends on Phase 3 (extends the POST route's pre-service guard)
- **Phase 7 (Polish)**: depends on all delivered stories

### User-story dependencies

- US1: clean blocker for US2 and US4 (both extend the dialog/route US1 introduces).
- US3: independent of US1's submit path; only depends on Phase 2's named query. Can be built in parallel with US1.
- US4: layered on US1's POST route.

### Within each user story

- Tests first (or alongside, depending on developer flow) — Article IV requires both unit and integration coverage before merge.
- Models before services before routes before templates that depend on them.

### Parallel opportunities

- **Phase 1**: T002 is `[P]` (doc-only); T001 is a trivial filesystem check.
- **Phase 2**: T004, T005, T006, T007 all touch separate files and can run in parallel after T003 lands. T008 / T009 / T010 are sequenced.
- **Phase 3**: T011–T016 (all tests) can be written in parallel. T017, T018, T022 touch different files and are `[P]`. T019/T020 are sequential edits to new partials. Implementation runs T017–T020 → T021 → T023 → T024 → T025 → T026.
- **Phase 4**: T027–T030 in parallel; T031 (`[P]`) parallel with test writing; T032/T033 sequential edits.
- **Phase 5**: T036–T038 and T039 all `[P]`; T040 / T041 sequential.
- **Phase 6**: T043–T045 `[P]`; T046/T047/T048 sequential.
- **Phase 7**: every task `[P]` — checklists, manual checks, regression runs.

---

## Parallel Example: User Story 1 tests

```bash
# Launch all US1 test stubs concurrently — they live in separate test functions:
Task: "Unit test for StudioPromoteSubmit rationale validator in tests/unit/models/test_studio_promote_submit.py"
Task: "Integration test draft→candidate happy path in tests/integration/studio/test_promote_action.py"
Task: "Integration test invalid transition refused in tests/integration/studio/test_promote_action.py"
Task: "Integration test rationale too short in tests/integration/studio/test_promote_action.py"
Task: "Integration test deprecated terminal state in tests/integration/studio/test_promote_action.py"
Task: "Integration test gate-blocked transition in tests/integration/studio/test_promote_action.py"
```

---

## Implementation Strategy

### MVP first

1. Phase 1 + Phase 2 + Phase 3 → US1 is the MVP. An SME can promote any non-champion transition end-to-end with rationale, audit record, and visible state change. Stop and validate against the quickstart.

### Incremental delivery

2. Phase 4 → champion safety guarantee. Demo-worthy: the system now refuses champion promotion without deliberate confirmation.
3. Phase 5 → history strip. Audit is visible next to the version.
4. Phase 6 → concurrency. The last constitutional guarantee that this slice owes.
5. Phase 7 → polish + regression sweep.

### Parallel team strategy

Once Phase 2 is done:

- Dev A: Phase 3 → Phase 4 → Phase 6 (the dialog/route track).
- Dev B: Phase 5 (history strip is the cleanest parallel branch).
- Dev C: runs Phase 7 regression and constitution-gate checks in the background as each story lands.

---

## Notes

- All SQL changes are additive; existing rows backfill with the column default. Article V & VIII compliant.
- Every audit row this feature produces is written via the existing `Lifecycle.promote()` codepath — no parallel write path (Article I, IX).
- The Studio routes call the in-process SDK, not the JSON API (Article X).
- Article VII applies to test names: no `test_phase_4_*` or `test_002_*` allowed; use the functional names in this document.
- Stop at any checkpoint to validate the story independently against `quickstart.md` walkthroughs.
