#!/usr/bin/env python3
"""Exercise the integrity verifier under normal and optimised Python."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]

def main():
    rows=[]
    with tempfile.TemporaryDirectory(prefix='review_integrity_') as temporary:
        parent=Path(temporary)
        for optimised in (False, True):
            for case in ('valid','missing','corrupt','extra','unsafe_path','duplicate_entry','symlink'):
                target=parent/(("optimised_" if optimised else "normal_")+case)
                shutil.copytree(ROOT,target)
                manifest_path=target/'MANIFEST_SHA256.json'
                manifest=json.loads(manifest_path.read_text())
                first=next(row['path'] for row in manifest['files'] if row['path'].endswith('.json'))
                if case=='missing':(target/first).unlink()
                elif case=='corrupt':(target/first).write_bytes((target/first).read_bytes()+b'\n')
                elif case=='extra':(target/'unexpected.txt').write_text('unexpected')
                elif case=='unsafe_path':manifest['files'][0]['path']='../outside.txt'
                elif case=='duplicate_entry':manifest['files'].append(copy.deepcopy(manifest['files'][0]))
                elif case=='symlink':
                    original=target/first; raw=original.read_bytes();original.unlink()
                    outside=parent/('external_'+str(optimised)+'.txt');outside.write_bytes(raw)
                    try:original.symlink_to(outside)
                    except (OSError,NotImplementedError):
                        rows.append({'mode':'optimised' if optimised else 'normal','case':case,'status':'NOT_AVAILABLE_ON_PLATFORM'})
                        continue
                if case in ('unsafe_path','duplicate_entry'):
                    manifest_path.write_text(json.dumps(manifest))
                command=[sys.executable,'-B']+(['-O'] if optimised else [])+[str(target/'verify_package.py')]
                result=subprocess.run(command,cwd=target,text=True,capture_output=True)
                expected=0 if case=='valid' else 1
                if result.returncode!=expected:
                    raise RuntimeError('Unexpected verifier exit for '+case+': '+result.stdout+result.stderr)
                rows.append({'mode':'optimised' if optimised else 'normal','case':case,'exit_code':result.returncode,'status':'PASS'})
    print(json.dumps({'status':'PASS_INTEGRITY_NEGATIVE_TESTS','cases':rows},indent=2))

if __name__=='__main__':
    main()
