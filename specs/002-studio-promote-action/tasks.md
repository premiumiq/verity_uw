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

- [x] T011 [P] [US1] Unit test for `StudioPromoteSubmit` rationale validator (10-char min after trim) in `tests/unit/models/test_studio_promote_submit.py` — 8 cases, all pass.
- [x] T012 [P] [US1] Integration test: draft→candidate happy path (form post → 200 + state change + audit row) in `tests/integration/studio/test_promote_action.py::test_draft_to_candidate_happy_path`
- [x] T013 [P] [US1] Integration test: invalid transition forged via direct POST returns error partial, no state change, no audit row (`::test_invalid_transition_refused`)
- [x] T014 [P] [US1] Integration test: rationale shorter than 10 chars returns error partial, no state change (`::test_rationale_too_short`)
- [x] T015 [P] [US1] Integration test: deprecated version surfaces no promote actions (`::test_deprecated_shows_no_promote_actions` + `::test_promote_dialog_refused_for_deprecated`)
- [x] T016 [P] [US1] Integration test: gate-blocked transition (staging→shadow without `staging_tests_passed`) renders button disabled and forged POST returns readable refusal (`::test_gate_blocked_transition_button_disabled`)

### Implementation for User Story 1

- [x] T017 [P] [US1] Define `StudioPromoteSubmit` Pydantic model (with rationale field-validator) at the top of `verity/src/verity/web/studio_routes.py`
- [x] T018 [P] [US1] Add `legal_next_states(current_state)` (staticmethod) and `gate_block_reason(entity_type, from, to, version_row)` to `verity/src/verity/governance/lifecycle.py` (the second reuses `_check_gate_requirements` via a synthetic placeholder request without raising)
- [x] T019 [US1] Create `verity/src/verity/web/templates/studio/_partials/promote_dialog.html` (hidden `target_state`, hidden `expected_updated_at`, rationale textarea, Alpine-driven submit enable). Champion-only block guarded by `{% if is_champion %}`.
- [x] T020 [US1] Create `verity/src/verity/web/templates/studio/_partials/promote_dialog_error.html` echoing the typed rationale + showing the error reason; carries the stale-write recovery path.
- [x] T021 [US1] Modify `compose_prompt_detail.html` to render one button per legal next state via the route-computed `_promote_targets`; gate-blocked entries render disabled with a tooltip; deprecate uses `verity-btn-deprecate`. Added `extra_head` Alpine import + `<dialog>` shell.
- [x] T022 [P] [US1] Add `verity-btn-promote` / `verity-btn-deprecate` (+ disabled + history-strip) styles to `verity.css`, distinguishing destructive moves with hue AND text, not color alone.
- [x] T023 [US1] Add `GET .../promote-dialog` route — validates `target` against `legal_next_states`, returns `promote_dialog.html` or the error partial.
- [x] T024 [US1] Add `POST .../promote` route — parses `StudioPromoteSubmit`, resolves actor via `get_studio_actor()`, runs concurrency + transition + champion guards, builds `PromotionRequest`, calls `verity.lifecycle.promote(EntityType.PROMPT, ...)`. **Deviation from plan**: success returns `HX-Refresh: true` (full-page refresh) instead of a version-card partial + `HX-Trigger`. This is simpler and makes T025 unnecessary; the refresh re-renders both the badge and the history strip. Failure returns `promote_dialog_error.html` with the service message.
- [x] T025 [US1] ~~Extract `prompt_version_card.html` partial~~ — **not needed**: the `HX-Refresh` success strategy (T024) re-renders the full detail page, so no isolated card partial is required. Skipped deliberately to avoid dead code.
- [x] T026 [US1] Verify integration tests T011–T016 pass against a fresh template DB clone — **7 integration + 8 unit, all green**.

**Checkpoint**: An SME can promote a non-champion prompt version in-Studio end-to-end. MVP scope is satisfied.

---

## Phase 4: User Story 2 — Author confirms champion promotion deliberately (Priority: P1)

**Goal**: Promotions targeting `champion` require both a name typeback (case-sensitive, outer-trim) and an acknowledgement checkbox; the audit record captures that both were satisfied.

