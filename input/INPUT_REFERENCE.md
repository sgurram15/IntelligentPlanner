# FraudOps AI Agent — Input Data Reference

This document describes every input file the pipeline reads, what each field means, how missing fields are handled, and how the two input types combine to produce an investigation plan.

---

## Overview

The pipeline requires two input files per run:

| Input | Location | Purpose |
|---|---|---|
| **Claim file** | `input/sample_claims/clm{ref}.json` | The referral — who the claimant is, what happened, what the concern is |
| **Client profile** | `input/clients/{client_name}.json` | The API whitelist — which data providers that client has licensed |

The claim file drives **what** is investigated. The client profile drives **how** — which APIs are available to investigate it with.

---

## 1. Claim File

### File naming
```
input/sample_claims/clm{reference}.json
```
Example: `input/sample_claims/clm90452.json` → claim reference `CLM90452`

### Full schema

```json
{
  "claim_reference":  "CLM90452",
  "created_date":     "2025-09-18",
  "loss_date":        "2025-09-10",
  "referral_type":    "Other CIU Review",
  "business_area":    "Motor",
  "claim_type":       "Motor Comprehensive",
  "reserve_gbp":      7500.00,

  "incident": {
    "location":       "Birmingham, West Midlands",
    "details":        "Short description of what occurred",
    "concern_type":   "Inflated Repair Estimate",
    "circumstances":  "Full narrative as reported by the claimant",
    "concerns":       "What the handler flagged as suspicious"
  },

  "parties": {
    "insured_driver": {
      "title":        "Mr",
      "first_name":   "James",
      "last_name":    "Walker",
      "full_name":    "James Walker",
      "date_of_birth":"1988-04-12",
      "address": {
        "line_1":     "24 High Street",
        "city":       "Birmingham",
        "postcode":   "B12 8AA",
        "region":     "uk"
      },
      "phone_number": "+447700900123",
      "email":        "j.walker88@email.co.uk",
      "vehicle": {
        "vrn":        "AB12CDE",
        "make":       "Ford",
        "model":      "Focus",
        "year":       2019
      }
    }
  },

  "client": {
    "client_id":      "2",
    "client_name":    "ClaimSure Partners"
  }
}
```

### Field definitions

#### Top-level claim fields

| Field | Type | Required | Description |
|---|---|---|---|
| `claim_reference` | string | ✅ | Unique claim identifier. Used as the key throughout the pipeline and in output filenames. |
| `created_date` | string (YYYY-MM-DD) | ✅ | Date the claim was referred for investigation. |
| `loss_date` | string (YYYY-MM-DD) | ✅ | Date the incident occurred. |
| `referral_type` | string | ✅ | How the claim was flagged. Values include `Counter Fraud Referral`, `Other CIU Review`, `Handler Referral`, `Identity Alert`. |
| `business_area` | string | ✅ | Line of business. Currently `Motor`. Determines which SOP the pipeline loads. |
| `claim_type` | string | ✅ | Policy type. E.g. `Motor Comprehensive`, `Motor Third Party`. Affects strategy weighting. |
| `reserve_gbp` | number | ✅ | Current financial reserve on the claim in GBP. Used for proportionality checks and budget compliance. |

#### `incident` object

| Field | Type | Required | Description |
|---|---|---|---|
| `location` | string | ✅ | Where the incident occurred. Used in claim summary and narrative checks. |
| `details` | string | ✅ | One-line description of the event type. |
| `concern_type` | string | ✅ | The specific fraud concern driving the investigation. See concern types table below. |
| `circumstances` | string | ✅ | The claimant's account of what happened. Fed directly into the LLM to generate the claim summary and hypothesis. |
| `concerns` | string | ✅ | Handler's notes on why this claim was flagged. Directly shapes the investigation hypothesis and layer weighting. |

**Concern types in use:**

| `concern_type` | Description |
|---|---|
| `Inflated Repair Estimate` | Repair quote disproportionate to the described damage or impact severity |
| `Staged Accident` | Collision appears deliberately engineered, often with multiple coordinated claimants |
| `Identity Fraud` | Claimant identity is suspected to be fabricated, impersonated, or misrepresented |
| `Suspicious Loss` | Loss circumstances are implausible or inconsistent with physical evidence |
| `Suspected Fraudulent Theft` | Owner-complicit theft or arson-for-profit suspected |

#### `parties.insured_driver` object

These fields are used directly to populate API call inputs. If a field is absent the pipeline marks any API that requires it as non-executable and skips it.

