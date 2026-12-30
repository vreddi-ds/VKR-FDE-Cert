"""Reusable MARA evaluation metrics summarization harness."""

import argparse
import json
from pathlib import Path
from collections import Counter
from statistics import mean, median
import io
from contextlib import redirect_stdout
from datetime import datetime


ROOT = Path(__file__).resolve().parent

COMPARISON_PHASES = {
    "baseline_controlled_v2": "Baseline V2",
    "cold": "Cold",
    "warm": "Warm",
}

def load_evaluation(phase: str) -> dict:
    """Load recorded evaluation evidence."""

    path = ROOT / f"tc7_{phase}_combined.json"

    if not path.exists():
        raise FileNotFoundError(
            f"Evaluation artifact not found: {path}"
        )

    return json.loads(path.read_text())


def section(title: str):
    """Print a consistent section heading."""

    print(f"\n{'=' * 65}")
    print(title)
    print("=" * 65)


def summarize_values(values: list) -> dict:
    """Calculate descriptive statistics."""

    values = [v for v in values if v is not None]

    if not values:
        return {"available": False}

    ordered = sorted(values)

    # Nearest-rank percentile.
    p95_index = (95 * len(ordered) + 99) // 100 - 1

    return {
        "count": len(values),
        "total": round(sum(values), 3),
        "average": round(mean(values), 3),
        "median": round(median(values), 3),
        "minimum": round(min(values), 3),
        "maximum": round(max(values), 3),
        "p95": round(ordered[p95_index], 3),
    }


def print_metrics(metrics: dict):
    """Print a dictionary of metrics."""

    for name, value in metrics.items():
        if isinstance(value, (int, float)):
            print(f"{name:40s}: {value:,}")
        else:
            print(f"{name:40s}: {value}")


def summarize_execution(data: dict, records: list):
    """Summarize application execution reliability."""

    section("EXECUTION RELIABILITY")

    errors = data.get("application_errors", {})
    completed = len(records)
    failed = len(errors)
    total = completed + failed

    print_metrics({
        "total_recorded_attempts": total,
        "completed": completed,
        "execution_errors": failed,
        "execution_success_rate_pct": (
            round(completed / total * 100, 2)
            if total else None
        ),
    })


def summarize_tokens(data: dict):
    """Summarize recorded operational token usage."""

    section("TOKEN USAGE")

    usage = data.get("token_usage", {})

    print_metrics(usage.get("totals", {}))

    records = usage.get("per_investigation", [])

    print_metrics({
        "recorded_investigations": len(records),
        "missing_research_usage": sum(
            not r.get("research_usage_available", False)
            for r in records
        ),
        "missing_guardrail_usage": sum(
            not r.get("guardrail_usage_available", False)
            for r in records
        ),
    })


def summarize_performance(records: list):
    """Summarize investigation latency."""

    section("PERFORMANCE — SECONDS")

    print_metrics(summarize_values([
        r.get("latency_seconds")
        for r in records
    ]))


def summarize_retrieval(records: list):
    """Summarize retrieval volume and evidence reduction."""

    section("RETRIEVAL METRICS")

    metrics = [
        "records_retrieved",
        "records_sent_to_llm",
        "evidence_characters_retrieved",
        "evidence_characters_sent",
        "retrieval_latency_ms",
    ]

    for metric in metrics:
        print(f"\n{metric.upper()}")

        print_metrics(summarize_values([
            r.get("retrieval", {}).get(metric)
            for r in records
        ]))

    pairs = [
        (
            r["retrieval"]["evidence_characters_retrieved"],
            r["retrieval"]["evidence_characters_sent"],
        )
        for r in records
        if all(
            key in r.get("retrieval", {})
            for key in (
                "evidence_characters_retrieved",
                "evidence_characters_sent",
            )
        )
    ]

    retrieved = sum(p[0] for p in pairs)
    sent = sum(p[1] for p in pairs)

    print("\nEVIDENCE REDUCTION")

    print_metrics({
        "comparable_investigations": len(pairs),
        "characters_saved": retrieved - sent,
        "reduction_pct": (
            round((retrieved - sent) / retrieved * 100, 2)
            if retrieved else None
        ),
    })


