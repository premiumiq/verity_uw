-- ============================================================
-- INTAKE QUERIES
--
-- Named queries for the governance intake layer:
--   intake, intake_impact_assessment, intake_requirement,
--   intake_entity_link, intake_artifact_plan,
--   approval_request, approval_signoff
--
-- See verity/src/verity/db/schema_intake.sql for the schema and
-- docs/architecture/governance-intake.md for the design contract.
-- ============================================================


-- ── INTAKE: CREATE / READ / UPDATE ───────────────────────────

-- name: insert_intake
INSERT INTO governance.intake (
    application_id,
    code, title, problem_statement, expected_benefit,
    in_scope_decisions, out_of_scope_decisions, affected_populations,
    business_owner_name, business_owner_email, requesting_team,
    ai_risk_tier, risk_classification_rationale, naic_materiality,
    status, created_by, acting_as_role, notes,
    hitl_strategy, hitl_review_threshold
) VALUES (
    %(application_id)s,
    %(code)s, %(title)s, %(problem_statement)s, %(expected_benefit)s,
    %(in_scope_decisions)s, %(out_of_scope_decisions)s, %(affected_populations)s,
    %(business_owner_name)s, %(business_owner_email)s, %(requesting_team)s,
    %(ai_risk_tier)s, %(risk_classification_rationale)s, %(naic_materiality)s,
    %(status)s, %(created_by)s, %(acting_as_role)s, %(notes)s,
    %(hitl_strategy)s, %(hitl_review_threshold)s
)
RETURNING *;


-- name: get_intake_by_code
-- Joined to governance.application so the service / API layer can show
-- the owning application's code + display name without an extra hop.
-- Path-scoped: requires both application_code AND intake_code because
-- two applications can each have their own intake with the same code.
SELECT i.*,
       a.name         AS application_code,
       a.display_name AS application_name
FROM governance.intake i
JOIN governance.application a ON a.id = i.application_id
WHERE a.name = %(application_code)s
  AND i.code = %(code)s;


-- name: probe_intake_code_in_app
-- Existence probe used by IntakeService._next_unique_code to find a
-- non-colliding slug within an application before insert. Returns the
-- intake row if a row already exists with this (application_id, code),
-- NULL otherwise. Cheap — index hits the intake_app_code_key.
SELECT id
FROM governance.intake
WHERE application_id = %(application_id)s
  AND code = %(code)s;


-- name: get_intake_by_id
SELECT i.*,
       a.name         AS application_code,
       a.display_name AS application_name
FROM governance.intake i
JOIN governance.application a ON a.id = i.application_id
WHERE i.id = %(id)s;


-- name: list_intakes
SELECT
    i.id, i.code, i.title, i.status, i.ai_risk_tier, i.naic_materiality,
    i.business_owner_name, i.business_owner_email, i.requesting_team,
    i.intake_at, i.approved_at, i.retired_at, i.created_by, i.updated_at,
    a.name         AS application_code,
    a.display_name AS application_name
FROM governance.intake i
JOIN governance.application a ON a.id = i.application_id
ORDER BY
    CASE status
        WHEN 'proposed' THEN 0
        WHEN 'in_review' THEN 1
        WHEN 'impact_assessment' THEN 2
        WHEN 'approved' THEN 3
        WHEN 'in_build' THEN 4
        WHEN 'live' THEN 5
        WHEN 'rejected' THEN 6
        WHEN 'retired' THEN 7
    END,
    intake_at DESC;


-- name: list_intakes_filtered
-- Optional filters; each param can be NULL to skip its filter.
-- Explicit ::text casts on the IS NULL probes so Postgres can deduce
-- the parameter type even when only the IS-NULL branch is provided.
SELECT
    i.id, i.code, i.title, i.status, i.ai_risk_tier, i.naic_materiality,
    i.business_owner_name, i.business_owner_email, i.requesting_team,
    i.intake_at, i.approved_at, i.retired_at, i.created_by, i.updated_at,
    a.name         AS application_code,
    a.display_name AS application_name
FROM governance.intake i
JOIN governance.application a ON a.id = i.application_id
WHERE
    (%(status)s::text IS NULL
        OR i.status = %(status)s::governance.intake_status)
    AND (%(ai_risk_tier)s::text IS NULL
        OR i.ai_risk_tier = %(ai_risk_tier)s::governance.ai_risk_tier)
    AND (%(business_owner_email)s::text IS NULL
        OR i.business_owner_email = %(business_owner_email)s)
    AND (%(application_code)s::text IS NULL
        OR a.name = %(application_code)s)
ORDER BY i.intake_at DESC;


-- name: update_intake_mutable
-- Updates only mutable fields. Uses COALESCE so callers can pass NULL
-- to leave a field unchanged. Keeps risk-tier / status / lifecycle
-- timestamps OUT of this query — those move via dedicated transitions.
UPDATE governance.intake SET
    title = COALESCE(%(title)s, title),
    problem_statement = COALESCE(%(problem_statement)s, problem_statement),
    expected_benefit = COALESCE(%(expected_benefit)s, expected_benefit),
    in_scope_decisions = COALESCE(%(in_scope_decisions)s, in_scope_decisions),
    out_of_scope_decisions = COALESCE(%(out_of_scope_decisions)s, out_of_scope_decisions),
    affected_populations = COALESCE(%(affected_populations)s, affected_populations),
    business_owner_name = COALESCE(%(business_owner_name)s, business_owner_name),
    business_owner_email = COALESCE(%(business_owner_email)s, business_owner_email),
    requesting_team = COALESCE(%(requesting_team)s, requesting_team),
    notes = COALESCE(%(notes)s, notes),
    hitl_strategy = COALESCE(%(hitl_strategy)s, hitl_strategy),
    hitl_review_threshold = COALESCE(%(hitl_review_threshold)s, hitl_review_threshold),
    updated_at = now()
