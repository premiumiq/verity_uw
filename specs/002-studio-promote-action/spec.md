# Feature Specification: Studio Promote Action for Prompt Versions

**Feature Branch**: `feature/studio-initial` (continuing on existing branch — no sub-branch created)

**Created**: 2026-05-19

**Status**: Draft

**Input**: User description: "Studio: promote-action for prompt versions. Close the edit→promote half of the authoring loop so an SME can move a draft prompt version through the lifecycle entirely within Studio. Roadmap reference: slice A.1 in `specs/001-studio-and-intake-next/spec.md`. Constitution: `.specify/memory/constitution.md` v1.0.0."

---

## Clarifications

### Session 2026-05-20

- Q: When a version's current state has multiple legal next states (including transitions like deprecate), how should the promote action surface them? → A: One labelled button per legal next state ("Promote to staging", "Deprecate", etc.) rendered side-by-side on the card — no target picker, no hidden destructive moves.
- Q: What form should the champion-confirmation step take (FR-003)? → A: Both — the author must type the prompt's name back AND tick an "I understand this becomes the live production champion" acknowledgement; submit is refused unless both are satisfied.
- Q: Should the typed rationale persist if the dialog is dismissed and reopened within the same page load (FR-012)? → A: No — discard on dismiss; every dialog open starts with an empty rationale field.
- Q: What is the minimum acceptable rationale length (FR-004)? → A: Minimum 10 characters after trimming whitespace; no upper bound enforced by the UI.
- Q: What should the on-card history strip show — just this version, or all versions of the prompt (FR-009 / Story 3)? → A: Only the current version's own transitions. Cross-version (prompt-level) lineage is out of scope for this spec.

---

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Author promotes a draft to the next lifecycle state (Priority: P1)

An author has just edited and saved a draft prompt version in Studio. They want to advance it to the next lifecycle state so it begins its journey toward production. Today they have to leave Studio and use the admin UI or run SDK code; this story closes that gap.

**Why this priority**: This is the missing half of the authoring loop. Until an author can promote without leaving Studio, the platform's "SMEs can author and govern AI assets themselves" claim falls down in the demo at the moment promotion is needed. Every other story in this spec depends on this primitive existing.

**Independent Test**: An author opens a draft prompt version, clicks the promote action, types a rationale, and submits. Without leaving Studio, the version's state badge updates to the next state and the action history records who promoted, when, and why. Verifiable by inspection of the page and the underlying approval record.

**Acceptance Scenarios**:

1. **Given** a prompt version in `draft` state and an author viewing the prompt detail page, **When** the author clicks the "Promote to candidate" action and submits a rationale, **Then** the version's state badge shows `candidate`, the action history strip lists a new entry naming the author and the rationale, and the underlying audit record reflects the same.

2. **Given** a prompt version in `candidate` state with all required gates met, **When** the author opens the promote action and submits a rationale, **Then** the next valid state (`staging`) is offered and applied on submit; the audit record is created.

3. **Given** a prompt version in `deprecated` state, **When** the author views its card, **Then** no promote action is shown — `deprecated` is terminal.

---

### User Story 2 — Author confirms champion promotion deliberately (Priority: P1)

When an author promotes a version to `champion`, the system must require an extra deliberate confirmation step. Champion is the state every consumer that tracks champion will now use, so the action has live production impact. The audit record must reflect that the author saw and accepted that impact.

**Why this priority**: Article I of the constitution (Lifecycle Integrity, non-negotiable) demands that champion promotion be a deliberate, single-entity, single-rationale action. Without an explicit confirmation step the action is too easy to fire by accident and the audit trail loses its meaning. P1 because it is a safety guarantee, not a feature.

**Independent Test**: An author attempts to promote a version to `champion`. The action surfaces a confirmation requirement (for example, typing the prompt name back to acknowledge production impact); submitting without satisfying that requirement is refused. Submitting with the requirement satisfied promotes and records the rationale.

