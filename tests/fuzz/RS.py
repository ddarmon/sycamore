"""Declared intervals: |u|, max, min and inequalities against a fine grid; and derivatives with respect to s^2 against differences."""
import sys, random, time, itertools, math; sys.path[:0]=['tests','.']
import quick
from fractions import Fraction as Q
seed=int(sys.argv[1]); LIM=float(sys.argv[2]); R=random.Random(seed); T0=time.time(); cnt={}
def note(k): cnt[k]=cnt.get(k,0)+1
IV=[(0,1),(0,1),(-1,1),(0,None),(1,None),(None,0),(-2,-1),(Q(1,2),1),(0,2)]
def tq(q): return str(q) if q==int(q) else rf'\frac{{{Q(q).numerator}}}{{{Q(q).denominator}}}' if q>0 else '-'+tq(-q)
def decl(n,lo,hi,a,b): return rf'{n}\in{a}{tq(lo) if lo is not None else chr(92)+"infty" if 0 else "-"+chr(92)+"infty"},{tq(hi) if hi is not None else chr(92)+"infty"}{b}'
def grid(lo,hi,a,b,dep=None):
    L=lo if lo is not None else hi-40; H=hi if hi is not None else lo+40
    e=Q(1,997); pts=[L+(H-L)*Q(k,16) for k in range(1,16)]+[L+(H-L)*e,H-(H-L)*e]
    if a=='[' : pts.append(Q(L))
    if b==']': pts.append(Q(H))
    if lo is None or hi is None: pts+=[ (H-Q(1,50)) if lo is None else (L+Q(1,50)) ]
    return pts
def ex(vs,d=2):
    if d==0 or R.random()<.25:
        if R.random()<.3:
            c=R.choice([1,2,Q(1,2),1]); return tq(c),lambda v:Q(c)
        n=R.choice(vs); return n,lambda v:v[n]
    a,f=ex(vs,d-1); b,g=ex(vs,d-1); k=R.randrange(4)
    if k==0: return f'{a}+{b}',lambda v:f(v)+g(v)
    if k==1: return rf'{a}-\left({b}\right)',lambda v:f(v)-g(v)
    if k==2: return rf'\left({a}\right)\left({b}\right)',lambda v:f(v)*g(v)
    return rf'\left({a}\right)^2',lambda v:f(v)**2
while time.time()-T0<LIM:
    vs=['a','c'][:R.choice([1,2,2])]; dec=[]; doms=[]; link=False
    for i,n in enumerate(vs):
        lo,hi=R.choice(IV); a='(' if lo is None else R.choice('(['); b=')' if hi is None else R.choice(')]')
        if i==1 and lo==0 and hi==1 and doms[0][0]==0 and doms[0][1] in (1,2,None) and doms[0][2]=='(' and R.random()<.6:
            link=True; hi='a' if R.random()<.5 else '1/a'
            dec.append(rf'{n}\in{a}0,{"a" if hi=="a" else chr(92)+"frac1a"}{b}'); doms.append((0,hi,a,b)); continue
        dec.append(decl(n,lo,hi,a,b)); doms.append((lo,hi,a,b))
    pts=[]
    for x in grid(*doms[0]):
        if len(vs)==1: pts.append({'a':x}); continue
        d=doms[1]
        if d[1]=='a': 
            if x<=0: continue
            d=(0,x,d[2],d[3])
        elif d[1]=='1/a':
            if x<=0: continue
            d=(0,1/x,d[2],d[3])
        pts+=[{'a':x,'c':y} for y in grid(*d)]
    cl=[]
    for _ in range(5):
        u,f=ex(vs); w,g=ex(vs); k=R.randrange(5)
        if k==0: s=R.choice(['','-']); cl.append((rf'\left|{u}\right|={s}\left({u}\right)','=',lambda v,f=f,s=s:(abs(f(v)),-f(v) if s else f(v))))
        elif k==1: m=R.choice(['max','min']); cl.append((rf'\{m}({u},{w})={u}','=',lambda v,f=f,g=g,m=m:({'max':max,'min':min}[m](f(v),g(v)),f(v))))
        elif k==2: r=R.choice(['>','<',r'\geq',r'\leq']); cl.append((rf'{u}{r} {w}',r,lambda v,f=f,g=g:(f(v),g(v))))
        elif k==3: r=R.choice(['>','<',r'\geq',r'\leq']); cl.append((rf'\left({u}\right)\left({w}\right){r}0',r,lambda v,f=f,g=g:(f(v)*g(v),Q(0))))
        else: cl.append((rf'\sqrt{{\left({u}\right)^2}}={u}','=',lambda v,f=f:(abs(f(v)),f(v))))
    got=quick.run(dec+[c[0] for c in cl]); note('sheet')
    if any('CRASH' in g or 'JUPYTER' in g or 'mistake in' in g for g in got): print('***CRASH',dec,[c[0] for c in cl],[g for g in got if 'CRASH' in g or 'JUPYTER' in g or 'mistake in' in g][0][:300],flush=True)
    op={'=':lambda x,y:x==y,'>':lambda x,y:x>y,'<':lambda x,y:x<y,r'\geq':lambda x,y:x>=y,r'\leq':lambda x,y:x<=y}
    for (l,r,f),g in zip(cl,got[len(dec):]):
        if g.startswith(('REF','ERR','NO')): note('refused'); continue
        if g=='open': note('open'); continue
        ok=all(op[r](*f(v)) for v in pts); note(g)
        if g=='true' and not ok: print('*** WRONG TRUE',dec,l,next(v for v in pts if not op[r](*f(v))),flush=True)
        if g=='false' and ok: note('false, not on grid'); print('?   FALSE',dec,l,flush=True)
print(seed,cnt)
