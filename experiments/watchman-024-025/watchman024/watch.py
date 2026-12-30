"""WATCHMAN 024: bounded local witness, comparison and correction proposals.
No network, writes to watched directories, automatic repairs, or claims of intent.
"""
from __future__ import annotations
import argparse, datetime as D, hashlib, json, os, pathlib, re, stat, sys
R=pathlib.Path(__file__).resolve().parent
def req(c,m):
    if not c:raise ValueError(m)
def now():return D.datetime.now(D.timezone.utc).isoformat(timespec='microseconds').replace('+00:00','Z')
def time(t):return D.datetime.fromisoformat(t.replace('Z','+00:00'))
def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def digest(v):return 'sha256:'+hashlib.sha256(canonical(v)).hexdigest()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
    p=pathlib.Path(p);req(p.stat().st_size<=2_000_000,'HOLD input too large')
    def pairs(xs):
        d={}
        for k,v in xs:req(k not in d,'HOLD duplicate JSON key');d[k]=v
        return d
    return json.loads(p.read_text(encoding='utf8'),object_pairs_hook=pairs,parse_constant=lambda x:(_ for _ in ()).throw(ValueError('HOLD nonfinite')))
def write(p,v):
    with pathlib.Path(p).open('x',encoding='utf8') as f:json.dump(v,f,indent=2,ensure_ascii=False)
def verify_donors():
    for d in read(R/'GIT-DONORS.json'):
        p=R/d['file']; b=p.read_bytes()
        req(hashlib.sha256(b).hexdigest()==d['sha256'] and hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==d['blob'],'HOLD changed source '+d['file'])
    # Historical ancestry remains private; only executable donor bytes are needed here.
verify_donors()
sys.path[:0]=[str(R/'native/alex'),str(R/'native/3rdi/skills/3rdi/scripts'),str(R/'native/graph'),str(R/'native/motif')]
from alex_runtime.dialogic_trace import evaluate_source_question,evaluate_model_delta
from three_rdi import compile_cut
from scripts.fg_core import validate_packet
from scripts.fg_ops import rehash_packet,neighbors
from foundry import Planner,Task,Instrument,Capability,Literal

ID=re.compile(r'^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,80}$')
HEX=re.compile(r'^sha256:[a-f0-9]{64}$')
def ident(x):return type(x) is str and ID.fullmatch(x)
def exact(x,keys):return type(x) is dict and set(x)==set(keys.split())
def safe_rel(s):
    req(type(s) is str and 0<len(s)<240 and '\\' not in s and ':' not in s,'HOLD invalid path')
    p=pathlib.PurePosixPath(s)
    req(not p.is_absolute() and '..' not in p.parts and p.as_posix()==s and s!='.','HOLD invalid path')
    return p
def validate_spec(s):
    req(exact(s,'schema id label marker subjects decisions') and s['schema']=='watchman.scope/v1' and ident(s['id']) and type(s['label']) is str and 0<len(s['label'])<=120,'HOLD scope')
    if s['marker'] is not None:
        m=s['marker'];req(exact(m,'path sha256') and type(m['sha256']) is str and HEX.fullmatch(m['sha256']),'HOLD marker')
        safe_rel(m['path'])
    req(type(s['subjects']) is list and 1<=len(s['subjects'])<=64 and type(s['decisions']) is list and len(s['decisions'])<=64,'HOLD scope bounds')
    names=set()
    for x in s['subjects']:
        req(exact(x,'id label kind unit locator') and ident(x['id']) and x['id'] not in names and type(x['label']) is str and 0<len(x['label'])<=120,'HOLD subject')
        req(x['kind'] in ('file','count') and type(x['unit']) is str and 0<len(x['unit'])<=64,'HOLD subject type')
        if x['kind']=='file':safe_rel(x['locator']);req(x['unit']=='sha256','HOLD file unit')
        else:req(x['locator'] is None,'HOLD count locator')
        names.add(x['id'])
    edges={}
    for d in s['decisions']:
        req(exact(d,'id label depends_on') and ident(d['id']) and d['id'] not in names and type(d['label']) is str and 0<len(d['label'])<=120,'HOLD decision')
        req(type(d['depends_on']) is list and 0<len(d['depends_on'])<=64 and all(ident(x) for x in d['depends_on']) and len(set(d['depends_on']))==len(d['depends_on']),'HOLD dependencies')
        names.add(d['id']);edges[d['id']]=d['depends_on']
    def walk(k,path):
        req(k in names and k not in path,'HOLD unknown or cyclic dependency')
        for parent in edges.get(k,[]):walk(parent,path|{k})
    for k in edges:walk(k,set())
    return s