WHERE id = %(id)s
RETURNING *;


-- name: triage_intake
-- Sets risk tier + materiality + rationale and advances status to
-- 'in_review' (if not already past it). Used by the AI-Governance
-- triage action. Status only moves forward — never backwards from this.
UPDATE governance.intake SET
    ai_risk_tier = %(ai_risk_tier)s::governance.ai_risk_tier,
    naic_materiality = %(naic_materiality)s::governance.naic_materiality,
    risk_classification_rationale = %(risk_classification_rationale)s,
    status = CASE
        WHEN status = 'proposed' THEN 'in_review'::governance.intake_status
        WHEN status = 'in_review' AND %(ai_risk_tier)s IN ('limited','high')
            THEN 'impact_assessment'::governance.intake_status
        ELSE status
    END,
    updated_at = now()
WHERE id = %(id)s
RETURNING *;


-- name: reject_intake
-- Auto-rejects an intake. Used for the 'unacceptable' tier path
-- and for explicit governance-team rejections.
UPDATE governance.intake SET
    status = 'rejected'::governance.intake_status,
    updated_at = now(),
    notes = COALESCE(%(notes)s, notes)
WHERE id = %(id)s
RETURNING *;


-- name: approve_intake
-- Marks an intake approved once all required signoffs are in. Status
-- moves to 'approved'; the artifact plan generator runs separately.
UPDATE governance.intake SET
    status = 'approved'::governance.intake_status,
    approved_at = now(),
    updated_at = now()
WHERE id = %(id)s AND status IN ('in_review','impact_assessment')
RETURNING *;


-- name: mark_intake_in_build
UPDATE governance.intake SET
    status = 'in_build'::governance.intake_status,
    updated_at = now()
WHERE id = %(id)s AND status = 'approved'
RETURNING *;


-- name: mark_intake_live
UPDATE governance.intake SET
    status = 'live'::governance.intake_status,
    updated_at = now()
WHERE id = %(id)s AND status IN ('approved','in_build')
RETURNING *;


-- name: retire_intake
UPDATE governance.intake SET
    status = 'retired'::governance.intake_status,
    retired_at = now(),
    updated_at = now()
WHERE id = %(id)s
RETURNING *;


-- ── INTAKE REQUIREMENTS ──────────────────────────────────────

-- name: insert_intake_requirement
INSERT INTO governance.intake_requirement (
    intake_id, code, kind, statement, acceptance_criteria,
    source, status, parent_requirement_id, created_by, acting_as_role
) VALUES (
    %(intake_id)s, %(code)s, %(kind)s, %(statement)s, %(acceptance_criteria)s,
    %(source)s, %(status)s, %(parent_requirement_id)s,
    %(created_by)s, %(acting_as_role)s
)
RETURNING *;


-- name: list_requirements_for_intake
SELECT
    id, intake_id, code, kind, statement, acceptance_criteria,
    source, status, parent_requirement_id,
    (embedding IS NOT NULL) AS has_embedding,
    created_by, acting_as_role, updated_at
FROM governance.intake_requirement
WHERE intake_id = %(intake_id)s
ORDER BY
    CASE kind
        WHEN 'business' THEN 0
        WHEN 'functional' THEN 1
        WHEN 'non_functional' THEN 2
        WHEN 'compliance' THEN 3
    END,
    code;


-- name: get_requirement_by_id
SELECT
    id, intake_id, code, kind, statement, acceptance_criteria,
    source, status, parent_requirement_id,
    (embedding IS NOT NULL) AS has_embedding,
    created_by, acting_as_role, updated_at
FROM governance.intake_requirement
WHERE id = %(id)s;


-- name: update_requirement
UPDATE governance.intake_requirement SET
    statement = COALESCE(%(statement)s, statement),
    acceptance_criteria = COALESCE(%(acceptance_criteria)s, acceptance_criteria),
    source = COALESCE(%(source)s, source),
    status = COALESCE(%(status)s::governance.requirement_status, status),
    parent_requirement_id = COALESCE(%(parent_requirement_id)s, parent_requirement_id),
    updated_at = now()
WHERE id = %(id)s
RETURNING *;


-- name: update_requirement_embedding
-- Writes the pgvector embedding plus the model FK and the SHA-256
-- hash of the input text. The hash is the staleness sentinel — the
-- reembed CLI selects rows where the hash no longer matches the
-- current text or where embedding_model_id ≠ current model.
UPDATE governance.intake_requirement SET
    embedding = %(embedding)s,
    embedding_model_id = %(embedding_model_id)s,
    embedding_input_hash = %(embedding_input_hash)s,
    updated_at = now()
WHERE id = %(id)s
RETURNING id;


-- name: search_similar_requirements
-- Cosine-similarity search across all intake_requirement rows whose
-- embedding is set. Returns the top-N rows above the threshold.
-- Used by Studio's redundancy-check HTMX endpoint.
SELECT
    r.id, r.intake_id, r.code, r.kind, r.statement, r.acceptance_criteria,
    r.status,
    i.code AS intake_code, i.title AS intake_title,
    1 - (r.embedding <=> %(query_embedding)s) AS similarity
