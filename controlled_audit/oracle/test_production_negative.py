"""Reproduce the two production-witness misuse checks already executed for the controlled audit."""

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from independent_reference import reconstruct_assignment, validate_witness


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--engine-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    index = json.loads(args.index.read_text())
    checks = []
    for sequence, bad_loss, scenario_id in [
        (0, "2", "control_pairing_A"), (1, "0", "control_pairing_B")
    ]:
        item = index["scenarios"][sequence]
        source = Path(item["path"])
        if not source.is_absolute():
            source = args.index.parent/source
        spec = json.loads(source.read_text())
        if spec["scenario_id"] != scenario_id:
            raise ValueError("unexpected control order")
        production = json.loads((args.engine_dir/f"audit_{sequence:04d}.json").read_text())
        query_id = spec["queries"][0]["id"]
        relaxed = production["queries"][query_id]["vector_product_ablation"]["loss_witnesses"][bad_loss]
        attempted = reconstruct_assignment(spec, query_id, relaxed["candidate_source_assignment"])
        for key in ("candidate", "reference", "fp", "fn", "loss", "rates_candidate", "rates_reference"):
            attempted[key] = relaxed[key]
        try:
            validate_witness(spec, query_id, attempted)
        except ValueError as error:
            checks.append({"scenario_id": scenario_id, "false_common_loss": bad_loss,
                           "status": "PASS", "expected_rejection": str(error)})
        else:
            raise AssertionError("Decoupled witness incorrectly accepted as common")
    result = {"scope": "Production ablation witnesses deliberately mislabelled as common categorical witnesses",
              "status": "PASS", "checks": checks}
    args.out.write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
