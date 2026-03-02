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

    # CLAIM SUMMARY (Node 2 — LLM)
    claim_summary: str
    claim_metadata: dict

    # CLIENT-SPECIFIC SOP (Node 3 — LLM + Python)
    client_sop: dict

    # STRATEGY (Node 4 — LLM)
    dlb_strategy: dict

    # EVALUATOR (Node 5b — LLM)
    evaluation_result: dict
    strategy_retry_count: int
    evaluation_feedback: str

    # TASK TREE (Node 6 — LLM)
    task_tree: dict

    # VALIDATION (Node 7 — Python)
    validation_result: dict
    final_output: dict

    # TRANSPARENCY & DECISION LOGGING
    decision_log: List[dict]
    evaluation_history: List[dict]
    strategy_history: List[dict]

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
    decision_log = list(state.get("decision_log", []))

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
        "sop_filename": sop_filename or "",
    }

    audit.append(f"Claim intake complete: {claim_ref} ({claim_type}), region={claim_region}")

    subscribed_api_count = len(client_subscription.get("subscribed_apis", []))
    decision_log.append({
        "node": "claim_intake",
        "summary": f"Ingested claim {claim_ref} ({claim_type}), region={claim_region}",
        "details": {
            "sop_file": sop_filename or "NONE",
            "sop_mapping_used": f"CLAIM_TYPE_TO_SOP_DOCX[{claim_type!r}]",
            "client_name": client_info.get("client_name", "unknown"),
            "subscribed_api_count": subscribed_api_count,
            "claim_data_fields": list(claim_metadata.keys()),
            "region": claim_region,
            "region_source": "parties.insured_driver.address.region",
        },
    })

    return {
        "claim_json": claim_json,
        "sop_docx_text": sop_docx_text,
        "api_catalog": api_catalog,
        "client_subscription": client_subscription,
        "claim_region": claim_region,
        "claim_metadata": claim_metadata,
        "decision_log": decision_log,
        "audit_trail": audit,
        "errors": errors,
        "status": "INTAKE_COMPLETE",
    }


# =============================================================================
# NODE 2: CLAIM SUMMARY (LLM)
# =============================================================================

def claim_summary_node(state: AgentState) -> dict:
    """Generate a natural language claim summary from the claim JSON."""
    print("--- [Node 2] Claim Summary ---")

    audit = list(state.get("audit_trail", []))
    decision_log = list(state.get("decision_log", []))
    llm_responses = dict(state.get("llm_responses", {}))

    mock_mode = not utils._get_active_api_key()

    user_prompt = prompts.CLAIM_SUMMARY_USER_PROMPT.format(
        claim_json=json.dumps(state.get("claim_json", {}), indent=2)
    )

    response = utils.call_llm(prompts.CLAIM_SUMMARY_SYSTEM_PROMPT, user_prompt)
    llm_responses["claim_summary"] = response

    audit.append(f"Claim Summary: Generated ({len(response)} chars)")

    decision_log.append({
        "node": "claim_summary",
        "summary": f"Generated claim summary ({len(response)} chars)",
        "details": {
            "llm_mode": "mock" if mock_mode else "real",
            "response_length": len(response),
        },
    })

    return {
        "claim_summary": response,
        "decision_log": decision_log,
        "audit_trail": audit,
        "llm_responses": llm_responses,
    }


# =============================================================================
# NODE 3: CLIENT-SPECIFIC SOP (LLM + Python)
# =============================================================================

