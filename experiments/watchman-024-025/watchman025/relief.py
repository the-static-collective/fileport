"""Watchman 025: consented local Fileport duplicate relief.
An additive, bounded alternative. No original app patch, unsafe automatic repair or catalog claims.
"""
from __future__ import annotations
import argparse,base64,hashlib,json,os,pathlib,shutil,subprocess,sys,tempfile,zipfile
R=pathlib.Path(__file__).resolve().parent
APP='fileport-duplicate-relief'
FILES=['bridge.cjs','living-lexicon.js','TEACHME.json','USEME.md']
def need(ok,why):
    if not ok:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def read(p):return json.loads(pathlib.Path(p).read_bytes())
def write(p,v):
    with pathlib.Path(p).open('x',encoding='utf8') as f:json.dump(v,f,indent=2,ensure_ascii=False)
def pin(k):
    h=read(R/'SOURCE-PINS.json')[k];p=R/k
    need(p.is_file() and not p.is_symlink() and sha(p.read_bytes())==h,'HOLD changed/missing source: '+k)
    return p
for k in ('native/toolshed/toolshed.py','trusted-lock.json'):pin(k)
sys.path.insert(0,str(R/'native/toolshed'))
from toolshed import Shed
NODE=pathlib.Path(shutil.which('node') or '/nonexistent/node')
def shed(home,source=None):
    pin('trusted-lock.json');return Shed(pathlib.Path(home),pathlib.Path(source) if source else R/'template',NODE,trusted_catalog=R/'trusted-lock.json',app=APP,artifact_name='instrument.json',build_output='INSTRUMENT.json')
def unpack_zip(p,d):
    with zipfile.ZipFile(p) as z:
        names=[x.filename for x in z.infolist()]
        need(len(names)==len(set(names)) and all(not pathlib.PurePosixPath(n).is_absolute() and '..' not in pathlib.PurePosixPath(n).parts for n in names),'HOLD archive paths')
        need(sum(x.file_size for x in z.infolist())<=15_000_000,'HOLD archive size')
        z.extractall(d)
def proc(args,cwd=None,raw=None):
    p=subprocess.run([str(a) for a in args],cwd=cwd,input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120)
    need(p.returncode==0,'HOLD local instrument: '+p.stderr.decode(errors='replace')[-1500:])
    return p.stdout
def recover(source,workspace):
    key=workspace/'keyring';key.mkdir()
    unpack_zip(pin('ancestors/CARPKEY-001-KEYRING.zip'),key)
    key=key/'CARPKEY-001'
    def call(*args):return json.loads(proc([sys.executable,'-B',key/'keyring.py',*args]))
    shelf=call('verify');r=call('find','human-terminal.local-files')
    need(r['status']=='HELD_EXACT_SOURCE_CANDIDATE' and r['portable_group']=='human','HOLD source discovery incomplete')
    c=r['candidate'];need(c['commit']=='ef102e8a2739ccffec4c87cba95cbc9b53672cde' and c['source_blob']=='b9dbaaf981bf2f71cde97d5308759efa423d6b43','HOLD source identity')
    d=workspace/'human';receipt=call('recover','human',d)
    b=(d/c['source']).read_bytes()
    need(hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==c['source_blob'],'HOLD blob mismatch')
    (source/'living-lexicon.js').write_bytes(b)
    for n in ('bridge.cjs','build.mjs','TEACHME.json','USEME.md'):shutil.copyfile(pin('template/'+n),source/n)
    unknown=call('find','fileport.remembered-drive-replacement')
    need(not unknown.get('candidate'),'HOLD unexpected undeclared candidate')
    return {'shelf':shelf,'discovery':r,'recovery':receipt,'unknown_goal':unknown}
def execute_bytes(b,roots,goal='duplicates'):
    need(goal=='duplicates','HOLD unsupported scope: no remembered drives or movement recovery')
    p=json.loads(b);need(p.get('schema')=='watchman.checked-relief/v1' and p.get('app')==APP and set(p['files'])==set(FILES),'HOLD package shape')
    with tempfile.TemporaryDirectory(prefix='relief-run-') as d:
        t=pathlib.Path(d)
        for k in FILES:(t/k).write_bytes(base64.b64decode(p['files'][k],validate=True))
        return json.loads(proc([NODE,'bridge.cjs'],cwd=t,raw=canonical({'goal':goal,'roots':[str(pathlib.Path(r).absolute()) for r in roots]})))
def oracle(roots):
    # Independent classical hash-and-group oracle, used only on controlled fixtures.
    groups={}
    for i,d in enumerate(roots):
        for p in sorted(d.rglob('*')):
            if p.is_file():
                b=p.read_bytes();h=sha(b)
                groups.setdefault((h,len(b)),[]).append({'where':f'Drive-{i+1} / '+p.relative_to(d).as_posix(),'state':'FRESH_BYTES'})
    return [{'sha256':h,'bytes':n,'locations':sorted(v,key=lambda x:x['where']),'no_deletion':True} for (h,n),v in sorted(groups.items()) if len(v)>1]
