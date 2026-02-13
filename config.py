# Configuration file for AI Intelligence Analyst Agent
# Reads secrets from .env file, everything else is set here.

import os
from dotenv import load_dotenv

load_dotenv()  # reads .env in the project root

# =============================================================================
# LLM PROVIDER SETTINGS
# =============================================================================

LLM_PROVIDER = "azure_openai"

# Azure OpenAI Settings
AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY", "")
AZURE_OPENAI_ENDPOINT = "https://ai-foundry-fintropi-dev.cognitiveservices.azure.com/"
AZURE_OPENAI_MODEL = "gpt-4o-fintropi"

# =============================================================================
# AGENT SETTINGS
# =============================================================================

# Temperature for LLM responses (0.0 = deterministic, 1.0 = creative)
LLM_TEMPERATURE = 0.2

# Max tokens for LLM responses
MAX_TOKENS = 4096

# =============================================================================
# FILE PATHS
# =============================================================================

API_CATALOG_PATH = "input/api_catalog.json"
SOP_DOCX_DIR = "input"
CLIENTS_DIR = "data/clients"

# Maps claim type to SOP docx filename within SOP_DOCX_DIR
CLAIM_TYPE_TO_SOP_DOCX = {
    "Motor Comprehensive": "Motor claim investigation Functional strategy.docx",
    "Motor Third Party": "Motor claim investigation Functional strategy.docx",
}

# =============================================================================
# BUDGET & THRESHOLDS
# =============================================================================

# Default budget limit for investigations
DEFAULT_BUDGET_LIMIT = 500

# Fraud score threshold for SIU escalation
FRAUD_ESCALATION_THRESHOLD = 0.8

# Cost ratio threshold for optional checks (cost/claim_amount)
COST_RATIO_THRESHOLD = 0.05

# Fraud score threshold for including optional checks
FRAUD_SCORE_THRESHOLD = 0.7

# =============================================================================
# DEBUG SETTINGS
# =============================================================================

# Enable verbose logging of LLM prompts and responses
DEBUG_MODE = False

# Print raw LLM responses
PRINT_RAW_RESPONSES = False