def client_sop_node(state: AgentState) -> dict:
    """Parse SOP via LLM, then annotate each check with API availability."""
    print("--- [Node 3] Client-Specific SOP ---")

    audit = list(state.get("audit_trail", []))
    errors = list(state.get("errors", []))
    decision_log = list(state.get("decision_log", []))
    llm_responses = dict(state.get("llm_responses", {}))

    # ── Phase 1: LLM SOP Parsing (with cache) ──
    sop_docx_text = state.get("sop_docx_text", "")
    if not sop_docx_text:
        errors.append("SOP docx text is empty — cannot parse SOP")
        return {
            "client_sop": {},
            "audit_trail": audit + ["Client SOP Phase 1: SKIPPED — no SOP text available"],
            "errors": errors,
            "llm_responses": llm_responses,
            "status": "SOP_PARSE_FAILED",
        }

    catalog_flat = utils.flatten_api_catalog(state.get("api_catalog", {}))

    # Derive cache path from SOP filename
    sop_filename = state.get("claim_metadata", {}).get("sop_filename", "")
    cache_hit = False
    if sop_filename:
        import re
        cache_basename = re.sub(r'\.docx$', '', sop_filename, flags=re.IGNORECASE)
        cache_basename = re.sub(r'[^\w]+', '_', cache_basename).strip('_').lower() + ".json"
        cache_path = os.path.join(config.SOP_CACHE_DIR, cache_basename)

        if os.path.exists(cache_path):
            try:
                with open(cache_path, "r", encoding="utf-8") as f:
                    sop_parsed = json.load(f)
                cache_hit = True
                print(f"  [Cache] Loaded from cache: {cache_path}")
            except Exception as e:
                print(f"  [Cache] Failed to load cache ({e}), will re-parse via LLM")

    if not cache_hit:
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

        # Save to cache
        if sop_filename:
            try:
                os.makedirs(config.SOP_CACHE_DIR, exist_ok=True)
                with open(cache_path, "w", encoding="utf-8") as f:
                    json.dump(sop_parsed, f, indent=2)
                print(f"  [Cache] Parsed and cached: {cache_path}")
            except Exception as e:
                print(f"  [Cache] Failed to write cache ({e})")

    llm_responses["sop_parser"] = sop_parsed

    layer_count = len(sop_parsed.get("layers", []))
    layer_ids = [l.get("layer_id", "?") for l in sop_parsed.get("layers", [])]
    cache_label = "from cache" if cache_hit else "via LLM"
    audit.append(f"Client SOP Phase 1: Parsed {layer_count} DLB layers from SOP docx ({cache_label})")

    decision_log.append({
        "node": "client_sop",
        "phase": "Phase 1: SOP Parsing",
        "summary": f"Parsed {layer_count} DLB layers from SOP docx ({cache_label})",
        "details": {
            "layer_count": layer_count,
            "layer_ids": layer_ids,
            "cache_hit": cache_hit,
        },
    })

    # ── Phase 2: API Availability (Python) ──
    catalog = state.get("api_catalog", {})
    subscription = state.get("client_subscription", {})
    claim_json = state.get("claim_json", {})
    region = state.get("claim_region", "uk")

    region_apis = utils.filter_apis_by_region(catalog_flat, region)
    subscribed_ids = set(subscription.get("subscribed_apis", []))
    claim_data_points = utils.extract_claim_data_points(claim_json)

    # Build per-API availability index
    api_availability_index = {}  # api_id -> {status, reason, ...details}
    available_apis_flat = {}

    for api_id, details in region_apis.items():
        if api_id in subscribed_ids:
            required = set(details.get("required_inputs", []))
            have = set(claim_data_points.keys())
            missing_inputs = required - have
            if not missing_inputs:
                api_availability_index[api_id] = {
                    "status": "available",
                    "reason": None,
                }
                available_apis_flat[api_id] = details
            else:
                api_availability_index[api_id] = {
                    "status": "unavailable",
                    "reason": "missing_input",
                    "missing_inputs": list(missing_inputs),
                }
        else:
            api_availability_index[api_id] = {
                "status": "unavailable",
                "reason": "no_subscription",
            }

    # Region-excluded APIs
    for api_id, details in catalog_flat.items():
        if api_id not in region_apis and api_id not in api_availability_index:
            api_availability_index[api_id] = {
                "status": "unavailable",
                "reason": "region_mismatch",
                "api_region": details.get("region", "unknown"),
            }

    # Build per-reason breakdown for decision log
    exclusion_reasons = {}  # reason -> list of api_ids
    for api_id, info in api_availability_index.items():
        if info["status"] == "unavailable":
            reason = info.get("reason", "unknown")
            exclusion_reasons.setdefault(reason, []).append(api_id)

    audit.append(
        f"Client SOP Phase 2: {len(available_apis_flat)} APIs available, "
        f"{sum(1 for v in api_availability_index.values() if v['status'] == 'unavailable')} unavailable"
    )

    decision_log.append({
        "node": "client_sop",
        "phase": "Phase 2: API Availability",
        "summary": (
            f"{len(available_apis_flat)} APIs available, "
            f"{sum(len(v) for v in exclusion_reasons.values())} excluded"
        ),
        "details": {
            "available_count": len(available_apis_flat),
            "excluded_per_reason": {
                reason: {"count": len(ids), "api_ids": ids}
                for reason, ids in exclusion_reasons.items()
            },
        },
    })

    # ── Phase 3: Annotation (Python) ──
    total_checks = 0
    executable_checks = 0
    non_executable_checks = 0
    reasons_breakdown = {}

    for layer in sop_parsed.get("layers", []):
        layer_total = 0
        layer_executable = 0
        layer_non_executable = 0

        for check in layer.get("checks", []):
            layer_total += 1
            total_checks += 1

            if check.get("check_type") == "manual":
                # Manual checks are always executable
                check["is_executable"] = True
                check["api_availability"] = []
                layer_executable += 1
                executable_checks += 1
            else:
                # API checks: look up each default_api_id
                api_avail_list = []
                any_available = False
                for api_id in check.get("default_api_ids", []):
                    entry = api_availability_index.get(api_id, {
                        "status": "unavailable",
                        "reason": "not_in_catalog",
                    })
                    api_entry = {"api_id": api_id, **entry}
                    # Add API details if available
                    if api_id in available_apis_flat:
                        api_entry["api_name"] = available_apis_flat[api_id].get("api_name", api_id)
                        api_entry["cost_per_call_gbp"] = available_apis_flat[api_id].get("cost_per_call_gbp", 0)
                    elif api_id in catalog_flat:
                        api_entry["api_name"] = catalog_flat[api_id].get("api_name", api_id)
                    api_avail_list.append(api_entry)
                    if entry.get("status") == "available":
                        any_available = True

                check["api_availability"] = api_avail_list
                check["is_executable"] = any_available

                if any_available:
                    layer_executable += 1
                    executable_checks += 1
                else:
                    layer_non_executable += 1
                    non_executable_checks += 1
                    # Track reasons
                    for api_entry in api_avail_list:
                        reason = api_entry.get("reason", "unknown")
                        if reason:
                            reasons_breakdown[reason] = reasons_breakdown.get(reason, 0) + 1

        layer["layer_feasibility"] = {
            "total_checks": layer_total,
            "executable": layer_executable,
            "non_executable": layer_non_executable,
        }

    # Build the client-specific SOP
    client_sop = {
        "sop_title": sop_parsed.get("sop_title", ""),
        "line_of_business": sop_parsed.get("line_of_business", ""),
        "escalation_gate": sop_parsed.get("escalation_gate", {}),
        "feasibility_summary": {
            "total_checks": total_checks,
            "executable_checks": executable_checks,
            "non_executable_checks": non_executable_checks,
            "reasons_breakdown": reasons_breakdown,
        },
        "available_apis_flat": available_apis_flat,
        "available_claim_data_points": claim_data_points,
        "layers": sop_parsed.get("layers", []),
    }

    audit.append(
        f"Client SOP Phase 3: {executable_checks}/{total_checks} checks executable, "
        f"{non_executable_checks} non-executable"
    )

    # Per-layer feasibility for decision log
    layer_feasibility = {}
    for layer in sop_parsed.get("layers", []):
        lid = layer.get("layer_id", "?")
        feas = layer.get("layer_feasibility", {})
        layer_feasibility[lid] = {
            "executable": feas.get("executable", 0),
            "non_executable": feas.get("non_executable", 0),
        }

    decision_log.append({
        "node": "client_sop",
        "phase": "Phase 3: Feasibility Annotation",
        "summary": f"{executable_checks}/{total_checks} checks executable, {non_executable_checks} non-executable",
        "details": {
            "total_checks": total_checks,
            "executable_checks": executable_checks,
            "non_executable_checks": non_executable_checks,
            "layer_feasibility": layer_feasibility,
        },
    })

    return {
        "client_sop": client_sop,
        "decision_log": decision_log,
        "audit_trail": audit,
        "errors": errors,
        "llm_responses": llm_responses,
        "status": "CLIENT_SOP_COMPLETE",
    }


