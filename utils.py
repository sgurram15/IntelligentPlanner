import json
import os
import re

import config

# Lazy import for LLM client
openai = None


# =============================================================================
# LLM HELPERS
# =============================================================================

def _get_active_api_key() -> str:
    """Return the API key for the currently configured LLM provider."""
    if config.LLM_PROVIDER == "azure_openai":
        return config.AZURE_OPENAI_API_KEY
    return ""


def get_llm_client():
    """Initialize and return the Azure OpenAI LLM client."""
    global openai
    if not config.AZURE_OPENAI_API_KEY:
        raise ValueError("AZURE_OPENAI_API_KEY not set in .env")
    if openai is None:
        import openai as _openai
        openai = _openai
    return openai.AzureOpenAI(
        api_key=config.AZURE_OPENAI_API_KEY,
        azure_endpoint=config.AZURE_OPENAI_ENDPOINT,
        api_version="2024-12-01-preview",
    )


def call_llm(system_prompt: str, user_prompt: str) -> str:
    """Make an LLM call and return the response text.

    If no API key is configured, returns a realistic mock response based on
    which prompt is being used (detected from the system prompt).
    """
    if not _get_active_api_key():
        print("  [MOCK MODE] No API key — returning mock LLM response")
        return _mock_llm_response(system_prompt, user_prompt)

    client = get_llm_client()

    if config.DEBUG_MODE:
        print(f"\n[DEBUG] System Prompt:\n{system_prompt[:200]}...")
        print(f"\n[DEBUG] User Prompt:\n{user_prompt[:500]}...")

    response = client.chat.completions.create(
        model=config.AZURE_OPENAI_MODEL,
        # max_tokens=config.MAX_TOKENS,  # removed limit for now
        temperature=config.LLM_TEMPERATURE,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )
    response_text = response.choices[0].message.content

    if config.PRINT_RAW_RESPONSES:
        print(f"\n[DEBUG] Raw Response:\n{response_text}")

    return response_text


