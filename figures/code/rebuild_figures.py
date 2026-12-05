#!/usr/bin/env python3
"""Rebuild all five retained figures into a new directory outside this package.

Example: python code/rebuild_figures.py --output-dir /tmp/tasm-figures-rebuilt
The figure data and source package are read only. This command draws the retained
results; it does not rerun simulations or acquire data.
"""
from __future__ import annotations

import argparse
import csv
import gc
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode=True
import figures_1_to_4 as first_four
import figure_5 as fifth

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(command, log, timeout=55):
    result = subprocess.run([str(x) for x in command], capture_output=True,
                            text=True, timeout=timeout, check=False)
    log.write_text(result.stdout+'\n'+result.stderr, encoding='utf-8')
    if result.returncode:
        raise RuntimeError(f'{Path(str(command[0])).name} failed; see {log.name}')


def check_inputs():
    expected = json.loads((ROOT/'SOURCE_DATA_SHA256.json').read_text())
    for relative, digest in expected.items():
        path=ROOT/relative
        require(path.is_file() and sha(path)==digest, f'Retained input changed or missing: {relative}')
    return expected


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--dpi', type=int, default=1200,
                        help='Fresh rasterisation resolution, at least 1000 (default: 1200).')
    parser.add_argument('--soffice', default='soffice')
    parser.add_argument('--pdftops', default='pdftops')
    args=parser.parse_args()
    output=args.output_dir.resolve()
    require(output!=ROOT and ROOT not in output.parents, 'Output must be outside the source package.')
    require(not output.exists(), 'Output must be a new, nonexistent directory.')
    require(args.dpi>=1000, 'Use at least 1000 dpi for the scientific export set.')
    for exe in (args.soffice,args.pdftops):
        require(shutil.which(exe) is not None, f'Required executable unavailable: {exe}')
    input_hashes=check_inputs()
    output.mkdir(parents=True)
    directories=['native','svg','pdf','eps',f'png_{args.dpi}dpi',f'tiff_{args.dpi}dpi','previews','scenes','derived_data','logs']
    for name in directories:
        (output/name).mkdir()
    for number in range(1,5):
        scene=getattr(first_four,f'fig{number}')()
        expected=json.loads((ROOT/'reference_scenes'/f'Figure{number}.json').read_text())
        require(json.loads(json.dumps(scene.dictionary()))==expected, f'Figure {number} scientific scene differs from retained source.')
        first_four.write_fodg(scene,output/'native'/f'Figure{number}.fodg')
        first_four.write_svg(scene,output/'svg'/f'Figure{number}.svg')
        write_json(output/'scenes'/f'Figure{number}.json',scene.dictionary())

    with (ROOT/'data/Figure5_country_counts.csv').open(newline='',encoding='utf-8') as handle:
        count_rows=list(csv.DictReader(handle))
    counts={row['country']:{s:int(row[s]) for s in fifth.STATES} for row in count_rows}
    require(sorted(counts)==fifth.PRIORITY and len(count_rows)==27,'Expected the retained 27-country roster.')
    require(all(sum(counts[r['country']].values())==int(r['denominator']) and int(r['unresolved_total'])==0 for r in count_rows), 'Country denominator or unresolved count differs.')
    rates,losses,sets,semantic,selections,boundaries,checks=fifth.compute(counts)
    scene=fifth.make_scene(losses,sets,selections)
    scene_doc={'width_inches':fifth.WIDTH,'height_inches':fifth.HEIGHT,'objects':scene}
    require(scene_doc==json.loads((ROOT/'reference_scenes/Figure5.json').read_text()),'Figure 5 scientific scene differs from retained source.')
    write_json(output/'scenes/Figure5.json',scene_doc)
    rate_rows=[{'definition':d,'country':c,'rate_exact':str(rates[d][c]),'rate_decimal6':fifth.decimal6(rates[d][c])}
               for d in ('D1','D2','D3','Q') for c in fifth.PRIORITY]
    for suffix,rows in [('rates',rate_rows),('semantic_loss',semantic),('selected_sets',selections)]:
        target=output/'derived_data'/f'Figure5_{suffix}.csv'
        fifth.write_csv(target,rows)
        require(target.read_bytes()==(ROOT/'data'/target.name).read_bytes(),f'Derived table differs: {target.name}')
    with tempfile.TemporaryDirectory(prefix='vector-figures-') as scratch:
        scratch=Path(scratch)
        profile=(scratch/'libreoffice-profile').as_uri()
        lo=[args.soffice,f'-env:UserInstallation={profile}','--headless']
        run(lo+['--convert-to','odg','--outdir',output/'native']+
            [output/'native'/f'Figure{i}.fodg' for i in range(1,5)],output/'logs/native_conversion.txt')
        run(lo+['--convert-to','pdf:draw_pdf_Export','--outdir',output/'pdf']+
            [output/'native'/f'Figure{i}.odg' for i in range(1,5)],output/'logs/vector_pdf_export.txt')
        temporary_five=scratch/'figure5'
        temporary_five.mkdir()
        os.environ['MPLCONFIGDIR']=str(scratch/'matplotlib-profile')
        fifth.draw_matplotlib(scene,temporary_five)
        fifth.draw_odg(scene,temporary_five)
        for extension,folder in [('svg','svg'),('pdf','pdf'),('odg','native')]:
            shutil.copyfile(temporary_five/f'Figure5.{extension}',output/folder/f'Figure5.{extension}')

    import fitz
    from PIL import Image
    sizes={}
    for number in range(1,6):
        path=output/'pdf'/f'Figure{number}.pdf'
        require(path.is_file(),f'Missing PDF: {path.name}')
        document=fitz.open(path)
        require(len(document)==1 and not document[0].get_images(), f'Figure {number} must remain a one-page vector PDF.')
        # Anonymous-safe figure exports carry scientific titles, without author or source paths.
        scientific_title=document.metadata.get('title','') or f'Figure {number}'
        document.set_metadata({'title':scientific_title,'author':'','subject':'','keywords':'',
                               'creator':'Vector figure export','producer':'Vector figure export',
                               'creationDate':'','modDate':'','trapped':''})
        document.del_xml_metadata()
        clean=path.with_suffix('.clean.pdf')
        document.save(clean,garbage=4,deflate=True)
        document.close()
        clean.replace(path)
        document=fitz.open(path)
        page=document[0]
        preview=page.get_pixmap(dpi=180,alpha=False)
        preview.save(output/'previews'/f'Figure{number}.png')
        pixmap=page.get_pixmap(dpi=args.dpi,alpha=False)
        png=output/f'png_{args.dpi}dpi'/f'Figure{number}.png'
        pixmap.save(png)
        sizes[f'Figure{number}']={'width_mm':page.rect.width/72*25.4,'height_mm':page.rect.height/72*25.4,
            'pixels':[pixmap.width,pixmap.height],'dpi':args.dpi,'source':'Vector PDF, freshly rasterised at requested resolution; no raster resampling.'}
        del pixmap,preview
        gc.collect()
        with Image.open(png) as bitmap:
            bitmap.save(output/f'tiff_{args.dpi}dpi'/f'Figure{number}.tif',compression='tiff_adobe_deflate',dpi=(args.dpi,args.dpi))
        document.close()
        gc.collect()
        run([args.pdftops,'-eps',path,output/'eps'/f'Figure{number}.eps'],output/'logs'/f'Figure{number}_eps.txt')
        print(f'Figure {number}: vector, native and {args.dpi} dpi exports complete.',flush=True)
    require(check_inputs()==input_hashes,'Retained figure input changed during build.')
    report={'all_checks_passed':True,'figure_count':5,'scientific_scenes_match_retained_sources':True,
        'figure5_exact_tables_byte_identical':True,'source_inputs_unchanged':True,'exports':sizes,
        'runtime':{'python':platform.python_version(),**{p:importlib.metadata.version(p) for p in ['matplotlib','PyMuPDF','Pillow']}},
        'scope':'Fresh rendering of retained figure data and scientific scenes. No acquisition, simulation rerun or new result.'}
    write_json(output/'BUILD_REPORT.json',report)
    print(json.dumps({'all_checks_passed':True,'output_dir':str(output),'figures':5}))


if __name__=='__main__':
    main()