# =============================================================================
# NODE 4: STRATEGY (LLM)
# =============================================================================

def strategy_node(state: AgentState) -> dict:
    """Generate DLB-aligned intelligence collection strategy."""
    retry_count = state.get("strategy_retry_count", 0)
    is_retry = retry_count > 0 and state.get("evaluation_feedback", "")
    print(f"--- [Node 4] Strategy {'(retry ' + str(retry_count) + ')' if is_retry else ''} ---")

    audit = list(state.get("audit_trail", []))
    decision_log = list(state.get("decision_log", []))
    strategy_history = list(state.get("strategy_history", []))
    llm_responses = dict(state.get("llm_responses", {}))

    client_sop = state.get("client_sop", {})

    available_apis_summary = {
        api_id: {
            "api_name": d.get("api_name"),
            "category": d.get("category"),
            "evidence_category": d.get("evidence_category"),
            "required_inputs": d.get("required_inputs"),
        }
        for api_id, d in client_sop.get("available_apis_flat", {}).items()
    }

    catalog_flat = utils.flatten_api_catalog(state.get("api_catalog", {}))
    catalog_flat_summary = {
        api_id: {
            "api_name": d.get("api_name"),
            "category": d.get("category"),
            "region": d.get("region"),
            "dlb_default_layers": d.get("dlb_default_layers"),
        }
        for api_id, d in catalog_flat.items()
    }

    user_prompt = prompts.STRATEGY_USER_PROMPT.format(
        claim_summary=state.get("claim_summary", ""),
        claim_metadata=json.dumps(state.get("claim_metadata", {}), indent=2),
        client_sop=json.dumps(client_sop, indent=2),
        available_apis=json.dumps(available_apis_summary, indent=2),
        api_catalog_flat=json.dumps(catalog_flat_summary, indent=2),
    )

    # On retry, append previous strategy + structured evaluator feedback
    if is_retry:
        previous_strategy = json.dumps(state.get("dlb_strategy", {}), indent=2)

        # Extract and separate critical vs minor issues from evaluation_result
        eval_result = state.get("evaluation_result", {})
        issues = eval_result.get("issues", [])
        critical_lines = []
        minor_lines = []
        for i, issue in enumerate(issues, 1):
            sev = issue.get("severity", "unknown")
            crit = issue.get("criterion", "unknown")
            desc = issue.get("description", "")
            line = f"  {i}. [{crit}] {desc}"
            if sev == "critical":
                critical_lines.append(line)
            else:
                minor_lines.append(line)

        critical_str = "\n".join(critical_lines) if critical_lines else "  (none)"
        minor_str = "\n".join(minor_lines) if minor_lines else "  (none)"
        guidance_str = eval_result.get("guidance", state.get("evaluation_feedback", ""))

        user_prompt += prompts.STRATEGY_RETRY_ADDENDUM.format(
            retry_count=retry_count,
            max_retries=config.MAX_STRATEGY_RETRIES,
            previous_strategy=previous_strategy,
            critical_issues=critical_str,
            minor_issues=minor_str,
            evaluation_guidance=guidance_str,
        )

    response = utils.call_llm(prompts.STRATEGY_SYSTEM_PROMPT, user_prompt)
    dlb_strategy = utils.parse_json_response(response)
    llm_responses["strategy"] = dlb_strategy

    layer_count = len(dlb_strategy.get("layers", []))
    label = f"Strategy (retry {retry_count})" if is_retry else "Strategy"
    audit.append(f"{label}: {layer_count} layers")

    # Summarise per-layer task counts
    layer_summaries = []
    for layer in dlb_strategy.get("layers", []):
        layer_summaries.append({
            "layer_id": layer.get("layer_id", "?"),
            "api_tasks": len(layer.get("api_tasks", [])),
            "manual_tasks": len(layer.get("manual_tasks", [])),
            "skipped_checks": len(layer.get("skipped_checks", [])),
        })

    entry = {
        "node": "strategy",
        "summary": f"{'Retry ' + str(retry_count) + ' — ' if is_retry else ''}Generated strategy with {layer_count} layers",
        "details": {
            "is_retry": is_retry,
            "retry_number": retry_count if is_retry else 0,
            "evaluator_feedback": state.get("evaluation_feedback", "") if is_retry else None,
            "layer_count": layer_count,
            "layer_summaries": layer_summaries,
        },
    }
    decision_log.append(entry)

    strategy_history.append({
        "attempt": retry_count,
        "strategy": dlb_strategy,
    })

    return {
        "dlb_strategy": dlb_strategy,
        "decision_log": decision_log,
        "strategy_history": strategy_history,
        "audit_trail": audit,
        "llm_responses": llm_responses,
    }