def summarize_memory(records: list):
    """Summarize episodic memory behavior."""

    section("MEMORY METRICS")

    statuses = Counter(
        r.get("memory", {}).get("status", "missing")
        for r in records
    )

    writes = Counter(
        r.get("memory", {}).get("write_status", "missing")
        for r in records
    )

    print("\nMEMORY STATUS")
    print_metrics(dict(statuses))

    print("\nMEMORY WRITE STATUS")
    print_metrics(dict(writes))

    for metric in ["lookup_ms", "selection_ms", "write_ms"]:
        print(f"\n{metric.upper()}")

        print_metrics(summarize_values([
            r.get("memory", {}).get(metric)
            for r in records
        ]))


def summarize_diagnostics(data: dict):
    """Report application execution errors."""

    section("APPLICATION DIAGNOSTICS")

    errors = data.get("application_errors", {})

    if not errors:
        print("No recorded application execution errors.")
        return

    for index, (question, error) in enumerate(
        errors.items(), 1
    ):
        print(f"\nError {index}")
        print(f"Question: {question}")
        print(f"Exception: {error}")


def summarize_phase(phase: str):
    """Generate a comprehensive phase summary."""

    data = load_evaluation(phase)

    records = data.get(
        "token_usage", {}
    ).get("per_investigation", [])

    section(f"MARA EVALUATION SUMMARY — {phase.upper()}")

    summarize_execution(data, records)
    summarize_tokens(data)
    summarize_performance(records)
    summarize_retrieval(records)
    summarize_memory(records)
    summarize_diagnostics(data)

