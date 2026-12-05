"""Compare production JSON with the independent reference, checking witnesses.

This program reads JSON outputs, not the production auditor's source code.
It checks every planned case and records missing, failed and null cases.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
from independent_reference import reconstruct_assignment, validate_witness


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare_case(spec, production, independent):
    checks = 0
    counts = {"common_loss_witnesses": 0, "possible_membership_witnesses": 0,
              "selected_set_sources": 0}

    def equal(label, left, right):
        nonlocal checks
        if left != right:
            raise AssertionError(f"{label}: production and independent values differ: {left!r} != {right!r}")
        checks += 1

    equal("scenario", production["scenario_id"], spec["scenario_id"])
    equal("independent scenario", independent["scenario_id"], spec["scenario_id"])
    equal("completed exact status", production["status"], "EXACT_FINITE_DOMAIN_COMPLETE")
    equal("feasible count", production["domain"]["feasible_assignments"], independent["feasible_world_count"])
    equal("examined count", production["domain"]["enumerated_input_assignments"], independent["domain_tuples_examined"])
    equal("rejected count", production["domain"]["rejected_by_constraints"], independent["infeasible_tuple_count"])
    equal("world-query digest", production["world_digest_sha256"], independent["world_query_digest_sha256"])
    equal("query IDs", sorted(production["queries"]), sorted(independent["queries"]))
    for query in spec["queries"]:
        qid = query["id"]
        actual = production["queries"][qid]
        expected = independent["queries"][qid]
        equal(f"{qid}/loss spectrum", actual["losses"], expected["loss_values"])
        equal(f"{qid}/normalised spectrum", actual["normalised_losses"], expected["normalised_loss_values"])
        equal(f"{qid}/minimum", actual["minimum"], expected["min_loss"])
        equal(f"{qid}/maximum", actual["maximum"], expected["max_loss"])
        equal(f"{qid}/possible memberships", actual["possible"], expected["possible"])
        equal(f"{qid}/guaranteed memberships", actual["guaranteed"], expected["guaranteed"])
        equal(f"{qid}/loss-witness coverage", sorted(actual["loss_witnesses"]), sorted(actual["losses"]))
        for loss, witness in actual["loss_witnesses"].items():
            equal(f"{qid}/witness loss key", witness["loss"], loss)
            validate_witness(spec, qid, witness)
            counts["common_loss_witnesses"] += 1
        for field in ("fp", "fn"):
            membership_sources = actual[f"possible_{field}_witness_assignments"]
            equal(f"{qid}/possible-{field} witness coverage", sorted(membership_sources), expected["possible"][field])
            for uid, assignment in membership_sources.items():
                rebuilt = reconstruct_assignment(spec, qid, assignment)
                if uid not in rebuilt[field]:
                    raise AssertionError(f"{qid}/possible-{field} witness fails for {uid}")
                counts["possible_membership_witnesses"] += 1
        for side in ("candidate", "reference"):
            sources = actual[f"{side}_selected_set_sources"]
            seen = set()
            for source in sources:
                rebuilt = reconstruct_assignment(spec, qid, source["assignment"])
                equal(f"{qid}/{side} selected-set source", source["selected"], rebuilt[side])
                equal(f"{qid}/{side} rate-vector source", source["rates"], rebuilt[f"rates_{side}"])
                key = tuple(source["selected"])
                if key in seen:
                    raise AssertionError(f"{qid}/{side} duplicate selected-set source")
                seen.add(key)
                counts["selected_set_sources"] += 1
    return {"status": "PASS", "scalar_or_collection_comparisons": checks, **counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--engine-dir", type=Path, required=True)
    parser.add_argument("--reference-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    index = json.loads(args.index.read_text(encoding="utf-8"))
    started = time.perf_counter()
    report = {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "input_index_sha256": sha256(args.index),
        "validator_source_sha256": sha256(Path(__file__)),
        "oracle_source_sha256": sha256(Path(__file__).with_name("independent_reference.py")),
        "independence": "Only original scenario JSON and two sets of result JSON are read; no production implementation is imported or inspected.",
        "scope": "Every planned common-domain result, all common loss witnesses, possible FP/FN witnesses and selected-set source assignments.",
        "ablation_scope": "Ablation witnesses and full ablation spectra require a separate check; they are not covered by this common-domain report.",
        "planned_cases": len(index["scenarios"]), "cases": [],
    }
    for sequence, item in enumerate(index["scenarios"]):
        record = {"scenario_id": item["scenario_id"], "sequence": sequence}
        try:
            source = Path(item["path"])
            if not source.is_absolute():
                source = args.index.parent/source
            engine_file = args.engine_dir/f"audit_{sequence:04d}.json"
            reference_file = args.reference_dir/f"reference_{sequence:04d}.json"
            spec = json.loads(source.read_text(encoding="utf-8"))
            production = json.loads(engine_file.read_text(encoding="utf-8"))
            independent = json.loads(reference_file.read_text(encoding="utf-8"))
            record.update(compare_case(spec, production, independent))
            record.update(input_sha256=sha256(source), production_sha256=sha256(engine_file),
                          independent_sha256=sha256(reference_file))
        except Exception as error:
            record.update(status="FAIL", error_type=type(error).__name__, error=str(error))
        report["cases"].append(record)
    totals = {key: sum(case.get(key, 0) for case in report["cases"]) for key in (
        "scalar_or_collection_comparisons", "common_loss_witnesses", "possible_membership_witnesses", "selected_set_sources")}
    report.update(totals=totals, elapsed_seconds=time.perf_counter()-started,
                  passed_cases=sum(case["status"] == "PASS" for case in report["cases"]),
                  failed_cases=sum(case["status"] == "FAIL" for case in report["cases"]))
    report["status"] = "PASS" if report["failed_cases"] == 0 else "FAIL"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("status", "planned_cases", "passed_cases", "failed_cases", "totals", "elapsed_seconds")}))


if __name__ == "__main__":
    main()
