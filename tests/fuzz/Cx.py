"""Random claims with the imaginary unit and names from C, true and false, against Python's complex numbers. Usage: Cx.py <seed> <seconds>"""
import sys, random, time, cmath; sys.path[:0]=['tests','.']
import quick
seed,secs=int(sys.argv[1]),float(sys.argv[2]); R=random.Random(seed); T0=time.time(); cnt={}
I=r'\mathrm{i}'
# an expression: (latex, fn(env)). z and w are complex, x and y are real
def leaf():
    k=R.randrange(8)
    if k<4: n='zwxy'[k]; return n,lambda e:e[n]
    if k<6: return I,lambda e:1j
    c=R.randint(1,3); return str(c),lambda e:c
def expr(d):
    if d==0: return leaf()
    k=R.randrange(9); a,f=expr(d-1)
    if k==0: return rf'|{a}|',lambda e:abs(f(e))
    if k==1: return rf'e^{{{a}}}',lambda e:cmath.exp(f(e))
    if k==2: return rf'({a})^2',lambda e:f(e)**2
    if k==3: return rf'\ln({a})',lambda e:cmath.log(f(e))
    if k==4: return rf'\sqrt{{{a}}}',lambda e:cmath.sqrt(f(e))
    b,g=expr(d-1)
    if k==5: return rf'({a})({b})',lambda e:f(e)*g(e)
    if k==6: return rf'\frac{{{a}}}{{{b}}}',lambda e:f(e)/g(e)
    return rf'({a}+{b})',lambda e:f(e)+g(e)
# rules that hold for real numbers, some of them not for complex ones
RULES=[lambda a,b:(rf'|{a}|^2',rf'({a})^2'),lambda a,b:(rf'\ln(e^{{{a}}})',a),lambda a,b:(rf'\sqrt{{({a})^2}}',rf'|{a}|'),lambda a,b:(rf'\ln(({a})({b}))',rf'\ln({a})+\ln({b})'),
 lambda a,b:(rf'|({a})({b})|',rf'|{a}||{b}|'),lambda a,b:(rf'e^{{{a}+{b}}}',rf'e^{{{a}}}e^{{{b}}}'),lambda a,b:(rf'({a}+{b})^2',rf'({a})^2+2({a})({b})+({b})^2'),lambda a,b:(rf'({a}+{I}({b}))({a}-{I}({b}))',rf'({a})^2+({b})^2'),
 lambda a,b:(rf'\sqrt{{{a}}}\sqrt{{{b}}}',rf'\sqrt{{({a})({b})}}'),lambda a,b:(rf'e^{{{I}({a})}}',rf'\cos({a})+{I}\sin({a})'),lambda a,b:(rf'|e^{{{a}}}|',rf'e^{{{a}}}'),lambda a,b:(rf'|{a}+{b}|^2',rf'|{a}|^2+|{b}|^2')]
VALS=[lambda f,g:(abs(f)**2,f**2),lambda f,g:(cmath.log(cmath.exp(f)),f),lambda f,g:(cmath.sqrt(f**2),abs(f)),lambda f,g:(cmath.log(f*g),cmath.log(f)+cmath.log(g)),
 lambda f,g:(abs(f*g),abs(f)*abs(g)),lambda f,g:(cmath.exp(f+g),cmath.exp(f)*cmath.exp(g)),lambda f,g:((f+g)**2,f*f+2*f*g+g*g),lambda f,g:((f+1j*g)*(f-1j*g),f*f+g*g),
 lambda f,g:(cmath.sqrt(f)*cmath.sqrt(g),cmath.sqrt(f*g)),lambda f,g:(cmath.exp(1j*f),cmath.cos(f)+1j*cmath.sin(f)),lambda f,g:(abs(cmath.exp(f)),cmath.exp(f)),lambda f,g:(abs(f+g)**2,abs(f)**2+abs(g)**2)]
def differs(val,low=.01):
    """True when the sides differ at one of many points with positive x and y, where every root and logarithm of a real name has a value, or also negative ones; None when nothing could be computed."""
    seen=None
    for _ in range(300):
        s=R.choice((1,4,60)); c=lambda:complex(R.uniform(-s,s),R.uniform(-s,s))
        try: u,v=val(dict(z=c(),w=c(),x=R.uniform(low,2*s),y=R.uniform(low,2*s)))
        except (OverflowError,ZeroDivisionError,ValueError): continue
        if max(abs(u),abs(v))>1e8: continue
        seen=seen or abs(u-v)>1e-6*(1+abs(u)+abs(v))
        if seen: return True
    return seen
bad,errs=0,set()
while time.time()-T0<secs:
    j=R.randrange(len(RULES)); (a,f),(b,g)=expr(R.randrange(2)),expr(R.randrange(2)); l,r=RULES[j](a,b)
    got=quick.run([r'z\in\mathbb{C}',r'w\in\mathbb{C}',f'{l}={r}'])[-1]; val=lambda e:VALS[j](f(e),g(e)); d=differs(val) or got=='false' and differs(val,-8)
    k=got if got in ('true','false','open') else got.split(':')[0]; cnt[k]=cnt.get(k,0)+1
    if k=='ERROR': errs.add(got[:90])
    if d and got=='true' or d is False and got=='false' or got.startswith('CRASH') or '<<<' in got: bad+=1; print('WRONG',f'{l}={r}',got[:200],flush=True)
print(seed,cnt,f'{bad} WRONG',*errs,sep='\n'); sys.exit(bool(bad))