def _mock_llm_response(system_prompt: str, user_prompt: str) -> str:
    """Return a realistic mock response matching the Sample intelligence strategy.docx."""

    if "SOP parser" in system_prompt:
        return json.dumps({
            "sop_title": "Layered Motor Claim Investigation and Decision-Making",
            "line_of_business": "Motor",
            "layers": [
                {
                    "layer_id": "0",
                    "layer_name": "FNOL Intake, Identity, Coverage & Scope",
                    "description": "Determine if the claim details are valid, coherent, and within coverage",
                    "checks": [
                        {"check_id": "identity_verification", "check_type": "api", "description": "Confirm insured driver identity, basic address data, historical matches", "mandatory": True, "default_api_ids": ["rms_people_search"], "evidence_category": "identity_verification", "required_inputs": ["full_name", "date_of_birth"]},
                        {"check_id": "email_validation", "check_type": "api", "description": "Validate email authenticity", "mandatory": True, "default_api_ids": ["debounce_disposable", "debounce_email_validation"], "evidence_category": "contact_validation", "required_inputs": ["email"]},
                        {"check_id": "phone_validation", "check_type": "api", "description": "Validate phone number existence and basic routing status", "mandatory": True, "default_api_ids": ["telesign_phoneid"], "evidence_category": "contact_validation", "required_inputs": ["phone_number"]},
                        {"check_id": "fnol_narrative_review", "check_type": "manual", "description": "Review FNOL narrative vs claim form, confirm coverage applies, validate 3-day reporting delay for plausibility", "mandatory": True, "default_api_ids": [], "evidence_category": "narrative_analysis", "required_inputs": []}
                    ],
                    "stop_conditions": [
                        {"condition": "Any identity or contact mismatch", "outcome": "ESCALATE"},
                        {"condition": "Coverage does not apply", "outcome": "STOP"}
                    ]
                },
                {
                    "layer_id": "1a",
                    "layer_name": "Administrative & Consistency Checks",
                    "description": "Confirm data consistency and flush out basic contradictions",
                    "checks": [
                        {"check_id": "identity_reconfirm", "check_type": "api", "description": "Reconfirm identity/address alignment with driver record", "mandatory": True, "default_api_ids": ["rms_people_search"], "evidence_category": "identity_verification", "required_inputs": ["full_name", "date_of_birth"]},
                        {"check_id": "phone_live_check", "check_type": "api", "description": "Verify phone device is active and reachable", "mandatory": True, "default_api_ids": ["telesign_live"], "evidence_category": "contact_validation", "required_inputs": ["phone_number"]},
                        {"check_id": "email_revalidation", "check_type": "api", "description": "Re-validate email if available", "mandatory": False, "default_api_ids": ["debounce_email_validation"], "evidence_category": "contact_validation", "required_inputs": ["email"]},
                        {"check_id": "document_completeness", "check_type": "manual", "description": "Check completeness of documents, request repair estimate details if missing, review VRN data from policy", "mandatory": True, "default_api_ids": [], "evidence_category": "document_validation", "required_inputs": []}
                    ],
                    "stop_conditions": [
                        {"condition": "Admin clean, no contradictions", "outcome": "PASS"},
                        {"condition": "Contradictions found", "outcome": "ESCALATE"}
                    ]
                },
                {
                    "layer_id": "1b",
                    "layer_name": "Plausibility & Context Assessment",
                    "description": "Assess whether the alleged accident mechanism matches typical rear-end collision behaviour",
                    "checks": [
                        {"check_id": "phone_risk_score", "check_type": "api", "description": "Phone risk score for fraud risk indicators", "mandatory": True, "default_api_ids": ["telesign_score"], "evidence_category": "fraud_risk", "required_inputs": ["phone_number"]},
                        {"check_id": "digital_footprint", "check_type": "api", "description": "Driver digital footprint validation for identity consistency", "mandatory": True, "default_api_ids": ["pipl_search"], "evidence_category": "osint", "required_inputs": ["full_name"]},
                        {"check_id": "osint_search", "check_type": "api", "description": "OSINT search for prior vehicle damage history, local accident news, garage/repairer reviews", "mandatory": True, "default_api_ids": ["zenserp_search"], "evidence_category": "osint", "required_inputs": ["search_query"]},
                        {"check_id": "plausibility_assessment", "check_type": "manual", "description": "Evaluate plausibility of low-speed rear-end collision vs structural damage claims; red flag check for pre-existing/unrelated damage; assess 3-day reporting delay for behavioural red flags", "mandatory": True, "default_api_ids": [], "evidence_category": "narrative_analysis", "required_inputs": []}
                    ],
                    "stop_conditions": [
                        {"condition": "Damage consistent with claimed mechanics", "outcome": "PASS"},
                        {"condition": "Damage inconsistent with claimed mechanics", "outcome": "ESCALATE"}
                    ]
                },
                {
                    "layer_id": "2",
                    "layer_name": "Baseline Corroboration & Independent Verification",
                    "description": "Validate the repair estimate, contractor legitimacy, and accident dynamics",
                    "checks": [
                        {"check_id": "vehicle_registration", "check_type": "api", "description": "Confirm VRN details, MOT status, write-off history", "mandatory": True, "default_api_ids": ["dvla_vehicle_enquiry"], "evidence_category": "vehicle_verification", "required_inputs": ["vrn"]},
                        {"check_id": "vehicle_data", "check_type": "api", "description": "Full MOT/specs/history for rear structural vulnerability assessment", "mandatory": True, "default_api_ids": ["ava_vehicle_data"], "evidence_category": "vehicle_verification", "required_inputs": ["vrn"]},
                        {"check_id": "vehicle_technical", "check_type": "api", "description": "Technical damage propensity and historical damage markers", "mandatory": True, "default_api_ids": ["experian_automotive_velocity"], "evidence_category": "vehicle_verification", "required_inputs": ["vrn"]},
                        {"check_id": "mot_history", "check_type": "api", "description": "Cross-check prior structural advisories from MOT history", "mandatory": True, "default_api_ids": ["mot_vehicle_tests"], "evidence_category": "vehicle_verification", "required_inputs": ["vrn"]},
                        {"check_id": "email_risk", "check_type": "api", "description": "Email risk assessment for fraud indicators", "mandatory": False, "default_api_ids": ["emailage_query"], "evidence_category": "fraud_risk", "required_inputs": ["email"]},
                        {"check_id": "financial_checks", "check_type": "api", "description": "CCJ/insolvency checks to identify potential financial motive", "mandatory": False, "default_api_ids": ["idu_comprehensive"], "evidence_category": "identity_verification", "required_inputs": ["full_name", "date_of_birth", "address"]},
                        {"check_id": "estimate_benchmarking", "check_type": "manual", "description": "Compare claimed repair cost to typical rear-end repairs for similar vehicles; assess whether low-speed rear impact can cause claimed structural damage; map claimed damage items to typical rear-end collision zones", "mandatory": True, "default_api_ids": [], "evidence_category": "narrative_analysis", "required_inputs": []},
                        {"check_id": "third_party_statement", "check_type": "manual", "description": "Request third-party driver statement if relevant; review pre-repair photographs", "mandatory": False, "default_api_ids": [], "evidence_category": "document_validation", "required_inputs": []}
                    ],
                    "stop_conditions": [
                        {"condition": "Repair estimate validated and damage aligned", "outcome": "PASS"},
                        {"condition": "Repair estimate inflated or damage misaligned", "outcome": "ESCALATE"}
                    ]
                },
                {
                    "layer_id": "3",
                    "layer_name": "Specialist Investigation",
                    "description": "Determine actual causation, damage legitimacy, and repair validity for high-suspicion cases",
                    "checks": [
                        {"check_id": "document_authenticity", "check_type": "api", "description": "Document authenticity check for ID and any provided documents", "mandatory": False, "default_api_ids": ["trustid_create_guest_link"], "evidence_category": "document_validation", "required_inputs": ["user_reference"]},
                        {"check_id": "vehicle_inspection", "check_type": "manual", "description": "Full vehicle inspection via independent engineer report", "mandatory": True, "default_api_ids": [], "evidence_category": "vehicle_verification", "required_inputs": []},
                        {"check_id": "accident_reconstruction", "check_type": "manual", "description": "Accident reconstruction assessment to confirm low-speed dynamics", "mandatory": True, "default_api_ids": [], "evidence_category": "narrative_analysis", "required_inputs": []},
                        {"check_id": "garage_interview", "check_type": "manual", "description": "Garage/repairer interview regarding the estimate", "mandatory": True, "default_api_ids": [], "evidence_category": "narrative_analysis", "required_inputs": []},
                        {"check_id": "owner_interview", "check_type": "manual", "description": "Owner interview for behavioural consistency; review photographs and underbody structural images", "mandatory": True, "default_api_ids": [], "evidence_category": "narrative_analysis", "required_inputs": []}
                    ],
                    "stop_conditions": [
                        {"condition": "Damage legitimate and causation confirmed", "outcome": "PASS"},
                        {"condition": "Misrepresentation or fraud confirmed", "outcome": "STOP"}
                    ]
                },
                {
                    "layer_id": "4",
                    "layer_name": "Resolution & Closure",
                    "description": "Final liability and repair cost decision, reporting and closure",
                    "checks": [
                        {"check_id": "final_decision", "check_type": "manual", "description": "Final liability and repair cost decision", "mandatory": True, "default_api_ids": [], "evidence_category": "document_validation", "required_inputs": []},
                        {"check_id": "evidence_logging", "check_type": "manual", "description": "Log all API calls in evidence pack, store final report", "mandatory": True, "default_api_ids": [], "evidence_category": "document_validation", "required_inputs": []},
                        {"check_id": "mi_closure", "check_type": "manual", "description": "MI and workflow closure tasks", "mandatory": True, "default_api_ids": [], "evidence_category": "document_validation", "required_inputs": []}
                    ],
                    "stop_conditions": [
                        {"condition": "All closure tasks completed", "outcome": "PASS"}
                    ]
                }
            ],
            "escalation_gate": {
                "description": "Supervisor review between Layer 2 and Layer 3 to decide fraud suspicion level",
                "hypotheses": [
                    "Damage mismatch indicating misrepresentation",
                    "Inflated estimate suggesting opportunistic exaggeration",
                    "Unrelated pre-existing damage included in claim",
                    "Possible staged collision or previous damage claimed"
                ],
                "low_concern_action": "Proceed to Layer 4 (settlement and closure)",
                "high_concern_action": "Proceed to Layer 3 specialist investigation"
            }
        }, indent=2)

    elif "claims intelligence analyst" in system_prompt:
        return (
            "A motor claim has been submitted under reference CLM90452 for an incident dated "
            "10 September 2025, involving an insured driver (Mr James Walker) operating a vehicle "
            "registered AB12CDE. The claim is classified as a Motor Comprehensive claim and was "
            "referred for Other CIU Review. The referral remains Open and carries a reserve of "
            "\u00a37,500.\n\n"
            "The insured driver reports that their vehicle was stationary at a red traffic light "
            "in Birmingham when it was struck from behind by a third-party vehicle. The driver "
            "states that the collision caused significant rear-end damage, including harm to the "
            "bumper, boot lid, and underlying structural components. The claim was reported three "
            "days after the incident.\n\n"
            "However, a concern has been raised regarding an inflated repair estimate. The damage "
            "described appears disproportionate to a typical low-speed rear-end collision, and the "
            "estimate includes components not usually impacted in such incidents. This discrepancy "
            "suggests the possibility of exaggeration, pre-existing damage, or unrelated repairs "
            "being included within the claim.\n\n"
            "Additional contextual risk factors include:\n"
            "- Delay in reporting (three days after the incident)\n"
            "- Damage pattern incompatible with stated collision mechanics\n"
            "- High reserve relative to typical low-speed rear-impact repair costs\n\n"
            "The claim requires further validation through:\n"
            "- Accident dynamics review to confirm whether damage is consistent with a rear-end impact\n"
            "- Independent vehicle inspection\n"
            "- Benchmarking of repair costs against industry norms\n"
            "- Review of driver statements and third-party details, if available\n\n"
            "The client for this claim is ClaimSure Partners. No attachments have been provided, "
            "and no insured party details are recorded beyond the insured driver."
        )

    elif "DLB-aligned intelligence strategy planner" in system_prompt:
        return json.dumps({
            "strategy_title": "Intelligence Collection Strategy (DLB-Aligned) \u2014 CLM90452 \u2014 Suspected Inflated Repair Estimate",
            "claim_reference": "CLM90452",
            "layers": [
                {
                    "layer_id": "0",
                    "layer_name": "FNOL Intake, Identity, Coverage & Scope",
                    "api_tasks": [
                        {"api_id": "rms_people_search", "api_name": "People Search", "rationale": "Confirm insured driver identity, basic address data, historical matches", "required_inputs": {"full_name": "James Walker", "date_of_birth": "1988-04-12"}, "evidence_category": "identity_verification"},
                        {"api_id": "debounce_disposable", "api_name": "Disposable Email Check", "rationale": "Validate email authenticity \u2014 check for disposable address", "required_inputs": {"email": "j.walker88@email.co.uk"}, "evidence_category": "contact_validation"},
                        {"api_id": "debounce_email_validation", "api_name": "Email Validation", "rationale": "Validate email deliverability and domain legitimacy", "required_inputs": {"email": "j.walker88@email.co.uk"}, "evidence_category": "contact_validation"},
                        {"api_id": "telesign_phoneid", "api_name": "Phone ID", "rationale": "Validate phone number existence and basic routing status", "required_inputs": {"phone_number": "+447700900123"}, "evidence_category": "contact_validation"}
                    ],
                    "manual_tasks": [
                        {"task_id": "manual_fnol_review", "description": "Review FNOL narrative vs claim form for consistency", "rationale": "Establish baseline narrative before intelligence collection"},
                        {"task_id": "manual_coverage_check", "description": "Confirm coverage applies for rear-end collision; validate 3-day reporting delay", "rationale": "Ensure claim is within policy scope"}
                    ],
                    "skipped_checks": [],
                    "gate": {"logic": "If any identity/contact mismatch, escalate directly to Layer 1b. Otherwise PASS to Layer 1a."}
                },
                {
                    "layer_id": "1a",
                    "layer_name": "Administrative & Consistency Checks",
                    "api_tasks": [
                        {"api_id": "rms_people_search", "api_name": "People Search", "rationale": "Reconfirm identity/address alignment with driver record", "required_inputs": {"full_name": "James Walker", "date_of_birth": "1988-04-12"}, "evidence_category": "identity_verification"},
                        {"api_id": "telesign_live", "api_name": "Live", "rationale": "Verify phone device is active and reachable", "required_inputs": {"phone_number": "+447700900123"}, "evidence_category": "contact_validation"},
                        {"api_id": "debounce_email_validation", "api_name": "Email Validation", "rationale": "Re-validate email deliverability", "required_inputs": {"email": "j.walker88@email.co.uk"}, "evidence_category": "contact_validation"}
                    ],
                    "manual_tasks": [
                        {"task_id": "manual_doc_completeness", "description": "Check completeness of documents; request repair estimate details if missing; review VRN data from policy structure", "rationale": "Ensure all required documents are available before deeper investigation"}
                    ],
                    "skipped_checks": [],
                    "gate": {"logic": "If admin clean, proceed to Layer 1b. If contradictions found, escalate to Layer 2 early."}
                },
                {
                    "layer_id": "1b",
                    "layer_name": "Plausibility & Context Assessment",
                    "api_tasks": [
                        {"api_id": "telesign_score", "api_name": "Score", "rationale": "Phone risk score for fraud risk indicators", "required_inputs": {"phone_number": "+447700900123"}, "evidence_category": "fraud_risk"},
                        {"api_id": "pipl_search", "api_name": "Search", "rationale": "Driver digital footprint validation for identity consistency", "required_inputs": {"full_name": "James Walker"}, "evidence_category": "osint"},
                        {"api_id": "zenserp_search", "api_name": "Search", "rationale": "OSINT for prior vehicle damage postings, local accident news, garage/repairer reviews", "required_inputs": {"search_query": "j.walker88@email.co.uk"}, "evidence_category": "osint"}
                    ],
                    "manual_tasks": [
                        {"task_id": "manual_plausibility", "description": "Evaluate plausibility of low-speed rear-end collision vs structural damage claims; red flag check for pre-existing or unrelated damage being claimed; assess 3-day reporting delay for behavioural red flags", "rationale": "Core assessment of whether the damage narrative is credible"}
                    ],
                    "skipped_checks": [],
                    "gate": {"logic": "If damage inconsistent with claimed mechanics, escalate to Layer 2. Otherwise PASS."}
                },
                {
                    "layer_id": "2",
                    "layer_name": "Baseline Corroboration & Independent Verification",
                    "api_tasks": [
                        {"api_id": "dvla_vehicle_enquiry", "api_name": "Vehicle Enquiry", "rationale": "Confirm VRN details, MOT status, write-off history", "required_inputs": {"vrn": "AB12CDE"}, "evidence_category": "vehicle_verification"},
                        {"api_id": "ava_vehicle_data", "api_name": "Get Vehicle Data", "rationale": "Full MOT/specs/history for rear structural vulnerability assessment", "required_inputs": {"vrn": "AB12CDE"}, "evidence_category": "vehicle_verification"},
                        {"api_id": "experian_automotive_velocity", "api_name": "Automotive Velocity", "rationale": "Technical damage propensity and historical damage markers", "required_inputs": {"vrn": "AB12CDE"}, "evidence_category": "vehicle_verification"},
                        {"api_id": "mot_vehicle_tests", "api_name": "MOT Tests", "rationale": "Cross-check prior structural advisories from MOT history", "required_inputs": {"vrn": "AB12CDE"}, "evidence_category": "vehicle_verification"},
                        {"api_id": "emailage_query", "api_name": "Emailage", "rationale": "Email risk assessment for fraud indicators", "required_inputs": {"email": "j.walker88@email.co.uk"}, "evidence_category": "fraud_risk"},
                        {"api_id": "idu_comprehensive", "api_name": "IDU Comprehensive", "rationale": "CCJ/insolvency checks to identify potential financial motive", "required_inputs": {"full_name": "James Walker", "date_of_birth": "1988-04-12", "address": "24 High Street, Birmingham, B12 8AA"}, "evidence_category": "identity_verification"}
                    ],
                    "manual_tasks": [
                        {"task_id": "manual_estimate_benchmark", "description": "Compare claimed repair cost to typical rear-end repairs for similar vehicles (Ford Focus 2019)", "rationale": "Central to the inflated estimate concern"},
                        {"task_id": "manual_engineering_logic", "description": "Assess whether a low-speed rear impact can cause the claimed structural damage; map claimed damage items to typical rear-end collision zones", "rationale": "Engineering assessment of damage plausibility"},
                        {"task_id": "manual_third_party", "description": "Request third-party driver statement if relevant; review pre-repair photographs", "rationale": "Corroborate or challenge the claimed accident dynamics"}
                    ],
                    "skipped_checks": [],
                    "gate": {"logic": "If repair estimate inflated or damage misaligned, escalate to Escalation Gate for supervisor review. Otherwise PASS."}
                },
                {
                    "layer_id": "3",
                    "layer_name": "Specialist Investigation (High Suspicion)",
                    "api_tasks": [
                        {"api_id": "trustid_create_guest_link", "api_name": "Create Guest Link", "rationale": "Document authenticity check for ID and any provided documents", "required_inputs": {"user_reference": "CLM90452"}, "evidence_category": "document_validation"}
                    ],
                    "manual_tasks": [
                        {"task_id": "manual_vehicle_inspection", "description": "Full vehicle inspection via independent engineer report", "rationale": "Definitive assessment of actual damage vs claimed damage"},
                        {"task_id": "manual_accident_reconstruction", "description": "Accident reconstruction assessment to confirm low-speed dynamics", "rationale": "Determine if collision mechanics support the claimed damage pattern"},
                        {"task_id": "manual_garage_interview", "description": "Garage/repairer interview regarding the repair estimate", "rationale": "Assess whether the repairer inflated costs or included unrelated items"},
                        {"task_id": "manual_owner_interview", "description": "Owner interview for behavioural consistency; review photographs and underbody structural images", "rationale": "Final behavioural and evidence assessment"}
                    ],
                    "skipped_checks": [],
                    "gate": {"logic": "Damage legitimate \u2192 process settlement. Misrepresentation/fraud confirmed \u2192 adjust or decline claim."}
                },
                {
                    "layer_id": "4",
                    "layer_name": "Resolution & Closure",
                    "api_tasks": [],
                    "manual_tasks": [
                        {"task_id": "manual_final_decision", "description": "Final liability and repair cost decision", "rationale": "Conclude investigation with formal decision"},
                        {"task_id": "manual_evidence_logging", "description": "Store final report; log all API calls in evidence pack (mandatory per SoP)", "rationale": "Audit trail and regulatory compliance"},
                        {"task_id": "manual_mi_closure", "description": "MI and workflow closure tasks", "rationale": "Complete case management lifecycle"}
                    ],
                    "skipped_checks": [],
                    "gate": {"logic": "Case closed upon completion of all closure tasks."}
                }
            ]
        }, indent=2)

    elif "task-tree builder" in system_prompt:
        return json.dumps({
            "task_tree_title": "First-Round Intelligence Collection \u2014 CLM90452",
            "claim_reference": "CLM90452",
            "groups": [
                {
                    "group_number": 1,
                    "group_name": "Foundational Identity & Policy Validation",
                    "description": "Confirm policy and coverage eligibility, verify insured driver identity, validate contact integrity",
                    "gate": "STOP_IF_FAILS",
                    "gate_description": "If identity OR coverage invalid, STOP INVESTIGATION. If clean, proceed.",
                    "tasks": [
                        {"task_id": "T001", "task_type": "manual", "api_id": None, "description": "Confirm policy active at date of loss; verify Motor Comprehensive covers rear-end collisions; check for exclusions relevant to pre-existing damage", "required_inputs": {}, "expected_output": "Policy and coverage eligibility confirmation"},
                        {"task_id": "T002", "task_type": "api", "api_id": "rms_people_search", "description": "Verify insured driver identity \u2014 James Walker, DOB 1988-04-12", "required_inputs": {"full_name": "James Walker", "date_of_birth": "1988-04-12"}, "expected_output": "Identity confirmation, address history, historical matches"},
                        {"task_id": "T003", "task_type": "api", "api_id": "telesign_phoneid", "description": "Validate phone number +447700900123 \u2014 existence and routing status", "required_inputs": {"phone_number": "+447700900123"}, "expected_output": "Phone type, carrier, validation status"},
                        {"task_id": "T004", "task_type": "api", "api_id": "debounce_disposable", "description": "Check if j.walker88@email.co.uk is a disposable email", "required_inputs": {"email": "j.walker88@email.co.uk"}, "expected_output": "Disposable status"},
                        {"task_id": "T005", "task_type": "api", "api_id": "debounce_email_validation", "description": "Validate email deliverability and domain", "required_inputs": {"email": "j.walker88@email.co.uk"}, "expected_output": "Email validity, MX records, deliverability"}
                    ]
                },
                {
                    "group_number": 2,
                    "group_name": "Vehicle Legitimacy & History Checks",
                    "description": "Verify vehicle registration and MOT legitimacy, retrieve structural advisories and deep vehicle history",
                    "gate": "STOP_IF_FAILS",
                    "gate_description": "If VRN invalid or prior structural damage found, STOP or escalate. If clean, proceed.",
                    "tasks": [
                        {"task_id": "T006", "task_type": "api", "api_id": "dvla_vehicle_enquiry", "description": "Verify vehicle registration and MOT legitimacy for VRN AB12CDE", "required_inputs": {"vrn": "AB12CDE"}, "expected_output": "Registration details, make/model, tax/MOT status, write-off history"},
                        {"task_id": "T007", "task_type": "api", "api_id": "ava_vehicle_data", "description": "Retrieve MOT history and structural advisories for AB12CDE", "required_inputs": {"vrn": "AB12CDE"}, "expected_output": "Full MOT/specs/history, rear structural vulnerability assessment"},
                        {"task_id": "T008", "task_type": "api", "api_id": "experian_automotive_velocity", "description": "Retrieve deep vehicle damage/history profile for AB12CDE", "required_inputs": {"vrn": "AB12CDE"}, "expected_output": "Technical damage propensity, historical damage markers, valuation"}
                    ]
                },
                {
                    "group_number": 3,
                    "group_name": "Base Narrative & Plausibility Validation",
                    "description": "Validate accident description, confirm rear-end dynamics are plausible, assess reporting delay and damage logic",
                    "gate": "STOP_IF_FAILS",
                    "gate_description": "If narrative inconsistent OR early damage mismatch, STOP or escalate. If plausible, proceed.",
                    "tasks": [
                        {"task_id": "T009", "task_type": "manual", "api_id": None, "description": "FNOL vs claim narrative check \u2014 validate accident description, confirm rear-end dynamics are plausible, assess 3-day reporting delay", "required_inputs": {}, "expected_output": "Narrative consistency assessment"},
                        {"task_id": "T010", "task_type": "manual", "api_id": None, "description": "Early damage logic check \u2014 compare claimed parts vs typical rear-end impact damage, identify any obviously unrelated items", "required_inputs": {}, "expected_output": "Damage plausibility assessment"},
                        {"task_id": "T011", "task_type": "manual", "api_id": None, "description": "Basic document sufficiency check \u2014 request itemised repair estimate, pre-repair photos, and garage details", "required_inputs": {}, "expected_output": "Document completeness confirmation"}
                    ]
                },
                {
                    "group_number": 4,
                    "group_name": "Behavioural & Early OSINT Screening",
                    "description": "Behavioural indicators and open-source event/vehicle screening",
                    "gate": "OPTIONAL_STOP",
                    "gate_description": "If behavioural anomalies or high online risk, escalate early. If clean, proceed to next stage.",
                    "tasks": [
                        {"task_id": "T012", "task_type": "api", "api_id": "pipl_search", "description": "Behavioural indicators \u2014 driver digital footprint validation", "required_inputs": {"full_name": "James Walker"}, "expected_output": "Social media profiles, online presence, identity consistency"},
                        {"task_id": "T013", "task_type": "api", "api_id": "zenserp_search", "description": "Open-source event/vehicle screening \u2014 prior damage postings, local accident news, garage reviews", "required_inputs": {"search_query": "j.walker88@email.co.uk"}, "expected_output": "Online mentions, vehicle history postings, repairer reviews"}
                    ]
                }
            ],
            "consolidated_risk_note": "This first-round investigation will establish: Identity risk (PASS/FAIL via RMS + Telesign + Debounce), Vehicle legitimacy (PASS/FAIL via DVLA + AVA + Experian Automotive), Narrative plausibility (PASS/FAIL via FNOL review + damage logic check), Damage plausibility (PASS/FAIL via engineering assessment of low-speed impact vs structural claims), and Behavioural indicators (PASS/FAIL via PIPL + Zenserp OSINT). The consolidated risk profile will determine whether to proceed to deeper investigation (Layer 1b/2), early escalation for suspected exaggeration, or halt if the claim fails on coverage or identity grounds.",
            "next_stage_recommendations": [
                "If all groups pass cleanly, proceed to Layer 1b/2 for baseline corroboration including repair estimate benchmarking, vehicle technical assessment, and financial motive checks",
                "If fraud indicators emerge (identity mismatch, behavioural anomalies, prior damage history), escalate to Escalation Gate for supervisor review",
                "If vehicle history reveals prior structural damage or write-off status, request independent engineer inspection",
                "If narrative is inconsistent or damage pattern misaligned, escalate for suspected exaggeration and request independent engineering assessment"
            ]
        }, indent=2)

    elif "quality-assurance evaluator" in system_prompt:
        # Attempt-aware mock: reject on attempt 1, approve on attempt 2+
        is_retry = "PRIOR EVALUATION ISSUES" in user_prompt and "N/A" not in user_prompt.split("PRIOR EVALUATION ISSUES")[1][:30]
        if not is_retry:
            # First attempt: REJECT with 2 critical issues
            return json.dumps({
                "approved": False,
                "issues": [
                    {
                        "criterion": "SOP coverage",
                        "description": "Mandatory SOP check 'mot_history' in Layer 2 has a corresponding api_task using mot_vehicle_tests, but Layer 1a mandatory check 'document_completeness' is missing a manual_task entry in the strategy for Layer 1a",
                        "severity": "critical"
                    },
                    {
                        "criterion": "Claim relevance",
                        "description": "The claim summary highlights 'inflated repair estimate' as the primary concern, but no api_task or manual_task in Layers 0-1b explicitly addresses repair cost benchmarking or estimate validation — this is deferred entirely to Layer 2",
                        "severity": "critical"
                    },
                    {
                        "criterion": "API utilisation",
                        "description": "Layer 1a re-uses rms_people_search which was already called in Layer 0 — consider whether the duplicate call adds value or could be replaced with a different check",
                        "severity": "minor"
                    }
                ],
                "guidance": "1. Add a manual_task in Layer 1a for document completeness review (check completeness of documents, request repair estimate details if missing, review VRN data from policy). 2. Add an early manual_task in Layer 1b to flag repair estimate concerns and begin preliminary cost benchmarking, rather than deferring all estimate validation to Layer 2."
            }, indent=2)
        else:
            # Retry attempt: APPROVE with 1 minor issue (acknowledging fixes)
            return json.dumps({
                "approved": True,
                "issues": [
                    {
                        "criterion": "API utilisation",
                        "description": "Layer 1a re-uses rms_people_search which was already called in Layer 0 — consider whether the duplicate call adds value",
                        "severity": "minor"
                    }
                ],
                "guidance": ""
            }, indent=2)

    else:
        return '{"error": "Unknown prompt type \u2014 no mock response available"}'


