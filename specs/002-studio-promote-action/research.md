# Phase 0 — Research: Studio Promote Action

All five clarification markers in the spec were resolved during `/speckit-clarify` (see `spec.md` § Clarifications). This file pins the remaining plan-level decisions that were deliberately deferred from the spec because they are implementation choices rather than product choices.

---

## 1. Actor identity source

**Decision**: Add a small helper `verity/src/verity/utils/identity.py` exposing `get_studio_actor() -> str` that reads the environment variable `STUDIO_AUTHOR_NAME`, falling back to the literal string `"single-user-mode"`. Studio promote routes call this helper at submit time; the lifecycle service receives the resolved string as `approver_name`. The helper is the single point of replacement when OIDC lands — the route signature does not change.

**Rationale**:
- Constitution Article X states *"Studio runs in `single_user_mode` until the OIDC layer lands."* The helper makes the contract explicit and grep-able.
- The helper is a one-liner; centralizing it now avoids scattering `os.getenv(...)` calls across multiple routes.
- A documented default ensures the audit record is never blank when the env var is unset in dev environments.

**Alternatives considered**:
- *Read the env var directly inside each route* — rejected: duplicates the default string and makes the OIDC migration noisier.
- *Add a request-scope dependency* — rejected: heavier than needed for single-user mode and would change once auth lands anyway, so the abstraction earns nothing today.

---

## 2. Champion name-match semantics

**Decision**: The confirmation field accepts the prompt's `name` field (the parent-prompt identifier, not `name@version_label`). Comparison is **case-sensitive** and applied after stripping leading/trailing whitespace. `version_label` is not part of the confirmation token.

**Rationale**:
- The author is staring at the version-detail page; including `version_label` would force them to look up a value already on screen, which makes the safety check rote rather than deliberate.
- Case sensitivity matches how prompt names are stored and referenced everywhere else in the codebase (`prompt.name` is a citext-free `text` column).
- Stripping outer whitespace is a usability win without weakening the guard (no realistic prompt name has leading/trailing whitespace).

**Alternatives considered**:
- *Match `name@version_label`* — rejected per above; safety theatre.
- *Case-insensitive match* — rejected: prompt names are case-sensitive elsewhere; behaviour should be consistent.
- *Trim all whitespace* — rejected: would let an author paste "demo prompt" against a prompt named "demoprompt" and pass.

---

## 3. Champion acknowledgement copy

**Decision**: The checkbox label is:

> "I understand this version becomes the live production champion. All consumers tracking champion will pick this up on their next call."

The dialog header for the champion transition reads "Promote to **champion** (production)" with the word `champion` styled to match the existing badge.

**Rationale**:
- The copy names the consequence in plain language (Article VI: business vocabulary).
- It specifies *when* the change takes effect ("next call"), which is the question authors ask in user research conversations.
- The header restates the target state so the author cannot misread which dialog they're in.

**Alternatives considered**:
- Generic "I acknowledge this is a production change" — rejected: vague, fails the Article VI clarity test.
- Three separate consequence bullets — rejected: longer copy reduces deliberateness; one sentence per checkbox keeps the safety friction proportionate.

---

## 4. Gate-failure UX (transition legal but blocked by review flags)

**Decision**: When `VALID_TRANSITIONS` allows the transition but `_check_gate_requirements` would refuse it (e.g., `staging → shadow` without `staging_tests_passed`), the Studio routes render the corresponding button **disabled** with a `<title>` tooltip and an `aria-disabled="true"` attribute. The tooltip text comes from a small `verity/governance/lifecycle.py` helper that returns the same string the service would have raised. The submit endpoint still defends against forged requests by re-running the gate check; on forge, it returns `promote_dialog_error.html` with the same human-readable reason.

**Rationale**:
- Article VI: "save handlers never produce stack traces in the UI" — surface the reason inline, not as a 500.
- Re-running the gate check at submit time is server authority. The disabled button is convenience, not enforcement.
- A small helper means the *exact same wording* shows in both the tooltip and the eventual error partial — no drift.

**Alternatives considered**:
- *Hide the button entirely when gates fail* — rejected: hides the path forward. Showing it disabled with a reason teaches the author what to fix.
- *Show the button enabled and let the submit fail* — rejected: wastes a round-trip and breaks the SC-001 30-second target.

---

## 5. History strip placement and refresh strategy

**Decision**: A "History" section renders directly below the version's metadata block on `compose_prompt_detail.html`, scoped to the single version the page is about. On initial page render, the strip is server-side hydrated from `list_approvals_for_prompt_version`. After a successful promote, the same partial is HTMX-swapped in via `hx-get` on the `/history-strip` route — driven off the success response's `hx-trigger` header so the strip update is automatic and not the user's responsibility (SC-003).

**Rationale**:
- One render path means one Jinja partial to maintain (`promote_history_strip.html`).
- Triggering the swap from the success response keeps the dialog flow simple: the dialog closes, the badge updates, the strip updates, all from one `hx-swap-oob` + one `HX-Trigger` header.
- Per spec Q5, the strip is intentionally per-version; a future cross-version lineage view will be a separate slice and a different partial.

**Alternatives considered**:
- *Open the strip in a side drawer / modal* — rejected: hides the audit record the spec explicitly wants visible "next to the version".
- *Poll for updates* — rejected: server-driven HTMX swap is simpler and avoids the polling overhead Article III's "no SPA" rule discourages.

---

## Summary of inputs to Phase 1

| Concern | Resolved |
|---|---|
| FR-003 confirmation form | Both — name-typeback + acknowledgement (spec Q2) |
| FR-003 match semantics | `name` only, case-sensitive, trim-outer (this doc § 2) |
| FR-003 acknowledgement copy | This doc § 3 |
| FR-004 min rationale length | 10 chars after trim (spec Q4) |
| FR-005 identity sourcing | `STUDIO_AUTHOR_NAME` env var (this doc § 1) |
| FR-009 history scope | This version only (spec Q5) |
| FR-012 rationale persistence | Discard on dismiss (spec Q3) |
| Multi-target rendering | One button per legal next state (spec Q1) |
| Gate-failure UX | Disabled button + reason; server re-checks (this doc § 4) |
| Concurrency mechanism | Existing `expected_updated_at` contract (constitution Article II) |

No unresolved `NEEDS CLARIFICATION` items remain. Phase 1 can proceed.