FROM governance.intake_requirement r
JOIN governance.intake i ON i.id = r.intake_id
WHERE r.embedding IS NOT NULL
    AND (%(exclude_id)s::uuid IS NULL OR r.id != %(exclude_id)s::uuid)
    AND 1 - (r.embedding <=> %(query_embedding)s) >= %(min_similarity)s
ORDER BY r.embedding <=> %(query_embedding)s
LIMIT %(top_n)s;


-- name: list_stale_requirement_embeddings
-- Reembed CLI selector. Returns rows whose embedding is missing OR
-- whose model FK differs from the current model OR whose hash no
-- longer matches the SHA-256 of (statement || COALESCE(acceptance_criteria,'')).
-- The hash check is computed in Python because pgcrypto is not
-- guaranteed; the SQL only flags missing-or-wrong-model rows.
SELECT id, intake_id, code, statement, acceptance_criteria,
       embedding_model_id, embedding_input_hash
FROM governance.intake_requirement
WHERE embedding IS NULL
   OR embedding_model_id IS NULL
   OR embedding_model_id != %(current_model_id)s;


-- ── INTAKE ENTITY LINKS ──────────────────────────────────────

-- name: insert_intake_entity_link
INSERT INTO governance.intake_entity_link (
    intake_id, requirement_id, entity_type, entity_id,
    relationship, created_by, acting_as_role
) VALUES (
    %(intake_id)s, %(requirement_id)s, %(entity_type)s::governance.entity_type,
    %(entity_id)s, %(relationship)s::governance.requirement_relationship,
    %(created_by)s, %(acting_as_role)s
)
ON CONFLICT (intake_id, requirement_id, entity_type, entity_id, relationship)
    DO NOTHING
RETURNING *;


-- name: list_entity_links_for_intake
SELECT *
FROM governance.intake_entity_link
WHERE intake_id = %(intake_id)s
ORDER BY entity_type, created_at;


-- name: list_intakes_for_entity
-- Reverse lookup: which intakes link to this registry entity? Used
-- by the lifecycle promotion gate (§ 4.5 of governance-intake.md).
SELECT
    l.id AS link_id, l.requirement_id, l.relationship,
    i.id, i.code, i.title, i.status, i.ai_risk_tier
FROM governance.intake_entity_link l
JOIN governance.intake i ON i.id = l.intake_id
WHERE l.entity_type = %(entity_type)s::governance.entity_type
  AND l.entity_id = %(entity_id)s;


-- name: delete_intake_entity_link
DELETE FROM governance.intake_entity_link
WHERE id = %(id)s
RETURNING id;


-- name: get_entity_link_by_id
SELECT * FROM governance.intake_entity_link
WHERE id = %(id)s;


-- ── ARTIFACT PLAN ────────────────────────────────────────────

-- name: insert_artifact_plan_row
-- The (intake_id, proposed_kind, proposed_name) tuple is unique. The
-- "remove from plan" path now hard-deletes (see delete_artifact_plan_row)
-- so re-running the plan generator naturally re-creates rows whose
-- requirements still warrant them — no soft-delete conflict to worry
-- about. ON CONFLICT DO NOTHING keeps the helper idempotent for the
-- generator's repeat runs while a row genuinely already exists.
INSERT INTO governance.intake_artifact_plan (
    intake_id, requirement_id, proposed_kind,
    proposed_name, proposed_display_name, proposed_description,
    proposed_purpose, proposed_inputs, proposed_outputs,
    proposed_capability_type, proposed_materiality_tier,
    auto_generated, created_by, acting_as_role
) VALUES (
    %(intake_id)s, %(requirement_id)s, %(proposed_kind)s::governance.entity_type,
    %(proposed_name)s, %(proposed_display_name)s, %(proposed_description)s,
    %(proposed_purpose)s, %(proposed_inputs)s, %(proposed_outputs)s,
    %(proposed_capability_type)s::governance.capability_type,
    %(proposed_materiality_tier)s::governance.materiality_tier,
    %(auto_generated)s, %(created_by)s, %(acting_as_role)s
)
ON CONFLICT (intake_id, proposed_kind, proposed_name) DO NOTHING
RETURNING *;


-- name: list_artifact_plan_rows
SELECT *
FROM governance.intake_artifact_plan
WHERE intake_id = %(intake_id)s
ORDER BY proposed_kind, proposed_name;


-- name: get_artifact_plan_row
SELECT *
FROM governance.intake_artifact_plan
WHERE id = %(id)s;


-- name: update_artifact_plan_row
UPDATE governance.intake_artifact_plan SET
    proposed_name = COALESCE(%(proposed_name)s, proposed_name),
    proposed_display_name = COALESCE(%(proposed_display_name)s, proposed_display_name),
    proposed_description = COALESCE(%(proposed_description)s, proposed_description),
    proposed_purpose = COALESCE(%(proposed_purpose)s, proposed_purpose),
    proposed_inputs = COALESCE(%(proposed_inputs)s, proposed_inputs),
    proposed_outputs = COALESCE(%(proposed_outputs)s, proposed_outputs),
    status = COALESCE(%(status)s::governance.artifact_plan_status, status),
    updated_at = now()
WHERE id = %(id)s
RETURNING *;


