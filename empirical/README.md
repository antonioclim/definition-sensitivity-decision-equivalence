# Offline empirical reconstruction and permitted historical aggregates

This component retains the 27 captured OA responses, exact point/secondary results, reporting tables and scientific protocol projection. It also retains the permitted historical production-planning summaries and their withholding/access boundary. There are no protected microdata or newer withheld FAT result blocks.

From this directory, Python 3.12+ and its standard library are sufficient:

```console
python -B verify_package.py
python -B replay_openalex.py --output ../new_oa_check.json
python -B code/verify_selection_properties.py --output ../new_selection_check.json
```

Use new output filenames outside the source tree. Root-level `reproduce.py oa` and `selection` additionally keep logs and execution receipts in separate new work directories.

The source protocol projection retains original dates, hashes, scientific choices and prior-result exposure. It is not a new preregistration. Its original preparation was subsequent to retained results. Administrative workflow labels in two production-planning interpretations have been replaced by the corresponding scientific condition/withholding statement; all numerical fields are preserved.

OA replay is an actual offline reconstruction using the retained independent exact-arithmetic implementation and a later driver. It is not a new acquisition, a third independent implementation or a blinded study. Membership envelopes do not establish joint feasibility across definitions. A zero-selection threshold and all null results remain visible. Provider observations can change, country counts overlap, and the objective is stipulated.

The finite selection checker is bounded corroboration, not proof replacement or an algorithmic-priority claim. The production-planning summaries preserve post-hoc labels, eligibility differences, unresolved-state limits and source-access uncertainty. The full autonomous controlled-input tools are in the separate `fat/` component; the frozen simulation is in `simulation/`.

See root `RIGHTS.md`, the file-level inventory and retained upstream notices for named attribution, existing grants and confirmed component-specific terms for later original contributions. Provider facts and controlled data are not relicensed.
