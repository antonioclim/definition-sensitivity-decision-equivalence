#!/usr/bin/env python3
"""Check retained data, figure marks and native/vector export structure.

This verifier does not import the plotting code. Rank selections use integer
cross-multiplication. Use --exports for a freshly rebuilt output directory;
without it the packaged native, SVG and 1200 dpi PNG files are checked.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from fractions import Fraction
from functools import cmp_to_key
import hashlib
import json
import math
from pathlib import Path
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
SVG='http://www.w3.org/2000/svg'
ODF_DRAW='urn:oasis:names:tc:opendocument:xmlns:drawing:1.0'
ODF_TEXT='urn:oasis:names:tc:opendocument:xmlns:text:1.0'
STATES=('closed','bronze','green','hybrid','gold','diamond')
POSITIVE={'D1':{'gold','diamond'},'D2':{'gold','diamond','hybrid','green'},
          'D3':{'gold','diamond','hybrid','green','bronze'},'Q':{'gold','diamond','hybrid','bronze'}}
PRIORITY='AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK'.split()


def require(condition,message):
    if not condition:
        raise ValueError(message)


def csv_rows(name):
    with (ROOT/'data'/name).open(newline='',encoding='utf-8') as file:
        return list(csv.DictReader(file))


def fixed6(x):
    with localcontext() as context:
        context.prec=max(60,len(str(x.numerator))+len(str(x.denominator)))
        return str((Decimal(x.numerator)/Decimal(x.denominator)).quantize(Decimal('.000001'),rounding=ROUND_HALF_EVEN))


def verify_data():
    expected=json.loads((ROOT/'SOURCE_DATA_SHA256.json').read_text())
    require(len(expected)==10,'Expected ten retained figure input/derived CSV files.')
    for relative,digest in expected.items():
        path=ROOT/relative
        require(path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==digest,f'Retained data changed or missing: {relative}')
    event_rows=csv_rows('Figure_2_ablation_event_frequencies.csv')
    require(len(event_rows)==7,'Expected seven overlapping deterministic event fractions.')
    for row in event_rows:
        exact=Fraction(int(row['events']),int(row['cases']))
        recorded=Fraction(row['fraction'])
        require(abs(exact-recorded)<=Fraction(1,10**10),'Rounded event fraction does not reconcile with integer numerator and denominator.')
    require(sorted(Counter(int(r['cases']) for r in event_rows).items())==[(1728,3),(8640,4)],'Deterministic event denominator scopes changed.')
    traced=0
    for number in range(1,5):
        scene=json.loads((ROOT/'reference_scenes'/f'Figure{number}.json').read_text())
        objects={o['id']:o for o in scene['objects']}
        require(len(objects)==scene['object_count']==len(scene['objects']),'Duplicate object identity in retained scene.')
        for value in scene['value_trace']:
            source=value['source']; row=csv_rows(source['source_file'])[source['row_index_zero_based']]
            exact=Fraction(row[source['field']])
            require(exact==Fraction(value['source_exact']),'Trace value differs from retained CSV.')
            obj=objects[value['object_id']]; transform=value['geometry_transform']; prop=transform['property']
            if prop in ('width','height'):
                correct=float(exact)*transform['axis_span_mm']/float(Fraction(transform['axis_maximum']))
                require(math.isclose(obj[prop],correct,rel_tol=0,abs_tol=1e-10),'Data mark length differs from its scale mapping.')
            elif prop=='centre_x':
                correct=transform['axis_origin_mm']+float(exact)*transform['axis_span_mm']/float(Fraction(transform['axis_maximum']))
                require(math.isclose(obj['x']+obj['width']/2,correct,rel_tol=0,abs_tol=1e-10),'Data mark location differs from its scale mapping.')
            elif prop=='text':
                require(obj['text']==f'MAE {float(exact):.3f}','Displayed MAE does not match three-decimal rounding.')
            else:
                raise ValueError(f'Unsupported trace transformation: {prop}')
            traced+=1
    require(traced==31,'Expected 31 source-linked values in Figures 2–4.')

    rows=csv_rows('Figure5_country_counts.csv')
    require(len(rows)==27 and sorted(r['country'] for r in rows)==PRIORITY,'Retained country roster changed.')
    counts={r['country']:{s:int(r[s]) for s in STATES} for r in rows}
    denominator={c:sum(row.values()) for c,row in counts.items()}
    require(all(v>=0 for r in counts.values() for v in r.values()),'Negative state count.')
    require(all(int(r['denominator'])==denominator[r['country']]>0 and int(r['unresolved_total'])==0 for r in rows),'Country denominator or unresolved count changed.')
    numerator={d:{c:sum(counts[c][s] for s in positive) for c in PRIORITY} for d,positive in POSITIVE.items()}
    selections={}; boundary_checks=0
    for definition in POSITIVE:
        for direction in ('lowest_3','highest_3'):
            sign=1 if direction=='lowest_3' else -1
            def compare(c1,c2):
                difference=sign*(numerator[definition][c1]*denominator[c2]-numerator[definition][c2]*denominator[c1])
                return (difference>0)-(difference<0) or (c1>c2)-(c1<c2)
            order=sorted(PRIORITY,key=cmp_to_key(compare))
            selections[direction,definition]=set(order[:3])
            require(numerator[definition][order[2]]*denominator[order[3]]!=numerator[definition][order[3]]*denominator[order[2]],'Rank selection boundary is tied.')
            boundary_checks+=1
        selections['below_one_quarter',definition]={c for c in PRIORITY if 4*numerator[definition][c]<denominator[c]}
    rate_rows=csv_rows('Figure5_rates.csv')
    require(len(rate_rows)==108 and len({(r['definition'],r['country']) for r in rate_rows})==108,'Expected 108 distinct retained rates.')
    for row in rate_rows:
        exact=Fraction(numerator[row['definition']][row['country']],denominator[row['country']])
        require(Fraction(row['rate_exact'])==exact and row['rate_decimal6']==fixed6(exact),'Rate or decimal display differs.')
    semantic_rows=csv_rows('Figure5_semantic_loss.csv')
    require(len(semantic_rows)==3,'Expected three semantic comparisons.')
    for row in semantic_rows:
        definition=row['definition']
        fp=POSITIVE[definition]-POSITIVE['Q']; fn=POSITIVE['Q']-POSITIVE[definition]
        a=sum((Fraction(sum(counts[c][s] for s in fp),denominator[c]) for c in PRIORITY),Fraction())/27
        b=sum((Fraction(sum(counts[c][s] for s in fn),denominator[c]) for c in PRIORITY),Fraction())/27
        require(a==Fraction(row['false_inclusion_exact']) and b==Fraction(row['false_exclusion_exact']) and a+b==Fraction(row['semantic_loss_exact']),'Semantic loss decomposition differs.')
        require(row['semantic_loss_decimal6']==fixed6(a+b),'Semantic display rounding differs.')
    selected_rows=csv_rows('Figure5_selected_sets.csv')
    require(len(selected_rows)==12 and len({(r['rule'],r['definition']) for r in selected_rows})==12,'Expected twelve rule/definition pairs.')
    for row in selected_rows:
        selected=selections[row['rule'],row['definition']]; reference=selections[row['rule'],'Q']
        split=lambda name:set(filter(None,row[name].split(';')))
        require(split('selected_countries_alphabetical')==selected and split('also_selected_under_Q')==selected&reference and split('selected_outside_Q')==selected-reference and split('missed_Q_selected')==reference-selected,'Selected identities or reference membership differs.')
        require(row['selected_countries_alphabetical']==';'.join(sorted(selected)),'Country labels are not in the retained alphabetical order.')
        loss=len(selected^reference)
        require(int(row['false_selection_count'])==len(selected-reference) and int(row['missed_reference_count'])==len(reference-selected),'False selection or missed reference count differs.')
        require(int(row['loss_count'])==loss and int(row['denominator'])==27 and row['loss_fraction_over_27']==f'{loss}/27' and Fraction(row['loss_exact_reduced'])==Fraction(loss,27) and row['loss_decimal6']==fixed6(Fraction(loss,27)),'Action loss scale or display differs.')
    require(all(not selections['below_one_quarter',d] for d in POSITIVE),'Threshold null result changed.')
    require(selections['lowest_3','D2']-selections['lowest_3','D3']=={'MT'} and selections['lowest_3','D3']-selections['lowest_3','D2']=={'CY'},'Malta–Cyprus substitution differs.')
    require(selections['highest_3','D2']-selections['highest_3','D3']=={'HU'} and selections['highest_3','D3']-selections['highest_3','D2']=={'BG'},'Hungary–Bulgaria substitution differs.')
    return {'retained_csv_hashes':len(expected),'event_fractions_reconciled':7,'source_linked_mark_values':traced,'country_rows':27,'exact_rate_checks':108,'semantic_comparisons':3,'selected_set_and_loss_checks':12,'strict_rank_boundaries':boundary_checks,'all_threshold_sets_empty':True,'identity_substitutions_preserved':True}


def verify_exports(base,dpi):
    from PIL import Image
    import fitz
    results={}
    for number in range(1,6):
        svg=ET.parse(base/'svg'/f'Figure{number}.svg').getroot()
        require(not svg.findall(f'.//{{{SVG}}}image'),'Embedded raster image in editable SVG.')
        svg_text=[''.join(e.itertext()) for e in svg.iter(f'{{{SVG}}}text')]
        scene=json.loads((ROOT/'reference_scenes'/f'Figure{number}.json').read_text())
        if number<5:
            expected_text=[o['text'] for o in scene['objects'] if o['type']=='text']
            width_mm,height_mm=scene['width_mm'],scene['height_mm']
        else:
            expected_text=[o['value'] for o in scene['objects'] if o['kind']=='text']
            width_mm,height_mm=scene['width_inches']*25.4,scene['height_inches']*25.4
        require(Counter(svg_text)==Counter(expected_text),f'Figure {number} SVG text differs from retained scene.')
        with ZipFile(base/'native'/f'Figure{number}.odg') as archive:
            require(archive.read('mimetype')==b'application/vnd.oasis.opendocument.graphics','Native source has the wrong document type.')
            xml=ET.fromstring(archive.read('content.xml'))
            counts=Counter(e.tag.split('}')[-1] for e in xml.iter())
            require(not xml.findall(f'.//{{{ODF_DRAW}}}image') and not xml.findall(f'.//{{{ODF_DRAW}}}object') and not xml.findall(f'.//{{{ODF_DRAW}}}object-ole'),'Native drawing contains raster or embedded object content.')
            text=[''.join(e.itertext()).strip() for frame in xml.iter(f'{{{ODF_DRAW}}}frame')
                  for e in frame.iter(f'{{{ODF_TEXT}}}p')]
            require(Counter(text)==Counter(expected_text),f'Figure {number} native drawing text differs.')
            require(counts['frame']==len(expected_text),'Native text boxes must remain separately editable.')
        with Image.open(base/f'png_{dpi}dpi'/f'Figure{number}.png') as image:
            require(all(abs(value-dpi)<.02 for value in image.info.get('dpi',())) and len(image.info.get('dpi',()))==2,'PNG resolution metadata missing or different.')
            # PDF page geometry may be rounded to hundredths of a point by native exporters.
            require(abs(image.width-width_mm/25.4*dpi)<2 and abs(image.height-height_mm/25.4*dpi)<2,'PNG pixel dimensions do not match page dimensions and stated dpi.')
            pixels=[image.width,image.height]
            info_keys=list(image.info)
        record={'svg_text_nodes':len(svg_text),'native_text_boxes':counts['frame'],'native_rectangles':counts['rect'],'native_lines':counts['line'],'native_groups':counts['g'],'native_raster_objects':0,'png_pixels':pixels,'png_dpi':dpi,'png_metadata_keys':info_keys,'page_mm':[width_mm,height_mm]}
        pdf_path=base/'pdf'/f'Figure{number}.pdf'
        if pdf_path.exists():
            document=fitz.open(pdf_path)
            require(len(document)==1 and not document[0].get_images(),'PDF is not a single vector page.')
            require(abs(document[0].rect.width/72*25.4-width_mm)<.03 and abs(document[0].rect.height/72*25.4-height_mm)<.03,'PDF page dimensions differ.')
            fonts=document[0].get_fonts(full=True)
            require(bool(fonts),'PDF has no text fonts.')
            embedded=[]
            for font in fonts:
                content=document.extract_font(font[0])[3]
                require(bool(content),'A PDF font is not embedded.')
                embedded.append(font[3])
            record.update({'pdf_vector_pages':1,'pdf_raster_images':0,'pdf_embedded_fonts':embedded})
            document.close()
        results[f'Figure{number}']=record
    return results


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exports',type=Path,default=ROOT)
    parser.add_argument('--dpi',type=int,default=1200)
    args=parser.parse_args()
    report={'all_checks_passed':True,'data':verify_data(),'figures':verify_exports(args.exports,args.dpi),
            'scope':'Retained numeric data, source-linked scene geometry and native/vector/raster export structure; no new scientific observations or simulation run.'}
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
