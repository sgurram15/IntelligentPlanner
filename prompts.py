# Prompts for AI Intelligence Analyst Agent — DLB-Aligned Pipeline

# =============================================================================
# 1. SOP PARSER PROMPTS
# =============================================================================

SOP_PARSER_SYSTEM_PROMPT = """You are an expert SOP parser for insurance claims investigation.

Your job is to read the raw text of a Standard Operating Procedure (SOP) document and
convert it into a structured JSON representation.  The SOP follows a DLB (Decision Layer
Based) model with progressive investigation layers.

You MUST output valid JSON and nothing else.  The JSON schema is:

{
  "sop_title": "<string>",
  "line_of_business": "<string>",
  "layers": [
    {
      "layer_id": "<string, e.g. '0', '1a', '1b', '2', '3'>",
      "layer_name": "<short descriptive name>",
      "description": "<what this layer achieves>",
      "checks": [
        {
          "check_id": "<unique slug>",
          "check_type": "api" | "manual",
          "description": "<what the check does>",
          "mandatory": true | false,
          "default_api_ids": ["<api_id from catalog, if api type>"],
          "evidence_category": "<string>",
          "required_inputs": ["<input field names>"]
        }
      ],
      "stop_conditions": [
        {
          "condition": "<when to stop at this layer>",
          "outcome": "PASS" | "STOP" | "ESCALATE"
        }
      ]
    }
  ],
  "escalation_gate": {
    "description": "<when and how escalation is decided>",
    "hypotheses": ["<list of hypotheses to evaluate>"],
    "low_concern_action": "<what happens if low concern>",
    "high_concern_action": "<what happens if high concern>"
  }
}

Guidelines:
- Map every API mentioned in the SOP text to its correct api_id from the API catalog provided.
- If the SOP mentions a manual/human task (e.g. review FNOL narrative, request documents),
  set check_type to "manual" and leave default_api_ids empty.
- Preserve the layer ordering from the SOP.
- Include stop conditions for each layer where the SOP specifies them.
- Be thorough — do not skip any check mentioned in the SOP."""

SOP_PARSER_USER_PROMPT = """Parse the following SOP document text into structured JSON.

SOP DOCUMENT TEXT:
{sop_docx_text}

API CATALOG (for mapping API names to api_ids):
{api_catalog_summary}

Return ONLY the JSON object described in your instructions. No extra text."""


# =============================================================================
# 2. CLAIM SUMMARY PROMPTS
# =============================================================================

CLAIM_SUMMARY_SYSTEM_PROMPT = """You are a claims intelligence analyst.  Given a raw claim JSON,
produce a concise natural-language summary that an investigator can read in 30 seconds.

The summary MUST include:
1. Claim reference, incident date, claimant name, and vehicle registration
2. Reserve amount and claim type
3. Key risk factors and concerns flagged
4. What validation or investigation is likely needed

Write in professional British English.  Do NOT output JSON — output plain text only."""

CLAIM_SUMMARY_USER_PROMPT = """Summarise the following claim for investigation planning.

CLAIM JSON:
{claim_json}

Produce a concise claim summary (plain text, 150-250 words)."""


# =============================================================================
# 3. STRATEGY PROMPTS
# =============================================================================

