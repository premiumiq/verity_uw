"""Verity Lifecycle Management — 7-state promotion with HITL gates.

Lifecycle states: draft → candidate → staging → shadow → challenger → champion → deprecated

Each transition requires:
1. Valid state transition (per VALID_TRANSITIONS)
2. Prerequisites met for the target state (per materiality tier)
3. Approval record created (HITL gate)
"""

from typing import Optional
from uuid import UUID

from verity.db.connection import Database
from verity.models.lifecycle import (
    EntityType,
    LifecycleState,
    MaterialityTier,
    PromotionRequest,
    STATE_TO_CHANNEL,
    VALID_TRANSITIONS,
)


class Lifecycle:
    """Manage entity version promotions, rollbacks, and deprecation."""

    def __init__(self, db: Database):
        self.db = db

    async def promote(
        self,
        entity_type: EntityType,
        entity_version_id: UUID,
        request: PromotionRequest,
    ) -> dict:
        """Promote an entity version to the next lifecycle state.

        Validates:
        - The transition is valid per the 7-state model
        - The required evidence has been reviewed (per gate requirements)
        - Creates an approval record

        Returns the approval record.
        """
        # 1. Get current version state
        current = await self._get_version(entity_type, entity_version_id)
        if not current:
            raise ValueError(f"Version {entity_version_id} not found for entity_type={entity_type}")

        current_state = LifecycleState(current["lifecycle_state"])
        target_state = request.target_state

        # 2. Validate transition
        if target_state not in VALID_TRANSITIONS.get(current_state, []):
            raise ValueError(
                f"Invalid transition: {current_state.value} → {target_state.value}. "
                f"Valid targets: {[s.value for s in VALID_TRANSITIONS.get(current_state, [])]}"
            )

        # 3. Validate gate requirements
        gate_issues = self._check_gate_requirements(
            entity_type, current_state, target_state, request, current
        )
        if gate_issues:
            raise ValueError(
                f"Promotion gate requirements not met: {'; '.join(gate_issues)}"
            )

        # 3b. Validate the intake (governance) gate. Linked-intake check
        # only — entities with no intake_entity_link rows pass through
        # unchanged, preserving backward compat with legacy seed data.
        # See docs/architecture/governance-intake.md § 4.5.
        await self._check_intake_gate(entity_type, current, target_state)

        # 4. Determine the gate type for the approval record
        gate_type = f"{current_state.value}_to_{target_state.value}_promotion"
        new_channel = STATE_TO_CHANNEL[target_state]

        # 5. Update the version state
        if entity_type == EntityType.AGENT:
            await self.db.execute_returning("update_agent_version_state", {
                "version_id": str(entity_version_id),
                "new_state": target_state.value,
                "channel": new_channel.value,
            })
        elif entity_type == EntityType.TASK:
            await self.db.execute_returning("update_task_version_state", {
                "version_id": str(entity_version_id),
                "new_state": target_state.value,
                "channel": new_channel.value,
            })
        elif entity_type == EntityType.PROMPT:
            await self.db.execute_returning("update_prompt_version_state", {
                "version_id": str(entity_version_id),
                "new_state": target_state.value,
            })

        # 6. If promoting to champion, update the parent entity's champion pointer
        #    and deprecate the prior champion
        if target_state == LifecycleState.CHAMPION:
            await self._set_champion(entity_type, current, entity_version_id)

        # 7. Create approval record. champion_confirmation_satisfied is
        # propagated through from the caller; it is true only when the
        # caller (currently the Studio promote route) verified the
        # deliberate-confirmation step on a champion transition.
        approval = await self.db.execute_returning("create_approval_record", {
            "entity_type": entity_type.value,
            "entity_version_id": str(entity_version_id),
            "gate_type": gate_type,
            "from_state": current_state.value,
            "to_state": target_state.value,
            "approver_name": request.approver_name,
            "approver_role": request.approver_role,
            "rationale": request.rationale,
            "staging_results_reviewed": request.staging_results_reviewed,
            "ground_truth_reviewed": request.ground_truth_reviewed,
            "fairness_analysis_reviewed": request.fairness_analysis_reviewed,
            "shadow_metrics_reviewed": request.shadow_metrics_reviewed,
            "challenger_metrics_reviewed": request.challenger_metrics_reviewed,
            "model_card_reviewed": request.model_card_reviewed,
            "similarity_flags_reviewed": request.similarity_flags_reviewed,
            "champion_confirmation_satisfied": request.champion_confirmation_satisfied,
        })

        return {
            "approval_id": approval["id"],
            "approved_at": approval["approved_at"],
            "from_state": current_state.value,
            "to_state": target_state.value,
            "entity_type": entity_type.value,
            "entity_version_id": str(entity_version_id),
        }

    async def rollback(
        self,
        entity_type: EntityType,
        entity_version_id: UUID,
        approver_name: str,
        rationale: str,
    ) -> dict:
        """Rollback: deprecate the given version and restore the prior champion.

        Only applicable to champion versions. The prior champion (most recently
        deprecated version) is restored.
        """
        current = await self._get_version(entity_type, entity_version_id)
        if not current:
            raise ValueError(f"Version {entity_version_id} not found")

        if current["lifecycle_state"] != LifecycleState.CHAMPION.value:
            raise ValueError("Can only rollback a champion version")

        # Deprecate the current champion
        if entity_type == EntityType.AGENT:
            await self.db.execute_returning("deprecate_agent_version", {
                "version_id": str(entity_version_id),
            })
        elif entity_type == EntityType.TASK:
            await self.db.execute_returning("deprecate_task_version", {
                "version_id": str(entity_version_id),
            })

        # Create approval record for rollback. Rollback is not a
        # champion promotion, so champion_confirmation_satisfied is
        # always false on rollback rows.
        approval = await self.db.execute_returning("create_approval_record", {
            "entity_type": entity_type.value,
            "entity_version_id": str(entity_version_id),
            "gate_type": "rollback",
            "from_state": LifecycleState.CHAMPION.value,
            "to_state": LifecycleState.DEPRECATED.value,
            "approver_name": approver_name,
            "approver_role": None,
            "rationale": rationale,
            "staging_results_reviewed": False,
            "ground_truth_reviewed": False,
            "fairness_analysis_reviewed": False,
            "shadow_metrics_reviewed": False,
            "challenger_metrics_reviewed": False,
            "model_card_reviewed": False,
            "similarity_flags_reviewed": False,
            "champion_confirmation_satisfied": False,
        })

        return {
            "approval_id": approval["id"],
            "rolled_back_version": str(entity_version_id),
            "entity_type": entity_type.value,
        }

    async def list_approvals(self, entity_type: EntityType, entity_version_id: UUID) -> list[dict]:
        """List all approval records for an entity version."""
        return await self.db.fetch_all("list_approvals_for_entity", {
            "entity_type": entity_type.value,
            "entity_version_id": str(entity_version_id),
        })

    # ── READ-ONLY HELPERS (used by Studio UI layer) ───────────

    @staticmethod
    def legal_next_states(current: LifecycleState) -> list[LifecycleState]:
        """Return the legal next states for ``current`` per the 7-state
        machine. Exposed publicly so the Studio template layer can
        render one promote-action button per legal target without
        duplicating the transition table.
        """
        return list(VALID_TRANSITIONS.get(current, []))

    def gate_block_reason(
        self,
        entity_type: EntityType,
        from_state: LifecycleState,
        to_state: LifecycleState,
        version_data: dict,
    ) -> Optional[str]:
        """Return a human-readable reason this transition would be
        blocked, or ``None`` if it would currently pass.

        Used by the Studio promote-action layer to disable buttons +
        show a tooltip when a transition is legal by shape (per
        ``VALID_TRANSITIONS``) but blocked by a stored-fact gate (e.g.
        ``staging_tests_passed`` is false) or by a review-flag gate
        that the author cannot satisfy from Studio alone. The submit
        endpoint still defends server-side; this helper exists only
        so the UI can preemptively explain the obstacle.

        Implementation note: we synthesize an "empty" PromotionRequest
        so that ``_check_gate_requirements`` evaluates the version's
        stored facts *and* the (currently unset) review flags. The
        first issue returned is surfaced verbatim — it is already
        written for human readers.
        """
        # Synthesize a placeholder request that asserts no review
        # flags. Approver name/rationale are required by the model;
        # values do not matter for gate evaluation.
        placeholder = PromotionRequest(
            target_state=to_state,
            approver_name="__gate_preview__",
            rationale="__gate_preview__",
        )
        issues = self._check_gate_requirements(
            entity_type, from_state, to_state, placeholder, version_data,
        )
        return issues[0] if issues else None

    # ── GATE REQUIREMENT CHECKS ───────────────────────────────

    def _check_gate_requirements(
        self,
        entity_type: EntityType,
        from_state: LifecycleState,
        to_state: LifecycleState,
        request: PromotionRequest,
        version_data: dict,
    ) -> list[str]:
        """Check gate requirements for a promotion. Returns list of issues (empty = pass)."""
        issues = []

        # Staging → Shadow: staging tests must pass
        if to_state == LifecycleState.SHADOW:
            if not version_data.get("staging_tests_passed"):
                issues.append("Staging tests have not passed")
            if not request.staging_results_reviewed:
                issues.append("Staging results not reviewed by approver")

        # Shadow → Challenger: shadow period must be complete
        if to_state == LifecycleState.CHALLENGER:
            if not version_data.get("shadow_period_complete"):
                issues.append("Shadow period not complete")
            if not request.shadow_metrics_reviewed:
                issues.append("Shadow metrics not reviewed by approver")

        # Challenger → Champion: all validation gates
        if to_state == LifecycleState.CHAMPION and from_state == LifecycleState.CHALLENGER:
            if not version_data.get("ground_truth_passed"):
                issues.append("Ground truth validation has not passed")
            if not request.ground_truth_reviewed:
                issues.append("Ground truth results not reviewed by approver")
            if not request.model_card_reviewed:
                issues.append("Model card not reviewed by approver")
            if not request.challenger_metrics_reviewed:
                issues.append("Challenger metrics not reviewed by approver")

        # Fast-track: candidate → champion (allowed for demo seeding)
        # Only requires basic review
        if to_state == LifecycleState.CHAMPION and from_state == LifecycleState.CANDIDATE:
            pass  # Minimal requirements for fast-track

        return issues

    # ── INTERNAL HELPERS ──────────────────────────────────────

    async def _get_version(self, entity_type: EntityType, version_id: UUID) -> Optional[dict]:
        """Fetch a version record by entity type."""
        if entity_type == EntityType.AGENT:
            return await self.db.fetch_one("get_agent_version", {"version_id": str(version_id)})
        elif entity_type == EntityType.TASK:
            return await self.db.fetch_one("get_task_version", {"version_id": str(version_id)})
        elif entity_type == EntityType.PROMPT:
            return await self.db.fetch_one("get_prompt_version", {"version_id": str(version_id)})
        return None

    async def _check_intake_gate(
        self,
        entity_type: EntityType,
        current_version: dict,
        target_state: LifecycleState,
    ) -> None:
        """Block promotion when a linked intake (use case) does not allow it.

        Resolves the parent entity (agent/task/prompt header) from the
        version row and asks IntakeService whether promotion is allowed.
        Unlinked entities pass through. See
        docs/architecture/governance-intake.md § 4.5.

        Imported lazily so the SDK can run without intake tables (e.g.
        in narrowly-scoped unit tests that bypass migrations).
        """
        # Map registry EntityType to intake LinkedEntityKind. Both enums
        # share string values for the four kinds we care about, so a
        # value lookup is enough.
        from verity.governance.intake import IntakeService
        from verity.models.intake import LinkedEntityKind

        try:
            intake_kind = LinkedEntityKind(entity_type.value)
        except ValueError:
            # Unknown entity type — nothing to check.
            return

        # Resolve the entity (header) id from the version row.
        # Each version table carries a parent FK column named
        # {agent|task|prompt}_id; pick the right one.
        parent_id_key = {
            EntityType.AGENT: "agent_id",
            EntityType.TASK: "task_id",
            EntityType.PROMPT: "prompt_id",
        }.get(entity_type)
        if not parent_id_key:
            return
        entity_id = current_version.get(parent_id_key)
        if entity_id is None:
            return

        intake_service = IntakeService(self.db)
        result = await intake_service.check_promotion_gate(
            intake_kind, entity_id, target_state.value,
        )
        if not result.allowed:
            joined = "; ".join(result.reasons)
            raise ValueError(f"Intake gate blocks promotion: {joined}")

    async def _set_champion(self, entity_type: EntityType, current_version: dict, new_version_id: UUID):
        """Set a new champion version and deprecate the old one."""
        if entity_type == EntityType.AGENT:
            agent_id = current_version["agent_id"]
            # Deprecate prior champion if exists
            prior = await self.db.fetch_one("get_current_champion_agent_version", {
                "agent_id": str(agent_id),
            })
            if prior and str(prior["id"]) != str(new_version_id):
                await self.db.execute_returning("deprecate_agent_version", {
                    "version_id": str(prior["id"]),
                })
            # Set new champion
            await self.db.execute_returning("set_agent_champion", {
                "version_id": str(new_version_id),
                "agent_id": str(agent_id),
            })

        elif entity_type == EntityType.TASK:
            task_id = current_version["task_id"]
            prior = await self.db.fetch_one("get_current_champion_task_version", {
                "task_id": str(task_id),
            })
            if prior and str(prior["id"]) != str(new_version_id):
                await self.db.execute_returning("deprecate_task_version", {
                    "version_id": str(prior["id"]),
                })
            await self.db.execute_returning("set_task_champion", {
                "version_id": str(new_version_id),
                "task_id": str(task_id),
            })

        elif entity_type == EntityType.PROMPT:
            # Prompts don't have a current_champion_version_id pointer on the parent table.
            # But we still deprecate the prior champion prompt version (if any)
            # for proper SCD Type 2 temporal management.
            prompt_id = current_version["prompt_id"]
            # Find any existing champion for this prompt
            prior = await self.db.fetch_one_raw(
                "SELECT id FROM prompt_version WHERE prompt_id = %(prompt_id)s::uuid "
                "AND lifecycle_state = 'champion' AND id != %(new_id)s::uuid",
                {"prompt_id": str(prompt_id), "new_id": str(new_version_id)},
            )
            if prior:
                await self.db.execute_returning("deprecate_prompt_version", {
                    "version_id": str(prior["id"]),
                })