def sample_path(root,loc):
    """Selected exact relative path only; never follows symlinks, streams or directories."""
    p=root
    for part in safe_rel(loc).parts:
        p=p/part
        try:info=p.lstat()
        except FileNotFoundError:return {'state':'absent','value':None,'basis':'selected path absent under checked scope'}
        except OSError:return {'state':'unknown','value':None,'basis':'path not readable'}
        if stat.S_ISLNK(info.st_mode):return {'state':'unknown','value':None,'basis':'symlink outside inspected scope'}
    try:
        if not stat.S_ISREG(info.st_mode) or info.st_size>32_000_000:return {'state':'unknown','value':None,'basis':'not a bounded regular file'}
        flags=os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0)
        fd=os.open(p,flags)
        with os.fdopen(fd,'rb') as f:
            a=os.fstat(f.fileno());req(stat.S_ISREG(a.st_mode) and a.st_size<=32_000_000,'HOLD unstable file')
            h=hashlib.sha256();total=0
            for b in iter(lambda:f.read(65536),b''):
                total+=len(b);req(total<=32_000_000,'HOLD growing file');h.update(b)
            z=os.fstat(f.fileno())
        end=p.lstat()
        if (a.st_ino,a.st_dev,a.st_size,a.st_mtime_ns)!=(z.st_ino,z.st_dev,z.st_size,z.st_mtime_ns) or (z.st_ino,z.st_dev,z.st_mtime_ns)!=(end.st_ino,end.st_dev,end.st_mtime_ns) or total!=a.st_size:return {'state':'unknown','value':None,'basis':'unstable read'}
        return {'state':'observed','value':'sha256:'+h.hexdigest(),'basis':'selected file bytes, hash only'}
    except (OSError,ValueError):return {'state':'unknown','value':None,'basis':'read failed or changed during observation'}
def freeze(s,rows,observer,observed_at=None):
    validate_spec(s);req(ident(observer),'HOLD observer label')
    observed_at=observed_at or now();req(time(observed_at).tzinfo is not None,'HOLD time zone')
    expect={x['id']:x for x in s['subjects']}
    req(type(rows) is list and len(rows)==len(expect),'HOLD incomplete snapshot')
    seen=set()
    for o in rows:
        req(exact(o,'id state value basis') and o['id'] in expect and o['id'] not in seen and o['state'] in ('observed','absent','unknown') and type(o['basis']) is str and 0<len(o['basis'])<=200,'HOLD observation')
        seen.add(o['id']);x=expect[o['id']]
        if o['state']=='observed':
            if x['kind']=='file':req(type(o['value']) is str and HEX.fullmatch(o['value']),'HOLD file digest')
            else:req(type(o['value']) is int and 0<=o['value']<=1_000_000,'HOLD count')
        else:req(o['value'] is None,'HOLD no value without observation')
    v={'schema':'watchman.snapshot/v1','scope':digest(s),'observer':observer,'observed_at':observed_at,'rows':sorted(rows,key=lambda x:x['id']),'authority':'none'}
    return {**v,'id':digest(v)}
def scan(s,root,observer):
    validate_spec(s);root=pathlib.Path(root)
    checked=root.is_dir() and not root.is_symlink() and s['marker'] is not None
    if checked:
        m=sample_path(root,s['marker']['path']);checked=m['state']=='observed' and m['value']==s['marker']['sha256']
    rows=[]
    for x in s['subjects']:
        o=sample_path(root,x['locator']) if checked and x['kind']=='file' else {'state':'unknown','value':None,'basis':'scope marker or applicable sensor not verified'}
        rows.append({'id':x['id'],**o})
    return freeze(s,rows,observer)
def verify_snapshot(s,p):
    req(exact(p,'schema scope observer observed_at rows authority id') and p==freeze(s,p['rows'],p['observer'],p['observed_at']),'HOLD snapshot altered or scope mismatch')
    return {x['id']:x for x in p['rows']}
def downstream(s,k):
    known={k};out=set()
    while True:
        new={d['id'] for d in s['decisions'] if set(d['depends_on'])&known}-known
        if not new:return sorted(out)
        known|=new;out|=new