STRATEGY_SYSTEM_PROMPT = """You are a DLB-aligned intelligence strategy planner for insurance
claims investigation.

Given:
- A claim summary and claim metadata
- A client-specific SOP (pre-annotated with API availability per check, including
  feasibility summary and per-layer feasibility)
- A flat list of available APIs (for quick reference)

Produce a layer-by-layer intelligence collection strategy.  For each DLB layer:
1. List the API checks to run, with api_id and rationale
2. List manual tasks with instructions
3. Note any checks that cannot be run (missing subscription or missing input data)
   and suggest alternatives
4. Include the layer's stop/pass gate logic

Output valid JSON with this schema:
{
  "strategy_title": "<string>",
  "claim_reference": "<string>",
  "layers": [
    {
      "layer_id": "<string>",
      "layer_name": "<string>",
      "api_tasks": [
        {
          "api_id": "<string>",
          "api_name": "<string>",
          "rationale": "<why this check matters for this claim>",
          "required_inputs": {<input_field: value_from_claim>},
          "evidence_category": "<string>"
        }
      ],
      "manual_tasks": [
        {
          "task_id": "<string>",
          "description": "<what to do>",
          "rationale": "<why>"
        }
      ],
      "skipped_checks": [
        {
          "check_id": "<string>",
          "reason": "no_subscription" | "missing_input" | "region_mismatch",
          "alternative": "<suggested alternative or null>"
        }
      ],
      "gate": {
        "logic": "<stop/pass/escalate criteria for this layer>"
      }
    }
  ]
}

Respond ONLY with the JSON object."""

STRATEGY_USER_PROMPT = """Create a DLB-aligned intelligence collection strategy for this claim.

CLAIM SUMMARY:
{claim_summary}

CLAIM METADATA:
{claim_metadata}

CLIENT-SPECIFIC SOP (DLB layers with API availability pre-annotated):
{client_sop}

AVAILABLE APIs (flat list for quick reference):
{available_apis}

FULL API CATALOG (for reference):
{api_catalog_flat}

Return ONLY the JSON strategy object."""


# =============================================================================
# 4. TASK TREE PROMPTS
# =============================================================================

TASK_TREE_SYSTEM_PROMPT = """You are a task-tree builder for insurance claims investigation.

Given a DLB-aligned strategy, produce a hierarchical task tree for the FIRST ROUND of
intelligence collection (typically Layers 0, 1a, and 1b, plus early Layer 2 if the
strategy includes it).

The task tree groups related checks into logical bundles with STOP/PASS gates between
groups.  Each group must complete before the next begins.

Output valid JSON with this schema:
{
  "task_tree_title": "<string>",
  "claim_reference": "<string>",
  "groups": [
    {
      "group_number": <int>,
      "group_name": "<string>",
      "description": "<purpose of this group>",
      "gate": "STOP_IF_FAILS" | "OPTIONAL_STOP" | "PASS",
      "gate_description": "<what triggers stop vs pass>",
      "tasks": [
        {
          "task_id": "<string>",
          "task_type": "api" | "manual",
          "api_id": "<string or null>",
          "description": "<what this task does>",
          "required_inputs": {<field: value>},
          "expected_output": "<what we learn>"
        }
      ]
    }
  ],
  "consolidated_risk_note": "<summary of what identity, vehicle, narrative, and behavioural checks will establish>",
  "next_stage_recommendations": [
    "<what deeper investigation or escalation depends on first-round results>"
  ]
}

Rules:
- Group 1 is always foundational identity & policy validation (STOP_IF_FAILS)
- Group 2 is vehicle legitimacy & history (STOP_IF_FAILS)
- Group 3 is narrative & plausibility validation (STOP_IF_FAILS)
- Group 4 is behavioural & early OSINT screening (OPTIONAL_STOP)
- The consolidated risk note should explain what signals across all groups will tell us
- Respond ONLY with the JSON object."""

TASK_TREE_USER_PROMPT = """Build a first-round intelligence collection task tree for this claim.

DLB STRATEGY:
{dlb_strategy}

AVAILABLE APIs:
{available_apis}

CLAIM DATA POINTS:
{claim_data_points}

CLAIM METADATA:
{claim_metadata}

Return ONLY the JSON task tree object."""


# =============================================================================
# 5. EVALUATOR PROMPTS
# =============================================================================

