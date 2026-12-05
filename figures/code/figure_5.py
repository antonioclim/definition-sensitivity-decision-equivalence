"""Exact country-count calculations and vector scene for Figure 5.

All quantities precede drawing and use exact rational arithmetic. The source
scene preserves the retained selected-country identities and loss labels.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from fractions import Fraction
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_STORED, ZIP_DEFLATED
STATES = ('closed', 'bronze', 'green', 'hybrid', 'gold', 'diamond')
DEFINITIONS = {'D1': ('gold', 'diamond'), 'D2': ('gold', 'diamond', 'hybrid', 'green'), 'D3': ('gold', 'diamond', 'hybrid', 'green', 'bronze'), 'Q': ('gold', 'diamond', 'hybrid', 'bronze')}
IDS = {'D1': 'fully_oa_journal_status', 'D2': 'provider_detected_oa_excluding_bronze', 'D3': 'any_provider_detected_oa', 'Q': 'provider_classified_publisher_availability'}
PRIORITY = 'AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK'.split()
WIDTH, HEIGHT = (6.2, 7.05)
INK = '#20272c'
MUTED = '#525c65'
GRID = '#cdd5da'
BAR = '#536f86'
INSIDE = '#245f68'
OUTSIDE = '#9b4e14'

def decimal6(x):
    with localcontext() as ctx:
        ctx.prec = max(60, len(str(x.numerator)) + len(str(x.denominator)))
        value = Decimal(x.numerator) / Decimal(x.denominator)
        return str(value.quantize(Decimal('.000001'), rounding=ROUND_HALF_EVEN))

def write_csv(path, rows):
    with Path(path).open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def compute(counts):
    checks = {}
    n = len(counts)
    rates = {d: {c: Fraction(sum((counts[c][s] for s in states)), sum(counts[c].values())) for c in PRIORITY} for d, states in DEFINITIONS.items()}
    losses = {}
    semantic = []
    for d in ('D1', 'D2', 'D3'):
        fp_states = set(DEFINITIONS[d]) - set(DEFINITIONS['Q'])
        fn_states = set(DEFINITIONS['Q']) - set(DEFINITIONS[d])
        fp = sum((Fraction(sum((counts[c][s] for s in fp_states)), sum(counts[c].values())) for c in PRIORITY), Fraction()) / n
        fn = sum((Fraction(sum((counts[c][s] for s in fn_states)), sum(counts[c].values())) for c in PRIORITY), Fraction()) / n
        losses[d] = fp + fn
        semantic.append({'definition': d, 'false_inclusion_states': ';'.join(sorted(fp_states)), 'false_exclusion_states': ';'.join(sorted(fn_states)), 'false_inclusion_exact': str(fp), 'false_exclusion_exact': str(fn), 'semantic_loss_exact': str(losses[d]), 'semantic_loss_decimal6': decimal6(losses[d])})
    sets, selection_rows, boundaries = ({}, [], {})
    for rule in ('lowest_3', 'highest_3', 'below_one_quarter'):
        sets[rule] = {}
        for d in ('Q', 'D1', 'D2', 'D3'):
            if rule == 'below_one_quarter':
                selected = sorted((c for c in PRIORITY if rates[d][c] < Fraction(1, 4)))
            else:
                sign = 1 if rule == 'lowest_3' else -1
                ranked = sorted(PRIORITY, key=lambda c: (sign * rates[d][c], PRIORITY.index(c)))
                selected = sorted(ranked[:3])
                boundaries[f'{rule}/{d}'] = {'third': ranked[2], 'fourth': ranked[3], 'boundary_gap_exact': str(abs(rates[d][ranked[2]] - rates[d][ranked[3]]))}
                if not rates[d][ranked[2]] != rates[d][ranked[3]]:
                    raise ValueError((rule, d))
            sets[rule][d] = selected
        q = set(sets[rule]['Q'])
        for d in ('Q', 'D1', 'D2', 'D3'):
            selected = set(sets[rule][d])
            fp, fn = (sorted(selected - q), sorted(q - selected))
            count = len(fp) + len(fn)
            loss = Fraction(count, n)
            selection_rows.append({'rule': rule, 'definition': d, 'selected_countries_alphabetical': ';'.join(sets[rule][d]), 'also_selected_under_Q': ';'.join(sorted(selected & q)), 'selected_outside_Q': ';'.join(fp), 'missed_Q_selected': ';'.join(fn), 'false_selection_count': len(fp), 'missed_reference_count': len(fn), 'loss_count': count, 'denominator': n, 'loss_fraction_over_27': f'{count}/{n}', 'loss_exact_reduced': str(loss), 'loss_decimal6': decimal6(loss)})
    if not all((sets['below_one_quarter'][d] == [] for d in DEFINITIONS)):
        raise ValueError('Figure source invariant failed')
    if not set(sets['lowest_3']['D2']) - set(sets['lowest_3']['D3']) == {'MT'}:
        raise ValueError('Figure source invariant failed')
    if not set(sets['lowest_3']['D3']) - set(sets['lowest_3']['D2']) == {'CY'}:
        raise ValueError('Figure source invariant failed')
    if not set(sets['highest_3']['D2']) - set(sets['highest_3']['D3']) == {'HU'}:
        raise ValueError('Figure source invariant failed')
    if not set(sets['highest_3']['D3']) - set(sets['highest_3']['D2']) == {'BG'}:
        raise ValueError('Figure source invariant failed')
    checks['rank_boundaries_strict_for_all_eight_rank_lists'] = True
    checks['below_one_quarter_all_four_sets_empty'] = True
    checks['Malta_Cyprus_difference_percentage_points'] = {'D2_CY_minus_MT_exact': str(100 * (rates['D2']['CY'] - rates['D2']['MT'])), 'D3_CY_minus_MT_exact': str(100 * (rates['D3']['CY'] - rates['D3']['MT']))}
    return (rates, losses, sets, semantic, selection_rows, boundaries, checks)

def make_scene(losses, sets, selection_rows):
    scene = []

    def rect(x, y, w, h, fill, stroke=None, lw=0.8):
        scene.append(dict(kind='rect', x=x, y=y, w=w, h=h, fill=fill, stroke=stroke, lw=lw))

    def line(x1, y1, x2, y2, colour=GRID, lw=0.8):
        scene.append(dict(kind='line', x1=x1, y1=y1, x2=x2, y2=y2, colour=colour, lw=lw))

    def text(x, y, value, size=10, colour=INK, weight='normal', align='left', width=None, italic=False):
        scene.append(dict(kind='text', x=x, y=y, value=value, size=size, colour=colour, weight=weight, align=align, width=width, italic=italic))
    text(0.22, 0.2, 'a   Semantic mismatch', size=11.5, weight='bold', width=5.8)
    text(0.6, 0.46, 'Equal-country loss against Q', size=10, colour=MUTED, width=5.3)
    bar_x, bar_scale = (1.03, 3.78 / 0.3)
    for tick in (0, 0.1, 0.2, 0.3):
        tx = bar_x + tick * bar_scale
        line(tx, 0.66, tx, 1.66, GRID, 0.5)
        text(tx, 1.83, f'{tick:.1f}', size=9.5, colour=MUTED, align='center', width=0.45)
    for d, y in zip(('D1', 'D2', 'D3'), (0.79, 1.15, 1.51)):
        text(0.6, y, d, size=10.5, weight='bold', width=0.4)
        rect(bar_x, y - 0.105, float(losses[d]) * bar_scale, 0.21, BAR)
        text(5.88, y, decimal6(losses[d]), size=10.5, align='right', width=0.93)
    line(bar_x, 1.66, bar_x + 3.78, 1.66, MUTED, 0.7)
    lookup = {(r['rule'], r['definition']): r for r in selection_rows}
    for rule, panel, title, top, callout in (('lowest_3', 'b', 'Lowest-three rule', 2.12, 'D2 → D3: MT → CY; same loss of 4/27'), ('highest_3', 'c', 'Highest-three rule', 4.38, 'D2 → D3: HU → BG; same loss of 4/27')):
        text(0.22, top, f'{panel}   {title}', size=11.5, weight='bold', width=5.8)
        text(1.03, top + 0.29, 'Selected countries', size=10, colour=MUTED, width=2.2)
        text(5.88, top + 0.29, 'Normalised loss', size=10, colour=MUTED, align='right', width=1.8)
        q = set(sets[rule]['Q'])
        for d, y in zip(('Q', 'D1', 'D2', 'D3'), (top + 0.62, top + 0.97, top + 1.32, top + 1.67)):
            text(0.6, y, d, size=10.5, weight='bold', width=0.4)
            for idx, country in enumerate(sets[rule][d]):
                x = 1.03 + idx * 0.64
                filled = country in q
                rect(x, y - 0.13, 0.52, 0.26, INSIDE if filled else '#ffffff', INSIDE if filled else OUTSIDE, 1.0)
                text(x + 0.26, y, country, size=10.2, colour='#ffffff' if filled else OUTSIDE, weight='bold', align='center', width=0.51)
            row = lookup[rule, d]
            label = '0 (reference)' if d == 'Q' else f"{row['loss_fraction_over_27']}  ({row['loss_decimal6']})"
            text(5.88, y, label, size=10.1, align='right', width=2.4)
            if d == 'Q':
                line(0.59, y + 0.19, 5.88, y + 0.19, GRID, 0.7)
        text(1.03, top + 2.01, callout, size=10.3, weight='bold', width=4.9)
    rect(0.6, 6.69, 0.16, 0.16, INSIDE, INSIDE, 0.8)
    text(0.84, 6.77, 'Also selected under Q', size=9.6, width=2.36)
    rect(3.2, 6.69, 0.16, 0.16, '#ffffff', OUTSIDE, 1.0)
    text(3.44, 6.77, 'Outside Q-selected set', size=9.6, width=2.5)
    text(0.6, 6.98, 'Country codes within each set are alphabetical.', size=9.2, colour=MUTED, width=5.4)
    return scene

def draw_matplotlib(scene, out_dir):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    matplotlib.rcParams.update({'font.family': 'DejaVu Sans', 'svg.fonttype': 'none', 'pdf.fonttype': 42, 'ps.fonttype': 42, 'axes.unicode_minus': False, 'svg.hashsalt': 'TASM_Figures_1.1.0'})
    fig = plt.figure(figsize=(WIDTH, HEIGHT), facecolor='white')
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, WIDTH)
    ax.set_ylim(HEIGHT, 0)
    ax.axis('off')
    for ob in scene:
        if ob['kind'] == 'rect':
            ax.add_patch(Rectangle((ob['x'], ob['y']), ob['w'], ob['h'], facecolor=ob['fill'], edgecolor=ob['stroke'] or 'none', linewidth=ob['lw']))
        elif ob['kind'] == 'line':
            ax.plot([ob['x1'], ob['x2']], [ob['y1'], ob['y2']], color=ob['colour'], linewidth=ob['lw'], solid_capstyle='butt')
        else:
            ax.text(ob['x'], ob['y'], ob['value'], fontsize=ob['size'], fontweight=ob['weight'], color=ob['colour'], ha=ob['align'], va='center', fontstyle='italic' if ob['italic'] else 'normal')
    metadata = {'Title': 'Open access semantic mismatch, selected identities and action disagreement', 'Creator': 'Deterministic vector figure export'}
    fig.savefig(out_dir / 'Figure5.svg', format='svg', metadata={**metadata, 'Date': None})
    fig.savefig(out_dir / 'Figure5.pdf', format='pdf', metadata={**metadata, 'CreationDate': None, 'ModDate': None})
    plt.close(fig)

def draw_odg(scene, out_dir):
    ns = {'office': 'urn:oasis:names:tc:opendocument:xmlns:office:1.0', 'style': 'urn:oasis:names:tc:opendocument:xmlns:style:1.0', 'text': 'urn:oasis:names:tc:opendocument:xmlns:text:1.0', 'draw': 'urn:oasis:names:tc:opendocument:xmlns:drawing:1.0', 'fo': 'urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0', 'svg': 'urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0', 'manifest': 'urn:oasis:names:tc:opendocument:xmlns:manifest:1.0', 'dc': 'http://purl.org/dc/elements/1.1/'}
    for prefix, url in ns.items():
        ET.register_namespace(prefix, url)

    def tag(name):
        p, n = name.split(':')
        return f'{{{ns[p]}}}{n}'

    def node(parent, name, attrs=None):
        return ET.SubElement(parent, tag(name), {tag(k): str(v) for k, v in (attrs or {}).items()})

    def xml(root):
        return ET.tostring(root, encoding='utf-8', xml_declaration=True)
    content = ET.Element(tag('office:document-content'), {tag('office:version'): '1.3'})
    auto = node(content, 'office:automatic-styles')
    body = node(content, 'office:body')
    drawing = node(body, 'office:drawing')
    page_style = node(auto, 'style:style', {'style:name': 'DP1', 'style:family': 'drawing-page'})
    node(page_style, 'style:drawing-page-properties', {'draw:fill': 'none'})
    page = node(drawing, 'draw:page', {'draw:name': 'Figure 5', 'draw:master-page-name': 'FigureMaster', 'draw:style-name': 'DP1'})
    for i, ob in enumerate(scene):
        s = f'g{i}'
        style = node(auto, 'style:style', {'style:name': s, 'style:family': 'graphic'})
        attrs = {'fo:padding-top': '0in', 'fo:padding-bottom': '0in', 'fo:padding-left': '0in', 'fo:padding-right': '0in', 'draw:textarea-vertical-align': 'middle'}
        if ob['kind'] == 'rect':
            attrs.update({'draw:fill': 'solid', 'draw:fill-color': ob['fill'], 'draw:stroke': 'solid' if ob['stroke'] else 'none', 'svg:stroke-color': ob['stroke'] or ob['fill'], 'svg:stroke-width': f"{ob['lw'] / 72:.6f}in"})
            node(style, 'style:graphic-properties', attrs)
            node(page, 'draw:rect', {'draw:name': f'Rectangle {i}', 'draw:style-name': s, 'svg:x': f"{ob['x']}in", 'svg:y': f"{ob['y']}in", 'svg:width': f"{ob['w']}in", 'svg:height': f"{ob['h']}in"})
        elif ob['kind'] == 'line':
            attrs.update({'draw:fill': 'none', 'draw:stroke': 'solid', 'svg:stroke-color': ob['colour'], 'svg:stroke-width': f"{ob['lw'] / 72:.6f}in"})
            node(style, 'style:graphic-properties', attrs)
            node(page, 'draw:line', {'draw:name': f'Line {i}', 'draw:style-name': s, 'svg:x1': f"{ob['x1']}in", 'svg:y1': f"{ob['y1']}in", 'svg:x2': f"{ob['x2']}in", 'svg:y2': f"{ob['y2']}in"})
        else:
            attrs.update({'draw:fill': 'none', 'draw:stroke': 'none', 'draw:auto-grow-height': 'false', 'draw:auto-grow-width': 'false'})
            node(style, 'style:graphic-properties', attrs)
            pstyle = node(auto, 'style:style', {'style:name': f'p{i}', 'style:family': 'paragraph'})
            node(pstyle, 'style:paragraph-properties', {'fo:text-align': ob['align'], 'fo:margin-top': '0in', 'fo:margin-bottom': '0in', 'fo:line-height': '100%'})
            node(pstyle, 'style:text-properties', {'fo:font-family': 'DejaVu Sans', 'fo:font-size': f"{ob['size']}pt", 'fo:color': ob['colour'], 'fo:font-weight': ob['weight'], 'fo:font-style': 'italic' if ob['italic'] else 'normal'})
            w = ob['width'] or WIDTH - ob['x'] - 0.1
            x = ob['x'] - (w if ob['align'] == 'right' else w / 2 if ob['align'] == 'center' else 0)
            h = max(0.24, ob['size'] / 72 * 1.6)
            frame = node(page, 'draw:frame', {'draw:name': f"Text {i}: {ob['value']}", 'draw:style-name': s, 'svg:x': f'{x}in', 'svg:y': f"{ob['y'] - h / 2}in", 'svg:width': f'{w}in', 'svg:height': f'{h}in'})
            box = node(frame, 'draw:text-box')
            paragraph = node(box, 'text:p', {'text:style-name': f'p{i}'})
            paragraph.text = ob['value']
    styles = ET.Element(tag('office:document-styles'), {tag('office:version'): '1.3'})
    node(styles, 'office:styles')
    automatic = node(styles, 'office:automatic-styles')
    page_layout = node(automatic, 'style:page-layout', {'style:name': 'PM1'})
    node(page_layout, 'style:page-layout-properties', {'fo:page-width': f'{WIDTH * 2.54}cm', 'fo:page-height': f'{HEIGHT * 2.54}cm', 'fo:margin-top': '0in', 'fo:margin-bottom': '0in', 'fo:margin-left': '0in', 'fo:margin-right': '0in', 'style:print-orientation': 'portrait'})
    master_style = node(automatic, 'style:style', {'style:name': 'DP0', 'style:family': 'drawing-page'})
    node(master_style, 'style:drawing-page-properties', {'draw:fill': 'none'})
    master = node(styles, 'office:master-styles')
    node(master, 'style:master-page', {'style:name': 'FigureMaster', 'style:page-layout-name': 'PM1', 'draw:style-name': 'DP0'})
    meta = ET.Element(tag('office:document-meta'), {tag('office:version'): '1.3'})
    inner = node(meta, 'office:meta')
    node(inner, 'dc:title').text = 'Open access semantic mismatch, selected identities and action disagreement'
    manifest = ET.Element(tag('manifest:manifest'), {tag('manifest:version'): '1.3'})
    node(manifest, 'manifest:file-entry', {'manifest:full-path': '/', 'manifest:media-type': 'application/vnd.oasis.opendocument.graphics'})
    for name in ('content.xml', 'styles.xml', 'meta.xml'):
        node(manifest, 'manifest:file-entry', {'manifest:full-path': name, 'manifest:media-type': 'text/xml'})
    with ZipFile(out_dir / 'Figure5.odg', 'w') as archive:
        archive.writestr('mimetype', 'application/vnd.oasis.opendocument.graphics', compress_type=ZIP_STORED)
        for name, element in [('content.xml', content), ('styles.xml', styles), ('meta.xml', meta), ('META-INF/manifest.xml', manifest)]:
            archive.writestr(name, xml(element), compress_type=ZIP_DEFLATED)
