"""Independent controlled input audit: raw OA counts + scientific protocol projection -> every case.

No production builder, engine or oracle imports. This script checks inputs and
feasibility counts only; it does not calculate scientific selections or losses.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from fractions import Fraction
import hashlib
from itertools import combinations, product
import json
from pathlib import Path
import sys

PINNED_PROTOCOL = "1aad8c774de8ebd80683d16802e81bfc61f14e2db0da4e44aa7389a9f8060ad1"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, description):
    if not condition:
        raise ValueError(description)


def audit(root):
    protocol_file = root / "Protocol.json"
    p = load(protocol_file)
    require(sha(protocol_file) == PINNED_PROTOCOL, "Scientific protocol projection identity")
    require(p["original_design_sha256"] == "86afbd2ade500b63e6f6cde3ed660c49a0955b9beb0291d3422a78a0f5612f7f", "Original locally fixed design identity")
    require(p["prepared_at_utc"] == "2026-12-04T08:32:34.483735+00:00", "Original design timestamp record")
    sources = root / "inputs/Review_Materials"
    inp_path = sources / "openalex/input.json"
    inp = load(inp_path)
    require(sha(inp_path) == p["source_identity"]["oa_input_sha256"], "OA input identity")
    for path, key in [("protocol/empirical_design.json", "retained_empirical_design_sha256"),
                      ("simulation/design.json", "retained_simulation_design_sha256")]:
        require(sha(sources / path) == p["source_identity"][key], "Retained protocol identity " + path)
    states, units = p["state_order"], p["units"]
    require(states == sorted(states) and len(states) == 6, "Six ordered categories")
    require(units == sorted(units) and len(units) == 27 and len(set(units)) == 27, "27 ordered units")
    require(p["priority"] == units == inp["priority"], "Historical and frozen priority")
    pairs = [list(pair) for pair in combinations(states, 2)]
    require(p["category_pairs"] == pairs, "All 15 unordered pairs")
    blocks = [units[i:i+3] for i in range(0, len(units), 3)]
    require(p["active_blocks"] == blocks, "Nine consecutive three-unit blocks")
    raw_counts, denominators = {}, {}
    raw_hashes = {r["path"]: r["sha256"] for r in p["source_identity"]["raw_files"]}
    require(set(raw_hashes) == {f"openalex/raw/{u}.json" for u in units}, "Raw register closure")
    source_units = {u["id"]: u for u in inp["units"]}
    require(set(source_units) == set(units), "Input country coverage")
    coverage = {c["unit_id"]: c for c in load(sources / "openalex/coverage.json")["countries"]}
    for unit in units:
        relative = f"openalex/raw/{unit}.json"
        raw_file = sources / relative
        require(sha(raw_file) == raw_hashes[relative], "Raw source hash " + unit)
        raw = load(raw_file)
        buckets = {b["key"]: b["count"] for b in raw["group_by"]}
        require(len(buckets) == len(raw["group_by"]), "Unique raw state buckets " + unit)
        require(set(buckets) <= set(states) | {"unknown"}, "Known raw states " + unit)
        require(buckets.get("unknown", 0) == 0, "Zero observed unknown mass " + unit)
        c = {s: buckets.get(s, 0) for s in states}
        require(all(type(v) is int and v >= 0 for v in c.values()), "Integer raw counts " + unit)
        n = raw["meta"]["count"]
        require(sum(c.values()) == n > 0, "Raw count conservation " + unit)
        u = source_units[unit]
        require(c == {s: int(v) for s, v in u["state_totals"].items()}, "Raw/input reconciliation " + unit)
        require(int(u["known_denominator"]) == n and int(u["unresolved_total"]) == 0, "Raw/input denominator " + unit)
        require(coverage[unit]["N"] == n and coverage[unit]["M"] == 0, "Coverage denominator " + unit)
        require({s: coverage[unit]["counts"][s] for s in states} == c, "Coverage state counts " + unit)
        raw_counts[unit], denominators[unit] = c, n
    require(p["definitions"] == {
        **{f"D{i+1}": d["states"] for i, d in enumerate(inp["boundaries"])},
        "Q": inp["objective"]["states"]}, "Definitions preserve source semantics")

    expected_keys = {("observed_baseline", (), None, None)}
    for family in p["families"]:
        name = family["id"]
        levels = family.get("m", family.get("nominal_total_pool_fraction"))
        active_blocks = ["ALL27"] if name == "sparse_synchronised" else [f"B{i+1:02d}" for i in range(9)]
        for pair, level, block_id in product(pairs, levels, active_blocks):
            expected_keys.add((name, tuple(pair), level, block_id))
    require(len(expected_keys) == 841, "Frozen grid case arithmetic")
    scenario_dir = root / "scenarios"
    index = load(scenario_dir / "index.json")
    require(index["protocol_sha256"] == PINNED_PROTOCOL, "Scenario index protocol identity")
    records = index["scenarios"]
    require(len(records) == 841, "841 indexed cases")
    indexed_paths = [r["path"] for r in records]
    require(len(indexed_paths) == len(set(indexed_paths)), "Unique indexed paths")
    actual_paths = {str(f.relative_to(scenario_dir)) for f in (scenario_dir / "cases").glob("*.json")}
    require(set(indexed_paths) == actual_paths, "Closed scenario file inventory")
    require(len({r["scenario_id"] for r in records}) == 841, "Unique scenario identifiers")
    expected_query_values = {
        (candidate, p["queries"]["reference"], json.dumps(rule, sort_keys=True), "1", "1")
        for candidate, rule in product(p["queries"]["candidate"], p["queries"]["rules"])
    }
    seen_keys, details, family_worlds = set(), [], Counter()
    counts_checked = options_checked = metadata_masks = 0
    for entry in records:
        path = scenario_dir / entry["path"]
        require(path.resolve().is_relative_to(scenario_dir.resolve()), "Scenario path containment")
        require(sha(path) == entry["sha256"], "Scenario hash " + entry["scenario_id"])
        case = load(path)
        identifier = case["scenario_id"]
        def check(condition, text):
            require(condition, identifier + ": " + text)
        check(identifier == entry["scenario_id"], "Index identifier")
        check(case["schema_version"] == "TASM-CA-1", "Schema")
        check(case["states"] == states, "State register/order")
        check(case["priority"] == units, "Fixed common priority")
        check(case["definitions"] == p["definitions"], "Unchanged definitions")
        check([u["id"] for u in case["units"]] == units, "Complete ordered 27-unit population")
        queries = case["queries"]
        check(len(queries) == 9 and len({q["id"] for q in queries}) == 9, "Nine distinct queries")
        actual_q = {(q["candidate"], q["reference"], json.dumps(q["rule"], sort_keys=True),
                    str(Fraction(q["cost_fp"])), str(Fraction(q["cost_fn"]))) for q in queries}
        check(actual_q == expected_query_values, "Frozen rule/reference/cost combinations")
        prov = case["provenance"]
        family = prov["family"]
        check(family == entry["family"], "Indexed family")
        check(prov["protocol_sha256"] == PINNED_PROTOCOL, "Case protocol identity")
        pair = tuple(prov.get("category_pair", []))
        level, block_id = prov.get("level"), prov.get("block_id")
        key = (family, pair, level, block_id)
        check(key in expected_keys and key not in seen_keys, "Expected nonduplicate grid coordinate")
        seen_keys.add(key)
        active = ([] if family == "observed_baseline" else units if block_id == "ALL27"
                  else blocks[int(block_id[1:])-1])
        if family != "observed_baseline":
            check(prov["active_units"] == active, "Active block")
            check(prov["evidence_class"] == "controlled_constructed_stress", "New evidence label")
        else:
            check(prov["evidence_class"] == "retained_OA_reconstruction", "Baseline evidence label")
        mask_info = {m["unit"]: m for m in prov.get("mask_records", [])}
        check(set(mask_info) == set(active), "Mask record coverage")
        option_maps, original_assignment, supports, masks = {}, {}, {}, {}
        for u in case["units"]:
            unit, n = u["id"], denominators[u["id"]]
            check(u["denominator"] == n, "Unchanged denominator " + unit)
            original = raw_counts[unit]
            actual_options = u["options"]
            check(len({o["id"] for o in actual_options}) == len(actual_options), "Unique option IDs " + unit)
            option_maps[unit] = {o["id"]: o["counts"] for o in actual_options}
            if unit not in active:
                check(len(actual_options) == 1 and actual_options[0]["counts"] == original, "Inactive counts " + unit)
                original_assignment[unit] = actual_options[0]["id"]
                continue
            a, b = pair
            requested = int(level) if family.startswith("dense") else (Fraction(level) * n / 2).__floor__()
            m = min(requested, original[a], original[b])
            support = list(range(2*m+1)) if family.startswith("dense") else sorted({0, m, 2*m})
            supports[unit], masks[unit] = support, m
            check(len(actual_options) == len(support), "Complete declared support " + unit)
            expected_counts = []
            for x in support:
                completed = dict(original)
                completed[a] = original[a] - m + x
                completed[b] = original[b] + m - x
                expected_counts.append(completed)
            check([o["counts"] for o in actual_options] == expected_counts, "Allocation equations/support order " + unit)
            for option in actual_options:
                check(set(option["counts"]) == set(states), "Complete category counts " + unit)
                check(all(type(v) is int and v >= 0 for v in option["counts"].values()), "Nonnegative integer counts " + unit)
                check(sum(option["counts"].values()) == n, "Option mass conservation " + unit)
                options_checked += 1
                counts_checked += len(states)
            original_id = actual_options[support.index(m)]["id"]
            original_assignment[unit] = original_id
            record = mask_info[unit]
            expected_mask = {"unit": unit, "category_a": a, "category_b": b,
                "original_a": original[a], "original_b": original[b],
                "requested_per_category": requested, "m": m, "pool": 2*m,
                "actual_masked_fraction": str(Fraction(2*m,n)), "cap_active": m < requested,
                "support_x": support, "observed_option": original_id}
            check(record == expected_mask, "Mask provenance/cap/fraction " + unit)
            metadata_masks += 1
        if family == "dense_conserved":
            a = pair[0]
            expected_constraint = {"terms": [{"unit": u, "state": a, "coefficient": 1} for u in active],
                                   "relation": "eq", "rhs": sum(raw_counts[u][a] for u in active)}
            check(case["constraints"] == [expected_constraint], "Constructed conservation constraint")
            feasible = sum(sum(xs) == sum(masks.values()) for xs in product(*(supports[u] for u in active)))
        else:
            check(case["constraints"] == [], "No unstated constraints")
            feasible = 1
            for unit in active:
                feasible *= len(supports[unit])
        if family == "sparse_synchronised":
            allowed = case.get("allowed_assignments")
            expected_worlds = set()
            actual_worlds = set()
            for t in (0, 1, 2):
                expected_worlds.add(tuple(t*masks[u] for u in units))
            check(isinstance(allowed, list), "Explicit synchronised support")
            for world in allowed:
                check(set(world) == set(units), "Complete explicit world")
                recovered_x = []
                for unit in units:
                    check(world[unit] in option_maps[unit], "Explicit valid option " + unit)
                    counts = option_maps[unit][world[unit]]
                    recovered_x.append(counts[pair[0]] - raw_counts[unit][pair[0]] + masks[unit])
                actual_worlds.add(tuple(recovered_x))
            check(actual_worlds == expected_worlds and len(allowed) == len(expected_worlds), "Exactly the common modes")
            check(original_assignment in allowed, "Observed world explicitly retained")
            feasible = len(expected_worlds)
        else:
            check("allowed_assignments" not in case, "No hidden support restriction")
        # Original x=m belongs to every local support and meets the only allowed
        # conserved constraint. No scientific selection or loss is computed.
        check(all(option_maps[u][original_assignment[u]] == raw_counts[u] for u in units), "Full observed world retained")
        family_worlds[family] += feasible
        details.append({"scenario_id": identifier, "family": family,
                        "independently_counted_feasible_worlds": feasible,
                        "sha256": entry["sha256"]})
    require(seen_keys == expected_keys, "Complete frozen design coverage")
    require(sum(family_worlds.values()) == p["anticipated_worlds_if_no_mask_caps"], "Expected feasible world arithmetic")
    return {"status": "PASS", "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "protocol_sha256": PINNED_PROTOCOL, "scenario_index_sha256": sha(scenario_dir / "index.json"),
        "script_sha256": sha(Path(__file__)), "independence": "No builder, engine or oracle imports or calls; raw-count reconstruction and protocol checks only",
        "raw_countries": 27, "case_count": len(details), "query_count": 9*len(details),
        "mask_metadata_records_checked": metadata_masks,
        "active_options_checked": options_checked, "active_category_counts_checked": counts_checked,
        "feasible_world_counts_by_family": dict(family_worlds),
        "feasible_worlds_total": sum(family_worlds.values()), "cases": details,
        "limitations": ["No selections, losses or witnesses computed by this input audit.",
                        "The retained design timestamp is not independent external timestamping; the present scientific projection was prepared later."]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    try:
        result = audit(args.root)
    except Exception as exc:
        result = {"status": "FAIL", "error_type": type(exc).__name__, "error": str(exc)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "cases"}))
    sys.exit(0 if result["status"] == "PASS" else 1)
