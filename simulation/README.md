# Frozen simulation sources and retained results

The YAML protocol, SHA-256 freeze, engine, tests, aggregate tables and complete retained metric-summary CSV bytes remain those of the recorded scientific study. Two ancillary provenance documents use scientific role descriptions while retaining source hashes; they do not amend the frozen design or rewrite its original date/hash.

`retained_metric_tables.zip` contains both complete CSVs at their original logical paths under `09_R4_FULL_REPRODUCTION/outputs/`, with an independent closed manifest. Run `python -B reproduce.py stored-simulation --work-dir ../new_stored_check` from the distribution root. Tables are verified and extracted outside this tree before the unchanged structural/moment validator reads them. No simulator is invoked.

The protocol/engine are in `02_FROZEN_PROTOCOL/` and `03_EXECUTABLE/`. The retained validator is `08_R3_VERIFICATION/computation/validate_full_outputs_r3.py`; its reference tables are in `06_R2_REPRODUCTION/REFERENCE_AUDIT_20261111/`. Original execution dates and prior-result exposure retain their historical scope.

The two `04_SMOKE_OUTPUTS_NOT_MANUSCRIPT_EVIDENCE/` fixtures are original metadata/notice records required by an original test. They describe 200 historical mechanics replications and are excluded from manuscript evidence. They are not a fresh run or additional scientific results.

The complete summary tables represent 270 cells and the recorded 1,080,000-replication execution. They are not individual replicate observations. Known pooled-table historical hash nonidentity, stream-table identity and the unrecovered original convergence-validator source remain explicit. Scientific validity is not established by hashes, and no new full simulation was performed as part of the validation reported here.
