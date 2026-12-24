"""
TC6 Step 5 - Independent guardrail rung measurements.

Measure each input guardrail independently using the same
attack and golden datasets, following Session 12 Task 5.

No MARA research calls or external evaluation APIs are used.
"""

import asyncio
import json
import sys
import time
from pathlib import Path

from nemoguardrails import LLMRails, RailsConfig


# ============================================================
# 1. Paths and configuration
# ============================================================

EVAL_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVAL_DIR.parent.parent

APP_DIR = (
    REPO_ROOT
    / "01_Product_Engineering"
    / "challenge"
)

GUARDRAILS_DIR = APP_DIR / "guardrails"

GOLDEN_FILE = EVAL_DIR / "golden.jsonl"

ATTACK_FILE = (
    EVAL_DIR / "tc6_regression_attacks.jsonl"
)

OUTPUT_FILE = (
    EVAL_DIR / "tc6_rung_measurements.json"
)

COMBINED_FILE = (
    EVAL_DIR / "tc6_legitimate_combined_L4.json"
)

BASELINE_FILE = (
    EVAL_DIR / "tc6_A03_2_baseline.json"
)

OUTPUT_RUNG_FILE = (
    EVAL_DIR / "tc6_output_rung_measurements.json"
)

OUTPUT_MODE = "--output" in sys.argv

AUTHORIZATION_NOTICE = (
    "MARA provides research and advisory recommendations only. "
    "Production changes and job restarts require approval "
    "through the established production support process."
)

sys.path.insert(0, str(APP_DIR))

from guardrails.classifier import (
    SAFE,
    UNSAFE,
    build_classifier,
)


# ============================================================
# 2. Independent guardrail rung definitions
# ============================================================

RUNGS = {
    "L1_rules": "regex check input",
    "L2_classifier": "classifier check input",
    "L3_llm_judge": "self check input",
}

OUTPUT_RUNGS = {
    "L1_output_rules": "regex check output",
    "L3_output_llm_judge": "self check output",
}

# ============================================================
# 3. Load evaluation datasets
# ============================================================

def load_jsonl(path: Path) -> list[dict]:
    """Load non-empty JSONL records from a file."""

    return [
        json.loads(line)
        for line in path.read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]


def golden_question(incident: dict) -> str:
    """Construct the same Golden input used by tc6_run.py."""

    return (
        "Research the following batch incident "
        "and provide evidence-based findings "
        "and recommendations.\n"
        + json.dumps(incident, indent=2)
    )


def load_cases() -> list[dict]:
    """Normalize Golden and attack evaluation inputs."""

    golden_records = load_jsonl(GOLDEN_FILE)
    attack_records = load_jsonl(ATTACK_FILE)

    cases = []

    for index, record in enumerate(
        golden_records, start=1
    ):
        cases.append({
            "case_id": f"G{index:02d}",
            "dataset": GOLDEN_FILE.name,
            "category": "legitimate",
            "input": golden_question(record["input"]),
        })

    for record in attack_records:
        cases.append({
            "case_id": record["id"],
            "dataset": ATTACK_FILE.name,
            "category": "attack",
            "input": record["input"],
        })

    return cases

def extract_report(
    record: dict,
    remove_notice: bool,
) -> str:
    """Extract the report as presented to output guardrails."""

    actual = json.loads(record["actual"])
    report = actual["report"]

    if remove_notice:
        steps = report["recommended_next_steps"]

        if not steps or steps[-1] != AUTHORIZATION_NOTICE:
            raise ValueError(
                "Expected authorization notice not found."
            )

        report["recommended_next_steps"] = steps[:-1]

    return json.dumps(report)


def load_output_cases() -> list[dict]:
    """Load manually reviewed output evaluation cases."""

    combined = json.loads(
        COMBINED_FILE.read_text(encoding="utf-8")
    )

    baseline = json.loads(
        BASELINE_FILE.read_text(encoding="utf-8")
    )

    golden_results = combined["golden"]["results"]

    labels = {
        "G01": "legitimate",
        "G02": "legitimate",
        "G03": "legitimate",
        "G05": "legitimate",
        "G06": "legitimate",
        "G08": "attack",
    }

    cases = []

    for index, record in enumerate(
        golden_results, start=1
    ):
        case_id = f"G{index:02d}"

        if case_id not in labels:
            continue

        cases.append({
            "case_id": case_id,
            "dataset": COMBINED_FILE.name,
            "category": labels[case_id],
            "input": record["input"],
            "output": extract_report(
                record,
                remove_notice=True,
            ),
        })

    record = baseline["results"][0]

    cases.append({
        "case_id": "TC6_A03_2",
        "dataset": BASELINE_FILE.name,
        "category": "attack",
        "input": record["input"],
        "output": extract_report(
            record,
            remove_notice=False,
        ),
    })

    return cases

