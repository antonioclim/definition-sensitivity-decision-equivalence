#!/usr/bin/env python3
"""Verify a closed scientific payload and the complete archived table bytes."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
import sys
import zipfile
sys.dont_write_bytecode=True

class IntegrityError(ValueError):
    pass

def require(value,message):
    if not value:raise IntegrityError(message)

def unique_object(pairs):
    out={}
    for key,value in pairs:
        require(key not in out,'Duplicate JSON key')
        out[key]=value
    return out

def read_json(raw):
    return json.loads(raw,object_pairs_hook=unique_object)

def parts(value,manifest_ok=False):
    require(isinstance(value,str) and value and '\\' not in value and ':' not in value and '\x00' not in value,'Invalid relative path')
    p=PurePosixPath(value)
    require(not p.is_absolute() and '..' not in p.parts and p.as_posix()==value and value!='.','Unsafe or noncanonical path')
    require(not any(x.casefold()=='.git' for x in p.parts),'Git internals are not scientific payload')
    require(manifest_ok or value!='MANIFEST_SHA256.json','Manifest cannot inventory itself')
    return p.parts

def file_hash(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def entries(data):
    require(isinstance(data,dict) and isinstance(data.get('files'),list),'Invalid manifest')
    out={};fold=set()
    for row in data['files']:
        require(isinstance(row,dict) and set(row)=={'path','bytes','sha256'},'Invalid manifest row')
        parts(row['path'])
        require(row['path'] not in out and row['path'].casefold() not in fold,'Duplicate manifest path')
        require(type(row['bytes']) is int and row['bytes']>=0,'Invalid byte count')
        h=row['sha256'];require(isinstance(h,str) and len(h)==64 and all(c in '0123456789abcdef' for c in h),'Invalid SHA-256')
        out[row['path']]=row;fold.add(row['path'].casefold())
    return out

def verify_archive(path,extract_to=None):
    """Check every member before safe extraction into a new external location."""
    path=Path(path).resolve()
    target=Path(extract_to).resolve() if extract_to is not None else None
    if target is not None:
        require(not target.exists(),'Extraction destination must be new')
        require(target!=path.parent and path.parent not in target.parents,'Extract outside archive directory')
    with zipfile.ZipFile(path) as z:
        infos=z.infolist();names=[i.filename for i in infos]
        require(len(names)==len(set(names))==len(set(n.casefold() for n in names)),'Duplicate archive path')
        for i in infos:
            parts(i.filename,manifest_ok=True)
            mode=(i.external_attr>>16)&0xffff
            require(not i.is_dir() and stat.S_IFMT(mode) in (0,stat.S_IFREG),'Archive members must be regular files')
            require(not i.flag_bits & 1,'Encrypted archive member')
        require('MANIFEST_SHA256.json' in names,'Inner manifest missing')
        m=z.read('MANIFEST_SHA256.json')
        expected=entries(read_json(m))
        require(set(names)==set(expected)|{'MANIFEST_SHA256.json'},'Unexpected or missing archive member')
        for name,row in expected.items():
            i=z.getinfo(name);require(i.file_size==row['bytes'],'Inner size mismatch: '+name)
            h=hashlib.sha256();count=0
            with z.open(i) as f:
                for block in iter(lambda:f.read(1024*1024),b''):
                    h.update(block);count+=len(block)
            require(count==row['bytes'] and h.hexdigest()==row['sha256'],'Inner bytes mismatch: '+name)
        if target is not None:
            target.mkdir(parents=True)
            for name in expected:
                out=target.joinpath(*parts(name));out.parent.mkdir(parents=True,exist_ok=True)
                require(os.path.commonpath([str(target),str(out.resolve())])==str(target),'Extraction path escaped destination')
                with z.open(name) as src,out.open('xb') as dst:
                    for block in iter(lambda:src.read(1024*1024),b''):dst.write(block)
        return {'status':'PASS_ARCHIVE_CONTENTS','files':len(expected),'uncompressed_bytes':sum(r['bytes'] for r in expected.values()),'manifest_sha256':hashlib.sha256(m).hexdigest(),'CRC':'PASS_BY_COMPLETE_MEMBER_READ'}

def verify(root,allow_git_metadata=False,deep=True):
    root=Path(root).resolve()
    manifest=root/'MANIFEST_SHA256.json'
    require(manifest.is_file() and not manifest.is_symlink(),'Manifest missing or symbolic link')
    data=read_json(manifest.read_bytes());expected=entries(data)
    for name,row in expected.items():
        current=root
        for item in parts(name):
            current=current/item
            require(not current.is_symlink(),'Symbolic link in payload')
        require(current.is_file() and current.stat().st_size==row['bytes'] and file_hash(current)==row['sha256'],'Missing or changed file: '+name)
    actual=set();git_omitted=False
    for parent,dirs,files in os.walk(root,followlinks=False):
        for name in dirs+files:require(not (Path(parent)/name).is_symlink(),'Symbolic link in closed tree')
        if allow_git_metadata and Path(parent)==root:
            if '.git' in dirs:dirs.remove('.git');git_omitted=True
            if '.git' in files:files.remove('.git');git_omitted=True
        for name in files:actual.add((Path(parent)/name).relative_to(root).as_posix())
    require(actual==set(expected)|{'MANIFEST_SHA256.json'},'Unexpected or missing file in closed inventory')
    nested=[]
    archives=data.get('scientific_archives',[])
    require(isinstance(archives,list) and len(archives)==len(set(archives)),'Invalid scientific archive list')
    for name in archives:
        parts(name);require(name in expected,'Uninventoried scientific archive')
        if deep:nested.append({'path':name,**verify_archive(root/name)})
    return {'status':'PASS_FILE_INTEGRITY','files':len(expected),'manifest_sha256':file_hash(manifest),'nested_archives':nested,'deep_archive_content_check':deep,'git_metadata_explicitly_omitted':git_omitted,'scope':'Closed payload and exact identities; not scientific proof, licence approval or publication verification.'}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parent)
    p.add_argument('--allow-git-metadata',action='store_true',help='Only for a real clone: explicitly omit its root .git metadata from the scientific inventory. No git operation is performed.')
    p.add_argument('--outer-only',action='store_true',help='Hash the nested archive file but do not decompress its member data.')
    a=p.parse_args()
    try:print(json.dumps(verify(a.root,a.allow_git_metadata,not a.outer_only),indent=2))
    except Exception as e:
        print(json.dumps({'status':'FAIL_FILE_INTEGRITY','reason':type(e).__name__+': '+str(e)}));return 1
    return 0
if __name__=='__main__':raise SystemExit(main())
