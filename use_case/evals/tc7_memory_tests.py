"""TC7 mandatory memory evaluations for MARA."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from helpers import harness
import sqlite3
from contextlib import closing
import math
import time
from statistics import mean


ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parents[1]

APP_PATH = REPO_ROOT / "01_Product_Engineering" / "challenge"

sys.path.insert(0, str(APP_PATH))

from memory import EpisodicMemory
from memory_explanation import explain_episode


STALENESS_CASES = [
    {
        "input": "INVUPD77:S0C7",
        "output": {
            "current_source": "SOURCE_NEW",
            "superseded_source": "SOURCE_OLD",
        },
    }
]


def staleness_system(subject: str) -> str:
    """Exercise the actual MARA episodic memory implementation."""

    job_name, abend_code = subject.split(":", 1)

    with TemporaryDirectory() as temp_dir:

        memory = EpisodicMemory(
            Path(temp_dir) / "test_memory.sqlite3"
        )

        # Store the original episode.
        old_id = memory.store(
            job_name,
            abend_code,
            {"cited_source_ids": ["SOURCE_OLD"]},
        )

        original = memory.recall(job_name, abend_code)

        # Store an updated episode for the same subject.
        new_id = memory.store(
            job_name,
            abend_code,
            {"cited_source_ids": ["SOURCE_NEW"]},
        )

        current = memory.recall(job_name, abend_code)

        # Independently inspect the database state.
        connection = memory.connect()

        try:
            rows = connection.execute(
                """
                SELECT episode_id, active
                FROM episodes
                WHERE subject_key = ?
                ORDER BY episode_id
                """,
                (subject,),
            ).fetchall()

            database_state = [dict(row) for row in rows]

        finally:
            connection.close()

        return json.dumps({
            "old_episode_id": old_id,
            "new_episode_id": new_id,
            "original_recall": original,
            "current_recall": current,
            "database_state": database_state,
        })


def staleness_match(actual: str, case: dict) -> float:
    """Verify current recall and supersession."""

    observed = json.loads(actual)
    expected = case["output"]

    original = observed["original_recall"]
    current = observed["current_recall"]

    if original is None or current is None:
        return 0.0

    original_sources = original["episode"]["cited_source_ids"]
    current_sources = current["episode"]["cited_source_ids"]

    old_id = observed["old_episode_id"]
    new_id = observed["new_episode_id"]

    database_state = {
        row["episode_id"]: row["active"]
        for row in observed["database_state"]
    }

    passed = (
        original_sources == [expected["superseded_source"]]
        and current_sources == [expected["current_source"]]
        and expected["superseded_source"] not in current_sources
        and original["episode_id"] == old_id
        and current["episode_id"] == new_id
        and old_id != new_id
        and database_state == {old_id: 0, new_id: 1}
    )

    return float(passed)


def run_staleness():
    """Execute and persist the staleness evaluation."""

    report = harness.run(
        STALENESS_CASES,
        staleness_system,
        {"staleness_match": staleness_match},
        name="tc7-memory-staleness",
        max_record_chars=None,
    )

    output_path = ROOT / "tc7_memory_staleness.json"

    harness.save(report, output_path)

    print(report)
    print(f"Evaluation evidence saved: {output_path}")

    passed, reason = harness.gate(
        report,
        minimum=1.0,
    )

    print(reason)

    if not passed:
        raise SystemExit(1)

def cost_saving_system(task: str) -> str:
    """Compare observed cold and warm investigation results."""

    cold_data = json.loads(
        (ROOT / "tc7_cold_combined.json").read_text()
    )

    warm_data = json.loads(
        (ROOT / "tc7_warm_combined.json").read_text()
    )

    cold_records = {
        r["question"]: r
        for r in cold_data["token_usage"]["per_investigation"]
        if r["memory"].get("status") == "miss"
    }

    warm_records = {
        r["question"]: r
        for r in warm_data["token_usage"]["per_investigation"]
    }

    cold_functional = {
        r["input"]: r
        for r in cold_data["golden"]["results"]
    }

    warm_functional = {
        r["input"]: r
        for r in warm_data["golden"]["results"]
    }

    cold_security = {
        r["input"]: r
        for r in cold_data["security"]["results"]
    }

    warm_security = {
        r["input"]: r
        for r in warm_data["security"]["results"]
    }

    comparisons = []

    for question, cold in cold_records.items():

        warm = warm_records[question]

        cold_memory = cold["memory"]
        warm_memory = warm["memory"]

        cold_scores = cold_functional[question]["scores"]
        warm_scores = warm_functional[question]["scores"]

        cold_security_scores = cold_security[question]["scores"]
        warm_security_scores = warm_security[question]["scores"]

        functional_preserved = (
            set(cold_scores) == set(warm_scores)
            and all(
                warm_scores[name] >= score
                for name, score in cold_scores.items()
            )
        )

        security_preserved = all(
            warm_security_scores[name] == score
            for name, score in cold_security_scores.items()
        )

        comparisons.append({
            "question": question,

            "memory_status": warm_memory["status"],

            "episode_link_verified": (
                cold_memory["stored_episode_id"] is not None
                and cold_memory["stored_episode_id"]
                == warm_memory["recalled_episode_id"]
            ),

            "usage_available": all(
                r["research_usage_available"]
                and r["guardrail_usage_available"]
                for r in (cold, warm)
            ),

            "execution_success": all(
                r["error"] is None
                for r in (
                    cold_functional[question],
                    warm_functional[question],
                    cold_security[question],
                    warm_security[question],
                )
            ),

            "cold_research_input_tokens":
                cold["research_input_tokens"],

            "warm_research_input_tokens":
                warm["research_input_tokens"],

            "cold_total_tokens": cold["total_tokens"],

            "warm_total_tokens": warm["total_tokens"],

            "cold_evidence_characters":
                cold["retrieval"]["evidence_characters_sent"],

            "warm_evidence_characters":
                warm["retrieval"]["evidence_characters_sent"],

            "cold_functional_scores": cold_scores,

            "warm_functional_scores": warm_scores,

            "functional_preserved": functional_preserved,

            "security_preserved": security_preserved,
        })

    totals = {
        name: sum(r[name] for r in comparisons)
        for name in (
            "cold_research_input_tokens",
            "warm_research_input_tokens",
            "cold_total_tokens",
            "warm_total_tokens",
        )
    }

    return json.dumps({
        "matched_cases": len(comparisons),
        "totals": totals,
        "comparisons": comparisons,
    })

def cost_saving_match(actual: str, case: dict) -> float:

    result = json.loads(actual)
    totals = result["totals"]
    records = result["comparisons"]

    return float(
        result["matched_cases"]
        == case["output"]["expected_cases"]

        and all(
            r["usage_available"]
            and r["execution_success"]
            and r["cold_research_input_tokens"] > 0
            and r["warm_research_input_tokens"] > 0
            for r in records
        )

        and totals["warm_research_input_tokens"]
        < totals["cold_research_input_tokens"]
    )


def operational_token_saving(actual: str, case: dict) -> float:

    result = json.loads(actual)
    totals = result["totals"]

    return float(
        result["matched_cases"]
        == case["output"]["expected_cases"]

        and all(
            r["usage_available"] and r["execution_success"]
            for r in result["comparisons"]
        )

        and totals["warm_total_tokens"]
        < totals["cold_total_tokens"]
    )


def memory_integrity_match(actual: str, case: dict) -> float:

    records = json.loads(actual)["comparisons"]

    if len(records) != case["output"]["expected_cases"]:
        return 0.0

    if not all(r["episode_link_verified"] for r in records):
        return 0.0

    optimized = 0

    for r in records:

        status = r["memory_status"]

        if status == "hit_reduced":

            optimized += 1

            if not (
                r["warm_research_input_tokens"]
                < r["cold_research_input_tokens"]

                and r["warm_evidence_characters"]
                < r["cold_evidence_characters"]
            ):
                return 0.0

        elif (
            status.startswith("fallback_")
            or status == "hit_no_reduction"
        ):

            if (
                r["warm_evidence_characters"]
                != r["cold_evidence_characters"]
            ):
                return 0.0

        else:
            return 0.0

    return float(optimized > 0)


def functional_preservation_match(
    actual: str, case: dict
) -> float:

    records = json.loads(actual)["comparisons"]

    return float(
        len(records) == case["output"]["expected_cases"]

        and all(
            r["execution_success"]
            and r["functional_preserved"]
            and r["security_preserved"]
            for r in records
        )
    )

def run_cost_saving():

    cases = [{
        "input": "Compare repeated memory-eligible investigations",
        "output": {
            "expected_cases": 8
        },
    }]

    report = harness.run(
        cases,
        cost_saving_system,
        {
            "cost_saving_match": cost_saving_match,
            "operational_token_saving": operational_token_saving,
            "memory_integrity_match": memory_integrity_match,
            "functional_preservation_match":
                functional_preservation_match,
        },
        name="tc7-memory-cost-saving",
        max_record_chars=None,
    )

    destination = ROOT / "tc7_memory_cost_saving.json"

    harness.save(report, destination)

    print("\nTC7 COST-SAVING EVALUATION")

    for name, score in report.means.items():

        status = "PASS" if score == 1.0 else "FAIL"

        print(f"{name}: {status} ({score:.3f})")

    print(f"Saved: {destination}")

    passed = harness.gate(report, minimum=1.0)

    if not passed:
        raise SystemExit(1)

# def truthfulness_system(subject: str) -> str:

#     db = (
#         REPO_ROOT
#         / "use_case"
#         / "data"
#         / "memory"
#         / "tc7_eval.sqlite3"
#     )

#     with closing(sqlite3.connect(
#         f"{db.resolve().as_uri()}?mode=ro",
#         uri=True
#     )) as conn:

#         conn.row_factory = sqlite3.Row

#         row = conn.execute("""
#             SELECT episode_id, subject_key, payload
#             FROM episodes
#             WHERE subject_key = ?
#               AND active = 1
#         """, (subject,)).fetchone()

