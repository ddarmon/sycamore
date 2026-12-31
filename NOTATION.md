# What Sycamore reads

A name stands for its latest definition above the line, wherever it is used, also inside functions defined earlier. A name without a definition or a declaration is a real number. What was read is shown under a line whenever it differs from what you typed.

## Typing

The page turns what you type into formulas as you go. `/`, `^`, and `_` each open a box: a denominator, an exponent, a subscript.

| You type | You get | Why |
|---|---|---|
| `x^2/2`, `x_i/n`, `x_1^2+1` | x²/2, xᵢ/n, x₁² + 1 | a number or an index ends its box when the next key cannot belong to it |
| `1/2+x`, `e^x+1` | ½ + x, eˣ + 1 | a denominator that is a number ends at `+`, `-`, `*`, and `(`. An exponent of e that is a single letter ends at `+` |
| `x^n+1`, `x_t-1`, `a/b+c` | one box: xⁿ⁺¹, xₜ₋₁, a/(b + c) | a sum with a letter stays in the box |
| `x^n +1`, `a/b +c` | xⁿ + 1, a/b + c | Space ends every open box, up to the nearest bracket. `→` ends one |
| `(a+b)/(c+d)`, `x^(n+1)` | the brackets go away | brackets around a whole box only group |
| `x^1/2`, `e^-x^2/2` | the exponents ½ and −x²/2 | |
| `int_0^1 x^2 dx`, `sum_i=1^n x_i` | limits below and above | |
| `xbar`, `thetahat`, `hat x` | x̄, θ̂, x̂ | |
| `⌘B` and a letter, or a selection and `⌘B` | bold: a vector or a matrix | |
| `X~N(0,1)`, `X_i iid N(0,1)` | ∼, and ∼ with iid above it | |
| `E[X|Y]`, `|x|`, `f(x)|_x=3` | "given", an absolute value, the value at a point | the line inside E, Var, Cov, and P is "given" |
| `KL:=3` | asks whether KL is one name | after `\mathrm{KL} := …`, typing `KL` gives that name |

What you see in the formula is what is read, so a box that ended too early or too late is visible before you press Return.

## Lines

| Line | Example | Result |
|---|---|---|
| expression | `\int_0^1 x^2 dx` | the exact value, and a decimal when that helps |
| definition | `\beta_1 := 9/10`, `f(x) := x^2`, `\hat{M}_1 := ...` | the value |
| rule | `M_t := \beta M_{t-1} + g_t` | used for every whole number `t`. After a starting value such as `M_0 := 0`, `M_t` with a letter t is written out as a formula when the rule is linear, as in Adam or gradient descent on a quadratic function |
| claim | `(a+b)^2 = a^2 + b^2`, also `<`, `\leq`, `\neq`, `\approx` | True, Not always true, or Not proved |
| declaration | `x \in (0,1)`, `n \in \mathbb{N}`, `\mathbf{w} \in \mathbb{R}^d`, `f: \mathbb{R} \to \mathbb{R}` | restricts the name from here on. A value outside the set is refused. ℕ starts at 1 |
| assumption | `x > 0`, `\mathbf{1}^T\mathbf{y} := 1`, `\sum_{i=1}^n w_i := 1`, `\lVert\mathbf{u}\rVert := 1` | a line such as `x > 0` asks whether you assume it. With `:=`, a sum, a product 1ᵀy, or a norm gets a value. Every line below uses it |
| distribution | `X \sim \mathcal{N}(\mu, \sigma^2)`, `X_i \overset{iid}{\sim} P`, `y_i \overset{ind}{\sim} \mathcal{N}(\beta x_i, \sigma^2)`, `X \perp Y` | makes the name random |

Several statements fit on one line with `,` or `;`.

A `;` also hides the results of what stands before it, up to the `;` before that one. So `a := 1, b := 2;` shows nothing, and `a := 1; b := 2` shows only b. (In MATLAB a comma ends that reach, and `a = 1, b = 2;` shows a.) A hidden result has its value and its number as always, the button "show result" shows it, and Jupyter hides it too. Errors, verdicts, plots, and notes about how a line was read are never hidden.