-- name: realize_artifact_plan_row
-- Called after an engineer creates a registry entity from this plan.
-- Sets realized_entity_id and flips status -> realized.
UPDATE governance.intake_artifact_plan SET
    realized_entity_id = %(realized_entity_id)s,
    status = 'realized'::governance.artifact_plan_status,
    updated_at = now()
WHERE id = %(id)s
RETURNING *;


-- name: delete_artifact_plan_row
DELETE FROM governance.intake_artifact_plan
WHERE id = %(id)s
RETURNING id;


-- ── IMPACT ASSESSMENT ────────────────────────────────────────

-- name: upsert_impact_assessment
-- Inserts or updates the version=1 impact assessment for an intake.
-- Phase A only writes version=1; Phase B may grow this to a true
-- revision flow.
INSERT INTO governance.intake_impact_assessment (
    intake_id, version,
    data_sources, potential_harms, mitigations,
    fairness_considerations, privacy_considerations,
    human_oversight_plan, completed_at, completed_by, notes
) VALUES (
    %(intake_id)s, 1,
    %(data_sources)s, %(potential_harms)s, %(mitigations)s,
    %(fairness_considerations)s, %(privacy_considerations)s,
    %(human_oversight_plan)s, %(completed_at)s, %(completed_by)s, %(notes)s
)
ON CONFLICT (intake_id, version) DO UPDATE SET
    data_sources = EXCLUDED.data_sources,
    potential_harms = EXCLUDED.potential_harms,
    mitigations = EXCLUDED.mitigations,
    fairness_considerations = EXCLUDED.fairness_considerations,
    privacy_considerations = EXCLUDED.privacy_considerations,
    human_oversight_plan = EXCLUDED.human_oversight_plan,
    completed_at = EXCLUDED.completed_at,
    completed_by = EXCLUDED.completed_by,
    notes = EXCLUDED.notes
RETURNING *;


-- name: get_impact_assessment
SELECT *
FROM governance.intake_impact_assessment
WHERE intake_id = %(intake_id)s
ORDER BY version DESC
LIMIT 1;


-- ── APPROVAL REQUEST + SIGNOFF ───────────────────────────────

-- name: insert_approval_request
INSERT INTO governance.approval_request (
    intake_id, kind, target_entity_type, target_entity_id,
    required_roles, status, opened_by, opened_by_role, summary, notes
) VALUES (
    %(intake_id)s,
    %(kind)s::governance.approval_request_kind,
    %(target_entity_type)s::governance.entity_type,
    %(target_entity_id)s,
    %(required_roles)s,
    'pending',
    %(opened_by)s, %(opened_by_role)s, %(summary)s, %(notes)s
)
RETURNING *;


-- name: get_approval_request
SELECT *
FROM governance.approval_request
WHERE id = %(id)s;


-- name: list_approval_requests_for_intake
SELECT *
FROM governance.approval_request
WHERE intake_id = %(intake_id)s
ORDER BY opened_at DESC;


-- name: list_open_intake_approvals
-- An intake-level approval is open when status='pending' AND kind='intake'.
-- Used by the promotion gate (§ 4.5) to detect "approval not yet decided".
SELECT *
FROM governance.approval_request
WHERE intake_id = %(intake_id)s
  AND status = 'pending'
  AND kind IN ('intake','risk_reclassification');


-- name: list_open_promote_champion_approvals
SELECT *
FROM governance.approval_request
WHERE intake_id = %(intake_id)s
  AND status = 'pending'
  AND kind = 'promote_champion'
  AND target_entity_type = %(entity_type)s::governance.entity_type
  AND target_entity_id = %(entity_id)s;


-- name: list_decided_promote_champion_approvals
-- Returns the most-recent decided promote_champion approval for a
-- specific (entity_type, entity_id) under an intake.
SELECT *
FROM governance.approval_request
WHERE intake_id = %(intake_id)s
  AND kind = 'promote_champion'
  AND target_entity_type = %(entity_type)s::governance.entity_type
  AND target_entity_id = %(entity_id)s
ORDER BY decided_at DESC NULLS LAST, opened_at DESC;


-- name: update_approval_request_required_roles
-- Updates only required_roles. Used by triage_intake when the risk tier
-- changes which approver roles are needed.
UPDATE governance.approval_request SET
    required_roles = %(required_roles)s::jsonb
WHERE id = %(id)s
RETURNING id;


-- name: update_approval_request_status
-- Explicit ::varchar casts so Postgres doesn't try to deduce two
-- different types for the same %(status)s placeholder (one in
-- assignment, one in a CASE WHEN comparison against text literals).
UPDATE governance.approval_request SET
    status = %(status)s::varchar,
    decided_at = CASE WHEN %(status)s::varchar IN ('approved','rejected','withdrawn')
                      THEN now() ELSE decided_at END
WHERE id = %(id)s
RETURNING *;


-- name: insert_approval_signoff
INSERT INTO governance.approval_signoff (
    approval_request_id, role, approver_name, approver_email,
    decision, comment, evidence_url
) VALUES (
    %(approval_request_id)s,
    %(role)s::governance.approval_role,
    %(approver_name)s, %(approver_email)s,
    %(decision)s::governance.approval_decision,
    %(comment)s, %(evidence_url)s
)
ON CONFLICT (approval_request_id, role, approver_email) DO UPDATE SET
    decision = EXCLUDED.decision,
    comment = EXCLUDED.comment,
    evidence_url = EXCLUDED.evidence_url,
    signed_at = now()
RETURNING *;


