"""Random claims about sums over vectors x_i of unspecified size, half of them wrong, compared with numbers."""
import sys, random, time; sys.path[:0]=['tests','.']
import numpy as np, quick
seed,N=int(sys.argv[1]),int(sys.argv[2]); R=random.Random(seed); np.random.seed(seed)
X=r'\mathbf{x}_i'; T0=time.time()
def scal():
    return R.choice([('y_i',lambda e,i:e['y'][i]),('z_i',lambda e,i:e['z'][i]),(r'\mathbf{w}^T\mathbf{x}_i',lambda e,i:e['w']@e['x'][i]),(r'\mathbf{x}_i^T\mathbf{u}',lambda e,i:e['u']@e['x'][i]),
      (r'(y_i-\mathbf{w}^T\mathbf{x}_i)',lambda e,i:e['y'][i]-e['w']@e['x'][i]),(r'e^{\mathbf{w}^T\mathbf{x}_i}',lambda e,i:np.exp(e['w']@e['x'][i])),(r'\tanh(y_i)',lambda e,i:np.tanh(e['y'][i])),('1',lambda e,i:1.0),
      (r'\mathbf{w}^T\mathbf{A}\mathbf{x}_i',lambda e,i:e['w']@e['A']@e['x'][i]),('a',lambda e,i:e['a'])])
def prod():
    a,f=scal()
    if R.random()<.4:
        b,g=scal(); return a+r'\cdot '+b,lambda e,i:f(e,i)*g(e,i)
    return a,f
def S(t,f): return r'\sum_{i=1}^n'+t,lambda e:sum(f(e,i) for i in range(e['n']))
def scalar_():
    k=R.randrange(6)
    if k<3: a,f=prod(); return S(a,f)
    if k==3: return S(r'\lVert\mathbf{x}_i\rVert^2',lambda e,i:e['x'][i]@e['x'][i])
    if k==4: a,f=scal() ; return S(a+r'\cdot \mathbf{x}_i^T\mathbf{A}\mathbf{x}_i',lambda e,i:f(e,i)*(e['x'][i]@e['A']@e['x'][i])) if 'x' not in a else S(r'\mathbf{x}_i^T\mathbf{A}\mathbf{x}_i',lambda e,i:e['x'][i]@e['A']@e['x'][i])
    return S(r'\lVert\mathbf{x}_i-\mathbf{w}\rVert^2',lambda e,i:(e['x'][i]-e['w'])@(e['x'][i]-e['w']))
