import json,pathlib,re,subprocess,tempfile,hashlib
import relief as F
from html.parser import HTMLParser
r=F.R
html=(r/'Fileport-Relief-025.html').read_text()
blocks=re.findall(r'<script>(.*?)</script>',html,re.S)
assert len(blocks)==3
# Exact original native source (newline normalization is absent in LF source).
original=blocks[0].encode()
assert hashlib.sha1(b'blob '+str(len(original)).encode()+b'\0'+original).hexdigest()=='b9dbaaf981bf2f71cde97d5308759efa423d6b43'
for block in blocks:subprocess.run([str(F.NODE),'--check','-'],input=block.encode(),capture_output=True,check=True)
class Check(HTMLParser):
 def handle_starttag(self,tag,attrs):assert not any(k in ('src','href','action') and v and v.startswith(('http:','https:','//')) for k,v in attrs)
Check().feed(html)
with tempfile.TemporaryDirectory() as d:
 p=pathlib.Path(d);(p/'native.cjs').write_bytes(original);(p/'adapter.cjs').write_text(blocks[1])
 code="""const assert=require('node:assert/strict'),L=require('./native.cjs'),A=require('./adapter.cjs'),crypto=require('node:crypto');
 const f=(n,b,rel='')=>({name:n,webkitRelativePath:rel,size:b.length,arrayBuffer:async()=>Uint8Array.from(b).buffer});
 (async()=>{let a=[f('copy.bin',[1,2]),f('not-copy.bin',[1,3]),f('empty',[])],b=[f('same.bin',[1,2]),f('empty',[])];
 let r=await A.scan(L,[a,b],crypto.webcrypto.subtle);assert.equal(r.selected_count,5);assert.equal(r.groups.length,2);assert.deepEqual(r.groups.find(x=>x.bytes===2).locations,['Group-1/copy.bin','Group-2/same.bin']);assert.deepEqual(r.groups.find(x=>x.bytes===0).locations,['Group-1/empty','Group-2/empty']);
 let c=await A.scan(L,[[f('a',[3],'dir/nested/a'),f('b',[3],'dir/b')]],crypto.webcrypto.subtle);assert.deepEqual(c.groups[0].locations,['Group-1/b','Group-1/nested/a']);
 await assert.rejects(()=>A.scan(L,[[f('same',[1]),f('same',[2])]],crypto.webcrypto.subtle));
 await assert.rejects(()=>A.scan(L,[[]],crypto.webcrypto.subtle));
 await assert.rejects(()=>A.scan(L,[a],null));
 await assert.rejects(()=>A.scan(L,[[{...f('bad',[1]),size:2}]],crypto.webcrypto.subtle));
 console.log('PASS binary/empty duplicate grouping, relative paths, 4 refusal controls');})().catch(e=>{console.error(e);process.exit(1)})"""
 x=subprocess.run([str(F.NODE),'-e',code],cwd=p,capture_output=True,text=True,check=True);print(x.stdout)
receipt={'native_blob_exact':True,'browser_core_node':'PASS','cases':['binary group','empty group','nested paths','duplicate path refused','empty selection refused','unavailable crypto refused','changed file refused'],'remote_assets':0,'script_syntax':True,'full_browser_ui':'NOT_RUN','human_device':'OUTSTANDING'}
print(receipt)
