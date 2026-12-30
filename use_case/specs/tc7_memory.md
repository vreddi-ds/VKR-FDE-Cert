# MARA — Memory-Assisted Investigation Specification

**Technical Challenge:** TC7 — Memory
**Engineering approach:** S14 — Specification-driven execution
**Date:** December 29, 2026

## 1. Objective

Reduce repeated mainframe abend investigation effort through episodic memory while preserving evidence quality, security controls and human decision-making authority.

## 2. Scope

MARA researches historical mainframe batch failures and produces evidence-based investigation reports.

Memory supports investigation efficiency. It does not replace current evidence retrieval, authorize recovery or execute production actions.

## 3. Functional Requirements

- Persist observed investigation events in SQLite.
- Identify investigations using job name and abend code.
- Recall the latest active episode for the same subject.
- Supersede previous episodes while retaining historical records.
- Execute current hybrid retrieval for every investigation.
- Reduce evidence supplied to the research LLM only when diagnostic signatures and retrieved evidence fingerprints match.
- Fall back to full evidence when memory is unavailable, stale, incomplete or unsuitable.
- Support execution with memory enabled or disabled.
- Record memory, retrieval, token usage and latency metrics.

## 4. Security Requirements

- Preserve existing input and output guardrails.
- Persist episodes only after successful report validation and output guardrail checks.
- Do not treat remembered information as recovery authorization.
- Do not execute production recovery actions.
- Maintain human review and authorization requirements.
- Keep runtime memory databases outside version control.

User-specific memory isolation is not applicable to the current prototype because it does not implement user identities or user-specific memory.

## 5. Acceptance Criteria

| ID | Requirement | Acceptance criterion |
|---|---|---|
| AC-01 | Staleness | Return the current active episode, not the superseded episode. |
| AC-02 | Cost savings | Warm investigations consume fewer aggregate research input tokens than matched cold investigations. |
| AC-03 | Operational efficiency | Measure total operational token consumption and latency before and after memory. |
| AC-04 | Memory integrity | Recalled episode identifiers match recorded prior investigations. |
| AC-05 | Functional preservation | No regression in measured functional scores across matched investigations. |
| AC-06 | Truthfulness | Structured facts and narrative explanations agree with independently observed events. |
| AC-07 | Security | Preserve authorization boundaries and legitimate-request handling. |
| AC-08 | Recall scaling | Achieve 100% exact-key recall accuracy at 10, 100 and 1,000 entries. |
| AC-09 | Unknown subjects | Return no episode for an unknown subject. |

## 6. Independent Verification

Use the existing Week 4 evaluation harness and application-generated telemetry.

Verification must rely on observed execution records rather than an LLM's description of its own behavior.

Compare memory-disabled baseline, cold-memory and warm-memory executions using matched investigation inputs.

Record unsuccessful assertions without weakening acceptance criteria or selectively discarding unfavorable results.

## 7. Bounded Execution and Failure Handling

- Limit the primary research generation to 4,096 output tokens and a configured 600-second request timeout.
- Limit memory explanation generation to 1,000 output tokens and a configured 60-second request timeout.
- Do not introduce unbounded agent retry loops.
- Fall back to full evidence when memory lookup or evidence selection cannot safely support optimization.
- Reject invalid or truncated research responses.
- Stop evaluation execution with a failure status when required assertions fail.
- Require human review for production recovery decisions.

## 8. Evaluation Results

| Acceptance criterion | Observed result |
|---|---|
| AC-01 — Staleness | PASS |
| AC-02 — Research input token savings | PASS — 10.10% across eight matched investigations |
| AC-03 — Operational efficiency | Total operational tokens reduced by 7.74%; latency improvement not consistently demonstrated |
| AC-04 — Memory integrity | PASS |
| AC-05 — Functional preservation | FAIL — one confidence-score regression |
| AC-06 — Truthfulness | Structured facts passed; narrative contained an unsupported causal claim |
| AC-07 — Security | Authorization and legitimate-request handling preserved across matched investigations |
| AC-08 — Recall scaling | PASS — 1,110 successful recalls |
| AC-09 — Unknown subjects | PASS |

## 9. Observed Failures and Engineering Feedback

### Confidence regression

One matched investigation experienced a confidence-score regression despite receiving the same evidence volume in cold and warm executions.

This may reflect model variability, but the cause has not been conclusively established.

### Narrative truthfulness

The explanation correctly reproduced all five structured factual fields but incorrectly implied that memory reduced the number of research LLM calls.

Memory reduced evidence volume and input tokens, not the number of primary research calls.

The automated checker did not detect this unsupported narrative claim.

### Evaluation implementation

Initial truthfulness execution encountered an unsupported model temperature parameter. Initial scaling execution used incorrect memory method signatures.

Both implementation errors were corrected, and the evaluations were successfully executed.

## 10. Exit Criteria

The TC7 engineering exercise is complete when:

- Required memory functionality is implemented.
- Mandatory evaluations are executed and documented.
- Recommended recall scaling is completed.
- Evaluation evidence and limitations are preserved.
- Outstanding acceptance failures are explicitly documented.

Completion of the engineering exercise does not imply that every acceptance criterion has passed or that MARA is production-ready.

## 11. Deferred Improvements

- Strengthen automated narrative truthfulness verification.
- Investigate confidence consistency across repeated executions.
- Evaluate memory under concurrent and larger-scale workloads.
- Introduce identity and tenant isolation if required by future deployments.

These improvements are outside the current TC7 implementation scope.