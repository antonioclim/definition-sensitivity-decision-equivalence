#!/usr/bin/env python3
"""Reconstruct retained OpenAlex diagnostics offline using exact arithmetic.

This driver starts from the 27 retained provider responses. It uses the retained
independent arithmetic implementation, not a third independent implementation.
It performs no network request and does not execute Monte Carlo or controlled
production-planning data. Stored original record hashes retain their original
scope; the current package manifest identifies this review projection.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'code'))
import exact_arithmetic as arithmetic
from reporting import make_tables
from verify_package import verify

def load(relative):
    return json.loads((ROOT / relative).read_bytes())

def require(condition, message):
    if not condition:
        raise ValueError(message)

def run():
    inventory = verify(ROOT)
    acquisition = load('openalex/acquisition.json')
    original_input = load('openalex/input.json')
    protocol = load('protocol/empirical_design.json')
    point = load('openalex/point_results.json')
    secondary = load('openalex/secondary_results.json')
    coverage = load('openalex/coverage.json')
    retained_reporting = load('openalex/reporting_tables.json')
    entries = acquisition['entries']
    require([e['unit_id'] for e in entries] == original_input['priority'], 'Acquisition roster/order differs')
    rebuilt = copy.deepcopy(original_input)
    rebuilt['units'] = []
    rebuilt_coverage = []
    for entry in entries:
        unit = entry['unit_id']
        require(entry['file'] == 'raw/' + unit + '.json', 'Unexpected provider-file mapping')
        raw = (ROOT / 'openalex' / entry['file']).read_bytes()
        require(len(raw) == entry['bytes'] and hashlib.sha256(raw).hexdigest() == entry['sha256'], 'Provider-response identity mismatch')
        parsed = arithmetic.parse_oa_raw_response(raw, original_input['states'])
        rebuilt['units'].append({'id': unit,
            'state_totals': {s: str(v) for s, v in parsed['counts'].items()},
            'known_denominator': str(parsed['D']), 'unresolved_total': str(parsed['M']),
            'unresolved_status': 'known_nonnegative_total'})
        rebuilt_coverage.append({'unit_id': unit, 'country_name': entry['country_name'],
            'N': parsed['N'], 'M': parsed['M'], 'D': parsed['D'],
            'counts': {**parsed['counts'], 'unknown': parsed['M']},
            'returned_bucket_count': parsed['returned_bucket_count'],
            'missing_OA_share': str(parsed['unknown_share'])})
    raw_check = arithmetic.Comparison()
    raw_check.equal('raw_counts_to_input', original_input['units'], rebuilt['units'])
    raw_check.equal('raw_counts_to_coverage', coverage['countries'], rebuilt_coverage)
    point_check = arithmetic.verify_point(rebuilt, point, protocol)
    secondary_check, subsets = arithmetic.verify_secondary(rebuilt, secondary)
    computed_point = arithmetic.stringify(arithmetic.point_expected(rebuilt, protocol))
    computed_reporting = make_tables(rebuilt, computed_point, secondary, {'countries': rebuilt_coverage})
    retained_tables = {k:v for k,v in retained_reporting.items() if k not in ('input_sha256','point_sha256','secondary_sha256')}
    reporting_check = arithmetic.Comparison()
    reporting_check.equal('reporting', retained_tables, computed_reporting)
    checks = {'raw_and_coverage': raw_check, 'point': point_check,
              'secondary': secondary_check, 'reporting': reporting_check}
    failures = {name: check.failures for name, check in checks.items() if check.failures}
    require(not failures, json.dumps(failures))
    # Exact selected-unit exchange and added-category attribution.
    labels = retained_reporting['definition_labels']
    ids = {label: identifier for identifier, label in labels.items()}
    counts = {row['id']: row for row in rebuilt['units']}
    example = {}
    for unit in ('MT', 'CY'):
        denominator = arithmetic.rational(counts[unit]['known_denominator'])
        example[unit] = {'before': computed_point['rates'][ids['D2']][unit],
                         'after': computed_point['rates'][ids['D3']][unit],
                         'added_bronze_share': str(arithmetic.rational(counts[unit]['state_totals']['bronze']) / denominator)}
    report = {'status':'PASS_OFFLINE_EXACT_RECONSTRUCTION',
        'runtime':{'python':sys.version.split()[0], 'implementation':sys.implementation.name},
        'input_response_count':len(entries),
        'comparisons':{name:check.checks for name,check in checks.items()},
        'maximum_exact_numeric_residual':str(max(c.maximum_exact_numeric_residual for c in checks.values())),
        'secondary_subsets_examined':subsets,
        'Malta_Cyprus':example,
        'lowest_three':computed_point['rules']['lowest_3']['selected_sets'],
        'source_integrity':inventory,
        'new_Monte_Carlo_replications':0,'controlled_microdata_executed':False,'network_requests':0,
        'scope':'New offline execution of the retained independent exact-arithmetic implementation with a review driver. All represented raw counts, point results, secondary envelopes and reporting-table values are checked. The three historical table-source hashes identify original files and are not rewritten as hashes of this derivative.',
        'limitations':['Earlier results were known; no blinding or independent human review is claimed.',
                      'Rectangular envelopes do not establish joint feasibility across definitions.',
                      'This is not the earlier six-output legacy replay and does not reproduce the full Monte Carlo grid or controlled production-planning reconstruction.']}
    return report

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    try:
        if args.output:
            target = args.output.resolve()
            require(not target.exists() and not target.is_relative_to(ROOT), 'Output must be new and outside the package')
        report = run()
        if args.output:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
        print(json.dumps(report, indent=2))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({'status':'FAIL_OFFLINE_EXACT_RECONSTRUCTION','reason':str(error)}))
        return 1
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
