"""Lines that two independent reviews found wrong on 2026-12-28, with the right answers.

Shorthand: ~ is \\sim, ~iid and ~ind stack the word on it, and E[, Var[, Cov[ are the operators.
"!true" means anything but true: an open verdict or a refusal is acceptable where a proof is hard."""
import re

D, R, X = "decl", "REFUSED*", "ERROR*"
T, F = "true", "false"


def long(s):
    s = re.sub(r"~(iid|ind)", lambda m: r"\overset{\mathrm{%s}}{\sim}" % m[1], s).replace("~", r"\sim ")
    s = re.sub(r"(?<![A-Za-z{\\])(E|Var|Cov)\[", lambda m: r"\operatorname{%s}[" % m[1], s)
    s = re.sub(r"(?<![A-Za-z{\\])(Exp|Poisson|Binomial|Bernoulli|Uniform|Gamma|Beta)\(", lambda m: r"\mathrm{%s}(" % m[1], s)
    s = re.sub(r"(?<![A-Za-z{\\])N\(", lambda m: r"\mathcal{N}(", s)
    return re.sub(r"@(\d+)", lambda m: r"\htmlData{ref=c%d}{(%s)}" % (int(m[1]) - 1, m[1]), s)


SOFT = (r"s_i:=\frac{e^{z_i}}{\sum_{k=1}^Ke^{z_k}}", "rule")
SHEETS = {
 # ---- first review
 "A1 entries in integrals": [(r"\int_{-\infty}^\infty e^{-\frac12\sum_{i=1}^n(x_i-\mu)^2}d\mu=3", "!true"), (r"\int_0^\infty\lambda e^{-\lambda\sum_{i=1}^nx_i}d\lambda=5", "!true"), (r"f:\mathbb{R}\to\mathbb{R}", D), (r"\sum_{k=0}^\infty r^k\int_0^1f(x)dx=0", "!true"), (r"\sum_{k=0}^\infty r^k\sum_{i=1}^nx_i=0", "!true")],
 "A2 softmax, three classes": [(r"s_i:=\frac{e^{z_i}}{\sum_{k=1}^3e^{z_k}}", "rule"), (r"\frac{\partial s_i}{\partial z_i}=s_i(1-s_i)", T), (r"\frac{\partial s_i}{\partial z_i}=s_i", F)],
 "A3 one class": [SOFT, (r"\frac{\partial}{\partial z_j}(-\ln s_1)=s_j", F), (r"\frac{\partial}{\partial z_j}(-\ln s_1)=s_j-\delta_{1j}", T), (r"\frac{\partial}{\partial z_j}(z_1^2)=0", F), (r"\frac{\partial s_i}{\partial z_j}=s_i(\delta_{ij}-s_j)", T)],
 "A4 entries of a vector": [(r"\mathbf{x},\mathbf{y},\mathbf{a}\in\mathbb{R}^n", D), (r"\frac{\partial}{\partial x_1}\lVert\mathbf{x}\rVert^2=0", F), (r"\frac{\partial}{\partial x_1}\lVert\mathbf{x}\rVert^2=2x_1", T), (r"\frac{\partial}{\partial x_1}(\mathbf{a}^T\mathbf{x})=0", F), (r"\frac{\partial}{\partial x_1}(\mathbf{a}^T\mathbf{x})=a_1", T), (r"\mathbf{x}^T\mathbf{x}=\sum_{i=1}^nx_i^2", T), (r"\mathbf{x}^T\mathbf{y}=\sum_{i=1}^nx_iy_i", T), (r"f(\mathbf{x}):=\sum_{i=1}^nx_i^2", None), (r"f(2\mathbf{x})=f(\mathbf{x})", F), (r"f(2\mathbf{x})=4f(\mathbf{x})", "!false"), (r"\mathbf{z}:=\mathbf{x}+\mathbf{y}", None), (r"z_1=x_1+y_1", T)],
 "A5 a general entry": [(r"\mathbf{x}\in\mathbb{R}^3", D), (r"\frac{\partial}{\partial x_j}\lVert\mathbf{x}\rVert^2=0", F), (r"\frac{\partial}{\partial x_j}\lVert\mathbf{x}\rVert^2=2x_j", T)],
 "A6 ranges of sums": [(r"\frac{\partial}{\partial x_1}\sum_{i=2}^nx_i^2=2x_1", F), (r"\frac{\partial}{\partial x_n}\sum_{i=1}^{n-1}x_i^2=2x_n", F), (r"L:=\sum_{t=2}^n(x_t-\phi x_{t-1})^2", None), (r"\frac{\partial L}{\partial x_1}=-2\phi(x_2-\phi x_1)", T)],
 "A7 a derivative at a name in use": [(r"f(x):=ax^2", None), (r"f'(a)=3a^2", F), (r"f'(a)=2a^2", T), (r"g(x):=\frac{\partial}{\partial w}(wx)", None), (r"g(w)=2w", F), (r"g(w)=w", T)],
 "A8 two names for one thing": [(r"a:=z", None), (r"L:=az", None), (r"\frac{\partial L}{\partial a}=2z", F)],
 "B1 poles": [(r"\int_{-a}^a\frac{1}{x^2}dx=-\frac2a", "!true"), (r"\int_{-a}^a\frac{1}{x^3}dx=0", "!true"), (r"\int_{-\infty}^\infty\frac1{x^2}dx", r"\infty"), (r"\int_{-\infty}^\infty\frac{x}{\pi(1+x^2)}dx", X), (r"\int_{-\infty}^{-1}\frac1{x^2}dx", "1"), (r"\int_a^b\frac1{x^2}dx=\frac1a-\frac1b", T)],
 "B1 a condition stays": [(r"S:=\int_a^b\frac{1}{x^2}dx", None), (r"a:=-1", "-1"), (r"b:=1", "1"), (r"S", r"\infty")],
 "B2 binomial sums": [(r"\sum_{k=1}^n\binom{n+1}{k}=2^{n+1}-1", F), (r"\sum_{k=1}^n\binom{n+1}{k}=2^{n+1}-2", T), (r"\sum_{k=0}^n\binom{n}{k}=2^n", T)],
 "B3 letters SymPy uses for constants": [(r"\int 2k\,dk=5k", F), (r"\int c\,dc=7c^3", F), (r"\int K^2dK=\sin K", F), (r"\int k\,dk=\frac{k^2}{2}+C", T)],
 "B4 example (i)": [(r"\sum_{i=1}^mx^{(i)}=mx^{(i)}", F), (r"\frac1m\sum_{i=1}^m(y^{(i)}-wx^{(i)})^2", None), (r"\theta^{(t+1)}", R)],
 "B5 declared sets hold": [(r"x\in\mathbb{R}_{>0}", D), (r"y:=|x|", "x"), (r"x:=-3", X)],
 "B5 whole numbers hold": [(r"k\in\mathbb{N}", D), (r"y:=\cos(2\pi k)", "1"), (r"k:=\frac12", X)],
 "B6 derivative by a formula": [(r"L:=\ln\sigma", None), (r"v:=\sigma^2", None), (r"\frac{\partial L}{\partial v}", R)],
 "B7 numbers": [(r"\eta:=1e-3", R), (r"0.66\approx\frac23", T), (r"\frac23\approx0.67", T), (r"\frac23\approx0.60", F)],
 "B8 empty sums": [(r"\sum_{i=1}^n1=n", T), (r"\sum_{i=2}^n1=n-1", T), (r"\sum_{i=1}^nx_{2i}", R), (r"x_{2i}", R)],
 "C1 antiderivatives": [(r"\int(x-\mu)dx=\frac{(x-\mu)^2}{2}", T), (r"\int(ax+b)^2dx=\frac{(ax+b)^3}{3a}", T), (r"\int\frac1xdx=\ln|x|", T), (r"\int xdx=\frac{x^2}{2}+C_1", T), (r"\int\cos(ax)dx=\frac{\sin(ax)}{a}", T), (r"\int xdx=x^2", F)],
 "C2 a constant weight": [(r"w_i:=\frac1n", "rule"), (r"\sum_{i=1}^nw_i=1", T), (r"\mu_i:=\mu", "rule"), (r"\sum_{i=1}^n\mu_i=n\mu", T)],
 "C3 positive entries": [(r"x_i\in\mathbb{R}_{>0}", D), (r"(\sum_{i=1}^nx_i)^2\geq\sum_{i=1}^nx_i^2", "!false"), (r"\sum_{i=1}^nx_i>0", F), (r"n\in\mathbb{N}", D), (r"\sum_{i=1}^nx_i>0", "!false")],        # false for n = 0
 "C4 a vector gets values": [(r"\mathbf{x}\in\mathbb{R}^n", D), (r"S:=\sum_{i=1}^nx_i", None), (r"\mathbf{x}:=\begin{bmatrix}1\\2\\3\end{bmatrix}", None), (r"n:=3", "3"), (r"S", "6")],
 "D1 test points": [(r"\mathbf{X}\in\mathbb{R}^{n\times d}", D), (r"\mathbf{y}\in\mathbb{R}^n", D), (r"(\mathbf{X}^T\mathbf{X})^{-1}\mathbf{X}^T\mathbf{y}=\mathbf{X}^T\mathbf{y}", F), (r"\operatorname{tr}(\mathbf{X}(\mathbf{X}^T\mathbf{X})^{-1}\mathbf{X}^T)=d", T)],
 "D2 limits": [(r"\beta\in(0,1)", D), (r"\lim_{t\to\infty}(1-\beta^t)=1", T), (r"\lim_{x\to0}\sin(\frac1x)", X), (r"\ln(x-x)\geq2", X), (r"(1-\beta)\sum_{i=1}^t\beta^{t-i}=1-\beta^t", T)],
 "D3 solve": [(r"\operatorname{solve}(x^3=a,x)", None), (r"\operatorname{solve}(x^2=4,x)", r"x=-2\quad\text{or}\quad x=2"), (r"\sqrt{x^2}=x", F), (r"\ln(cd)=\ln c+\ln d", T), (r"\max(a,b)\geq a", T)],
 "F sums": [(r"\sum_{k=0}^nr^k=\frac{1-r^{n+1}}{1-r}", "!false"), (r"\sum_{i=1}^nx_i-\sum_{i=1}^{n-1}x_i=x_n", T), (r"\sum_{i=1}^n(x_{i+1}-x_i)=x_{n+1}-x_1", T), (r"\frac{\partial}{\partial x_1}\sum_{i=1}^nx_iy_i=y_1", T)],
 # ---- second review
 "1 a function evaluated at a name inside it": [(r"X~P", D), (r"R(c):=E[(X-c)^2]", None), (r"m:=E[X]", None), (r"R'(m)=0", T), (r"R(m)=Var[X]", T)],
 "1b": [(r"X~N(\mu,\sigma^2)", D), (r"R(c):=E[(X-c)^2]", None), (r"R''(\mu)=2", T), (r"\ell(m):=-\frac{(X-m)^2}{2\sigma^2}", None), (r"E[\ell'(\mu)]=0", T), (r"E[\ell'(\mu)^2]=\frac1{\sigma^2}", T), (r"E[\ell'(\mu)^2]=\sigma^2", F)],
 "1c": [(r"\mathbf{v},\mathbf{u}\in\mathbb{R}^n", D), (r"L(\mathbf{u}):=\mathbf{u}^T\mathbf{v}", None), (r"g(\mathbf{u}):=\nabla_{\mathbf{u}}L(\mathbf{u})", None), (r"g(\mathbf{v})=\mathbf{v}", T), (r"g(\mathbf{v})=2\mathbf{v}", F)],
 "2 draws outside the sum": [(r"X_i~iid(\mu,\sigma^2)", D), (r"Var[X_1+\sum_{i=2}^nX_i]=n\sigma^2", T), (r"Cov[X_1,\sum_{i=2}^nX_i]", "0"), (r"Cov[X_n,\sum_{i=1}^{n-1}X_i]=\sigma^2", F), (r"m:=\frac1n\sum_{i=1}^nX_i", None), (r"Var[X_{n+1}-m]=\sigma^2(1+\frac1n)", T), (r"E[\sum_{i=1}^n\sum_{j=i+1}^nX_iX_j]=\frac{n(n-1)}2\mu^2", T), (r"E[\sum_{i=1}^n\sum_{j=1}^nX_iX_j]=n^2\mu^2", "!true")],
 "3 inside a determinant": [(r"X~Bernoulli(\frac12)", D), (r"\mathbf{A}\in\mathbb{R}^{n\times n}", D), (r"Var[\det(\mathbf{A}+X\mathbf{I})]=0", "!true"), (r"E[X\det(\mathbf{A}+X\mathbf{I})]=E[X]E[\det(\mathbf{A}+X\mathbf{I})]", "!true"), (r"E[\operatorname{tr}(\mathbf{A}+X\mathbf{I})]=\operatorname{tr}(\mathbf{A})+\frac n2", "!false")],
 "5 regression draws": [(r"y_i~iidN(\beta x_i,\sigma^2)", R), (r"y_i~indN(\beta x_i,\sigma^2)", D), (r"E[y_1]=\beta x_1", T), (r"E[y_1]=E[y_2]", F), (r"b:=\frac{\sum_{i=1}^nx_iy_i}{\sum_{i=1}^nx_i^2}", None), (r"E[b]=\beta", T), (r"Var[b]=\frac{\sigma^2}{\sum_{i=1}^nx_i^2}", T), (r"Var[b]=\frac{\sigma^2}{n}", F), (r"E[y_1y_2]=\beta^2x_1x_2", T), (r"E[y_1^2]=\beta^2x_1^2", F)],
 "5 unequal variances": [(r"X_i~ind(\mu_i,\sigma_i^2)", D), (r"Var[\sum_{i=1}^nX_i]=\sum_{i=1}^n\sigma_i^2", T), (r"E[\sum_{i=1}^nX_i]=\sum_{i=1}^n\mu_i", T), (r"E[X_1X_2]=\mu_1\mu_2", T), (r"Var[X_1]=Var[X_2]", F)],
 "6 the same distribution": [(r"X,Y~iidP", D), (r"E[X]=E[Y]", "!false"), (r"E[(X-Y)^2]=2Var[X]", "!false"), (r"E[X^2]=E[X]^2", F)],
 "6b": [(r"X_i~iidP", D), (r"E[\frac{X_1}{X_1+X_2}]=\frac12", "!false"), (r"E[X_1]=E[X_2]", T)],
 "7 independence arrives later": [(r"X~P", D), (r"Y~P", D), (r"c:=Cov[X,Y]", None), (r"c=0", F), (r"X\perp Y", D), (r"c=0", T)],
 "7 independence ends": [(r"X,Y~iidN(0,1)", D), (r"X,Y~P", D), (r"E[XY]=E[X]E[Y]", F)],
 "7 a sample and a variable": [(r"X_i~iidP", D), (r"Y~P", D), (r"X_i\perp Y", D), (r"E[X_1Y]=E[X_1]E[Y]", T), (r"X~N(0,1)", D), (r"E[XY]=E[X]E[Y]", "!true")],
 "8 only names": [(r"X~P", D), (r"Y~P", D), (r"X+Y~N(0,2)", R), (r"2X~N(0,1)", R), (r"X+Y\perp Y", R), (r"E[XY]=E[X]E[Y]", F)],
 "9 random parameters": [(r"\theta~N(0,\tau^2)", D), (r"X~N(\theta,\sigma^2)", R)],
 "9 random limits": [(r"X_i~iid(\mu,\sigma^2)", D), (r"N~Poisson(\lambda)", D), (r"E[\sum_{i=1}^NX_i]", X)],
 "10 pairs": [(r"X~P", D), (r"Y~P", D), (r"Z~P", D), (r"X\perp Y", D), (r"Y\perp Z", D), (r"E[XYZ]=E[XZ]E[Y]", "!true"), (r"X\perp Y\perp Z", D), (r"E[XYZ]=E[X]E[Y]E[Z]", T)],
 "11 moment generating function": [(r"X~Exp(\lambda)", D), (r"M:=E[e^{tX}]", None), (r"\lambda:=1", "1"), (r"t:=2", "2"), (r"M", r"\infty"), (r"M=-1", "!true")],
 "11b": [(r"X~Exp(1)", D), (r"E[e^{tX}]>0", "!false")],
 "12 integrals": [(r"X~Beta(\frac{24}5,\frac52)", D), (r"E[\frac1X]", r"\frac{63}{38}"), (r"E[\sqrt X]>0", T), (r"Y~N(0,1)", D), (r"E[\frac1Y]", X), (r"E[\ln Y]", X), (r"E[\sqrt Y]", X), (r"E[e^{Y^2/4}]", r"\sqrt{2}"), (r"E[\frac1{1-Y}]", X)],
 "12 beta": [(r"X~Beta(a,b)", D), (r"E[\frac1X]=\frac{a+b-1}{a-1}", T), (r"E[\frac X{1-X}]=\frac a{b-1}", T), (r"E[X]=\frac{a}{a+b}", T), (r"E[1-X]=\frac{a}{a+b}", F)],
 "13 gamma": [(r"X~Gamma(a,b)", D), (r"E[\frac1X]=\frac{b}{a-1}", T), (r"E[\frac1X]=\frac ba", F), (r"E[X^2]=\frac{a(a+1)}{b^2}", T)],
 "14 derivatives at 0": [(r"\mathbf{A},\mathbf{B}\in\mathbb{R}^{n\times n}", D), (r"h(t):=\ln\det(\mathbf{A}+t\mathbf{B})", None), (r"h'(0)=\operatorname{tr}(\mathbf{A}^{-1}\mathbf{B})", T), (r"h'(0)=\operatorname{tr}(\mathbf{B})", F), (r"U~Uniform(0,\theta)", D), (r"M(t):=E[e^{tU}]", None), (r"M'(0)=\frac\theta2", T)],
 "15 parameters in range": [(r"X~N(0,1-r^2)", D), (r"E[X^2]\geq0", T), (r"E[X^2]=1-r^2", T), (r"Y~Bernoulli(1-p)", D), (r"Var[Y]\geq0", T), (r"W~Exp(\lambda_1+\lambda_2)", D), (r"E[W]>0", T), (r"U~Uniform(-c,c)", D), (r"Var[U]=\frac{c^2}3", T)],
 "16 support": [(r"X~Bernoulli(p)", D), (r"X^2=X", T), (r"Z~Exp(\lambda)", D), (r"Z\geq0", T), (r"|Z|=Z", T), (r"Y~N(0,1)", D), (r"Y\geq0", F), (r"|Y|=Y", F)],
 "17 a random argument": [(r"X~N(\mu,\sigma^2)", D), (r"m(x):=E[(x-X)^2]", None), (r"m(X)", X), (r"m(\mu)=\sigma^2", T)],
 "17 a new distribution": [(r"X~P", D), (r"a:=E[X^2]", None), (r"X~N(0,1)", D), (r"E[X^2]", "1")],
 "17 one draw of a sample": [(r"X_i~iid(\mu,\sigma^2)", D), (r"X_1~N(0,1)", R), (r"E[\sum_{i=1}^nX_i]=n\mu", T)],
 "17 a sample and a vector": [(r"\epsilon_i~iid(0,\sigma^2)", D), (r"\boldsymbol{\epsilon}\in\mathbb{R}^n", R), (r"E[\epsilon_1]", "0"), (r"Var[\sum_{i=1}^nx_i\epsilon_i]=\sigma^2\sum_{i=1}^nx_i^2", T)],
 "18 ways to write E": [(r"X~N(\mu,\sigma^2)", D), (r"\operatorname{E}X=\mu", R), (r"Var[X]=E[X^2]-\operatorname{E}^2[X]", R), (r"\operatorname{E}(X-\mu)^2=\sigma^2", R), (r"\operatorname{SD}[X]", R), (r"Y~t_5", R)],
}
CASES = {"review " + k: [(long(l), w) for l, w in v] for k, v in SHEETS.items()}
