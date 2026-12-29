"""Inequalities between products with names from declared intervals and norms, compared with a dense grid of numbers."""
import sys, random, time, itertools; sys.path[:0]=['tests','.']
import numpy as np, quick
seed,secs=int(sys.argv[1]),float(sys.argv[2]); R=random.Random(seed); T0=time.time(); cnt={}
IV=[((0,1),'(0,1)'),((0,2),'(0,2)'),((0,1),'[0,1]'),((1,3),'(1,3)'),((-1,1),'(-1,1)'),((0,2),'[0,2)')]
def grid(iv,t):
    a,b=iv; g=np.linspace(a,b,23)[1:-1].tolist()+[a+1e-6*(b-a),b-1e-6*(b-a)]
    if t[0]=='[': g.append(a)
    if t[-1]==']': g.append(b)
    return g
F=[('a',lambda e:e['a']),('b',lambda e:e['b']),('(1-a)',lambda e:1-e['a']),('(a-2)',lambda e:e['a']-2),('(1-b)^2',lambda e:(1-e['b'])**2),('(1+b)',lambda e:1+e['b']),(r'\lVert\mathbf{w}\rVert^2',lambda e:e['w']),(r'\lVert\mathbf{w}\rVert',lambda e:e['w']**.5),('x^2',lambda e:e['x']**2),('x',lambda e:e['x']),('(a+b)',lambda e:e['a']+e['b']),('(a-b)',lambda e:e['a']-e['b']),('(ab-1)',lambda e:e['a']*e['b']-1),('2',lambda e:2),('(1-a)^2',lambda e:(1-e['a'])**2),('(x^2+1)',lambda e:e['x']**2+1),(r'\frac{1}{1+a}',lambda e:1/(1+e['a']) if abs(1+e['a'])>1e-9 else float('nan'))]
def prod():
    fs=[R.choice(F) for _ in range(R.choice([1,2,2,3]))]
    return r'\cdot '.join(t for t,_ in fs),lambda e:float(np.prod([f(e) for _,f in fs]))
while time.time()-T0<secs:
    (ia,ta),(ib,tb)=R.choice(IV),R.choice(IV); D=[rf'a\in{ta}',rf'b\in{tb}',r'\mathbf{w}\in\mathbb{R}^d',r'x\in\mathbb{R}']
    pts=[dict(a=a,b=b,w=w,x=x) for a in grid(ia,ta) for b in grid(ib,tb) for w,x in ((0,0),(0,1.3),(1,0),(2,-.7),(.3,1),(5,-3))]
    ls,ws=[],[]
    for _ in range(12):
        s,f=prod(); k=R.random()
        if k<.45: t,g='0',lambda e:0
        else:
            t,g=prod()
            if R.random()<.6: m,h=prod(); s,t,f,g=s+r'\cdot '+m,t+r'\cdot '+m,(lambda e,f=f,h=h:f(e)*h(e)),(lambda e,g=g,h=h:g(e)*h(e))
        rel=R.choice([r'\leq',r'\geq','<','>']); v=[f(p)-g(p) for p in pts]; v=[q for q in v if q==q]
        ok={r'\leq':all(q<=1e-12 for q in v),r'\geq':all(q>=-1e-12 for q in v),'<':all(q<-1e-15 for q in v),'>':all(q>1e-15 for q in v)}[rel]
        ls.append(s+rel+' '+t); ws.append(ok)
    for l,w,g in zip(ls,ws,quick.run(D+ls)[4:]):
        g=str(g); k=(g if len(g)<8 else g[:40],w); cnt[k]=cnt.get(k,0)+1
        if g=='true' and not w or g=='false' and w or 'CRASH' in g or 'JUPYTER' in g: print('***',D[:2],l,g[:200],'grid says',w,flush=True)
print(seed,sorted(cnt.items(),key=str))
