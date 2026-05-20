# Spec 001 — Studio & Intake near-term completion

| Field | Value |
|---|---|
| **Status** | Draft (awaiting approval) |
| **Authors** | Verity engineering |
| **Constitution** | [.specify/memory/constitution.md](../../.specify/memory/constitution.md) v1.0.0 |
| **Predecessors** | [docs/plans/studio-build-plan.md](../../docs/plans/studio-build-plan.md), [docs/architecture/governance-intake.md](../../docs/architecture/governance-intake.md) |
| **Sequencing** | Two parallel streams (Studio A.x and Intake B.x). Slices within each stream are sequenced. |

---

## 1. Context

Verity has two streams of work mid-flight on the `feature/studio-initial` branch:

**Studio.** Slices 1–5 of the build plan have shipped: the four-mode shell, the optimistic-concurrency contract, the where-used view, the YAML round-trip, the `verity` CLI, and Compose-mode editors for prompts (with clone-to-draft), inference configs, and tools. Studio polish (card grid with draft/champion counts, prompts-list state columns, Exit Studio button) is in. What's missing is the second half of the authoring loop: **after editing a draft, an SME has no way to promote it through Studio.** Today the loop is `clone → edit → save → (stuck)`.

**Intake.** Phase A (intake header + impact assessments + plan generation + approval workflow) shipped at commit `b5564ce`. Phase D (business-case envelope — cost forecast and ROI assessment) landed its schemas, models, and a first cut of the Studio UI at commit `319a2e1`. Significant Phase D items are still open: service-layer functions, several JSON API endpoints, a sizing card on each plan row, header-total strip, drift detection wiring, Phase B-extension hooks, and a complete test suite. Phase B (compliance reporting + canonical-requirement bridge) is entirely pending.

This spec sequences the work needed to make both streams ship-ready. It does **not** prescribe the implementation — each slice gets its own `plan.md` and `tasks.md` once approved.

## 2. Why now

Three forcing functions:

1. **Studio is currently half-useful.** The clone-and-edit loop runs in front of stakeholders well; the absence of promotion makes the demo end on "...and now you'd go to the admin UI" — undermining the whole "Studio is for SMEs" pitch.
2. **Intake's business-case story needs Phase D to close.** With locked envelopes and ROI captured at approval, every approved use case carries a defensible forecast. Without them, the intake feature stops short of the "CFO-readable" claim made in the architecture doc.
3. **Both streams touch the same Studio chrome** (the four-mode IA, the `verity-btn` button system, the optimistic-concurrency contract). Doing them in parallel keeps the chrome coherent; doing them serially risks each stream diverging.

## 3. Success criteria

The spec succeeds when **all** of these are demonstrable:

**Studio:**
1. An SME, in Studio alone, can: find a prompt → clone champion → edit the draft → save → promote to candidate → see the approval record. No code, no admin URLs in the flow.
2. An SME can create a brand-new prompt, config, or tool from a list page (today, only edits exist).
3. The same SME can run a draft prompt against the LLM with sample input and read the envelope, all without leaving Studio.
4. Editing remains safe-by-construction: promoted versions surface a clone action, edits to drafts use the optimistic-concurrency contract, where-used surfaces consequences.

**Intake:**
5. An author drafts a plan row, sizes it (model + volume + tool count → estimated yearly USD), and sees a header total on the plan tab. Sponsor authors an ROI scenario via Studio.
6. On approval, the intake's cost envelope and ROI assessment lock to the approved values and surface on the overview tab.
7. Realized agents/tasks carry a "cost guidance" callout tracing back to the intake envelope.
8. A drift card on the intake detail page shows actuals vs. envelope status (within / trending_over / over) once invocation logs exist.

**Both streams:**
9. The full pytest integration suite stays green.
10. No regressions in YAML round-trip property tests.
11. Every new endpoint has at least one happy-path and one failure-path integration test (per Article IV of the constitution).

## 4. Constitution alignment

