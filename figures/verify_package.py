#!/usr/bin/env python3
"""Verify the complete declared file set and SHA-256 contents of this folder."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath


def fail(message):
    raise SystemExit('FAIL: '+message)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parent)
    args=parser.parse_args()
    root=args.root.resolve()
    manifest=root/'MANIFEST_SHA256.json'
    if not manifest.is_file() or manifest.is_symlink():fail('Manifest missing or a symbolic link.')
    document=json.loads(manifest.read_text(encoding='utf-8'))
    if document.get('schema')!='FIGURE_PACKAGE_INTEGRITY_1.0':fail('Unknown manifest schema.')
    records=document.get('files')
    if not isinstance(records,dict) or not records:fail('Manifest file mapping missing.')
    for relative,digest in records.items():
        path=PurePosixPath(relative)
        if not relative or path.is_absolute() or '..' in path.parts or '.' in path.parts or '\\' in relative or str(path)!=relative:fail('Unsafe or noncanonical manifest path.')
        if relative=='MANIFEST_SHA256.json':fail('The manifest cannot hash itself.')
        if not isinstance(digest,str) or len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest):fail('Invalid digest.')
    actual=set()
    for path in root.rglob('*'):
        if path.is_symlink():fail('Symbolic links are not allowed in the figure package.')
        if path.is_file() and path!=manifest:actual.add(path.relative_to(root).as_posix())
    if actual!=set(records):
        fail(f'File set differs: missing={sorted(set(records)-actual)}, unexpected={sorted(actual-set(records))}')
    for relative,expected in records.items():
        actual_digest=hashlib.sha256((root/relative).read_bytes()).hexdigest()
        if actual_digest!=expected:fail('Content hash differs: '+relative)
    print(json.dumps({'all_checks_passed':True,'file_count':len(records),'algorithm':'SHA-256','strict_file_set':True}))


if __name__=='__main__':
    main()
