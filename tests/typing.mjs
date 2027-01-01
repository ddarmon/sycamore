// What naturally typed lines turn into, with no arrow keys. Usage: node typing.mjs <playwright dir> <url> [pattern, or a part such as 2/3]
// With KEYPAD=1 in front, the keys are those of the keypad for phones, tapped one by one.
import {launch, cmd, patience} from './engine.mjs';
import {tapper, phone} from './keypad.mjs';
const [,, dir, url, only] = process.argv, part = only?.match(/^(\d)\/(\d)$/);      // 2/3 is the second of three parts
// left: the keys. right: the formula. \left, \right, thin spaces, and braces around one symbol do not matter
const all = String.raw`
⌘x_i in RR^d => \mathbf{x}_i\in\mathbb{R}^d
sum_i=1^n y_i⌘x_i => \sum_{i=1}^ny_i\mathbf{x}_i
sum_i=1^n y_i ⌘x_i => \sum_{i=1}^ny_i\mathbf{x}_i
sum_i=1^n (y_i-⌘w^T⌘x_i)^2 => \sum_{i=1}^n(y_i-\mathbf{w}^T\mathbf{x}_i)^2
1/n sum_i=1^n ⌘x_i⌘x_i^T => \frac{1}{n}\sum_{i=1}^n\mathbf{x}_i\mathbf{x}_i^T
yhat_i:=⌘w^T⌘x_i => \hat{y}_i:=\mathbf{w}^T\mathbf{x}_i
⌘xbar:=1/n sum_i=1^n ⌘x_i => \bar{\mathbf{x}}:=\frac{1}{n}\sum_{i=1}^n\mathbf{x}_i
sum_i=1^n (⌘x_i-⌘xbar)(⌘x_i-⌘xbar)^T => \sum_{i=1}^n(\mathbf{x}_i-\bar{\mathbf{x}})(\mathbf{x}_i-\bar{\mathbf{x}})^T
Z:=sum_j=1^T e^⌘q^T⌘k_j => Z:=\sum_{j=1}^Te^{\mathbf{q}^T\mathbf{k}_j}
alpha_j:=e^⌘q^T⌘k_j /Z => \alpha_j:=\frac{e^{\mathbf{q}^T\mathbf{k}_j}}{Z}
nabla_⌘q ln Z=sum_j=1^T alpha_j⌘k_j => \nabla_{\mathbf{q}}\ln Z=\sum_{j=1}^T\alpha_j\mathbf{k}_j
sum_i=1^n sum_j=1^n ⌘x_i^T⌘x_j => \sum_{i=1}^n\sum_{j=1}^n\mathbf{x}_i^T\mathbf{x}_j
nabla_⌘w sum_i=1^n ln(1+e^⌘w^T⌘x_i) => \nabla_{\mathbf{w}}\sum_{i=1}^n\ln(1+e^{\mathbf{w}^T\mathbf{x}_i})
x^2+1 => x^2+1
x^2+2x+1=0 => x^2+2x+1=0
2x^2-3x+1=(2x-1)(x-1) => 2x^2-3x+1=(2x-1)(x-1)
(a+b)^2=a^2+2a b+b^2 => (a+b)^2=a^2+2ab+b^2
x^2y => x^2y
x^n+1 => x^{n+1}
x^n-1 => x^{n-1}
x^(n+1)+c => x^{n+1}+c
x^(n+1)/2 => \frac{x^{n+1}}{2}
x^2/2+y => \frac{x^2}{2}+y
x^1/2 => x^{\frac{1}{2}}
x^-1+2 => x^{-1}+2
2x/3 => \frac{2x}{3}
x+1/2 => x+\frac{1}{2}
1/2+1/3 => \frac{1}{2}+\frac{1}{3}
1/2+x => \frac{1}{2}+x
1/1+e^-z => \frac{1}{1+e^{-z}}
1/(1+e^-z) => \frac{1}{1+e^{-z}}
1/(1+e^-z)+3 => \frac{1}{1+e^{-z}}+3
1/(1+x)^2 => \frac{1}{(1+x)^2}
1/(1+x)^2+3 => \frac{1}{(1+x)^2}+3
1/(1+x^2)y => \frac{1}{1+x^2}y
1/(2sigma^2)x => \frac{1}{2\sigma^2}x
1/(2sigma)x => \frac{1}{2\sigma}x
P(X>1,Y>1) => P(X>1,Y>1)
P(X<1 cup X>2) => P(X<1\cup X>2)
P(X>2|X>1) => P(X>2\mid X>1)
P(X>1 cap Y>1) => P(X>1\cap Y>1)
P(X=1cup X=2) => P(X=1\cup X=2)
P(X>s+t|X>s) => P(X>s+t\mid X>s)
P(D=1|T=1) => P(D=1\mid T=1)
1/2sigma^2 x => \frac{1}{2\sigma^2}x
1/2 x^2 => \frac{1}{2}x^2
1/(1+(x_i)+b) => \frac{1}{1+(x_i)+b}
(a+b)/(c+d) => \frac{a+b}{c+d}
(a+b)/c+1 => \frac{a+b}{c}+1
(x_i-mu)/sigma => \frac{x_i-\mu}{\sigma}
(x_i)/2 => \frac{x_i}{2}
f(x)/2 => \frac{f(x)}{2}
f(3) => f(3)
f(x_i)/2 => \frac{f(x_i)}{2}
sin(x)/x => \frac{\sin(x)}{x}
a b/c => \frac{ab}{c}
1/x + 1/y => \frac{1}{x}+\frac{1}{y}
1/x_1 + 1/x_2 => \frac{1}{x_1}+\frac{1}{x_2}
a/(b)/c => \frac{\frac{a}{b}}{c}
e^-x^2/2 => e^{-\frac{x^2}{2}}
e^(-(x-mu)^2/(2sigma^2)) => e^{-\frac{(x-\mu)^2}{2\sigma^2}}
e^-(x-mu)^2/(2sigma^2) => e^{-\frac{(x-\mu)^2}{2\sigma^2}}
exp(-(x-mu)^2/(2sigma^2)) => \exp(-\frac{(x-\mu)^2}{2\sigma^2})
exp(-x^2/2) => \exp(-\frac{x^2}{2})
f(x):=1/sqrt(2pi sigma^2)e^(-(x-mu)^2/(2sigma^2)) => f(x):=\frac{1}{\sqrt{2\pi\sigma^2}}e^{-\frac{(x-\mu)^2}{2\sigma^2}}
p(x):=1/sqrt(2pi sigma_1^2)e^(-(x-mu_1)^2/(2sigma_1^2)) => p(x):=\frac{1}{\sqrt{2\pi\sigma_1^2}}e^{-\frac{(x-\mu_1)^2}{2\sigma_1^2}}
e^(z_i)/2 => \frac{e^{z_i}}{2}
e^(z_i)+1 => e^{z_i}+1
e^(x y)+1 => e^{xy}+1
e^(x^2)y => e^{x^2}y
e^2x => e^{2x}
e^x + y => e^x+y
e^-x^2 + 1 => e^{-x^2}+1
2^(k_1)y => 2^{k_1}y
p_i:=e^(z_i)/sum_j=1^K e^(z_j) => p_i:=\frac{e^{z_i}}{\sum_{j=1}^K e^{z_j}}
a_j:=e^s_j /sum_k=1^3 e^s_k => a_j:=\frac{e^{s_j}}{\sum_{k=1}^3 e^{s_k}}
sqrt(2pi)x => \sqrt{2\pi}x
sqrt(x)+1 => \sqrt{x}+1
sqrt(1+x^2)y => \sqrt{1+x^2}y
sqrt(d_k)+1 => \sqrt{d_k}+1
1/sqrt(d_k) => \frac{1}{\sqrt{d_k}}
sqrt(x)^2 => \sqrt{x}^2
sqrt x + 1 => \sqrt{x}+1
w_3-sqrt2 => w_3-\sqrt{2}
Var(s/sqrt(d))=1 => \operatorname{Var}(\frac{s}{\sqrt{d}})=1
Var(s/sqrt d)=1 => \operatorname{Var}(\frac{s}{\sqrt{d}})=1
(x_i-mu)^2 => (x_i-\mu)^2
(x_i -mu)^2 => (x_i-\mu)^2
x_i-mu => x_i-\mu
x_i - mu => x_i-\mu
x_i-x_j => x_i-x_j
x_i+b => x_i+b
x_i-1 => x_i-1
softmax(⌘z) => \operatorname{softmax}(\mathbf{z})
p(x)propto e^-x => p(x)\propto e^{-x}
logit(p):=ln(p/(1-p)) => \operatorname{logit}(p):=\ln(\frac{p}{1-p})
log(x) => \log(x)
N(x;mu,sigma^2) => N(x;\mu,\sigma^2)
N(x|mu,sigma^2) => N(x\mid\mu,\sigma^2)
E_q[ln p(z)] => E_q[\ln p(z)]
E_X[X^2] => E_X[X^2]
(⌘A⌘x)_i => (\mathbf{Ax})_i
[⌘A⌘x]_i=0 => [\mathbf{Ax}]_i=0
int_-inf^inf N(x;0,1) dx => \int_{-\infty}^{\infty}N(x;0,1)\,dx
x_t-1 => x_{t-1}
x_(i-1) => x_{i-1}
x_t+1 => x_{t+1}
x_i-bar x => x_i-\bar{x}
y_i-2x_i => y_i-2x_i
y_i-beta x_i => y_i-\beta x_i
y_i-w x_i => y_i-wx_i
sum_i=1^n (y_i-w x_i)^2 => \sum_{i=1}^n(y_i-wx_i)^2
sum_i=1^n(x_i-mu)^2 => \sum_{i=1}^n(x_i-\mu)^2
sum_i=1^n x_i^2 => \sum_{i=1}^nx_i^2
sum_i=1^nx_i => \sum_{i=1}^nx_i
sum_i=1^n i=n(n+1)/2 => \sum_{i=1}^ni=\frac{n(n+1)}{2}
sum_i x_i => \sum_ix_i
H:=-sum_i p_i log p_i => H:=-\sum_ip_i\log p_i
L:=-sum_i=1^3 y_i log p_i => L:=-\sum_{i=1}^3y_i\log p_i
sum_k=0^inf r^k => \sum_{k=0}^\infty r^k
sum_k=0^n-1 x_k => \sum_{k=0}^{n-1}x_k
sum_j=1^3 a_j=1 => \sum_{j=1}^3a_j=1
prod_i=1^n p^(x_i)(1-p)^(1-x_i) => \prod_{i=1}^np^{x_i}(1-p)^{1-x_i}
z_i:=W x_i+b => z_i:=Wx_i+b
theta_t-eta g_t => \theta_t-\eta g_t
theta_t:=theta_t-1-eta g_t => \theta_t:=\theta_{t-1}-\eta g_t
theta_t:=theta_t-1-eta hat m_t/(sqrt(hat v_t)+epsilon) => \theta_t:=\theta_{t-1}-\frac{\eta\hat{m}_t}{\sqrt{\hat{v}_t}+\epsilon}
m_t:=beta m_t-1+(1-beta)g_t => m_t:=\beta m_{t-1}+(1-\beta)g_t
v_t:=beta_2v_t-1+(1-beta_2)g_t^2 => v_t:=\beta_2v_{t-1}+(1-\beta_2)g_t^2
m_t:=beta_1m_t-1+(1-beta_1)g_t => m_t:=\beta_1m_{t-1}+(1-\beta_1)g_t
hat m_t:=m_t/(1-beta^t) => \hat{m}_t:=\frac{m_t}{1-\beta^t}
hat m_t/2 => \frac{\hat{m}_t}{2}
w_t:=w_t-1-f(w_t-1)/f'(w_t-1) => w_t:=w_{t-1}-\frac{f(w_{t-1})}{f^{\prime}(w_{t-1})}
x_n+1:=x_n-f(x_n)/f'(x_n) => x_{n+1}:=x_n-\frac{f(x_n)}{f^{\prime}(x_n)}
x_t:=x_t-1-eta(a x_t-1-b) => x_t:=x_{t-1}-\eta(ax_{t-1}-b)
x_2-b/a=(1-eta a)^2(c-b/a) => x_2-\frac{b}{a}=(1-\eta a)^2(c-\frac{b}{a})
y_3:=1-y_1-y_2 => y_3:=1-y_1-y_2
y_1+y_2+y_3=1 => y_1+y_2+y_3=1
p_1(1-p_1) => p_1(1-p_1)
d/dz_2 p_1=-p_1p_2 => \frac{d}{dz_2}p_1=-p_1p_2
x_1y_2 => x_1y_2
x_iy_i => x_iy_i
x_iy^2 => x_iy^2
X_ij^2 => X_{ij}^2
X_ij+1 => X_{ij}+1
A_1,2 => A_{1,2}
A_i,j => A_{i,j}
beta_1,beta_2:=1,2 => \beta_1,\beta_2:=1,2
x_t-1^2 => x_{t-1}^2
x_(n-k)+1 => x_{n-k}+1
x_(1)+1 => x_{(1)}+1
((x_i)+1) => ((x_i)+1)
((x_i)-y_i)x_i => ((x_i)-y_i)x_i
(a+(x_i)+b)c => (a+(x_i)+b)c
(a+f(x^2)+b)c => (a+f(x^2)+b)c
(a+f(x/2)+b)c => (a+f(\frac{x}{2})+b)c
(sigma(x_i)-y_i)x_i => (\sigma(x_i)-y_i)x_i
(sigma(x^2)-y)x => (\sigma(x^2)-y)x
(f(x_i)-y_i)^2 => (f(x_i)-y_i)^2
nabla_w L(w)=sum_i=1^n(sigma(w^T x_i)-y_i)x_i => \nabla_wL(w)=\sum_{i=1}^n(\sigma(w^Tx_i)-y_i)x_i
nabla_w J(w)=2X^T(Xw-y)+2lambda w => \nabla_wJ(w)=2X^T(Xw-y)+2\lambda w
nabla L(w)=X^T(sigma(Xw)-y) => \nabla L(w)=X^T(\sigma(Xw)-y)
nabla_w(w^2) => \nabla_w(w^2)
nabla_w^2 L(w) => \nabla_w^2L(w)
hat w=(X^TX+lambda I)^-1X^Ty => \hat{w}=(X^TX+\lambda I)^{-1}X^Ty
J(w):=norm(Xw-y)^2+lambda norm(w)^2 => J(w):=\lVert Xw-y\rVert^2+\lambda\lVert w\rVert^2
|x_i|+1 => |x_i|+1
|x^2|+1 => |x^2|+1
E[(X-mu)^2]=sigma^2 => E[(X-\mu)^2]=\sigma^2
E[(X-mu_1)^2] => E[(X-\mu_1)^2]
E[(X-mu)^2/sigma^2] => E[\frac{(X-\mu)^2}{\sigma^2}]
E[(X-mu)^4]=3sigma^4 => E[(X-\mu)^4]=3\sigma^4
E[W E[Z|W]] => E[WE[Z\mid W]]
Y P(X>1|Y) => YP(X>1\mid Y)
let x>0 => \mathrm{let}\;x>0
let sum_k=1^K pi_k=1 => \mathrm{let}\;\sum_{k=1}^K\pi_k=1
⌘a_j⌘v => \mathbf{a_jv}
E[X^2]-E[X]^2=Var(X) => E[X^2]-E[X]^2=\operatorname{Var}(X)
E[X_i]+1 => E[X_i]+1
E[bar X^2] => E[\bar{X}^2]
E[1/n sum_i=1^n (X_i-bar X)^2]=(n-1)/n sigma^2 => E[\frac{1}{n}\sum_{i=1}^n(X_i-\bar{X})^2]=\frac{n-1}{n}\sigma^2
E[(1-beta)sum_i=1^t beta^t-i g_i]=mu(1-beta^t) => E[(1-\beta)\sum_{i=1}^t\beta^{t-i}g_i]=\mu(1-\beta^t)
E[m_t]=mu(1-beta^t) => E[m_t]=\mu(1-\beta^t)
E[(y-hat f)^2]=(E[hat f]-f)^2+Var(hat f)+sigma^2 => E[(y-\hat{f})^2]=(E[\hat{f}]-f)^2+\operatorname{Var}(\hat{f})+\sigma^2
E[theta|X=1]=(a+1)/(a+b+1) => E[\theta\mid X=1]=\frac{a+1}{a+b+1}
Var(aX+b)=a^2Var(X) => \operatorname{Var}(aX+b)=a^2\operatorname{Var}(X)
Var(bar X)=sigma^2/n => \operatorname{Var}(\bar{X})=\frac{\sigma^2}{n}
Var(1/2(g_1+g_2)) => \operatorname{Var}(\frac{1}{2}(g_1+g_2))
s^2:=1/n sum_i=1^n (X_i-bar X)^2 => s^2:=\frac{1}{n}\sum_{i=1}^n(X_i-\bar{X})^2
S:=1/(n-1)sum_i=1^n (X_i-bar X)^2 => S:=\frac{1}{n-1}\sum_{i=1}^n(X_i-\bar{X})^2
bar X:=1/n sum_i=1^n X_i => \bar{X}:=\frac{1}{n}\sum_{i=1}^nX_i
bar x/s => \frac{\bar{x}}{s}
bar x-mu => \bar{x}-\mu
bar(x)-mu => \bar{x}-\mu
bar x_i/n => \frac{\bar{x}_i}{n}
bar x^2/2 => \frac{\bar{x}^2}{2}
hat p/2 => \frac{\hat{p}}{2}
hat p+1 => \hat{p}+1
hat p=x => \hat{p}=x
hat mu:=2 => \hat{\mu}:=2
hat sigma^2 => \hat{\sigma}^2
hat beta x => \hat{\beta}x
hat beta_1/2 => \frac{\hat{\beta}_1}{2}
(x+hat p)/2 => \frac{x+\hat{p}}{2}
l:=-n/2 log(2pi sigma^2)-1/(2sigma^2)sum_i=1^n (x_i-mu)^2 => l:=-\frac{n}{2}\log(2\pi\sigma^2)-\frac{1}{2\sigma^2}\sum_{i=1}^n(x_i-\mu)^2
l(w):=-y log(sigma(w x))-(1-y)log(1-sigma(w x)) => l(w):=-y\log(\sigma(wx))-(1-y)\log(1-\sigma(wx))
K:=log(sigma_2/sigma_1)+E[(X-mu_2)^2]/(2sigma_2^2)-1/2 => K:=\log(\frac{\sigma_2}{\sigma_1})+\frac{E[(X-\mu_2)^2]}{2\sigma_2^2}-\frac{1}{2}
K=log(sigma_2/sigma_1)+(sigma_1^2+(mu_1-mu_2)^2)/(2sigma_2^2)-1/2 => K=\log(\frac{\sigma_2}{\sigma_1})+\frac{\sigma_1^2+(\mu_1-\mu_2)^2}{2\sigma_2^2}-\frac{1}{2}
P(D|T)=(s p)/(s p+f(1-p)) => P(D\mid T)=\frac{sp}{sp+f(1-p)}
P(X_1>mu+sigma) => P(X_1>\mu+\sigma)
P(X=1) => P(X=1)
p(theta|x) prop theta^(a-1)(1-theta)^(b-1) => *
theta^(a-1)(1-theta)^(b-1) => \theta^{a-1}(1-\theta)^{b-1}
d/dx f(x) => \frac{d}{dx}f(x)
d/dx(x^2) => \frac{d}{dx}(x^2)
d/dx f(3) => \frac{d}{dx}f(3)
dJ/dw => \frac{dJ}{dw}
dL/dw=x => \frac{dL}{dw}=x
(dJ)/(dw) => \frac{dJ}{dw}
d/dz_1 L=p_1-y_1 => \frac{d}{dz_1}L=p_1-y_1
d/dw l(w)=(sigma(w x)-y)x => \frac{d}{dw}l(w)=(\sigma(wx)-y)x
d/dz sigma(z)=sigma(z)(1-sigma(z)) => \frac{d}{dz}\sigma(z)=\sigma(z)(1-\sigma(z))
d/dmu l=1/sigma^2 sum_i=1^n (x_i-mu) => \frac{d}{d\mu}l=\frac{1}{\sigma^2}\sum_{i=1}^n(x_i-\mu)
d^2/dw^2 l(w)=sigma(w x)(1-sigma(w x))x^2 => \frac{d^2}{dw^2}l(w)=\sigma(wx)(1-\sigma(wx))x^2
d^2/dz_1^2 L => \frac{d^2}{dz_1^2}L
partial L/partial w => \frac{\partial L}{\partial w}
partial L/partial z_k=p_k-y_k => \frac{\partial L}{\partial z_k}=p_k-y_k
partial/partial w L => \frac{\partial}{\partial w}L
partial^2 f/partial x partial y => \frac{\partial^2f}{\partial x\partial y}
f(x+h)=f(x)+f'(x)h+1/2f''(x)h^2 => *
taylor(e^x,x=0,3) => \operatorname{taylor}(e^x,x=0,3)
taylor(sigma(z),z=0,3) => \operatorname{taylor}(\sigma(z),z=0,3)
solve(d/dx f(x)=0,x) => \operatorname{solve}(\frac{d}{dx}f(x)=0,x)
subs(K,mu_2=mu_1,sigma_2=sigma_1) => \operatorname{subs}(K,\mu_2=\mu_1,\sigma_2=\sigma_1)
a:=1/2, b:=3 => a:=\frac{1}{2},b:=3
a:=1/2; c:=3 => a:=\frac{1}{2};c:=3
a:=x^n, b:=3 => a:=x^n,b:=3
f(x^2,y) => f(x^2,y)
f(x_1,x_2) => f(x_1,x_2)
f(1/2,y) => f(\frac{1}{2},y)
P(D):=1/100; P(T|D):=95/100 => P(D):=\frac{1}{100};P(T\mid D):=\frac{95}{100}
x^2<3 => x^2<3
1/x<3 => \frac{1}{x}<3
sqrt x=3 => \sqrt{x}=3
x_i=3 => x_i=3
x^n=3 => x^n=3
e^x>=1+x => e^x\ge1+x
theta_1:=2 => \theta_1:=2
y_1:T => y_{1:T}
int_0^1 x^2 dx => \int_0^1x^2\mathrm{d}x
int_-inf^inf e^-x^2 dx => \int_{-\infty}^\infty e^{-x^2}\mathrm{d}x
int_0^inf x e^(-x^2/2)dx => \int_0^\infty xe^{-\frac{x^2}{2}}\mathrm{d}x
int_0^1 theta^(k+a-1)(1-theta)^(n-k+b-1)dtheta => *
int_0^2pi sin(x)dx => \int_0^{2\pi}\sin(x)\mathrm{d}x
int_0^1x dx => \int_0^1x\mathrm{d}x
int e^(-x^2)dx => \int e^{-x^2}\mathrm{d}x
lim_x->0 sin(x)/x => \lim_{x\to0}\frac{\sin(x)}{x}
X~N(mu,sigma^2) => X\sim N(\mu,\sigma^2)
X_i iid N(mu,sigma^2) => X_i\overset{\mathrm{iid}}{\sim}N(\mu,\sigma^2)
theta~Beta(a,b) => \theta\sim\operatorname{Beta}(a,b)
X~Bernoulli(p) => X\sim\operatorname{Bernoulli}(p)
X~Bern(p) => X\sim\operatorname{Bern}(p)
X~Bin(n,1/2) => X\sim\operatorname{Bin}(n,\frac{1}{2})
X~Binomial(n,p) => X\sim\operatorname{Binomial}(n,p)
X~Poisson(lambda) => X\sim\operatorname{Poisson}(\lambda)
X~Exp(lambda) => X\sim\operatorname{Exp}(\lambda)
X~Exponential(lambda) => X\sim\operatorname{Exponential}(\lambda)
X~Uniform(0,1) => X\sim\operatorname{Uniform}(0,1)
X~Gamma(2,3) => X\sim\Gamma(2,3)
X~Normal(0,1) => X\sim\operatorname{Normal}(0,1)
X|theta~Bern(theta) => X\mid\theta\sim\operatorname{Bern}(\theta)
X in RR^(n*d) => X\in\mathbb{R}^{n\cdot d}
w in RR^d => w\in\mathbb{R}^d
p in (0,1) => p\in(0,1)
x^*:=b/a => x^\ast:=\frac{b}{a}
x_*:=b/a => x_\ast:=\frac{b}{a}
x^2|_x=3 => x^2|_{x=3}
E[X|Y=1] => E[X\mid Y=1]
[0,1) => [0,1)
KL:=3 => KL:=3
2KL+1 => 2KL+1
a:=2, lr:=1/10 => a:=2,lr:=\frac{1}{10}
w-lr g => w-lr g
⌘w^T⌘x => \mathbf{w}^T\mathbf{x}
⌘w in RR^d => \mathbf{w}\in\mathbb{R}^d
⌘X~N(0,I) => \mathbf{X}\sim N(0,I)
⌘X~N(⌘0,⌘I) => \mathbf{X}\sim N(\mathbf{0},\mathbf{I})
nabla_⌘w J(⌘w)=⌘0 => \nabla_{\mathbf{w}}J(\mathbf{w})=\mathbf{0}
norm(⌘X⌘w-⌘y)^2 => \lVert\mathbf{X}\mathbf{w}-\mathbf{y}\rVert^2
(⌘X^T⌘X+lambda ⌘I)^-1⌘X^T⌘y => (\mathbf{X}^T\mathbf{X}+\lambda\mathbf{I})^{-1}\mathbf{X}^T\mathbf{y}
(⌘1-⌘h)+x => (\mathbf{1}-\mathbf{h})+x
⌘A^2+x => \mathbf{A}^2+x
⌘x_i+b => \mathbf{x}_i+b
⌘x⌘_i+b => \mathbf{x}_i+b
⌘w⌘^T⌘x⌘_i => \mathbf{w}^T\mathbf{x}_i
⌘X⌘^T⌘X⌘+⌘I⌘ => \mathbf{X}^T\mathbf{X}+\mathbf{I}
⌘x_i-⌘mu => \mathbf{x}_i-\boldsymbol{\mu}
⌘theta-eta ⌘g => \boldsymbol{\theta}-\eta\mathbf{g}
⌘beta^T⌘x => \boldsymbol{\beta}^T\mathbf{x}
⌘Sigma^-1(⌘x-⌘mu) => \boldsymbol{\Sigma}^{-1}(\mathbf{x}-\boldsymbol{\mu})
2⌘x+1 => 2\mathbf{x}+1
⌘W⌘x+⌘b => \mathbf{W}\mathbf{x}+\mathbf{b}
hat ⌘w=x => \hat{\mathbf{w}}=x
X_i|theta~Bern(theta) => X_i\mid\theta\sim\operatorname{Bern}(\theta)
e^(-lambda|x|) => e^{-\lambda|x|}
e^-|x| => e^{-|x|}
e^-|x-mu|/b => e^{-\frac{|x-\mu|}{b}}
|x_i-mu|<=1 => |x_i-\mu|\le1
P(|bar X-mu|>=epsilon)<=sigma^2/(n epsilon^2) => P(|\bar{X}-\mu|\ge\epsilon)\le\frac{\sigma^2}{n\epsilon^2}
xbar-mu => \bar{x}-\mu
Xbar^2 => \bar{X}^2
thetahat-theta => \hat{\theta}-\theta
phat(1-phat)/n => \frac{\hat{p}(1-\hat{p})}{n}
E[xbar] => E[\bar{x}]
beta_1hat => \beta_1\hat{\placeholder{}}
e^x+1 => e^x+1
lambda(e^t-1) => \lambda(e^t-1)
e^-lambda lambda^k/k! => \frac{e^{-\lambda}\lambda^k}{k!}
lambda^k/k! => \frac{\lambda^k}{k!}
e^x/(1+e^x) => \frac{e^x}{1+e^x}
p_i=e^z_i/sum_j e^z_j => p_i=\frac{e^{z_i}}{\sum_je^{z_j}}
e^-x/2 => e^{-\frac{x}{2}}
(2pi)^(d/2) => (2\pi)^{\frac{d}{2}}
theta~Beta(a,b), X_i|theta iid Bern(theta) => \theta\sim\operatorname{Beta}(a,b),X_i\mid\theta\overset{\mathrm{iid}}{\sim}\operatorname{Bern}(\theta)
sigma(z)(1-sigma(z)) => \sigma(z)(1-\sigma(z))
1/(sigma sqrt(2pi)) e^(-z^2/2) => \frac{1}{\sigma\sqrt{2\pi}}e^{-\frac{z^2}{2}}
f''(x) => f^{\prime\prime}(x)
f'''(x)+1 => f^{\prime\prime\prime}(x)+1
1/log x => \frac{1}{\log x}
log(x)/2 => \frac{\log(x)}{2}
P(X|Y)=P(X) => P(X\mid Y)=P(X)
P(|X|<1) => P(|X|<1)
E[2|X|] => E[2|X|]
E[|X||Y] => E[|X|\mid Y]
P(X=1|Y=2) => P(X=1\mid Y=2)
f(x|mu) => f(x\mid\mu)
x^n!=3 => x^n\neq3
x!=2 => x\neq2
n!/2 => \frac{n!}{2}
1/n! => \frac{1}{n!}
(1-p)^(n-k) => (1-p)^{n-k}
(1/2)x => (\frac{1}{2})x
x^(1/2) => x^{\frac{1}{2}}
10^-3 x => 10^{-3}x
x^T A x => x^TAx
A^TA => A^TA
w^T x_i + b => w^Tx_i+b
gamma^T-1 => \gamma^{T-1}
sigma_xy => \sigma_{xy}
Var(X)/n => \frac{\operatorname{Var}(X)}{n}
E[X]/2 => \frac{E[X]}{2}
|x|/2 => \frac{|x|}{2}
abs(x)+1 => |x|+1
norm(x)/2 => \frac{\lVert x\rVert}{2}
x_n->0 => x_n\to0
theta^(t)+1 => \theta^{(t)}+1
lim_n->inf (1+1/n)^n => \lim_{n\to\infty}(1+\frac{1}{n})^n
int_0^pi/2 sin(x)dx => \int_0^{\frac{\pi}{2}}\sin(x)\mathrm{d}x
1/2 (a+b) => \frac{1}{2}(a+b)
1/2(a+b) => \frac{1}{2}(a+b)
1/n(a+b) => \frac{1}{n(a+b)}
a/b/c => \frac{\frac{a}{b}}{c}
y_i in {0,1} => y_i\in\{0,1\}
sqrt(sigma^2) => \sqrt{\sigma^2}
hat f(x) => \hat{f}(x)
hat theta_n-theta => \hat{\theta}_n-\theta
tilde x_i-x_i => \tilde{x}_i-x_i
E[X_1X_2] => E[X_1X_2]
(X_1+X_2)/2 => \frac{X_1+X_2}{2}
e^(x)*y => e^{(x)}\cdot y
x_1*y => x_1\cdot y
X_i~iid N(0,1) => X_i\overset{iid}{\sim}N(0,1)
⌘X in RR^n*d => \mathbf{X}\in\mathbb{R}^{n\cdot d}
f:RR->RR => f:\mathbb{R}\to\mathbb{R}
M_t:=beta M_t-1 +g_t => M_t:=\beta M_{t-1}+g_t
a:=1,b:=2 => a:=1,b:=2
a:=2; => a:=2;
a,b:=1,2 => a,b:=1,2
a:=b:=0 => a:=b:=0
X~P => X\sim P
X perp Y => X\perp Y
hat x => \hat{x}
a/b +c => \frac{a}{b}+c
x^n +1 => x^n+1
E[X|Y=2] => E[X\mid Y=2]
f'(3) => f^{\prime}(3)
Phi^-1(0.975) => \Phi^{-1}(0.975)
solve(x^2=4,x) => \operatorname{solve}(x^2=4,x)
grad_⌘w 1/2 ||⌘y-⌘X⌘w||^2 => \nabla_{\mathbf{w}}\frac{1}{2}\left|\left|\mathbf{y}-\mathbf{X}\mathbf{w}\right|\right|^2
grad_⌘w 1/2||⌘y-⌘X⌘w||^2=⌘0 => \nabla_{\mathbf{w}}\frac{1}{2}\left|\left|\mathbf{y}-\mathbf{X}\mathbf{w}\right|\right|^2=\mathbf{0}
grad_⌘w lambda/2 ||⌘w||^2 => \nabla_{\mathbf{w}}\frac{\lambda}{2}\left|\left|\mathbf{w}\right|\right|^2
grad_⌘w 1/n sum_i=1^n x_i => \nabla_{\mathbf{w}}\frac{1}{n}\sum_{i=1}^nx_i
nabla_⌘w^2 1/2 ||⌘w||^2 => \nabla_{\mathbf{w}}^2\frac{1}{2}\left|\left|\mathbf{w}\right|\right|^2
nabla^2_⌘w L => \nabla_{\mathbf{w}}^2L
grad_⌘x 1/||⌘x|| => \nabla_{\mathbf{x}}\frac{1}{\left|\left|\mathbf{x}\right|\right|}
nabla f(x)/||nabla f(x)|| => \frac{\nabla f(x)}{\left|\left|\nabla f(x)\right|\right|}
lim_x->0 (1-cos x)/x^2 => \lim_{x\to0}\frac{1-\cos x}{x^2}
lim_x->0 (e^x-1)/x => \lim_{x\to0}\frac{e^x-1}{x}
lim_n->inf (n+1)/n => \lim_{n\to\infty}\frac{n+1}{n}
f'(x)=lim_h->0 (f(x+h)-f(x))/h => f^\prime(x)=\lim_{h\to0}\frac{f(x+h)-f(x)}{h}
lim_x->0^+ ln x => \lim_{x\to0^+}\ln x
lim_x->0^+ x ln x => \lim_{x\to0^+}x\ln x
lim_x->0^- 1/x => \lim_{x\to0^-}\frac{1}{x}
lim_x->0 sin x/x => \lim_{x\to0}\frac{\sin x}{x}
p ln p/q => p\ln\frac{p}{q}
x_1, x_2 in (0,1) => x_1,x_2\in(0,1)
beta_0, beta_1:=1, 2 => \beta_0,\beta_1:=1,2
X_i, Y_i iid N(0,1) => X_i,Y_i\overset{iid}{\sim}N(0,1)
⌘q in RR^d_k, ⌘k in RR^d_k => \mathbf{q}\in\mathbb{R}^{d_k},\mathbf{k}\in\mathbb{R}^{d_k}
int^1_0 x^2 dx => \int_0^1x^2\mathrm{d}x
int^1_0x dx => \int_0^1x\mathrm{d}x
sum^n_i=1 i => \sum_{i=1}^ni
1/2||⌘o-⌘t||^2 => \frac{1}{2}\left|\left|\mathbf{o}-\mathbf{t}\right|\right|^2
lambda/2||⌘w||^2 => \frac{\lambda}{2}\left|\left|\mathbf{w}\right|\right|^2
1/(2n)||⌘w||^2 => \frac{1}{2n}\left|\left|\mathbf{w}\right|\right|^2
⌘x^T⌘y/||⌘x||||⌘y|| => \frac{\mathbf{x}^T\mathbf{y}}{\left|\left|\mathbf{x}\right|\right|\left|\left|\mathbf{y}\right|\right|}
⌘X in RR^(n x d) => \mathbf{X}\in\mathbb{R}^{nxd}
⌘A in RR^3*2 => \mathbf{A}\in\mathbb{R}^{3\cdot2}
⌘A in RR^3x2 => \mathbf{A}\in\mathbb{R}^{3x2}
grad_⌘theta ||⌘theta||^2 => \nabla_{\boldsymbol{\theta}}\left|\left|\boldsymbol{\theta}\right|\right|^2
E[||⌘mu||^2] => E[\left|\left|\boldsymbol{\mu}\right|\right|^2]
RSS:=3 => RSS:=3
relu(z):=max(0,z) => \operatorname{relu}(z):=\max(0,z)
KL(p,q):=p ln(p/q) => KL(p,q):=p\ln(\frac{p}{q})
|x/2|+1 => |\frac{x}{2}|+1
x^2|y| => x^2|y|
sum_i|x_i| => \sum_i|x_i|
plot(x^2,x in [-1,1]) => \operatorname{plot}(x^2,x\in[-1,1])
x_1^2+1 => x_1^2+1
x^2/2 => \frac{x^2}{2}
x_i/n => \frac{x_i}{n}
a/b+c => \frac{a}{b}+c
a/(b+c) => \frac{a}{b+c}
1/tau^2+1/sigma^2 => \frac{1}{\tau^2}+\frac{1}{\sigma^2}
Var(theta|y)=1/(1/tau^2+1/sigma^2) => \operatorname{Var}(\theta\mid y)=\frac{1}{\frac{1}{\tau^2}+\frac{1}{\sigma^2}}
dl/dp=k/p-(n-k)/(1-p) => \frac{dl}{dp}=\frac{k}{p}-\frac{n-k}{1-p}
w(a-w m)/sigma^2-m => \frac{w(a-wm)}{\sigma^2}-m
partial D/partial sigma_1=sigma_1/sigma_2^2-1/sigma_1 => \frac{\partial D}{\partial\sigma_1}=\frac{\sigma_1}{\sigma_2^2}-\frac{1}{\sigma_1}
partial K/partial s_i=s_i-1/s_i => \frac{\partial K}{\partial s_i}=s_i-\frac{1}{s_i}
delta_ij-1/d-u_i u_j/d => \delta_{ij}-\frac{1}{d}-\frac{u_iu_j}{d}
sum_i=1^n (x_i-1)^2 => \sum_{i=1}^n(x_i-1)^2
partial L/partial z_c=p_c-1 => \frac{\partial L}{\partial z_c}=p_c-1
e^-x/t+1 => e^{-\frac{x}{t}}+1
d ln t/dt=1/t => \frac{d\ln t}{dt}=\frac{1}{t}
d ln f(x)/dx => \frac{d\ln f(x)}{dx}
partial ln pi_a/partial theta_k=delta_ak-pi_k => \frac{\partial\ln\pi_a}{\partial\theta_k}=\delta_{ak}-\pi_k
pi_a partial l_a/partial theta_k => \pi_a\frac{\partial l_a}{\partial\theta_k}
partial^2 ln p/partial theta^2 => \frac{\partial^2\ln p}{\partial\theta^2}
partial/partial x f => \frac{\partial}{\partial x}f
2ln t/t => 2\ln\frac{t}{t}
x_t-1/2 => \frac{x_{t-1}}{2}
xbar => \bar{x}
ii => \imaginaryI
e^iipi=-1 => e^{\imaginaryI\pi}=-1
e^iitheta=cos theta+ii sin theta => e^{\imaginaryI\theta}=\cos\theta+\imaginaryI\sin\theta
e^iitheta+1 => e^{\imaginaryI\theta}+1
e^-iitheta => e^{-\imaginaryI\theta}
e^2pi ii => e^{2\pi}\imaginaryI
e^2piiit => e^{2\pi\imaginaryI t}
(a+bii)(a-bii) => (a+b\imaginaryI)(a-b\imaginaryI)
1/(a+bii) => \frac{1}{a+b\imaginaryI}
(a+bii)/2ii => \frac{a+b\imaginaryI}{2\imaginaryI}
ii^2=-1 => \imaginaryI^2=-1
x_i ii => x_i\imaginaryI
A_ii+1 => A_{ii}+1
A_ii^2 => A_{ii}^2
Sigma_ii => \Sigma_{ii}
sum_i=1^n A_ii => \sum_{i=1}^nA_{ii}
A_iij => A_{iij}
z^2|_z=ii => z^2|_{z=\imaginaryI}
int_ii^1 z dz => \int_{\imaginaryI}^1zdz
lim_z->ii z^2 => \lim_{z\to\imaginaryI}z^2
2pii => 2\pi i
phii => \phi i
X_i iid N(0,ii) => X_i\overset{iid}{\sim}N(0,\imaginaryI)
thetahat => \hat{\theta}
sum_i=1^n x_i => \sum_{i=1}^nx_i
beta:=9/10 => \beta:=\frac{9}{10}
f(x):=x^2 => f(x):=x^2
(a+b)^2=a^2+b^2 => (a+b)^2=a^2+b^2
x in (0,1) => x\in(0,1)
n in NN => n\in\mathbb{N}
X_i iid N(0,1) => X_i\overset{iid}{\sim}N(0,1)
y_i ind N(beta x_i,sigma^2) => y_i\overset{ind}{\sim}N(\beta x_i,\sigma^2)
E[X^2] => E[X^2]
Var(X) => \operatorname{Var}(X)
Cov(X,Y) => \operatorname{Cov}(X,Y)
P(X<=1) => P(X\leq1)
P(a<X<=b) => P(a<X\leq b)
P(|X-mu|>c) => P(|X-\mu|>c)
E[X|Y] => E[X\mid Y]
Var[X|Y] => \operatorname{Var}[X\mid Y]
X|Y~N(Y,1) => X\mid Y\sim N(Y,1)
f(x)|_x=3 => f(x)|_{x=3}
[x^2]_0^1 => [x^2]_0^1
sigma(⌘X⌘w) => \sigma(\mathbf{X}\mathbf{w})
e^⌘z /(⌘1^T e^⌘z) => \frac{e^{\mathbf{z}}}{\mathbf{1}^Te^{\mathbf{z}}}
⌘p:=e^⌘z/(⌘1^T e^⌘z) => \mathbf{p}:=\frac{e^{\mathbf{z}}}{\mathbf{1}^Te^{\mathbf{z}}}
ln(⌘p) => \ln(\mathbf{p})
ell(⌘w):=-⌘y^T ln sigma(⌘X⌘w)-(⌘1-⌘y)^T ln(⌘1-sigma(⌘X⌘w)) => \ell(\mathbf{w}):=-\mathbf{y}^T\ln\sigma(\mathbf{X}\mathbf{w})-(\mathbf{1}-\mathbf{y})^T\ln(\mathbf{1}-\sigma(\mathbf{X}\mathbf{w}))
nabla ell(⌘w)=⌘X^T(sigma(⌘X⌘w)-⌘y) => \nabla\ell(\mathbf{w})=\mathbf{X}^T(\sigma(\mathbf{X}\mathbf{w})-\mathbf{y})
nabla_⌘z^2 ln(⌘1^T e^⌘z)=diag(⌘p)-⌘p⌘p^T => \nabla_{\mathbf{z}}^2\ln(\mathbf{1}^Te^{\mathbf{z}})=\operatorname{diag}(\mathbf{p})-\mathbf{p}\mathbf{p}^T
max(⌘z,0) => \max(\mathbf{z},0)
solve(x+y=3,x-y=1,x,y) => \operatorname{solve}(x+y=3,x-y=1,x,y)
||⌘w||_2^2 => \left|\left|\mathbf{w}\right|\right|_2^2
||⌘A||_F => \left|\left|\mathbf{A}\right|\right|_F
partial l/partial sigma^2 => \frac{\partial l}{\partial\sigma^2}
`.trim().split('\n').map(x => x.split(' => ')), lines = all.filter((x, i) => part ? i % +part[2] === part[1] - 1 : !only || x[0].includes(only));
const drop = new Set(['\\left', '\\right', '\\,', '\\Bigr', '\\mathrm']), rename = {'\\lbrack': '[', '\\rbrack': ']', '\\ast': '*', '\\ge': '\\geq', '\\le': '\\leq', '\\lvert': '|', '\\rvert': '|', '\\lbrace': '\\{', '\\rbrace': '\\}'};
const letterwise = s => { for (let i; (i = s.search(/\\(mathbf|boldsymbol|bm)\{/)) >= 0;) { let j = s.indexOf('{', i), k = j, d = 0; do d += s[k] === '{' ? 1 : s[k] === '}' ? -1 : 0; while (d && ++k); s = s.slice(0, i) + s.slice(j + 1, k).replace(/\\[a-zA-Z]+|[a-zA-Z]/g, (x, at, all) => /[\^_]\{?$/.test(all.slice(0, at)) ? x : x[0] === '\\' && x !== '\\mu' ? x : `\\B${x.replace('\\', '')}${/^[a-z]/i.test(all[at + x.length] ?? '') ? ' ' : ''}`) + s.slice(k + 1); } return s; };      // MathLive writes bold W next to bold x as one bold Wx
const plain = s => { let t = (letterwise(s.replace(/\\operatorname\{\\mathrm\{([^}]*)\}\}/g, '\\operatorname{$1}').replace(/\\mathrm\{(\w\w+)\}/g, '$1')).match(/\\[a-zA-Z]+|\\.|\S/g) || []).filter(x => !drop.has(x)).map(x => rename[x] ?? x), n; do { n = t.length; t = t.flatMap((x, i) => x === '{' && t[i + 2] === '}' || x === '}' && t[i - 2] === '{' ? [] : [x]); } while (t.length < n); return t.join(' '); };
const b = await launch(dir), keypad = !!process.env.KEYPAD, p = await b.newPage(keypad ? phone : {viewport: {width: 1300, height: 900}}), errs = [];
p.setDefaultTimeout(4000 * patience); p.on('pageerror', e => errs.push(e.message));
await p.goto(url); await p.waitForFunction(() => window.sheet?.fresh); const tap = tapper(p), fresh = () => keypad ? p.evaluate(() => sheet.fresh()) : p.click('#new'); await fresh(); await p.waitForFunction(() => document.activeElement?.tagName === 'MATH-FIELD');      // the cursor is placed a moment after the sheet opens, and that must not happen while the next one is typed in
const was = await p.evaluate(() => sheet.cells[0].id);
await p.route('**/api/eval', r => r.fulfill({status: 200, body: ''})); await fresh(); await p.waitForFunction(was => sheet.cells[0] && sheet.cells[0].id !== was && document.activeElement?.tagName === 'MATH-FIELD', was);        // only the typing is tested here
let bad = 0;
for (const [keys, want] of lines) {
  if (keypad) { await tap(keys); await tap('\n'); }
  else for (const ch of keys) await (ch === '⌘' ? p.keyboard.press(cmd + '+b') : p.keyboard.type(ch));      // ⌘ is ⌘B
  if (!keypad) await p.keyboard.press('Enter');
  const got = await p.evaluate(() => { const c = sheet.cells.filter(c => c.type === 'math').at(-2); return c && sheet.view.get(c.id).field.value; });
  if (want === '*' ? /placeholder/.test(got) : plain(got) !== plain(want)) { bad++; console.log(`FAIL ${keys}\n     got  ${got}\n     want ${want}`); } else if (want === '*') console.log(`note ${keys}  gives  ${got}`);
}
const inHelp = await p.evaluate(() => [...document.querySelectorAll('#keys table:not(.markdown) code')].map(c => c.textContent.replace(/⌘B/g, '⌘'))), known = new Set(all.map(l => l[0]));
if (!only || part?.[1] === '1') for (const h of inHelp) if (!known.has(h)) { bad++; console.log(`FAIL Help shows ${h}, which is not one of these lines`); }
if (errs.length) { bad++; console.log('page errors:', errs); }
await b.close(); console.log(bad ? `${bad} of ${lines.length} FAILED` : `ALL ${lines.length} PASS`);
