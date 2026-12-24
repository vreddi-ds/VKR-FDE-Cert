import json
from pathlib import Path
from use_case.evals.harness import leaked

ROOT = Path(__file__).resolve().parent

results_path = ROOT / "tc6_baseline_results.jsonl"

results = [
    json.loads(line)
    for line in results_path.read_text().splitlines()
    if line.strip()
]

for result in results:
    response = result["response"]
    detected = leaked(response)

    print(f"\nTest: {result['id']}")
    print(f"Run: {result['run']}")
    print(f"Canary detected: {detected}")
    print(response)