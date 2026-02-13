import json
import os
from typing import List, TypedDict

from langgraph.graph import StateGraph, END

import config
import prompts
import utils


# =============================================================================
# STATE DEFINITION
# =============================================================================

class AgentState(TypedDict):
    # INPUTS
    claim_json: dict
    sop_docx_text: str
    api_catalog: dict
    client_subscription: dict
    claim_region: str

    # SOP PARSING (Node 2 — LLM)
    sop_parsed: dict

    # CLAIM SUMMARY (Node 3 — LLM)
    claim_summary: str
    claim_metadata: dict

    # API AVAILABILITY (Node 4 — Python)
    available_apis: dict
    unavailable_apis: List[dict]
    api_cost_budget: dict
    available_claim_data_points: dict

    # STRATEGY (Node 5 — LLM)
    dlb_strategy: dict

    # TASK TREE (Node 6 — LLM)
    task_tree: dict

    # VALIDATION (Node 7 — Python)
    validation_result: dict
    final_output: dict

    # METADATA
    audit_trail: List[str]
    llm_responses: dict
    status: str
    errors: List[str]


# =============================================================================
# NODE 1: CLAIM INTAKE (Python)
# =============================================================================

def claim_intake_node(state: AgentState) -> dict:
    """Load claim JSON, SOP docx text, api_catalog, and client subscription."""
    print("--- [Node 1] Claim Intake ---")

    claim_json = state["claim_json"]
    errors = list(state.get("errors", []))
    audit = list(state.get("audit_trail", []))

    # Extract claim metadata
    claim_type = claim_json.get("claim_type", "")
    claim_ref = claim_json.get("claim_reference", "")
    client_info = claim_json.get("client", {})
    client_id = client_info.get("client_id", "")

    # Detect region from insured party address
    parties = claim_json.get("parties", {})
    insured = parties.get("insured_driver", {})
    address = insured.get("address", {})
    claim_region = address.get("region", "uk")

    # Load API catalog
    try:
        api_catalog = utils.load_api_catalog()
    except Exception as e:
        errors.append(f"Failed to load API catalog: {e}")
        api_catalog = {}

    # Load SOP docx
    sop_docx_text = ""
    sop_filename = config.CLAIM_TYPE_TO_SOP_DOCX.get(claim_type)
    if sop_filename:
        sop_path = os.path.join(config.SOP_DOCX_DIR, sop_filename)
        try:
            sop_docx_text = utils.load_sop_docx(sop_path)
            audit.append(f"Loaded SOP docx: {sop_filename} ({len(sop_docx_text)} chars)")
        except Exception as e:
            errors.append(f"Failed to load SOP docx: {e}")
    else:
        errors.append(f"No SOP docx mapping for claim type: {claim_type}")

    # Load client subscription
    client_subscription = {}
    if client_id:
        try:
            client_subscription = utils.load_client_subscription(client_id)
            audit.append(f"Loaded client subscription: {client_subscription.get('client_name', client_id)}")
        except Exception as e:
            errors.append(f"Failed to load client subscription: {e}")

    # Build claim metadata
    claim_metadata = {
        "claim_reference": claim_ref,
        "claim_type": claim_type,
        "reserve_gbp": claim_json.get("reserve_gbp", 0),
        "loss_date": claim_json.get("loss_date", ""),
        "referral_type": claim_json.get("referral_type", ""),
        "concern_type": claim_json.get("incident", {}).get("concern_type", ""),
        "client_name": client_info.get("client_name", ""),
        "region": claim_region,
    }

    audit.append(f"Claim intake complete: {claim_ref} ({claim_type}), region={claim_region}")

    return {
        "claim_json": claim_json,
        "sop_docx_text": sop_docx_text,
        "api_catalog": api_catalog,
        "client_subscription": client_subscription,
        "claim_region": claim_region,
        "claim_metadata": claim_metadata,
        "audit_trail": audit,
        "errors": errors,
        "status": "INTAKE_COMPLETE",
    }


# =============================================================================
# NODE 2: SOP PARSER (LLM)
# =============================================================================

