"""Is the displayed formula of a sum over vectors equal to what was typed? The display is typed again and compared, with d and n apart and equal."""
import sys, random, time; sys.path[:0]=['tests','.']
import quick, re
fix=lambda g: re.sub(r'(?<![a-z])\{(\\?[a-zA-Z]+)\}_',r'\1_',g)
seed,secs=int(sys.argv[1]),float(sys.argv[2]); R=random.Random(seed); T0=time.time(); cnt={}
def num(i,free):
    """A number with the counter i."""
    x=rf'\mathbf{{x}}_{i}'
    o=[f'y_{i}',f'z_{i}',rf'(\mathbf{{w}}^T{x})',rf'({x}^T\mathbf{{u}})',rf'(y_{i}-\mathbf{{w}}^T{x})',rf'e^{{\mathbf{{w}}^T{x}}}',rf'(\mathbf{{w}}^T\mathbf{{A}}{x})',rf'y_{i}^2',f'c_{i}',rf'\mathbf{{c}}^T{x}']
    if free: o+=[rf'({x}^T\mathbf{{x}}_{free})',f'y_{free}',rf'(\mathbf{{x}}_{free}^T\mathbf{{w}})']
    return R.choice(o)
def vec(i,free):
    x=rf'\mathbf{{x}}_{i}'; o=[x]*4+[rf'\mathbf{{A}}{x}',rf'({x}-\mathbf{{w}})']
    if free: o+=[rf'({x}-\mathbf{{x}}_{free})']
    return R.choice(o)
def expr():
    k=R.randrange(9); i=R.choice('ijk'); free=R.choice([None,None]+[c for c in 'ijk' if c!=i]); n=R.choice('nnnm'); s=rf'\sum_{{{i}=1}}^{{{n}}}'
    a=num(i,free); b=num(i,free) if R.random()<.4 else ''; j=next(c for c in 'jik' if c!=i and c!=free)
    m=R.choice('nm'); t=rf'\sum_{{{j}=1}}^{{{m}}}'
    if k<2: return s+a+(r'\cdot '+b if b else ''),'s'
    if k<4: return s+a+r'\cdot '+vec(i,free),'v'
    if k==4: return s+a+r'\cdot '+rf'\mathbf{{x}}_{i}\mathbf{{x}}_{i}^T','m'
    if k==5: return s+a+rf'\cdot \mathbf{{x}}_{i}\mathbf{{w}}^T','m'
    if k==6: return s+t+num(i,None)+r'\cdot '+num(j,None)+rf'\cdot \mathbf{{x}}_{i}^T\mathbf{{x}}_{j}','s'
    if k==7: return s+a+r'\cdot '+t+rf'(\mathbf{{x}}_{i}^T\mathbf{{x}}_{j}) '+num(j,None),'s'
    return rf'\nabla_{{\mathbf{{w}}}}'+s+R.choice([f'(y_{i}-\\mathbf{{w}}^T\\mathbf{{x}}_{i})^2',rf'\ln(1+e^{{\mathbf{{w}}^T\mathbf{{x}}_{i}}})',rf'y_{i}e^{{\mathbf{{w}}^T\mathbf{{x}}_{i}}}']),'v'
bad=0
while time.time()-T0<secs:
    d=R.choice(['d','d','n','m'])
    D=[rf'\mathbf{{x}}_i,\mathbf{{w}},\mathbf{{u}}\in\mathbb{{R}}^{d}',rf'\mathbf{{A}}\in\mathbb{{R}}^{{{d}\times {d}}}',rf'\mathbf{{c}}\in\mathbb{{R}}^{d}']
    D=D[:2]+([D[2]] if R.random()<.5 else [r'q:=1']); es=[expr()[0] for _ in range(8)]
    if D[2]==r'q:=1': es=[e.replace(r'\mathbf{c}',r'\mathbf{u}') for e in es]
    shown=[str(g) for g in quick.run(D+es)[3:]]
    pairs=[(e,g) for e,g in zip(es,shown) if not g.startswith(('ERR','REF'))]
    for e,g in zip(es,shown):
        if g.startswith(('ERR','REF')): cnt['no: '+g[:60]]=cnt.get('no: '+g[:60],0)+1
        if 'CRASH' in g or 'JUPYTER' in g or '\ue000' in g or '\ue002' in g: print('*** CRASH',D,e,g[:300],flush=True)
    got=quick.run(D+['('+e+')='+g for e,g in pairs])[3:]
    again=[k for k,((e,g),v) in enumerate(zip(pairs,got)) if str(v)!='true']
    if again and d=='d':
        more=quick.run(D+['n:=2','m:=3']+['('+pairs[k][0]+')='+fix(pairs[k][1]) for k in again])[5:]
        for k,v in zip(again,more): got[k]=str(v) if str(v) in('true','false') else str(got[k])+' // '+str(v); cnt['small sizes']=cnt.get('small sizes',0)+1
    for (e,g),v in zip(pairs,got):
        v=str(v); key=v if len(v)<8 else v[:60]
        if v!='true': key+=(' [stack]' if r'\cdots' in g else '')
        cnt[key]=cnt.get(key,0)+1
        if v=='false' or 'CRASH' in v or v!='true' and d=='d' and r'\cdots' not in g: print('***',D,'\n   ',e,'\n   ',g,'\n   ',v[:200],flush=True)
print(seed,sorted(cnt.items(),key=lambda t:-t[1])[:14])
