# ODSA scientific reproducibility materials

**Version 1.1.0**

Research software and recorded scientific data for *Definition sensitivity and decision equivalence in science and technology indicators*, by Antonio Clim, Bucharest University of Economic Studies.

The distribution combines the retained frozen simulation, offline OpenAlex reconstruction, public production-planning evidence, a separate controlled finite-domain audit and editable figure sources. It supports inspection and reproduction of definition-dependent indicator values, selected units and objective-relative losses. The scientific results, null outcomes and their limits are retained.

## Scientific components

| Directory | Evidence and executable scope |
|---|---|
| `simulation/` | Original frozen protocol and engine, complete stored metric-summary tables, reference tables and structural/moment validator |
| `empirical/` | All 27 retained OA responses, exact-arithmetic replay, stipulated design and permitted historical production-planning aggregates |
| `controlled_audit/` | Complete baseline plus 840 constructed scenarios, seven controls, both exact implementations, every result and common/relaxed-domain witnesses |
| `fat/` | Autonomous controlled-input FAT producer, replay adapter, independent verifier, exact contracts and bounded synthetic/aggregate checks; no controlled CSV or protected outputs |
| `figures/` | Five original-data figures, native ODG/FODG, SVG, PNG, CSV/scene inputs and standalone build/check tools |
| `provenance/` | Scientific source identities, explicit projection boundaries and current validation scope |
| `LICENSES/`, `third_party_notices/` | Retained exact legal texts and notices; see the component-specific scope in `RIGHTS.md` |

The two large simulation CSVs are stored without changing their uncompressed bytes inside `simulation/retained_metric_tables.zip`. Every repository file is below 100 MiB. No large table is omitted, no external data download is required for stored-table validation and no Git LFS or Actions workflow is used. The explicit `stored-simulation` command extracts these tables into a new external work directory and validates them there.

## Start with integrity

Use Python 3.12 or later. Integrity checking, stored-table validation, OA replay, finite selection checks and the controlled audit use the Python standard library. Run from this extracted root:

```console
python -B reproduce.py verify
```

The expected result is `PASS_FILE_INTEGRITY`. It verifies the closed outer inventory and every uncompressed member of the archived metric tables, including CRC and exact SHA-256 identities. It rejects changed, extra, missing, duplicated, unsafe or symbolic entries. Integrity success establishes file identity within the declared scope, not mathematical proof or independent validation of the scientific conclusions.

For a genuine Git clone only, add `--allow-git-metadata` to explicitly exclude its root Git metadata from the scientific inventory. This option performs no Git command. The supplied archives themselves contain no Git internals. `.gitattributes` disables automatic line-ending conversion so the scientific byte identities are retained.

## Bounded offline workflows

Choose a new directory outside the payload for each operation. Existing destinations are refused. None of the following commands executes a full Monte Carlo run or controlled microdata:

```console
python -B reproduce.py oa --work-dir ../odsa_oa_check
python -B reproduce.py selection --work-dir ../odsa_selection_check
python -B reproduce.py controlled-selected --work-dir ../odsa_selected_check
python -B reproduce.py stored-simulation --work-dir ../odsa_stored_check
```

The OA workflow uses all 27 retained provider responses. It reconstructs the represented point/secondary results and reporting tables with exact arithmetic, without contacting OpenAlex. The selection workflow is bounded finite corroboration, not a proof replacement. The selected controlled case reruns both implementations and compares every scientific result with its retained record, excluding only explicitly named timing and batch-binding metadata. The complete finite audit remains available as an explicit separate operation:

```console
python -B reproduce.py controlled-all --work-dir ../odsa_controlled_full
```

That command runs the complete 841-scenario audit, seven controls and its independent checks. It is not the frozen Monte Carlo simulation. The component documentation distinguishes the retained original full-audit execution from the bounded checks reported for this version; availability of a command does not establish that it was executed.

## Environments without administrator installation

Python and, for FAT checks, Node.js must already be available. The project does not invoke `sudo`, install operating-system packages or activate a shell execution-policy workaround.

### Ubuntu/Linux

The core standard-library workflows can use an existing Python 3.12+ installation. For protocol validation or optional simulator execution, create a sibling environment:

```bash
python3.12 -m venv ../odsa_env
../odsa_env/bin/python -m pip install -r simulation/03_EXECUTABLE/requirements.txt
../odsa_env/bin/python -B reproduce.py protocol --work-dir ../odsa_protocol_check
```

No activation is required. Dependency installation may contact the package index; the scientific replay/check operations themselves are offline. If the Python `venv` facility is unavailable, use an already prepared environment with the pinned requirements; this package does not request administrator changes.

### Windows PowerShell 5.1

The Python launcher and Python 3.12 must already be installed. Direct native-command invocation avoids activation and is compatible with PowerShell 5.1 syntax:

```powershell
py -3.12 -m venv '..\odsa_env'
if ($LASTEXITCODE -ne 0) { throw 'Environment creation failed.' }
& '..\odsa_env\Scripts\python.exe' -m pip install -r 'simulation\03_EXECUTABLE\requirements.txt'
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
& '..\odsa_env\Scripts\python.exe' -B reproduce.py protocol --work-dir '..\odsa_protocol_check'
if ($LASTEXITCODE -ne 0) { throw 'Protocol check failed; read the external log.' }
& '..\odsa_env\Scripts\python.exe' -B reproduce.py oa --work-dir '..\odsa_oa_check'
if ($LASTEXITCODE -ne 0) { throw 'OA check failed; read the external log.' }
```