def parse_json_response(response: str) -> dict:
    """Extract and parse JSON from LLM response."""
    json_match = re.search(r'\{[\s\S]*\}', response)
    if json_match:
        try:
            return json.loads(json_match.group())
        except json.JSONDecodeError as e:
            print(f"[WARNING] Failed to parse JSON: {e}")
            return {}
    return {}


# =============================================================================
# DATA LOADERS
# =============================================================================

def load_api_catalog(path: str = None) -> dict:
    """Load and return the full API catalog JSON."""
    if path is None:
        path = config.API_CATALOG_PATH
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_sop_docx(filepath: str) -> str:
    """Load an SOP docx file using python-docx and return all text content.

    Extracts paragraphs and tables as a single plain-text string suitable
    for LLM parsing.
    """
    from docx import Document

    doc = Document(filepath)
    parts = []

    for para in doc.paragraphs:
        text = para.text.strip()
        if text:
            # Preserve heading structure
            if para.style and para.style.name.startswith("Heading"):
                level = para.style.name.replace("Heading ", "").strip()
                parts.append(f"\n{'#' * int(level) if level.isdigit() else '##'} {text}\n")
            else:
                parts.append(text)

    for table in doc.tables:
        parts.append("\n[TABLE]")
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            parts.append(" | ".join(cells))
        parts.append("[/TABLE]\n")

    return "\n".join(parts)