def heldouts(b):
    checks=[]
    with tempfile.TemporaryDirectory(prefix='relief-review-') as d:
        r=pathlib.Path(d);a=r/'A';z=r/'B';a.mkdir();z.mkdir();(a/'nested').mkdir()
        # independently held suite, different from donor original same-string pair.
        for p,raw in [(a/'a.txt',b'\x00\xff\x11'),(a/'nested'/'different.bin',b'\x00\xff\x12'),(z/'é-copy.bin',b'\x00\xff\x11'),(a/'empty.dat',b''),(z/'empty.dat',b''),(a/'nested'/'a.txt',b'other'),(z/'unique.txt',b'one')]:p.write_bytes(raw)
        expect=oracle([a,z]);r1=execute_bytes(b,[a,z]);need(r1['duplicates']==expect and r1['scanned']==7,'HOLD independent multi-root challenge')
        checks.append('binary and empty duplicates; nested names; equal-size nonduplicate; two selected roots')
        need(execute_bytes(b,[a])['duplicates']==oracle([a]),'HOLD one-volume challenge')
        checks.append('single root independent oracle')
        for label,roots in [('missing root',[a,r/'not-mounted']),('overlap',[a,a/'nested'])]:
            try:execute_bytes(b,roots)
            except ValueError:checks.append(label+' refused')
            else:raise ValueError('HOLD missing refusal '+label)
        (a/'link').symlink_to(z/'unique.txt')
        try:execute_bytes(b,[a])
        except ValueError:checks.append('uninspected symlink refused')
        else:raise ValueError('HOLD symlink accepted')
        (a/'link').unlink()
        need(oracle([a,z])==expect,'HOLD fixture bytes changed')
        checks.append('no source changes')
    return {'schema':'watchman.independent-review/v1','artifact_sha256':sha(b),'checks':checks,'independent_oracle':'Python direct hashlib and path grouping','scope':'fresh readable ordinary files','result':'PASS','authority':'none','activation':False}
def prepare(home,confirm):
    need(confirm is True,'HOLD explicit local preparation required')
    home=pathlib.Path(home).absolute()
    with tempfile.TemporaryDirectory(prefix='relief-recovery-') as d:
        w=pathlib.Path(d);source=w/'source';source.mkdir()
        history=recover(source,w);sh=shed(home,source);build=sh.prepare('001');rid=build['id'];_,b=sh.check(rid)
        # Independent checks read a checked inactive artifact. No automatic activation.
        review=heldouts(b)
        verdict={'build':build,'review':review,'recovery':history,'active_before_admission':sh.state()['active']}
        dest=home/('review-'+rid+'.json')
        if dest.exists():need(read(dest)['review']==review,'HOLD existing review mismatch')
        else:write(dest,verdict)
        return verdict
def admit(home,rid,confirm):
    need(confirm is True,'HOLD explicit local admission required')
    sh=shed(home);rec,b=sh.check(rid)
    re=read(pathlib.Path(home)/('review-'+rid+'.json'))
    need(re['build']['id']==rid and re['review']==heldouts(b),'HOLD review mismatch')
    return sh.activate(rid,None,confirm)
def execute(home,roots,goal='duplicates'):
    need(goal=='duplicates','HOLD only fresh duplicate scope; no remembered drives')
    return execute_bytes(shed(home).artifact(),roots,goal)
def withdraw(home,rid,confirm):
    return shed(home).withdraw(rid,confirm)
def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--home',required=True,type=pathlib.Path);s=a.add_subparsers(dest='op',required=True)
    p=s.add_parser('prepare');p.add_argument('--confirm',action='store_true')
    p=s.add_parser('admit');p.add_argument('id');p.add_argument('--confirm',action='store_true')
    s.add_parser('status')
    p=s.add_parser('scan');p.add_argument('--folder',action='append',required=True);p.add_argument('--goal',default='duplicates');p.add_argument('--out',type=pathlib.Path)
    p=s.add_parser('withdraw');p.add_argument('id');p.add_argument('--confirm',action='store_true')
    q=a.parse_args()
    if q.op=='prepare':r=prepare(q.home,q.confirm)
    elif q.op=='admit':r=admit(q.home,q.id,q.confirm)
    elif q.op=='status':r=shed(q.home).state()
    elif q.op=='withdraw':r=withdraw(q.home,q.id,q.confirm)
    else:
        roots=[pathlib.Path(x).resolve(strict=True) for x in q.folder]
        # Resolution for safe output checks only; pass original user-selected paths to node for link validation.
        need(not any(q.home.resolve().is_relative_to(x) for x in roots),'HOLD registry inside selected files')
        if q.out:need(not any(q.out.resolve().is_relative_to(x) for x in roots),'HOLD report inside selected files')
        r=execute(q.home,q.folder,q.goal)
        if q.out:write(q.out,r)
    print(json.dumps(r,ensure_ascii=False,indent=2))
if __name__=='__main__':
    try:main()
    except (ValueError,OSError,KeyError,TypeError,subprocess.TimeoutExpired) as e:raise SystemExit(str(e))