def question(s,k,reason):
    # Candidate finite direct checks, no hypothetical measurements treated as fact.
    variables=('scope_reachable','same_subject','current_value_verified')
    t=Task('Re-establish comparability',Instrument(variables,can_pair=False,source_ref='watchman:declared-direct-human-or-local-file-checks'),(Capability('comparability',tuple(Literal(v,1) for v in variables),1),),6)
    p=Planner(t);proposal=p.choose(p.root,6,'DIRECT_OPTIMAL')
    selected=proposal['query'].tests[0].variable if proposal['query'] else None
    prompts={'scope_reachable':'Can we reopen the intended source in the declared scope?','same_subject':'Do both records refer to the same subject and units?','current_value_verified':'Can we independently recheck the current value?'}
    # An unavailable source has a direct discriminator and does not need a model guess.
    text=prompts['scope_reachable'] if reason=='UNKNOWN' else prompts.get(selected,'Can we recheck the evidence?')
    q=evaluate_source_question({'schema':'alex.source-question/v0','question_id':'check-'+k,'target_ref':'local:'+k,'target_identity_status':'UNKNOWN','derived_from_claim_ids':[k],'exact_question':text,'leading_risk':'UNASSESSED','channel':'LOCAL','visibility':'PRIVATE','publication_permission':'NO','status':'DRAFT'})
    req(q['disposition']=='ACCEPT','HOLD native question rejected')
    return {'question':q['receipt'],'motif':{'candidate':selected,'proposals':proposal['proposals'],'scope':'finite hypothetical model; no observations made'},'not_sent':True}
def compare(s,old,new):
    a=verify_snapshot(s,old);b=verify_snapshot(s,new)
    req(time(old['observed_at'])<=time(new['observed_at']),'HOLD reversed chronology')
    changes=[]
    for x in s['subjects']:
        k=x['id'];before,after=a[k],b[k]
        if 'unknown' in (before['state'],after['state']):status='UNKNOWN'
        elif (before['state'],before['value'])==(after['state'],after['value']):status='UNCHANGED'
        elif after['state']=='absent':status='ABSENT_AT_CHECK'
        elif before['state']=='absent':status='NEWLY_OBSERVED'
        else:status='CHANGED'
        impact=downstream(s,k)
        advisory=('NO_CHANGE' if status=='UNCHANGED' else 'HOLD_INCOMPLETE_EVIDENCE' if status=='UNKNOWN' else 'RECHECK_DECLARED_DEPENDENTS' if impact else 'CHANGE_OUTSIDE_DECLARED_DEPENDENCIES')
        changes.append({'id':k,'label':x['label'],'status':status,'before':before,'after':after,'declared_dependents':impact,'advisory':advisory,'question':question(s,k,status) if status!='UNCHANGED' and (impact or status=='UNKNOWN') else None})
    return {'schema':'watchman.comparison/v1','scope':digest(s),'before':old['id'],'after':new['id'],'compared_at':now(),'changes':changes,'authority':'none','limit':'Declared dependencies only; change is not wrongdoing, absence at check is not proof of deletion, no automatic repair.'}
def projection(old,new,received_at):
    # Explicit exposures record the simulated reception ledger, not mental state.
    field={'schema':'3rdi.field/v0','field_id':'watchman-projection','source_refs':[old['id'],new['id']],'occurrences':[{'id':'old','occurred_at':old['observed_at'],'source_refs':[old['id']]},{'id':'later','occurred_at':new['observed_at'],'source_refs':[new['id']]}],
      'exposures':[{'id':'old-operator','occurrence_id':'old','observer':'operator','layer':'private','available_from':old['observed_at'],'evidence_refs':[old['id']]},{'id':'new-operator','occurrence_id':'later','observer':'operator','layer':'private','available_from':received_at,'evidence_refs':[new['id']]}],
      'cuts':[{'id':'before-report','observer':'operator','mode':'historical','focus_at':new['observed_at'],'known_at':new['observed_at'],'audience_layers':['private']},{'id':'after-report','observer':'operator','mode':'historical','focus_at':received_at,'known_at':received_at,'audience_layers':['private']}]}
    return {k:compile_cut(field,k) for k in ('before-report','after-report')}