def load_client_subscription(client_id: str) -> dict:
    """Load a client subscription profile from input/clients/."""
    clients_dir = config.CLIENTS_DIR
    for filename in os.listdir(clients_dir):
        if filename.endswith(".json"):
            filepath = os.path.join(clients_dir, filename)
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            if data.get("client_id") == client_id:
                return data
    raise FileNotFoundError(f"No client subscription found for client_id={client_id}")


def load_claim_json(filepath: str) -> dict:
    """Load a claim JSON file."""
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


# =============================================================================
# DATA EXTRACTION & FILTERING
# =============================================================================

def extract_claim_data_points(claim_json: dict) -> dict:
    """Extract available input data points from the claim JSON.

    Returns a dict mapping input field names to their values, used to
    determine which APIs can actually be called (have required inputs).
    """
    data_points = {}
    parties = claim_json.get("parties", {})
    insured = parties.get("insured_driver", {})

    # Identity fields
    if insured.get("full_name"):
        data_points["full_name"] = insured["full_name"]
    if insured.get("first_name") and insured.get("last_name"):
        data_points["full_name"] = f"{insured['first_name']} {insured['last_name']}"
    if insured.get("date_of_birth"):
        data_points["date_of_birth"] = insured["date_of_birth"]

    # Contact fields
    if insured.get("phone_number"):
        data_points["phone_number"] = insured["phone_number"]
    if insured.get("email"):
        data_points["email"] = insured["email"]

    # Address fields
    address = insured.get("address", {})
    if address.get("postcode"):
        data_points["postcode"] = address["postcode"]
    if address.get("line_1"):
        data_points["address_line_1"] = address["line_1"]
        data_points["address"] = address["line_1"]
    full_address_parts = [
        address.get("line_1", ""),
        address.get("city", ""),
        address.get("postcode", ""),
    ]
    full_address = ", ".join(p for p in full_address_parts if p)
    if full_address:
        data_points["address"] = full_address

    # Vehicle fields
    vehicle = insured.get("vehicle", {})
    if vehicle.get("vrn"):
        data_points["vrn"] = vehicle["vrn"]

    # Search term (name-based)
    if data_points.get("full_name"):
        data_points["search_term"] = data_points["full_name"]
    if insured.get("email"):
        data_points["search_query"] = insured["email"]

    return data_points


def flatten_api_catalog(catalog: dict) -> dict:
    """Flatten the nested provider->apis structure into a flat dict of api_id -> api_details."""
    flat = {}
    providers = catalog.get("providers", {})
    for provider_key, provider_data in providers.items():
        provider_name = provider_data.get("provider_name", provider_key)
        apis = provider_data.get("apis", {})
        for api_id, api_details in apis.items():
            entry = dict(api_details)
            entry["provider"] = provider_name
            entry["provider_key"] = provider_key
            flat[api_id] = entry
    return flat


def filter_apis_by_region(catalog_flat: dict, region: str) -> dict:
    """Filter a flat API catalog to include only region-relevant APIs.

    Keeps APIs matching the given region or 'global'.
    """
    return {
        api_id: details
        for api_id, details in catalog_flat.items()
        if details.get("region") in (region, "global")
    }
