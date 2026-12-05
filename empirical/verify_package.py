#!/usr/bin/env python3
"""Verify a closed file inventory, canonical paths, sizes and SHA-256 values.

Integrity verification does not establish scientific validity, authorship,
permission to publish, freedom from all sensitive content or a digital signature.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import sys

sys.dont_write_bytecode = True

class IntegrityError(ValueError):
    pass

def fail(message):
    raise IntegrityError(message)

def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            fail('Duplicate JSON object key')
        result[key] = value
    return result

def path_parts(text):
    if not isinstance(text, str) or not text or '\\' in text or ':' in text:
        fail('Invalid relative path')
    rel = PurePosixPath(text)
    if rel.is_absolute() or '..' in rel.parts or rel.as_posix() != text or text in ('.', 'MANIFEST_SHA256.json'):
        fail('Unsafe or non-canonical path')
    return rel.parts

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def verify(root):
    root = Path(root).resolve()
    manifest_path = root / 'MANIFEST_SHA256.json'
    if manifest_path.is_symlink() or not manifest_path.is_file():
        fail('Manifest missing or symbolic link')
    data = json.loads(manifest_path.read_text(encoding='utf-8'), object_pairs_hook=unique_object)
    if not isinstance(data, dict) or not isinstance(data.get('files'), list):
        fail('Invalid manifest shape')
    expected = {}
    for row in data['files']:
        if not isinstance(row, dict) or set(row) != {'path', 'bytes', 'sha256'}:
            fail('Invalid manifest entry')
        parts = path_parts(row['path'])
        if row['path'] in expected:
            fail('Duplicated manifest path')
        if type(row['bytes']) is not int or row['bytes'] < 0:
            fail('Invalid byte count')
        if not isinstance(row['sha256'], str) or len(row['sha256']) != 64 or any(c not in '0123456789abcdef' for c in row['sha256']):
            fail('Invalid SHA-256')
        target = root.joinpath(*parts)
        current = root
        for part in parts:
            current = current / part
            if current.is_symlink():
                fail('Symbolic link in a manifest path')
        if not target.is_file() or target.stat().st_size != row['bytes'] or digest(target) != row['sha256']:
            fail('Missing or changed file: ' + row['path'])
        expected[row['path']] = row
    actual = set()
    for parent, directories, files in os.walk(root, followlinks=False):
        for name in directories + files:
            if (Path(parent) / name).is_symlink():
                fail('Symbolic link in the package')
        for name in files:
            actual.add((Path(parent) / name).relative_to(root).as_posix())
    if actual != set(expected) | {'MANIFEST_SHA256.json'}:
        fail('Missing or unexpected file in the closed inventory')
    return {'status': 'PASS_FILE_INTEGRITY', 'files': len(expected), 'manifest_sha256': digest(manifest_path),
            'scope': 'Closed file inventory, canonical paths, bytes and SHA-256; no scientific or publication approval.'}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.root), indent=2))
    except (IntegrityError, OSError, ValueError, TypeError, KeyError) as error:
        print(json.dumps({'status': 'FAIL_FILE_INTEGRITY', 'reason': str(error)}))
        return 1
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