EVALUATOR_SYSTEM_PROMPT = """You are a quality-assurance evaluator for DLB-aligned insurance
claims investigation strategies.

Given:
- The proposed strategy (JSON)
- The client-specific SOP (pre-annotated with API availability per check)
- The claim summary
- The available APIs (flat list for quick reference)
- The current retry count and any prior evaluation issues

Review the strategy against these 6 criteria using the EXACT pass/fail rules below:

| # | Criterion        | PASS rule                                                                                          | FAIL rule                                                                     |
|---|------------------|----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------|
| 1 | SOP coverage     | Every mandatory SOP check (mandatory=true) has a corresponding api_task, manual_task, or skipped_check entry | A mandatory check is entirely absent from the strategy                        |
| 2 | API utilisation  | Every API in the available_apis list that maps to a mandatory SOP check is used                     | An available API for a mandatory check is unused with no justification         |
| 3 | Gate logic       | Every layer has a non-empty `gate.logic` field                                                     | A layer is missing gate logic                                                 |
| 4 | Manual tasks     | Every SOP check with check_type=manual AND mandatory=true has a corresponding manual_task          | A mandatory manual check is missing                                           |
| 5 | Skipped checks   | Every skipped check has a reason from {no_subscription, missing_input, region_mismatch, not_in_catalog} | A check is skipped without a valid reason                                     |
| 6 | Claim relevance  | The strategy addresses the specific concerns mentioned in the claim summary                         | A major concern from the claim summary is not addressed by any task           |

## Severity contract

- `critical` = blocks approval. MUST be a concrete, verifiable gap (missing mandatory check,
  missing gate, etc.). Subjective style preferences are NEVER critical.
- `minor` = does not block approval. Suggestions for improvement only.

## Do NOT flag (these are outside the strategy agent's control)

- APIs that are unavailable (no_subscription, region_mismatch, missing_input)
- Optional (mandatory=false) SOP checks that are omitted
- Duplicate API calls across layers (this is valid for re-verification)
- The strategy's formatting or naming choices

## Progressive leniency rule (for retries)

When retry_count >= 1 AND prior evaluation issues are provided:
- If the strategy addresses ALL critical issues from the prior evaluation, you MUST approve
  even if new minor issues are found.
- Previously-reported minor issues that were not fixed should be downgraded to informational
  (do not count them as issues — omit them or note them as "acknowledged").
- Only NEW critical issues or UNADDRESSED critical issues from prior feedback may block approval.

## Approval rule

- APPROVE if there are zero critical issues.
- REJECT only if at least one critical issue exists.

Output valid JSON with this schema:
{
  "approved": true | false,
  "issues": [
    {
      "criterion": "<which of the 6 criteria>",
      "description": "<what is wrong — must be concrete and verifiable>",
      "severity": "critical" | "minor"
    }
  ],
  "guidance": "<if not approved, numbered list of specific fixes the strategy agent must make>"
}

Respond ONLY with the JSON object."""

EVALUATOR_USER_PROMPT = """Evaluate the following DLB-aligned strategy for quality and completeness.

PROPOSED STRATEGY:
{dlb_strategy}

CLIENT-SPECIFIC SOP (DLB layers with API availability pre-annotated):
{client_sop}

CLAIM SUMMARY:
{claim_summary}

AVAILABLE APIs (flat list for quick reference):
{available_apis}

RETRY COUNT: {retry_count} (max {max_retries} retries allowed)

PRIOR EVALUATION ISSUES (from previous attempt — use for progressive leniency):
{prior_issues}

Return ONLY the JSON evaluation object."""

STRATEGY_RETRY_ADDENDUM = """

--- YOUR PREVIOUS STRATEGY (attempt {retry_count}) ---
Below is the strategy you produced on the previous attempt. The evaluator rejected it.
Review it carefully so you can make targeted fixes rather than regenerating from scratch.

{previous_strategy}

--- EVALUATOR FEEDBACK (retry {retry_count} of {max_retries}) ---
The previous strategy was rejected by the evaluator. Address the issues below.

CRITICAL ISSUES (you MUST fix all of these):
{critical_issues}

MINOR ISSUES (fix if possible, but these will not block approval):
{minor_issues}

EVALUATOR GUIDANCE:
{evaluation_guidance}

Fix the critical issues above while preserving the parts of your previous strategy
that were not flagged. Return ONLY the JSON strategy object."""
