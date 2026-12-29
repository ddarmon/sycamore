"""Vector rules without a starting value, against exact runs with 2-vectors."""
import sys, random, time, re; sys.path[:0]=['tests','.']
import quick
from fractions import Fraction as Q
seed=int(sys.argv[1]); LIM=float(sys.argv[2]); R=random.Random(seed); T0=time.time(); cnt={}
def note(k): cnt[k]=cnt.get(k,0)+1
def sh(k): return 't' if k==0 else f't{k:+d}'
B=lambda n:rf'\mathbf{{{n}}}'
add=lambda a,b,s=1:[x+s*y for x,y in zip(a,b)]
mv=lambda M,a:[sum(M[i][j]*a[j] for j in range(2)) for i in range(2)]
sc=lambda c,a:[c*x for x in a]
OPS=[('',lambda V,a:a),(r'\beta ',lambda V,a:sc(V('b',0),a)),(B('A'),lambda V,a:mv(V('A',0),a)),(r'\left(\mathbf{I}-\eta\mathbf{A}\right)',lambda V,a:add(a,sc(V('e',0),mv(V('A',0),a)),-1)),(r'\mathbf{A}^T',lambda V,a:mv([list(r) for r in zip(*V('A',0))],a))]
class E:
    def __init__(s,l,f): s.l,s.f=l,f
def ref(n,o): return E(f'{B(n)}_{{{sh(o)}}}',lambda V,t:V(n,t+o))
def term(e):
    o,f=R.choice(OPS); return E(o+e.l,lambda V,t:f(V,e.f(V,t)))
def total(ts):
    ss=[R.choice([1,1,-1]) for _ in ts]; ss[0]=1
    def g(V,t):
        out=[Q(0),Q(0)]
        for s,x in zip(ss,ts): out=add(out,x.f(V,t),s)
        return out
    return E(''.join(('+' if s>0 else '-')*bool(i)+x.l for i,(s,x) in enumerate(zip(ss,ts))),g)
def moved(l,o): return re.sub(r'_\{t([+-]\d+)?\}',lambda m:f'_{{{sh(int(m[1] or 0)+o)}}}',l)
while time.time()-T0<LIM:
    names=R.sample(['w','v'],R.choice([1,2,2])); rules={}; same=R.choice([0,1])
    lines=[r'\mathbf{A}\in\mathbb{R}^{d\times d}',r'\mathbf{b}\in\mathbb{R}^d',r'\mathbf{g}_t\in\mathbb{R}^d']+[rf'{B(n)}_t\in\mathbb{{R}}^d' if R.random()<.6 else rf'{B(n)}\in\mathbb{{R}}^d' for n in names]
    m=len(lines)
    for i,n in enumerate(names):
        s=same if R.random()<.7 else 1-same
        ts=[term(ref(n,s-1))]+[term(R.choice([ref('g',R.choice([0,s])),E(B('b'),lambda V,t:V('B',0))]+[ref(q,min(s,rules[q][0]) if q in rules else s-1) for q in names if q!=n]*2)) for _ in range(R.choice([1,2]))]
        rules[n]=(s,total(ts)); lines.append(f'{B(n)}_{{{sh(s)}}}:={rules[n][1].l}')
    cl=[]
    for _ in range(3):
        n=R.choice(names); s,e=rules[n]; o=R.choice([0,1]); slip=R.random()<.45; k=R.randrange(3)
        x=ref(n,s+o); rhs=E(moved(e.l,o),lambda V,t,e=e,o=o:e.f(V,t+o))
        if k==0: l,f=f'{x.l}={rhs.l}',lambda V,t,x=x,rhs=rhs:add(x.f(V,t),rhs.f(V,t),-1)
        elif k==1: l,f=rf'{x.l}-\mathbf{{b}}={rhs.l}-\mathbf{{b}}',lambda V,t,x=x,rhs=rhs:add(x.f(V,t),rhs.f(V,t),-1)
        else: l,f=rf'\mathbf{{A}}{x.l}=\mathbf{{A}}\left({rhs.l}\right)',lambda V,t,x=x,rhs=rhs:mv(V('A',0),add(x.f(V,t),rhs.f(V,t),-1))
        if slip:
            h=R.choice([ref('g',o),E(B('b'),lambda V,t:V('B',0)),ref(n,s+o-1)]); l+='+'+h.l; g0=f; f=lambda V,t,g0=g0,h=h:add(g0(V,t),h.f(V,t),-1)
        cl.append((l,f))
    def world(r,A):
        g={}; q=lambda:Q(r.randint(-5,5),r.choice([1,2])); c={'b':q(),'e':q(),'A':[[q(),q()],[q(),q()]],'B':[q(),q()]}
        def V(n,t):
            if n in c: return c[n]
            if n=='g' or t<=A: return g.setdefault((n,t),[q(),q()])
            if (n,t) not in g: g[n,t]=rules[n][1].f(V,t-rules[n][0])
            return g[n,t]
        return V
    got=quick.run(lines+[c[0] for c in cl]); note('sheet')
    if any('CRASH' in g or 'JUPYTER' in g or 'mistake in' in g for g in got): print('***CRASH',lines,[g for g in got if 'CRASH' in g or 'JUPYTER' in g or 'mistake in' in g][0][:300],flush=True)
    for (l,f),g in zip(cl,got[len(lines):]):
        if g.startswith(('REF','ERR','NO')): note('refused '+g[:60]); continue
        want=all(f(world(random.Random(99*r),3),6)==[0,0] for r in range(6))
        note(g)
        if g in('true','false') and (g=='true')!=want: print('*** WRONG',lines,l,'app',g,'truth',want,flush=True)
print(seed,cnt)