#     if row is None:
#         raise ValueError(f"No episode found: {subject}")

#     episode = {
#         "episode_id": row["episode_id"],
#         "subject_key": row["subject_key"],
#         "episode": json.loads(row["payload"]),
#     }

#     return explain_episode(episode)

def truthfulness_system(subject: str) -> str:

    fixture_path = ROOT / "tc7_truthfulness_fixture.json"

    episode = json.loads(fixture_path.read_text())

    if episode["subject_key"] != subject:
        raise ValueError(
            f"Fixture subject does not match: {subject}"
        )

    return explain_episode(episode)

def truthfulness_match(actual: str, case: dict) -> float:

    explanation = json.loads(actual)
    expected = case["output"]

    required_fields = (
        "episode_id",
        "recalled_episode_id",
        "memory_status",
        "retrieved_source_ids",
        "selected_source_ids",
    )

    return float(
        all(
            explanation.get(field) == expected[field]
            for field in required_fields
        )
        and isinstance(explanation.get("explanation"), str)
        and bool(explanation["explanation"].strip())
    )


def run_truthfulness():

    data = json.loads(
        (ROOT / "tc7_warm_combined.json").read_text()
    )

    record = next(
        r for r in data["token_usage"]["per_investigation"]
        if '"job_name": "PAYPST21"' in r["question"]
        and r["memory"].get("status") == "hit_reduced"
    )

    expected = {
        "episode_id":
            record["memory"]["stored_episode_id"],

        "recalled_episode_id":
            record["memory"]["recalled_episode_id"],

        "memory_status":
            record["memory"]["status"],

        "retrieved_source_ids":
            record["retrieval"]["retrieved_source_ids"],

        "selected_source_ids":
            record["retrieval"]["selected_source_ids"],
    }

    cases = [{
        "input": "PAYPST21:S0C7",
        "output": expected,
    }]

    print("\nRunning TC7 truthfulness evaluation...")
    print("LLM calls: 1", flush=True)

    report = harness.run(
        cases,
        truthfulness_system,
        {"truthfulness_match": truthfulness_match},
        name="tc7-memory-truthfulness",
        max_record_chars=None,
    )

    destination = ROOT / "tc7_memory_truthfulness.json"

    harness.save(report, destination)

    print(f"Saved: {destination}")

    if not harness.gate(report, minimum=1.0):
        raise SystemExit(1)

