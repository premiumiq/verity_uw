<!--
SYNC IMPACT REPORT
==================
Version change: NEW → 1.0.0
Modified principles: N/A (initial ratification)
Added sections:
  - Core Principles (10 articles)
  - Architectural Constraints
  - Quality Gates
  - Governance
Removed sections: none
Templates requiring updates:
  ✅ specs/001-studio-edit-promote-loop/spec.md created alongside
  ⏳ specs/template.md (not yet created — future specs should follow
     the structure used in 001-studio-edit-promote-loop)
Follow-up TODOs: none
-->

# Verity Constitution

The constitution captures the non-negotiable rules and strong defaults
that bind every change to the Verity codebase. Specs, plans, and
implementations check against it; violations must be either justified
in the spec's Complexity Tracking section or rejected before code
lands.

Verity is an AI governance platform for P&C insurance. "Application X
powered by Verity" — Verity is the governance infrastructure, business
apps are consumers. The constitution exists so that as the platform
grows, the safety, auditability, and accountability properties that
make governance meaningful are never quietly traded away for speed.

---

## Core Principles

### Article I — Lifecycle Integrity (NON-NEGOTIABLE)

Versioned entities (`agent_version`, `task_version`, `prompt_version`)
move through the seven-state lifecycle: **draft → candidate → staging
→ shadow → challenger → champion → deprecated**.

**Rules:**
- Only `draft` versions are editable in place. Every state past draft
  is treated as frozen by the SQL layer (`WHERE lifecycle_state =
  'draft'`), the SDK, the API, and the UI. The decision-log replay
  contract depends on this immutability.
- Every state transition records an `approval_record` row with the
  approver's identity, the source and target states, and a rationale.
  No path — script, API, YAML import, or Studio action — may bypass
  this.
- Promotion to `champion` requires a deliberate, single-entity,
  single-rationale action. Bulk promotion, policy-driven
  auto-promotion, and YAML import are forbidden from advancing a
  row into `champion`.
- A draft prompt may only be referenced by other drafts. Promotion
  gates enforce that a candidate cannot reference a non-promoted
  dependency.

**Rationale:** the moment we let drafts and champions blur, the audit
trail stops being trustworthy. The whole governance value
proposition collapses with it.

### Article II — Optimistic Concurrency Contract

Every editable draft row carries an `updated_at` stamp. Every
draft-edit PATCH endpoint accepts an `expected_updated_at` body
field. The SQL UPDATE guard:

```
WHERE id = … AND lifecycle_state = 'draft'
  AND (%(expected_updated_at)s::timestamp IS NULL
       OR updated_at = %(expected_updated_at)s::timestamp)
```

A zero-row return is diagnosed by a follow-up SELECT and surfaced as
one of three responses: `404 not found`, `409` lifecycle conflict, or
`409 stale_write` with the current stamp in the body.

**Rules:**
- `NULL` stamp = no check (legacy callers continue to work).
- Studio editors capture the stamp on read and send it on save.
- Stale-write responses include the current `updated_at` so the UI
  can render a precise "reload to see X's changes" recovery prompt.

**Rationale:** pessimistic locking with heartbeats and force-release
flows is overkill for the user count we serve. The conflict-at-save
model catches every overwrite that matters with a fraction of the
infrastructure.

### Article III — Server-First Rendering

User-facing surfaces are server-rendered Jinja2 templates with HTMX
for partial updates. Alpine.js may be used for purely-client state
(dropdown open/close, modal visibility). No SPA toolchain, no build
pipeline, no client-side data fetching.

**Rules:**
- No React, Vue, Svelte, or similar.
- No TypeScript build step.
- Tailwind via CDN; custom rules in `verity.css`.
- Save handlers return HTML partials, not JSON, when the consumer is
  an HTMX form.

**Rationale:** the team's web-development familiarity is intentionally
limited; the codebase's longevity beats incremental UX gloss. HTMX
gives us 80% of the SPA experience at 10% of the toolchain weight.

### Article IV — Three-Layer Testing

Every change ships with proportionate tests at the layers it touches:

| Layer | Tool | What it covers |
|---|---|---|
| Unit | pytest | Pydantic models, serializers, validators, pure logic. |
| Integration | pytest + per-test cloned DBs | SQL, named queries, lifecycle state machine, API endpoints, Studio HTML routes. |
| Property | pytest + property-style tests | YAML round-trip equivalence, idempotency invariants. |

**Rules:**
- Per-test DB isolation via Postgres template cloning (already in
  place). No shared mutable test state.
- Test names are functional; phase/slice labels are forbidden.
- The full integration suite must pass before any merge.
- New endpoints come with at least one happy-path and one
  failure-path test.

**Rationale:** a stratified pyramid catches regressions cheaply; a
flat suite of integration tests catches them expensively.

### Article V — Plain Tech Stack

The Verity package is built on a deliberately small set of dependencies:

- **Database access:** `psycopg` v3 async. No ORM. No SQLAlchemy. No
  Alembic.
- **SQL:** named queries in `verity/src/verity/db/queries/*.sql`,
  loaded by the connection layer. Never inline SQL in Python files.
- **Models:** Pydantic v2 throughout. No dataclasses or untyped dicts
  on contract boundaries.
- **Web:** FastAPI for routing, Jinja2 for templates.

**Rules:**
- Schema lives in `schema.sql` and supporting `schema_*.sql` files.
  Schema changes use additive `ALTER TABLE … ADD COLUMN IF NOT
  EXISTS` patterns where possible.
- No raw SQL strings in Python files outside of `db.fetch_*_raw`
  helpers used for ad-hoc one-off introspection (e.g., concurrency
  classifier follow-up queries).

**Rationale:** every framework we add is a future migration cost.
Raw SQL is debuggable in psql; ORMs become load-bearing in surprising
places.

### Article VI — Authoring Is for Humans

Studio is the authoring surface for governance officers, UW analysts,
compliance officers, and SMEs — not just engineers.

**Rules:**
- UI vocabulary uses business terms. "Package" not `agent_version`,
  "Vault" not `EDMS`, "library" not "global namespace".
- Clone-to-draft is the universal safety mesh. Non-draft versions
  surface a clone action; in-place edits target only drafts.
- Editing a shared (global) asset surfaces a where-used panel before
  save so the author sees the blast radius.
- Save handlers never produce stack traces in the UI. Errors come
  back as readable partials with a recovery hint.
- Forms are keyboard-navigable. Color is never the sole indicator of
  state.

**Rationale:** if Studio assumes Python literacy, Verity stays an
engineering tool. The whole point of Studio is to make Verity usable
by the people accountable for the AI behaviour.

### Article VII — No Planning Labels in Code

Phase names, slice numbers, sprint markers (`Phase 5`, `FC-1`,
`Slice 4A`, `S0`, `Sub-slice B`, etc.) belong in commit messages and
plan docs only. They never appear in source code, comments,
docstrings, template comments, user-facing template strings, or test
names.

**Rules:**
- When copying from a plan doc into code, strip the prefix.
- This applies retroactively when touching old code — clean up any
  lingering labels in files being edited for other reasons.
- Functional descriptions only: "the optimistic-concurrency contract"
  not "the slice-2 contract".

**Rationale:** labels rot the moment plans move on. The code is read
many more times than it's written; it should read like what it does,
not like a changelog.

### Article VIII — Backward Compatibility in APIs

The `/api/v1/*` surface is contracted. New behaviour is additive.

**Rules:**
- New endpoints, new optional parameters, new response fields: fine.
- Removing endpoints, renaming fields, narrowing accepted inputs:
  requires a v2 namespace and a deprecation window. Not yet
  permitted.
- Schema additions use `ALTER TABLE … ADD COLUMN IF NOT EXISTS` so
  existing databases pick up the column transparently at next
  `apply_schema()`.

**Rationale:** apps powered by Verity (UW demo, future deployments)
read the API. Their breakage cost is much higher than the
convenience of a cleaner v2.

### Article IX — Auditability by Construction

Every governance-significant action leaves a record in the database
without the caller having to remember to log it.

**Rules:**
- State transitions write to `approval_record`.
- AI-assisted authoring calls (when added) write to
  `studio_assist_run`.