# =============================================================================
# NODE 5: TASK TREE (LLM)
# =============================================================================

def task_tree_node(state: AgentState) -> dict:
    """Generate hierarchical grouped task tree with STOP/PASS gates."""
    print("--- [Node 5] Task Tree ---")

    audit = list(state.get("audit_trail", []))
    decision_log = list(state.get("decision_log", []))
    llm_responses = dict(state.get("llm_responses", {}))

    # Log routing decision that brought us here
    evaluation = state.get("evaluation_result", {})
    retry_count = state.get("strategy_retry_count", 0)
    if evaluation:
        if evaluation.get("approved", False):
            decision_log.append({
                "node": "task_tree",
                "phase": "Routing",
                "summary": "Evaluator approved — proceeding to task tree",
                "details": {"route_reason": "evaluator_approved", "evaluator_attempts": retry_count},
            })
        elif retry_count >= config.MAX_STRATEGY_RETRIES:
            decision_log.append({
                "node": "task_tree",
                "phase": "Routing",
                "summary": f"Max retries reached ({retry_count}) — proceeding to task tree despite rejection",
                "details": {"route_reason": "max_retries_reached", "evaluator_attempts": retry_count},
            })

    client_sop = state.get("client_sop", {})
    available_apis_summary = {
        api_id: {
            "api_name": d.get("api_name"),
            "evidence_category": d.get("evidence_category"),
        }
        for api_id, d in client_sop.get("available_apis_flat", {}).items()
    }

    user_prompt = prompts.TASK_TREE_USER_PROMPT.format(
        dlb_strategy=json.dumps(state.get("dlb_strategy", {}), indent=2),
        available_apis=json.dumps(available_apis_summary, indent=2),
        claim_data_points=json.dumps(client_sop.get("available_claim_data_points", {}), indent=2),
        claim_metadata=json.dumps(state.get("claim_metadata", {}), indent=2),
    )

    response = utils.call_llm(prompts.TASK_TREE_SYSTEM_PROMPT, user_prompt)
    task_tree = utils.parse_json_response(response)
    llm_responses["task_tree"] = task_tree

    group_count = len(task_tree.get("groups", []))
    total_tasks = sum(len(g.get("tasks", [])) for g in task_tree.get("groups", []))
    audit.append(f"Task Tree: {group_count} groups")

    group_summaries = [
        {
            "group_name": g.get("group_name", "?"),
            "gate": g.get("gate", "?"),
            "task_count": len(g.get("tasks", [])),
        }
        for g in task_tree.get("groups", [])
    ]

    decision_log.append({
        "node": "task_tree",
        "summary": f"Generated task tree with {group_count} groups, {total_tasks} tasks",
        "details": {
            "group_count": group_count,
            "total_tasks": total_tasks,
            "group_summaries": group_summaries,
        },
    })

    return {
        "task_tree": task_tree,
        "decision_log": decision_log,
        "audit_trail": audit,
        "llm_responses": llm_responses,
    }