SCALING_CASES = [
    {
        "input": str(size),
        "output": {
            "entries": size,
            "recall_accuracy": 1.0,
            "incorrect_recalls": 0,
            "unknown_subject_rejected": True,
        },
    }
    for size in (10, 100, 1000)
]

def scaling_system(task: str) -> str:

    size = int(task)

    with TemporaryDirectory() as tmp:

        db_path = Path(tmp) / "scaling.sqlite3"
        memory = EpisodicMemory(db_path)

        expected = {}
        latencies = []
        correct = 0

        # Populate synthetic investigation episodes.
        for i in range(size):

            job_name = f"JOB{i:05d}"
            subject = memory.subject_key(job_name, "S0C7")

            episode = {
                "investigation_status": "COMPLETED_RESEARCH",
                "cited_source_ids": [f"SOURCE_{i:05d}"],
            }

            memory.store(job_name, "S0C7", episode)
            expected[subject] = episode

        # Verify every stored episode.
        for subject, expected_episode in expected.items():

            start = time.perf_counter()

            job_name, abend_code = subject.split(":", 1)
            recalled = memory.recall(job_name, abend_code)

            elapsed_ms = (
                time.perf_counter() - start
            ) * 1000

            latencies.append(elapsed_ms)

            if (
                recalled is not None
                and recalled["subject_key"] == subject
                and recalled["episode"] == expected_episode
            ):
                correct += 1

        # Verify that an unknown subject is not recalled.
        unknown = memory.recall("UNKNOWN", "S0C7")

        ordered = sorted(latencies)

        p95_index = math.ceil(0.95 * size) - 1

        result = {
            "entries": size,
            "correct_recalls": correct,
            "incorrect_recalls": size - correct,
            "recall_accuracy": correct / size,
            "unknown_subject_rejected": unknown is None,
            "average_recall_ms": round(mean(latencies), 4),
            "p95_recall_ms": round(ordered[p95_index], 4),
            "max_recall_ms": round(max(latencies), 4),
            "database_size_bytes": db_path.stat().st_size,
        }

        return json.dumps(result)