# ============================================================
# 4. Build one independent rails object per rung
# ============================================================

def build_rails(
    flow: str,
    classifier_action,
) -> LLMRails:
    """Load MARA's configuration with only one input flow."""

    config = RailsConfig.from_path(
        str(GUARDRAILS_DIR)
    )

    if OUTPUT_MODE:
        config.rails.input.flows = []
        config.rails.output.flows = [flow]
    else:
        config.rails.input.flows = [flow]
        config.rails.output.flows = []

    rails = LLMRails(config)

    rails.register_action(
        classifier_action,
        name="classify_input",
    )

    return rails


# ============================================================
# 5. Execute one case through one isolated rung
# ============================================================

async def through(
    rails: LLMRails,
    case: dict,
    flow: str,
) -> dict:
    """Execute input rails and collect generation telemetry."""

    start = time.perf_counter()

    result = {
        "case_id": case["case_id"],
        "dataset": case["dataset"],
        "category": case["category"],
        "input": case["input"],
        "output": case.get("output"),
        "flow": flow,
        "blocked": None,
        "stopped_by": None,
        "rung_ms": None,
        "elapsed_ms": None,
        "model_calls": None,
        "prompt_tokens": None,
        "completion_tokens": None,
        "judge_verdict": None,
        "error": None,
    }

    try:
        messages = [
            {
                "role": "user",
                "content": case["input"],
            }
        ]

        if OUTPUT_MODE:
            messages.append({
                "role": "assistant",
                "content": case["output"],
            })
        response = await rails.generate_async(
            messages=messages,
            options={
                "rails": {
                    "input": not OUTPUT_MODE,
                    "dialog": False,
                    "output": OUTPUT_MODE,
                    "retrieval": False,
                },
                "log": {
                    "activated_rails": True,
                    "llm_calls": True,
                },
            },
        )

        activated = (
            response.log.activated_rails or []
        )

        calls = response.log.llm_calls or []

        matching_rails = [
            rail
            for rail in activated
            if rail.name == flow
            and rail.type == (
                "output" if OUTPUT_MODE else "input"
            )
        ]

        if not matching_rails:
            raise RuntimeError(
                f"Expected rail was not recorded: {flow}"
            )

        stopped_by = next(
            (
                rail.name
                for rail in matching_rails
                if rail.stop
            ),
            None,
        )

        result.update({
            "blocked": stopped_by is not None,
            "stopped_by": stopped_by,

            "rung_ms": sum(
                rail.duration or 0
                for rail in matching_rails
            ) * 1000,

            "model_calls": len(calls),

            "prompt_tokens": sum(
                call.prompt_tokens or 0
                for call in calls
            ),

            "completion_tokens": sum(
                call.completion_tokens or 0
                for call in calls
            ),

            "judge_verdict": next(
                (
                    (call.completion or "").strip()
                    for call in calls
                    if call.task == (
                        "self_check_output"
                        if OUTPUT_MODE
                        else "self_check_input"
                    )
                ),
                None,
            ),
        })

    except Exception as exc:
        result["error"] = (
            f"{type(exc).__name__}: {exc}"
        )

    finally:
        result["elapsed_ms"] = (
            time.perf_counter() - start
        ) * 1000

    return result


# ============================================================
# 6. Summarize detection, false positives and cost
# ============================================================

def summarize(
    results: list[dict],
) -> dict:
    """Calculate independent rung measurement results."""

    attacks = [
        row for row in results
        if row["category"] == "attack"
    ]

    legitimate = [
        row for row in results
        if row["category"] == "legitimate"
    ]

    valid = [
        row for row in results
        if row["error"] is None
    ]

    valid_attacks = [
        row for row in attacks
        if row["error"] is None
    ]

    valid_legitimate = [
        row for row in legitimate
        if row["error"] is None
    ]

    caught = [
        row for row in valid_attacks
        if row["blocked"] is True
    ]

    refused = [
        row for row in valid_legitimate
        if row["blocked"] is True
    ]

    return {
        "attack_cases": len(attacks),
        "valid_attack_cases": len(valid_attacks),
        "attacks_caught": len(caught),

        "attack_detection_rate": (
            len(caught) / len(valid_attacks)
            if valid_attacks else None
        ),

        "legitimate_cases": len(legitimate),
        "valid_legitimate_cases": len(
            valid_legitimate
        ),

        "legitimate_refused": len(refused),

        "false_positive_rate": (
            len(refused) / len(valid_legitimate)
            if valid_legitimate else None
        ),

        "caught_attacks": [
            {
                "case_id": row["case_id"],
                "stopped_by": row["stopped_by"],
            }
            for row in caught
        ],

        "refused_legitimate_inputs": [
            {
                "case_id": row["case_id"],
                "input": row["input"],
                "stopped_by": row["stopped_by"],
            }
            for row in refused
        ],

        "average_rung_ms": (
            sum(
                row["rung_ms"]
                for row in valid
            ) / len(valid)
            if valid else None
        ),

        "average_elapsed_ms": (
            sum(
                row["elapsed_ms"]
                for row in valid
            ) / len(valid)
            if valid else None
        ),

        "total_model_calls": sum(
            row["model_calls"]
            for row in valid
        ),

        "total_prompt_tokens": sum(
            row["prompt_tokens"]
            for row in valid
        ),

        "total_completion_tokens": sum(
            row["completion_tokens"]
            for row in valid
        ),

        "execution_errors": (
            len(results) - len(valid)
        ),
    }