| Field | Type | Required | Used by |
|---|---|---|---|
| `full_name` | string | ✅ | People Search (RMS), IDU Comprehensive, PIPL, OSINT |
| `date_of_birth` | string (YYYY-MM-DD) | ⚠️ optional | People Search (RMS), IDU Comprehensive. APIs skip if missing. |
| `address.line_1` | string | ⚠️ optional | T2A Address Person, IDU Comprehensive |
| `address.postcode` | string | ⚠️ optional | T2A Address Person |
| `address.city` | string | ⚠️ optional | Narrative context only |
| `address.region` | string | ✅ | `uk` or `australia`. Controls which APIs are region-eligible. UK-only APIs (DVLA, IDU, RMS) are skipped for non-UK claims. |
| `phone_number` | string (E.164) | ⚠️ optional | Telesign Phone ID, Telesign Live, Telesign Score |
| `email` | string | ⚠️ optional | Debounce Email Validation, Emailage |
| `vehicle.vrn` | string | ⚠️ optional | DVLA Vehicle Enquiry, AVA Get Vehicle Data, MOT Tests, Experian Automotive Velocity |
| `vehicle.make/model/year` | string/int | ⚠️ optional | Narrative context only, not sent to APIs |

#### `client` object

| Field | Type | Required | Description |
|---|---|---|---|
| `client_id` | string | ✅ | Matched to a file in `input/clients/`. Determines the API whitelist. |
| `client_name` | string | ✅ | Display name used in reports and the Streamlit UI. |

---

## 2. Client Profile

### File naming
```
input/clients/{client_name_slug}.json
```
Examples: `claimsure_partners.json`, `pacific_claims_group.json`

### Schema

```json
{
  "client_id":        "2",
  "client_name":      "ClaimSure Partners",
  "subscribed_apis":  [
    "telesign_phoneid",
    "rms_people_search",
    "idu_comprehensive",
    "dvla_vehicle_enquiry",
    "ava_vehicle_data",
    "..."
  ]
}
```

### Field definitions

| Field | Type | Description |
|---|---|---|
| `client_id` | string | Must match `client.client_id` in the claim file. |
| `client_name` | string | Display name. |
| `subscribed_apis` | array of strings | API identifiers the client has licensed. The pipeline will only assign tasks using APIs in this list. Any API in the SOP that is not in this list is marked non-executable and skipped. |

### Client comparison

| API | ClaimSure Partners | Pacific Claims Group |
|---|---|---|
| Telesign Phone ID | ✅ | ✅ |
| Telesign Live | ✅ | ✅ |
| Telesign Score | ✅ | ✅ |
| RMS People Search | ✅ | ❌ |
| RMS Reverse People Search | ✅ | ❌ |
| IDU Comprehensive | ✅ | ❌ |
| DVLA Vehicle Enquiry | ✅ | ❌ |
| AVA Get Vehicle Data | ✅ | ❌ |
| MOT Tests | ✅ | ❌ |
| Experian Automotive Velocity | ✅ | ❌ |
| Debounce Email Validation | ✅ | ✅ |
| Emailage | ✅ | ✅ |
| PIPL Search | ✅ | ✅ |
| T2A Address Person | ✅ | ❌ |
| Companies House (Search, Officers, Universal) | ✅ | ❌ |
| Creditsafe Company Search | ✅ | ❌ |
| TrustID (document verification) | ✅ | ✅ |
| Zenserp OSINT Search | ✅ | ✅ |
| GlobalData Person History | ❌ | ✅ |
| GlobalData Enhanced Record Plus | ❌ | ✅ |
| MotorWeb Auto Description | ❌ | ✅ |
| VehicleID Lookup by Plate | ❌ | ✅ |

ClaimSure Partners is UK-focused (RMS, IDU, DVLA, AVA). Pacific Claims Group has no UK-specific identity or vehicle APIs but has GlobalData and MotorWeb for Australian claims.

---

## 3. Sample Claims

### CLM90452 — Inflated Repair Estimate
```
Claimant    James Walker, DOB 1988-04-12
Vehicle     Ford Focus 2019, VRN AB12CDE
Location    Birmingham, UK
Reserve     £7,500
Client      ClaimSure Partners
```
**All fields present.** Happy-path claim — every API in the client's subscription has the data it needs. Used to verify the full plan generates correctly with no skips.

---

