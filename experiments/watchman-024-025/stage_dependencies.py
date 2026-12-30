"""Restore only pinned local dependencies from the exact private source archives.
No network, no arbitrary extractall, no overwrite, and never commit the staged files.
"""
import argparse, hashlib, json, pathlib, zipfile
R=pathlib.Path(__file__).resolve().parent
ARCHIVES={'024':'044f71eeb785d47bbe81f8255fe4ee132f678d6d205a7fbffc599e87dabf6263','025':'9311ed2fca748ba480074d4fc46f242c8926dc4a48d774fa0b79d606842e482a'}
def sha(b): return hashlib.sha256(b).hexdigest()
def git_blob(b): return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def safe_write(root,name,b):
    path=pathlib.PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts or path.as_posix()!=name:raise ValueError('HOLD unsafe member')
    out=root.joinpath(*path.parts);parent=root
    for part in path.parts[:-1]:
        parent=parent/part
        if parent.is_symlink():raise ValueError('HOLD linked staging path')
        parent.mkdir(exist_ok=True)
    if out.is_symlink():raise ValueError('HOLD linked target')
    if out.exists():
        if not out.is_file() or out.read_bytes()!=b:raise ValueError('HOLD existing staging bytes differ')
        return
    with out.open('xb') as f:f.write(b)
def stage(which,archive):
    archive=pathlib.Path(archive)
    if archive.stat().st_size>5_000_000 or sha(archive.read_bytes())!=ARCHIVES[which]:raise ValueError('HOLD archive identity')
    root=R/('watchman'+which)
    if which=='024':
        pins=json.loads((root/'GIT-DONORS.json').read_text())
        targets=[(d['file'],d['sha256'],d['blob']) for d in pins]
    else:
        pins=json.loads((root/'SOURCE-PINS.json').read_text())
        targets=[(k,pins[k],None) for k in ('native/toolshed/toolshed.py','ancestors/CARPKEY-001-KEYRING.zip')]
    with zipfile.ZipFile(archive) as z:
        names=z.namelist()
        if len(names)!=len(set(names)): raise ValueError('HOLD ambiguous member')
        verified=[]
        for name,pin,blob in targets:
            info=z.getinfo(name)
            if info.file_size>2_000_000:raise ValueError('HOLD member size')
            data=z.read(info)
            if sha(data)!=pin or (blob and git_blob(data)!=blob):raise ValueError('HOLD donor changed')
            verified.append((name,data))
    for name,data in verified:safe_write(root,name,data)
    print('Restored',len(verified),'locally pinned dependencies for',which,'(do not commit)')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('edition',choices=ARCHIVES);p.add_argument('archive')
    a=p.parse_args();stage(a.edition,a.archive)
