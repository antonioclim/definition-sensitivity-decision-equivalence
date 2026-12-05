"""Synthetic correctness and tamper checks; no OA stress data are used."""

import copy
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from independent_reference import reference, validate_spec, validate_witness


def unit(identifier, numerator, denominator=10):
    values = numerator if isinstance(numerator, list) else [numerator]
    return {"id": identifier, "denominator": denominator, "options": [
        {"id": str(index), "counts": {"a": value, "b": denominator-value}}
        for index, value in enumerate(values)
    ]}


def case(units):
    return {
        "schema_version": "TASM-CA-1", "scenario_id": "synthetic-only",
        "states": ["a", "b"], "units": units,
        "definitions": {"A": ["a"], "B": ["b"], "EMPTY": []},
        "priority": [u["id"] for u in units], "constraints": [],
        "queries": [
            {"id": "top", "candidate": "A", "reference": "B",
             "rule": {"kind": "highest_k", "k": 1}, "cost_fp": "1", "cost_fn": "1"},
            {"id": "below", "candidate": "A", "reference": "B",
             "rule": {"kind": "below", "threshold": "1/2"}, "cost_fp": "3/2", "cost_fn": "1/2"},
        ],
    }


def run():
    records = []

    def check(name, condition):
        if not condition:
            raise AssertionError(name)
        records.append({"check": name, "status": "PASS"})

    def rejected(name, callback, exception=ValueError):
        try:
            callback()
        except exception as error:
            records.append({"check": name, "status": "PASS", "rejection": str(error)})
        else:
            raise AssertionError(f"{name}: invalid input was accepted")

    spec = case([unit("A", [0, 10]), unit("B", [0, 10]), unit("C", 5)])
    result = reference(spec)
    check("complete product enumeration", result["feasible_world_count"] == 4)
    check("constant loss spectrum", result["queries"]["top"]["loss_values"] == ["2"])
    check("asymmetric rational costs", result["queries"]["below"]["loss_values"] == ["1", "2", "3"])
    check("strict threshold excludes exact equality", "C" not in result["queries"]["below"]["possible"]["candidate"])
    check("no simultaneous-membership claim", result["queries"]["top"]["possible"]["candidate"] == ["A", "B", "C"]
          and result["queries"]["top"]["guaranteed"]["candidate"] == [])
    holes = case([unit("A", 5), unit("B", [0, 10])])
    holes["queries"] = [copy.deepcopy(holes["queries"][0])]
    holes["queries"][0]["reference"] = "EMPTY"
    hole_result = reference(holes)["queries"]["top"]
    check("attainable spectrum retains an unattainable intermediate value", hole_result["loss_values"] == ["0", "2"]
          and hole_result["interval_hull"] == ["0", "2"] and not hole_result["interval_hull_is_attainability_claim"])
    fractional = case([unit("A", 0), unit("B", 5)])
    fractional["queries"] = [copy.deepcopy(fractional["queries"][1])]
    fractional["queries"][0].update(cost_fp="1/3", cost_fn="2/3")
    fractional_result = reference(fractional)["queries"]["below"]
    check("nonintegral loss is preserved exactly", fractional_result["loss_values"] == ["1/3"])
    check("nonintegral normalised loss is preserved exactly", fractional_result["normalised_loss_values"] == ["1/6"])
    for query_id, summary in result["queries"].items():
        for loss, witness in summary["witnesses"].items():
            check(f"self witness {query_id}/{loss}", validate_witness(spec, query_id, witness)["valid"])
    original = result["queries"]["top"]["witnesses"]["2"]
    broken = copy.deepcopy(original)
    broken["assignment"][0] = "unknown"
    rejected("unavailable local option", lambda: validate_witness(spec, "top", broken))
    broken = copy.deepcopy(original)
    broken["counts"]["A"]["a"] += 1
    rejected("altered counts", lambda: validate_witness(spec, "top", broken))
    broken = copy.deepcopy(original)
    broken["loss"] = "0"
    rejected("altered loss", lambda: validate_witness(spec, "top", broken))
    broken = copy.deepcopy(original)
    broken["rates_candidate"]["A"] = "1/2"
    rejected("altered rate", lambda: validate_witness(spec, "top", broken))
    broken = copy.deepcopy(original)
    broken["candidate"] = ["A"]
    rejected("altered selected set", lambda: validate_witness(spec, "top", broken))

    constrained = copy.deepcopy(spec)
    constrained["constraints"] = [{"terms": [
        {"unit": "A", "state": "a", "coefficient": 1},
        {"unit": "B", "state": "a", "coefficient": 1}], "relation": "eq", "rhs": 10}]
    r_constrained = reference(constrained)
    check("joint equality removes locally allowed tuples", r_constrained["feasible_world_count"] == 2
          and r_constrained["infeasible_tuple_count"] == 2)
    rejected("locally feasible but jointly infeasible witness", lambda: validate_witness(constrained, "top", original))
    for relation, rhs, expected in [("le", 10, 3), ("ge", 10, 3)]:
        altered = copy.deepcopy(constrained)
        altered["constraints"][0].update(relation=relation, rhs=rhs)
        check(f"joint {relation} relation", reference(altered)["feasible_world_count"] == expected)
    explicit = copy.deepcopy(spec)
    explicit["allowed_assignments"] = [{"A": "1", "B": "0", "C": "0"}]
    check("explicit common domain", reference(explicit)["feasible_world_count"] == 1)
    rejected("tuple excluded by explicit common domain", lambda: validate_witness(explicit, "top", original))

    ties = case([unit("A", 5), unit("B", 5)])
    tied = reference(ties)
    tw = tied["queries"]["top"]["witnesses"]["0"]
    check("common priority at exact ties", tw["candidate"] == ["A"] and tw["reference"] == ["A"])
    broken = copy.deepcopy(tw)
    broken["reference"] = ["B"]
    rejected("independently changed tie winner", lambda: validate_witness(ties, "top", broken))
    ties["priority"].reverse()
    check("reversed common priority still has zero loss", reference(ties)["queries"]["top"]["loss_values"] == ["0"])

    n = 10**18
    near = case([unit("A", n//2, n), unit("B", n//2+1, n+1)])
    near["queries"] = [{"id": "near", "candidate": "A", "reference": "EMPTY",
                        "rule": {"kind": "highest_k", "k": 1}, "cost_fp": "1", "cost_fn": "1"}]
    nw = reference(near)["queries"]["near"]["witnesses"]["2"]
    check("integer cross-products resolve a floating-point-collapsed near tie", nw["candidate"] == ["B"]
          and float(n//2/n) == float((n//2+1)/(n+1)))
    for k in (0, len(spec["units"])):
        edge = copy.deepcopy(spec)
        edge["queries"] = [copy.deepcopy(spec["queries"][0])]
        edge["queries"][0]["rule"]["k"] = k
        check(f"quota edge {k}", reference(edge)["queries"]["top"]["loss_values"] == ["0"])
    low = copy.deepcopy(near)
    low["queries"][0]["rule"]["kind"] = "lowest_k"
    check("lowest selection uses the opposite exact order", reference(low)["queries"]["near"]["witnesses"]["0"]["candidate"] == ["A"])

    invalid = copy.deepcopy(spec)
    invalid["units"][0]["options"][0]["counts"]["a"] = -1
    rejected("negative category counts", lambda: validate_spec(invalid))
    invalid = copy.deepcopy(spec)
    invalid["units"][0]["denominator"] = 11
    rejected("mass conservation", lambda: validate_spec(invalid))
    invalid = copy.deepcopy(spec)
    invalid["priority"] = ["A", "A", "C"]
    rejected("non-strict priority", lambda: validate_spec(invalid))
    invalid = copy.deepcopy(spec)
    invalid["queries"][0]["cost_fp"] = "0"
    rejected("nonpositive costs", lambda: validate_spec(invalid))
    invalid = copy.deepcopy(spec)
    invalid["queries"][0]["rule"]["k"] = 4
    rejected("oversized quota", lambda: validate_spec(invalid))
    invalid = copy.deepcopy(spec)
    invalid["allowed_assignments"] = []
    rejected("empty feasible domain is not reported exact", lambda: reference(invalid))
    huge = case([unit(f"U{i}", [0, 10]) for i in range(17)])
    rejected("assignment cap blocks a larger product", lambda: reference(huge))
    rejected("timeout does not return a partial exact spectrum", lambda: reference(spec, max_seconds=0), TimeoutError)
    return {"scope": "synthetic correctness and negative tamper checks; no OA stress runs",
            "status": "PASS", "check_count": len(records), "checks": records}


if __name__ == "__main__":
    result = run()
    path = Path(__file__).with_name("ORACLE_SYNTHETIC_CHECKS.json")
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "check_count": result["check_count"], "output": str(path)}))
