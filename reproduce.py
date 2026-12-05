#!/usr/bin/env python3
"""Explicit local scientific workflows; no acquisition, upload or implicit full run."""
from pathlib import Path
import argparse, hashlib, json, shutil, subprocess, sys, time
sys.dont_write_bytecode=True
from verify_package import verify, verify_archive
ROOT=Path(__file__).resolve().parent

def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('operation',choices=['verify','protocol','stored-simulation','oa','selection','controlled-selected','controlled-all','fat-checks','fat-run'])
    p.add_argument('--work-dir',type=Path)
    p.add_argument('--csv',type=Path,help='Only fat-run: authorised exact canonical CSV; never copied into this payload.')
    p.add_argument('--node',default='node')
    p.add_argument('--allow-git-metadata',action='store_true')
    a=p.parse_args()
    if a.operation=='verify':
        print(json.dumps(verify(ROOT,a.allow_git_metadata,True),indent=2));return 0
    if a.work_dir is None:p.error('--work-dir is required')
    out=a.work_dir.resolve()
    if out.exists() or out==ROOT or ROOT in out.parents or out in ROOT.parents:p.error('Choose a new work directory outside and separate from the scientific payload.')
    if a.operation=='fat-run' and a.csv is None:p.error('--csv is required for intentional controlled-data execution')
    if a.operation!='fat-run' and a.csv is not None:p.error('--csv is only accepted by fat-run')
    initial=verify(ROOT,a.allow_git_metadata,False)
    out.mkdir(parents=True)
    receipt={'operation':a.operation,'status':'RUNNING','initial_integrity':initial,'steps':[],'network_requests':0,'Monte_Carlo_replications':0,'controlled_microdata_execution_requested':a.operation=='fat-run'}
    def run(label,args,expected=None):
        cmd=[str(x) for x in args]
        started=time.perf_counter()
        with (out/(label+'.log')).open('w',encoding='utf-8') as log:
            r=subprocess.run(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        step={'label':label,'returncode':r.returncode,'seconds':time.perf_counter()-started,'log':label+'.log'}
        receipt['steps'].append(step)
        if r.returncode:raise RuntimeError(label+' failed; inspect its external log')
        if expected is not None:
            path,status=expected
            data=load(path)
            if data.get('status')!=status:raise RuntimeError(label+' returned a non-passing scientific status')
        return step
    py=[sys.executable,'-B']
    started=time.perf_counter()
    try:
        if a.operation=='protocol':
            s=ROOT/'simulation'
            run('protocol',py+[s/'03_EXECUTABLE/run_protocol.py','--protocol',s/'02_FROZEN_PROTOCOL/eint_r2_decision_protocol.yml','--freeze',s/'02_FROZEN_PROTOCOL/eint_r2_decision_protocol.freeze.json','--output-dir',out/'protocol','--mode','validate'])
            data=load(out/'protocol/PROTOCOL_VALIDATION.json')
            if not all(data[k]['status']=='PASS' for k in ['protocol','freeze']):raise RuntimeError('Protocol/freeze check failed')
            receipt['status']='PASS_PROTOCOL_VALIDATION'
        elif a.operation=='stored-simulation':
            s=ROOT/'simulation'
            receipt['table_archive']=verify_archive(s/'retained_metric_tables.zip',out/'tables')
            tables=out/'tables/09_R4_FULL_REPRODUCTION/outputs'
            report=out/'STORED_TABLE_VALIDATION.json'
            run('stored_moments',py+[s/'08_R3_VERIFICATION/computation/validate_full_outputs_r3.py','--s2-root',s,'--cell-csv',tables/'CELL_METRIC_SUMMARY.csv','--stream-csv',tables/'STREAM_METRIC_SUMMARY.csv','--scope','full','--execution-summary',s/'09_R4_FULL_REPRODUCTION/outputs/EXECUTION_SUMMARY.json','--output',report],(report,'PASS'))
            receipt['status']='PASS_STORED_VALIDATION'
        elif a.operation=='oa':
            report=out/'OA_CHECK.json'
            run('openalex',py+[ROOT/'empirical/replay_openalex.py','--output',report],(report,'PASS_OFFLINE_EXACT_RECONSTRUCTION'))
            receipt['status']='PASS_OFFLINE_OA_REPLAY'
        elif a.operation=='selection':
            report=out/'SELECTION_CHECK.json'
            run('selection',py+[ROOT/'empirical/code/verify_selection_properties.py','--output',report])
            data=load(report)
            if data.get('status')!='PASS':raise RuntimeError('Finite selection properties did not pass')
            receipt['status']='PASS_FINITE_SELECTION_CHECKS'
        elif a.operation=='controlled-selected':
            c=ROOT/'controlled_audit';case=c/'scenarios/cases/sparse_block__bronze_green__rho05__B02.json'
            run('selected_principal',py+[c/'engine/exact_auditor.py',case,out/'principal.json'])
            run('selected_reference',py+[c/'oracle/independent_reference.py',case,'--out',out/'reference.json'])
            checks=[]
            for name,stored,ignored in [('principal','engine/oa_results/audit_0605.json',{'timings_seconds','execution_binding'}),('reference','oracle/oa_results/reference_0605.json',{'runtime_seconds'})]:
                original=load(c/stored);fresh=load(out/(name+'.json'))
                original={k:v for k,v in original.items() if k not in ignored};fresh={k:v for k,v in fresh.items() if k not in ignored}
                if original!=fresh:raise RuntimeError('Selected '+name+' scientific result mismatch')
                checks.append({'implementation':name,'scientific_result_exact':True,'excluded_non_scientific_fields':sorted(ignored)})
            receipt['selected_case_checks']=checks
            receipt['status']='PASS_SELECTED_CASE_REPLAY'
        elif a.operation=='controlled-all':
            report=out/'controlled/FULL_REPLAY_REPORT.json'
            run('controlled_full',py+[ROOT/'controlled_audit/reproduce.py','--out',out/'controlled'])
            # The unchanged component writes its documented final report name.
            candidates=[x for x in (out/'controlled').glob('*.json') if load(x).get('status')=='PASS_FULL_REPLAY']
            if not candidates:raise RuntimeError('Full controlled replay did not produce PASS_FULL_REPLAY')
            receipt['controlled_report']=candidates[0].relative_to(out).as_posix()
            receipt['status']='PASS_CONTROLLED_FULL_REPLAY'
        elif a.operation=='fat-checks':
            report=out/'fat_checks.json'
            run('fat_bounded',py+[ROOT/'fat/check_projection.py','--out',report,'--node',a.node],(report,'PASS_BOUNDED_FAT_PROJECTION_CHECKS'))
            receipt['status']='PASS_BOUNDED_FAT_CHECKS'
        elif a.operation=='fat-run':
            f=ROOT/'fat';raw=a.csv.resolve()
            private=out/'protected';public=out/'public';public.mkdir()
            run('fat_producer',py+[f/'run_fat.py','--csv',raw,'--private-out',private,'--public-receipt',public/'producer.json','--node',a.node])
            run('fat_independent',py+[f/'independent/verify_fat_r141.py','--protocol',f/'protocol/empirical_design.json','--amendment',f/'protocol/recovery_amendment.json','--amendment-sha256',digest(f/'protocol/recovery_amendment.json'),'--raw',raw,'--run',private,'--historical-source',f/'baselines/historical_source_root/historical_source/weighted_sensitivity.html','--public-report',public/'independent.json','--private-report',private/'independent_private_report.json'])
            result=load(public/'independent.json')
            if not str(result.get('status','')).startswith('PASS'):raise RuntimeError('Independent FAT verification failed')
            receipt['status']='PASS_CONTROLLED_FAT_RUN_WITH_OUTPUTS_WITHHELD'
            receipt['withholding']='All controlled records, four newer numerical blocks, the new eligible roster and exact eligible count remain withheld. No release approval follows from this status.'
        receipt['final_integrity']=verify(ROOT,a.allow_git_metadata,False)
    except Exception as e:
        receipt['status']='FAIL';receipt['error']=type(e).__name__+': '+str(e)
    receipt['elapsed_seconds']=time.perf_counter()-started
    (out/'EXECUTION_RECEIPT.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(receipt,indent=2))
    return 1 if receipt['status']=='FAIL' else 0
if __name__=='__main__':raise SystemExit(main())