| Article | How this spec relies on it |
|---|---|
| I. Lifecycle Integrity | Studio's promote action drives existing `lifecycle.promote()`; never bypasses gates. Intake's envelope locks on approval — same callback. |
| II. Optimistic Concurrency | Every editor in scope already follows the `expected_updated_at` contract; Studio's create-new pages set the stamp on first read. |
| III. Server-First Rendering | All Studio UI in this batch is Jinja2 + HTMX. No JS framework introduced. Intake plan-row sizing card uses HTMX for partial recompute. |
| IV. Three-Layer Testing | New per-endpoint tests, integration tests for promote and create flows, property tests for envelope-lock idempotency. |
| V. Plain Tech Stack | All new SQL in `.sql` files. Pydantic v2 throughout. No ORM. |
| VI. Authoring is for Humans | All new forms use business vocabulary; safe-edit guarantees preserved. Persona-aware action gates on Intake (per-role visibility). |
| VII. No Planning Labels in Code | "Slice A.1" / "Phase D.2" stays in this spec and docs only — code uses functional names. |
| VIII. API Backward Compat | Every API addition is new; PATCH endpoints stay backward-compatible. |
| IX. Auditability by Construction | Promotion writes approval_record. Envelope/ROI lock writes the lock rows referencing the triggering approval. |
| X. One Process, Two Mounts | Studio's promote handler calls the in-process SDK; no new mounts. |

No exceptions requested.

## 5. Stream A — Studio: close the loop and beyond

Five slices, sequenced. Each becomes its own `plan.md` and `tasks.md` once approved.

### A.1 — Promote action + approval modal

**Outcome.** A draft (or any pre-champion) version in Compose surfaces a "Promote → next state" button. Clicking it opens an HTMX modal that captures the rationale and writes via the existing `governance.lifecycle.promote()` SDK call. The approval record shows up in the version's history strip.

**In scope:**
- Promote buttons on `compose_prompt_detail.html` (per version), `compose_config_detail.html` (header-only), `compose_tool_detail.html` (header-only).
- Approval modal partial — rationale text required, approver-name pulled from the future session or env var (`single_user_mode`).
- Per-version "Promotion history" expandable section showing `approval_record` rows for that entity.
- New Studio routes: `GET/POST /studio/compose/<kind>/<name>/versions/<id>/promote` (for versioned) and equivalent on header-only kinds.
- Hard guardrail: promotion to `champion` requires confirmation; bulk promote not in scope here (S4 later).

**Out of scope:**
- Diff against current champion (S4 later).
- Multi-select bulk promote.
- Promotion-policy-driven auto-promotion.

