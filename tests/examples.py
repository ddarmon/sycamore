"""Write the example sheets. Usage: python tests/examples.py <folder>"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from sycamore.notebook import to_notebook
N = r"\left\lVert%s\right\rVert^2"
LS = r"\frac{1}{2}" + N % r"\mathbf{X}\mathbf{w}-\mathbf{y}"
ASK = r"=\placeholder{}"
HOW = "Work each one out on paper, type your answer in the box, and press Return. The sheet says whether it is right, and gives a counterexample when it is not. To see an answer, delete the box and press Return."
SHEETS = {
 "Example - Adam, two steps": [
  "# Adam, two steps\n\nThe rules are typed once, as they appear on paper. The arithmetic is exact. Change a gradient below and press Return: everything after it updates.",
  r"!\beta_1:=\frac{9}{10},\;\beta_2:=\frac{999}{1000},\;\eta:=\frac{1}{100}", "Starting values and the two gradients:",
  r"!M_0:=V_0:=0,\;\theta_0:=1", r"!g_1:=\frac{1}{5},\;g_2:=-\frac{1}{10}", "The update rules:",
  r"!M_t:=\beta_1M_{t-1}+\left(1-\beta_1\right)g_t", r"!V_t:=\beta_2V_{t-1}+\left(1-\beta_2\right)g_t^2",
  r"!\hat{M}_t:=\frac{M_t}{1-\beta_1^t}", r"!\hat{V}_t:=\frac{V_t}{1-\beta_2^t}", r"!\theta_t:=\theta_{t-1}-\eta\frac{\hat{M}_t}{\sqrt{\hat{V}_t}}",
  "Results:", r"!\hat{M}_1,\;\theta_1", r"!M_2,\;\theta_2"],
 "Example - checking a derivation": [
  "# Checking a derivation\n\nA line with $=$ is checked. A line that *starts* with $=$ continues the line above it, so you can copy a derivation from paper and see which step breaks.",
  r"!\mathbf{a},\mathbf{w}\in\mathbb{R}^2", r"!\left(\mathbf{a}^{\mathsf{T}}\mathbf{w}\right)\mathbf{a}=\left(\mathbf{a}\mathbf{a}^{\mathsf{T}}\right)\mathbf{w}",
  "The gradient of a least-squares loss:", r"!\mathbf{A}\in\mathbb{R}^{3\times2}", r"!\mathbf{y}\in\mathbb{R}^3",
  r"!\nabla_{\mathbf{w}}\left(\frac{1}{2}\left\lVert\mathbf{A}\mathbf{w}-\mathbf{y}\right\rVert^2\right)=\mathbf{A}^{\mathsf{T}}\left(\mathbf{A}\mathbf{w}-\mathbf{y}\right)",
  "A step with a deliberate mistake:", r"!\left(p+q\right)^2", r"!=p^2+q^2", r"!\left(p+q\right)^2=p^2+2pq+q^2"],
 "Example - backpropagation": [
  "# Backpropagation through one unit\n\nEach name stands for its definition, so $\\partial L/\\partial z$ is the derivative of the loss as a function of $z$, as in the usual notation.",
  r"!z:=wx+b", r"!a:=\frac{1}{1+e^{-z}}", r"!L:=\frac{1}{2}\left(a-y\right)^2", "The local derivatives:",
  r"!\frac{\partial L}{\partial a}=a-y", r"!\frac{\partial a}{\partial z}=a\left(1-a\right)", r"!\frac{\partial z}{\partial w}=x", "The chain rule puts them together:",
  r"!\frac{\partial L}{\partial w}=\frac{\partial L}{\partial a}\frac{\partial a}{\partial z}\frac{\partial z}{\partial w}", r"!\frac{\partial L}{\partial w}=\left(a-y\right)a\left(1-a\right)x"],
 "Example - Bayes": [
  "# Bayes' rule\n\nDeclare the first variable, then the second one given the first. The bar is the | key.\n\n## A medical test\n\nOne person in a hundred has the disease. The test finds 95% of the cases, and it is wrong for 5% of the healthy.",
  r"!D\sim\operatorname{Bernoulli}\left(\frac{1}{100}\right)", r"!T\mid D\sim\operatorname{Bernoulli}\left(\frac{1}{20}+\frac{9}{10}D\right)",
  r"!P\left(T=1\right)", r"!P\left(D=1\mid T=1\right)", r"!P\left(D=1\mid T=1\right)=\frac{P\left(T=1\mid D=1\right)P\left(D=1\right)}{P\left(T=1\right)}",
  "## Two normal classes give the logistic function\n\nWith equal variances, the probability of class 1 given $x$ is a logistic function of a line in $x$:",
  r"!Y\sim\operatorname{Bernoulli}\left(\frac{1}{2}\right)", r"!X\mid Y\sim\mathcal{N}\left(\mu Y,\sigma^2\right)",
  r"!P\left(Y=1\mid X=x\right)=\frac{1}{1+e^{-\left(\frac{\mu}{\sigma^2}x-\frac{\mu^2}{2\sigma^2}\right)}}",
  "## A normal mean with a normal prior\n\nThe posterior mean shrinks the observation toward the prior mean, and the precisions add:",
  r"!\theta\sim\mathcal{N}\left(m,\tau^2\right)", r"!Z\mid\theta\sim\mathcal{N}\left(\theta,\sigma^2\right)", r"!\operatorname{E}\left[\theta\mid Z\right]",
  r"!\operatorname{E}\left[\theta\mid Z\right]=m+\frac{\tau^2}{\tau^2+\sigma^2}\left(Z-m\right)", r"!\frac{1}{\operatorname{Var}\left[\theta\mid Z\right]}=\frac{1}{\tau^2}+\frac{1}{\sigma^2}",
  "## Practice\n\n" + HOW, r"!q\sim\operatorname{Beta}\left(a,b\right)", r"!K\mid q\sim\operatorname{Binomial}\left(n,q\right)",
  r"!\operatorname{E}\left[q\mid K=k\right]" + ASK, r"!\operatorname{E}\left[K\right]" + ASK, r"!r\sim\operatorname{Gamma}\left(a,b\right)", r"!N\mid r\sim\operatorname{Poisson}\left(r\right)",
  r"!\operatorname{E}\left[r\mid N=k\right]" + ASK, r"!\operatorname{Var}\left[N\right]" + ASK],
 "Example - logistic regression and softmax": [
  "# Logistic regression and softmax\n\nThe sizes are letters here, so each result holds for every number of observations and features. A function of one number, such as $\\sigma$, is applied to each entry of a vector. For a bold 1, press ⌘B and then 1. It takes its size from the line it is in.\n\n## Logistic regression",
  r"!\mathbf{X}\in\mathbb{R}^{n\times d}", r"!\mathbf{w}\in\mathbb{R}^{d}", r"!\mathbf{y}\in\mathbb{R}^{n}", r"!\sigma\left(z\right):=\frac{1}{1+e^{-z}}",
  r"!\ell\left(\mathbf{w}\right):=-\mathbf{y}^{T}\ln\sigma\left(\mathbf{X}\mathbf{w}\right)-\left(\mathbf{1}-\mathbf{y}\right)^{T}\ln\left(\mathbf{1}-\sigma\left(\mathbf{X}\mathbf{w}\right)\right)",
  r"!\nabla\ell\left(\mathbf{w}\right)=\mathbf{X}^{T}\left(\sigma\left(\mathbf{X}\mathbf{w}\right)-\mathbf{y}\right)",
  r"!\nabla^2\ell\left(\mathbf{w}\right)=\mathbf{X}^{T}\operatorname{diag}\left(\sigma\left(\mathbf{X}\mathbf{w}\right)\odot\left(\mathbf{1}-\sigma\left(\mathbf{X}\mathbf{w}\right)\right)\right)\mathbf{X}",
  "## Softmax\n\nThe softmax is the gradient of the log of the summed exponentials. The second derivative has the form of a covariance matrix:",
  r"!\mathbf{z},\mathbf{t}\in\mathbb{R}^{k}", r"!\mathbf{p}:=\frac{e^{\mathbf{z}}}{\mathbf{1}^{T}e^{\mathbf{z}}}", r"!\mathbf{1}^{T}\mathbf{p}=1", r"!\nabla_{\mathbf{z}}\ln\left(\mathbf{1}^{T}e^{\mathbf{z}}\right)=\mathbf{p}",
  r"!\nabla_{\mathbf{z}}^2\ln\left(\mathbf{1}^{T}e^{\mathbf{z}}\right)=\operatorname{diag}\left(\mathbf{p}\right)-\mathbf{p}\mathbf{p}^{T}",
  "The gradient of the cross-entropy with targets $\\mathbf{t}$. When they sum to 1, it is $\\mathbf{p}-\\mathbf{t}$:", r"!\nabla_{\mathbf{z}}\left(-\mathbf{t}^{T}\ln\mathbf{p}\right)",
  "## Backpropagation through one hidden layer", r"!\mathbf{x}\in\mathbb{R}^{d}", r"!\mathbf{W}\in\mathbb{R}^{m\times d}", r"!\mathbf{V}\in\mathbb{R}^{k\times m}", r"!\mathbf{h}:=\tanh\left(\mathbf{W}\mathbf{x}\right)",
  r"!L:=\frac{1}{2}\left\lVert\mathbf{V}\mathbf{h}-\mathbf{t}\right\rVert^2", r"!\nabla_{\mathbf{V}}L=\left(\mathbf{V}\mathbf{h}-\mathbf{t}\right)\mathbf{h}^{T}",
  r"!\nabla_{\mathbf{W}}L=\left(\left(\mathbf{V}^{T}\left(\mathbf{V}\mathbf{h}-\mathbf{t}\right)\right)\odot\left(\mathbf{1}-\mathbf{h}\odot\mathbf{h}\right)\right)\mathbf{x}^{T}",
  "## Practice\n\n" + HOW, r"!\nabla_{\mathbf{w}}\left(\ell\left(\mathbf{w}\right)+\frac{\lambda}{2}\left\lVert\mathbf{w}\right\rVert^2\right)" + ASK, r"!\nabla_{\mathbf{x}}L" + ASK, r"!\nabla_{\mathbf{w}}\mathbf{1}^{T}\left(\mathbf{X}\mathbf{w}-\mathbf{y}\right)^{\odot4}" + ASK],
 "Example - ridge regression": [
  "# Ridge regression for any n and d\n\nThe sizes stay letters here, so a line marked True holds for every size.",
  r"!\mathbf{X}\in\mathbb{R}^{n\times d}", r"!\mathbf{y}\in\mathbb{R}^n", r"!\mathbf{w}\in\mathbb{R}^d", r"!\lambda\in\mathbb{R}_{>0}",
  r"!J\left(\mathbf{w}\right):=" + LS + r"+\frac{\lambda}{2}" + N % r"\mathbf{w}", "The gradient and the Hessian:",
  r"!\nabla_{\mathbf{w}}J\left(\mathbf{w}\right)=\mathbf{X}^{\mathsf{T}}\left(\mathbf{X}\mathbf{w}-\mathbf{y}\right)+\lambda\mathbf{w}", r"!\nabla_{\mathbf{w}}^2J\left(\mathbf{w}\right)=\mathbf{X}^{\mathsf{T}}\mathbf{X}+\lambda\mathbf{I}",
  "The solution makes the gradient zero:", r"!\hat{\mathbf{w}}:=\left(\mathbf{X}^{\mathsf{T}}\mathbf{X}+\lambda\mathbf{I}\right)^{-1}\mathbf{X}^{\mathsf{T}}\mathbf{y}",
  r"!\mathbf{X}^{\mathsf{T}}\left(\mathbf{X}\hat{\mathbf{w}}-\mathbf{y}\right)+\lambda\hat{\mathbf{w}}=\mathbf{0}"],
 "Example - sample mean and variance": [
  "# The sample mean and variance\n\nOnly the mean $\\mu$ and the variance $\\sigma^2$ of the draws are given, so these results hold for any distribution that has them.",
  r"!X_i\overset{\mathrm{iid}}{\sim}\left(\mu,\sigma^2\right)", r"!\bar{X}:=\frac{1}{n}\sum_{i=1}^{n}X_i", r"!\operatorname{E}\left[\bar{X}\right]", r"!\operatorname{Var}\left[\bar{X}\right]",
  "Dividing by $n$ gives a biased estimate of the variance. Dividing by $n-1$ does not:",
  r"!\operatorname{E}\left[\frac{1}{n}\sum_{i=1}^{n}\left(X_i-\bar{X}\right)^2\right]=\sigma^2", r"!\operatorname{E}\left[\frac{1}{n-1}\sum_{i=1}^{n}\left(X_i-\bar{X}\right)^2\right]=\sigma^2"],
 "Example - least squares theory": [
  "# What least squares estimates\n\n$\\mathbf{X}$ is fixed, and the noise $\\boldsymbol\\varepsilon$ is random. The sizes $n$ and $d$ stay letters.",
  r"!\mathbf{X}\in\mathbb{R}^{n\times d},\;\mathbf{w}\in\mathbb{R}^d,\;\boldsymbol{\varepsilon}\in\mathbb{R}^n", r"!\boldsymbol{\varepsilon}\sim\mathcal{N}\left(\mathbf{0},\sigma^2\mathbf{I}\right)", r"!\mathbf{y}:=\mathbf{X}\mathbf{w}+\boldsymbol{\varepsilon}",
  r"!\hat{\mathbf{w}}:=\left(\mathbf{X}^{\mathsf{T}}\mathbf{X}\right)^{-1}\mathbf{X}^{\mathsf{T}}\mathbf{y}", "The estimate is unbiased:", r"!\operatorname{E}\left[\hat{\mathbf{w}}\right]=\mathbf{w}", "Its covariance matrix does not depend on $\\mathbf{w}$:", r"!\operatorname{Var}\left[\hat{\mathbf{w}}\right]=\sigma^2\left(\mathbf{X}^{\mathsf{T}}\mathbf{X}\right)^{-1}",
  "The residuals explain why the variance is estimated with $n-d$:", r"!\operatorname{E}\left[" + N % r"\mathbf{y}-\mathbf{X}\hat{\mathbf{w}}" + r"\right]=\left(n-d\right)\sigma^2"],
 "Example - conditional expectations": [
  "# Conditional expectations\n\n$\\operatorname{E}[X \\mid Y]$ is a function of $Y$, so it is random too. Type the bar with the | key.\n\nFirst, two variables with any joint distribution:",
  r"!X\sim P,\;Y\sim Q", "The law of total expectation and the law of total variance:", r"!\operatorname{E}\left[\operatorname{E}\left[X\mid Y\right]\right]=\operatorname{E}\left[X\right]",
  r"!\operatorname{Var}\left[X\right]=\operatorname{E}\left[\operatorname{Var}\left[X\mid Y\right]\right]+\operatorname{Var}\left[\operatorname{E}\left[X\mid Y\right]\right]",
  "The error of the prediction $\\operatorname{E}[X \\mid Y]$ is uncorrelated with every function of $Y$, so no other prediction $g(Y)$ has a smaller expected squared error:", r"!g:\mathbb{R}\to\mathbb{R}",
  r"!\operatorname{E}\left[\left(X-g\left(Y\right)\right)^2\right]=\operatorname{E}\left[\left(X-\operatorname{E}\left[X\mid Y\right]\right)^2\right]+\operatorname{E}\left[\left(\operatorname{E}\left[X\mid Y\right]-g\left(Y\right)\right)^2\right]",
  "# Draws that share a random mean\n\nEach group has its own mean $\\theta$, and the draws are independent only when $\\theta$ is given.", r"!\theta\sim\mathcal{N}\left(\mu,\tau^2\right)", r"!Z_i\mid\theta\overset{\mathrm{iid}}{\sim}\mathcal{N}\left(\theta,\sigma^2\right)", r"!\bar{Z}:=\frac{1}{n}\sum_{i=1}^{n}Z_i",
  r"!\operatorname{Var}\left[\bar{Z}\mid\theta\right]", "Without the condition, two draws are correlated, and the variance of their mean does not go to 0 as $n$ grows:", r"!\operatorname{Cov}\left[Z_1,Z_2\right]", r"!\operatorname{Var}\left[\bar{Z}\right]"],
 "Example - maximum likelihood": [
  "# Maximum likelihood\n\nWrite the likelihood as a product, take its logarithm, differentiate, and solve.\n\nFirst, draws from an exponential distribution with rate $\\lambda$:",
  r"!\lambda\in\mathbb{R}_{>0}", r"!L:=\prod_{i=1}^{n}\lambda e^{-\lambda x_i}", r"!\ell:=\ln L", r"!\frac{\mathrm{d}\ell}{\mathrm{d}\lambda}", "The estimate is 1 divided by the sample mean:", r"!\operatorname{solve}\left(\frac{\mathrm{d}\ell}{\mathrm{d}\lambda}=0,\lambda\right)",
  "The second derivative is negative, so this is a maximum:", r"!\frac{\mathrm{d}^2\ell}{\mathrm{d}\lambda^2}",
  "# Draws from a normal distribution", r"!\sigma\in\mathbb{R}_{>0}", r"!\ell_N:=\ln\prod_{i=1}^{n}\frac{1}{\sqrt{2\pi}\sigma}e^{-\frac{\left(x_i-\mu\right)^2}{2\sigma^2}}",
  r"!\frac{\partial\ell_N}{\partial\mu}=\frac{1}{\sigma^2}\sum_{i=1}^{n}\left(x_i-\mu\right)", r"!\frac{\partial\ell_N}{\partial\sigma}=-\frac{n}{\sigma}+\frac{1}{\sigma^3}\sum_{i=1}^{n}\left(x_i-\mu\right)^2", r"!\operatorname{solve}\left(\frac{\partial\ell_N}{\partial\mu}=0,\mu\right)"],
 "Practice - likelihood and probability": [
  "# Practice: likelihood and probability\n\n" + HOW, "For the first three, $x_1, \\ldots, x_n$ are independent draws that are 1 with probability $p$ and 0 otherwise.", r"!p\in\left(0,1\right)", r"!L:=\prod_{i=1}^{n}p^{x_i}\left(1-p\right)^{1-x_i}",
  "**1.** The log-likelihood.", r"!\ln L" + ASK, "**2.** Its derivative.", r"!\frac{\mathrm{d}}{\mathrm{d}p}\ln L" + ASK, "**3.** On paper, set the derivative to 0 and solve for $p$. This line puts your answer into the derivative:", r"!\operatorname{subs}\left(\frac{\mathrm{d}}{\mathrm{d}p}\ln L,p=\placeholder{}\right)=0",
  "Next, a normal distribution. Answers can use $\\Phi$, the distribution function of $\\mathcal{N}(0, 1)$.", r"!\sigma\in\mathbb{R}_{>0}", r"!X\sim\mathcal{N}\left(\mu,\sigma^2\right)", "**4.**", r"!P\left(X\leq a\right)" + ASK, "**5.** Within two standard deviations of the mean.", r"!P\left(\left|X-\mu\right|\leq2\sigma\right)" + ASK,
  "**6.** The density is the derivative of the distribution function.", r"!\frac{\mathrm{d}}{\mathrm{d}a}P\left(X\leq a\right)" + ASK,
  "Last, a waiting time.", r"!\lambda,s,t\in\mathbb{R}_{>0}", r"!T\sim\operatorname{Exp}\left(\lambda\right)", "**7.**", r"!P\left(T>t\right)" + ASK, "**8.** What does this say about waiting another $s$ after having waited $t$?", r"!\frac{P\left(T>s+t\right)}{P\left(T>t\right)}" + ASK],
 "Example - a quadratic approximation": [
  "# A quadratic approximation of the logistic loss\n\nNewton's method replaces a loss by its second-order Taylor polynomial at the current point. Here that point is 0.",
  r"!f\left(x\right):=\ln\left(1+e^x\right)", r"!T:=\operatorname{taylor}\left(f\left(x\right),x=0,2\right)", r"!T=f\left(0\right)+f'\left(0\right)x+\frac{1}{2}f''\left(0\right)x^2",
  "Move the pointer over the plot to read values.", r"!\operatorname{plot}\left(f\left(x\right),T,x\in\left[-6,6\right]\right)",
  "The curvature of $f$ is largest at 0:", r"!f''\left(x\right)\leq f''\left(0\right)", "So the polynomial is never below the loss:", r"!f\left(x\right)\leq T"],
 "Practice - gradients": [
  "# Practice: gradients\n\n" + HOW, r"!\mathbf{X}\in\mathbb{R}^{n\times d},\;\mathbf{w}\in\mathbb{R}^d,\;\mathbf{y}\in\mathbb{R}^n,\;\mathbf{A}\in\mathbb{R}^{d\times d}",
  "**1.** Least squares.", r"!\nabla_{\mathbf{w}}\left(" + LS + r"\right)" + ASK,
  "**2.** A quadratic form. $\\mathbf{A}$ is not assumed to be symmetric.", r"!\nabla_{\mathbf{w}}\left(\mathbf{w}^{\mathsf{T}}\mathbf{A}\mathbf{w}\right)" + ASK,
  "**3.** The Hessian of least squares.", r"!\nabla_{\mathbf{w}}^2\left(" + LS + r"\right)" + ASK,
  "**4.** The logistic function. Give the answer in terms of $\\sigma(z)$.", r"!\sigma\left(z\right):=\frac{1}{1+e^{-z}}", r"!\sigma'\left(z\right)" + ASK,
  "**5.** The logistic loss of one example, with a label $c$ that is 1 or -1.", r"!\mathbf{x}\in\mathbb{R}^d", r"!\nabla_{\mathbf{w}}\ln\left(1+e^{-c\,\mathbf{w}^{\mathsf{T}}\mathbf{x}}\right)" + ASK,
  "**6.** Log-sum-exp.", r"!\frac{\partial}{\partial u_j}\ln\left(\sum_{k=1}^{K}e^{u_k}\right)" + ASK,
  "**7.** With respect to a matrix.", r"!\nabla_{\mathbf{A}}\ln\det\left(\mathbf{A}\right)" + ASK],
 "Practice - expectations": [
  "# Practice: expectations and variances\n\n" + HOW, r"!X\sim\mathcal{N}\left(\mu,\sigma^2\right)",
  "**1.**", r"!\operatorname{E}\left[X^2\right]" + ASK, "**2.** The third moment.", r"!\operatorname{E}\left[X^3\right]" + ASK, "**3.** The moment generating function.", r"!\operatorname{E}\left[e^{tX}\right]" + ASK,
  "**4.** An integral by parts.", r"!\lambda\in\mathbb{R}_{>0}", r"!\int_0^{\infty}x\,\lambda e^{-\lambda x}\,\mathrm{d}x" + ASK, "**5.** The mean of a Poisson distribution.", r"!\sum_{k=0}^{\infty}k\,\frac{\lambda^ke^{-\lambda}}{k!}" + ASK,
  "For the rest, $Y_1, Y_2, \\ldots$ are independent draws with mean $m$ and variance $v$.", r"!Y_i\overset{\mathrm{iid}}{\sim}\left(m,v\right)", r"!\bar{Y}:=\frac{1}{n}\sum_{i=1}^{n}Y_i",
  "**6.**", r"!\operatorname{Var}\left[\bar{Y}\right]" + ASK, "**7.**", r"!\operatorname{E}\left[\bar{Y}^2\right]" + ASK, "**8.** The sum of squares around the sample mean.", r"!\operatorname{E}\left[\sum_{i=1}^{n}\left(Y_i-\bar{Y}\right)^2\right]" + ASK,
  "**9.** What does this say about $\\bar{Y}$ and the residuals?", r"!\operatorname{Cov}\left[Y_1-\bar{Y},\bar{Y}\right]" + ASK],
 "Example - sums over samples": [
  "# Sums over samples\n\nEach $\\mathbf{x}_i$ is a vector with $d$ entries, and there are $n$ of them. One line declares them all. Both sizes are letters, so each result holds for every number of observations and features.",
  r"!\mathbf{x}_i,\mathbf{w}\in\mathbb{R}^{d}", "## Least squares, one observation at a time", r"!\hat{y}_i:=\mathbf{w}^{\mathsf{T}}\mathbf{x}_i", r"!J\left(\mathbf{w}\right):=\frac{1}{2n}\sum_{i=1}^{n}\left(\hat{y}_i-y_i\right)^2",
  r"!\nabla J\left(\mathbf{w}\right)=\frac{1}{n}\sum_{i=1}^{n}\left(\hat{y}_i-y_i\right)\mathbf{x}_i", r"!\nabla^2J\left(\mathbf{w}\right)=\frac{1}{n}\sum_{i=1}^{n}\mathbf{x}_i\mathbf{x}_i^{\mathsf{T}}",
  "## The sample covariance matrix", r"!\bar{\mathbf{x}}:=\frac{1}{n}\sum_{i=1}^{n}\mathbf{x}_i", r"!\sum_{i=1}^{n}\left(\mathbf{x}_i-\bar{\mathbf{x}}\right)=\mathbf{0}",
  r"!\sum_{i=1}^{n}\left(\mathbf{x}_i-\bar{\mathbf{x}}\right)\left(\mathbf{x}_i-\bar{\mathbf{x}}\right)^{\mathsf{T}}=\sum_{i=1}^{n}\mathbf{x}_i\mathbf{x}_i^{\mathsf{T}}-n\bar{\mathbf{x}}\bar{\mathbf{x}}^{\mathsf{T}}",
  "The same line without the $n$ is a common slip:", r"!\sum_{i=1}^{n}\left(\mathbf{x}_i-\bar{\mathbf{x}}\right)\left(\mathbf{x}_i-\bar{\mathbf{x}}\right)^{\mathsf{T}}=\sum_{i=1}^{n}\mathbf{x}_i\mathbf{x}_i^{\mathsf{T}}-\bar{\mathbf{x}}\bar{\mathbf{x}}^{\mathsf{T}}",
  "## Attention as a weighted mean\n\nThe weights $\\alpha_j$ of a query $\\mathbf{q}$ add up to 1. The gradient of the log of the summed exponentials is the weighted mean of the keys:",
  r"!\mathbf{k}_j,\mathbf{q}\in\mathbb{R}^{d}", r"!Z:=\sum_{j=1}^{T}e^{\mathbf{q}^{\mathsf{T}}\mathbf{k}_j}", r"!\alpha_j:=\frac{e^{\mathbf{q}^{\mathsf{T}}\mathbf{k}_j}}{Z}", r"!\sum_{j=1}^{T}\alpha_j=1", r"!\nabla_{\mathbf{q}}\ln Z=\sum_{j=1}^{T}\alpha_j\mathbf{k}_j",
  "## Practice\n\n" + HOW, "**1.** The logistic loss, with labels $y_i$ that are 0 or 1.", r"!\sigma\left(z\right):=\frac{1}{1+e^{-z}}", r"!\ell\left(\mathbf{w}\right):=\sum_{i=1}^{n}\left(\ln\left(1+e^{\mathbf{w}^{\mathsf{T}}\mathbf{x}_i}\right)-y_i\mathbf{w}^{\mathsf{T}}\mathbf{x}_i\right)",
  r"!\nabla\ell\left(\mathbf{w}\right)" + ASK, "**2.** The point that is closest to all $n$ points. At which $\\mathbf{m}$ is the gradient zero?", r"!\mathbf{m}\in\mathbb{R}^{d}", r"!\nabla_{\mathbf{m}}\sum_{i=1}^{n}\left\lVert\mathbf{x}_i-\mathbf{m}\right\rVert^2" + ASK,
  "**3.** The dual of the support vector machine has this double sum. Write it with one norm.", r"!\sum_{i=1}^{n}\sum_{j=1}^{n}a_ia_jy_iy_j\mathbf{x}_i^{\mathsf{T}}\mathbf{x}_j" + ASK],
 "Practice - transformers": [
  "# Practice: the pieces of a transformer\n\n" + HOW + "\n\nBold letters are vectors and matrices, and the sizes are letters, so each answer holds for every size.",
  "## Softmax and cross-entropy", r"!\mathbf{z},\mathbf{y}\in\mathbb{R}^k", r"!\mathbf{p}:=\frac{e^{\mathbf{z}}}{\mathbf{1}^{\mathsf{T}}e^{\mathbf{z}}}",
  "**1.** Give the answer in terms of $\\mathbf{p}$.", r"!\nabla_{\mathbf{z}}\ln\left(\mathbf{1}^{\mathsf{T}}e^{\mathbf{z}}\right)" + ASK,
  "**2.** The cross-entropy loss. Nothing says yet that the entries of $\\mathbf{y}$ add up to 1, so $\\mathbf{1}^{\\mathsf{T}}\\mathbf{y}$ stays in the answer. To say it, add the line $\\mathbf{1}^{\\mathsf{T}}\\mathbf{y}:=1$ above.", r"!\nabla_{\mathbf{z}}\left(-\mathbf{y}^{\mathsf{T}}\ln\mathbf{p}\right)" + ASK,
  "**3.** The second derivative, again in terms of $\\mathbf{p}$.", r"!\nabla_{\mathbf{z}}^2\ln\left(\mathbf{1}^{\mathsf{T}}e^{\mathbf{z}}\right)" + ASK,
  "## Why attention divides by $\\sqrt{d}$\n\nLet $Q_i$ and $R_i$ be the entries of a query and a key. They are independent, with mean 0 and variance 1.", r"!d\in\mathbb{N}", r"!Q_i,R_i\overset{\mathrm{iid}}{\sim}\left(0,1\right)", r"!Q_i\perp R_i", r"!S:=\sum_{i=1}^{d}Q_iR_i",
  "**4.**", r"!\operatorname{Var}\left[S\right]" + ASK, "**5.**", r"!\operatorname{Var}\left[\frac{S}{\sqrt{d}}\right]" + ASK,
  "## Attention with one query\n\nThe rows of $\\mathbf{K}$ are the $T$ keys, $\\mathbf{v}$ holds one number for each key, and $\\mathbf{a}$ is the vector of attention weights.",
  r"!\mathbf{q}\in\mathbb{R}^d,\;\mathbf{K}\in\mathbb{R}^{T\times d},\;\mathbf{v}\in\mathbb{R}^T", r"!\mathbf{a}:=\frac{e^{\mathbf{K}\mathbf{q}/\sqrt{d}}}{\mathbf{1}^{\mathsf{T}}e^{\mathbf{K}\mathbf{q}/\sqrt{d}}}",
  "**6.** In terms of $\\mathbf{a}$ and $\\mathbf{K}$.", r"!\nabla_{\mathbf{q}}\ln\left(\mathbf{1}^{\mathsf{T}}e^{\mathbf{K}\mathbf{q}/\sqrt{d}}\right)" + ASK,
  "**7.** The output of the head. Exercise 3 gives the middle of the chain rule.", r"!\nabla_{\mathbf{q}}\left(\mathbf{a}^{\mathsf{T}}\mathbf{v}\right)" + ASK,
  "## RMSNorm\n\n$\\mathbf{g}$ is the gradient that arrives from the layer above.", r"!\mathbf{x},\mathbf{g}\in\mathbb{R}^n", r"!\mathbf{r}:=\frac{\sqrt{n}\,\mathbf{x}}{\left\lVert\mathbf{x}\right\rVert}",
  "**8.** The length of the output does not depend on the input.", r"!\mathbf{r}^{\mathsf{T}}\mathbf{r}" + ASK, "**9.**", r"!\nabla_{\mathbf{x}}\left(\mathbf{g}^{\mathsf{T}}\mathbf{r}\right)" + ASK,
  "**10.** What does this say about the direction of the gradient?", r"!\mathbf{x}^{\mathsf{T}}\nabla_{\mathbf{x}}\left(\mathbf{g}^{\mathsf{T}}\mathbf{r}\right)" + ASK,
  "## The reparameterization trick\n\nA sample from a normal distribution, written so that a gradient can pass through its mean and its standard deviations.", r"!\boldsymbol{\mu},\mathbf{s}\in\mathbb{R}^m", r"!\boldsymbol{\epsilon}\sim\mathcal{N}\left(\mathbf{0},\mathbf{I}_m\right)", r"!\mathbf{h}:=\boldsymbol{\mu}+\mathbf{s}\odot\boldsymbol{\epsilon}",
  "**11.**", r"!\operatorname{Var}\left[\mathbf{h}\right]" + ASK, "**12.**", r"!\operatorname{E}\left[\left\lVert\mathbf{h}\right\rVert^2\right]" + ASK],
}
out = Path(sys.argv[1]); out.mkdir(exist_ok=True, parents=True)
for name, lines in SHEETS.items():
    f = out / f"{name}.sycamore"
    if f.exists():
        continue
    cells = [dict(id=f"ex{i}", type="math", latex=l[1:]) if l.startswith("!") else dict(id=f"ex{i}", type="text", text=l) for i, l in enumerate(lines)]
    f.write_text(json.dumps(to_notebook(cells, {}), indent=1, ensure_ascii=False))