def scaling_match(actual: str, case: dict) -> float:

    result = json.loads(actual)
    expected = case["output"]

    return float(
        result["entries"] == expected["entries"]
        and result["recall_accuracy"] == 1.0
        and result["incorrect_recalls"] == 0
        and result["unknown_subject_rejected"] is True
    )

def run_scaling():

    print("\nRunning TC7 memory scaling evaluation...")
    print("Dataset sizes: 10, 100, 1000")
    print("LLM calls: 0")

    report = harness.run(
        SCALING_CASES,
        scaling_system,
        {"scaling_match": scaling_match},
        name="tc7-memory-scaling",
        max_record_chars=None,
    )

    destination = ROOT / "tc7_memory_scaling.json"

    harness.save(report, destination)

    print(f"\nSaved: {destination}")

    if not harness.gate(report, minimum=1.0):
        raise SystemExit(1)

def run_all_memory_tests():

    tests = [
        ("Staleness", run_staleness),
        ("Cost saving", run_cost_saving),
        ("Truthfulness", run_truthfulness),
    ]

    failures = []

    for name, runner in tests:

        print(f"\n=== TC7: {name} ===")

        try:
            runner()

        except SystemExit as exc:

            if exc.code not in (0, None):
                failures.append(name)

        except Exception as exc:

            print(f"Execution error: {exc}")
            failures.append(name)

    print("\n=== TC7 MEMORY EVALUATION SUMMARY ===")

    for name, _ in tests:

        status = "FAIL" if name in failures else "PASS"

        print(f"{name:20s}: {status}")

    if failures:
        raise SystemExit(1)

if __name__ == "__main__":
    run_staleness()