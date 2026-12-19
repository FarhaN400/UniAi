"""Summarize a manually reviewed run_50 CSV without network or LLM calls."""
import argparse
import csv
import json
import math
from pathlib import Path


def ratio(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "rate": round(numerator / denominator, 4) if denominator else None}


def percentile(values, p):
    return sorted(values)[math.ceil(p * len(values)) - 1] if values else None


def summarize(rows):
    successful = [r for r in rows if r.get("status") == "200"]
    reviewed = [r for r in successful if r.get("manual_verdict") in {"pass", "fail"}]
    latencies = [float(r["latency_seconds"]) for r in successful]
    citation_good = citation_total = claim_good = claim_total = 0
    citation_reviewed = claim_reviewed = 0
    for row in successful:
        # Blank cells mean not reviewed; zero means reviewed and none supported.
        if row.get("supported_citations") not in (None, ""):
            sources = json.loads(row["sources"])
            cited = {s["url"] for s in sources if isinstance(s, dict) and s.get("url")}
            good = int(row["supported_citations"])
            if not 0 <= good <= len(cited):
                raise ValueError(f"{row['id']}: invalid supported_citations")
            citation_good += good
            citation_total += len(cited)
            citation_reviewed += 1
        if row.get("checkable_claims") not in (None, "") or row.get("supported_claims") not in (None, ""):
            total, good = int(row["checkable_claims"]), int(row["supported_claims"])
            if not 0 <= good <= total:
                raise ValueError(f"{row['id']}: invalid claim counts")
            claim_good += good
            claim_total += total
            claim_reviewed += 1
    return {
        "questions": len(rows),
        "http_success": ratio(len(successful), len(rows)),
        "manual_review_coverage": ratio(len(reviewed), len(successful)),
        "manual_answer_pass_rate": ratio(sum(r["manual_verdict"] == "pass" for r in reviewed), len(reviewed)),
        "citation_precision": {**ratio(citation_good, citation_total), "reviewed_questions": citation_reviewed},
        "claim_factuality": {**ratio(claim_good, claim_total), "reviewed_questions": claim_reviewed},
        "latency_seconds": {"p50": percentile(latencies, .5), "p95": percentile(latencies, .95)},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", type=Path)
    args = parser.parse_args()
    with args.csv_file.open(encoding="utf-8", newline="") as stream:
        result = summarize(list(csv.DictReader(stream)))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