# =============================================================================
# NODE 6: VALIDATION (Python)
# =============================================================================

def validation_node(state: AgentState) -> dict:
    """SOP compliance check and compile final output."""
    print("--- [Node 6] Validation ---")

    audit = list(state.get("audit_trail", []))
    decision_log = list(state.get("decision_log", []))
    errors = list(state.get("errors", []))

    task_tree = state.get("task_tree", {})
    dlb_strategy = state.get("dlb_strategy", {})

    # SOP compliance: check that client_sop layers are represented in strategy
    sop_layers = {
        layer["layer_id"]
        for layer in state.get("client_sop", {}).get("layers", [])
    }
    strategy_layers = {
        layer["layer_id"]
        for layer in dlb_strategy.get("layers", [])
    }
    missing_layers = sop_layers - strategy_layers
    if missing_layers:
        errors.append(f"Strategy missing SOP layers: {missing_layers}")

    # Detect early-exit routing (client_sop short-circuited to validation)
    evaluation_result = state.get("evaluation_result", {})
    retry_count = state.get("strategy_retry_count", 0)
    early_exit = not dlb_strategy and not task_tree
    if early_exit:
        decision_log.append({
            "node": "validation",
            "phase": "Routing",
            "summary": "Client SOP short-circuited to validation (no strategy/task tree generated)",
            "details": {"route_reason": "client_sop_short_circuit"},
        })

    validation_result = {
        "sop_layers_covered": list(strategy_layers & sop_layers),
        "sop_layers_missing": list(missing_layers),
        "errors": errors,
        "valid": len(errors) == 0,
    }

    max_retries_reached = retry_count >= config.MAX_STRATEGY_RETRIES and not evaluation_result.get("approved", False)
    final_verdict = "approved" if evaluation_result.get("approved", False) else (
        "max_retries_reached" if max_retries_reached else "not_evaluated"
    )

    decision_log.append({
        "node": "validation",
        "summary": f"Validation {'PASS' if validation_result['valid'] else 'WARNINGS'} — evaluator: {final_verdict}",
        "details": {
            "sop_layers_covered": list(strategy_layers & sop_layers),
            "sop_layers_missing": list(missing_layers),
            "total_evaluator_attempts": retry_count,
            "final_evaluator_verdict": final_verdict,
            "max_retries_reached": max_retries_reached,
        },
    })

    # Compile final output
    final_output = {
        "claim_metadata": state.get("claim_metadata", {}),
        "claim_summary": state.get("claim_summary", ""),
        "client_sop": state.get("client_sop", {}),
        "dlb_strategy": dlb_strategy,
        "evaluation": evaluation_result,
        "task_tree": task_tree,
        "validation": validation_result,
        "decision_log": decision_log,
        "evaluation_history": state.get("evaluation_history", []),
        "strategy_history": state.get("strategy_history", []),
        "strategy_retry_count": retry_count,
        "audit_trail": audit,
    }

    status = "COMPLETE" if validation_result["valid"] else "COMPLETE_WITH_WARNINGS"
    audit.append(f"Validation: {'PASS' if validation_result['valid'] else 'WARNINGS'}")

    return {
        "validation_result": validation_result,
        "final_output": final_output,
        "decision_log": decision_log,
        "audit_trail": audit,
        "errors": errors,
        "status": status,
    }


# =============================================================================
# NODE 4b: EVALUATOR (LLM)
# =============================================================================