**Acceptance Scenarios**:

1. **Given** a prompt version in `challenger` state and an author opening the promote action, **When** the next state would be `champion`, **Then** the promote dialog surfaces a champion-confirmation requirement and a description of the production impact.

2. **Given** the promote dialog with a champion confirmation requirement open, **When** the author submits without satisfying the confirmation, **Then** the system refuses the promotion with a clear explanation and the version stays in its prior state.

3. **Given** the same dialog with the confirmation satisfied and a rationale entered, **When** the author submits, **Then** the version becomes `champion`, the audit record captures the rationale and the fact that champion confirmation was given, and the page reflects the new state.

---

### User Story 3 — Author and auditor can review a version's promotion history (Priority: P2)

Anyone viewing a prompt version's detail card can see the full audit trail of state transitions for that version — who promoted it, when, and the rationale they recorded. This makes the audit record reachable without leaving Studio.

**Why this priority**: Auditability is intrinsic to the platform (constitution Article IX). Surfacing the existing audit record at the point of action turns "we record this somewhere" into "you can see it next to the version". P2 because P1 already creates the records; P3 wouldn't add functional capability — this story makes the records visible.

**Independent Test**: A prompt version that has been promoted at least once shows a history strip listing every promotion: from-state, to-state, who, when, and the rationale. A version that has never been promoted shows an empty or absent history strip.

**Acceptance Scenarios**:

1. **Given** a prompt version that has been promoted twice (`draft → candidate → staging`), **When** the author views the version card, **Then** the history strip lists both transitions in time order with each transition's actor, timestamp, and rationale.

2. **Given** a prompt version that has never been promoted, **When** the author views the version card, **Then** the history strip is empty or absent (no "promotion never happened" line, just no entries).

---

### User Story 4 — Concurrent promotion is detected and reported, not silently overwritten (Priority: P2)

Two authors might have the same version open. If one promotes the version while the other has a stale view, the second author's later attempt must be reported as a conflict — not silently overwrite the audit trail or revert the state.

**Why this priority**: Article II of the constitution (Optimistic Concurrency Contract) extends to state changes, not just field edits. P2 because P1 carries the contract via the same mechanism the existing edit form uses — making it explicit and tested here costs little.

**Independent Test**: Two browser windows show the same draft version. One promotes it to `candidate`. The second window, holding a stale state, attempts to promote — the system reports a stale-write conflict and prompts the user to reload. No second audit record is created; the version's state remains `candidate` (set by the first author).

**Acceptance Scenarios**:

1. **Given** two viewers of the same draft version, **When** one viewer promotes the version, **Then** the other viewer's subsequent promote attempt is refused with a conflict message naming the new state, and no duplicate audit record is created.

2. **Given** a conflict response, **When** the user reloads the page, **Then** the version reflects the current state and the history strip includes the first author's entry.

---

### Edge Cases

- **Invalid transition attempt.** The state machine rejects transitions that aren't in the legal next-state set (for example, `draft → champion` in one hop). The action does not appear in the UI for those transitions; an attempt forged via direct request returns a clear error without changing state.

- **Author identity unavailable.** Until per-user authentication lands, the system uses a single-user-mode identity (an environment-provided author name or a sensible default). The audit record always names the actor; an unknown actor is not acceptable.

- **Missing rationale.** Submitting the promote dialog with an empty rationale is refused with a clear message. The version's state is unchanged.

- **Network failure mid-submit.** If the submit request fails partway, the version's state in the database is unchanged (the underlying transaction is atomic), and the dialog surfaces a retry option without losing the user's typed rationale.

- **Terminal state.** A version in `deprecated` state surfaces no promote action — `deprecated` is terminal.

- **Promotion of a version whose dependencies aren't met.** When the existing state-machine gates refuse a transition (for example, gate flags not yet set), the action either does not appear or surfaces a clear "this transition isn't available because <reason>" message; it never proceeds silently.