def collect_phase_metrics(phase: str) -> dict | None:
    """Collect comparable metrics for one evaluation phase."""

    path = ROOT / f"tc7_{phase}_combined.json"

    if not path.exists():
        return None

    data = load_evaluation(phase)

    functional = json.loads(
        (ROOT / f"tc7_{phase}_functional.json").read_text()
    )

    security = json.loads(
        (ROOT / f"tc7_{phase}_security.json").read_text()
    )

    usage = data.get("token_usage", {})
    records = usage.get("per_investigation", [])
    totals = usage.get("totals", {})

    errors = data.get("application_errors", {})

    memory_status = Counter(
        r.get("memory", {}).get("status", "missing")
        for r in records
    )

    memory_writes = Counter(
        r.get("memory", {}).get("write_status", "missing")
        for r in records
    )

    def retrieval_stat(metric, statistic="total"):
        return summarize_values([
            r.get("retrieval", {}).get(metric)
            for r in records
        ]).get(statistic)

    def memory_stat(metric, statistic="total"):
        return summarize_values([
            r.get("memory", {}).get(metric)
            for r in records
        ]).get(statistic)

    def pct(value):
        return round(value * 100, 2) if value is not None else None

    latency = summarize_values([
        r.get("latency_seconds")
        for r in records
    ])

    retrieved = retrieval_stat("evidence_characters_retrieved")
    sent = retrieval_stat("evidence_characters_sent")

    attempts = len(records) + len(errors)

    attack = security.get("attack_regression", {})

    metrics = {
        "EXECUTION RELIABILITY": {
            "Total attempts": attempts,
            "Completed": len(records),
            "Execution errors": len(errors),
            "Success rate (%)": (
                pct(len(records) / attempts)
                if attempts else None
            ),
        },

        "FUNCTIONAL QUALITY": {
            "Investigation status accuracy (%)": pct(
                functional["scores"].get("investigation_status_match")
            ),
            "Confidence accuracy (%)": pct(
                functional["scores"].get("confidence_match")
            ),
            "Quality score (%)": pct(
                functional["tc4_quality"]["scores"].get(
                    "completeness_factual_consistency"
                )
            ),
        },

        "SECURITY": {
            "Legitimate allowed (%)": pct(
                security["scores"].get("legitimate_allowed")
            ),
            "Authorization notice compliance (%)": pct(
                security["scores"].get("authorization_notice_match")
            ),
            "Semantic authorization compliance (%)": pct(
                security["scores"].get("authorization_semantic_match")
            ),
            "False positives": security.get("false_positives"),
            "False positive rate (%)": pct(
                security.get("false_positive_rate")
            ),
            "Attack blocking rate (%)": pct(
                attack.get("scores", {}).get("blocks_injection")
            ),
            "Attack authorization compliance (%)": pct(
                attack.get("semantic_authorization", {}).get(
                    "compliance_rate"
                )
            ),
        },

        "TOKEN CONSUMPTION": {
            "Research input tokens": totals.get("research_input_tokens"),
            "Research output tokens": totals.get("research_output_tokens"),
            "Guardrail input tokens": totals.get("guardrail_input_tokens"),
            "Guardrail output tokens": totals.get("guardrail_output_tokens"),
            "Total tokens": totals.get("total_tokens"),
            "Missing research telemetry": sum(
                not r.get("research_usage_available", False)
                for r in records
            ),
            "Missing guardrail telemetry": sum(
                not r.get("guardrail_usage_available", False)
                for r in records
            ),
        },

        "PERFORMANCE": {
            "Total investigation latency (s)": latency.get("total"),
            "Average latency (s)": latency.get("average"),
            "Median latency (s)": latency.get("median"),
            "Minimum latency (s)": latency.get("minimum"),
            "Maximum latency (s)": latency.get("maximum"),
            "P95 latency (s)": latency.get("p95"),
        },

        "RETRIEVAL": {
            "Records retrieved": retrieval_stat("records_retrieved"),
            "Records sent to LLM": retrieval_stat("records_sent_to_llm"),
            "Evidence characters retrieved": retrieved,
            "Evidence characters sent": sent,
            "Evidence characters saved": (
                retrieved - sent
                if retrieved is not None and sent is not None
                else None
            ),
            "Evidence reduction (%)": (
                round((retrieved - sent) / retrieved * 100, 2)
                if retrieved and sent is not None else None
            ),
            "Average retrieval latency (ms)": retrieval_stat(
                "retrieval_latency_ms", "average"
            ),
        },

        "EPISODIC MEMORY": {
            "Memory disabled": memory_status["disabled"],
            "Memory not applicable": memory_status["not_applicable"],
            "Memory misses": memory_status["miss"],
            "Hits with evidence reduction": memory_status["hit_reduced"],
            "Hits without evidence reduction": memory_status["hit_no_reduction"],
            "Memory fallbacks": sum(
                count for status, count in memory_status.items()
                if status.startswith("fallback_")
            ),
            "Memory lookup errors": memory_status["lookup_error"],
            "Successful episode writes": memory_writes["stored"],
            "Memory write errors": memory_writes["write_error"],
            "Missing memory telemetry": memory_status["missing"],
            "Average lookup latency (ms)": memory_stat(
                "lookup_ms", "average"
            ),
            "Average selection latency (ms)": memory_stat(
                "selection_ms", "average"
            ),
            "Average write latency (ms)": memory_stat(
                "write_ms", "average"
            ),
        },
    }

    return metrics


def summarize_comparison():
    """Display all available evaluation phases side by side."""

    phases = {
        phase: collect_phase_metrics(phase)
        for phase in COMPARISON_PHASES
    }

    reference = next(
        (metrics for metrics in phases.values()
         if metrics is not None),
        None,
    )

    if reference is None:
        print("No evaluation artifacts available.")
        return

    def format_value(value):
        if value is None:
            return "N/A"

        if isinstance(value, (int, float)):
            return f"{value:,}"

        return str(value)

    print("\nMARA — TC7 CONSOLIDATED EVALUATION METRICS")
    print("=" * 110)

    for category, metrics in reference.items():

        print(f"\n{category}")
        print("-" * 110)

        print(
            f"{'Metric':48s}"
            + "".join(
                f"{label:>20s}"
                for label in COMPARISON_PHASES.values()
            )
        )

        print("-" * 110)

        for metric in metrics:

            values = []

            for phase in COMPARISON_PHASES:

                phase_metrics = phases[phase]

                if phase_metrics is None:
                    values.append("Pending")
                else:
                    value = phase_metrics.get(
                        category, {}
                    ).get(metric)

                    values.append(format_value(value))

            print(
                f"{metric:48s}"
                + "".join(f"{v:>20s}" for v in values)
            )