With **Practice** on, which is kept with the sheet, no result is shown until you ask for it. That includes an answer in words, such as that an equation has no solution or that a limit does not exist. A claim that fails says only that it is not always true, one that was proved with calculus or a named inequality says only that it is true, and one with a side that has no value says "No verdict". The button "show why" shows the reason. What limits a verdict, such as "when a < 1", and mistakes such as a division by zero are always shown. Hidden results are not saved in the file either. Jupyter does show them when it runs the sheet.

A line that starts with `=` continues the line above. Lines can be joined into one block with ⇧Return. Each still has its own result and number, and in Jupyter each is a cell of its own.

## What the verdicts mean

- **True**: both sides were shown to be equal by exact algebra, for all values the declarations allow. Where a side is undefined, such as at a zero denominator, nothing is claimed. So `\ln(ab) = \ln a + \ln b` is True: it holds wherever all three logarithms have a value. "True when a < 1" means that only this case was shown.
  An inequality is proved from signs and squares, or in one variable from convexity, monotonicity, or the points where the derivative is 0. When calculus was needed, the reason is shown.
- **Not always true**: there is a counterexample, and it is shown.
- **True, but both sides are the same**: nothing was worked out yet.
- **Not proved**: neither was found. The claim can still be true.
- `\frac{X^2}{X}`, `(\sqrt{x})^2`, and `e^{\ln x}` are simplified to X and x as you write them. Where the condition that x is not negative would be lost with that, as in `P(e^{\ln X} < 1)`, the line is refused.
- `\approx` is True when the shorter decimal is the longer one rounded or cut off to its number of digits.
- An indefinite integral carries `+ C`, and claims about it are checked up to a constant.

## Conventions

