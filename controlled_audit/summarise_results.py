"""Summarise every fixed controlled result, including all null cases.

No scientific domain is generated or selected adaptively by this script.
Examples use the deterministic rule specified in the scientific protocol projection.
"""
from pathlib import Path
from collections import Counter, defaultdict
from fractions import Fraction
import csv
import hashlib
import json

ROOT = Path(__file__).resolve().parent
def load(p): return json.loads(p.read_text())
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')

def main():
    index = load(ROOT/'scenarios/index.json')
    run = load(ROOT/'engine/oa_results/AUDITOR_RUN.json')
    assert run['status']=='COMPLETE_ALL_CASES'
    records = {r['scenario_id']:r for r in run['cases']}
    stats = defaultdict(Counter)
    rows=[]
    examples=[]
    baseline={}
    results={}
    for item in index['scenarios']:
        sid=item['scenario_id']
        specpath=ROOT/'scenarios'/item['path']
        assert sha(specpath)==item['sha256']
        spec=load(specpath)
        rec=records[sid]
        path=ROOT/'engine/oa_results'/rec['output_file']
        assert sha(path)==rec['output_sha256']
        result=load(path)
        results[sid]=(spec,result,rec['output_file'])
        family=spec['provenance']['family']
        s=stats[family]; s['scenarios']+=1; s['worlds']+=result['domain']['feasible_assignments']
        casegap=False; caserect=False
        for qid,q in result['queries'].items():
            v=q['vector_product_ablation']; r=q['coordinate_rectangle_ablation']
            common=set(q['losses']); vector=set(v['losses']); rect=set(r['losses'])
            assert common <= vector <= rect
            pg=common != vector; rg=vector != rect
            casegap |= pg; caserect |= rg
            s['queries']+=1; s['strict_vector_gap_queries']+=pg; s['strict_additional_rectangle_gap_queries']+=rg
            s['same_all_three_spectra_queries']+=(common==vector==rect)
            s['zero_loss_only_queries']+=(q['losses']==['0'])
            s['nonzero_constant_loss_queries']+=(len(common)==1 and common!={'0'})
            s['variable_common_loss_queries']+=(len(common)>1)
            s['variable_selected_pair_queries']+=(q['common_selected_pair_count']>1)
            p=spec['provenance']
            row={'scenario_id':sid,'query_id':qid,'family':family,'category_pair':'|'.join(p.get('category_pair',[])),
                 'level':p.get('level','observed'),'block_id':p.get('block_id','ALL27'),
                 'active_units':'|'.join(p.get('active_units',[])), 'feasible_worlds':result['domain']['feasible_assignments'],
                 'candidate':q['candidate_definition'],'reference':q['reference_definition'],'rule':q['rule']['kind'],
                 'common_losses':'|'.join(q['losses']),'normalised_common_losses':'|'.join(q['normalised_losses']),
                 'vector_product_losses':'|'.join(v['losses']),'rectangle_losses':'|'.join(r['losses']),
                 'extra_vector_losses':'|'.join(v['extra_losses_relative_to_common']),
                 'extra_rectangle_losses_vs_vector':'|'.join(r['extra_losses_relative_to_vector_product']),
                 'strict_vector_gap':pg,'strict_additional_rectangle_gap':rg,
                 'common_selected_pair_count':q['common_selected_pair_count'],
                 'zero_loss_only':q['losses']==['0'],
                 'possible_fp':'|'.join(q['possible']['fp']),'guaranteed_fp':'|'.join(q['guaranteed']['fp']),
                 'possible_fn':'|'.join(q['possible']['fn']),'guaranteed_fn':'|'.join(q['guaranteed']['fn']),
                 'result_file':str(Path('engine/oa_results')/rec['output_file'])}
            rows.append(row)
            if pg: examples.append((sid,qid))
            if family=='observed_baseline':
                loss=q['losses'][0]; w=q['loss_witnesses'][loss]
                baseline[qid]={'loss':loss,'normalised_loss':q['normalised_losses'][0], 'candidate':w['candidate'],'reference':w['reference'],'fp':w['fp'],'fn':w['fn']}
        s['scenarios_with_vector_gap']+=casegap
        s['scenarios_with_additional_rectangle_gap']+=caserect
    rows.sort(key=lambda r:(r['scenario_id'],r['query_id']))
    out=ROOT
    with (out/'All_query_results.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    total=Counter()
    for v in stats.values():total.update(v)
    # Pre-fixed examples: first strict gap overall and first sparse strict gap.
    examples.sort()
    chosen=[]
    if examples:chosen.append(examples[0])
    sparse=[e for e in examples if e[0].startswith('sparse')]
    if sparse and sparse[0] not in chosen:chosen.append(sparse[0])
    selected=[]
    for sid,qid in chosen:
        spec,res,path=results[sid];q=res['queries'][qid]
        selected.append({'scenario_id':sid,'query_id':qid,'selection_reason':'Frozen lexicographic first strict-gap rule',
                         'provenance':spec['provenance'],'spec_path':next(i['path'] for i in index['scenarios'] if i['scenario_id']==sid),
                         'engine_result':str(Path('engine/oa_results')/path),'query':q})
    write(out/'Selected_example.json',selected)
    threshold_rows=[r for r in rows if r['rule']=='below']
    assert all(r['zero_loss_only'] for r in threshold_rows)
    assert all(r['common_losses']==r['vector_product_losses']==r['rectangle_losses']=='0' for r in threshold_rows)
    # Reconstruct the historical Malta-Cyprus arithmetic without new data.
    raw=load(ROOT/'inputs/OA_COUNTS_RECONSTRUCTED.json')
    byid={u['id']:u for u in raw['units']}
    rates={}
    for uid in ['MT','CY']:
        u=byid[uid];d2=sum(u['counts'][s] for s in ['diamond','gold','hybrid','green']);d3=d2+u['counts']['bronze']
        rates[uid]={'N':u['denominator'],'D2_numerator':d2,'D3_numerator':d3,'bronze':u['counts']['bronze'],
                    'D2':str(Fraction(d2,u['denominator'])),'D3':str(Fraction(d3,u['denominator']))}
    gap2=Fraction(rates['CY']['D2'])-Fraction(rates['MT']['D2']);gap3=Fraction(rates['CY']['D3'])-Fraction(rates['MT']['D3'])
    old_example={'evidence_class':'Retained OA result reconstructed, not a controlled empirical observation', 'countries':rates,
                 'CY_minus_MT_D2':str(gap2),'CY_minus_MT_D3':str(gap3),'D2_gap_percentage_points':float(100*gap2),'D3_gap_percentage_points':float(100*gap3)}
    write(out/'RETAINED_MALTA_CYPRUS_CHECK.json',old_example)
    summary={'status':'ALL_FROZEN_CASES_RETAINED','total':dict(total),'by_family':{k:dict(v) for k,v in stats.items()},
             'baseline':baseline,'first_strict_gap':list(examples[0]) if examples else None,
             'first_sparse_strict_gap':list(sparse[0]) if sparse else None,
             'strict_gap_cases': [{'scenario_id':r['scenario_id'],'query_id':r['query_id'],'common_losses':r['common_losses'],'vector_losses':r['vector_product_losses']} for r in rows if r['strict_vector_gap']],
             'threshold_null_queries':len(threshold_rows),
             'runtimes':{'primary_all_outputs_wall_seconds':run['elapsed_seconds'], 'primary_enumeration_seconds':sum(load(ROOT/'engine/oa_results'/rec['output_file'])['timings_seconds']['enumeration'] for rec in records.values()),
                         'independent_reference_wall_seconds':load(ROOT/'oracle/oa_results/INDEPENDENT_REFERENCE_RUN.json')['elapsed_seconds']},
             'interpretation':'Designed-grid counts only, not prevalence or probabilities. Comparator timings have different output/workflow scope and are not an efficiency benchmark.',
             'protocol_sha256':index['protocol_sha256'],'input_index_sha256':sha(ROOT/'scenarios/index.json')}
    write(out/'Results_summary.json',summary)
    print(json.dumps({k:v for k,v in summary.items() if k not in ['strict_gap_cases','baseline']},indent=2))
    for e in selected:
        q=e['query'];print(json.dumps({'example':e['scenario_id'],'query':e['query_id'],'masks':e['provenance']['mask_records'],'common_losses':q['losses'],'vector_losses':q['vector_product_ablation']['losses'],'rectangle_losses':q['coordinate_rectangle_ablation']['losses'],'possible':q['possible'],'guaranteed':q['guaranteed']},indent=2))

if __name__=='__main__':main()