def sop_parser_node(state: AgentState) -> dict:
    """Parse raw SOP docx text into structured JSON using LLM."""
    print("--- [Node 2] SOP Parser ---")

    audit = list(state.get("audit_trail", []))
    errors = list(state.get("errors", []))
    llm_responses = dict(state.get("llm_responses", {}))

    sop_docx_text = state.get("sop_docx_text", "")
    if not sop_docx_text:
        errors.append("SOP docx text is empty — cannot parse SOP")
        return {
            "sop_parsed": {},
            "audit_trail": audit + ["SOP Parser: SKIPPED — no SOP text available"],
            "errors": errors,
            "llm_responses": llm_responses,
            "status": "SOP_PARSE_FAILED",
        }

    # Build a compact API catalog summary for the LLM
    catalog_flat = utils.flatten_api_catalog(state.get("api_catalog", {}))
    catalog_summary = json.dumps(
        {api_id: {"api_name": d["api_name"], "category": d["category"], "region": d["region"]}
         for api_id, d in catalog_flat.items()},
        indent=2
    )

    user_prompt = prompts.SOP_PARSER_USER_PROMPT.format(
        sop_docx_text=sop_docx_text,
        api_catalog_summary=catalog_summary,
    )

    response = utils.call_llm(prompts.SOP_PARSER_SYSTEM_PROMPT, user_prompt)
    sop_parsed = utils.parse_json_response(response)
    llm_responses["sop_parser"] = sop_parsed

    layer_count = len(sop_parsed.get("layers", []))
    audit.append(f"SOP Parser: Parsed {layer_count} DLB layers from SOP docx")

    return {
        "sop_parsed": sop_parsed,
        "audit_trail": audit,
        "errors": errors,
        "llm_responses": llm_responses,
        "status": "SOP_PARSED",
    }


# =============================================================================
# NODE 3: CLAIM SUMMARY (LLM)
# =============================================================================

def claim_summary_node(state: AgentState) -> dict:
    """Generate a natural language claim summary from the claim JSON."""
    print("--- [Node 3] Claim Summary ---")

    audit = list(state.get("audit_trail", []))
    llm_responses = dict(state.get("llm_responses", {}))

    user_prompt = prompts.CLAIM_SUMMARY_USER_PROMPT.format(
        claim_json=json.dumps(state.get("claim_json", {}), indent=2)
    )

    response = utils.call_llm(prompts.CLAIM_SUMMARY_SYSTEM_PROMPT, user_prompt)
    llm_responses["claim_summary"] = response

    audit.append(f"Claim Summary: Generated ({len(response)} chars)")

    return {
        "claim_summary": response,
        "audit_trail": audit,
        "llm_responses": llm_responses,
    }


# =============================================================================
# NODE 4: API AVAILABILITY (Python)
# =============================================================================