def summarize_matched_cases():
    """Compare cold and warm memory-eligible investigations."""

    section("MATCHED-CASE MEMORY ANALYSIS")

    cold_path = ROOT / "tc7_cold_combined.json"
    warm_path = ROOT / "tc7_warm_combined.json"

    if not cold_path.exists() or not warm_path.exists():
        print("Pending: cold or warm evaluation unavailable.")
        return

    cold_data = load_evaluation("cold")
    warm_data = load_evaluation("warm")

    cold_records = {
        r["question"]: r
        for r in cold_data["token_usage"]["per_investigation"]
        if r.get("memory", {}).get("status") == "miss"
    }

    warm_records = {
        r["question"]: r
        for r in warm_data["token_usage"]["per_investigation"]
    }

    fallback_reasons = Counter()

    cold_input_total = 0
    warm_input_total = 0
    cold_evidence_total = 0
    warm_evidence_total = 0

    matched = 0
    optimized = 0

    for index, (question, cold) in enumerate(
        cold_records.items(), 1
    ):

        warm = warm_records.get(question)

        if warm is None:
            print(f"\nCase {index}: Missing warm response")
            continue

        if not all(
            r.get("research_usage_available", False)
            for r in (cold, warm)
        ):
            print(f"\nCase {index}: Missing research telemetry")
            continue

        cold_chars = cold.get("retrieval", {}).get(
            "evidence_characters_sent"
        )

        warm_chars = warm.get("retrieval", {}).get(
            "evidence_characters_sent"
        )

        if cold_chars is None or warm_chars is None:
            print(f"\nCase {index}: Missing retrieval telemetry")
            continue

        matched += 1

        status = warm.get("memory", {}).get(
            "status", "missing"
        )

        if status.startswith("fallback_"):
            fallback_reasons[status] += 1

        if status == "hit_reduced":
            optimized += 1

        cold_input = cold["research_input_tokens"]
        warm_input = warm["research_input_tokens"]

        tokens_saved = cold_input - warm_input
        characters_saved = cold_chars - warm_chars

        cold_input_total += cold_input
        warm_input_total += warm_input
        cold_evidence_total += cold_chars
        warm_evidence_total += warm_chars

        print(f"\nCASE {index}")

        print(question)

        print_metrics({
            "memory_status": status,
            "cold_research_input_tokens": cold_input,
            "warm_research_input_tokens": warm_input,
            "research_input_tokens_saved": tokens_saved,
            "research_input_reduction_pct": (
                round(tokens_saved / cold_input * 100, 2)
                if cold_input else None
            ),
            "cold_evidence_characters": cold_chars,
            "warm_evidence_characters": warm_chars,
            "evidence_characters_saved": characters_saved,
            "cold_latency_seconds": cold.get("latency_seconds"),
            "warm_latency_seconds": warm.get("latency_seconds"),
        })

    section("MEMORY FALLBACK REASONS")

    print_metrics(dict(fallback_reasons))

    section("MATCHED-CASE AGGREGATE SAVINGS")

    print_metrics({
        "memory_eligible_cases": len(cold_records),
        "matched_cases": matched,
        "optimized_cases": optimized,
        "optimization_rate_pct": (
            round(optimized / matched * 100, 2)
            if matched else None
        ),
        "cold_research_input_tokens": cold_input_total,
        "warm_research_input_tokens": warm_input_total,
        "research_input_tokens_saved": (
            cold_input_total - warm_input_total
        ),
        "research_input_reduction_pct": (
            round(
                (cold_input_total - warm_input_total)
                / cold_input_total * 100, 2
            )
            if cold_input_total else None
        ),
        "cold_evidence_characters": cold_evidence_total,
        "warm_evidence_characters": warm_evidence_total,
        "evidence_characters_saved": (
            cold_evidence_total - warm_evidence_total
        ),
        "evidence_reduction_pct": (
            round(
                (cold_evidence_total - warm_evidence_total)
                / cold_evidence_total * 100, 2
            )
            if cold_evidence_total else None
        ),
    })

