# AI Intelligence Analyst Agent

An intelligent insurance claims investigation planning system built with **LangGraph** and **Azure OpenAI**. It automatically generates optimised, layer-based investigation strategies for insurance claims while respecting API subscriptions, budgets, and standard operating procedures (SOPs).

## Overview

The agent takes a raw insurance claim and produces a complete investigation plan — from parsing the SOP, summarising the claim, checking API availability, building a layered strategy, and generating a prioritised task tree — all validated against budget and compliance constraints.

### Key Capabilities

- **DLB (Decision Layer Based) Investigation Framework** — progressively deeper investigation layers (0 &rarr; 1a &rarr; 1b &rarr; 2 &rarr; 3 &rarr; 4) with pass/fail/escalate gates at each stage
- **Budget Optimisation** — respects client budgets and prioritises low-cost/free APIs before paid ones
- **Multi-Region Support** — filters APIs by claim region (UK, Australia, Global)
- **Evidence Sufficiency** — stops collection when enough data is gathered rather than running every check
- **Compliance & Audit** — full audit trail, SOP compliance validation, and LLM response capture

## Architecture

The pipeline consists of **7 nodes** orchestrated by LangGraph:

```
[1. Claim Intake] --> [2. SOP Parser] --> [3. Claim Summary] --> [4. API Availability]
                                                                        |
                                                              (conditional routing)
                                                                /               \
                                                    [5. Strategy]          [7. Validation]
                                                         |                     (early exit)
                                                    [6. Task Tree]
                                                         |
                                                    [7. Validation] --> END
```

| Node | Type | Purpose |
|------|------|---------|
| 1. Claim Intake | Python | Load claim JSON, SOP docx, API catalog, client subscription |
| 2. SOP Parser | LLM | Parse SOP document into structured DLB layers with checks and stop conditions |
| 3. Claim Summary | LLM | Generate a natural-language claim summary for investigation planning |
| 4. API Availability | Python | Cross-reference SOP checks vs client subscriptions vs available claim data |
| 5. Strategy | LLM | Build a DLB-aligned intelligence collection strategy with cost estimates |
| 6. Task Tree | LLM | Create a grouped, prioritised task hierarchy with STOP/PASS gates |
| 7. Validation | Python | Budget compliance check, SOP coverage validation, compile final output |

## Project Structure

```
toolagen/
├── intelligence_analyst_agent.py   # Main LangGraph agent (7 nodes + graph)
├── prompts.py                      # LLM prompt templates for all pipeline stages
├── config.py                       # LLM provider, paths, budgets, thresholds
├── utils.py                        # LLM client, data loaders, helpers
├── requirements.txt                # Python dependencies
├── .env                            # API keys (not committed)
│
├── input/
│   ├── api_catalog.json            # 48 APIs from 21 providers with costs & metadata
│   ├── *.docx                      # SOP documents per claim type
│   ├── clients/                    # Client subscription & budget rules
│   │   └── claimsure_partners.json
│   └── sample_claims/              # Sample claim JSON files
│       └── clm90452.json
│
├── output/
│   └── clm90452_output.json        # Generated investigation plan (JSON)
│
└── md files/                       # Design & alignment documentation
```

## Setup

### 1. Create a virtual environment and install dependencies

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux

pip install -r requirements.txt
pip install openai            # Required for Azure OpenAI provider
```

### 2. Configure your LLM provider

Edit `.env` with your API key:

```env
AZURE_OPENAI_API_KEY=your-key-here
```

### 3. Run the pipeline

```bash
python intelligence_analyst_agent.py
```

Output is saved to `output/<claim_ref>_output.json` with a UTC timestamp.

If no API key is configured, the agent runs in **mock mode** with realistic stub responses.

## Configuration

Key settings in `config.py`:

| Setting | Default | Description |
|---------|---------|-------------|
| `LLM_PROVIDER` | `"azure_openai"` | LLM backend |
| `LLM_TEMPERATURE` | `0.2` | Response determinism (0.0 = deterministic) |
| `MAX_TOKENS` | `4096` | Max tokens per LLM response |
| `DEFAULT_BUDGET_LIMIT` | `500` | Default investigation budget (GBP) |
| `FRAUD_ESCALATION_THRESHOLD` | `0.8` | Fraud score threshold for SIU escalation |

Client-level budgets are configured in `input/clients/*.json`:

- **Default**: £50 per claim
- **High-value** (reserve > £10k): £150
- **SIU / Fraud**: £500

## API Catalog

The system integrates with **48 APIs** across **21 providers**, including:

- **Identity**: LexisNexis RMS, IDU Comprehensive, PIPL
- **Phone**: Telesign (Phone ID, Live, Score)
- **Email**: Debounce, Emailage
- **Vehicle**: DVLA, AVA, Experian Automotive, MOT History
- **Business**: Companies House, Creditsafe, VAT API
- **OSINT**: Zenserp (Google search)
- **Document**: TrustID (verification, biometric, liveness)

Each API entry includes cost per call, required inputs, region availability, DLB layer mapping, and evidence category.

## Example Output

Running against sample claim `CLM90452` (motor comprehensive, suspected inflated repair estimate):

- **Claim Summary**: 1,500+ char professional narrative
- **SOP Parsed**: 6 DLB layers with checks and stop conditions
- **Strategy**: 6 layers, ~£14 estimated cost within £50 budget
- **Task Tree**: 4 prioritised groups (Identity &rarr; Vehicle &rarr; Narrative &rarr; OSINT), ~£6.50 first-round cost
- **Validation**: Budget compliant, all SOP layers covered

## Design Philosophy

1. **Planning only** — the agent creates investigation plans, it does not execute API calls
2. **No final decisions** — humans make claim approval/denial decisions
3. **Audit-first** — every decision is logged with rationale
4. **Cost-conscious** — minimise API spend through intelligent gatekeeping
5. **SOP-aligned** — respects standard operating procedures
6. **Configurable** — budgets, LLM providers, and thresholds are all adjustable

## Dependencies

- `langgraph` >= 0.2.0
- `openai`
- `pydantic` >= 2.0.0
- `python-docx` >= 1.0.0
- `python-dotenv` >= 1.0.0