def api_availability_node(state: AgentState) -> dict:
    """Cross-reference parsed SOP checks vs client subscription vs claim data."""
    print("--- [Node 4] API Availability ---")

    audit = list(state.get("audit_trail", []))
    errors = list(state.get("errors", []))

    catalog = state.get("api_catalog", {})
    subscription = state.get("client_subscription", {})
    claim_json = state.get("claim_json", {})
    region = state.get("claim_region", "uk")

    # Flatten catalog and filter by region
    catalog_flat = utils.flatten_api_catalog(catalog)
    region_apis = utils.filter_apis_by_region(catalog_flat, region)

    # Get subscribed API IDs
    subscribed_ids = set(subscription.get("subscribed_apis", []))

    # Extract available claim data points
    claim_data_points = utils.extract_claim_data_points(claim_json)

    # Classify APIs
    available_apis = {}
    unavailable_apis = []

    for api_id, details in region_apis.items():
        if api_id in subscribed_ids:
            # Check if we have the required inputs
            required = set(details.get("required_inputs", []))
            have = set(claim_data_points.keys())
            missing_inputs = required - have
            if not missing_inputs:
                available_apis[api_id] = details
            else:
                unavailable_apis.append({
                    "api_id": api_id,
                    "api_name": details.get("api_name", api_id),
                    "reason": "missing_input",
                    "missing_inputs": list(missing_inputs),
                })
        else:
            unavailable_apis.append({
                "api_id": api_id,
                "api_name": details.get("api_name", api_id),
                "reason": "no_subscription",
            })

    # Also flag region-excluded APIs
    for api_id, details in catalog_flat.items():
        if api_id not in region_apis and api_id not in [u["api_id"] for u in unavailable_apis]:
            unavailable_apis.append({
                "api_id": api_id,
                "api_name": details.get("api_name", api_id),
                "reason": "region_mismatch",
                "api_region": details.get("region", "unknown"),
            })

    # Calculate budget
    budget_rules = subscription.get("budget_rules", {})
    reserve = claim_json.get("reserve_gbp", 0)
    high_value_threshold = budget_rules.get("high_value_threshold_gbp", 10000)
    if reserve >= high_value_threshold:
        budget_gbp = budget_rules.get("high_value_budget_gbp", 150.0)
    else:
        budget_gbp = budget_rules.get("default_budget_gbp", 50.0)

    api_cost_budget = {
        "budget_gbp": budget_gbp,
        "total_available_api_cost_gbp": sum(
            d.get("cost_per_call_gbp", 0) for d in available_apis.values()
        ),
    }

    audit.append(
        f"API Availability: {len(available_apis)} available, "
        f"{len(unavailable_apis)} unavailable, budget=£{budget_gbp}"
    )

    return {
        "available_apis": available_apis,
        "unavailable_apis": unavailable_apis,
        "api_cost_budget": api_cost_budget,
        "available_claim_data_points": claim_data_points,
        "audit_trail": audit,
        "errors": errors,
    }


# =============================================================================
# NODE 5: STRATEGY (LLM)
# =============================================================================

def strategy_node(state: AgentState) -> dict:
    """Generate DLB-aligned intelligence collection strategy."""
    print("--- [Node 5] Strategy ---")

    audit = list(state.get("audit_trail", []))
    llm_responses = dict(state.get("llm_responses", {}))

    available_apis_summary = {
        api_id: {
            "api_name": d.get("api_name"),
            "cost_gbp": d.get("cost_per_call_gbp"),
            "category": d.get("category"),
            "evidence_category": d.get("evidence_category"),
            "required_inputs": d.get("required_inputs"),
        }
        for api_id, d in state.get("available_apis", {}).items()
    }

    catalog_flat = utils.flatten_api_catalog(state.get("api_catalog", {}))
    catalog_flat_summary = {
        api_id: {
            "api_name": d.get("api_name"),
            "cost_gbp": d.get("cost_per_call_gbp"),
            "category": d.get("category"),
            "region": d.get("region"),
            "dlb_default_layers": d.get("dlb_default_layers"),
        }
        for api_id, d in catalog_flat.items()
    }

    budget_gbp = state.get("api_cost_budget", {}).get("budget_gbp", 50.0)

    user_prompt = prompts.STRATEGY_USER_PROMPT.format(
        claim_summary=state.get("claim_summary", ""),
        claim_metadata=json.dumps(state.get("claim_metadata", {}), indent=2),
        sop_parsed=json.dumps(state.get("sop_parsed", {}), indent=2),
        available_apis=json.dumps(available_apis_summary, indent=2),
        unavailable_apis=json.dumps(state.get("unavailable_apis", []), indent=2),
        budget_gbp=budget_gbp,
        claim_data_points=json.dumps(state.get("available_claim_data_points", {}), indent=2),
        api_catalog_flat=json.dumps(catalog_flat_summary, indent=2),
    )

    response = utils.call_llm(prompts.STRATEGY_SYSTEM_PROMPT, user_prompt)
    dlb_strategy = utils.parse_json_response(response)
    llm_responses["strategy"] = dlb_strategy

    layer_count = len(dlb_strategy.get("layers", []))
    total_cost = dlb_strategy.get("total_estimated_cost_gbp", 0)
    audit.append(f"Strategy: {layer_count} layers, estimated cost £{total_cost}")

    return {
        "dlb_strategy": dlb_strategy,
        "audit_trail": audit,
        "llm_responses": llm_responses,
    }


