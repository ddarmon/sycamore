"""Rules without a starting value: claims about w_{t+j}, checked by running the rules in exact arithmetic from random values."""
import sys, random, time; sys.path[:0]=['tests','.']
import quick
from fractions import Fraction as Q
seed=int(sys.argv[1]); LIM=float(sys.argv[2]) if len(sys.argv)>2 else 100
R=random.Random(seed); T0=time.time(); cnt={}
def note(k): cnt[k]=cnt.get(k,0)+1
def sh(k): return 't' if k==0 else f't{k:+d}'
# value of name at integer time: env function V(name, time)
class E:
    def __init__(s,l,f): s.l,s.f=l,f
def lin(own,shift,others,depth=2):
    """right side of own_{t+shift} := ..., from own_{t+shift-1}, constants, g_t and other rules (of earlier rank at any time, of later rank only in the past)"""
    terms=[]
    base=E(f'{own}_{{{sh(shift-1)}}}',lambda V,t:V(own,t+shift-1))
    k=R.randrange(5)
    if k==0: terms.append(E(rf'{base.l}^2',lambda V,t:base.f(V,t)**2))
    elif k==1: terms.append(E(rf'\beta {base.l}',lambda V,t:V('b',0)*base.f(V,t)))
    elif k==2: terms.append(E(rf'\left(1-a\right){base.l}',lambda V,t:(1-V('a',0))*base.f(V,t)))
    else: terms.append(E(base.l,base.f))
    for _ in range(R.choice([1,1,2])):
        k=R.randrange(5); s=R.choice([1,-1,2])
        if k==0: q=E('a',lambda V,t:V('a',0))
        elif k==1: o=R.choice([0,shift]); q=E(f'g_{{{sh(o)}}}',lambda V,t,o=o:V('g',t+o))
        elif k==2: q=E(r'\beta a',lambda V,t:V('b',0)*V('a',0))
        elif others:
            n,latest=R.choice(others); o=latest-R.choice([0,0,1]) if latest is not None else shift-1
            o=min(o,shift) ; q=E(f'{n}_{{{sh(o)}}}',lambda V,t,n=n,o=o:V(n,t+o))
        else: q=E('t',lambda V,t:Q(t))
        terms.append(E(('+' if s>0 else '-')+('2\\cdot ' if s==2 else '')+q.l,lambda V,t,q=q,s=s:s*q.f(V,t)))
    return E(''.join(x.l for x in terms),lambda V,t:sum((x.f(V,t) for x in terms),Q(0)))
while time.time()-T0<LIM:
    names=R.sample(['w','v','m'],R.choice([1,2,2])); rules={}; lines=[]; pre=[rf'{n}_{R.choice("tk")}\in\mathbb{{R}}' for n in names if R.random()<.3]
    same=R.choice([0,1])
    for i,n in enumerate(names):
        shift=same if R.random()<.7 else 1-same
        oth=[(q,shift) for q in names[:i]]+[(q,None) for q in names[i+1:]]
        e=lin(n,shift,oth); rules[n]=(shift,e); lines.append(f'{n}_{{{sh(shift)}}}:={e.l}')
    lines=pre+lines
    if R.random()<.4:
        n=R.choice(names); e=R.choice([E(rf'{n}_t-a',lambda V,t,n=n:V(n,t)-V('a',0)),E(rf'{n}_t+{n}_{{t-1}}',lambda V,t,n=n:V(n,t)+V(n,t-1)),E(rf'2{n}_{{t+1}}',lambda V,t,n=n:2*V(n,t+1))])
        rules['e']=('plain',e); lines.append(f'e_t:={e.l}')
    def world(r):
        """values for all times from far back: the rule with random restarts at the anchor. Here the anchor is time A, found by the app; any A gives the same truth when values before are free."""
        c={'a':Q(r.randint(-4,4),r.choice([1,2])),'b':Q(r.randint(-3,3),r.choice([1,3]))}; g={}; memo={}
        def V(n,t):
            if n in c: return c[n]
            if n=='g': return g.setdefault(t,Q(r.randint(-5,5)))
            if n=='e': return rules['e'][1].f(V,t)
            if t<=A: return memo.setdefault((n,t),Q(r.randint(-5,5),r.choice([1,2])))
            if (n,t) not in memo: memo[n,t]=rules[n][1].f(V,t-rules[n][0])
            return memo[n,t]
        return V
    T=6
    pool=[n for n in rules]
    def expr():
        n=R.choice(pool); o=R.choice([0,1,1,2]); 
        return E(f'{n}_{{{sh(o)}}}',lambda V,t:V(n,t+o))
    cl=[]
    for _ in range(4):
        x=expr(); k=R.randrange(3)
        n=R.choice(pool)
        if k==0:   # the rule itself, written at another time, possibly with a slip
            n=R.choice([m for m in rules if m!='e']); s,e=rules[n]; o=R.choice([0,1]); 
            slip=R.random()<.45
            import re
            parts=re.split(r'(_\{t(?:[+-]\d+)?\}|_t)',e.l)
            body=''.join(f'_{{{sh(int(re.sub(r"[^0-9+-]","",q) or 0)+o)}}}' if re.fullmatch(r'_\{t([+-]\d+)?\}|_t',q) else re.sub(r'(?<![a-z\\])t(?![a-z])',f'(t{o:+d})' if o else 't',q) for q in parts)
            extra=R.choice(['+a','-g_t','+1']) if slip else ''
            ex=(lambda V,t:Q(0)) if not slip else {'+a':lambda V,t:V('a',0),'-g_t':lambda V,t:-V('g',t),'+1':lambda V,t:Q(1)}[extra]
            cl.append((f'{n}_{{{sh(s+o)}}}={body}{extra}',lambda V,t,n=n,s=s,o=o,e=e,ex=ex:V(n,t+s+o)-e.f(V,t+o)-ex(V,t)))
        elif k==1:
            y=expr(); c=R.choice([(r'a',lambda V:V('a',0)),(r'\beta',lambda V:V('b',0)),('2',lambda V:Q(2)),('0',lambda V:Q(0))])
            cl.append((f'{x.l}={c[0]}{"" if c[0]!="2" else chr(92)+"cdot "}{y.l}' if c[0]!='0' else f'{x.l}=0',lambda V,t,x=x,y=y,c=c:x.f(V,t)-c[1](V)*y.f(V,t)))
        else:
            cl.append((f'{x.l}-{x.l}+a=a',lambda V,t:Q(0)))
    got=quick.run(lines+[c[0] for c in cl]); note('sheet')
    if any('CRASH' in g or 'JUPYTER' in g or 'mistake in' in g for g in got): print('***CRASH',lines,[g for g in got if 'CRASH' in g or 'JUPYTER' in g or 'mistake in' in g][0][:300],flush=True)
    for (l,f),g in zip(cl,got[len(lines):]):
        if g.startswith(('REF','ERR','NO')): note('refused'); continue
        # the claim is true when it holds from any earlier values, whichever time A they start at; the values up to A are free only where the rules allow it, so take the latest A for which true claims stay true
        res=[]
        for A in (T-3,T-2,T-1):
            ok=True
            for r in range(6):
                V=world(random.Random(1000*r+A))
                if f(V,T)!=0: ok=False;break
            res.append(ok)
        want=res[0]
        if g not in('true','false'): note('open'); continue
        note(g)
        if (g=='true')!=want: print('*** WRONG',lines,l,'app',g,'truth by start',res,flush=True)
print(seed,cnt)