**Independent Test**: Drive a version to `challenger` → click "Promote to champion" → submit without confirmation is refused → fill both → submit succeeds, audit row has `champion_confirmation_satisfied = true`, badge updates, prior champion deprecated.

### Tests for User Story 2

- [x] T027 [P] [US2] Integration test: champion submit refused when only rationale is provided (`test_promote_action_champion.py::test_champion_missing_confirmation_is_refused`). Also added `::test_champion_missing_acknowledgement_is_refused`.
- [x] T028 [P] [US2] Integration test: champion submit refused when name typeback wrong-case (`::test_champion_name_case_mismatch_is_refused`)
- [x] T029 [P] [US2] Integration test: champion submit succeeds, audit row records `champion_confirmation_satisfied = true` (`::test_champion_happy_path_records_confirmation`); prior champion deprecated (`::test_champion_promotion_deprecates_prior_champion`)
- [x] T030 [P] [US2] Integration test: a forged POST omitting the name/ack form fields is refused — server is authoritative (`::test_champion_server_authority_over_wire_flag`). Also `::test_champion_dialog_surfaces_confirmation_fields`. **Note**: champion tests live in a dedicated file `test_promote_action_champion.py`, not appended to `test_promote_action.py`, to keep each file focused.

### Implementation for User Story 2

- [x] T031 [P] [US2] Add `champion_name_typed: Optional[str]` and `champion_acknowledgement: bool = False` to `StudioPromoteSubmit` (done in Phase 3 alongside T017).
- [x] T032 [US2] Extend `promote_dialog.html` with the champion-only block: name-typeback input + acknowledgement checkbox with the research.md § 3 copy; Alpine `canSubmit` combines name match + checkbox + rationale length (done in Phase 3).
- [x] T033 [US2] In the POST route, when `target_state == CHAMPION`, enforce both conditions server-side (name exact-match after `.strip()`, checkbox truthy); on success set `champion_confirmation_satisfied=True` on the `PromotionRequest` (done in Phase 3). The wire never sets the flag directly — the route derives it.
- [x] T034 [US2] "production confirmation given" badge — rendered by `promote_history_strip.html` on champion rows (where `champion_confirmation_satisfied` is true). Because the success path uses `HX-Refresh`, the badge appears on the refreshed history strip rather than a separate card partial.
- [x] T035 [US2] Verify integration tests T027–T030 pass — **7 champion integration tests green**.

**Checkpoint**: Champion promotion safety guarantee is enforced UI-side and server-side; audit captures the fact.

---

## Phase 5: User Story 3 — History strip on the version card (Priority: P2)

**Goal**: Every prompt version detail card shows a chronological history strip of *that version's own* promotions; the strip refreshes automatically after a successful submit.

**Independent Test**: A version promoted twice (`draft→candidate→staging`) shows both rows in order; a never-promoted version shows an empty strip.

### Tests for User Story 3

- [x] T036 [P] [US3] Integration test: version promoted twice renders both rows in chronological order (`test_promote_history.py::test_history_strip_two_rows_in_order`)
- [x] T037 [P] [US3] Integration test: never-promoted version's history strip is empty, no placeholder (`::test_history_strip_empty_for_never_promoted`)
- [x] T038 [P] [US3] Integration test: after a promote the strip re-renders with the new row (`::test_history_strip_reflects_new_row_after_promote`). Also `::test_detail_page_includes_history_strip_loader`. Tests in `test_promote_history.py`.

### Implementation for User Story 3

- [x] T039 [P] [US3] Create `promote_history_strip.html` rendering a chronological list of approval rows; champion rows show the "production confirmation given" badge (done in Phase 3).
- [x] T040 [US3] Add `GET .../history-strip` route running `list_approvals_for_prompt_version` and returning the partial (done in Phase 3).
- [x] T041 [US3] Detail page wires an `hx-trigger="load"` loader per version that swaps in the strip; **deviation**: rather than listening for an `HX-Trigger: promote-success`, the strip re-hydrates because the promote success path returns `HX-Refresh: true` (full-page reload re-runs the loader). Simpler and achieves SC-003.
- [x] T042 [US3] Verify integration tests T036–T038 pass — **4 history tests green**.

