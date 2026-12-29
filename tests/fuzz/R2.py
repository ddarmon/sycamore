"""Rules a_n := ..., b_n := ...a_{n±k}..., used at shifted letters, inside sums, products, powers and functions; compared with exact evaluation at numbers."""
import sys, random, time; sys.path[:0]=['tests','.']
import quick, sympy as sp
from fractions import Fraction as Q
from sympy.parsing.latex import parse_latex
seed=int(sys.argv[1]); R=random.Random(seed); T0=time.time(); cnt={}
def note(k): cnt[k]=cnt.get(k,0)+1
# an expression: (latex, fn(env)->Fraction) with env: index value under its letter, rules
class Skip(Exception): pass
def sh(i,k): return i if k==0 else f'{i}{k:+d}'
def atom(i,rules):
    k=R.randrange(6+2*len(rules))
    if k==0: c=R.choice([1,2,3]); return str(c),lambda v:Q(c)
    if k in(1,2): return i,lambda v:Q(v[i])
    if k==3: return 'c',lambda v:v['c']
    if k in (4,5):
        q=R.choice([-1,0,0,1,2]); return f'x_{{{sh(i,q)}}}',lambda v:v['x'](v[i]+q)
    nm,(j,_,f)=R.choice(list(rules.items())); q=R.choice([-1,0,1,1,2])
    return f'{nm}_{{{sh(i,q)}}}',lambda v:f({**v,j:v[i]+q})
def ex(d,i,rules):
    if d<=0 or R.random()<.2: return atom(i,rules)
    k=R.randrange(8); a,f=ex(d-1,i,rules); 
    if k==0: return rf'\left({a}\right)^2',lambda v:f(v)**2
    if k==1:
        def p(v):
            e=v[i]
            if e<0 : raise Skip()
            return Q(2)**e
        return rf'2^{{{i}}}\left({a}\right)',lambda v:p(v)*f(v)
    b,g=ex(d-1,i,rules)
    if k<4: return f'{a}+{b}',lambda v:f(v)+g(v)
    if k==4: return rf'{a}-\left({b}\right)',lambda v:f(v)-g(v)
    if k in(5,6): return rf'\left({a}\right)\left({b}\right)',lambda v:f(v)*g(v)
    def q(v):
        if g(v)==0: raise Skip()
        return f(v)/g(v)
    return rf'\frac{{{a}}}{{{b}}}',q
def summed(i,rules):
    j=[z for z in 'ijk' if z!=i][0]; a,f=ex(1,j,rules)
    def s(v): 
        if v[i]<1: raise Skip()
        return sum((f({**v,j:t}) for t in range(1,v[i]+1)),Q(0))
    return rf'\sum_{{{j}=1}}^{{{i}}}\left({a}\right)',s
while time.time()-T0<100:
    rules={}; lines=[]
    for nm in R.sample('abuw',R.choice([1,2,2,3])):
        j=R.choice('nkt'); 
        l,f=summed(j,rules) if R.random()<.25 else ex(2,j,rules)
        lines.append(f'{nm}_{j}:={l}'); rules[nm]=(j,None,f)
    lines=[l for l in lines]; m=len(lines); fs=[]
    for _ in range(4):
        i=R.choice('nkt'); l,f=ex(2,i,rules); lines.append(l); fs.append((i,l,f))
    got=quick.run(lines); note('sheet')
    if any('CRASH' in g or 'JUPYTER' in g for g in got): print('***',lines,[g for g in got if 'CRASH' in g or 'JUPYTER' in g][0][:300],flush=True)
    # put numbers in: the same lines with n := N above
    for (i,l,f),g in zip(fs,got[m:]):
        if g.startswith(('REF','ERR','NO')): note('refused'); continue
        N=R.choice([4,5,6]); xs={t:Q(R.choice([1,2,3,5,7]),R.choice([1,2,3])) for t in range(-9,30)}; cv=Q(3,2)
        env={'x':lambda t:xs[t],'c':cv,i:N}
        try: want=f(env)
        except (Skip,ZeroDivisionError): note('skip'); continue
        # evaluate the general result by giving values: claim result = number after the names have values
        vals=[f'{i}:={N}','c:=\\frac32']+[rf'x_{{{t}}}:=\frac{{{xs[t].numerator}}}{{{xs[t].denominator}}}' for t in range(1,24)]
        name='F'
        r=quick.run(lines[:m]+[f'F:={l}']+vals+['F'])[-1]
        try: v=sp.nsimplify(sp.sympify(parse_latex(r))) if False else sp.Rational(*map(int,__import__('re').findall(r'-?\d+',r))) * (-1 if r.startswith('-\\frac') else 1) if __import__('re').fullmatch(r'-?(\d+|\\frac\{\d+\}\{\d+\})',r) else None
        except Exception: v=None
        if v is None: note('novalue'); continue
        note('compared')
        if v!=sp.Rational(want.numerator,want.denominator): print('*** WRONG',lines[:m],'F:=',l,'at',i,N,'got',r,'want',want,flush=True)
print(seed,cnt)
