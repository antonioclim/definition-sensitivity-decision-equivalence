"""Replay all declared controlled domains outside the sealed evidence package."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import sys
import time
sys.dont_write_bytecode=True
from verify_package import verify
ROOT=Path(__file__).resolve().parent

def read(p):return json.loads(p.read_text())
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args(); out=args.out.resolve()
    if out==ROOT or ROOT in out.parents:raise ValueError('Replay output must be outside the sealed package.')
    if out.exists():raise ValueError('Choose a new replay directory; no existing run is overwritten.')
    initial=verify(ROOT)
    out.mkdir(parents=True); started=time.perf_counter()
    report={'started_utc':datetime.now(timezone.utc).isoformat(),'status':'RUNNING','initial_integrity':initial,'steps':[]}
    def save():
        (out/'Replay_report.json').write_text(json.dumps(report,indent=2)+'\n')
    def command(label,arguments,expected=None):
        cmd=[sys.executable,'-B']+[str(a) for a in arguments]
        begin=time.perf_counter()
        log=out/(label+'.log')
        with log.open('w') as f:
            completed=subprocess.run(cmd,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,timeout=1000)
        result={'step':label,'exit_code':completed.returncode,'seconds':time.perf_counter()-begin,'log':log.name}
        if completed.returncode:raise RuntimeError('Command failed: '+label)
        if expected is not None:
            p,wanted=expected
            data=read(p)
            if data.get('status')!=wanted:raise RuntimeError('Non-PASS result: '+label)
            result['status']=data['status']
        else:result['status']='PASS_EXIT'
        return result
    save()
    try:
        report['steps'].append(command('input_audit',[ROOT/'verify_inputs.py',ROOT,out/'INPUT_QA.json'],(out/'INPUT_QA.json','PASS')))
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs=[pool.submit(command,'principal_OA',[ROOT/'engine/run_batch_audit.py','--index',ROOT/'scenarios/index.json','--protocol',ROOT/'Protocol.json','--out',out/'engine_oa'],(out/'engine_oa/AUDITOR_RUN.json','COMPLETE_ALL_CASES')),
                  pool.submit(command,'independent_OA',[ROOT/'oracle/run_batch_reference.py','--index',ROOT/'scenarios/index.json','--protocol',ROOT/'Protocol.json','--out',out/'oracle_oa'],(out/'oracle_oa/INDEPENDENT_REFERENCE_RUN.json','PASS'))]
            report['steps'].extend(f.result() for f in jobs)
        print('Both complete OA replays finished.',flush=True);save()
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs=[pool.submit(command,'common_validation',[ROOT/'oracle/compare_and_validate.py','--index',ROOT/'scenarios/index.json','--engine-dir',out/'engine_oa','--reference-dir',out/'oracle_oa','--out',out/'COMMON_CHECK.json'],(out/'COMMON_CHECK.json','PASS')),
                  pool.submit(command,'ablation_validation',[ROOT/'oracle/validate_ablations.py','--index',ROOT/'scenarios/index.json','--engine-dir',out/'engine_oa','--out',out/'ABLATION_CHECK.json'],(out/'ABLATION_CHECK.json','PASS'))]
            report['steps'].extend(f.result() for f in jobs)
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs=[pool.submit(command,'principal_controls',[ROOT/'engine/run_batch_audit.py','--index',ROOT/'controls/index.json','--protocol',ROOT/'Protocol.json','--out',out/'engine_controls'],(out/'engine_controls/AUDITOR_RUN.json','COMPLETE_ALL_CASES')),
                  pool.submit(command,'independent_controls',[ROOT/'oracle/run_batch_reference.py','--index',ROOT/'controls/index.json','--protocol',ROOT/'Protocol.json','--out',out/'oracle_controls'],(out/'oracle_controls/INDEPENDENT_REFERENCE_RUN.json','PASS'))]
            report['steps'].extend(f.result() for f in jobs)
        report['steps'].append(command('control_common_validation',[ROOT/'oracle/compare_and_validate.py','--index',ROOT/'controls/index.json','--engine-dir',out/'engine_controls','--reference-dir',out/'oracle_controls','--out',out/'CONTROL_COMMON_CHECK.json'],(out/'CONTROL_COMMON_CHECK.json','PASS')))
        report['steps'].append(command('control_ablation_validation',[ROOT/'oracle/validate_ablations.py','--index',ROOT/'controls/index.json','--engine-dir',out/'engine_controls','--out',out/'CONTROL_ABLATION_CHECK.json'],(out/'CONTROL_ABLATION_CHECK.json','PASS')))
        report['steps'].append(command('principal_synthetic_tests',[ROOT/'engine/test_exact_auditor.py']))
        report['steps'].append(command('independent_synthetic_tests',[ROOT/'run_independent_tests.py','--out',out/'SYNTHETIC_CHECK.json'],(out/'SYNTHETIC_CHECK.json','PASS')))
        report['steps'].append(command('production_negative_tests',[ROOT/'oracle/test_production_negative.py','--index',ROOT/'controls/index.json','--engine-dir',out/'engine_controls','--out',out/'NEGATIVE_CHECK.json'],(out/'NEGATIVE_CHECK.json','PASS')))
        equality=[]
        for source,target,prefix,count,ignore in [
            ('engine/oa_results','engine_oa','audit',841,'timings_seconds'),
            ('oracle/oa_results','oracle_oa','reference',841,'runtime_seconds'),
            ('engine/control_results','engine_controls','audit',7,'timings_seconds'),
            ('oracle/control_results','oracle_controls','reference',7,'runtime_seconds')]:
            for i in range(count):
                name=f'{prefix}_{i:04d}.json'
                old=read(ROOT/source/name);new=read(out/target/name)
                old.pop(ignore,None);new.pop(ignore,None)
                if old!=new:raise AssertionError('Scientific replay differs: '+source+'/'+name)
            equality.append({'source':source,'case_count':count,'status':'IDENTICAL_EXCEPT_RUNTIME'})
        report['semantic_replay_equality']=equality
        report['final_integrity']=verify(ROOT)
        report['status']='PASS_FULL_REPLAY'
    except Exception as e:
        report['status']='FAIL';report['error_type']=type(e).__name__;report['error']=str(e)
    report['ended_utc']=datetime.now(timezone.utc).isoformat();report['elapsed_seconds']=time.perf_counter()-started
    save()
    print(json.dumps({k:v for k,v in report.items() if k not in ['steps','initial_integrity','final_integrity']}),flush=True)
    if report['status']!='PASS_FULL_REPLAY':sys.exit(1)

if __name__=='__main__':main()