| Written | Read as |
|---|---|
| bold letter | vector or matrix. Vectors are columns |
| `\beta(1-x)` | you are asked once whether β is a number or a function |
| `\ln`, `\log` | natural logarithm. `\log_2` and so on for other bases. `\ln` of a product over a sample, or of a density, is written as a sum |
| `\sigma^2 := 4` | defines σ as the square root, which is not negative |
| `df/dx` and `\nabla_{\mathbf{w}} J`, where `f(x) := …` and `J(\mathbf{w}) := …` | the derivative of `f(x)` and of `J(\mathbf{w})` |
| `\nabla J(\mathbf{w})`, `\nabla_{\mathbf{w}} J(\hat{\mathbf{w}})`, `f'(3)`, `\frac{d}{dx} f(3)`, `\frac{df}{dx}(3)` | the derivative first, and its value at the argument second. So `\nabla J(2\mathbf{w})` is the gradient of J at 2**w**, and `\nabla_{\mathbf{w}} J(2\mathbf{w})` is the derivative of J(2**w**) with respect to **w**. A note says which one was used |
| `f'(0)` where `f(x) := \lvert x\rvert` or `\max(0, x)` | refused, because there is no derivative at a corner. The derivative of `\max(0, x)` is shown as the indicator of x > 0 |
| `f(x)\|_{x=3}`, `[F(x)]_{x=0}^{1}` | the value at a point, and the difference between two values. `[x^2]_0^1` needs no name when there is only one |
| `x(x-1)`, `X_{ik}(y_i - p_i)`, `y_i(wx_i + b)` | a product, because the bracket contains x, or because the name has an index. For an index, a note says so. You are still asked about `f_i(x)`, `g_i(x)`, and `h_i(x)` |
| `\prod_i x_i \prod_i y_i` | two products side by side |
| `\Gamma(x)`, `\operatorname{B}(a, b)`, `\Phi(x)`, `\Phi^{-1}(p)` | the gamma function, the beta function, and the distribution function of N(0, 1) and its inverse, unless you define the letter |
| `\Phi^2(x)`, `f^2(3)` | the square of the value. `f^{-1}(3)` is refused, because it can be the inverse or 1/f(3) |
| `e`, `\pi` | the constants, unless you define them. `1e-3` is refused, because e could be Euler's number. Write `1 \cdot 10^{-3}` |
| `ii` | the imaginary unit, shown upright. The LaTeX is `\mathrm{i}` or `\imaginaryI`. A plain `i` is a variable or an index, also in `A_ii`, unless you write `i := \sqrt{-1}` |
| `z \in \mathbb{C}` | z can be any complex number. Names without a declaration are real. `\sqrt{z}` and `\ln z` are the principal values. (Under a root or a logarithm, a real name still stands for a number that is not negative, where that is possible.) There is no conjugate yet: write `\|z\|^2` for z times its conjugate. `<` and `>` need two real sides. `solve`, variances, and most integrals are for real numbers only, and a bar such as `\|(1+i)^2\|` is refused when the unit comes in through a name |
| `x_i` where `\mathbf{x} \in \mathbb{R}^n` | the entry of that vector |
| `x_{1,2}` where `\mathbf{x}_i \in \mathbb{R}^2` | entry 2 of the vector 𝐱₁ |
| `x^{(i)}` | observation i, also in sums over i. `\theta^{(t+1)}` is refused: write a step as a subscript |
| `\delta_{ij}` | 1 when i = j and 0 otherwise, unless you define δ |
| `w_i := 1/n` | the same value for every i. An entry with a value of its own, as after `x_2 := 5`, keeps it |
| `x_i \in \mathbb{R}` | every x with a subscript is a real number. To declare only one, write `x_1 \in \mathbb{R}` |
| `f(k) := x_k^2`, then `f(3)` | x₃². A name used as a subscript stands for whole numbers, 1 or more. After `k := 2`, `x_k` is x₂ |
| `\nabla_{\mathbf{w}} f` | column gradient. For a matrix, the gradient has the shape of the matrix |
| `\nabla^2_{\mathbf{w}} f` | Hessian |
| `\partial L/\partial z` where `z := wx + b` | the derivative of `L` as a function of `z`, as in backpropagation |
| `\mathbf{a} \odot \mathbf{b}`, `\mathbf{a} \oslash \mathbf{b}`, `\mathbf{v}^{\odot 1/2}` | product, quotient, and power of each entry. `\mathbf{a}/\mathbf{b}` is refused |
| `\sigma(\mathbf{X}\mathbf{w})`, `\ln \mathbf{p}`, `e^{\mathbf{z}}`, `\sqrt{\mathbf{v}}`, `\max(\mathbf{z}, 0)` | a function of one number, applied to each entry of a vector, with a note that says so. Gradients and second derivatives go through it, also through several layers |
| `\lvert 1 - c\rvert` where `c \in (0, 1)` | 1 − c. The sign follows from the set that a name was declared in, also inside max, min, and roots |
| `\lvert\boldsymbol\Sigma\rvert` | the determinant, for a matrix |
| `\operatorname{diag}(\mathbf{p})` | the matrix with **p** on its diagonal |
| `\lVert \mathbf{x} \rVert` | Euclidean norm, also with the subscript 2. `\lVert \mathbf{x} \rVert_1` needs a size that is a number. Matrix norms need a subscript such as `F` |
| `\partial \ell/\partial \sigma^2` | the derivative with respect to σ², which is the derivative with respect to σ divided by 2σ |
| `\sum_i x_i` with a letter as its limit | stays a sum, and is simplified by rules that hold for every length. When a result needs k ≤ n, a note says that this is taken to be so |
| `\mathbf{x}_i \in \mathbb{R}^d` | every 𝐱ᵢ is a vector. See "Sums over samples" |
| `\mathbf{A}^T`, `\mathbf{A}^\top`, `\mathbf{A}^{\mathsf{T}}`, `\mathbf{A}^{-T}` | transpose. However it is typed, the page writes it as `\top` once the line has been read. After a number, `T` is an ordinary exponent, as in `2^T` |
| `\mathbf{I}`, `\mathbf{0}`, `\mathbf{1}` | identity, zeros, ones, of the size that fits. Where no size fits, as in 1ᵀ1, write `\mathbf{1}_n` |

Sizes can be numbers or letters. With letters, a result holds for every size.

## Sums over samples

After `\mathbf{x}_i \in \mathbb{R}^d`, sums from 1 to a letter work for vectors: `\sum_{i=1}^n y_i\mathbf{x}_i`, `\sum_{i=1}^n \mathbf{x}_i\mathbf{x}_i^T`, `\sum_{i=1}^n (y_i - \mathbf{w}^T\mathbf{x}_i)^2`, with weights such as `e^{\mathbf{w}^T\mathbf{x}_i}`, and double sums such as `\sum_i\sum_j \mathbf{x}_i^T\mathbf{x}_j`. Gradients and Hessians go through them. Definitions with a subscript work too: `\hat{y}_i := \mathbf{w}^T\mathbf{x}_i`.