def graph_packet(s,comparison):
    # Local graph. Source pointers/digests, never raw file data. Labels are user
    # supplied and can be private, so no automatic publication.
    source={'id':'s','source_class':'specimen-receipt','locator':{'system':'watchman','container':'local report','coordinate':'comparison','revision':digest(comparison),'resolution':'exact comparison digest'},'observed_at':comparison['compared_at'],'acquisition':'local bounded pair','digest':digest(comparison),'access':'private','export':'pointer-only','redaction':'source values stay in local report','authority':'source-local'}
    nodes=[{'id':x['id'],'label':x['label'],'kind':'artifact','status':'observed' if x['status']=='UNCHANGED' else 'unresolved','source_ids':['s']} for x in comparison['changes']]
    nodes += [{'id':d['id'],'label':d['label'],'kind':'claim','status':'proposed','source_ids':['s']} for d in s['decisions']]
    links=[{'id':f'link-{i}-{j}','from':dep,'to':d['id'],'verb':'connects','qualifier':'declared dependency; review only','status':'proposed','source_ids':['s'],'authority':'none'} for i,d in enumerate(s['decisions']) for j,dep in enumerate(d['depends_on'])]
    p={'schema':'free-graph.packet/v0','purpose':'Local Watchman dependency review','modes':['seed'],'scope':{'task':'local correction inquiry','worlds':[s['id']]},'task_world_cut':{'status':'sufficient','selected_ids':['s']+[x['id'] for x in nodes+links],'owner_head_source_ids':[],'omitted':[],'rationale':'Declared relations only, no authority transfer'},'sources':[source],'nodes':nodes,'links':links,'residual_fog':['No claim of complete dependencies or wrongdoing'],'non_imports':['Raw private file contents','unverified authority']}
    return rehash_packet(p,stamp=True)
def delta(old,report,returned,changed,retested):
    r=evaluate_model_delta({'schema':'alex.model-delta/v0','delta_id':'watchman-return','pre_response_model_ref':old['id'],'response_ref':digest(report),'post_response_model_ref':returned['id'],'changed_claims':changed,'unchanged_claims':[],'killed_claims':[],'new_questions':[],'new_source_paths':[],'response_dependent_claims':[],'independently_retested_claims':retested,'residual_disagreement':[]})
    req(r['disposition']=='ACCEPT','HOLD native delta')
    return r['receipt']
def clocks(events):
    keys=('observed','reported','examined','corrected','restored')
    out={}
    for i,label in enumerate(('speech','reception','correction','restoration')):
        a,b=(events.get(keys[i]),events.get(keys[i+1]))
        out[label]={'seconds':(time(b)-time(a)).total_seconds() if a and b else None,'from':a,'to':b,'status':'MEASURED_LOCAL_INTERVAL' if a and b else 'UNKNOWN'}
        req(out[label]['seconds'] is None or out[label]['seconds']>=0,'HOLD reversed clock')
    return out
def main():
    p=argparse.ArgumentParser(description=__doc__);sp=p.add_subparsers(dest='op',required=True)
    z=sp.add_parser('init-files');z.add_argument('root');z.add_argument('marker');z.add_argument('output');z.add_argument('--file',action='append',required=True);z.add_argument('--label',default='Selected local files')
    z=sp.add_parser('scan');z.add_argument('scope');z.add_argument('root');z.add_argument('output');z.add_argument('--observer',default='local-owner')
    z=sp.add_parser('record');z.add_argument('scope');z.add_argument('rows');z.add_argument('output');z.add_argument('--observer',default='local-owner')
    z=sp.add_parser('compare');z.add_argument('scope');z.add_argument('old');z.add_argument('new');z.add_argument('output');z.add_argument('--graph')
    a=p.parse_args()
    if a.op=='init-files':
        root=pathlib.Path(a.root);req(root.is_dir() and not root.is_symlink(),'HOLD root unavailable')
        marker=sample_path(root,a.marker);req(marker['state']=='observed','HOLD anchor not readable')
        req(1<=len(a.file)<=64 and len(set(a.file))==len(a.file) and a.marker not in a.file,'HOLD choose distinct files; anchor separate')
        v={'schema':'watchman.scope/v1','id':'selected-local-files','label':a.label,'marker':{'path':a.marker,'sha256':marker['value']},'subjects':[{'id':f'file-{i+1}','label':x,'kind':'file','unit':'sha256','locator':x} for i,x in enumerate(a.file)],'decisions':[]}
        validate_spec(v);write(a.output,v);print('Saved selected file scope. Add only known declared dependencies if useful.');return
    s=read(a.scope)
    if a.op=='scan':v=scan(s,a.root,a.observer)
    elif a.op=='record':v=freeze(s,read(a.rows),a.observer)
    else:
        v=compare(s,read(a.old),read(a.new))
        if a.graph:write(a.graph,graph_packet(s,v))
    write(a.output,v);print('Saved local '+a.op+' receipt. No watched files changed.')
if __name__=='__main__':
    try:main()
    except (ValueError,OSError,KeyError,TypeError) as e:raise SystemExit('HOLD: '+str(e))