def pair():
    """A true identity (left, right)."""
    k=R.randrange(13); s,f=prod(); t,g=prod()
    p=lambda q:'('+q+')'
    n=lambda e:range(e['n'])
    if k==0: return rf'\sum_{{i=1}}^n({s}+{t})\mathbf{{x}}_i',rf'\sum_{{i=1}}^n{s}\cdot \mathbf{{x}}_i+\sum_{{i=1}}^n{t}\cdot \mathbf{{x}}_i',lambda e:sum((f(e,i)+g(e,i))*e['x'][i] for i in n(e))
    if k==1: return rf'\mathbf{{u}}^T\sum_{{i=1}}^n{s}\cdot \mathbf{{x}}_i',rf'\sum_{{i=1}}^n{s}\cdot \mathbf{{u}}^T\mathbf{{x}}_i',lambda e:e['u']@sum(f(e,i)*e['x'][i] for i in n(e))
    if k==2: return rf'(\sum_{{i=1}}^n{s}\cdot \mathbf{{x}}_i\mathbf{{x}}_i^T)\mathbf{{u}}',rf'\sum_{{i=1}}^n{s}\cdot (\mathbf{{x}}_i^T\mathbf{{u}})\mathbf{{x}}_i',lambda e:sum(f(e,i)*np.outer(e['x'][i],e['x'][i]) for i in n(e))@e['u']
    if k==3: return r'\nabla_{\mathbf{w}}\sum_{i=1}^n(y_i-\mathbf{w}^T\mathbf{x}_i)^2',r'-2\sum_{i=1}^n(y_i-\mathbf{w}^T\mathbf{x}_i)\mathbf{x}_i',lambda e:-2*sum((e['y'][i]-e['w']@e['x'][i])*e['x'][i] for i in n(e))
    if k==4: return r'\nabla_{\mathbf{w}}\sum_{i=1}^nz_ie^{\mathbf{w}^T\mathbf{x}_i}',r'\sum_{i=1}^nz_ie^{\mathbf{w}^T\mathbf{x}_i}\mathbf{x}_i',lambda e:sum(e['z'][i]*np.exp(e['w']@e['x'][i])*e['x'][i] for i in n(e))
    if k==5: return rf'\operatorname{{tr}}(\sum_{{i=1}}^n{s}\cdot \mathbf{{x}}_i\mathbf{{x}}_i^T\mathbf{{A}})',rf'\sum_{{i=1}}^n{s}\cdot \mathbf{{x}}_i^T\mathbf{{A}}\mathbf{{x}}_i',lambda e:sum(f(e,i)*(e['x'][i]@e['A']@e['x'][i]) for i in n(e))
    if k==6: return rf'\sum_{{i=1}}^n{s}\cdot (\mathbf{{x}}_i-\mathbf{{w}})',rf'\sum_{{i=1}}^n{s}\cdot \mathbf{{x}}_i-(\sum_{{i=1}}^n{s})\mathbf{{w}}',lambda e:sum(f(e,i)*(e['x'][i]-e['w']) for i in n(e))
    if k==7: return r'\sum_{i=1}^n\lVert\mathbf{x}_i-\mathbf{w}\rVert^2',r'\sum_{i=1}^n\lVert\mathbf{x}_i\rVert^2-2\mathbf{w}^T\sum_{i=1}^n\mathbf{x}_i+n\lVert\mathbf{w}\rVert^2',lambda e:sum((e['x'][i]-e['w'])@(e['x'][i]-e['w']) for i in n(e))
    if k==8: return r'\sum_{i=1}^n\sum_{j=1}^n(\mathbf{x}_i^T\mathbf{x}_j)y_iy_j',r'\lVert\sum_{i=1}^ny_i\mathbf{x}_i\rVert^2',lambda e:(lambda v:v@v)(sum(e['y'][i]*e['x'][i] for i in n(e)))
    if k==9: return r'\sum_{i=1}^n(\mathbf{x}_i-\mathbf{w})(\mathbf{x}_i-\mathbf{w})^T',r'\sum_{i=1}^n\mathbf{x}_i\mathbf{x}_i^T-(\sum_{i=1}^n\mathbf{x}_i)\mathbf{w}^T-\mathbf{w}(\sum_{i=1}^n\mathbf{x}_i)^T+n\mathbf{w}\mathbf{w}^T',lambda e:sum(np.outer(e['x'][i]-e['w'],e['x'][i]-e['w']) for i in n(e))
    if k==10: return r'\nabla_{\mathbf{w}}\ln\sum_{i=1}^ne^{\mathbf{w}^T\mathbf{x}_i}',r'\frac{\sum_{i=1}^ne^{\mathbf{w}^T\mathbf{x}_i}\mathbf{x}_i}{\sum_{i=1}^ne^{\mathbf{w}^T\mathbf{x}_i}}',lambda e:sum(np.exp(e['w']@e['x'][i])*e['x'][i] for i in n(e))/sum(np.exp(e['w']@e['x'][i]) for i in n(e))
    if k==11: return r'\nabla_{\mathbf{w}}^2\sum_{i=1}^n\ln(1+e^{\mathbf{w}^T\mathbf{x}_i})',r'\sum_{i=1}^n\frac{e^{\mathbf{w}^T\mathbf{x}_i}}{(1+e^{\mathbf{w}^T\mathbf{x}_i})^2}\mathbf{x}_i\mathbf{x}_i^T',lambda e:sum((lambda p:p*(1-p)*np.outer(e['x'][i],e['x'][i]))(1/(1+np.exp(-e['w']@e['x'][i]))) for i in n(e))
    return r'\nabla_{\mathbf{A}}\sum_{i=1}^n\mathbf{x}_i^T\mathbf{A}\mathbf{x}_i',r'\sum_{i=1}^n\mathbf{x}_i\mathbf{x}_i^T',lambda e:sum(np.outer(e['x'][i],e['x'][i]) for i in n(e))
D=[r'\mathbf{x}_i,\mathbf{w},\mathbf{u}\in\mathbb{R}^d',r'\mathbf{A}\in\mathbb{R}^{d\times d}']
cnt={}
def note(k): cnt[k]=cnt.get(k,0)+1
lines=[]; want=[]
for _ in range(N):
    l,r,f=pair(); k=R.random()
    if k<.5: lines.append(l+'='+r); want.append(True)
    elif k<.7: lines.append(l+'=-('+r+')'); want.append(False)
    elif k<.85: lines.append(l+r'=\frac{1}{n}('+r+')'); want.append(False)
    else:
        s,_f=scalar_(); a=r'\cdot \mathbf{w}'
        lines.append(l+'='+r+('+a' if l.startswith((r'\mathbf{u}',r'\operatorname')) or 'lVert' in l.split('^n')[1][:8] or 'sum_{j' in l else '+'+'a'+(r'\mathbf{w}' if not ('nabla_{\\mathbf{A}}' in l or '^2' in l[:22] or ')(' in l) else r'\mathbf{A}'))); want.append(False)
for a in range(0,len(lines),12):
    if time.time()-T0>95: break
    got=quick.run(D+lines[a:a+12])[2:]
    for l,g,w in zip(lines[a:a+12],got,want[a:a+12]):
        g=str(g); note((g if len(g)<6 else g.split(':')[0][:9]+' '+g[:70],w))
        if g=='true' and not w or g=='false' and w or 'CRASH' in g or 'JUPYTER' in g: print('*** WRONG',l,g[:300],flush=True)
print(seed,sorted(cnt.items(),key=str))
