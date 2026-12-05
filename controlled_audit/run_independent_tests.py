"""Run the retained independent synthetic checks without overwriting evidence."""
import argparse
import json
import sys
from pathlib import Path
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'oracle'))
from test_independent_reference import run

if __name__ == '__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args()
    out=args.out.resolve()
    if out==ROOT or ROOT in out.parents:
        raise SystemExit('Write test results outside the sealed evidence package.')
    if out.exists():raise SystemExit('Output already exists; choose a fresh path.')
    result=run()
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'status':result['status'],'check_count':result['check_count']}))