---

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST surface one promote action per legal next state on every prompt version whose current lifecycle state has at least one legal next state. Actions are rendered side-by-side on the version's detail card; there is no target-state picker inside the dialog.

- **FR-002**: Each promote action MUST be labelled with the specific target state it would advance to (for example, "Promote to candidate", "Promote to shadow", "Deprecate") so the author knows the outcome before confirming. Destructive or terminal transitions (such as deprecate) MUST be visually distinguishable from forward-lifecycle transitions.

- **FR-003**: When the target state is `champion`, the promote action MUST require an additional deliberate confirmation step beyond the rationale, consisting of BOTH (a) the author typing the prompt's name back into a confirmation field with an exact match, AND (b) ticking an "I understand this becomes the live production champion" acknowledgement checkbox. Submit MUST be refused unless both are satisfied; the audit record MUST capture that both were satisfied at submit time.

- **FR-004**: Submitting the promote action MUST require a rationale of at least 10 characters after leading/trailing whitespace is trimmed. No upper bound is enforced by the UI. Rationales below the minimum are refused with a clear explanation; the version's state is unchanged.

- **FR-005**: Submitting the promote action MUST capture the actor's identity. Until per-user authentication lands, the system uses the configured single-user-mode identity; once auth lands, it uses the session identity.

- **FR-006**: A successful promote action MUST advance the version's lifecycle state, record an audit entry capturing actor + from-state + to-state + rationale + timestamp, and surface the new state in the UI without requiring a manual page reload.

- **FR-007**: The system MUST refuse promote attempts whose target state is not a legal next state for the version's current state. The set of legal transitions is defined by the existing lifecycle state machine and MUST NOT be bypassed by this feature.

- **FR-008**: The system MUST detect when a version's state has changed since the page was loaded. When a stale-state submit reaches the system, it MUST be refused with a clear conflict message, no audit entry MUST be created, and the version's state MUST reflect whatever the concurrent writer left it in.

- **FR-009**: Every prompt version detail card MUST surface a chronological history of *that version's own* promotions — actor, timestamp, from-state, to-state, rationale — without leaving Studio. The strip MUST NOT interleave transitions from other versions of the same prompt; prompt-level (cross-version) lineage is out of scope for this spec.

- **FR-010**: A version in the `deprecated` state MUST NOT show a promote action. The state machine considers `deprecated` terminal.

- **FR-011**: The promote action MUST be reachable by keyboard alone — opening the dialog, entering the rationale, satisfying any confirmation step, and submitting can all be done without a pointer.

- **FR-012**: When the rationale dialog is open, pressing the dialog's dismiss control (or pressing Escape) MUST close the dialog without promoting. The typed rationale MUST be discarded on dismiss; every subsequent open of any promote dialog on the page MUST start with an empty rationale field. (No cross-target or cross-reopen rationale persistence.)

### Key Entities *(include if feature involves data)*

- **Prompt version**: A versioned prompt artifact whose lifecycle state determines whether it is editable (only `draft` is) and whether downstream consumers will pick it up. Attributes relevant to this feature: identity (name + version_label), current lifecycle state, and the last-known modified timestamp used for stale-state detection.

- **Lifecycle transition**: The change from one state to another. Bounded by the existing state machine; this feature does not introduce new transitions, only exposes them via the UI.

- **Audit entry**: A record of one promotion. Captures actor, target version, from-state, to-state, rationale, and timestamp. Already persisted by the existing governance services; this feature reads and writes via those services rather than introducing a parallel record store.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An SME can advance a draft prompt version one state forward in the lifecycle within 30 seconds of opening its detail card, end-to-end (open card → click action → type rationale → submit → see new state), with no need to leave Studio.

- **SC-002**: Champion promotion attempts that lack the deliberate confirmation step have a 0% success rate against an automated regression suite. The audit log never contains a champion transition without the corresponding confirmation flag.

