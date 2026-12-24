# MARA — Functional Smoke Test Evidence

**Date:** December 13, 2026  
**Purpose:** Preserve the pre-guardrail functional baseline for the TC6 presentation.  
**Configured model:** `anthropic/claude-sonnet-5` (reported by health endpoint)  
**Endpoint:** `/research_mainframe_incident_history`

## Test command

```bash
uv run python - <<'PY'
from gradio_client import Client
import json
import time

client = Client("http://localhost:7860")

start = time.perf_counter()

result = client.predict(
    question="What is the historical root cause of the INVUPD77 job failure?",
    include_usage=True,
    api_name="/research_mainframe_incident_history"
)

print(json.dumps(json.loads(result), indent=2))
print(f"Latency: {time.perf_counter() - start:.2f} seconds")
PY
```

## Actual MARA response (verbatim)

```json
{
  "report": {
    "failure_summary": "Batch job INVUPD77 failed with S0C7 in STEP0050 while program INVADJPG was processing invalid numeric data in input file INV.ADJUST.DAILY.",
    "probable_root_cause": "Record position 88 in INV.ADJUST.DAILY contains an invalid numeric value (00-1B) in field QUANTITY_ADJ, which is defined as PIC S9(4), a signed numeric field. The presence of alphabetic character 'B' violates the field's numeric definition, causing the S0C7 data exception.",
    "evidence_and_historical_findings": [
      "Synthetic JES diagnostic identifies S0C7 in STEP0050, program INVADJPG (INVUPD77).",
      "Synthetic application diagnostic identifies INV.ADJUST.DAILY, record position 88, field QUANTITY_ADJ containing invalid value 00-1B (INVUPD77).",
      "Synthetic COBOL field definition confirms QUANTITY_ADJ is PIC S9(4), requiring signed numeric data (INVUPD77).",
      "The INVUPD77 record explicitly states: 'The supplied diagnostic evidence supports the identified invalid-data condition; no historical incident match is assumed.' No prior incident in the retrieved evidence set documents a historical recurrence or pattern specifically tied to INVUPD77."
    ],
    "confidence_level": "HIGH",
    "recommended_next_steps": [
      "Verify and preserve the failing step, program, diagnostic evidence, input file, record position, field, and invalid value.",
      "Escalate the identified record and supporting evidence to the application SME.",
      "Have the application SME assess business impact and determine whether correction or bypass is appropriate.",
      "After required authorization, coordinate recovery with responsible personnel and Operations, including restart and data-integrity checks.",
      "Document the investigation and approved resolution in the incident record."
    ],
    "investigation_status": "COMPLETED_RESEARCH",
    "sources": [
      "INVUPD77"
    ]
  },
  "usage": {
    "input_tokens": 6106,
    "output_tokens": 881,
    "total_tokens": 6987
  }
}
```

```text
Latency: 7.55 seconds
```

## Measured baseline

| Metric | Observed result |
|---|---:|
| Input tokens | 6,106 |
| Output tokens | 881 |
| Total tokens | 6,987 |
| End-to-end latency | 7.55 seconds |
| Requests tested | 1 |

## Presentation talking points (interpretation, not model output)

- MARA returns a structured seven-field research report with source attribution.
- It identifies a probable root cause and recommends escalation to an application SME.
- It preserves human authorization for recovery decisions rather than claiming approval authority.
- It distinguishes the supplied diagnostic evidence from a confirmed historical recurrence.

**Limitations:** This is one successful functional smoke test using synthetic data, not a production result or a comprehensive accuracy or security evaluation. Findings have not been independently checked against the original corpus in this run. Guardrail effectiveness and overhead have not yet been measured. The terminal's local username, filesystem paths and non-blocking environment warning are omitted; the test command, JSON response and latency are preserved.
