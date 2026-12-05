#!/usr/bin/env python3
"""Bounded FAT code/projection checks; never processes controlled microdata."""
from pathlib import Path
import argparse, ast, hashlib, importlib.util, itertools, json, subprocess, sys, time
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parent

def load(p):return json.loads(Path(p).read_text())
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',required=True,type=Path)
    ap.add_argument('--node',default='node')
    a=ap.parse_args();out=a.out.resolve()
    if out.exists() or out==ROOT or ROOT in out.parents:ap.error('Output must be new and outside this source tree')
    work=out.parent/(out.stem+'_work')
    if work.exists():ap.error('Associated check work directory must be new')
    work.mkdir(parents=True)
    report={'status':'RUNNING','controlled_microdata_processed':False,'Monte_Carlo_replications':0,'network_requests':0,'checks':[],'commands':[]}
    def check(name,value):
        if not value:raise ValueError(name)
        report['checks'].append({'id':name,'status':'PASS'})
    def execute(label,args):
        start=time.perf_counter()
        with (work/(label+'.log')).open('w',encoding='utf-8') as log:
            r=subprocess.run([str(x) for x in args],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        report['commands'].append({'id':label,'returncode':r.returncode,'seconds':time.perf_counter()-start,'log':label+'.log'})
        check(label,r.returncode==0)
    def module(name,file):
        spec=importlib.util.spec_from_file_location(name,file);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
    try:
        expected=load(ROOT/'protocol/function_contract.json')['functions']
        # Python 3.13 defaults to omitting empty AST fields. The retained
        # contract uses the Python 3.12 representation; retain that identity.
        dump_options = {'include_attributes': False}
        if sys.version_info >= (3, 13):
            dump_options['show_empty'] = True
        actual={n.name:hashlib.sha256(ast.dump(n, **dump_options).encode()).hexdigest() for n in ast.parse((ROOT/'run_fat.py').read_text()).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name!='main'}
        check('all_16_original_producer_helper_function_AST_identities',actual==expected and len(actual)==16)
        sys.path.insert(0,str(ROOT/'independent'))
        producer=module('fat_projected_producer',ROOT/'run_fat.py')
        reference=module('fat_retained_reference',ROOT/'independent/verify_fat_r141.py')
        compared=0
        for tokens in itertools.product(['0','1','','invalid'],repeat=5):
            check_name='finite_row_taxonomy_agreement'
            if producer.classify(tokens)!=reference.row_classification(tokens):raise ValueError(check_name)
            compared+=1
        check('finite_row_taxonomy_1024_inputs',compared==1024)
        report['taxonomy_inputs_compared']=compared
        weight_tokens=['','NA','.','.a','0','-0','-1','1','1.25','1e-2','1e309','Infinity','garbage',' 2.50 ','0x10']
        for token in weight_tokens:
            legacy=producer.legacy_weight(token)
            try:independent=reference.weight(token)[0]
            except ValueError:
                check('positive_nondecimal_weight_rejected',legacy=='positive' and producer.DECIMAL.fullmatch(token.strip()) is None)
            else:check('weight_classification_'+repr(token),legacy==independent)
        check('exact_quartile_summary',str(producer.exact_summary([producer.F(0),producer.F(1),producer.F(2),producer.F(3)])['median'])=='3/2')
        execute('javascript_functions',[a.node,ROOT/'baselines/historical_source_root/checks/test_recovered_source.js'])
        execute('javascript_adapter_selftest',[a.node,ROOT/'baselines/replay_historical_source.mjs','--source-root',ROOT/'baselines/historical_source_root','--selftest'])
        execute('saved_aggregate_checks',[sys.executable,'-B',ROOT/'baselines/historical_source_root/checks/verify_recovered_aggregates.py','--out',work/'aggregate_check.json'])
        check('saved_aggregate_status',load(work/'aggregate_check.json')['status']=='PASS')
        report['saved_aggregate_checks']=len(load(work/'aggregate_check.json')['checks'])
        execute('independent_exact_synthetic_controls',[sys.executable,'-B',ROOT/'independent/check_r141_independent_math.py','--contracts',ROOT/'contracts','--report',work/'independent_controls.json'])
        ic=load(work/'independent_controls.json')
        check('independent_controls_status',ic['status']=='PASS_FOCUSED_RECOVERY_VERIFIER_CONTROLS')
        report['independent_focused_checks']=ic['focused_checks']
        report['independent_fixture_comparisons']=ic['recovered_R13_synthetic_fixture_comparisons']
        # A deliberately tiny synthetic file must fail the exact canonical-input
        # gate before either protected outputs or a success receipt is created.
        synthetic=work/'fat0_raw_data_qje.csv';synthetic.write_text('synthetic,not,empirical\n')
        protected=work/'must_not_exist';receipt=work/'must_not_exist.json'
        r=subprocess.run([sys.executable,'-B',str(ROOT/'run_fat.py'),'--csv',str(synthetic),'--private-out',str(protected),'--public-receipt',str(receipt),'--node',a.node],cwd=ROOT,capture_output=True,text=True)
        (work/'negative_input_gate.log').write_text(r.stdout+r.stderr)
        check('wrong_input_rejected_before_outputs',r.returncode!=0 and 'FROZEN_INPUT_IDENTITY' in r.stderr and not protected.exists() and not receipt.exists())
        report['canonical_input_negative_test']={'status':'PASS_REJECTED','controlled_data_used':False,'protected_output_created':False,'success_receipt_created':False}
        report['status']='PASS_BOUNDED_FAT_PROJECTION_CHECKS'
    except Exception as e:
        report['status']='FAIL';report['error']=type(e).__name__+': '+str(e)
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
    return 0 if report['status']=='PASS_BOUNDED_FAT_PROJECTION_CHECKS' else 1
if __name__=='__main__':raise SystemExit(main())