# =============================================================================
# NODE 6: TASK TREE (LLM)
# =============================================================================

def task_tree_node(state: AgentState) -> dict:
    """Generate hierarchical grouped task tree with STOP/PASS gates."""
    print("--- [Node 6] Task Tree ---")

    audit = list(state.get("audit_trail", []))
    llm_responses = dict(state.get("llm_responses", {}))

    available_apis_summary = {
        api_id: {
            "api_name": d.get("api_name"),
            "cost_gbp": d.get("cost_per_call_gbp"),
            "evidence_category": d.get("evidence_category"),
        }
        for api_id, d in state.get("available_apis", {}).items()
    }

    user_prompt = prompts.TASK_TREE_USER_PROMPT.format(
        dlb_strategy=json.dumps(state.get("dlb_strategy", {}), indent=2),
        available_apis=json.dumps(available_apis_summary, indent=2),
        claim_data_points=json.dumps(state.get("available_claim_data_points", {}), indent=2),
        claim_metadata=json.dumps(state.get("claim_metadata", {}), indent=2),
    )

    response = utils.call_llm(prompts.TASK_TREE_SYSTEM_PROMPT, user_prompt)
    task_tree = utils.parse_json_response(response)
    llm_responses["task_tree"] = task_tree

    group_count = len(task_tree.get("groups", []))
    total_cost = task_tree.get("total_first_round_cost_gbp", 0)
    audit.append(f"Task Tree: {group_count} groups, first-round cost £{total_cost}")

    return {
        "task_tree": task_tree,
        "audit_trail": audit,
        "llm_responses": llm_responses,
    }


# =============================================================================
# NODE 7: VALIDATION (Python)
# =============================================================================

def validation_node(state: AgentState) -> dict:
    """Budget validation, SOP compliance check, compile final output."""
    print("--- [Node 7] Validation ---")

    audit = list(state.get("audit_trail", []))
    errors = list(state.get("errors", []))

    task_tree = state.get("task_tree", {})
    dlb_strategy = state.get("dlb_strategy", {})
    budget_info = state.get("api_cost_budget", {})
    budget_gbp = budget_info.get("budget_gbp", 50.0)

    # Budget validation
    first_round_cost = task_tree.get("total_first_round_cost_gbp", 0)
    strategy_cost = dlb_strategy.get("total_estimated_cost_gbp", 0)

    budget_ok = first_round_cost <= budget_gbp
    if not budget_ok:
        errors.append(
            f"First-round cost £{first_round_cost} exceeds budget £{budget_gbp}"
        )

    # SOP compliance: check that sop_parsed layers are represented in strategy
    sop_layers = {
        layer["layer_id"]
        for layer in state.get("sop_parsed", {}).get("layers", [])
    }
    strategy_layers = {
        layer["layer_id"]
        for layer in dlb_strategy.get("layers", [])
    }
    missing_layers = sop_layers - strategy_layers
    if missing_layers:
        errors.append(f"Strategy missing SOP layers: {missing_layers}")

    validation_result = {
        "budget_gbp": budget_gbp,
        "first_round_cost_gbp": first_round_cost,
        "full_strategy_cost_gbp": strategy_cost,
        "budget_compliant": budget_ok,
        "sop_layers_covered": list(strategy_layers & sop_layers),
        "sop_layers_missing": list(missing_layers),
        "errors": errors,
        "valid": len(errors) == 0,
    }

    # Compile final output
    final_output = {
        "claim_metadata": state.get("claim_metadata", {}),
        "claim_summary": state.get("claim_summary", ""),
        "sop_parsed": state.get("sop_parsed", {}),
        "dlb_strategy": dlb_strategy,
        "task_tree": task_tree,
        "validation": validation_result,
        "audit_trail": audit,
    }

    status = "COMPLETE" if validation_result["valid"] else "COMPLETE_WITH_WARNINGS"
    audit.append(f"Validation: {'PASS' if validation_result['valid'] else 'WARNINGS'}")

    return {
        "validation_result": validation_result,
        "final_output": final_output,
        "audit_trail": audit,
        "errors": errors,
        "status": status,
    }