def evaluator_node(state: AgentState) -> dict:
    """Evaluate the strategy against quality criteria; may trigger retry."""
    retry_count = state.get("strategy_retry_count", 0)
    print(f"--- [Node 4b] Evaluator (attempt {retry_count + 1}) ---")

    audit = list(state.get("audit_trail", []))
    decision_log = list(state.get("decision_log", []))
    evaluation_history = list(state.get("evaluation_history", []))
    llm_responses = dict(state.get("llm_responses", {}))

    client_sop = state.get("client_sop", {})
    available_apis_summary = {
        api_id: {
            "api_name": d.get("api_name"),
            "category": d.get("category"),
            "evidence_category": d.get("evidence_category"),
        }
        for api_id, d in client_sop.get("available_apis_flat", {}).items()
    }

    # Build prior issues string for progressive leniency
    if retry_count > 0:
        eval_history = state.get("evaluation_history", [])
        if eval_history:
            last_eval = eval_history[-1]
            prior_issues_lines = []
            for i, issue in enumerate(last_eval.get("issues", []), 1):
                sev = issue.get("severity", "unknown").upper()
                crit = issue.get("criterion", "unknown")
                desc = issue.get("description", "")
                prior_issues_lines.append(f"  {i}. [{sev}] {crit}: {desc}")
            prior_issues_str = "\n".join(prior_issues_lines) if prior_issues_lines else "No issues recorded."
        else:
            prior_issues_str = "No prior evaluation recorded."
    else:
        prior_issues_str = "N/A — first evaluation"

    user_prompt = prompts.EVALUATOR_USER_PROMPT.format(
        dlb_strategy=json.dumps(state.get("dlb_strategy", {}), indent=2),
        client_sop=json.dumps(client_sop, indent=2),
        claim_summary=state.get("claim_summary", ""),
        available_apis=json.dumps(available_apis_summary, indent=2),
        retry_count=retry_count,
        max_retries=config.MAX_STRATEGY_RETRIES,
        prior_issues=prior_issues_str,
    )

    response = utils.call_llm(prompts.EVALUATOR_SYSTEM_PROMPT, user_prompt)
    evaluation_result = utils.parse_json_response(response)
    llm_responses["evaluator"] = evaluation_result

    approved = evaluation_result.get("approved", False)
    issues = evaluation_result.get("issues", [])
    guidance = evaluation_result.get("guidance", "")

    issue_summary = f"{len(issues)} issue(s)"
    if approved:
        audit.append(f"Evaluator: APPROVED ({issue_summary})")
    else:
        audit.append(f"Evaluator: REJECTED ({issue_summary}) — retry {retry_count + 1}")

    decision_log.append({
        "node": "evaluator",
        "summary": f"{'APPROVED' if approved else 'REJECTED'} ({issue_summary}), attempt {retry_count + 1}",
        "details": {
            "approved": approved,
            "attempt": retry_count + 1,
            "issues": issues,
            "guidance": guidance,
        },
    })

    evaluation_history.append({
        "attempt": retry_count + 1,
        "approved": approved,
        "issues": issues,
        "guidance": guidance,
    })

    return {
        "evaluation_result": evaluation_result,
        "strategy_retry_count": retry_count + 1,
        "evaluation_feedback": guidance if not approved else "",
        "decision_log": decision_log,
        "evaluation_history": evaluation_history,
        "audit_trail": audit,
        "llm_responses": llm_responses,
    }


# =============================================================================
# CONDITIONAL ROUTING
# =============================================================================

def should_continue_after_evaluator(state: AgentState) -> str:
    """After evaluator: route to task_tree if approved or max retries reached, else back to strategy."""
    evaluation = state.get("evaluation_result", {})
    retry_count = state.get("strategy_retry_count", 0)

    if evaluation.get("approved", False):
        print("[ROUTING] Evaluator approved — proceeding to task tree")
        return "task_tree"

    if retry_count >= config.MAX_STRATEGY_RETRIES:
        print("[ROUTING] Max retries reached — proceeding to task tree")
        return "task_tree"

    print(f"[ROUTING] Evaluator rejected — sending back to strategy (retry {retry_count})")
    return "strategy"


def should_continue_after_client_sop(state: AgentState) -> str:
    """After client_sop_node: short-circuit to END if critical errors."""
    client_sop = state.get("client_sop", {})

    # Critical: SOP parsing failed entirely
    if not client_sop or not client_sop.get("layers"):
        print("[ROUTING] SOP parsing failed — short-circuiting to validation")
        return "validation_node"

    # Critical: zero APIs available
    if not client_sop.get("available_apis_flat"):
        print("[ROUTING] Zero APIs available — short-circuiting to validation")
        return "validation_node"

    return "strategy_node"


