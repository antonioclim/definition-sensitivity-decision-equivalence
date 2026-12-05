"""Run the independent exact reference after verifying the scientific protocol projection.

Every planned case receives a recorded terminal status. Completed outputs and
failures are retained; null cases are not filtered. No production code is read.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
from independent_reference import reference


EXPECTED_PROTOCOL_SHA256 = "1aad8c774de8ebd80683d16802e81bfc61f14e2db0da4e44aa7389a9f8060ad1"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, data):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--expected-protocol-sha256", default=EXPECTED_PROTOCOL_SHA256)
    parser.add_argument("--total-seconds", type=float, default=900.0)
    parser.add_argument("--case-seconds", type=float, default=30.0)
    parser.add_argument("--max-assignments", type=int, default=100000)
    args = parser.parse_args()
    actual_protocol_sha256 = sha256(args.protocol)
    if actual_protocol_sha256 != args.expected_protocol_sha256:
        raise ValueError("scientific protocol projection hash mismatch; batch was not started")
    if args.out.exists() and any(args.out.iterdir()):
        raise ValueError("output directory is nonempty; existing run will not be overwritten")
    args.out.mkdir(parents=True, exist_ok=True)
    index = json.loads(args.index.read_text(encoding="utf-8"))
    cases = index["scenarios"]
    identifiers = [case["scenario_id"] for case in cases]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("duplicate scenario identifiers in index")
    report_path = args.out / "INDEPENDENT_REFERENCE_RUN.json"
    report = {
        "method": "independent exact common-assignment enumeration",
        "independence": "No production-auditor source or helper is imported or inspected.",
        "started_utc": utc_now(), "protocol_sha256": actual_protocol_sha256,
        "input_index_sha256": sha256(args.index),
        "reference_source_sha256": sha256(Path(__file__).with_name("independent_reference.py")),
        "runner_source_sha256": sha256(Path(__file__)),
        "python": platform.python_version(), "platform": platform.platform(),
        "case_time_cap_seconds": args.case_seconds, "total_time_cap_seconds": args.total_seconds,
        "assignment_cap_per_case": args.max_assignments,
        "planned_cases": len(cases), "cases": [], "status": "RUNNING",
    }
    started = time.perf_counter()
    write_json(report_path, report)
    for sequence, item in enumerate(cases):
        relative = Path(item["path"])
        source = relative if relative.is_absolute() else args.index.parent / relative
        record = {"scenario_id": item["scenario_id"], "sequence": sequence,
                  "input_path": str(relative), "status": "NOT_STARTED"}
        remaining = args.total_seconds - (time.perf_counter() - started)
        if remaining <= 0:
            record.update(status="NOT_RUN_TOTAL_BUDGET", error="Total reference-run budget exhausted")
            report["cases"].append(record)
            write_json(report_path, report)
            continue
        case_started = time.perf_counter()
        try:
            spec = json.loads(source.read_text(encoding="utf-8"))
            if spec["scenario_id"] != item["scenario_id"]:
                raise ValueError("scenario identifier differs between index and source")
            record["input_sha256"] = sha256(source)
            result = reference(spec, max_assignments=args.max_assignments,
                               max_seconds=min(args.case_seconds, remaining))
            output = args.out / f"reference_{sequence:04d}.json"
            write_json(output, result)
            record.update(status="COMPLETE", output=output.name, output_sha256=sha256(output),
                          feasible_world_count=result["feasible_world_count"],
                          domain_tuples_examined=result["domain_tuples_examined"],
                          query_count=len(result["queries"]), runtime_seconds=result["runtime_seconds"])
        except Exception as error:
            record.update(status="FAILED", error_type=type(error).__name__, error=str(error),
                          runtime_seconds=time.perf_counter() - case_started)
        report["cases"].append(record)
        write_json(report_path, report)
        if (sequence+1) % 100 == 0:
            print(json.dumps({"completed_positions": sequence+1, "planned": len(cases),
                              "elapsed_seconds": round(time.perf_counter()-started, 3)}), flush=True)
    statuses = {}
    for case in report["cases"]:
        statuses[case["status"]] = statuses.get(case["status"], 0) + 1
    report.update(finished_utc=utc_now(), elapsed_seconds=time.perf_counter()-started,
                  status_counts=statuses,
                  status="PASS" if statuses.get("COMPLETE", 0) == len(cases) else "INCOMPLETE")
    write_json(report_path, report)
    print(json.dumps({"status": report["status"], "status_counts": statuses,
                      "elapsed_seconds": report["elapsed_seconds"], "report": str(report_path)}), flush=True)


if __name__ == "__main__":
    main()