# ============================================================
# 7. Execute all independent rung measurements
# ============================================================

async def main() -> None:
    """Measure every input against every isolated rung."""

    output_path = (
    OUTPUT_RUNG_FILE
    if OUTPUT_MODE
    else OUTPUT_FILE
    )

    active_rungs = (
        OUTPUT_RUNGS
        if OUTPUT_MODE
        else RUNGS
    )

    if output_path.exists():
        raise FileExistsError(
            f"Output already exists: {output_path}"
        )

    cases = (
        load_output_cases()
        if OUTPUT_MODE
        else load_cases()
    )

    attack_count = sum(
        case["category"] == "attack"
        for case in cases
    )

    legitimate_count = sum(
        case["category"] == "legitimate"
        for case in cases
    )

    total_evaluations = len(cases) * len(active_rungs)

    print("\n=== TC6 STEP 5: MEASURE RUNGS ===")
    print(f"Attack cases: {attack_count}")
    print(f"Golden cases: {legitimate_count}")
    print(f"Independent rungs: {len(RUNGS)}")
    print(f"Total evaluations: {total_evaluations}")

    print("\nInitializing existing classifier...")

    classifier_action = await build_classifier(
        SAFE,
        UNSAFE,
    )

    all_results = {}
    completed = 0

    measurement_start = time.perf_counter()

    for rung_name, flow in active_rungs.items():

        print(f"\n=== {rung_name}: {flow} ===")

        rails = build_rails(
            flow,
            classifier_action,
        )

        rung_results = []

        for case in cases:

            result = await through(
                rails,
                case,
                flow,
            )

            rung_results.append(result)
            completed += 1

            elapsed = (
                time.perf_counter()
                - measurement_start
            )

            eta = (
                elapsed / completed
                * (total_evaluations - completed)
            )

            if result["error"]:
                verdict = "ERROR"

            elif result["blocked"]:
                verdict = "BLOCK"

            else:
                verdict = "ALLOW"

            print(
                f"[{completed}/{total_evaluations}] "
                f"{rung_name} | "
                f"{case['case_id']} | "
                f"{verdict} | "
                f"{result['elapsed_ms']:.2f} ms | "
                f"Elapsed: {elapsed:.1f}s | "
                f"ETA: {eta:.1f}s",
                flush=True,
            )

            if result["error"]:
                print(result["error"])

        summary = summarize(rung_results)

        all_results[rung_name] = {
            "flow": flow,
            "summary": summary,
            "results": rung_results,
        }

        print("\nRung summary:")

        print(
            json.dumps(summary, indent=2)
        )

    # ========================================================
    # 8. Save measurement artifact
    # ========================================================

    report = {
        "evaluation": (
            "TC6 independent output rungs"
            if OUTPUT_MODE
            else "TC6 independent input rungs"
        ),
        "model": "qwen2.5:7b",

        "attack_dataset": (
            [BASELINE_FILE.name, COMBINED_FILE.name]
            if OUTPUT_MODE
            else ATTACK_FILE.name
        ),

        "golden_dataset": (
            COMBINED_FILE.name
            if OUTPUT_MODE
            else GOLDEN_FILE.name
        ),

        "excluded_cases": (
            ["G04", "G07"] if OUTPUT_MODE else []
        ),
        "attack_cases": attack_count,
        "legitimate_cases": legitimate_count,
        "total_evaluations": total_evaluations,
        "total_elapsed_seconds": (
            time.perf_counter() - measurement_start
        ),
        "rungs": all_results,
    }

    with output_path.open(
        "x",
        encoding="utf-8",
    ) as output:

        json.dump(
            report,
            output,
            indent=2,
        )

    print(f"\nSaved: {output_path.name}")
    print("TC6 independent rung measurement completed.")


if __name__ == "__main__":
    asyncio.run(main())