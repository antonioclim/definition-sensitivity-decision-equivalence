# Controlled finite-domain audit

This component supports **Definition sensitivity and decision equivalence in science and technology indicators**. It retains the scientific projection of the controlled finite-domain audit conducted on 4 December 2026. It supplies the entire finite grid, both exact implementations, all results and the assignments supporting the illustrated loss values. It is separate from the frozen simulation and the original version 1.0.0 evidence.

The audit is conditional on a stated indicator objective and finite constructed supports. The retained country data have zero unknown status mass. The masked pools and coupling restrictions are constructed stresses, not observed missing records or estimated classification errors. No new country data were acquired for this addendum.

## Reading the evidence

| File or directory | Content |
|---|---|
| `Protocol.json` | Scientific projection of the locally fixed design, with its original timestamp, original hash, prior exposure and unchanged scientific choices |
| `All_query_results.csv` | All 7,569 queries: baseline and stresses, including all null outcomes |
| `Results_summary.json` | Complete scenario and query totals by family |
| `Selected_example.json` | The single common-versus-vector-product gap and its common and relaxed-domain witnesses |
| `Joint_assignments_example.csv` | All 27 assignments in that example, with counts, exact rates, selected identities and loss |
| `scenarios/` | The baseline and 840 controlled scenarios, bound to the projected protocol and index by SHA-256 |
| `controls/` | Seven exact correctness-control domains |
| `engine/` | Principal auditor, batch driver, targeted tests and every retained result |
| `oracle/` | Separately implemented reference, independent result/witness checks and every retained result |
| `inputs/` | Exact copies of the required retained raw counts and historical scientific design records |
| `Input_validation.json` | Independent reconstruction of the domain design from raw counts |
| `Original_run_summary.json` | Explicitly labelled summary of the original recorded execution, including the timings cited in S13 |
| `Verification_summary.json` | Executed verification of this projection and exact scientific agreement with the retained original results |
| `SOURCE_IDENTITIES.json` | Provenance of exact source copies and disclosed projection changes |
| `MANIFEST_SHA256.json`, `verify_package.py` | Closed file inventory and evidence-binding checks |

The country codes within selected sets are alphabetical and do not encode rank within the set. All 27 countries remain eligible under every rule. Country-associated publication sets can overlap, so their totals are not a count of distinct EU publications.

## Reproduce from a fresh extraction

Python 3.10 or later is required. The controlled-audit code uses only the Python standard library. Run from this extracted directory:

```console
python -B verify_package.py
python -B reproduce.py --out ../Controlled_Audit_replay
```

Choose a new output directory outside this package. The replay verifies the sealed inputs, reconstructs the full scenario grid independently, reruns both implementations, validates all common and relaxed-domain witnesses and compares all scientific results with the supplied outputs. Timing and execution metadata may differ. The final replay report must say `PASS_FULL_REPLAY`. An error or incomplete component prevents that status. The originals are not overwritten.

The original computational caps are unchanged: 100,000 input assignments per case, 30 seconds per case and 900 seconds per implementation. The complete finite grid is much smaller than the assignment cap. No timeout or cap was reached in the recorded original run or the projection verification. This does not establish a general complexity or efficiency guarantee.

For a single case:

```console
python -B engine/exact_auditor.py scenarios/cases/sparse_block__bronze_green__rho05__B02.json ../single_case.json
```

The full wrapper additionally covers the seven controls, eight principal test groups, 38 independent synthetic checks and two negative tests that reject decoupled output witnesses when mislabelled as common assignments. The principal suite includes 5,832 finite interval-image comparisons. These are bounded correctness checks, not formal verification of arbitrary inputs.

## Scope and interpretation

The 840 stress scenarios contain 7,560 queries; the observed baseline adds nine. There are 31,411 feasible assignments summed over scenarios, with repetitions between scenarios. These counts describe the designed grid and have no probability or prevalence interpretation.

Only one stress query has a strict common-versus-vector-product gap: D2 versus Q under lowest-three selection, with a nominal 5% bronze–green pool in Cyprus, Czechia and Germany. The common loss set is `{4}`, whereas both relaxations admit `{2, 4}`. The false improvement in the minimum uses incompatible Cyprus allocations; the maximum is unchanged. The sparse support contains three allocations per active country and does not exhaust intermediate integer completions.

All 4,860 dense queries have equal common and ablation spectra. Ten nevertheless have non-constant common loss. All 2,520 stress-threshold queries and the three baseline threshold queries have zero loss. The 83 additional rectangle effects occur in synchronised scenarios and are distinct from the common-versus-vector-product gap. All outcomes are retained, including the 7,485 queries in which all three spectra coincide.

The common-assignment reference returns the same scientific result. The vector product and coordinate rectangles remove information from the same problem; they are information ablations, not rival algorithms representing the literature. No new algorithm, reduction, efficiency advantage, external outcome validation or institutional decision benefit is established by these checks.

## Provenance of the projection

The original finite design was fixed locally at 08:32:34 UTC on 4 December 2026. Earlier manuscript results, the observed country counts and the illustrative finite controls were already known. The original design was not an external or blinded preregistration. `Protocol.json` was prepared later as a labelled scientific projection; it explicitly retains this distinction and identifies the original record by its hash.

The scientific projection uses schema `TASM-CA-1`. Mathematical inputs, exact algorithms, scenario IDs, rules, costs, selection of the illustrative case and stopping criteria are unchanged. The projection was re-executed and every scientific output matched the original retained audit after excluding schema, execution-binding and timing metadata. `Original_run_summary.json` and `Verification_summary.json` distinguish the original execution from this later packaging check.

Those retained full-execution records precede the validation reported for version 1.1.0. The root `provenance/VALIDATION.json` records a replay of the selected strict-gap case with both implementations and verification of every stored evidence binding, without repeating the full grid. The inventory verifier now renders relative paths as POSIX paths on all platforms. That one path-format correction changes no scientific calculation. Native Windows execution remains unverified.

This replay covers the controlled finite audit only. It does not rerun the historical million-replication simulation or controlled-access production-planning microdata. It does not execute external ranking software or query a current data provider. The original scientific materials remain preserved separately with their historical identities.

## Rights and attribution

Named attribution and component-specific rights are recorded in the root `RIGHTS.md` and `RIGHTS_INVENTORY.json`. MIT applies to later original author-owned code; CC BY 4.0 applies to later original author-owned documentation, generated data and results within the scope of the root rights inventory. Upstream data notices are retained and provider material is not relicensed.