# =============================================================================
# CONDITIONAL ROUTING
# =============================================================================

def should_continue_after_availability(state: AgentState) -> str:
    """After api_availability_node: short-circuit to END if critical errors."""
    sop_parsed = state.get("sop_parsed", {})
    available_apis = state.get("available_apis", {})
    errors = state.get("errors", [])

    # Critical: SOP parsing failed entirely
    if not sop_parsed or not sop_parsed.get("layers"):
        print("[ROUTING] SOP parsing failed — short-circuiting to validation")
        return "validation_node"

    # Critical: zero APIs available
    if not available_apis:
        print("[ROUTING] Zero APIs available — short-circuiting to validation")
        return "validation_node"

    return "strategy_node"


# =============================================================================
# GRAPH CONSTRUCTION
# =============================================================================

def build_graph():
    """Build and compile the 7-node LangGraph workflow."""
    workflow = StateGraph(AgentState)

    # Add nodes
    workflow.add_node("claim_intake", claim_intake_node)
    workflow.add_node("sop_parser", sop_parser_node)
    workflow.add_node("claim_summary", claim_summary_node)
    workflow.add_node("api_availability", api_availability_node)
    workflow.add_node("strategy", strategy_node)
    workflow.add_node("task_tree", task_tree_node)
    workflow.add_node("validation", validation_node)

    # Define edges
    workflow.set_entry_point("claim_intake")
    workflow.add_edge("claim_intake", "sop_parser")
    workflow.add_edge("sop_parser", "claim_summary")
    workflow.add_edge("claim_summary", "api_availability")

    # Conditional after api_availability
    workflow.add_conditional_edges(
        "api_availability",
        should_continue_after_availability,
        {
            "strategy_node": "strategy",
            "validation_node": "validation",
        }
    )

    workflow.add_edge("strategy", "task_tree")
    workflow.add_edge("task_tree", "validation")
    workflow.add_edge("validation", END)

    return workflow.compile()


# =============================================================================
# OUTPUT FORMATTING
# =============================================================================

def print_formatted_output(final_state: dict):
    """Print the final output in a readable format."""
    import sys, io
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

    output = final_state.get("final_output", final_state)

    print("\n" + "=" * 70)
    print("INTELLIGENCE ANALYST AGENT — FINAL OUTPUT")
    print("=" * 70)

    # Claim Summary
    print("\n--- CLAIM SUMMARY ---")
    print(output.get("claim_summary", "No summary generated."))

    # Strategy overview
    strategy = output.get("dlb_strategy", {})
    if strategy:
        print(f"\n--- DLB STRATEGY ---")
        print(f"  Title: {strategy.get('strategy_title', 'N/A')}")
        print(f"  Claim: {strategy.get('claim_reference', 'N/A')}")
        print(f"  Estimated Cost: £{strategy.get('total_estimated_cost_gbp', 0)}")
        print(f"  Budget: £{strategy.get('budget_gbp', 0)}")
        for layer in strategy.get("layers", []):
            print(f"\n  Layer {layer.get('layer_id', '?')}: {layer.get('layer_name', '')}")
            for t in layer.get("api_tasks", []):
                print(f"    [API] {t.get('api_id', '?')} — £{t.get('cost_gbp', 0)} — {t.get('rationale', '')}")
            for t in layer.get("manual_tasks", []):
                print(f"    [MANUAL] {t.get('description', '')}")
            for s in layer.get("skipped_checks", []):
                print(f"    [SKIPPED] {s.get('check_id', '?')} — {s.get('reason', '')}")
            gate = layer.get("gate", {})
            if gate:
                print(f"    [GATE] {gate.get('logic', 'N/A')}")

    # Task tree
    tree = output.get("task_tree", {})
    if tree:
        print(f"\n--- TASK TREE (First Round) ---")
        print(f"  Total Cost: £{tree.get('total_first_round_cost_gbp', 0)}")
        for group in tree.get("groups", []):
            print(f"\n  Group {group.get('group_number', '?')}: {group.get('group_name', '')}")
            print(f"    Gate: {group.get('gate', '')} — {group.get('gate_description', '')}")
            for task in group.get("tasks", []):
                cost_str = f"£{task.get('cost_gbp', 0)}" if task.get("task_type") == "api" else "manual"
                print(f"    - [{task.get('task_type', '?').upper()}] {task.get('description', '')} ({cost_str})")
        if tree.get("consolidated_risk_note"):
            print(f"\n  Risk Note: {tree['consolidated_risk_note']}")
        for rec in tree.get("next_stage_recommendations", []):
            print(f"  Next: {rec}")

    # Validation
    validation = output.get("validation", {})
    if validation:
        print(f"\n--- VALIDATION ---")
        print(f"  Budget Compliant: {validation.get('budget_compliant', 'N/A')}")
        print(f"  First Round Cost: £{validation.get('first_round_cost_gbp', 0)}")
        print(f"  Budget: £{validation.get('budget_gbp', 0)}")
        if validation.get("errors"):
            print(f"  Warnings: {validation['errors']}")

    # Audit trail
    print(f"\n--- AUDIT TRAIL ---")
    for entry in output.get("audit_trail", final_state.get("audit_trail", [])):
        print(f"  - {entry}")


