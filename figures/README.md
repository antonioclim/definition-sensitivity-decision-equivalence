# Editable scientific figures

This source bundle accompanies **Definition sensitivity and decision equivalence in science and technology indicators**. It contains all five figures, their retained data, native drawings, editable SVGs, fixed scientific scenes and reproducible export code. Figure captions are preserved in `captions/Figure1.txt` through `captions/Figure5.txt`.

## Contents and physical sizes

| Figure | Content | Native page size | PNG at 1200 dpi |
| --- | --- | --- | --- |
| Figure 1 | Measurement and decision architecture | 119 × 111 mm | 5623 × 5245 pixels |
| Figure 2 | Overlapping deterministic event fractions | 119 × 145 mm | 5623 × 6851 pixels |
| Figure 3 | Synthetic reference-cell diagnostics | 119 × 191 mm | 5623 × 9024 pixels |
| Figure 4 | Strict-order determinacy under unresolved states | 119 × 110 mm | 5623 × 5197 pixels |
| Figure 5 | OA semantic mismatch, selected identities and action loss | 157.48 × 179.07 mm | 7440 × 8460 pixels |

Raster exports in `png_1200dpi/` were rendered afresh from vector PDFs at 1200 dpi. They were not enlarged from the manuscript's raster images. Rounding the pixel extent to a whole pixel accounts for a difference of less than one pixel from the ideal physical dimensions. A PNG or TIFF remains a raster image; use the native or SVG source for object editing.

`native/` contains an ODG drawing for every figure and a flat FODG source for Figures 1–4. `svg/` contains SVGs with editable text and vector primitives. `reference_scenes/` records the retained object geometries and, for Figures 2–4, the mapping between source values and data marks. `data/` holds the ten retained CSV files. `FIGURES.json` records per-figure dimensions, editability and source mappings. `SOURCE_DATA_SHA256.json` identifies the retained numerical inputs and derived tables. `MANIFEST_SHA256.json` covers the complete file set.

## Edit the drawings

Open `native/Figure1.odg` through `native/Figure5.odg` in LibreOffice Draw. Text labels, rectangles, lines, markers and arrowheads are native objects. Patterned bars in Figures 2–4 are groups of a bar, hatch strokes and an outline; enter or ungroup the bar group when editing its parts. SVG sources can also be edited in a vector editor that preserves SVG text.

The drawings contain **185 editable text frames** across the five ODG files, with no embedded raster picture used as the scientific drawing. They are vector drawings rather than spreadsheet charts: manually moving a bar does not recalculate its value or its label. For a numerical change, update an explicitly versioned copy of the input and plotting code, regenerate the scene and revalidate the analysis. The supplied rebuild command deliberately rejects changes to the retained data or scientific scenes. Keep figure captions and the associated manuscript interpretation consistent with any authorised scientific change.

Fonts are Liberation Sans for Figures 1–4 and DejaVu Sans for Figure 5. Install both before editing or rebuilding. Other fonts or office versions may change text metrics. The retained page dimensions and small label frames should be respected when making layout edits.

All five ODG files were opened, resaved and exported by LibreOffice Draw in headless mode. On disposable copies, a text frame and a rectangle position were edited and survived native resave and PDF export. This checks native object editability and the real file import/export path; it does not claim a manual GUI editing session. The Figure 5 ODG and its plotting export preserve the same scientific text and page dimensions, with small renderer-dependent text placement differences possible.

## Verify the supplied package

Use Python 3.10 or later. The recorded execution used Python 3.12.16 and the versions pinned in `requirements.txt`.

```bash
python verify_package.py
python -m pip install -r requirements.txt
python code/verify_figures.py
```

The package verifier checks the entire declared file set and its SHA-256 contents. The figure verifier does not import the plotting code. It reconciles seven deterministic event fractions with their integer counts, checks 31 source-linked numerical values and their mark geometry, recomputes 108 OA rates and three semantic losses and independently ranks integer ratios by cross-multiplication. It checks all twelve rule/definition selected sets and losses, eight strict rank boundaries and the four empty threshold sets. These are checks of retained evidence and its presentation.

## Rebuild all five figures

The rebuild additionally needs LibreOffice (`soffice`) and Poppler (`pdftops`) on the executable search path. The Python dependencies are Matplotlib, PyMuPDF and Pillow. No network request or protected microdata is required.

Choose a **new output directory outside this source folder**. The command refuses an existing output directory, reads the source package without changing it and writes all render products to the new directory. Temporary office and font profiles are separate from the source package.

```bash
python code/rebuild_figures.py --output-dir /tmp/tasm-figures-rebuilt --dpi 1200
python code/verify_figures.py --exports /tmp/tasm-figures-rebuilt --dpi 1200
python verify_package.py
```

Use another new path if `/tmp/tasm-figures-rebuilt` already exists. On Windows, supply a suitable absolute output path and, if necessary, the executable paths through `--soffice` and `--pdftops`.

The rebuild produces native ODG/FODG sources, SVG, font-embedded vector PDF, vector EPS, PNG and losslessly compressed TIFF, plus small previews and validation records. Figures 1–4 follow the retained scene definitions and native drawing export. Figure 5 recomputes exact rational quantities from the accompanying country counts and renders its retained scene. PNG and TIFF products are rasterised from those vector PDFs at the requested resolution. File container metadata may differ between software versions or rebuilds; numerical data and retained scientific scenes are checked exactly.

## Interpretation and limits

Figure 1 is a conceptual workflow. Its five-stage CSV is an architecture register; the explicit geometry and wording are defined in the scene and plotting code. Figures 2–4 reproduce retained synthetic/deterministic summaries. Figure 2's decimal source fractions are rounded; their integer event/case pairs define the exact fractions. Figure 3's 97% standard-software / 3% platform split is a design assumption, and its displayed mismatch masses use total synthetic state mass. Figure 4's bounds are deterministic assignment bounds, with strict orderability and excluded point ties as stated in its caption. Rebuilding these drawings does not rerun their underlying simulation or add access to withheld inputs.

Figure 5 uses the retained 27-country OA count table, equal country weights, the declared positive classes and objective Q, and the same three rules as its caption. The data include all six retained provider states and zero unresolved counts. The current figure shows selected-country identities as well as loss. The Malta–Cyprus and Hungary–Bulgaria substitutions preserve loss 4/27; the below-one-quarter rule has four empty selected sets and zero loss, and is not plotted. The country-count CSV is sufficient for standalone recalculation. A fresh acquisition from the provider is outside this figure rebuild. The results remain conditional on the retained counts, definitions, objective and rules.

For source attribution and the limited scope of retained notices, see `SOURCE_ATTRIBUTION.md`.