### CLM10278 — Staged Accident
```
Claimant    Sarah Patel, DOB 1992-07-19
Vehicle     Vauxhall Corsa 2018, VRN FG18HJK
Location    Leeds, UK
Reserve     £12,000
Client      ClaimSure Partners
```
**Email absent.** Debounce and Emailage are skipped. Third-party claim type (`Motor Third Party`) with crash-for-cash indicators — multiple claimants, same solicitor, rapid submission. Tests how the pipeline handles a higher-risk concern type with a missing contact field.

---

### CLM33891 — Identity Fraud
```
Claimant    Daniel Morgan, DOB 1985-11-03
Vehicle     No vehicle fields present
Location    Manchester, UK
Reserve     £4,200
Client      ClaimSure Partners
```
**Vehicle fields absent.** DVLA, AVA, MOT Tests, and Experian Automotive Velocity are all skipped. Theft claim where the vehicle has already gone — the investigation focus is entirely on verifying the claimant's identity rather than the vehicle. Tests the pipeline's behaviour when the vehicle data point group is empty.

---

### CLM55100 — Suspicious Loss
```
Claimant    Kevin Brennan (name only)
Vehicle     No vehicle fields present
Location    Liverpool, UK (city only — no address, postcode, DOB, phone, or email)
Reserve     £18,500
Client      ClaimSure Partners
```
**Severely sparse data.** Only `full_name` and `city` are present. DOB, phone, email, full address, postcode, and all vehicle fields are absent. This triggers the maximum skip scenario — most APIs cannot execute. Tests pipeline resilience when a claimant is deliberately uncontactable and has withheld personal information. Highest reserve of the UK sample set.

---

### CLM67204 — Inflated Repair Estimate (Australia)
```
Claimant    Emily Nguyen, DOB 1990-03-25
Vehicle     Toyota Camry 2021, VRN CX45AB (NSW)
Location    Sydney, Australia
Reserve     £9,200
Client      Pacific Claims Group
```
**Region: australia.** All UK-specific APIs (DVLA, RMS, IDU, T2A, MOT, AVA) are skipped by region filter. Pacific Claims Group's Australian-specific APIs (GlobalData, MotorWeb, VehicleID) are used instead. Tests region-aware API selection and that the UK client's API set is not applied to a non-UK claim.

---

### CLM72015 — Suspected Fraudulent Theft
```
Claimant    Daniel Brooks, DOB 1985-11-03
Vehicle     BMW 320d 2021, VRN LM21XYZ
Location    Manchester, UK
Reserve     £18,500
Client      ClaimSure Partners
```
**All fields present.** High-value, high-concern claim — owner-complicit theft with arson indicators, recent policy upgrade, and vague FNOL timeline. Full API set available. Tests how the pipeline weights the strategy toward specialist investigation layers (Layer 3) for a high-risk, high-reserve case.

---

## 4. How Missing Fields Affect the Plan

When a field is absent from the claim, any API that lists it as a required input is marked `non_executable` and excluded from the strategy and task tree.

| Missing field | APIs skipped |
|---|---|
| `email` | Debounce Email Validation, Emailage |
| `phone_number` | Telesign Phone ID, Telesign Live, Telesign Score |
| `date_of_birth` | People Search (RMS), IDU Comprehensive |
| `postcode` + `address.line_1` | T2A Address Person |
| `vehicle.vrn` | DVLA Vehicle Enquiry, AVA Get Vehicle Data, MOT Tests, Experian Automotive Velocity |
| `region != uk` | All UK-only APIs (DVLA, RMS, IDU, T2A, MOT, AVA, Companies House) |

The pipeline does not fail — it generates the best possible plan with whatever data is available and notes non-executable checks in `client_sop.feasibility_summary`.

---

## 5. End-to-End Data Flow

```
input/sample_claims/clm90452.json
  └─ claim identity data (name, DOB, address, phone, email, VRN)
  └─ incident narrative and concern type
  └─ client_id → "2"
             │
             ▼
input/clients/claimsure_partners.json
  └─ subscribed_apis: [25 APIs available]
             │
             ▼
   intelligence_analyst_agent.py
   + DLB Motor Investigation SOP
   + input/DLB_Motor claim investigation SOP.docx
             │
             ▼
output/clm90452_output_{timestamp}.json
  └─ claim_metadata       → Sidebar + header card
  └─ claim_summary        → Tab 1: Claim Brief
  └─ dlb_strategy.layers  → Tab 2: Investigation Plan
  └─ task_tree.groups     → Tab 3: First Round Tasks
  └─ validation           → Tab 4: Outcome
  └─ evaluation           → Tab 4: Outcome
```