Apply the same exit-code check after each later native command. The reported validation was performed on Linux. Native PowerShell/Windows and browser execution have not been established by those checks.

## Optional paths and exact dependencies

| Operation | Requirements |
|---|---|
| Core integrity, retained-table validation, OA, finite selection, controlled audit | Python 3.12+ standard library |
| Frozen protocol validation and original simulator | `simulation/03_EXECUTABLE/requirements.txt`: NumPy 2.3.5, PyYAML 6.0.3, pytest 9.0.2 |
| FAT bounded synthetic/aggregate checks | Python 3.12+ and Node.js; no controlled input |
| Intentional FAT reconstruction | `fat/requirements.txt`, Node.js and the separately authorised exact CSV |
| Figure rebuilding | `figures/requirements.txt`; external exporters and fonts as documented in `figures/README.md` |

```console
python -B reproduce.py fat-checks --work-dir ../odsa_fat_checks
python -B figures/verify_package.py
python -B figures/code/verify_figures.py
python -B figures/code/rebuild_figures.py --output-dir ../odsa_figures_rebuilt --dpi 1200
```

The FAT bounded checks compare retained mathematical functions, finite row classifications, Node parser/formula mechanics, public aggregates and independent synthetic fixtures. A deliberately incorrect synthetic CSV must be rejected before protected output is created. These checks do not constitute a new FAT empirical replay.

An intentional full simulation remains gated in the unchanged runner:

```console
python -B simulation/03_EXECUTABLE/run_protocol.py --protocol simulation/02_FROZEN_PROTOCOL/eint_r2_decision_protocol.yml --freeze simulation/02_FROZEN_PROTOCOL/eint_r2_decision_protocol.freeze.json --output-dir ../odsa_new_full_simulation --mode full --authorise-full --workers 1
```

This requests the original 1,080,000 replications. It was not executed as part of the bounded validation reported for this version. The original implementation can vary in last-bit floating-point summation across processes; assess numerical agreement and byte identity separately.

## Results and limitations that remain

The stored simulation covers 270 cells and contains 1,076,760 pooled/deterministic summary rows and 1,708,560 stream-summary rows. It retains metric summaries, not individual replicate trajectories. The stream table matches its registered historical fingerprint; the pooled table does not. Its current bytes are the retained reproduced table. The original full-run convergence-validator source remains unrecovered. The supplied validator has a structural/moment scope and does not recreate the original z-span or stream-index-drift implementation.

The OA cohort concerns 2024 publications, captured in a sequential November 2026 batch. Country-associated sets can overlap. The original acquisition payload preceding the retained recovery batch was lost; that failure is not reversed or backdated by replay. The objective, costs and quotas are stipulated. Empty threshold selections, all null comparisons and uncertainty limitations remain visible.

The controlled audit reports all 7,569 queries. Only one stress query has a strict common-versus-vector-product gap: common loss `{4}`, relaxed loss `{2, 4}`, so the exact minimum rises from 2 to 4 while the maximum stays 4. All 4,860 dense queries retain equal spectra; the 83 additional rectangle effects are a separate consequence of removing cross-country restrictions. The 7,485 queries with all three spectra equal are retained. The constructed masks are not observed missing records, and grid frequencies are not empirical probabilities. The independent common-assignment reference returns the same scientific result; no new ranking algorithm or efficiency advantage is claimed.

Controlled FAT microdata, private working records, the newer eligible roster, exact eligible count and four newer FAT numerical blocks are absent. `fat/README.md` documents the exact input identity and the separate intentional execution. Current bounded checks establish neither an empirical rerun of the projected code nor permission to release protected results. The original download-event date, upstream indicator construction and unresolved-row eligibility limitations remain open.

## Provenance, rights and citation

The original v1.0.0 scientific sources retain their historical identities. The distribution uses labelled scientific projections whose source hashes, mathematical inputs, algorithms, numerical results and limitations remain traceable. The simulation YAML/freeze and complete table bytes remain unchanged. The FAT projection is explicitly distinguished from the historical byte-identical HTML and its recorded execution; its numerical functions and contracts are preserved, while presentation/workflow labels and file bindings differ.

The historical source release is [v1.0.0 on GitHub](https://github.com/antonioclim/definition-sensitivity-decision-equivalence/releases/tag/v1.0.0). The recorded identifier `10.5281/zenodo.24213372` pertains only to those historical materials; it is not a DOI for version 1.1.0. The version 1.0.0 record is published according to its retained record export; the concept DOI is `10.5281/zenodo.24213371`. Version 1.1.0 is a separate, as yet unpublished distribution. No new Zenodo version record or DOI is asserted.

`CITATION.cff` and `CITATION.md` identify this version. No DOI or publication date has been assigned to version 1.1.0. `RIGHTS.md` and `RIGHTS_INVENTORY.json` distinguish retained original grants, provider terms and the confirmed component-specific terms for later original contributions. The archive is not uniformly dual-licensed. Source facts, third-party notices and controlled-data exclusions retain their own status.

## Contact

Antonio Clim, Bucharest University of Economic Studies: [antonio.clim@csie.ase.ro](mailto:antonio.clim@csie.ase.ro).