-- name: list_signoffs_for_request
SELECT *
FROM governance.approval_signoff
WHERE approval_request_id = %(approval_request_id)s
ORDER BY signed_at;


-- ── DASHBOARD ROLLUPS ────────────────────────────────────────

-- name: dashboard_intake_counts_by_status
SELECT status::text AS status, COUNT(*) AS n
FROM governance.intake
GROUP BY status;


-- name: dashboard_intake_counts_by_tier
SELECT ai_risk_tier::text AS ai_risk_tier, COUNT(*) AS n
FROM governance.intake
GROUP BY ai_risk_tier;


-- name: dashboard_pending_approvals
-- Approval requests still pending, with their parent intake info.
SELECT
    a.id, a.kind, a.opened_at, a.required_roles, a.summary,
    i.code AS intake_code, i.title AS intake_title, i.ai_risk_tier
FROM governance.approval_request a
JOIN governance.intake i ON i.id = a.intake_id
WHERE a.status = 'pending'
ORDER BY a.opened_at DESC;


-- name: dashboard_unlinked_entity_counts
-- Counts agent / task / prompt / tool entities that have NO
-- intake_entity_link row pointing at them. Surfaces "AI not yet
-- traced to a business intake" in the governance dashboard.
WITH linked AS (
    SELECT entity_type, entity_id
    FROM governance.intake_entity_link
)
SELECT 'agent'::text AS entity_type, COUNT(*) AS n
FROM governance.agent a
WHERE NOT EXISTS (SELECT 1 FROM linked WHERE entity_type='agent' AND entity_id=a.id)
UNION ALL
SELECT 'task'::text, COUNT(*)
FROM governance.task t
WHERE NOT EXISTS (SELECT 1 FROM linked WHERE entity_type='task' AND entity_id=t.id)
UNION ALL
SELECT 'prompt'::text, COUNT(*)
FROM governance.prompt p
WHERE NOT EXISTS (SELECT 1 FROM linked WHERE entity_type='prompt' AND entity_id=p.id)
UNION ALL
SELECT 'tool'::text, COUNT(*)
FROM governance.tool tl
WHERE NOT EXISTS (SELECT 1 FROM linked WHERE entity_type='tool' AND entity_id=tl.id);


-- ============================================================
-- PHASE D — BUSINESS CASE ENVELOPE (cost + ROI)
-- ============================================================
-- See docs/architecture/governance-intake.md § Phase D.


-- ── PLAN ESTIMATE (per plan row, possibly many scenarios) ────

-- name: insert_plan_estimate
-- Create a new estimate scenario for a plan row. Caller is
-- responsible for deactivating siblings first if make_active=True.
INSERT INTO governance.intake_artifact_plan_estimate (
    plan_id,
    scenario_label, scenario_notes,
    proposed_model_id, purpose_text,
    expected_input_size_tokens, expected_output_size_tokens,
    expected_invocations_per_year, peak_multiplier,
    seasonality_pattern_text, expected_tool_call_count,
    expected_input_file, expected_input_file_avg_kb, expected_input_file_max_kb,
    is_active, created_by, acting_as_role
) VALUES (
    %(plan_id)s,
    %(scenario_label)s, %(scenario_notes)s,
    %(proposed_model_id)s, %(purpose_text)s,
    %(expected_input_size_tokens)s, %(expected_output_size_tokens)s,
    %(expected_invocations_per_year)s, %(peak_multiplier)s,
    %(seasonality_pattern_text)s, %(expected_tool_call_count)s,
    %(expected_input_file)s, %(expected_input_file_avg_kb)s, %(expected_input_file_max_kb)s,
    %(is_active)s, %(created_by)s, %(acting_as_role)s::governance.studio_role
)
RETURNING *;

-- name: update_plan_estimate
-- Update author-supplied assumption fields. Derived numbers and
-- override are NOT touched here (they have their own queries).
UPDATE governance.intake_artifact_plan_estimate
   SET scenario_label              = COALESCE(%(scenario_label)s, scenario_label),
       scenario_notes               = %(scenario_notes)s,
       proposed_model_id            = %(proposed_model_id)s,
       purpose_text                 = %(purpose_text)s,
       expected_input_size_tokens   = %(expected_input_size_tokens)s,
       expected_output_size_tokens  = %(expected_output_size_tokens)s,
       expected_invocations_per_year= %(expected_invocations_per_year)s,
       peak_multiplier              = COALESCE(%(peak_multiplier)s, peak_multiplier),
       seasonality_pattern_text     = %(seasonality_pattern_text)s,
       expected_tool_call_count     = COALESCE(%(expected_tool_call_count)s, expected_tool_call_count),
       expected_input_file          = COALESCE(%(expected_input_file)s, expected_input_file),
       expected_input_file_avg_kb   = %(expected_input_file_avg_kb)s,
       expected_input_file_max_kb   = %(expected_input_file_max_kb)s,
       updated_at                   = now()
 WHERE id = %(estimate_id)s
RETURNING *;

-- name: update_plan_estimate_derived
-- Persist the formula-based numbers + estimate_basis JSONB. Called by
-- IntakeService.compute_plan_estimate after pricing math.
UPDATE governance.intake_artifact_plan_estimate
   SET cost_estimate_per_invocation_usd = %(per_invocation_usd)s,
       cost_estimate_yearly_usd          = %(yearly_usd)s,
       estimate_basis                    = %(estimate_basis)s::jsonb,
       updated_at                        = now()
 WHERE id = %(estimate_id)s