# =============================================================================
# GRAPH CONSTRUCTION
# =============================================================================

def build_graph():
    """Build and compile the LangGraph workflow with evaluator loop."""
    workflow = StateGraph(AgentState)

    # Add nodes
    workflow.add_node("claim_intake", claim_intake_node)
    workflow.add_node("claim_summary", claim_summary_node)
    workflow.add_node("client_sop", client_sop_node)
    workflow.add_node("strategy", strategy_node)
    workflow.add_node("evaluator", evaluator_node)
    workflow.add_node("task_tree", task_tree_node)
    workflow.add_node("validation", validation_node)

    # Define edges
    workflow.set_entry_point("claim_intake")
    workflow.add_edge("claim_intake", "claim_summary")
    workflow.add_edge("claim_summary", "client_sop")

    # Conditional after client_sop
    workflow.add_conditional_edges(
        "client_sop",
        should_continue_after_client_sop,
        {
            "strategy_node": "strategy",
            "validation_node": "validation",
        }
    )

    # Strategy → Evaluator → (conditional) → task_tree | strategy
    workflow.add_edge("strategy", "evaluator")
    workflow.add_conditional_edges(
        "evaluator",
        should_continue_after_evaluator,
        {
            "task_tree": "task_tree",
            "strategy": "strategy",
        }
    )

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

    # Client-Specific SOP feasibility
    client_sop = output.get("client_sop", {})
    if client_sop:
        feasibility = client_sop.get("feasibility_summary", {})
        print(f"\n--- CLIENT-SPECIFIC SOP ---")
        print(f"  Title: {client_sop.get('sop_title', 'N/A')}")
        print(f"  Layers: {len(client_sop.get('layers', []))}")
        print(f"  Total checks: {feasibility.get('total_checks', 0)}")
        print(f"  Executable: {feasibility.get('executable_checks', 0)}")
        print(f"  Non-executable: {feasibility.get('non_executable_checks', 0)}")
        reasons = feasibility.get("reasons_breakdown", {})
        if reasons:
            print(f"  Reasons: {reasons}")
        print(f"  Available APIs: {len(client_sop.get('available_apis_flat', {}))}")

    # Strategy overview
    strategy = output.get("dlb_strategy", {})
    if strategy:
        print(f"\n--- DLB STRATEGY ---")
        print(f"  Title: {strategy.get('strategy_title', 'N/A')}")
        print(f"  Claim: {strategy.get('claim_reference', 'N/A')}")
        for layer in strategy.get("layers", []):
            print(f"\n  Layer {layer.get('layer_id', '?')}: {layer.get('layer_name', '')}")
            for t in layer.get("api_tasks", []):
                print(f"    [API] {t.get('api_id', '?')} — {t.get('rationale', '')}")
            for t in layer.get("manual_tasks", []):
                print(f"    [MANUAL] {t.get('description', '')}")
            for s in layer.get("skipped_checks", []):
                print(f"    [SKIPPED] {s.get('check_id', '?')} — {s.get('reason', '')}")
            gate = layer.get("gate", {})
            if gate:
                print(f"    [GATE] {gate.get('logic', 'N/A')}")

    # Evaluator result
    evaluation = output.get("evaluation", {})
    if evaluation:
        print(f"\n--- EVALUATOR ---")
        print(f"  Approved: {evaluation.get('approved', 'N/A')}")
        for issue in evaluation.get("issues", []):
            print(f"  [{issue.get('severity', '?').upper()}] {issue.get('criterion', '')}: {issue.get('description', '')}")

    # Task tree
    tree = output.get("task_tree", {})
    if tree:
        print(f"\n--- TASK TREE (First Round) ---")
        for group in tree.get("groups", []):
            print(f"\n  Group {group.get('group_number', '?')}: {group.get('group_name', '')}")
            print(f"    Gate: {group.get('gate', '')} — {group.get('gate_description', '')}")
            for task in group.get("tasks", []):
                print(f"    - [{task.get('task_type', '?').upper()}] {task.get('description', '')}")
        if tree.get("consolidated_risk_note"):
            print(f"\n  Risk Note: {tree['consolidated_risk_note']}")
        for rec in tree.get("next_stage_recommendations", []):
            print(f"  Next: {rec}")

    # Validation
    validation = output.get("validation", {})
    if validation:
        print(f"\n--- VALIDATION ---")
        print(f"  Valid: {validation.get('valid', 'N/A')}")
        print(f"  SOP Layers Covered: {validation.get('sop_layers_covered', [])}")
        if validation.get("sop_layers_missing"):
            print(f"  SOP Layers Missing: {validation['sop_layers_missing']}")
        if validation.get("errors"):
            print(f"  Warnings: {validation['errors']}")

    # Decision Log
    decision_log = output.get("decision_log", final_state.get("decision_log", []))
    if decision_log:
        print(f"\n--- DECISION LOG ---")
        for i, entry in enumerate(decision_log, 1):
            node = entry.get("node", "?")
            phase = entry.get("phase", "")
            summary = entry.get("summary", "")
            label = f"{node}" + (f" / {phase}" if phase else "")
            print(f"\n  [{i}] {label}")
            print(f"      {summary}")

            details = entry.get("details", {})

            # Evaluator-specific: show issues with severity
            if node == "evaluator" and details.get("issues"):
                for issue in details["issues"]:
                    sev = issue.get("severity", "?").upper()
                    crit = issue.get("criterion", "")
                    desc = issue.get("description", "")
                    print(f"      [{sev}] {crit}: {desc}")
                if details.get("guidance"):
                    print(f"      Guidance: {details['guidance']}")

            # Strategy retry: show feedback
            if node == "strategy" and details.get("is_retry"):
                fb = details.get("evaluator_feedback", "")
                if fb:
                    print(f"      Evaluator feedback: {fb}")

            # Routing decisions
            if phase == "Routing":
                reason = details.get("route_reason", "")
                attempts = details.get("evaluator_attempts", "")
                if reason == "evaluator_approved":
                    print(f"      Evaluator approved -> proceeding to Task Tree (after {attempts} attempt(s))")
                elif reason == "max_retries_reached":
                    print(f"      Max retries reached ({attempts}) -> proceeding to Task Tree despite rejection")
                elif reason == "client_sop_short_circuit":
                    print(f"      Client SOP short-circuited -> skipped strategy/evaluator/task tree")

            # SOP Phase 2: API exclusion breakdown
            if node == "client_sop" and phase == "Phase 2: API Availability":
                excluded = details.get("excluded_per_reason", {})
                for reason, info in excluded.items():
                    api_ids = info.get("api_ids", [])
                    print(f"      {reason}: {info.get('count', 0)} APIs ({', '.join(api_ids)})")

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

    from datetime import datetime, timezone
    import glob as glob_mod

    sample_files = sorted(glob_mod.glob(os.path.join("input/sample_claims", "clm*.json")))
    if not sample_files:
        print("No sample claim files found in input/sample_claims/")
        exit(1)

    print(f"Found {len(sample_files)} sample claim(s): {[os.path.basename(f) for f in sample_files]}\n")

    app = build_graph()

    # Save architecture diagram once
    try:
        graph_png = app.get_graph().draw_mermaid_png()
        os.makedirs("output", exist_ok=True)
        graph_path = os.path.join("output", "architecture.png")
        with open(graph_path, "wb") as f:
            f.write(graph_png)
        print(f"Architecture diagram saved to: {graph_path}")
    except Exception as e:
        print(f"Could not generate architecture diagram: {e}")

    for i, sample_path in enumerate(sample_files, 1):
        claim_json = utils.load_claim_json(sample_path)
        claim_ref = claim_json.get("claim_reference", "unknown")

        print("\n" + "=" * 70)
        print(f"[{i}/{len(sample_files)}] Processing: {claim_ref} ({os.path.basename(sample_path)})")
        if mock_mode:
            print("Using LLM: MOCK MODE (no API key)")
        else:
            print(f"Using LLM: {config.LLM_PROVIDER} / {config.AZURE_OPENAI_MODEL}")
        print("=" * 70)

        initial_state = {
            "claim_json": claim_json,
            "sop_docx_text": "",
            "api_catalog": {},
            "client_subscription": {},
            "claim_region": "",
            "claim_summary": "",
            "claim_metadata": {},
            "client_sop": {},
            "dlb_strategy": {},
            "evaluation_result": {},
            "strategy_retry_count": 0,
            "evaluation_feedback": "",
            "task_tree": {},
            "validation_result": {},
            "final_output": {},
            "decision_log": [],
            "evaluation_history": [],
            "strategy_history": [],
            "audit_trail": [],
            "llm_responses": {},
            "status": "STARTING",
            "errors": [],
        }

        final_state = app.invoke(initial_state)

        print_formatted_output(final_state)

        # Save output with timestamp
        output_dir = "output"
        os.makedirs(output_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_filename = f"{claim_ref.lower()}_output_{timestamp}.json"
        output_path = os.path.join(output_dir, output_filename)
        output_data = final_state.get("final_output", {})
        output_data["generated_at"] = datetime.now(timezone.utc).isoformat()
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(output_data, f, indent=2, default=str)
        print(f"\nOutput saved to: {output_path}")

    print("\n" + "=" * 70)
    print(f"All {len(sample_files)} claims processed.")
    print("=" * 70)