- With a number as the limit, the sum is written out. With a letter as the limit, the size d has to be a letter too.
- Each term may contain the vectors with one subscript at most twice, so `\lVert\mathbf{x}_i\rVert^2` works, and `\lVert\mathbf{x}_i\rVert` and `\lVert\mathbf{x}_i\rVert^4` are refused.
- The limits are 1 and a letter. `\sum_{i=2}^n` and an inner limit that depends on i are refused for vectors. For numbers, both work.
- A single `\mathbf{x}_1` cannot stand next to a sum over all of them in a claim, and a gradient with respect to one of them needs a number as the limit.
- The letter under a sum in a result is the first of i, j, k, … that is not in use next to it, so it can differ from the one you typed.
- The x_i are not random. For random vectors, use a matrix X or numbers X_i.

## Rules with a subscript

`m_t := \beta m_{t-1} + (1-\beta) g_t` is a rule for every t. What it can do depends on what else is defined:

- With a starting value such as `m_0 := 0`, `m_3` is written out. For a rule of the form a·m + b, as in momentum and exponential averages, results for a letter t work too, such as `m_t = 1 - \beta^t` when `g_t := 1`.
- Without a starting value, `m_{t-1}` stays a free quantity, so claims about one step can be checked: `f(\mathbf{w}_{t+1}) \leq f(\mathbf{w}_t)` for a step of gradient descent, or the change in one step of Adam. This works for vectors as well.
- When one member has a value of its own, as after `a_2 := 0`, the rule is used only at numbers. A result for a letter would ignore the exception, so it is refused.
- A result keeps the meaning that its names had, and follows later definitions of names that had none. Where that cannot be done, the line says which definition to repeat. Two examples: `u := x_k` followed by `k := 2`, and a derivative by `w` whose formula later gets another term with `w`.
- `\frac{\partial L}{\partial z_i}` of a sum is refused once `z_i` has a formula. Take it above that formula, as in `D_i := \frac{\partial L}{\partial z_i}`, and use `D_i` below.

## Numbers plugged in

With this option on, a line is written once more with numbers in place of names, before anything is worked out:

- A name gets its number when it stands for a number, or for a vector or matrix of numbers with at most six rows and columns. Every other name stays a name.
- A number appears as you typed it (`0.9`, `10^{-8}`). A value that was worked out from decimals is a decimal when it ends within eight places, and a fraction otherwise.
- A number that is too long to read is rounded. The formula then starts with ≈ in place of =, and the exact result has a line of its own.
- A sum of up to eight terms and a function of numbers, such as `f(3)`, are written out. A subscripted name that comes from a rule, such as `M_2` on its own, shows that step of the rule.
- `R(0)` stays as it is when the formula of R does not show where the 0 goes, as in `R(\theta) := E[X^2]` with θ in the distribution of X.

## Commands

| Command | Does |
|---|---|
| `simplify`, `expand`, `factor`, `collect(…, x)`, `together`, `apart` | rewrite an expression. Results are never rewritten without one of these, apart from obvious terms |
| `solve(x^2 = 4, x)`, `solve(x + y = 3, x - y = 1, x, y)` | solves one equation, or several at once. The names to solve for come last. Every solution is put back into the equation before it is shown. Without exact solutions, the real ones are searched for numerically and shown with ≈ |
| `solve(\nabla J(\mathbf{w}) = \mathbf{0}, \mathbf{w})` | solves a linear equation for a vector |
| `solve(x^2 < 4, x)` | the set of real numbers for which an inequality holds. For an inequality that repeats, as in `\cos x > 0`, one period is shown |
| `subs(…, x = 2)` | puts in a value |
| `taylor(f(x), x=0, 3)` | the Taylor polynomial around the point, up to that power |
| `plot(f(x), g(x), x ∈ [0, 1])` | the graphs of up to four functions, on a line of its own. Every other name needs a value. Near a pole, the vertical axis shows the part where most of the graph is |

## Random variables

