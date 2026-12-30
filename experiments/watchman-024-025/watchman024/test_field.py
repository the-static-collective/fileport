"""Check the standalone count desk's core against the native comparator."""
import json,sys,pathlib,subprocess,re,itertools
import watch as W
R=W.R
s=W.read(R/'fixtures/inventory-scope.json')
cases=[];expected=[]
states=[('unknown',None)]+[('observed',n) for n in (0,1,5,6,10,100,1000000)]
for a,b,has_dep in itertools.product(states,states,[False,True]):
    spec={**s,'decisions':s['decisions'] if has_dep else []}
    before={'id':'stock','state':a[0],'value':a[1],'basis':'fictional before'}
    after={'id':'stock','state':b[0],'value':b[1],'basis':'fictional after'}
    old=W.freeze(spec,[before],'earlier','2026-12-30T10:00:00Z')
    new=W.freeze(spec,[after],'later','2026-12-30T11:00:00Z')
    out=W.compare(spec,old,new)['changes'][0]
    cases.append([{k:v for k,v in before.items() if k!='id'},{k:v for k,v in after.items() if k!='id'},['lesson'] if has_dep else []])
    expected.append([out['status'],out['advisory']])
script="""const W=require('./field-core.js'),assert=require('node:assert/strict');let s='';process.stdin.on('data',c=>s+=c);process.stdin.on('end',()=>{assert.throws(()=>W.row('unknown',6,'x'));assert.throws(()=>W.row('observed',-1,'x'));assert.throws(()=>W.row('observed',2,' '));const x=JSON.parse(s).map(([a,b,d])=>{const r=W.judge(a,b,d);return [r.status,r.advisory]});console.log(JSON.stringify(x));});"""
p=subprocess.run(['node','-e',script],input=json.dumps(cases),capture_output=True,text=True,cwd=R,check=True)
assert json.loads(p.stdout)==expected
html=(R/'WATCHMAN-024-The-Living-Witness.html').read_text()
assert (R/'field-core.js').read_text() in html
for block in re.findall(r'<script>(.*?)</script>',html,re.S):subprocess.run(['node','--check','-'],input=block,text=True,check=True,capture_output=True)
from html.parser import HTMLParser
class P(HTMLParser):
 def handle_starttag(self,tag,attrs):assert not any(k in ['src','href','action'] and v and v.startswith(('http:','https:','//')) for k,v in attrs)
P().feed(html)
q={'matched_js_python_count_cases':len(cases),'negative_controls':3,'script_syntax':True,'no_external_asset_links':True,'full_browser_ui':'NOT_RUN','actual_human_use':'OUTSTANDING'}
print(q)