RETURNING *;

-- name: set_plan_estimate_override
-- Set the manual yearly-cost override. Pair with explanation; the DB
-- CHECK will reject NULL/non-NULL mismatches.
UPDATE governance.intake_artifact_plan_estimate
   SET cost_override_yearly_usd  = %(override_usd)s,
       cost_override_explanation = %(explanation)s,
       updated_at                = now()
 WHERE id = %(estimate_id)s
RETURNING *;

-- name: deactivate_sibling_estimates
-- Run before activate_plan_estimate to clear the partial unique
-- index slot for the plan row.
UPDATE governance.intake_artifact_plan_estimate
   SET is_active = false, updated_at = now()
 WHERE plan_id = %(plan_id)s
   AND id <> %(estimate_id)s
   AND is_active = true;

-- name: activate_plan_estimate
UPDATE governance.intake_artifact_plan_estimate
   SET is_active = true, updated_at = now()
 WHERE id = %(estimate_id)s
RETURNING *;

-- name: get_plan_estimate
SELECT * FROM governance.intake_artifact_plan_estimate
 WHERE id = %(estimate_id)s;

-- name: list_plan_estimates_for_plan_row
SELECT * FROM governance.intake_artifact_plan_estimate
 WHERE plan_id = %(plan_id)s
 ORDER BY is_active DESC, created_at ASC;

-- name: get_active_plan_estimate
SELECT * FROM governance.intake_artifact_plan_estimate
 WHERE plan_id = %(plan_id)s AND is_active = true;

-- name: list_active_estimates_for_intake
-- Drives the envelope calc and the Plan-tab UI. One row per plan row;
-- the LEFT JOIN means plan rows with no estimate yet still appear
-- (their effective_yearly_usd will be NULL — the envelope refuses
-- to lock until every plan row has either a formula estimate or an
-- override).
SELECT
    p.id                                          AS plan_id,
    p.intake_id                                   AS intake_id,
    p.proposed_kind::text                         AS proposed_kind,
    p.proposed_name                               AS proposed_name,
    p.realized_entity_id                          AS realized_entity_id,
    e.id                                          AS estimate_id,
    e.scenario_label                              AS scenario_label,
    e.cost_estimate_yearly_usd                    AS cost_estimate_yearly_usd,
    e.cost_override_yearly_usd                    AS cost_override_yearly_usd,
    COALESCE(e.cost_override_yearly_usd, e.cost_estimate_yearly_usd)
                                                  AS effective_yearly_usd,
    (e.cost_override_yearly_usd IS NOT NULL)      AS is_overridden
FROM governance.intake_artifact_plan p
LEFT JOIN governance.intake_artifact_plan_estimate e
       ON e.plan_id = p.id AND e.is_active = true
WHERE p.intake_id = %(intake_id)s
ORDER BY p.proposed_kind, p.proposed_name;

-- name: delete_plan_estimate
DELETE FROM governance.intake_artifact_plan_estimate
 WHERE id = %(estimate_id)s
RETURNING id;


-- ── INTAKE COST ENVELOPE ─────────────────────────────────────

-- name: upsert_intake_cost_envelope
-- Re-locking after re-approval replaces the prior row. The locking
-- *event* (date, role, who) is also captured on approval_signoff;
-- this row is the live cap value.
INSERT INTO governance.intake_cost_envelope (
    intake_id, total_yearly_estimate_usd, upside_pct,
    total_yearly_envelope_usd, any_row_override,
    locked_by, locked_role, approval_request_id, notes
) VALUES (
    %(intake_id)s, %(total_yearly_estimate_usd)s, %(upside_pct)s,
    %(total_yearly_envelope_usd)s, %(any_row_override)s,
    %(locked_by)s, %(locked_role)s::governance.studio_role,
    %(approval_request_id)s, %(notes)s
)
ON CONFLICT (intake_id) DO UPDATE SET
    total_yearly_estimate_usd = EXCLUDED.total_yearly_estimate_usd,
    upside_pct                = EXCLUDED.upside_pct,
    total_yearly_envelope_usd = EXCLUDED.total_yearly_envelope_usd,
    any_row_override          = EXCLUDED.any_row_override,
    locked_at                 = now(),
    locked_by                 = EXCLUDED.locked_by,
    locked_role               = EXCLUDED.locked_role,
    approval_request_id       = EXCLUDED.approval_request_id,
    notes                     = EXCLUDED.notes
RETURNING *;

-- name: get_intake_cost_envelope
SELECT * FROM governance.intake_cost_envelope
 WHERE intake_id = %(intake_id)s;

-- name: delete_intake_cost_envelope
DELETE FROM governance.intake_cost_envelope
 WHERE intake_id = %(intake_id)s
RETURNING id;


-- ── INTAKE ROI ASSESSMENT ────────────────────────────────────

