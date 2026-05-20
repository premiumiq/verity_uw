"""Pydantic models for the governance intake layer.

These mirror the columns of the `governance.intake*`, `approval_request`,
and `approval_signoff` tables defined in
``verity/src/verity/db/schema_intake.sql``. They are read-shapes — used
for typed return values from the service layer and for inbound JSON
validation in the API and Studio layers.

See docs/architecture/governance-intake.md for the design contract.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, Field


# ── ENUMS ─────────────────────────────────────────────────────
# Mirror the Postgres enum values exactly. Mismatch surfaces at parse
# time rather than at SQL execution time.


class IntakeStatus(str, Enum):
    PROPOSED = "proposed"
    IN_REVIEW = "in_review"
    IMPACT_ASSESSMENT = "impact_assessment"
    APPROVED = "approved"
    IN_BUILD = "in_build"
    LIVE = "live"
    REJECTED = "rejected"
    RETIRED = "retired"


class AIRiskTier(str, Enum):
    MINIMAL = "minimal"
    LIMITED = "limited"
    HIGH = "high"
    UNACCEPTABLE = "unacceptable"


class NAICMateriality(str, Enum):
    MATERIAL = "material"
    NON_MATERIAL = "non_material"


class RequirementKind(str, Enum):
    BUSINESS = "business"
    FUNCTIONAL = "functional"
    NON_FUNCTIONAL = "non_functional"
    COMPLIANCE = "compliance"


class RequirementStatus(str, Enum):
    DRAFT = "draft"
    APPROVED = "approved"
    IMPLEMENTED = "implemented"
    VERIFIED = "verified"
    DEPRECATED = "deprecated"


class RequirementRelationship(str, Enum):
    IMPLEMENTS = "implements"
    TESTS = "tests"
    MONITORS = "monitors"
    INFORMS = "informs"


class StudioRole(str, Enum):
    BUSINESS_OWNER = "business_owner"
    COMPLIANCE = "compliance"
    LEGAL = "legal"
    MODEL_RISK = "model_risk"
    AI_GOVERNANCE = "ai_governance"
    SECURITY = "security"
    PRIVACY = "privacy"
    ENGINEER = "engineer"
    AUDITOR = "auditor"
    VIEWER = "viewer"


class ApprovalRole(str, Enum):
    """Subset of StudioRole that can sign off on an approval_request."""
    BUSINESS_OWNER = "business_owner"
    COMPLIANCE = "compliance"
    LEGAL = "legal"
    MODEL_RISK = "model_risk"
    AI_GOVERNANCE = "ai_governance"
    SECURITY = "security"
    PRIVACY = "privacy"


class ApprovalDecision(str, Enum):
    APPROVED = "approved"
    REJECTED = "rejected"
    REQUESTED_CHANGES = "requested_changes"
    ABSTAINED = "abstained"


class ApprovalRequestKind(str, Enum):
    INTAKE = "intake"
    RISK_RECLASSIFICATION = "risk_reclassification"
    PROMOTE_CANDIDATE = "promote_candidate"
    PROMOTE_CHAMPION = "promote_champion"
    RETIRE = "retire"


class ArtifactPlanStatus(str, Enum):
    PROPOSED = "proposed"
    IN_PROGRESS = "in_progress"
    REALIZED = "realized"
    CANCELLED = "cancelled"


class LinkedEntityKind(str, Enum):
    """Subset of governance.entity_type relevant to intake links.

    Mirrors the values added to the existing entity_type enum by
    schema_intake.sql plus the original four (agent/task/prompt/tool).
    """
    AGENT = "agent"
    TASK = "task"
    PROMPT = "prompt"
    TOOL = "tool"
    TEST_SUITE = "test_suite"
    GROUND_TRUTH_DATASET = "ground_truth_dataset"


# ── ROLE × RISK-TIER POLICY ────────────────────────────────────
# Which approval roles are required for an intake of a given risk
# tier. Driven by § 4.2 of governance-intake.md and § 4.3 of the
# NAIC Model Bulletin / EU AI Act mapping. Centralised here so the
# service layer and the API layer agree without copy-paste.


REQUIRED_ROLES_BY_RISK_TIER: dict[AIRiskTier, list[ApprovalRole]] = {
    AIRiskTier.UNACCEPTABLE: [],  # auto-rejected; no approvals possible
    AIRiskTier.HIGH: [
        ApprovalRole.BUSINESS_OWNER,
        ApprovalRole.COMPLIANCE,
        ApprovalRole.LEGAL,
        ApprovalRole.MODEL_RISK,
        ApprovalRole.AI_GOVERNANCE,
    ],
    AIRiskTier.LIMITED: [
        ApprovalRole.BUSINESS_OWNER,
        ApprovalRole.COMPLIANCE,
        ApprovalRole.AI_GOVERNANCE,
    ],
    AIRiskTier.MINIMAL: [
        ApprovalRole.BUSINESS_OWNER,
    ],
}


# ── RECORD MODELS ─────────────────────────────────────────────


class Intake(BaseModel):
    """The intake header — one row per business-approved AI use case."""
    id: UUID
    # Owning application — every intake is scoped to a registered
    # application (the consuming product the AI use case is for).
    # `application_id` is the FK; `application_code`/`application_name`
    # are populated by the service-layer JOIN for convenience.
    application_id: Optional[UUID] = None
    application_code: Optional[str] = None
    application_name: Optional[str] = None
    code: str
    title: str
    problem_statement: str
    expected_benefit: str
    in_scope_decisions: Optional[str] = None
    out_of_scope_decisions: Optional[str] = None
    affected_populations: list[str] = Field(default_factory=list)
    business_owner_name: str
    business_owner_email: Optional[str] = None
    requesting_team: Optional[str] = None
    ai_risk_tier: AIRiskTier
    risk_classification_rationale: str
    naic_materiality: NAICMateriality
    status: IntakeStatus = IntakeStatus.PROPOSED
    intake_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    retired_at: Optional[datetime] = None
    effective_date: Optional[date] = None
    next_recertification_due: Optional[date] = None
    created_by: str
    acting_as_role: Optional[StudioRole] = None
    updated_at: Optional[datetime] = None
    notes: Optional[str] = None
    # HITL (human-in-the-loop) strategy captured at intake. Free-text
    # description of how humans review or override AI output, plus the
    # trigger condition (always / confidence < X / sample / exception).
    # Surfaced in compliance reports for canonicals like
    # human_oversight_intervention and use_user_authorization_controls.
    hitl_strategy: Optional[str] = None
    hitl_review_threshold: Optional[str] = None


class IntakeImpactAssessment(BaseModel):
    """Required for intakes with risk tier in (limited, high)."""
    id: UUID
    intake_id: UUID
    version: int = 1
    data_sources: list[dict[str, Any]] = Field(default_factory=list)
    potential_harms: list[dict[str, Any]] = Field(default_factory=list)
    mitigations: list[dict[str, Any]] = Field(default_factory=list)
    fairness_considerations: Optional[str] = None
    privacy_considerations: Optional[str] = None
    human_oversight_plan: Optional[str] = None
    completed_at: Optional[datetime] = None
    completed_by: Optional[str] = None
    notes: Optional[str] = None


class IntakeRequirement(BaseModel):
    """A BR/FR/NFR/compliance requirement under an intake.

    Embeddings (vector(384) BGE-small) and embedding_input_hash exist
    on the row but are not exposed here directly — services emit them
    via update_embedding(). The ``has_embedding`` boolean is a
    convenience for UI rendering.
    """
    id: UUID
    intake_id: UUID
    code: str
    kind: RequirementKind
    statement: str
    acceptance_criteria: Optional[str] = None
    source: Optional[str] = None
    status: RequirementStatus = RequirementStatus.DRAFT
    parent_requirement_id: Optional[UUID] = None
    has_embedding: bool = False
    created_by: str
    acting_as_role: Optional[StudioRole] = None
    updated_at: Optional[datetime] = None


class IntakeEntityLink(BaseModel):
    """A bridge row from an intake (and optionally a requirement) to a registry entity."""
    id: UUID
    intake_id: UUID
    requirement_id: Optional[UUID] = None
    entity_type: LinkedEntityKind
    entity_id: UUID
    relationship: RequirementRelationship = RequirementRelationship.IMPLEMENTS
    created_by: str
    acting_as_role: Optional[StudioRole] = None
    created_at: Optional[datetime] = None


class IntakeArtifactPlan(BaseModel):
    """A proposed registry entity to be built for this intake.

    Auto-generated on intake approval (§ 6 of governance-intake.md);
    engineers may add, edit, or remove rows. ``realized_entity_id``
    is set when an engineer realises this plan into a concrete
    registry row; until then, no registry entity exists for it.
    """
    id: UUID
    intake_id: UUID
    requirement_id: Optional[UUID] = None
    proposed_kind: LinkedEntityKind
    proposed_name: str
    proposed_display_name: str
    proposed_description: Optional[str] = None
    proposed_purpose: Optional[str] = None
    proposed_inputs: dict[str, Any] = Field(default_factory=dict)
    proposed_outputs: dict[str, Any] = Field(default_factory=dict)
    proposed_capability_type: Optional[str] = None  # ``governance.capability_type``; only for tasks
    proposed_materiality_tier: str  # ``governance.materiality_tier`` — high/medium/low
    realized_entity_id: Optional[UUID] = None
    status: ArtifactPlanStatus = ArtifactPlanStatus.PROPOSED
    auto_generated: bool = False
    created_by: str
    acting_as_role: Optional[StudioRole] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ApprovalRequest(BaseModel):
    """One gating event on an intake (intake approval, promotion, retire)."""
    id: UUID
    intake_id: UUID
    kind: ApprovalRequestKind
    target_entity_type: Optional[LinkedEntityKind] = None
    target_entity_id: Optional[UUID] = None
    required_roles: list[ApprovalRole]
    status: str = "pending"  # pending | approved | rejected | withdrawn
    opened_at: Optional[datetime] = None
    opened_by: str
    opened_by_role: Optional[StudioRole] = None
    decided_at: Optional[datetime] = None
    summary: str
    notes: Optional[str] = None


class ApprovalSignoff(BaseModel):
    """One signoff on an approval_request from one approver in one role."""
    id: UUID
    approval_request_id: UUID
    role: ApprovalRole
    approver_name: str
    approver_email: Optional[str] = None
    decision: ApprovalDecision
    comment: Optional[str] = None
    evidence_url: Optional[str] = None
    signed_at: Optional[datetime] = None


# ── REQUEST / RESPONSE SHAPES ─────────────────────────────────


class IntakeCreate(BaseModel):
    """Inbound payload for creating an intake.

    The owning application is required — only registered applications
    can submit intakes. Pass either ``application_code`` (preferred,
    looked up at create time) or ``application_id`` directly.
    """
    application_code: Optional[str] = None
    application_id: Optional[UUID] = None
    code: str
    title: str
    problem_statement: str
    expected_benefit: str
    in_scope_decisions: Optional[str] = None
    out_of_scope_decisions: Optional[str] = None
    affected_populations: list[str] = Field(default_factory=list)
    business_owner_name: str
    business_owner_email: Optional[str] = None
    requesting_team: Optional[str] = None
    # Initial proposed risk tier (final tier set at triage); defaults to
    # 'limited' so the form has a safe non-trivial value at submit time.
    ai_risk_tier: AIRiskTier = AIRiskTier.LIMITED
    risk_classification_rationale: str = "(pending triage)"
    naic_materiality: NAICMateriality = NAICMateriality.NON_MATERIAL
    notes: Optional[str] = None
    hitl_strategy: Optional[str] = None
    hitl_review_threshold: Optional[str] = None


class IntakeTriage(BaseModel):
    """Inbound payload for triaging an intake (AI-Governance action)."""
    ai_risk_tier: AIRiskTier
    naic_materiality: NAICMateriality
    risk_classification_rationale: str


class RequirementCreate(BaseModel):
    code: str
    kind: RequirementKind
    statement: str
    acceptance_criteria: Optional[str] = None
    source: Optional[str] = None
    parent_requirement_id: Optional[UUID] = None


class EntityLinkCreate(BaseModel):
    entity_type: LinkedEntityKind
    entity_id: UUID
    requirement_id: Optional[UUID] = None
    relationship: RequirementRelationship = RequirementRelationship.IMPLEMENTS


class ImpactAssessmentUpdate(BaseModel):
    data_sources: list[dict[str, Any]] = Field(default_factory=list)
    potential_harms: list[dict[str, Any]] = Field(default_factory=list)
    mitigations: list[dict[str, Any]] = Field(default_factory=list)
    fairness_considerations: Optional[str] = None
    privacy_considerations: Optional[str] = None
    human_oversight_plan: Optional[str] = None
    notes: Optional[str] = None
    completed: bool = False  # if True, sets completed_at/by


class ApprovalSignoffCreate(BaseModel):
    role: ApprovalRole
    approver_name: str
    approver_email: Optional[str] = None
    decision: ApprovalDecision
    comment: Optional[str] = None
    evidence_url: Optional[str] = None


class PromotionGateResult(BaseModel):
    """Returned by IntakeService.check_promotion_gate.

    ``allowed=False`` means the lifecycle service must block the
    promotion and surface ``reasons`` in the 409 response.
    """
    allowed: bool
    reasons: list[str] = Field(default_factory=list)
    linked_intakes: list[UUID] = Field(default_factory=list)


# ====================================================================
# PHASE D — BUSINESS CASE ENVELOPE (cost + ROI)
# ====================================================================
# See docs/architecture/governance-intake.md § Phase D.
#
# Estimate scenarios are children of plan rows (one or many; exactly
# one ``is_active=True``). ROI assessments are children of intakes
# with the same scenario pattern. ``intake_cost_envelope`` is the
# locked spend cap, one row per intake.


class PlanEstimate(BaseModel):
    """One scenario for a plan row's cost forecast.

    Multiple scenarios per plan row are allowed (best / expected /
    worst / freeform); the partial unique index in the schema enforces
    exactly one with ``is_active=True``. The active row's effective
    yearly cost (override or formula) feeds the intake cost envelope.
    """
    id: UUID
    plan_id: UUID

    # Scenario identity.
    scenario_label: str = "expected"
    scenario_notes: Optional[str] = None

    # Assumptions — author-supplied.
    proposed_model_id: Optional[UUID] = None
    purpose_text: Optional[str] = None
    expected_input_size_tokens: Optional[int] = None
    expected_output_size_tokens: Optional[int] = None
    expected_invocations_per_year: Optional[int] = None
    peak_multiplier: Decimal = Decimal("1.00")
    seasonality_pattern_text: Optional[str] = None
    expected_tool_call_count: int = 0
    expected_input_file: bool = False
    expected_input_file_avg_kb: Optional[int] = None
    expected_input_file_max_kb: Optional[int] = None

    # Derived — set by IntakeService.compute_plan_estimate.
    cost_estimate_per_invocation_usd: Optional[Decimal] = None
    cost_estimate_yearly_usd: Optional[Decimal] = None
    estimate_basis: Optional[dict[str, Any]] = None

    # Override (mutually present with explanation).
    cost_override_yearly_usd: Optional[Decimal] = None
    cost_override_explanation: Optional[str] = None

    # Activation + audit.
    is_active: bool = True
    created_by: str
    acting_as_role: Optional[StudioRole] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class PlanEstimateCreate(BaseModel):
    """Author-supplied fields for creating a new estimate scenario."""
    scenario_label: str = "expected"
    scenario_notes: Optional[str] = None
    proposed_model_id: Optional[UUID] = None
    purpose_text: Optional[str] = None
    expected_input_size_tokens: Optional[int] = None
    expected_output_size_tokens: Optional[int] = None
    expected_invocations_per_year: Optional[int] = None
    peak_multiplier: Decimal = Decimal("1.00")
    seasonality_pattern_text: Optional[str] = None
    expected_tool_call_count: int = 0
    expected_input_file: bool = False
    expected_input_file_avg_kb: Optional[int] = None
    expected_input_file_max_kb: Optional[int] = None
    make_active: bool = True


class PlanEstimateUpdate(BaseModel):
    """Mutable subset of PlanEstimate. Any field omitted is left as-is."""
    scenario_label: Optional[str] = None
    scenario_notes: Optional[str] = None
    proposed_model_id: Optional[UUID] = None
    purpose_text: Optional[str] = None
    expected_input_size_tokens: Optional[int] = None
    expected_output_size_tokens: Optional[int] = None
    expected_invocations_per_year: Optional[int] = None
    peak_multiplier: Optional[Decimal] = None
    seasonality_pattern_text: Optional[str] = None
    expected_tool_call_count: Optional[int] = None
    expected_input_file: Optional[bool] = None
    expected_input_file_avg_kb: Optional[int] = None
    expected_input_file_max_kb: Optional[int] = None


class EstimateOverrideUpdate(BaseModel):
    """Set or clear the manual yearly-cost override for an estimate.

    Clearing: send ``override_usd=None`` and ``explanation=None``.
    The DB CHECK enforces both NULL or both NOT NULL; the service
    layer validates the same shape before INSERT.
    """
    override_usd: Optional[Decimal] = None
    explanation: Optional[str] = None


class ROIAssessment(BaseModel):
    """Intake-level business case scenario.

    Forrester-TEI-adapted-for-P&C: benefit categories are labour
    savings, loss-ratio improvement, premium uplift, risk avoidance,
    and other. Cost categories pull from the cost envelope plus HITL
    + infrastructure + one-time build. Derived metrics: net annual
    benefit, payback months, NPV at horizon, ROI %.
    """
    id: UUID
    intake_id: UUID

    scenario_label: str = "expected"
    scenario_notes: Optional[str] = None

    # Benefit assumptions.
    labor_hours_saved_per_year: Optional[Decimal] = None
    loaded_labor_cost_per_hour_usd: Optional[Decimal] = None
    annual_premium_in_scope_usd: Optional[Decimal] = None
    loss_ratio_improvement_pp: Optional[Decimal] = None
    submission_volume_per_year: Optional[int] = None
    bind_rate_uplift_pp: Optional[Decimal] = None
    avg_premium_per_bound_usd: Optional[Decimal] = None
    risk_avoidance_yearly_usd: Optional[Decimal] = None
    risk_avoidance_basis: Optional[str] = None
    other_benefit_label: Optional[str] = None
    other_benefit_yearly_usd: Optional[Decimal] = None

    # Cost assumptions.
    ai_spend_yearly_usd: Optional[Decimal] = None
    ai_spend_basis: str = "cost_envelope"  # cost_envelope | manual_override
    hitl_oversight_fte: Optional[Decimal] = None
    hitl_loaded_cost_per_fte_usd: Optional[Decimal] = None
    infrastructure_yearly_usd: Optional[Decimal] = None
    build_cost_one_time_usd: Optional[Decimal] = None

    # Framing.
    horizon_years: Decimal = Decimal("3.0")
    discount_rate_pct: Decimal = Decimal("10.00")

    # Derived.
    labor_savings_yearly_usd: Optional[Decimal] = None
    loss_ratio_savings_yearly_usd: Optional[Decimal] = None
    premium_uplift_yearly_usd: Optional[Decimal] = None
    total_benefit_yearly_usd: Optional[Decimal] = None
    total_run_cost_yearly_usd: Optional[Decimal] = None
    net_annual_benefit_usd: Optional[Decimal] = None
    payback_period_months: Optional[Decimal] = None
    npv_horizon_usd: Optional[Decimal] = None
    roi_pct: Optional[Decimal] = None

    # Activation + lock.
    is_active: bool = True
    locked_at: Optional[datetime] = None
    locked_by: Optional[str] = None
    locked_role: Optional[StudioRole] = None
    approval_request_id: Optional[UUID] = None

    created_by: str
    acting_as_role: Optional[StudioRole] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ROIAssessmentCreate(BaseModel):
    """Author-supplied fields for creating an ROI scenario."""
    scenario_label: str = "expected"
    scenario_notes: Optional[str] = None

    labor_hours_saved_per_year: Optional[Decimal] = None
    loaded_labor_cost_per_hour_usd: Optional[Decimal] = None
    annual_premium_in_scope_usd: Optional[Decimal] = None
    loss_ratio_improvement_pp: Optional[Decimal] = None
    submission_volume_per_year: Optional[int] = None
    bind_rate_uplift_pp: Optional[Decimal] = None
    avg_premium_per_bound_usd: Optional[Decimal] = None
    risk_avoidance_yearly_usd: Optional[Decimal] = None
    risk_avoidance_basis: Optional[str] = None
    other_benefit_label: Optional[str] = None
    other_benefit_yearly_usd: Optional[Decimal] = None

    ai_spend_yearly_usd: Optional[Decimal] = None
    ai_spend_basis: str = "cost_envelope"
    hitl_oversight_fte: Optional[Decimal] = None
    hitl_loaded_cost_per_fte_usd: Optional[Decimal] = None
    infrastructure_yearly_usd: Optional[Decimal] = None
    build_cost_one_time_usd: Optional[Decimal] = None

    horizon_years: Decimal = Decimal("3.0")
    discount_rate_pct: Decimal = Decimal("10.00")

    make_active: bool = True


class ROIAssessmentUpdate(BaseModel):
    """Mutable subset of ROIAssessment. Any field omitted is left as-is."""
    scenario_label: Optional[str] = None
    scenario_notes: Optional[str] = None

    labor_hours_saved_per_year: Optional[Decimal] = None
    loaded_labor_cost_per_hour_usd: Optional[Decimal] = None
    annual_premium_in_scope_usd: Optional[Decimal] = None
    loss_ratio_improvement_pp: Optional[Decimal] = None
    submission_volume_per_year: Optional[int] = None
    bind_rate_uplift_pp: Optional[Decimal] = None
    avg_premium_per_bound_usd: Optional[Decimal] = None
    risk_avoidance_yearly_usd: Optional[Decimal] = None
    risk_avoidance_basis: Optional[str] = None
    other_benefit_label: Optional[str] = None
    other_benefit_yearly_usd: Optional[Decimal] = None

    ai_spend_yearly_usd: Optional[Decimal] = None
    ai_spend_basis: Optional[str] = None
    hitl_oversight_fte: Optional[Decimal] = None
    hitl_loaded_cost_per_fte_usd: Optional[Decimal] = None
    infrastructure_yearly_usd: Optional[Decimal] = None
    build_cost_one_time_usd: Optional[Decimal] = None

    horizon_years: Optional[Decimal] = None
    discount_rate_pct: Optional[Decimal] = None


class CostEnvelope(BaseModel):
    """Locked spend cap for an intake (one row per intake)."""
    id: UUID
    intake_id: UUID
    total_yearly_estimate_usd: Decimal
    upside_pct: Decimal = Decimal("20.00")
    total_yearly_envelope_usd: Decimal
    any_row_override: bool = False
    locked_at: datetime
    locked_by: str
    locked_role: StudioRole
    approval_request_id: Optional[UUID] = None
    notes: Optional[str] = None


class CostEnvelopeSummary(BaseModel):
    """Result of IntakeService.compute_intake_cost_summary.

    Pre-lock view of an intake's cost picture: per-row roll-up,
    ``locked`` is True once an envelope row exists. ``missing_row_codes``
    lists plan rows that have no active estimate AND no override —
    these block envelope lock.
    """
    intake_id: UUID
    total_estimate_usd: Decimal
    upside_pct: Decimal = Decimal("20.00")
    total_envelope_usd: Decimal
    any_override: bool = False
    missing_row_codes: list[str] = Field(default_factory=list)
    locked: bool = False
    locked_envelope: Optional[CostEnvelope] = None


class CostDriftEntityBreakdown(BaseModel):
    """Per-realized-entity breakdown for the drift card."""
    plan_id: UUID
    proposed_kind: str
    proposed_name: str
    realized_entity_id: UUID
    yearly_usd: Decimal
    trailing_30d_usd: Decimal
    trailing_90d_usd: Decimal
    last_invocation_at: Optional[datetime] = None


class CostDrift(BaseModel):
    """Output of IntakeService.compute_actual_drift — one drift row
    plus a per-realized-entity breakdown.
    """
    intake_id: UUID
    intake_code: str
    application_code: Optional[str] = None
    envelope_usd: Optional[Decimal] = None
    estimate_usd: Optional[Decimal] = None
    actual_yearly_usd: Decimal = Decimal("0")
    actual_trailing_30d_usd: Decimal = Decimal("0")
    actual_trailing_90d_usd: Decimal = Decimal("0")
    actual_90d_annualised_usd: Decimal = Decimal("0")
    drift_pct: Optional[Decimal] = None
    drift_status: Optional[str] = None  # within | trending_over | over | None (no envelope yet)
    locked_at: Optional[datetime] = None
    locked_by: Optional[str] = None
    locked_role: Optional[str] = None
    realized_entity_count: int = 0
    last_invocation_at: Optional[datetime] = None
    breakdown: list[CostDriftEntityBreakdown] = Field(default_factory=list)


class QuotaGuidance(BaseModel):
    """Reverse-lookup result: realized agent/task → parent intake's envelope.

    Returned by IntakeService.quota_guidance_for_entity. ``None`` when
    the entity has no plan-row link or its parent intake has no
    locked envelope.
    """
    intake_code: str
    intake_envelope_usd: Decimal
    plan_row_yearly_usd: Optional[Decimal] = None
    peak_multiplier: Optional[Decimal] = None