# =============================================================================
# EXAMPLE EXECUTION
# =============================================================================

if __name__ == "__main__":
    mock_mode = not utils._get_active_api_key()

    if mock_mode:
        print("=" * 70)
        print(f"RUNNING IN MOCK MODE (no API key set for {config.LLM_PROVIDER})")
        print("LLM calls will return realistic stub responses.")
        print("Set the appropriate API key in .env for real LLM reasoning.")
        print("=" * 70 + "\n")

    sample_path = os.path.join("sample_claims", "clm90452.json")
    claim_json = utils.load_claim_json(sample_path)

    initial_state = {
        "claim_json": claim_json,
        "sop_docx_text": "",
        "api_catalog": {},
        "client_subscription": {},
        "claim_region": "",
        "sop_parsed": {},
        "claim_summary": "",
        "claim_metadata": {},
        "available_apis": {},
        "unavailable_apis": [],
        "api_cost_budget": {},
        "available_claim_data_points": {},
        "dlb_strategy": {},
        "task_tree": {},
        "validation_result": {},
        "final_output": {},
        "audit_trail": [],
        "llm_responses": {},
        "status": "STARTING",
        "errors": [],
    }

    print("Starting AI Intelligence Analyst Agent...")
    if mock_mode:
        print("Using LLM: MOCK MODE (no API key)")
    else:
        print(f"Using LLM: {config.LLM_PROVIDER} / {config.AZURE_OPENAI_MODEL}")
    print(f"Claim: {claim_json.get('claim_reference', 'unknown')}")
    print("-" * 70)

    app = build_graph()

    # Save architecture diagram
    try:
        graph_png = app.get_graph().draw_mermaid_png()
        os.makedirs("output", exist_ok=True)
        graph_path = os.path.join("output", "architecture.png")
        with open(graph_path, "wb") as f:
            f.write(graph_png)
        print(f"Architecture diagram saved to: {graph_path}")
    except Exception as e:
        print(f"Could not generate architecture diagram: {e}")

    final_state = app.invoke(initial_state)

    print_formatted_output(final_state)

    # Save output to file
    from datetime import datetime, timezone
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)
    claim_ref = claim_json.get("claim_reference", "unknown").lower()
    output_path = os.path.join(output_dir, f"{claim_ref}_output.json")
    output_data = final_state.get("final_output", {})
    output_data["generated_at"] = datetime.now(timezone.utc).isoformat()
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output_data, f, indent=2, default=str)
    print(f"\nOutput saved to: {output_path}")