-- name: insert_roi_assessment
INSERT INTO governance.intake_roi_assessment (
    intake_id, scenario_label, scenario_notes,
    labor_hours_saved_per_year, loaded_labor_cost_per_hour_usd,
    annual_premium_in_scope_usd, loss_ratio_improvement_pp,
    submission_volume_per_year, bind_rate_uplift_pp, avg_premium_per_bound_usd,
    risk_avoidance_yearly_usd, risk_avoidance_basis,
    other_benefit_label, other_benefit_yearly_usd,
    ai_spend_yearly_usd, ai_spend_basis,
    hitl_oversight_fte, hitl_loaded_cost_per_fte_usd,
    infrastructure_yearly_usd, build_cost_one_time_usd,
    horizon_years, discount_rate_pct,
    is_active, created_by, acting_as_role
) VALUES (
    %(intake_id)s, %(scenario_label)s, %(scenario_notes)s,
    %(labor_hours_saved_per_year)s, %(loaded_labor_cost_per_hour_usd)s,
    %(annual_premium_in_scope_usd)s, %(loss_ratio_improvement_pp)s,
    %(submission_volume_per_year)s, %(bind_rate_uplift_pp)s, %(avg_premium_per_bound_usd)s,
    %(risk_avoidance_yearly_usd)s, %(risk_avoidance_basis)s,
    %(other_benefit_label)s, %(other_benefit_yearly_usd)s,
    %(ai_spend_yearly_usd)s, %(ai_spend_basis)s,
    %(hitl_oversight_fte)s, %(hitl_loaded_cost_per_fte_usd)s,
    %(infrastructure_yearly_usd)s, %(build_cost_one_time_usd)s,
    %(horizon_years)s, %(discount_rate_pct)s,
    %(is_active)s, %(created_by)s, %(acting_as_role)s::governance.studio_role
)
RETURNING *;

-- name: update_roi_assessment_assumptions
-- Updates author-supplied assumption fields. Derived numbers handled by
-- update_roi_assessment_derived. Lock fields handled by lock_roi_assessment.
UPDATE governance.intake_roi_assessment
   SET scenario_label                  = COALESCE(%(scenario_label)s, scenario_label),
       scenario_notes                  = %(scenario_notes)s,
       labor_hours_saved_per_year      = %(labor_hours_saved_per_year)s,
       loaded_labor_cost_per_hour_usd  = %(loaded_labor_cost_per_hour_usd)s,
       annual_premium_in_scope_usd     = %(annual_premium_in_scope_usd)s,
       loss_ratio_improvement_pp       = %(loss_ratio_improvement_pp)s,
       submission_volume_per_year      = %(submission_volume_per_year)s,
       bind_rate_uplift_pp             = %(bind_rate_uplift_pp)s,
       avg_premium_per_bound_usd       = %(avg_premium_per_bound_usd)s,
       risk_avoidance_yearly_usd       = %(risk_avoidance_yearly_usd)s,
       risk_avoidance_basis            = %(risk_avoidance_basis)s,
       other_benefit_label             = %(other_benefit_label)s,
       other_benefit_yearly_usd        = %(other_benefit_yearly_usd)s,
       ai_spend_yearly_usd             = %(ai_spend_yearly_usd)s,
       ai_spend_basis                  = COALESCE(%(ai_spend_basis)s, ai_spend_basis),
       hitl_oversight_fte              = %(hitl_oversight_fte)s,
       hitl_loaded_cost_per_fte_usd    = %(hitl_loaded_cost_per_fte_usd)s,
       infrastructure_yearly_usd       = %(infrastructure_yearly_usd)s,
       build_cost_one_time_usd         = %(build_cost_one_time_usd)s,
       horizon_years                   = COALESCE(%(horizon_years)s, horizon_years),
       discount_rate_pct               = COALESCE(%(discount_rate_pct)s, discount_rate_pct),
       updated_at                      = now()
 WHERE id = %(roi_id)s
RETURNING *;

-- name: update_roi_assessment_derived
UPDATE governance.intake_roi_assessment
   SET labor_savings_yearly_usd      = %(labor_savings_yearly_usd)s,
       loss_ratio_savings_yearly_usd = %(loss_ratio_savings_yearly_usd)s,
       premium_uplift_yearly_usd     = %(premium_uplift_yearly_usd)s,
       total_benefit_yearly_usd      = %(total_benefit_yearly_usd)s,
       total_run_cost_yearly_usd     = %(total_run_cost_yearly_usd)s,
       net_annual_benefit_usd        = %(net_annual_benefit_usd)s,
       payback_period_months         = %(payback_period_months)s,
       npv_horizon_usd               = %(npv_horizon_usd)s,
       roi_pct                       = %(roi_pct)s,
       updated_at                    = now()
 WHERE id = %(roi_id)s
RETURNING *;

-- name: deactivate_sibling_roi_assessments
UPDATE governance.intake_roi_assessment
   SET is_active = false, updated_at = now()
 WHERE intake_id = %(intake_id)s
   AND id <> %(roi_id)s
   AND is_active = true;

-- name: activate_roi_assessment
UPDATE governance.intake_roi_assessment
   SET is_active = true, updated_at = now()
 WHERE id = %(roi_id)s
RETURNING *;

-- name: lock_roi_assessment
UPDATE governance.intake_roi_assessment
   SET locked_at           = now(),
       locked_by           = %(locked_by)s,
       locked_role         = %(locked_role)s::governance.studio_role,
       approval_request_id = %(approval_request_id)s,
       updated_at          = now()
 WHERE id = %(roi_id)s
RETURNING *;

-- name: get_roi_assessment
SELECT * FROM governance.intake_roi_assessment
 WHERE id = %(roi_id)s;

-- name: list_roi_assessments_for_intake
SELECT * FROM governance.intake_roi_assessment
 WHERE intake_id = %(intake_id)s
 ORDER BY is_active DESC, created_at ASC;

-- name: get_active_roi_for_intake
SELECT * FROM governance.intake_roi_assessment
 WHERE intake_id = %(intake_id)s AND is_active = true;