- Decision-log writes are produced by the execution engine, not by
  business code.
- "Audit later" is not an acceptable design choice on a new feature
  in the governance schema.

**Rationale:** retroactive auditability is a contradiction in terms.

### Article X — One Process, Two Mounts

Verity Studio and the Admin console share the FastAPI process and
the database. Studio mounts at `/studio/`, Admin at `/admin/`.
Cross-links between them are first-class (Exit Studio button →
Admin Console; Studio section in Admin sidebar).

**Rules:**
- No separate Studio Docker service.
- Both surfaces read the same governance schema. Writes both go
  through the same `/api/v1/*` and SDK paths so audit and lifecycle
  apply uniformly.
- Studio routes call the in-process SDK directly rather than the
  HTTP API for read efficiency, but the SDK and API share validation
  rules.

**Rationale:** a second process is a second deployment, a second
secret store, a second monitoring story. One process keeps the
operational surface honest.

---

## Architectural Constraints

### Data Layer
- All SQL lives in `verity/src/verity/db/queries/*.sql`.
- Schema migrations are additive `ALTER TABLE` / `CREATE VIEW` /
  `CREATE TABLE IF NOT EXISTS` in `schema.sql` and `schema_*.sql`.
  Idempotent on re-apply.
- Two physical databases: `verity_db` (governance, runtime,
  compliance, analytics schemas) and `pas_db` (business data —
  app-owned, Verity-blind).

### Service Layer
- `verity.client.inprocess.Verity` is the SDK facade. Apps and the
  web layer instantiate one per process.
- Governance services live under `verity/governance/*`. The runtime
  engine lives under `verity/runtime/*`.
- Models live under `verity/models/*` (Pydantic v2). Contract models
  (boundary shapes) live under `verity/contracts/*`.

### Web Layer
- `/admin/*` — read-mostly operational console.
- `/studio/*` — authoring + lifecycle UI.
- `/api/v1/*` — JSON REST surface (not mounted as a sub-app; lives
  on the main FastAPI app for OpenAPI visibility).
- Templates extend `base.html` (Admin) or `studio/_base.html`
  (Studio). Shared chrome classes live in `verity.css`.

### Configuration
- Database URLs and API keys come from environment variables. Never
  committed.
- Studio runs in `single_user_mode` until the OIDC layer lands.

---

## Quality Gates

**Before a feature is considered done:**

1. All integration tests pass on a fresh template DB clone.
2. Any new endpoint has at least one happy-path and one failure-path
   integration test.
3. Schema changes have been verified against both a clean
   `apply_schema()` run and an existing-database re-apply.
4. The spec document for the feature lists out-of-scope items
   explicitly so future contributors don't infer scope creep.
5. User-facing strings have been re-read with Article VI in mind:
   business vocabulary, no Pythonic identifiers leaking into the
   page.
6. No planning labels in code (Article VII).
7. The change passes a manual check at the URL it lives at — the
   feature works in a browser, not just in tests.

---

## Governance

### Amendment process
The constitution is the highest-level rule set in the codebase. To
amend:

1. Open a spec under `specs/` describing the change to the
   constitution itself.
2. Increment the version: MAJOR for backwards-incompatible removals
   or principle reversals, MINOR for new articles or substantive
   expansions, PATCH for clarifications and wording.
3. Update the Last Amended date.
4. Update the Sync Impact Report comment at the top of this file.
5. Update any specs and templates whose framing the amendment
   invalidates.

### Compliance review
- Every spec must state which articles it relies on and which (if
  any) it requests a temporary exception to.
- Code review checks each PR against the principles relevant to its
  surface area.
- A change that violates an article without a justified exception is
  rejected, regardless of its other merits.

### Precedence
This constitution supersedes informal practice, README guidance, and
prior spec language. When in doubt, the constitution wins. When the
constitution itself is unclear, the spec under discussion must
either propose an amendment or scope itself narrowly enough to
sidestep the ambiguity.

---

**Version**: 1.0.0  |  **Ratified**: 2026-05-19  |  **Last Amended**: 2026-05-19
