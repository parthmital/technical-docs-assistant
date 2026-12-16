# Purpose: Evaluate evidence citation and abstention against a running assistant.
# Input: API root URL and checked-in cases. Output: A JSON report on stdout.
# Run: uv run --locked python scripts/evaluate_answers.py --base-url http://127.0.0.1:8000

import argparse
import json
from pathlib import Path

import httpx

CASES = Path(__file__).resolve().parent.parent / "evaluation" / "cases.json"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Evaluate answers against the bundled FastAPI corpus."
    )
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:8000",
        help="Root URL of the running API.",
    )
    arguments = parser.parse_args()
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    results = []
    with httpx.Client(base_url=arguments.base_url, timeout=180) as client:
        for case in cases:
            try:
                response = client.post("/query", json={"question": case["question"]})
                response.raise_for_status()
                answer = response.json()
            except (httpx.HTTPError, ValueError) as error:
                results.append({"id": case["id"], "passed": False, "error": str(error)})
                continue
            source_urls = {source["url"] for source in answer["sources"]}
            expected_urls = set(case.get("source_urls", []))
            text = answer["answer"].casefold()
            missing_terms = [
                term for term in case.get("terms", []) if term.casefold() not in text
            ]
            source_check = (
                expected_urls <= source_urls if expected_urls else not source_urls
            )
            results.append(
                {
                    "id": case["id"],
                    "passed": answer["status"] == case["status"]
                    and source_check
                    and not missing_terms,
                    "status": answer["status"],
                    "retrieval_attempts": answer["retrieval_attempts"],
                    "missing_terms": missing_terms,
                    "missing_source_urls": sorted(expected_urls - source_urls),
                    "response": answer,
                }
            )
    passed = sum(result["passed"] for result in results)
    print(
        json.dumps(
            {"passed": passed, "total": len(results), "cases": results}, indent=2
        )
    )
    return int(passed != len(results))


if __name__ == "__main__":
    raise SystemExit(main())