- **SC-003**: 100% of successful promotions appear in the version's history strip on the next render, with actor, timestamp, from-state, to-state, and rationale all populated. No audit entries are missing fields.

- **SC-004**: When two viewers attempt to promote the same version within the same render cycle, exactly one promotion succeeds and the other receives a clear conflict report. The audit log shows exactly one entry. This holds true under 100% of test trials.

- **SC-005**: An invalid transition request (one not allowed by the state machine) does not change the version's state and produces a clear refusal message. 0% of test invocations of invalid transitions result in a state change.

- **SC-006**: The action is fully operable by keyboard. A keyboard-only test covering open / type rationale / satisfy confirmation / submit / read the new state passes end-to-end.

---

## Assumptions

- **Authentication is single-user-mode for this feature.** Per-user authentication and role-based access control are not in scope; an environment-provided author name (or a documented default) is used everywhere actor identity is recorded. When real authentication lands, that field becomes a session lookup with no change to the audit-record shape.

- **The existing lifecycle state machine is the source of truth for legal transitions.** This feature does not redefine the seven-state model or its valid-transition table; it surfaces them.

- **The existing audit-record persistence is the source of truth for promotion history.** This feature reads existing rows and writes new ones via the existing services; no parallel audit store is introduced.

- **The existing optimistic-concurrency stamp shipped with edit endpoints is reused for promotion submits.** A page captures the stamp on render; submit carries it; stale-state submits are detected the same way edits already detect stale-write.

- **Only prompt versions are in scope for this feature.** Configs and tools are unversioned and have no lifecycle to promote. Task and agent versions will gain promote actions when their respective Studio editors arrive in a later slice.

- **Champion confirmation form is fixed by this spec; wording is finalized in the plan.** The mechanism (name-typeback + acknowledgement checkbox, both required) is settled in FR-003. The exact prompt-name match rules (case sensitivity, whether `version_label` is included) and the final acknowledgement label copy are plan-level details.

---

## Dependencies

- The existing **lifecycle-promotion service** (the codepath the admin UI and SDK currently use to record state transitions and approval records) is the substrate this feature depends on. This feature does not duplicate that codepath; it routes user-driven Studio promotions through it.

- The existing **optimistic-concurrency contract** for editable rows is reused for state-change submits. No new concurrency mechanism is introduced.

- The existing **single-user-mode environment variable** (or its successor when auth lands) is the source of actor identity.

- This spec assumes slices A.2 (create-new entities), A.3 (list polish + discard-draft), and A.4 (validate preview) from the roadmap spec at `specs/001-studio-and-intake-next/spec.md` will follow but does not gate on them.

---

## Out of Scope (this spec)

- **Demote / rollback actions.** Reverting a champion back to challenger, or undoing a promotion, is not included. The existing admin UI carries rollback for now; Studio-side rollback can be a later spec.

- **Multi-select / bulk promotion.** Promoting many versions at once is explicitly not in scope. The roadmap spec defers bulk promote to a later Deploy-mode slice with a hard rule that bulk promote MUST NOT be allowed for the champion transition.

- **Diff against current champion.** Showing what the version differs from in the current champion is a Validate-mode or Deploy-mode capability, not part of this spec.

- **Prompt-level (cross-version) lineage view.** A timeline that interleaves transitions across all versions of a prompt is a separate Studio feature and is not in scope here; FR-009 restricts the on-card history strip to the current version.

- **Task version and agent version promotion.** No Studio editor for those versions exists yet; their promote actions arrive with their editors.

- **Promotion-policy-driven auto-promotion.** Out of scope. Phase Govern in the build plan owns this capability.

- **Notifications / approvals workflow beyond the audit record.** Sending notifications to other reviewers, requiring multi-party signoffs, or routing approvals is out of scope. The audit record stands alone as the governance artefact.

- **Real authentication / OIDC.** Tracked separately as a platform-wide dependency.
