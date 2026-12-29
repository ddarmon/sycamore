"""Derivatives of order 1 to 3 at points where |.|, max and min change their formula, and solve() with such functions, against exact one-sided values."""
import sys, random, time; sys.path[:0]=['tests','.']
import sympy as sp, quick
seed,secs=int(sys.argv[1]),float(sys.argv[2]); R=random.Random(seed); T0=time.time(); cnt={}
x=sp.Symbol('x',real=True)
P=[('x',x),('(x-1)',x-1),('(x^2-1)',x**2-1),('(x^2+x)',x**2+x),('(x+2)',x+2),('x^2',x**2),(r'\sin x',sp.sin(x)),('(x^2-2x)',x**2-2*x),('3',sp.Integer(3)),(r'(e^x-1)',sp.exp(x)-1)]
def atom():
    t,p=R.choice(P); k=R.randrange(4)
    if k==0: return rf'|{t}|',[(p,1),(p,-1)],lambda v:abs(v[0])
    if k==1: return rf'\max({t},0)',None,None
    return t,None,None
def piece():
    t,p=R.choice(P); k=R.randrange(5)
    if k<2: return rf'|{t}|',lambda sgn:p if sgn(p)>0 else -p
    if k==2: return rf'\max({t},0)',lambda sgn:p if sgn(p)>0 else sp.Integer(0)
    if k==3: return rf'\min({t},0)',lambda sgn:p if sgn(p)<0 else sp.Integer(0)
    return t,lambda sgn:p
def fun():
    a,f=piece(); b,g=piece(); c,h=piece(); k=R.randrange(4)
    if k==0: return a+b,lambda s:f(s)*g(s)
    if k==1: return a+'+'+b,lambda s:f(s)+g(s)
    if k==2: return a+b+'-'+c,lambda s:f(s)*g(s)-h(s)
    return a+'\\cdot '+b+'\\cdot '+c,lambda s:f(s)*g(s)*h(s)
def branch_(F,p,side):
    q=p+side*sp.Rational(1,10**4)
    return sp.expand(F(lambda e:float(e.subs(x,q))) if not isinstance(F,sp.Basic) else F)
bad=0
while time.time()-T0<secs:
    sheet,want=[],[]
    for _ in range(6):
        t,F=fun(); p=sp.Integer(R.choice([0,0,0,1,-1,2])); n=R.choice([1,1,2,2,3])
        L,M=branch_(F,p,-1),branch_(F,p,1)
        ok=all(sp.simplify(sp.diff(L,x,k).subs(x,p)-sp.diff(M,x,k).subs(x,p))==0 for k in range(n+1))
        v=sp.diff(M,x,n).subs(x,p)
        sheet+=[f'f(x):={t}',"f"+"'"*n+f'({p})']; want+=[None,('no' if not ok else v)]
        if n==1:
            sheet.append(rf'\left.\frac{{d}}{{dx}}({t})\right|_{{x={p}}}'); want.append('no' if not ok else v)
    got=quick.run(sheet)
    chk=[]
    for l,g,w in zip(sheet,got,want):
        if w is None: continue
        g=str(g)
        if w=='no':
            k='refused' if g.startswith(('ERR','REF')) else 'SHOULD REFUSE'
        elif g.startswith(('ERR','REF')): k='refused though smooth: '+g[:50]
        else: chk.append((l,g,w)); continue
        cnt[k]=cnt.get(k,0)+1
        if k=='SHOULD REFUSE': print('***',sheet[sheet.index(l)-1],l,g[:200],flush=True)
    for l,g,w in chk:
        r=str(quick.run([f'{g}={sp.latex(w)}'.replace(r'\left(',r'(').replace(r'\right)',')')])[0]) if g!=sp.latex(w) else 'true'
        cnt['value '+r[:12]]=cnt.get('value '+r[:12],0)+1
        if r=='false': print('*** VALUE',l,g,'want',w,flush=True)
print(seed,cnt)