**Acceptance:**
- The headline success criterion (#1) demonstrates end-to-end in a browser.
- Tests cover: happy-path promote, gate failure (e.g., champion exists, can't double-promote), rationale-required validation, audit-record correctness.

**Open questions before plan:**
- Should non-draft prompt versions also expose a "Demote to draft" or "Rollback" action? Recommend: no, not in this slice. Rollback lives in the existing admin UI and S4.
- Does promotion of a config (no versioning) make sense at all? Configs don't have lifecycle states. Recommend: no Promote button on configs — the lifecycle is implicit (configs are always live).

### A.2 — Create-new entity flows

**Outcome.** Studio gains "+ New Prompt", "+ New Inference Config", "+ New Tool" buttons on the respective list pages. Clicking opens a creation form; submitting redirects into the edit page for the newly created entity (which starts as a draft for prompts).

**In scope:**
- Three new routes/forms: `GET/POST /studio/compose/<kind>/new`.
- For prompts: creates the header + an initial draft prompt_version. Header fields (`name`, `display_name`, `description`) on the form; first version's content can default to an empty placeholder or be required on this form.
- For configs and tools: creates the row directly with sensible defaults (`active=true`, `transport='python_inprocess'`, etc.).
- Validation: name must match `^[a-z][a-z0-9_]+$`, must be unique. Display name required.
- Form rendering reuses the same field styles as the edit forms.

**Out of scope:**
- Creating agents and tasks (those go through the package editor in A.5).
- Creating data connectors and MCP servers (admin authoring path remains; Studio later).
- Bulk-import via YAML in this slice — `/api/v1/yaml/import` already exists for power users.

**Acceptance:**
- An SME creates a new prompt with name `studio_smoke_prompt`, then immediately edits and promotes it via Studio.
- Duplicate-name attempts surface a clear error in the form.

**Open questions:**
- Should "+ New" be a button on the list page or a card in the Compose landing grid? Recommend: list-page button (less visual weight on the landing).

### A.3 — List polish + discard-draft

**Outcome.** Configs and tools list pages reach feature parity with the prompts list (state-aware columns, consumer counts). Drafts that an author no longer wants can be discarded from Compose.

**In scope:**
- New per-row aggregates for configs and tools: consumer count (from `entity_consumers`), last-modified, plus a flag for "referenced by champion".
- New SQL queries (`list_configs_with_consumer_summary`, `list_tools_with_consumer_summary`) mirroring the prompt query already shipped.
- Discard-draft buttons on prompt detail pages — visible only on draft versions, with confirmation. POST to the existing `DELETE /api/v1/prompts/.../versions/<id>` endpoint, then redirect to the prompt detail page.
- Same discard pattern not applicable to configs/tools (unversioned — delete-entire-row is a heavier action; defer).

**Out of scope:**
- Sortable / filterable columns in the table — defer until the table sizes warrant it.
- Search bar across entities — Studio doesn't need full-text search yet.

**Acceptance:**
- Tools and configs list pages show the same kind of state signal as prompts.
- Discarding a draft on a champion-tracking prompt has no champion consequence (champion remains).

### A.4 — Validate mode: minimal preview pane

**Outcome.** A new screen under `/studio/validate/<kind>/<name>/versions/<id>` lets an author run a draft (or any) version against the LLM with sample input, view the envelope, and save the run as evidence usable on a future promotion.

**In scope:**
- Schema-aware input form built from the entity's `input_schema` (or, for a prompt, the prompt template's `template_variables`).
- "Run" button → calls existing `/api/v1/runs/preview` (or `/run_agent` if preview endpoint not yet present — confirm before plan).
- Rendered output: envelope JSON, tool calls (if any), token / cost summary.
- "Save run as evidence" → writes to existing `validation_run` table tied to the version.
- Single-entity scope; no batch runner in this slice.

**Out of scope:**
- Ground-truth dataset batch runs (S3 of the original plan; later).
- Per-case drill-down across many cases.
- Diff against a reference run.

**Acceptance:**
- An SME can run their freshly-promoted prompt against three sample inputs and confirm it behaves correctly before promoting further.
- Runs tagged `experimental=true`; not counted in production telemetry.

**Open questions:**
- Should the preview endpoint accept an ephemeral `inference_config_override`? The build plan §2.7 says yes — confirm before plan.
- For prompts (no inference_config of their own), what model do we use for preview? Recommend: a `studio_preview` config row seeded specifically for this purpose.

### A.5 — Package editor (S2 from the build plan)

**Outcome.** A four-pane editor for `agent_version` and `task_version` — tree + form + canvas + preview — lets an author compose a full package without code.

**Note.** This is the largest slice by far (~3-4 weeks of work). It's listed here for completeness; will get its own dedicated multi-spec sub-effort once A.1–A.4 land. Not committed in this batch.

## 6. Stream B — Intake Phase D completion

Phase D shipped its schema and a first UI cut at commit `319a2e1`. Five slices remain (matching the granularity in `docs/architecture/governance-intake.md` §10 D.1–D.7). Each becomes a sub-spec under this directory or its own `002-…` spec once approved.

### B.1 — Phase D schema completion + analytics views

**Outcome.** All Phase D tables and analytics views exist and are consistent. Migrations are additive and idempotent on re-apply.

**In scope (matches D.1 in `governance-intake.md`):**
- Verify `intake_artifact_plan_estimate`, `intake_roi_assessment`, `intake_cost_envelope` are at final shape per the spec (column names, CHECK constraints, FKs, scenario-activation invariant).
- Add `analytics.v_intake_actuals` and `analytics.v_intake_cost_drift` views joining `runtime.model_invocation_log` to plan rows via the realized-entity bridge.
- Confirm `application_entity` is **not** modified — quota guidance reads live from envelope.

**Acceptance:**
- `apply_schema()` on a clean DB and on the existing DB both succeed without errors.
- The two analytics views return rows on the seeded demo intake.

### B.2 — Service layer

**Outcome.** All Phase D service-level functions exist on `verity.governance.intake.IntakeService` and are exercised by tests.

**In scope (matches D.2 in `governance-intake.md`):**
- Plan estimates: `upsert_plan_estimate`, `compute_plan_estimate`, `set_estimate_override`, `activate_estimate`.
- Intake-level: `compute_intake_cost_summary`, `lock_cost_envelope`, `compute_actual_drift`, `quota_guidance_for_entity`.
- ROI: `upsert_roi_assessment`, `compute_roi_assessment`, `activate_roi`, `lock_roi_assessment`.
- Lock callbacks wired into the existing intake-approval transaction (same callback that triggers `generate_plan`).

**Acceptance:**
- Tests `test_plan_estimate.py`, `test_cost_envelope.py`, `test_roi_assessment.py`, `test_cost_drift_view.py` (per D.6 in the doc) all pass.
- Lock is auto-fired on approval; refuses when `missing_row_codes` non-empty; non-fatal alert renders on the detail page.

### B.3 — Studio Intake UI completion

**Outcome.** Every Phase D-related card on the intake detail page renders correctly with live data.

**In scope (matches D.3 in `governance-intake.md`):**
- Per-row "AI workload sizing" card on the Plan tab — collapsible, model + sizing + volume + tools → per-invocation and yearly USD.
- Header-total strip on the Plan tab.
- Overview-tab Business-case card (already partially shipped at `319a2e1`; complete the wiring).
- Overview-tab Drift card (post-approval only).
- Realized-entity callout on `agent_detail.html` and `task_detail.html`: "Cost guidance: $X/year (intake **{code}** envelope)".
- Approval-signoff non-blocking notice: "Approving this intake will lock $X/year envelope and ROI of $Y/year, payback N months."

**Acceptance:**
- The seeded demo intake (`uw-bop-eligibility`) renders all four cards with non-trivial values on first load (per D.6's seed extension).
- Persona-gated edits work: only the right persona can edit estimates, locks, ROI scenarios.

### B.4 — JSON API for business case

**Outcome.** A complete `/api/v1/governance/intake/{app_code}/{intake_code}/...` surface for the business-case lifecycle.

**In scope (matches D.4 in `governance-intake.md`):**
- `POST /plan/{plan_id}/estimates`, `PUT .../{estimate_id}`, `POST .../{estimate_id}/activate`, `PUT .../{estimate_id}/override`.
- `GET /cost-summary`, `POST /lock-envelope`, `GET /cost-actuals`.
- `POST /roi-assessments`, `PUT .../{id}`, `POST .../{id}/activate`, `GET /roi-summary`.
- Persona gates per the doc (`edit_plan_estimate`, `edit_roi_assessment`, `lock_envelope`, `view_cost_actuals`).
- New tests: `test_business_case_api.py` (happy paths + persona-gate negatives).

**Acceptance:**
- All endpoints documented in `/docs` (FastAPI OpenAPI).
- Persona gates verified by negative tests.

### B.5 — Phase B groundwork: compliance bridge

**Outcome.** Foundations for compliance reporting on intake — the bridge table, analytics views, and at minimum the schema for the three new report definitions. Studio reports buttons can be a follow-up.

**In scope (selected items from Phase B in `governance-intake.md`):**
- `governance.intake_canonical_link` table.
- `analytics.v_intake`, `analytics.v_intake_requirement`, `analytics.v_intake_approval` views.
- `mart_field` rows registering each new view column (per [AD-CS-004](../../docs/architecture/compliance-stack.md#ad-cs-004)).
- Auto-suggest module: `IntakeService.suggest_canonical_links(intake_id)`.
- Defer the three new report-definition rows + Studio "Generate report" buttons + composer/author code to a follow-up spec (002-…). This slice unblocks them but doesn't ship them.

**Acceptance:**
- The bridge table accepts inserts with the seeded canonical_requirements.
- Auto-suggest returns expected top-5 matches on the demo intake.

### B.6 — Phase C deferred

Items: real auth + RBAC, recertification scheduling, vendor model risk, incident/override linkage, training records, LLM-driven plan generation, SoD enforcement. None in this spec. They unlock once the OIDC layer lands (a separate effort).

## 7. Sequencing recommendation

**Stream A and Stream B are independent.** They touch different surface areas (Studio editors for prompts/configs/tools vs. intake detail pages). Either can lead; both should ship.

For maximum demo impact:

1. **A.1 (Promote action) first.** Smallest, closes the most visible gap, makes Studio end-to-end useful in two demos' time.
2. **B.2 (Intake service layer) second.** Unblocks B.3 and B.4; pure-Python work; tests give us confidence.
3. **A.2 + A.3 in parallel** with B.3 (intake UI). Different files; no merge conflicts.
4. **A.4 (Validate)** + **B.4 (JSON API)** as the next pair. Validate gives demo wow; JSON API consolidates the intake surface.
5. **B.5 (compliance bridge)** as a quieter foundational slice.
6. **A.5 (package editor)** is the big one — sequenced last, gets its own dedicated planning.

If only one stream can be done at a time, **do A first** (Studio loop closure has higher demo leverage). If two engineers are available, run them concurrently.

## 8. Out of scope (this spec, this batch)

- Sub-agent delegation graph in Studio (deferred per stakeholder).
- AI-assisted prompt review / authoring (S5 of the original studio-build-plan).
- DS workbench integration (deferred).
- Studio approvals inbox + audit trail browser (S5 of the original plan, partially provided by per-version history in A.1).
- Real auth / OIDC / SSO (Phase C dependency).
- Vendor model risk + SR 11-7 §V evidence.
- LLM-driven plan generation for intake.
- Studio-side editing of agents and tasks (package editor — explicitly A.5, listed for completeness only).

## 9. Open questions to resolve before slice plans

Each of these blocks a slice's `plan.md` until answered:

1. **A.1:** Should non-promoted versions show a "Demote to draft" action? (Recommend: no.)
2. **A.4:** Does `/api/v1/runs/preview` already exist or do we add it? Confirm against the existing endpoint inventory.
3. **A.4:** What inference_config does the prompt preview use? (Recommend: seed a `studio_preview` row.)
4. **B.3:** The Approval-signoff non-blocking notice — does it use the existing approval modal partial or a new one?
5. **B.4:** Persona-gate copy: when an endpoint refuses, do we surface a generic 403 or a structured "this action requires role X" detail?

These are tactical; they don't change scope, they just affect how slices land.

## 10. Plan documents (to be written per slice)

| Slice | Plan doc | Status |
|---|---|---|
| A.1 — Promote action | `specs/001-studio-and-intake-next/plan-a1-promote.md` | not yet |
| A.2 — Create-new flows | `plan-a2-create-new.md` | not yet |
| A.3 — List polish + discard | `plan-a3-list-polish.md` | not yet |
| A.4 — Validate preview | `plan-a4-validate.md` | not yet |
| A.5 — Package editor | (own multi-spec) | not yet |
| B.1 — Schema completion | `plan-b1-schema.md` | not yet |
| B.2 — Service layer | `plan-b2-service.md` | not yet |
| B.3 — Studio intake UI | `plan-b3-studio.md` | not yet |
| B.4 — JSON API | `plan-b4-api.md` | not yet |
| B.5 — Compliance bridge | `plan-b5-compliance-bridge.md` | not yet |

Each plan doc lists tasks, defines acceptance tests, and notes which constitution articles it relies on. `tasks.md` per slice is the actionable list the implementer follows.

## 11. Approval

Sign-offs needed before any slice plan starts:

- [ ] Engineering: this spec is implementable as scoped.
- [ ] Product: sequencing matches demo / customer priorities.
- [ ] Governance: A.1's promote action and B.2's lock callbacks meet governance integrity bar.
- [ ] Stakeholder: scope and out-of-scope list match expectations.

Once approved, slice plans land in this directory and reference this spec.
