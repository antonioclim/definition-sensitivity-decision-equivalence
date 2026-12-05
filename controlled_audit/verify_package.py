"""Verify the closed controlled-audit evidence package and critical evidence bindings."""
import argparse
import hashlib
import json
import sys
from pathlib import Path, PurePosixPath
sys.dont_write_bytecode=True
PINNED_PROTOCOL='1aad8c774de8ebd80683d16802e81bfc61f14e2db0da4e44aa7389a9f8060ad1'

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):return json.loads(path.read_text())
def require(condition,message):
    if not condition:raise ValueError(message)

def verify(root):
    root=root.resolve()
    manifest=read(root/'MANIFEST_SHA256.json')
    rows=manifest['files']
    expected={'MANIFEST_SHA256.json'}
    for row in rows:
        p=PurePosixPath(row['path'])
        require(not p.is_absolute() and '..' not in p.parts,'Unsafe manifest path')
        require(row['path'] not in expected,'Duplicate manifest path')
        expected.add(row['path'])
        path=root/row['path']
        require(path.is_file() and not path.is_symlink(),'Missing or symbolic payload: '+row['path'])
        require(path.stat().st_size==row['bytes'],'Size mismatch: '+row['path'])
        require(sha(path)==row['sha256'],'Hash mismatch: '+row['path'])
    actual={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() or p.is_symlink()}
    require(actual==expected,'Closed inventory mismatch: '+str(sorted(actual^expected)))
    require(sha(root/'Protocol.json')==PINNED_PROTOCOL,'Scientific protocol projection identity')
    index=read(root/'scenarios/index.json')
    require(len(index['scenarios'])==841 and index['protocol_sha256']==PINNED_PROTOCOL,'OA scenario inventory')
    for item in index['scenarios']:
        require(sha(root/'scenarios'/item['path'])==item['sha256'],'Scenario hash binding')
    reports={
        'engine/oa_results/AUDITOR_RUN.json':'COMPLETE_ALL_CASES',
        'oracle/oa_results/INDEPENDENT_REFERENCE_RUN.json':'PASS',
        'oracle/OA_COMPARISON.json':'PASS',
        'oracle/OA_ABLATION_CHECKS.json':'PASS',
        'oracle/CONTROL_COMPARISON.json':'PASS',
        'oracle/CONTROL_ABLATION_CHECKS.json':'PASS',
        'oracle/PRODUCTION_NEGATIVE_CHECKS.json':'PASS',
        'Input_validation.json':'PASS',
        'Verification_summary.json':'PASS'
    }
    for relative,status in reports.items():
        require(read(root/relative)['status']==status,'Report status: '+relative)
    primary=read(root/'engine/oa_results/AUDITOR_RUN.json')
    independent=read(root/'oracle/oa_results/INDEPENDENT_REFERENCE_RUN.json')
    require(len(primary['cases'])==841==len(independent['cases']),'Run coverage')
    for report,folder,key in [(primary,'engine/oa_results','output_file'),(independent,'oracle/oa_results','output')]:
        for item in report['cases']:
            require(item['status']=='COMPLETE','Incomplete result')
            require(sha(root/folder/item[key])==item['output_sha256'],'Result hash binding')
    for name,value in primary['source_sha256'].items():
        require(sha(root/'engine'/name)==value,'Principal executed source identity')
    require(sha(root/'oracle/independent_reference.py')==independent['reference_source_sha256'],'Independent executed source identity')
    require(primary['index_sha256']==sha(root/'scenarios/index.json')==independent['input_index_sha256'],'Input index binding')
    result=read(root/'Results_summary.json')
    require(result['total']['queries']==7569 and result['total']['worlds']==31411,'Summary coverage')
    require(result['total']['strict_vector_gap_queries']==1 and result['total']['strict_additional_rectangle_gap_queries']==83,'Summary claims')
    require(read(root/'oracle/OA_COMPARISON.json')['totals']['common_loss_witnesses']==7734,'Common witness coverage')
    require(read(root/'oracle/OA_ABLATION_CHECKS.json')['totals']['full_ablation_spectra_compared']==15138,'Ablation coverage')
    return {'status':'PASS_PACKAGE_INTEGRITY_AND_BINDINGS','payload_files':len(rows),'total_files':len(expected),
            'manifest_sha256':sha(root/'MANIFEST_SHA256.json'),'protocol_sha256':PINNED_PROTOCOL,
            'scope':'Closed bytes/inventory and evidence bindings. Re-execution is provided by reproduce.py; no external publication claim.'}

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path,nargs='?',default=Path(__file__).resolve().parent)
    args=ap.parse_args()
    try:
        print(json.dumps(verify(args.root)))
    except Exception as e:
        print(json.dumps({'status':'FAIL','error':str(e)}))
        sys.exit(1)