-- name: delete_roi_assessment
DELETE FROM governance.intake_roi_assessment
 WHERE id = %(roi_id)s
RETURNING id;


-- ── DRIFT + ACTUALS (analytics-view wrappers) ────────────────

-- name: get_intake_actuals
-- Always returns one row per intake (LEFT JOIN in the view), even
-- when no realized entities exist. Zeros for everything in that case.
SELECT * FROM analytics.v_intake_actuals
 WHERE intake_id = %(intake_id)s;

-- name: get_intake_cost_drift
-- Returns one row when an envelope is locked, zero rows otherwise.
SELECT * FROM analytics.v_intake_cost_drift
 WHERE intake_id = %(intake_id)s;

-- name: list_realized_entity_breakdown
-- Per-realized-entity drilldown for the drift card. UNION across
-- agent and task plan rows; tools and prompts excluded (they don't
-- produce independent invocation log entries — their cost rolls up
-- into the calling agent / task).
WITH agent_rows AS (
    SELECT
        p.id                                                    AS plan_id,
        p.proposed_kind::text                                   AS proposed_kind,
        p.proposed_name                                         AS proposed_name,
        p.realized_entity_id                                    AS realized_entity_id,
        SUM(c.total_cost_usd)                                   AS yearly_usd,
        SUM(CASE WHEN c.started_at > now() - interval '30 days'
                 THEN c.total_cost_usd ELSE 0 END)              AS trailing_30d_usd,
        SUM(CASE WHEN c.started_at > now() - interval '90 days'
                 THEN c.total_cost_usd ELSE 0 END)              AS trailing_90d_usd,
        MAX(c.started_at)                                       AS last_invocation_at
    FROM governance.intake_artifact_plan p
    JOIN governance.agent_version av ON av.agent_id = p.realized_entity_id
    JOIN runtime.agent_decision_log dl
      ON dl.entity_version_id = av.id AND dl.entity_type = 'agent'
    JOIN analytics.v_model_invocation_cost c ON c.decision_log_id = dl.id
    WHERE p.intake_id = %(intake_id)s
      AND p.proposed_kind = 'agent'
      AND p.realized_entity_id IS NOT NULL
      AND c.started_at > now() - interval '365 days'
    GROUP BY p.id, p.proposed_kind, p.proposed_name, p.realized_entity_id
),
task_rows AS (
    SELECT
        p.id                                                    AS plan_id,
        p.proposed_kind::text                                   AS proposed_kind,
        p.proposed_name                                         AS proposed_name,
        p.realized_entity_id                                    AS realized_entity_id,
        SUM(c.total_cost_usd)                                   AS yearly_usd,
        SUM(CASE WHEN c.started_at > now() - interval '30 days'
                 THEN c.total_cost_usd ELSE 0 END)              AS trailing_30d_usd,
        SUM(CASE WHEN c.started_at > now() - interval '90 days'
                 THEN c.total_cost_usd ELSE 0 END)              AS trailing_90d_usd,
        MAX(c.started_at)                                       AS last_invocation_at
    FROM governance.intake_artifact_plan p
    JOIN governance.task_version tv ON tv.task_id = p.realized_entity_id
    JOIN runtime.agent_decision_log dl
      ON dl.entity_version_id = tv.id AND dl.entity_type = 'task'
    JOIN analytics.v_model_invocation_cost c ON c.decision_log_id = dl.id
    WHERE p.intake_id = %(intake_id)s
      AND p.proposed_kind = 'task'
      AND p.realized_entity_id IS NOT NULL
      AND c.started_at > now() - interval '365 days'
    GROUP BY p.id, p.proposed_kind, p.proposed_name, p.realized_entity_id
)
SELECT * FROM agent_rows
UNION ALL
SELECT * FROM task_rows
ORDER BY yearly_usd DESC NULLS LAST;


-- ── QUOTA GUIDANCE (registry detail callout) ─────────────────

-- name: find_intake_envelope_for_realized_entity
-- Reverse lookup: a registered agent / task → its plan row → the
-- parent intake's envelope. Returns at most one row (the partial
-- unique index on (intake_id) means at most one envelope per intake;
-- the plan-row UNIQUE (intake_id, proposed_kind, proposed_name)
-- means at most one plan row maps the realized entity).
SELECT
    i.code                                  AS intake_code,
    env.total_yearly_envelope_usd           AS intake_envelope_usd,
    e.cost_estimate_yearly_usd              AS plan_row_yearly_usd,
    e.cost_override_yearly_usd              AS plan_row_override_usd,
    COALESCE(e.cost_override_yearly_usd, e.cost_estimate_yearly_usd)
                                            AS plan_row_effective_yearly_usd,
    e.peak_multiplier                       AS peak_multiplier
FROM governance.intake_artifact_plan p
JOIN governance.intake i              ON i.id = p.intake_id
LEFT JOIN governance.intake_artifact_plan_estimate e
       ON e.plan_id = p.id AND e.is_active = true
LEFT JOIN governance.intake_cost_envelope env
       ON env.intake_id = i.id
WHERE p.proposed_kind = %(entity_kind)s::governance.entity_type
  AND p.realized_entity_id = %(entity_id)s
LIMIT 1;


-- ── MODEL CATALOG (UI dropdown) ──────────────────────────────

-- name: list_active_models_for_dropdown
SELECT id, provider, model_id, display_name, modality, context_window
  FROM governance.model
 WHERE status = 'active'
 ORDER BY provider, display_name;