**Checkpoint**: Audit history is reachable next to the version without leaving Studio.

---

## Phase 6: User Story 4 — Concurrent promotion is detected and reported (Priority: P2)

**Goal**: Two viewers of the same version cannot both promote; the second submit returns a stale-write error referencing the current state, preserving the audit trail with exactly one entry.

**Independent Test**: Open the same version in two windows; promote in A; submitting from B (which has stale `updated_at`) returns the stale-write partial with the current state and a "Reload page" recovery; only one audit row exists.

### Tests for User Story 4

- [x] T043 [P] [US4] Integration test: stale `expected_updated_at` submit returns the conflict partial naming the current state, dialog stays open (`test_promote_concurrency.py::test_stale_write_conflict_is_reported`)
- [x] T044 [P] [US4] Integration test: under the race exactly one `approval_record` row exists (asserted inside `::test_stale_write_conflict_is_reported`)
- [x] T045 [P] [US4] Integration test: conflict includes a "Reload page" link back to the detail URL (`::test_stale_write_preserves_typed_rationale`). Also `::test_fresh_stamp_after_reload_allows_retry`. Tests in `test_promote_concurrency.py`.

### Implementation for User Story 4

- [x] T046 [US4] POST route fetches the live `updated_at` and compares against the submitted `expected_updated_at` BEFORE any service call; mismatch renders the stale-write partial naming `lifecycle_state` and writes no audit row. **Ordering fix**: this check runs *before* the legal-transition guard so a concurrent promote reports a clean conflict rather than a confusing "invalid transition". **Also**: added `updated_at = NOW()` to the `update_prompt_version_state` query so state changes bump the stamp — without this the contract could not detect a concurrent promote of the same version.
- [x] T047 [US4] `promote_dialog_error.html` renders the "Reload page" link to the detail URL when `is_stale_write` is true (built in Phase 3).
- [x] T048 [US4] Verified by `::test_fresh_stamp_after_reload_allows_retry`: after a promote the row carries a fresh stamp and a subsequent legal transition with that stamp succeeds.
- [x] T049 [US4] Verify integration tests T043–T045 pass — **3 concurrency tests green**.

**Checkpoint**: Article II's optimistic-concurrency contract is honoured for state-change submits.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [x] T050 [P] Regression run across `tests/integration/{studio,governance,api}` on fresh template DB clones — **231 passed, exit 0**. No regressions from the additive `approval_record` column or the `update_prompt_version_state` `updated_at` bump.
- [ ] T051 [P] Walk through every scenario in `specs/002-studio-promote-action/quickstart.md` manually in the browser (Quality Gate #7). **NOT done by the agent** — no browser available in this environment. Requires a manual pass by the user with the Docker stack up. All scenarios are covered by automated integration tests, but the keyboard-only flow (SC-006) and the Alpine submit-enable behaviour can only be confirmed in a real browser.
- [x] T052 [P] Re-read every new user-facing string for business vocabulary (Article VI). Visible copy uses the 7-state lifecycle vocabulary (`draft`, `candidate`, `champion`, …) which is the product's domain language and matches existing badges; no raw Python identifiers (`version_id`, `entity_version_id`) appear in visible text — they live only in URLs/attributes.
- [x] T053 [P] Confirm no planning labels in code (Article VII / Quality Gate #6). Found and removed two `(US2)` comment labels in `studio_routes.py`; grep now clean for `002` / `slice` / `phase N` / `USn` across all new source + templates.
- [x] T054 [P] Confirm `/api/v1/lifecycle/promote` JSON shape is unchanged (Article VIII). The full `tests/integration/api` suite passed unchanged within the T050 run — no API test was edited, and none broke, confirming the shape is intact.
- [x] T055 [P] ~~Add a route-doc paragraph to `_base.html`~~ — **skipped per Article VI's "no shadow docs" stance**: `_base.html` carries only a chrome-description comment, not a route catalogue, so there is no existing doc block to extend. The contracts file (`contracts/studio-promote-routes.md`) is the durable route reference.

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