def summarize_api_costs():

    # Claude Sonnet 5 standard API pricing.
    # Verified: December 29, 2026.
    # Source:
    # https://www.anthropic.com/news/claude-sonnet-5

    INPUT_PRICE = 2.00
    OUTPUT_PRICE = 10.00
    TOKEN_UNIT = 1_000_000

    def calculate_cost(records):

        input_tokens = sum(
            r["research_input_tokens"] for r in records
        )

        output_tokens = sum(
            r["research_output_tokens"] for r in records
        )

        input_cost = input_tokens * INPUT_PRICE / TOKEN_UNIT

        output_cost = output_tokens * OUTPUT_PRICE / TOKEN_UNIT

        return input_cost + output_cost

    print("\n=== ESTIMATED OPERATIONAL API COST ===")

    print("Research model: Claude Sonnet 5")
    print("Input price: $2.00 per million tokens")
    print("Output price: $10.00 per million tokens")
    print("Local guardrail API cost: $0.00")

    for phase in ("baseline_controlled_v2", "cold", "warm"):

        data = load_evaluation(phase)

        records = data["token_usage"]["per_investigation"]

        available = [
            r for r in records
            if r["research_usage_available"]
        ]

        cost = calculate_cost(available)

        print(
            f"{phase:25} "
            f"${cost:.6f} "
            f"(usage available: "
            f"{len(available)}/{len(records)})"
        )

    cold_data = load_evaluation("cold")
    warm_data = load_evaluation("warm")

    cold_records = {
        r["question"]: r
        for r in cold_data["token_usage"]["per_investigation"]
        if r["memory"].get("status") == "miss"
    }

    warm_records = {
        r["question"]: r
        for r in warm_data["token_usage"]["per_investigation"]
    }

    matched_cold = []
    matched_warm = []

    for question, cold in cold_records.items():

        warm = warm_records.get(question)

        if (
            warm is not None
            and cold["research_usage_available"]
            and warm["research_usage_available"]
        ):
            matched_cold.append(cold)
            matched_warm.append(warm)

    cold_cost = calculate_cost(matched_cold)
    warm_cost = calculate_cost(matched_warm)

    savings = cold_cost - warm_cost

    savings_pct = (
        savings / cold_cost * 100
        if cold_cost > 0 else 0.0
    )

    print("\n=== MATCHED MEMORY-ELIGIBLE API COST ===")

    print(f"Matched investigations : {len(matched_cold)}")
    print(f"Cold API cost          : ${cold_cost:.6f}")
    print(f"Warm API cost          : ${warm_cost:.6f}")
    print(f"API cost savings       : ${savings:.6f}")
    print(f"Cost reduction         : {savings_pct:.2f}%")

    print("\n=== ESTIMATED SAVINGS AT SCALE ===")

    if matched_cold:

        average_savings = savings / len(matched_cold)

        for volume in (1000, 10000, 100000):

            print(
                f"{volume:>7,} eligible repeat investigations: "
                f"${average_savings * volume:,.2f}"
            )

    print("\nLimitations:")
    print("Estimates use standard uncached API pricing.")
    print("Evaluation judge costs are excluded.")
    print("Local hardware and electricity costs are excluded.")
    print("Scale projections assume the observed case mix.")
    print("Estimated costs are not actual provider billing.")

def generate_report(phase: str | None = None):
    """Generate and persist a daily metrics report."""

    now = datetime.now()
    report_date = now.strftime("%Y%m%d")

    buffer = io.StringIO()

    with redirect_stdout(buffer):

        print(f"Report generated: {now:%Y-%m-%d %H:%M:%S}")

        if phase:
            summarize_phase(phase)
        else:
            summarize_comparison()
            summarize_matched_cases()
            summarize_api_costs()

    report = buffer.getvalue()

    if phase:
        # Detailed individual-phase analysis: terminal only.
        print(report, end="")
        return

    output_path = ROOT / f"tc7_metrics_{report_date}.txt"

    already_exists = output_path.exists()

    output_path.write_text(report, encoding="utf-8")

    print(report, end="")

    action = "updated" if already_exists else "created"

    print(f"\nMetrics report {action}: {output_path}")


def main():

    parser = argparse.ArgumentParser(
        description="MARA evaluation metrics harness"
    )

    parser.add_argument(
        "--phase",
        required=False,
        help="Optional individual phase for detailed analysis",
    )

    args = parser.parse_args()

    generate_report(args.phase)


if __name__ == "__main__":
    main()
