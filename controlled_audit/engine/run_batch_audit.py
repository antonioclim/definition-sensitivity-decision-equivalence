"""Run the fixed controlled finite audit with input binding and hard process limits.

Each case runs in a fresh Python process. The parent enforces the per-case and
total wall-time caps. Outputs are created in a new directory only. Nulls,
failures, timeouts and not-run cases remain in AUDITOR_RUN.json.
"""

from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True

PROTOCOL_SHA256 = "1aad8c774de8ebd80683d16802e81bfc61f14e2db0da4e44aa7389a9f8060ad1"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def write_json(path, data, exclusive=False):
    with path.open("x" if exclusive else "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True, allow_nan=False)
        handle.write("\n")


def worker(args):
    from exact_auditor import analyze_scenario
    raw = args.worker_input.read_bytes()
    if sha256(raw) != args.expected_sha:
        raise ValueError("Input hash changed before case execution")
    limits = json.loads(args.worker_limits)
    result = analyze_scenario(json.loads(raw), **limits)
    result["execution_binding"] = {"input_sha256": args.expected_sha, "protocol_sha256": PROTOCOL_SHA256}
    write_json(args.worker_output, result, exclusive=True)


def run_batch(args):
    started_utc = utc_now()
    protocol_bytes = args.protocol.read_bytes()
    if sha256(protocol_bytes) != PROTOCOL_SHA256:
        raise ValueError("Protocol hash differs from the fixed controlled protocol")
    protocol = json.loads(protocol_bytes)
    index_bytes = args.index.read_bytes()
    index = json.loads(index_bytes)
    if index.get("protocol_sha256") != PROTOCOL_SHA256:
        raise ValueError("Scenario index is not bound to the scientific protocol projection")
    scenarios = index.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        raise ValueError("Scenario index is empty or invalid")
    if len({s["scenario_id"] for s in scenarios}) != len(scenarios):
        raise ValueError("Duplicate scenario IDs in index")
    frozen = protocol["limits"]
    per_case = frozen["max_seconds_per_case_per_implementation"]
    total_cap = frozen["max_seconds_total_per_implementation"]
    limits = {"max_domain_size": frozen["max_enumerated_assignments_per_case"],
              "max_seconds": per_case,
              "max_interval_sets": frozen["max_interval_sets_per_query"],
              "max_ablation_pairs": frozen["max_selected_set_pairs_per_ablation"]}
    # Refuse reuse of an existing directory, including an apparently empty one.
    args.out.mkdir(parents=True, exist_ok=False)
    source_dir = Path(__file__).resolve().parent
    records = []
    base = args.index.resolve().parent
    validation_errors = []
    for position, scenario in enumerate(scenarios):
        source = (base / scenario["path"]).resolve()
        record = {"index": position, "scenario_id": scenario["scenario_id"],
                  "family": scenario.get("family"), "input_path": scenario["path"],
                  "input_sha256": scenario["sha256"], "status": "NOT_RUN_PENDING"}
        try:
            if not source.is_relative_to(base):
                raise ValueError("Input path leaves the scenario index directory")
            raw = source.read_bytes()
            if sha256(raw) != scenario["sha256"]:
                raise ValueError("Scenario hash mismatch")
            spec = json.loads(raw)
            if spec.get("scenario_id", spec.get("id")) != scenario["scenario_id"]:
                raise ValueError("Scenario ID mismatch")
        except Exception as exc:
            record.update(status="FAILED_INPUT_VALIDATION", error=f"{type(exc).__name__}: {exc}")
            validation_errors.append(position)
        records.append(record)
    report = {
        "component": "TASM controlled exact auditor", "protocol_sha256": PROTOCOL_SHA256,
        "index_sha256": sha256(index_bytes), "index_path": str(args.index.resolve().relative_to(Path(__file__).resolve().parent.parent)),
        "started_at_utc": started_utc, "ended_at_utc": None,
        "status": "RUNNING", "scenario_count": len(records), "cases": records,
        "limits": {**limits, "max_seconds_total": total_cap},
        "limit_enforcement": "Fresh worker process per case; subprocess timeout is min(per-case cap, remaining total cap). No retry, approximation or adaptive grid change.",
        "source_sha256": {name: sha256((source_dir / name).read_bytes())
                          for name in ("exact_auditor.py", "run_batch_audit.py")},
        "environment": {"python": sys.version, "executable": Path(sys.executable).name,
                        "platform": platform.platform(), "machine": platform.machine(),
                        "processor": platform.processor(), "logical_cpu_count": os.cpu_count()},
        "runtime_interpretation": "Descriptive wall time includes fresh process startup and result writing; no efficiency superiority claim.",
    }
    report_path = args.out / "AUDITOR_RUN.json"
    write_json(report_path, report, exclusive=True)
    batch_start = time.perf_counter()
    if validation_errors:
        for record in records:
            if record["status"] == "NOT_RUN_PENDING":
                record["status"] = "NOT_RUN_INPUT_VALIDATION_FAILURE"
    else:
        for record in records:
            remaining = total_cap - (time.perf_counter() - batch_start)
            if remaining <= 0:
                record["status"] = "NOT_RUN_TOTAL_BUDGET"
                continue
            case_start = time.perf_counter()
            record["started_at_utc"] = utc_now()
            output = args.out / f"audit_{record['index']:04d}.json"
            command = [sys.executable, "-B", str(Path(__file__).resolve()),
                       "--worker-input", str((base / record["input_path"]).resolve()), "--worker-output", str(output.resolve()),
                       "--expected-sha", record["input_sha256"],
                       "--worker-limits", json.dumps(limits, separators=(",", ":"))]
            try:
                completed = subprocess.run(command, capture_output=True, text=True, timeout=min(per_case, remaining), check=False)
                if completed.returncode != 0:
                    record.update(status="FAILED_CAP" if "BudgetExceeded" in completed.stderr else "FAILED_EXCEPTION",
                                  returncode=completed.returncode, error=completed.stderr[-12000:])
                else:
                    result_bytes = output.read_bytes()
                    result = json.loads(result_bytes)
                    if result.get("status") != "EXACT_FINITE_DOMAIN_COMPLETE":
                        raise ValueError("Worker did not return a complete exact result")
                    record.update(status="COMPLETE", output_file=output.name,
                                  output_sha256=sha256(result_bytes), output_bytes=len(result_bytes),
                                  feasible_assignments=result["domain"]["feasible_assignments"],
                                  query_count=len(result["queries"]),
                                  world_digest_sha256=result["world_digest_sha256"],
                                  engine_timings_seconds=result["timings_seconds"])
            except subprocess.TimeoutExpired:
                record.update(status="FAILED_TIMEOUT", timeout_seconds=min(per_case, remaining),
                              error="Worker process stopped at declared wall-time cap; no partial exact result claimed")
            except Exception as exc:
                record.update(status="FAILED_EXCEPTION", error=f"{type(exc).__name__}: {exc}")
            record["wall_seconds"] = time.perf_counter() - case_start
            record["ended_at_utc"] = utc_now()
            if record["status"] != "COMPLETE" and output.exists():
                record["partial_output_file"] = output.name
                record["partial_output_sha256"] = sha256(output.read_bytes())
            report["elapsed_seconds"] = time.perf_counter() - batch_start
            write_json(report_path, report)
            if (record["index"] + 1) % 50 == 0 or record["index"] + 1 == len(records):
                print(json.dumps({"completed_positions": record["index"]+1, "total": len(records),
                                  "latest_status": record["status"], "elapsed_seconds": report["elapsed_seconds"]}), flush=True)
    report["ended_at_utc"] = utc_now()
    report["elapsed_seconds"] = time.perf_counter() - batch_start
    report["status_counts"] = dict(collections.Counter(record["status"] for record in records))
    report["status"] = "COMPLETE_ALL_CASES" if all(record["status"] == "COMPLETE" for record in records) else "INCOMPLETE_OR_FAILED_CASES_RETAINED"
    report["feasible_assignments_completed"] = sum(record.get("feasible_assignments", 0) for record in records)
    report["query_cases_completed"] = sum(record.get("query_count", 0) for record in records)
    write_json(report_path, report)
    print(json.dumps({"status": report["status"], "status_counts": report["status_counts"],
                      "report": str(report_path.resolve()), "elapsed_seconds": report["elapsed_seconds"]}), flush=True)
    return 0 if report["status"] == "COMPLETE_ALL_CASES" else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path)
    parser.add_argument("--protocol", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--worker-input", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--worker-output", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--expected-sha", help=argparse.SUPPRESS)
    parser.add_argument("--worker-limits", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker_input is not None:
        worker(args)
        return 0
    if any(value is None for value in (args.index, args.protocol, args.out)):
        parser.error("--index, --protocol and --out are required")
    return run_batch(args)


if __name__ == "__main__":
    raise SystemExit(main())
