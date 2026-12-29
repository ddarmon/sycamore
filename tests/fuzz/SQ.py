"""d/ds^2 and mixed derivatives against sympy with v = s^2 written as its own variable."""
import sys, random, time; sys.path[:0]=['tests','.']
import quick, sympy as sp
seed=int(sys.argv[1]); LIM=float(sys.argv[2]); R=random.Random(seed); T0=time.time(); cnt={}
def note(k): cnt[k]=cnt.get(k,0)+1
m,v,c=sp.symbols('m v c'); s=sp.sqrt(v)
def ex(d=2):
    if d==0 or R.random()<.2: return R.choice([('m',m),('s^2',v),('s^2',v),('s',s),('c',c),('3',sp.Integer(3))])
    a,x=ex(d-1); k=R.randrange(7)
    if k==0: return rf'\ln(s^2)+{a}',sp.log(v)+x
    if k==1: return rf'\frac{{{a}}}{{s^2}}',x/v
    if k==2: return rf'e^{{-\frac{{m^2}}{{2s^2}}}}+{a}',sp.exp(-m**2/(2*v))+x
    b,y=ex(d-1)
    return {3:(f'{a}+{b}',x+y),4:(rf'\left({a}\right)\left({b}\right)',x*y),5:(rf'{a}-\left({b}\right)',x-y),6:(rf'\left({a}\right)^2',x**2)}[k]
OP=[(r'\frac{\partial F}{\partial s^2}',lambda f:sp.diff(f,v)),(r'\frac{\partial^2F}{\partial(s^2)^2}',lambda f:sp.diff(f,v,2)),(r'\frac{\partial^2F}{\partial m\partial s^2}',lambda f:sp.diff(f,v,m)),(r'\frac{\partial^2F}{\partial s^2\partial m}',lambda f:sp.diff(f,v,m)),(r'\frac{\partial F}{\partial s}',lambda f:sp.diff(f,v)*2*s),(r'\frac{\partial^2F}{\partial s^2}',lambda f:sp.diff(sp.diff(f,v)*2*s,v)*2*s)]
P=lambda e:sp.latex(e).replace(r'\log',r'\ln')
def back(e): return e.subs(v,sp.Symbol('s',positive=True)**2)
while time.time()-T0<LIM:
    l,f=ex(3); fn=R.random()<.6; lines=[r's\in\mathbb{R}_{>0}',(r'F(m,s^2):=' if fn else 'F:=')+l]; want=[]
    for o,g in R.sample(OP,3):
        w=back(sp.expand(g(f))); slip=R.random()<.4
        if slip: w=w+R.choice([sp.Integer(1),m,sp.Symbol('s',positive=True)**2])
        lines.append(f'{o}={P(w)}'); want.append(not slip)
    if fn:
        w=back(f).subs(sp.Symbol('s',positive=True),2); lines.append(f'F(m,4)={P(w)}'); want.append(True)
        w=back(sp.diff(f,v)).subs(sp.Symbol('s',positive=True),3); lines.append(r'\frac{\partial F(m,9)}{\partial s^2}='+P(w)); want.append(True)
    got=quick.run(lines); note('sheet')
    for l1,g,w in zip(lines[2:],got[2:],want):
        note(g if g in('true','false','open') else 'refused '+g[:70])
        if g in('true','false') and (g=='true')!=w: print('*** WRONG',lines[:2],l1,g,w,flush=True)
print(seed,cnt)