| Distribution | Parameters |
|---|---|
| `N(\mu, \sigma^2)` | mean, **variance** |
| `Bernoulli(p)`, `Binomial(n, p)`, `Poisson(\lambda)` | |
| `Exp(\lambda)` | **rate**, so the mean is 1/λ |
| `Gamma(a, b)` | shape, **rate** |
| `Beta(a, b)`, `Uniform(a, b)` | |
| `X \sim (\mu, \sigma^2)` | any distribution with this mean and variance |
| `X \mid Y \sim \mathcal{N}(Y, 1)`, `X \mid Y = y \sim \mathcal{N}(y, 1)` | the distribution of X for a given value of Y, which was declared random above |
| `X \sim P` | any distribution. The expected values used are assumed to exist. With `Y \sim P` as well, X and Y have the same distribution |

A vector whose size is a letter can be random too: `\boldsymbol\varepsilon \sim \mathcal{N}(\mathbf{0}, \sigma^2\mathbf{I})`, or `\mathbf{x} \sim (\boldsymbol\mu, \boldsymbol\Sigma)` with `\boldsymbol\Sigma \in \mathbb{S}^d`. Its expected values are found up to the second power, and `Var` of a vector is its covariance matrix. This includes `\boldsymbol\mu + \mathbf{s} \odot \boldsymbol\varepsilon`, but no other function of each entry.

`\operatorname{E}[X \mid Y]`, `\operatorname{Var}[X \mid Y]`, and `\operatorname{Cov}[X, Z \mid Y]` are functions of Y, so they are random too. `\operatorname{E}[X \mid Y = 2]` is a number, and needs independence, the distribution of X given Y, or one of the pairs under Bayes' rule below. With `X \sim P` and `Y \sim Q` only, claims such as `\operatorname{E}[\operatorname{E}[X \mid Y]] = \operatorname{E}[X]` are checked for every joint distribution.

`P(X \leq a)`, `P(a < X \leq b)`, `P(X \in [0, 1])`, and `P(|X - \mu| > c)` are probabilities of an event. They work for a single variable with a known distribution, and for sums of normal variables, such as the mean of a normal sample. For whole-number distributions, declare k first with `k \in \mathbb{N}` in `P(X = k)`. An outcome for which the event has no value, such as a negative X in `P(\ln X > 0)`, does not count as part of the event. An event that consists of infinitely many intervals, such as `P(\sin X > 0)` for a normal X, is refused. Several events are separated by commas, ∩, or "and" for all of them, and by ∪ or "or" for at least one: `P(X > 1, Y > 1)`, `P(X < 1 \cup X > 2)`. After a bar comes what is given: `P(X > s + t \mid X > s)`. The quantities in different events must be the same variable or independent, or depend on a Bernoulli or binomial variable whose distribution is declared.

Bayes' rule: after `Y \sim …` and `X \mid Y \sim …`, the distribution of Y given X is found for a normal Y when X is normal with a mean linear in Y, for a beta (or Uniform(0, 1)) probability of a Bernoulli or binomial X, for a gamma or exponential rate of a Poisson, exponential, or gamma X, and for a Bernoulli Y with a normal or whole-number X. Then `P(Y = 1 \mid X = x)`, `\operatorname{E}[Y \mid X = x]`, and `\operatorname{Var}[Y \mid X = x]` work.

A sample `X_i` has independent draws, or draws that are independent given θ when the line starts with `X_i \mid \theta`. Write iid above ∼ when they all have the same distribution, and ind when the parameters change with i, as in regression.

Variables are independent only if you say so, with `iid` or `\perp`. `X \perp Y \perp Z` on one line makes all of them independent together, which is more than independence of each pair. Declaring a variable again ends its independence. A derivative of an expected value is taken inside it, with a note.

## Functions that are known

`\exp`, `\ln`, `\log`, `\sqrt`, `\sin` and the other trigonometric and hyperbolic functions, `\max`, `\min`, `\lvert x\rvert`, `\operatorname{sgn}`, `\operatorname{relu}`, `\operatorname{softmax}(\mathbf{z})`, `\binom{n}{k}`, `n!`, `\Gamma`, `\operatorname{B}`, `\Phi`, and the density `\mathcal{N}(x; \mu, \sigma^2)`, with the variance last. `\sigma` is only the logistic function if you define it.

## Refused on purpose

`\sin^{-1}`, a name used both as a number and as a vector, two readings that differ, matrix products whose sizes do not fit, a sum over an undefined range, conditional densities such as `p(x \mid y)`, a random parameter without a condition bar, sums with a random limit, and gradients with respect to a symmetric matrix. A refusal says what to write instead where there is an answer to that.
