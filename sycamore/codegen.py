"""Syntax tree -> SymPy code, plus an unambiguous LaTeX reading of what was understood.

One rule governs names: a name stands for its latest definition above the line, wherever it is used.
A result that still contains the letter a therefore picks up a := 3 when that comes later, and the
variable of a function, integral, sum, or derivative is the same x as everywhere else on the sheet."""
import copy
import keyword
import math
import re
from contextlib import contextmanager
from .latex import MOMENTS, MathError, N, Parser, Tok, digit, given_bar, is_letter, lex, relations, split

ADD, MUL, POW, ATOM = 1, 2, 3, 4
RESERVED = {"sp", "ws", "value"}
SETS = {"R": "real=True", "Z": "integer=True", "N": "integer=True, positive=True", "C": "", "Q": "rational=True"}
SCALARF = {"sin": "sin", "cos": "cos", "tan": "tan", "cot": "cot", "sec": "sec", "csc": "csc", "arcsin": "asin", "arccos": "acos",
           "arctan": "atan", "sinh": "sinh", "cosh": "cosh", "tanh": "tanh", "ln": "log", "log": "log", "exp": "exp", "sign": "sign",
           "erf": "erf", "binom": "binomial", "max": "Max", "min": "Min"}
NAMED = ("sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan", "sinh", "cosh", "tanh", "ln", "exp", "det", "max", "min")
FACTORS = {*"abcdkmnr", *("\\" + g for g in "alpha beta gamma delta epsilon varepsilon eta kappa lambda mu nu rho tau omega".split())}      # η(λw - b) is a product. f(x + h) and σ(z + b) may not be
LAW_NAMES = {"normal": ("N", "Normal", "normal"), "bernoulli": ("Bernoulli", "Bern", "Ber"), "binomial": ("Binomial", "Bin", "Binom"), "poisson": ("Poisson", "Pois", "Poi"),
        "exponential": ("Exponential", "Exp", "Expo"), "uniform": ("Uniform", "Unif", "U"), "gamma": ("Gamma", "\\Gamma"), "beta": ("Beta",)}
LAWS = {n: k for k, ns in LAW_NAMES.items() for n in ns}
MADE = {"lognormal": r"$Z\sim N(\mu,\sigma^2)$, and then $X:=e^Z$", "lognorm": r"$Z\sim N(\mu,\sigma^2)$, and then $X:=e^Z$",       # how to write other distributions with these
        "chi": r"$X\sim\operatorname{Gamma}(\frac{k}{2},\frac{1}{2})$, which is the $\chi^2$ distribution with k degrees of freedom",
        "invgamma": r"$G\sim\operatorname{Gamma}(a,b)$, and then $X:=\frac{1}{G}$", "inversegamma": r"$G\sim\operatorname{Gamma}(a,b)$, and then $X:=\frac{1}{G}$",
        "laplace": r"$U_i\overset{\text{iid}}{\sim}\operatorname{Exp}(1)$, and then $X:=\mu+b(U_1-U_2)$", "weibull": r"$U\sim\operatorname{Exp}(1)$, and then $X:=\lambda U^{1/k}$ for the scale $\lambda$ and the shape $k$",
        "rademacher": r"$B\sim\operatorname{Bernoulli}(\frac{1}{2})$, and then $X:=2B-1$",
        "pareto": r"$U\sim\operatorname{Exp}(1)$, and then $X:=me^{U/a}$"}
MADE |= {"chisquared": MADE["chi"], "chisquare": MADE["chi"], "chisq": MADE["chi"]}


def made(base):
    how = MADE.get(re.sub(r"[^a-z]", "", re.sub(r"\\operatorname|\\mathrm|\\text", "", base).lower()))
    return f" You can write {how}." if how else ""


WHOLE, WHOLE0 = "integer=True, positive=True", "integer=True, nonnegative=True"
INDEX, LABELS = set("ijklmnpqrstTKNM"), set("xyzXYZ")      # x_k with k = 2 is x_2, but σ_x with x = 2 stays σ_x


class E:
    """Generated code with its precedence and type, and the reading. val is a known whole number."""
    def __init__(self, code, prec, ty, tex, tp, isint=False, val=None, open=False, mix=None):
        self.code, self.prec, self.ty, self.tex, self.tp, self.isint = code, prec, ty, tex, tp, isint
        self.val, self.open, self.mix = val, open, mix

    def c(self, p):
        return self.code if self.prec >= p else f"({self.code})"

    def t(self, p):
        return self.tex if self.tp >= p else f"\\left({self.tex}\\right)"

    def left(self, p):
        """The reading when something follows: a sum without brackets would swallow it."""
        return f"\\left({self.tex}\\right)" if self.open else self.t(p)

    def right(self, p):
        """The reading after a product sign: a sum needs no brackets there, because whatever follows puts them around the product."""
        return self.tex if self.tp >= MUL and (self.open or self.tex.startswith(("\\int", "\\frac"))) else self.t(p)

    def raised(self):
        """The reading with an exponent or a ! after it: (x²)³, not x²³."""
        return self.t(ATOM) if self.tp < ATOM or lone(self.tex) else f"\\left({self.tex}\\right)"

    def big(self):
        return f"sp.Integer({self.code})" if self.isint else self.c(ATOM)

    def whole(self):
        return f"sp.Integer({self.code})" if self.isint else self.code


WORDY = ("word", r"\max", r"\min")               # η_max is one name, also after η_t := ...


def dot(b):
    """The sign before the factor b in a product with a vector: 𝐱ᵀ𝐲·7, not 𝐱ᵀ𝐲 7."""
    return "\\cdot " if b.ty == "s" and b.t(POW)[:1].isdigit() else "\\,"


def lone(t):
    """Is t a name, a number, or something with its own brackets?"""
    t = re.sub(r"_\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}$", "", t)
    if t.startswith("\\sqrt{"):
        return closing_brace(t, 5) == len(t) - 1
    for a, b in ((r"\\left(?![a-z])", r"\\right(?:\\rVert|[)|\]])"), (r"\\begin\{bmatrix\}", r"\\end\{bmatrix\}")):
        if re.match(a, t):
            depth = 0
            for m in re.finditer(f"({a})|{b}", t):
                depth += 1 if m[1] else -1
                if not depth:
                    return m.end() == len(t)
            return False
    return bool(re.fullmatch(r"(?:\\(?!frac|binom|ln|log|exp|sin|cos|tan)[a-zA-Z]+|[\w.{},()])+", t)) and not re.search(r"[a-z]\(", t)


def closing_brace(t, i):
    """Where the { at position i of the LaTeX t is closed."""
    depth = 0
    for j in range(i, len(t)):
        depth += (t[j] == "{") - (t[j] == "}")
        if not depth:
            return j
    return -1


class Def:
    """What a name stands for. kind: value, name, func, unknown (function), rule, random."""
    def __init__(self, kind, **f):
        self.kind, self.ty, self.py, self.cell, self.tex, self.ver = kind, "s", "", "", "", 0
        self.free, self.uses, self.node, self.val, self.line, self.deps, self.member = {}, {}, None, None, "", {}, None
        self.__dict__.update(f)


class Env:
    """What the lines above have established."""
    def __init__(self):
        self.defs, self.py, self.labels, self.nodes, self.auto, self.families, self.apart = {}, {}, {}, {}, {}, {}, set()
        self.prev, self.count, self.emitted = None, 0, {}
        self.facts = []                             # formulas that must be positive, such as the variance 1 - r²
        self.sets = {}                              # version of a declaration -> what it says, when it says more than "real"

    def fresh_lines(self, syms, defines):
        """The lines that a program needs here because it has not run them yet, or because a name in them has changed since."""
        used = lambda l: set(re.findall(r"[A-Za-z_]\w*", re.sub(r"'[^']*'", "", l.partition("=")[2])))
        out, changed = [], set()
        for p, l in syms.items():
            if l and (self.emitted.get(p) != l or used(l) & changed):
                out.append(l)
                changed.add(p)
        self.emitted.update(syms)
        for p, l in list(self.emitted.items()):
            if p in defines or l and used(l) & (set(defines) if p in syms else changed | set(defines)):
                del self.emitted[p]
        return out

    def tick(self):
        self.count += 1
        return self.count


class Gen:
    asleep = solving = False
    vectors_in = frozenset()                        # the letters of the sums around this whose vectors x_i have been used
    quiet = False
    closing = None                                  # the rule whose closed form is being found

    def __init__(self, env, cell, labels, src, toks=None):
        self.env, self.cell, self.labels, self.src, self.toks = env, cell, labels, src, toks
        self.syms, self.pre, self.scope, self.lambdas, self.trees, self.letters_ = {}, [], {}, [], [], {}
        self.through, self.steps_of, self.from_zero = set(), set(), False      # the rules used so far, at a letter and at a number, and whether a sum around this starts at 0
        self.deps, self.defines, self.free, self.uses = {}, [], {}, {}
        self.alone = False                          # True while a line works out members of rules for itself, without those from other lines
        self.maybe = {}                             # like deps, for values that a line only looks at: it also works without them
        self.new, self.auto, self.bare, self.stack, self.notes, self.touched, self.apart, self.renewed, self.facts = {}, {}, set(), [], [], set(), [], set(), []
        self.fresh = {k for k, _ in self.defined()}
        self.turned, self.powers = [], []           # the T of each transpose, and each T that is an ordinary exponent
        self.below = set()                          # names that something is divided by
        self.bound = set()                          # names bound here that the distribution of a random variable mentions

    def say(self, s):
        if s not in self.notes:
            self.notes.append(s)

    # ---- names
    def key(self, n):
        return "|".join(["b" if n.bold else "", n.acc or "", n.style or "", n.base + n.star, self.subtext(n)])

    def subtext(self, n):
        return "" if n.sub is None else "".join(t.arg or t.v for t in n.sub)

    def plain(self, t):
        return "||" + ("word" if t.v == "word" else "") + "|" + (t.arg or t.v) + "|"

    def tex(self, n):
        base = {"word": f"\\mathrm{{{n.base}}}", "cal": f"\\mathcal{{{n.base}}}", "frak": f"\\mathfrak{{{n.base}}}",
                "scr": f"\\mathscr{{{n.base}}}", None: n.base}[n.style]
        if n.bold:
            base = f"\\boldsymbol{{{base}}}" if base.startswith("\\") else f"\\mathbf{{{base}}}"
        if n.acc:
            base = f"\\{n.acc}{{{base}}}"
        s = self.subtext(n)
        if s and n.sub[0].v == "word":
            s = f"\\mathrm{{{s}}}"
        return base + (f"_{{{s}}}" if s else "") + (f"^{{{n.star}}}" if n.star else "")

    def base(self, n):
        """The name without its subscript, for families such as x_1, x_2, ..."""
        return n.but(sub=None, bold=False)

    def entries(self, n):
        """The name of the entries of a vector: x for 𝐱, whose entries are x_1, x_2, ..., and x_{1,·} for 𝐱_1, whose entries are x_{1,1}, x_{1,2}, ..."""
        if n.sub is None:
            return self.tex(self.base(n))
        s = self.subtext(n)
        return self.tex(n.but(sub=None, bold=False, star="")) + f"_{{{f'{chr(92)}mathrm{{{s}}}' if n.sub[0].v == 'word' else s},\\cdot}}" + (f"^{{{n.star}}}" if n.star else "")

    def kin(self, n):
        """The key for these entries."""
        return "#" + self.key(self.base(n) if n.sub is None else n.but(bold=False))

    def pyname(self, n):
        k = self.key(n)
        if k not in self.env.py:
            s = n.base.lstrip("\\") + {"cal": "_cal", "frak": "_frak", "scr": "_scr"}.get(n.style, "") + ("_vec" if n.bold else "")
            s += (f"_{n.acc}" if n.acc else "") + ("_star" if "*" in n.star else "") + re.sub(r"\W", "", n.star.replace("*", ""))
            sub = self.subtext(n).replace("\\", "").replace("+", "_plus_").replace("-", "_minus_")
            s = re.sub(r"\W+", "_", s + (f"_{sub}" if sub else ""))
            if s[:1].isdigit():
                s = {"0": "zero", "1": "ones"}.get(s[0], "_") + s[1:]
            if keyword.iskeyword(s) or s in RESERVED or not s.isidentifier() or re.fullmatch(r"eq\d+|eq_\w+", s):
                s += "_"
            while s in self.env.py.values():
                s += "_"
            self.env.py[k] = s
        return self.env.py[k]

    def local(self, n):
        """A Python name for the variable of an integral, sum, or function that clashes with nothing else."""
        s = re.sub(r"\W+", "_", n.base.lstrip("\\") + ("_vec" if n.bold else "") + (f"_{n.acc}" if n.acc else "") + "_" + self.subtext(n).replace("\\", "")).strip("_") or "u"
        if s[:1].isdigit():
            raise MathError(f"${self.tex(n)}$ is a number, so it cannot be a variable here.")
        taken = {v for k, v in self.env.py.items() if k != self.key(n)}
        while s in taken or s in self.lambdas or keyword.iskeyword(s) or s in RESERVED:
            s += "_"
        return s

    @contextmanager
    def binding(self, *entries):
        """Within this block, each key stands for the given scope entry."""
        saved, touched = dict(self.scope), set(self.touched)
        for k, v in entries:
            self.scope[k] = v
            if v[0] != "int":
                self.lambdas.append(v[1])
        try:
            yield
        finally:
            self.scope = saved
            self.touched -= {k for k, _ in entries} - touched
            for k, v in entries:
                if v[0] != "int":
                    self.lambdas.pop()

    def numbers(self, n):
        """[1, 2] for the subscript of A_{12} or A_{1,2}, else None."""
        s = self.subtext(n)
        return [int(p) for p in s.split(",")] if re.fullmatch(r"\d+(,\d+)*", s) else None

    def get(self, k):
        return self.new.get(k) if k in self.new and self.new[k].kind == "name" and getattr(self.new[k], "now", False) else self.sound(k)

    def sound(self, k):
        """The definition of a name. When the latest one has an error, the one before it must not be used in its place."""
        d = self.env.defs.get(k)
        if d is None or d.kind != "broken":
            return d
        if k in self.fresh:
            return None
        raise MathError(f"The latest definition of ${d.tex}$ above has an error. Correct that line first.")

    def family(self, n):
        """The rule M_t := ... behind M_2."""
        f = self.sound("rule:" + self.key(n.but(sub=None))) if n.sub and n.sub[0].v not in WORDY else None
        return None if f and self.key(n) in getattr(f, "given", ()) else f

    def row(self, n):
        """x_{1,2} is entry 2 of the vector 𝐱_1, as (𝐱_1, 2), when there is one."""
        nums = None if n.sub is None or n.bold or n.style == "word" else self.numbers(n)
        if not nums or self.key(n) in self.env.defs or self.key(n) in self.scope or self.family(n) or self.parent(n):
            return None
        nums = [*divmod(nums[0], 10)] if len(nums) == 1 and 11 <= nums[0] <= 99 else nums
        if len(nums) != 2 or 0 in nums:
            return None
        v = n.but(sub=[Tok(c, 0, 0) for c in str(nums[0])], bold=True)
        d = self.env.defs.get(self.key(v))
        every = self.env.families.get(self.key(v.but(sub=None)))
        return (v, nums[1]) if d and d.kind == "value" and d.ty == "m" or getattr(every, "size", None) is not None else None

    def parent(self, n):
        """The bold vector or matrix behind the entry x_1, as (key, node)."""
        if n.sub is None or n.bold or n.style == "word":
            return None
        b = n.but(sub=None, bold=True)
        k = self.key(b)
        d = None if (d := self.env.defs.get(k)) and d.kind == "broken" and self.env.families.get(self.key(n.but(sub=None))) else self.get(k)
        return (k, b) if k in self.scope or d and d.kind == "value" else None

    def ver(self, k):
        """Identifies the current meaning of a name. It changes when the meaning does."""
        if k.startswith("@"):                       # the vector behind x_i, if there is one
            d = self.env.defs.get("b" + k[1:])
            return d.ver if d and d.kind == "value" else 0
        if k.startswith("#"):
            fam = self.env.families.get(k[1:])
            own = tuple(sorted((x, d.ver) for x, d in self.env.defs.items() if d.kind == "value" and (d.member == k or k[1] == "b" and x.startswith(k[1:]) and x[len(k) - 1:].isdigit() and not getattr(d, "declared", False))))
            rule = self.env.defs.get("rule:" + k[1:])
            if rule:
                own += (("", rule.ver, *[self.ver(x) for x in rule.uses]),)
            return own + ((fam.py, fam.ver, *[self.ver(x) for x in fam.uses]),) if getattr(fam, "law", None) else own
        d = self.get(k)
        if d:
            return (d.ver, *[self.ver(x) for x in d.uses]) if d.kind == "name" and d.uses else d.ver
        n = self.env.nodes.get(k)
        if n is not None and n.sub is not None:
            p, f = self.parent(n), self.family(n)
            if p and p[0] not in self.scope and self.numbers(n):
                return ("entry", self.get(p[0]).ver)
            if f and f.recursive and not self.numbers(n):      # w_t is any number until there is a starting value
                m = "#" + self.key(n.but(sub=None))
                return ("rule", f.ver, *sorted((x, d.ver) for x, d in self.env.defs.items() if d.kind == "value" and d.member == m), *[self.ver(self.plain(t)) for t in n.sub if is_letter(t)])
            if f:
                return ("rule", f.ver)
            fam = self.env.families.get(self.key(self.base(n)))
            if fam:
                return ("family", fam.ver, *[self.ver(x) for x in fam.uses])
        return 0

    def current(self, uses):
        return all(self.ver(k) == v for k, v in uses.items())

    def use(self, k):
        self.uses[k] = self.ver(k)

    def need(self, d):
        if d.cell != self.cell or d.py not in self.defines:
            self.deps[d.py] = d.cell

    # ---- what a name stands for
    def letters_in(self, free, args=()):
        """The letters in the subscripts of these names, as k in x_k, with their versions."""
        out = {}
        for q in free:
            n = self.env.nodes.get(q)
            for t in getattr(n, "sub", None) or () if isinstance(n, N) and not (n.k == "sym" and self.family(n)) else ():
                if is_letter(t) and (k := self.plain(t)) not in self.scope and k not in [self.key(a) for a in args]:
                    out[k] = self.ver(k)
        return out

    def varied(self, node):
        """The names that derivatives in this formula are taken by."""
        out = set()

        def walk(n):
            if isinstance(n, (list, tuple)):
                for x in n:
                    walk(x)
            if isinstance(n, N):
                if n.k == "deriv":
                    out.update(self.key(v) for v in n.vs)
                if n.k == "grad" and isinstance(getattr(n, "v", None), N):
                    out.add(self.key(n.v))
                for k, x in vars(n).items():
                    if isinstance(x, (N, list, tuple)):
                        walk(x)
        walk(node)
        return out

    def later(self, d):
        """Refuse d where a later line changes its formula in a way that putting values in does not show."""
        for k, v in getattr(d, "letters", {}).items():
            if k not in self.scope and self.ver(k) != v and (e := self.get(k)) and e.kind == "value":
                raise MathError(f"${d.tex}$ was found before ${self.tex(self.env.nodes[k])}$ had a value, and it has ${self.tex(self.env.nodes[k])}$ in a subscript. Put its definition again just above this line.")
        by = getattr(d, "by", None) or set()
        for k, v in d.free.items() if by else ():
            if k not in self.scope and k not in by and self.ver(k) != v and (e := self.get(k)) and e.kind in ("value", "func", "rule") and by & (set(e.free) | set(e.uses)):
                raise MathError(f"${d.tex}$ is a derivative that was found before ${e.tex or 'one of its names'}$ had its formula. Put its definition again just above this line.")
        self.through |= getattr(d, "through", set())

    def val(self, d):
        """Code for the value d, brought up to date with later definitions and with the variables in scope."""
        self.later(d)
        inside = [k for k in self.scope if k in d.uses]
        if any(k not in d.free for k in inside):    # the variable was replaced by its value when d was found, so find d again
            if d.node is None or not self.current({k: v for k, v in d.uses.items()}):
                raise MathError(f"${d.tex}$ was found with an earlier value of ${self.tex(self.env.nodes[next(k for k in inside if k not in d.free)])}$. Put its definition again just above this line.")
            x = self.tex(self.env.nodes[next(k for k in inside if k not in d.free)])
            if not any(self.scope[k][0] == "int" for k in inside):
                self.say(f"${d.tex}$ was defined with ${x}$, so here it changes with the ${x}$ of this line.")
            return self.inline(d)
        self.need(d)
        self.uses.update(d.uses)
        old = [k for k, v in d.free.items() if k in self.scope or self.ver(k) != v]
        lost = [k for k in old if k in self.scope and self.env.sets.get(d.free[k]) and not self.covers(k, self.env.sets[d.free[k]])]
        lost += [k for k in old if k not in self.scope and (self.env.sets.get(d.free[k]) and not self.keeps(k, d.free[k]) or k.startswith("#") and "rule:" + k[1:] in self.env.defs)]
        if not lost and old and isinstance(d.node, N) and self.narrow(d) and self.current({k: v for k, v in d.uses.items() if k not in d.free}) and d.py not in self.lambdas:
            return self.inline(d)                   # Cov[X_5, ΣX_i] is σ² only while n is at least 5
        if lost and d.node is not None:             # found when x was positive, and x no longer is, or before w_i got a formula
            x = self.env.nodes[lost[0]] if lost[0].startswith("#") else self.tex(self.env.nodes[lost[0]])
            if any(self.ver(k) != v for k, v in d.uses.items() if k not in d.free) or d.py in self.lambdas or not isinstance(d.node, N):
                raise MathError(f"${d.tex}$ was found " + (f"before ${x}_i$ had a formula" if lost[0].startswith("#") else f"when ${x}$ was in a smaller set") + ". Put its definition again just above this line.")
            return self.inline(d)
        self.free.update({k: v for k, v in d.free.items() if k not in old})
        if not old:
            return d.py
        pairs = []
        for k in old:
            if k.startswith("@"):
                v = self.env.defs["b" + k[1:]]
                pairs.append(f"**ws.entries({v.tex!r}, {self.env.nodes['#' + k[1:]]!r}, {self.val(v)})")
                self.free[k] = self.ver(k)
                continue
            if k.startswith("#b"):
                raise MathError(f"One of the vectors ${self.env.nodes[k]}_i$ got a value after ${d.tex}$ was found. Put that line again below it, with a number as the limit.")
            if k.startswith("#"):
                fam = self.env.families.get(k[1:])
                if getattr(fam, "law", None):
                    raise MathError(f"The sample ${self.env.nodes[k]}_i$ has changed since this was found. Put that line again below the new definition.")
                pairs += [f"{self.env.defs[x].tex!r}: {self.val(self.env.defs[x])}" for x, *_ in self.ver(k)] + [f"{'#' + self.env.nodes[k]!r}: None"] * bool(self.ver(k))
                self.free[k] = self.ver(k)
                continue
            n = self.env.nodes[k]
            code = self.g_sym(n).whole()
            pairs.append(f"**ws.entries({self.tex(n)!r}, {self.entries(n)!r}, {code})" if n.bold else f"{self.tex(n)!r}: {code}")
        if self.env.apart and any(k[:1] not in "#@" and self.is_random(self.env.nodes[k]) for k in old):
            pairs.append(f"'⊥': {sorted(tuple(sorted(p)) for p in self.env.apart)!r}")
        return f"ws.at({d.py}, {{{', '.join(pairs)}}})" if pairs else d.py

    def narrow(self, d):
        """Was d found under a condition on the limits of a sum?"""
        if not hasattr(d, "narrow"):
            d.narrow = any(kind == "limit" for kind, *_ in self.conditions([d.node]))
        return d.narrow

    def covers(self, k, assume):
        """Does the set that k was declared in contain every value that k takes in this integral or limit?"""
        e = self.scope[k]
        if e[0] != "var" or len(e) < 4:
            return True
        if "integer" in assume:
            return False
        ends = re.fullmatch(r"in [\[(](.*), ([^,]*|sp\.Rational\(.*\))[\])]", assume)
        a, b = ((0, math.inf) if "positive" in assume or "nonnegative" in assume else (-math.inf, math.inf)) if not ends else map(self.plain_number, ends.groups())
        lo, hi = map(self.fixed, e[2:4])
        if a is None or b is None or lo is None or not a <= lo <= b:
            return False
        if hi is None and b == math.inf:            # the integral from 0 to T
            d = self.get(self.key(e[3])) if e[3].k == "sym" else None
            if not d or not re.search("positive|nonnegative", getattr(d, "assume", "") or ""):
                self.say(f"${self.gen(e[3]).tex}$ is taken to be positive.")
            return True
        return hi is not None and a <= hi <= b

    @staticmethod
    def plain_number(code):
        m = re.fullmatch(r"(-?)sp\.(?:Integer\((-?\d+)\)|Rational\((-?\d+), (\d+)\)|oo)", code.strip())
        if not m:
            return None
        v = math.inf if m[2] is None and m[3] is None else int(m[2]) if m[2] else int(m[3]) / int(m[4])
        return -v if m[1] else v

    def fixed(self, n):
        """The value of a limit that is written with numbers only, else None."""
        if n.k == "num":
            return float(n.v)
        if n.k in ("paren", "neg"):
            v = self.fixed(n.a)
            return v if v is None or n.k == "paren" else -v
        if n.k == "const" and n.v in ("oo", "e") or n.k == "sym" and self.tex(n) in ("\\pi", "e"):
            return math.inf if n.k == "const" and n.v == "oo" else math.pi if n.k == "sym" and n.base == "\\pi" else math.e
        if n.k in ("div", "mul", "add"):
            a, b = self.fixed(n.a), self.fixed(n.b)
            if None in (a, b) or n.k == "div" and b == 0:
                return None
            return a / b if n.k == "div" else a * b if n.k == "mul" else a - b if getattr(n, "op", "+") == "-" else a + b
        return None

    def keeps(self, k, ver):
        """Is every value that k can have now also allowed by the declaration with this version?"""
        d = self.get(k)
        if d and d.kind != "name" and d.free:       # its value has names in it, so nothing is known about its sign
            return False
        d = d if d and d.kind == "name" else getattr(d, "under", None)
        return bool(d) and (d.ver == ver or getattr(d, "assume", None) == self.env.sets[ver])

    def inline(self, d, args=()):
        """The formula behind d, written out again with today's meanings."""
        if len(self.stack) > 60:
            raise MathError("This refers to too many earlier steps. Give one of them a number first.")
        self.stack.append(d)
        try:
            with self.binding(*args):
                return f"({self.gen(d.node).whole()})"
        finally:
            self.stack.pop()

    def symbol(self, n, assume="real=True"):
        py = self.pyname(n)
        if (base := re.sub(r"\\bar\{((?:[^{}]|\{[^{}]*\})*)\}|\^\{\*\}", r"\1", self.tex(n))) != self.tex(n) and self.is_complex(base):
            raise MathError(f"I do not know complex conjugates yet. For $z\\bar{{z}}$, write $|z|^2$.")
        self.syms[py] = f"{py} = sp.Symbol({self.tex(n)!r}{', ' + assume if assume else ''})"
        return py

    def is_complex(self, tex):
        """Is this the name of a number declared with ℂ?"""
        flat = lambda t: re.sub(r"[{}\s]", "", t)
        return any(f.assume == "" and flat(tex).startswith(flat(k.strip("|")) + "_") for k, f in self.env.families.items()) or \
            any(d.kind == "name" and getattr(d, "assume", None) == "" and flat(d.tex) == flat(tex) for d in self.env.defs.values())

    def beside(self, n, code):
        """The code for z̄, which looks at the value of z when there is one."""
        z = n.but(acc=None if n.acc == "bar" else n.acc, star=n.star.replace("*", ""))
        if n.bold or z.star or z.acc or self.key(z) == self.key(n):
            return code
        saved = dict(self.free), dict(self.uses), dict(self.syms), dict(self.deps)
        kept, self.auto, self.pre, self.defines, self.alone = (self.auto, self.pre, self.defines, self.alone), {}, [], [], True
        try:                                        # the members of rules that z needs are worked out in here, because the line that used them first can have an error
            d = self.get(self.key(z))
            if self.key(z) in self.scope or d and d.kind == "value" or self.family(z) or self.numbers(z) and (self.parent(z) or self.row(z)):
                value = self.g_sym(z).code
                steps = [f"({py} := {v})" for py, _, v in (q.partition(" = ") for q in self.pre)]
                code = f"ws.no_bar({code}, lambda: ({', '.join([*steps, value])},)[-1])"
                self.maybe.update({p: c for p, c in self.deps.items() if p not in saved[3]})
        except MathError:                           # z has an error, which is no reason to refuse z̄
            self.syms = saved[2]
        finally:
            self.auto, self.pre, self.defines, self.alone = kept
        self.free, self.uses, self.deps = saved[0], saved[1], saved[3]
        return code

    def name_code(self, d):
        """A declared name."""
        self.free.update({k: self.ver(k) for k in d.free})
        here = {k for k in self.scope if k in d.uses or k in d.free}
        self.bound |= here                          # E[X] in R(θ) := E[X] has to see the new θ
        if d.node is not None and (not self.current(d.uses) or callable(d.node) and any(k not in d.free for k in here)):      # or σ had a value when X ∼ N(0, σ²) was written      # its interval or distribution mentions a name that has changed
            scope, self.scope, touched, self.touched = self.scope, {k: ("var", f"sp.Symbol({self.tex(self.env.nodes[k])!r}, real=True)") for k in self.scope if k in self.env.nodes}, self.touched, set()
            try:
                line = d.node(self, d.py)
            finally:
                here |= self.touched & set(self.scope)
                self.scope, self.touched, self.bound = scope, touched, self.bound | here
            if here:
                return line.partition(" = ")[2]
            self.syms[d.py] = line
            return d.py
        self.syms[d.py] = d.line
        self.deps.update(d.deps)
        return d.py

    def subst(self, n):
        """Evaluate a subscript that contains the variable of a sum or rule, or belongs to a family x_i.
        Returns the node with a numeric subscript, or the list of index codes."""
        up = re.fullmatch(r"\((\\?[a-zA-Z]+)\)", n.star)
        at = up and self.scope.get(self.plain(Tok(up[1], 0, 0)), ("",))
        if at and at[0] in ("int", "idx"):          # the sum runs over the label of x^{(i)}
            if n.sub is not None:
                raise MathError(f"${self.tex(n)}$ has two indices. Write it with one name and two subscripts, as in $x_{{ij}}$.")
            self.touched.add(self.plain(Tok(up[1], 0, 0)))
            return (n.but(star=f"({at[1]})"), None) if at[0] == "int" else (n.but(star="(\\cdot)", sub=[Tok(up[1], 0, 0)]), [E(at[1], ATOM, "s", up[1], ATOM)])
        if up and not at[0] and n.sub is None and (v := self.whole_of(self.get(self.plain(Tok(up[1], 0, 0))))) and self.key(n) not in self.env.defs:
            self.use(self.plain(Tok(up[1], 0, 0)))
            return n.but(star=f"({v})"), None
        if n.sub is None or any(t.v == "word" for t in n.sub):
            return n, None
        letters = [t for t in n.sub if is_letter(t)]
        used = [t for t in letters if self.scope.get(self.plain(t), ("",))[0] in ("int", "idx")]
        every = n.bold and getattr(self.env.families.get(self.key(n.but(sub=None))), "size", None) is not None and getattr(self.env.defs.get(self.key(n)), "declared", False)      # 𝐱_i ∈ ℝ^d speaks about every 𝐱_i
        if self.key(n) not in self.env.defs or every:
            used += [t for t in letters if t not in used and (self.counts(t, n) or t.v in self.deltas() and self.plain(t) not in self.scope)]
        fam = self.env.families.get(self.key(self.base(n))) if not all(t.v in LABELS for t in letters) else None
        if len(n.sub) == 2 and digit(n.sub[0].v) and n.sub[1].v in ("i", "j", "k", "t") and n.base[:1].islower() and self.key(n) not in self.env.defs:
            raise MathError(f"Is ${self.tex(n)}$ an entry with two subscripts? Then put a comma between them, as in $x_{{2,i}}$. I cannot read a product inside a subscript.")
        if not used and not ((fam or self.parent(n)) and letters and not n.bold and self.key(n) not in self.env.defs and all(is_letter(t) or digit(t.v) or t.v in "+-," for t in n.sub)):
            return n, None
        parts = split(n.sub, {","})[0]
        if len(parts) == 1 and not any(t.v in "+-(" for t in n.sub):
            if len(n.sub) == 2 and digit(n.sub[0].v) and is_letter(n.sub[1]) and n.base[:1].islower():
                raise MathError(f"Is ${self.tex(n)}$ an entry with two subscripts? Then put a comma between them, as in $x_{{2,i}}$. I cannot read a product inside a subscript.")
            parts, run = [], None                   # ij is the pair i, j, but 12 is twelve
            for t in n.sub:
                if digit(t.v) and run is not None:
                    run.append(t)
                else:
                    run = [t] if digit(t.v) else None
                    parts.append(run or [t])
        idx = [self.index(Parser(p).full()) for p in parts if p]
        if all(i.val is not None for i in idx):
            s = [str(i.val) for i in idx]
            s = "".join(s) if len(s) == 1 or all(len(x) == 1 for x in s) else ",".join(s)
            return n.but(sub=[Tok(ch, 0, 0) for ch in s]), None
        return n, idx

    def whole_of(self, d):
        """The value of a definition when it is a whole number written with numbers only. None when it has other names in it, and False when it is another number."""
        if d is None or d.kind != "value" or d.ty != "s":
            return False
        if d.val is not None:
            return d.val
        if d.free or getattr(d, "declared", False):
            return None
        v = self.fixed(d.node) if d.node is not None else None
        return None if v is None else round(v) if abs(v) < 1e9 and v == round(v) else False

    def counts(self, t, n):
        """Is this letter in the subscript of n a counter that has a value, as in x_k after k := 2? A letter such as m := 9.1 is a label in F_m."""
        k = self.plain(t)
        d = self.get(k) if t.v in INDEX and k not in self.scope else None
        v = self.whole_of(d)
        if v is False:
            return False
        self.say(f"${self.tex(n)}$ depends on the value of ${t.v}$ here" + (f", which is {v}." if v is not None else "."))
        return True

    def deltas(self):
        """The letters in the subscripts of a δ on this line."""
        return {x for q in re.findall(r"\\delta_\{([^{}]*)\}", self.src) for x in re.findall(r"[a-zA-Z]", q)}

    def index(self, n):
        """A whole-number expression inside a subscript."""
        if n.k == "paren":
            return self.index(n.a)
        if n.k == "add":
            a, b = self.index(n.a), self.index(n.b)
            return E(f"{a.code} {n.op} {b.code}", ADD, "s", f"{a.tex}{n.op}{b.tex}", ADD, val=None if a.val is None or b.val is None else a.val + b.val if n.op == "+" else a.val - b.val)
        if n.k == "num" and n.v.isdigit():
            return E(n.v, ATOM, "s", n.v, ATOM, val=int(n.v))
        if n.k == "sym":
            k = self.key(n)
            s = self.scope.get(k)
            if s and s[0] == "int":
                self.touched.add(k)
                return E(str(s[1]), ATOM, "s", str(s[1]), ATOM, val=s[1])
            if s:
                self.touched.add(k)
                return E(s[1], ATOM, "s", self.tex(n), ATOM)
            self.env.nodes[k] = n
            if n.sub is None and not n.bold and not n.acc:
                self.letters_[self.pyname(n)] = n.base
            d = self.get(k)
            if d is None:
                self.whole_number(n, WHOLE)
            elif d.kind == "value" and d.val is None or d.kind not in ("value", "name"):
                raise MathError(f"The subscript ${self.tex(n)}$ must be a whole number.")
            e, v = self.g_sym(n), self.whole_of(d)
            if v is not None and v is not False:
                return E(str(v), ATOM, "s", str(v), ATOM, val=v)
            return E(e.code, e.prec, "s", e.tex, ATOM, val=e.val)
        raise MathError("I can only use + and − of whole numbers inside a subscript.")

    def whole_number(self, n, assume, why=""):
        k = self.key(n)
        d = Def("name", tex=self.tex(n), py=self.pyname(n), cell=self.cell, ver=self.env.tick(), now=True, member=None, assume=assume)
        d.line = f"{d.py} = sp.Symbol({self.tex(n)!r}, {assume})"
        self.new[k] = d
        self.say(f"From here on, ${self.tex(n)}$ is a whole number, " + ("0 or more." if assume == WHOLE0 else "1 or more."))

    # ---- expressions
    def gen(self, n):
        return getattr(self, "g_" + n.k)(n)

    def g_num(self, n):
        if "." in n.v:
            return E(f"sp.Rational('{n.v}')", ATOM, "s", n.v, ATOM)
        return E(str(int(n.v)), ATOM, "s", n.v, ATOM, True, int(n.v))

    def g_const(self, n):
        c = {"e": ("sp.E", "\\mathrm{e}"), "i": ("sp.I", "\\mathrm{i}"), "oo": ("sp.oo", "\\infty")}[n.v]
        return E(c[0], ATOM, "s", c[1], ATOM)

    def g_paren(self, n):
        a = self.gen(n.a)
        if a.open or a.ty != "s" and a.tp == MUL:   # keep (aᵀw)a visibly different from a product read left to right
            return E(a.code, a.prec, a.ty, f"\\left({a.tex}\\right)", ATOM, a.isint, a.val)
        return E(a.code, a.prec, a.ty, a.tex, a.tp, a.isint, a.val)

    def g_sym(self, n):
        shown = n
        if n.base == "\\delta" and n.sub and not (n.bold or n.acc or n.star or n.style) and (d := self.delta(n)):
            return d
        n, idx = self.subst(n)
        if idx:
            return self.g_item(n, idx)
        k = self.key(n)
        if k in self.scope:
            self.touched.add(k)
            s = self.scope[k]
            if s[0] == "int":
                return E(str(s[1]), ATOM, "s", str(s[1]), ATOM, True, s[1])
            return E(s[1], ATOM, "m" if n.bold else "s", self.tex(shown), ATOM)
        self.env.nodes[k] = n
        self.use(k)
        d, x, tex = self.get(k), self.tex(n), self.tex(n)
        if d and getattr(d, "declared", False) and n.sub and (f := self.family(n)):      # 𝐡_t ∈ ℝ^d gives the size, and the rule 𝐡_t := ... the value
            d = None
        if d:
            if d.kind in ("func", "unknown"):
                raise MathError(f"${x}$ is a function, so it needs an argument.")
            if d.kind == "name":
                self.free[k] = self.ver(k)
                return E(self.name_code(d), ATOM, "s", tex, ATOM)
            if getattr(d, "declared", False):       # its letters stay in the result until it gets a value
                self.free[k] = d.ver
            return E(self.val(d), ATOM, d.ty, tex, ATOM, val=d.val)
        nums = self.numbers(n)
        if nums:
            p = self.parent(n)
            if p:
                return E(f"ws.entry({self.g_sym(p[1]).code}, {self.tex(self.base(n))!r}, {', '.join(map(str, nums))})", ATOM, "s", tex, ATOM)
            if row := self.row(n):
                return E(f"ws.entry_at({self.g_sym(row[0]).code}, {row[1]})", ATOM, "s", tex, ATOM)
        f = self.family(n)
        if f:
            if not nums or len(nums) > 1:
                return self.rule_at(n, f, None)
            return self.unroll(n, nums[0], f)
        every = self.env.families.get(self.key(n.but(sub=None))) if n.bold and n.sub and n.sub[0].v != "word" else None
        if getattr(every, "size", None) is not None:
            self.env.nodes.setdefault(k, n)         # 𝐱_1 or 𝐱_j after 𝐱_i ∈ ℝ^d
            self.free[k] = self.ver(k)
            return E(f"ws.vector({x!r}, {self.entries(n)!r}, {self.gen(every.size).code}, 1{every.extra})", ATOM, "m", tex, ATOM)
        if n.bold:
            if n.base in ("I", "0") and n.sub is None and not n.acc:
                return E("ws.Flex(1)" if n.base == "I" else "ws.Flex(0)", ATOM, "m", tex, ATOM)
            if n.base == "1" and n.sub is None and not n.acc and not n.star:
                return E("ws.Ones()", ATOM, "m", tex, ATOM)
            if n.base in ("I", "0", "1") and n.sub is not None and n.sub[0].v != "word" and not n.acc and not n.star:      # 𝐈_n and 𝟏_n
                size = self.gen(Parser(n.sub).full())
                if size.ty == "s":
                    return E(f"ws.zero({size.code}, 1)" if n.base == "0" else f"ws.vector({self.tex(n.but(sub=None))!r}, {n.base!r}, {size.code}, {size.code if n.base == 'I' else 1})", ATOM, "m", tex, ATOM)
            col = n.base.islower() or n.base.startswith("\\") and n.base[1].islower() or n.base == "1"
            dims = ["n", "2", "3"] if col else ["m\\times n", "2\\times 2", "3\\times 2"]
            raise MathError(f"I need the size of ${x}$ first." + (" A letter such as n means any size." if col else ""), [
                {"label": f"${x}\\in\\mathbb{{R}}^{{{s}}}$", "insertBefore": f"{x}\\in\\mathbb{{R}}^{{{s}}}"} for s in dims])
        if not (n.sub or n.acc or n.star or n.style):
            if n.base == "e":
                return E("sp.E", ATOM, "s", "\\mathrm{e}", ATOM)
            if n.base == "\\pi":
                return E("sp.pi", ATOM, "s", "\\pi", ATOM)
        fam = self.env.families.get(self.key(self.base(n))) if n.sub is not None else None
        self.free[k] = self.ver(k)
        if getattr(fam, "law", None) and (getattr(n, "pair", False) or any(t.v == "," for t in n.sub)):
            self.one_subscript(n, 2)
        if nums and getattr(fam, "law", None):
            self.one_subscript(n, len(nums))
            self.uses.update(fam.uses)
            return E(f"ws.item({self.tex(n.but(sub=None))!r}, {nums[0]}, law={self.name_code(fam)})", ATOM, "s", tex, ATOM)
        return E(self.beside(n, self.symbol(n, fam.assume if fam and nums else "real=True")), ATOM, "s", tex, ATOM)

    def delta(self, n):
        """δ_{ij} is 1 when i = j and 0 otherwise, unless δ is used for something else."""
        parts = split(n.sub, {","})[0]
        if len(parts) == 1:
            parts = [[t] for t in parts[0]] if len(parts[0]) == 2 and any(is_letter(t) for t in parts[0]) else []
        if len(parts) != 2 or any(t.v == "word" for p in parts for t in p) or self.key(n) in self.env.defs or self.env.families.get(self.key(self.base(n))) or self.family(n) or self.parent(n):
            return None
        a, b = (self.index(Parser(p).full()) for p in parts)
        self.say(f"${self.tex(n)}$ is 1 when its two subscripts are equal and 0 otherwise.")
        return E(f"sp.KroneckerDelta({a.code}, {b.code})", ATOM, "s", self.tex(n), ATOM)

    def g_item(self, n, idx):
        """x_i, where i is not yet a number."""
        f = self.family(n)
        if f:
            if len(idx) != 1:
                raise MathError("A rule has one subscript.")
            return self.rule_at(n, f, idx[0])
        x = self.tex(n.but(sub=None))
        if n.bold and "(\\cdot)" in n.star:
            raise MathError(f"A sum over the vectors ${x.replace(chr(92) + 'cdot', idx[0].tex)}$ needs numbers as limits. With a named size, put them in a matrix.")
        if n.bold:
            every = self.env.families.get(self.key(n.but(sub=None)))
            if self.get(self.key(n.but(sub=None))) is not None and len(idx) > 0 and getattr(every, "size", None) is None:
                raise MathError(f"${x}$ is one vector above, so ${self.tex(n)}$ would need another letter.")
            if getattr(every, "size", None) is None:
                raise MathError(f"I need the size of the vectors ${self.tex(n)}$ first.", [{"label": f"${self.tex(n)}\\in\\mathbb{{R}}^{{d}}$", "insertBefore": f"{self.tex(n)}\\in\\mathbb{{R}}^{{d}}"}])
            if len(idx) != 1:
                raise MathError(f"The vectors ${self.tex(n)}$ need one subscript.")
            if letter := self.outside(idx[0].code):       # 𝐱_i in p_i := σ(𝐰ᵀ𝐱_i), used outside of a sum
                m = n.but(sub=letter)
                if own := self.exceptions(n):
                    self.say(f"${self.tex(m)}$ stands for one of the vectors without a value of their own, so not for ${own[0].tex}$.")
                d = self.get(self.key(m))
                if d and d.kind == "value":
                    self.use(self.key(m))
                    return E(self.val(d), ATOM, d.ty, self.tex(m), ATOM)
                self.env.nodes.setdefault(self.key(m), m)
                self.free[self.key(m)] = self.ver(self.key(m))
                return E(f"ws.vector({self.tex(m)!r}, {self.entries(m)!r}, {self.gen(every.size).code}, 1{every.extra})", ATOM, "m", self.tex(m), ATOM)
            base = self.key(n.but(sub=None))
            if one := next((q for q, e in self.scope.items() if q != base and q.startswith(base) and e[0] == "var"), None):
                raise MathError(f"This sum over ${self.tex(n)}$ also contains ${self.tex(self.env.nodes[one])}$, which is a variable here. Write that term outside the sum, or give the limit a value.")
            if own := self.exceptions(n):
                raise MathError(f"${own[0].tex}$ has a value of its own above, so this sum needs numbers as limits. Give the limit a value first.")
            self.env.nodes["#" + base] = x
            self.free["#" + base] = self.ver("#" + base)
            self.vectors_in |= {idx[0].code}
            return E(f"ws.member({x!r}, {self.tex(self.base(n))!r}, {self.gen(every.size).code}, {idx[0].code}{every.extra})", ATOM, "m", self.tex(n), ATOM)
        p = self.parent(n)
        if p:
            return E(f"ws.entry({self.g_sym(p[1]).code}, {x!r}, {', '.join(i.code for i in idx)})", ATOM, "s", self.tex(n), ATOM)
        b = self.key(self.base(n))
        fam = self.env.families.get(b)
        if fam is None:
            fam = self.env.families[b] = Def("family", ver=self.env.tick(), assume="real=True")
        k = "#" + b
        self.env.nodes[k] = x
        self.free[k] = self.uses[k] = self.ver(k)
        self.free["@" + b] = self.uses["@" + b] = self.ver("@" + b)
        own = [d for d in self.env.defs.values() if d.kind == "value" and d.member == k]
        if own and any(i.val is None for i in idx) and not self.quiet:
            d = own[0]
            if self.asleep:                         # in the formula of a function, which is written out for each number
                return E(f"ws.no_letter({d.tex!r})", ATOM, "s", self.tex(n), ATOM)
            raise MathError(f"${d.tex}$ has a value, so " + ("this sum needs numbers as limits. Give the limit a value first." if any(e[0] == "idx" for e in self.scope.values()) else f"the subscript of ${self.tex(n)}$ needs to be a number."))
        extra = "" if fam.assume == "real=True" else ", " + (fam.assume or "real=None")       # ℂ
        if getattr(fam, "law", None):
            self.one_subscript(n, len(idx))
            self.uses.update(fam.uses)
            extra = f", law={self.name_code(fam)}"
        return E(f"ws.item({x!r}, {', '.join(i.code for i in idx)}{extra})", ATOM, "s", self.tex(n), ATOM)

    def one_subscript(self, n, count):
        if count > 1 or any(t.v == "," for t in n.sub or []):
            raise MathError(f"The sample ${self.tex(self.base(n))}_i$ above has one subscript, so ${self.tex(n)}$ is something else. Use another letter for one of them.")

    def exceptions(self, n):
        """x_2 := 0 next to a rule or a declaration for every x_i."""
        base = self.key(n.but(sub=None))
        return [d for k, d in self.env.defs.items() if d.kind == "value" and not getattr(d, "declared", False) and k.startswith(base) and k[len(base):].isdigit() and (int(k[len(base):]) > 0 or self.from_zero)]

    def rule_at(self, n, f, idx):
        """s_i, or M_t, from a rule for every i."""
        if idx is None and len(n.sub or ()) != 1 and not any(t.v in "+-" for t in n.sub or ()):
            raise MathError(f"${self.tex(n)}$ comes from a rule. Give the subscript as a number.")
        idx = idx or self.index(Parser(n.sub).full())
        if self.closing and self.closing[0] is f and len(self.closing) == 4:
            if self.offset(idx.code) != self.closing[1:3]:
                raise MathError(f"This rule uses more than the value just before it, so I can work it out for numbers only. Give the subscript of ${self.tex(n)}$ as a number.")
            return E(self.closing[3], ATOM, "m" if n.bold else "s", self.tex(n), ATOM)
        if self.closing and self.closing[0] is f:
            _, now, before = self.closing
            if not re.fullmatch(rf"\(?{now}( - 1)?\)?( - 1)?", idx.code) or idx.code.count("- 1") != 1:
                raise MathError(f"This rule uses more than the value just before it, so I can work it out for numbers only. Give the subscript of ${self.tex(n)}$ as a number.")
            return E(before, ATOM, "s", self.tex(n), ATOM)
        if idx.val is not None:
            return self.gen(n.but(sub=[Tok(c, 0, 0) for c in str(idx.val)]))
        self.through.add(self.key(n.but(sub=None)))
        if f.recursive:
            return self.closed_rule(n, f, idx)
        if own := self.exceptions(n):
            raise MathError(f"${own[0].tex}$ has a value of its own above, so I can use this rule only for numbers. " + ("Give the limit a value first." if any(e[0] == "idx" for e in self.scope.values()) else f"Give the subscript of ${self.tex(n)}$ as a number."))
        code = idx.code + (f" - {f.shift}" if f.shift else "")
        with self.binding((f.index, ("idx", f"({code})"))):
            self.uses.update(f.uses)
            e = self.gen(f.node)
        return E(f"({e.code})", ATOM, e.ty, self.tex(n), ATOM)

    def closed_rule(self, n, f, idx):
        """M_t for a letter t, from a rule such as M_t := β M_{t-1} + (1 - β) g_t and a starting value."""
        base = n.but(sub=None)
        given = sorted(int("".join(t.v for t in self.env.nodes[k].sub)) for k, d in self.env.defs.items() if d.kind == "value" and d.member == "#" + self.key(base))
        if not given:
            return self.steps(n, f, idx)
        if n.bold:
            raise MathError(f"With a starting value, I can work out this rule for vectors only at a number, as in ${self.tex(n.but(sub=[Tok('3', 0, 0)]))}$. For one step from any point, leave out the line with the starting value.")
        if len(given) != 1:
            first = self.tex(n.but(sub=[Tok(str(1 if f.shift else 0), 0, 0)]))
            raise MathError(f"The rule needs a starting value: define ${first}$." if not given else f"${self.tex(base)}$ has more than one value of its own above, so I can work out this rule for numbers only.")
        start = self.gen(n.but(sub=[Tok(c, 0, 0) for c in str(given[0])]))
        self.uses["rule:" + self.key(base)] = self.ver("rule:" + self.key(base))
        now, before = f"n{len(self.lambdas)}_", f"p{len(self.lambdas)}_"
        saved, self.closing = self.closing, (f, now, before)
        try:
            with self.binding((f.index, ("idx", f"({now} - {f.shift})" if f.shift else now))):
                self.uses.update(f.uses)
                e = self.gen(f.node)
        finally:
            self.closing = saved
        if e.ty != "s" or start.ty != "s":
            raise MathError(f"${self.tex(n)}$ comes from a rule for vectors. Give the subscript as a number.")
        return E(f"ws.by_rule(lambda {now}, {before}: {e.whole()}, {start.whole()}, {given[0]}, {idx.code}, {self.tex(n)!r})", ATOM, "s", self.tex(n), ATOM)

    @staticmethod
    def offset(code):
        """("t", 1) for a subscript t + 1."""
        names = set(re.findall(r"[^\W\d]\w*", code))
        if len(names) != 1 or not re.fullmatch(r"[\w\s()+-]+", code):
            return None
        x = names.pop()
        a, b = (eval(code, {"__builtins__": {}}, {x: v}) for v in (0, 1))
        return (x, a) if b - a == 1 else None

    def outside(self, code):
        """The subscript i or i + 1 as typed, when its letter does not belong to a sum or to a function."""
        at_ = self.offset(code)
        letter = self.letters_.get(at_[0]) if at_ else None
        if letter is None or self.asleep or any(e[1] == at_[0] for e in self.scope.values()):
            return None
        return [Tok(letter, 0, 0)] + ([Tok("+" if at_[1] > 0 else "-", 0, 0), Tok(str(abs(at_[1])), 0, 0)] if at_[1] else [])

    def lowest(self, f):
        """The letter and the smallest shift at which this line needs a rule that has no starting value: w_t in a claim about w_{t+1} and w_t."""
        low, seen, todo = {}, set(), []

        def walk(m, env):
            if isinstance(m, (list, tuple)):
                for q in m:
                    walk(q, env)
            elif isinstance(m, N):
                g = self.family(m) if m.k == "sym" and m.sub and m.sub[0].v not in WORDY else None
                if g and (ts := [t for t in m.sub if is_letter(t)]):
                    s = "".join("x" if is_letter(t) else t.v for t in m.sub)
                    o = self.offset(s) if len(ts) == 1 else None
                    top = env.get(self.plain(ts[0]), (self.plain(ts[0]), 0)) if env is not None else None
                    if o and top:
                        todo.append((g, top[0], top[1] + o[1]))
                d = self.get(self.key(m)) if m.k == "sym" and not g else self.get(self.key(m.f)) if m.k == "juxt" and m.f.k == "sym" else None
                if d and d.kind in ("func", "value") and isinstance(d.node, N) and id(d) not in seen:      # f(x) := w_t x
                    seen.add(id(d))
                    walk(d.node, env)
                for a, v in m.__dict__.items():
                    if a not in ("k", "src", "sub"):
                        walk(v, env)
        walk(self.trees, {})
        for _ in range(400):
            if not todo:
                break
            g, x, o = todo.pop()
            if (id(g), x, o) in seen:
                continue
            seen.add((id(g), x, o))
            if not g.recursive:
                walk(g.node, {g.index: (x, o - g.shift)})
                continue
            old = low.get(id(g))
            if old and old[0] != x:
                raise MathError(f"This line uses ${g.tex}$ with two different letters, and the rule has no starting value. Use one letter.")
            old = old or (x, 0 if g.shift else -1, o)     # M_t := β M_{t-1} + ... holds from t = 1, so M_t is not any number, but M_{t-1} is
            a, b = min(o, old[1]), max(o, old[2])
            low[id(g)] = (x, a, b)
            for q in range(a + 1, b + 1):           # the steps from the earliest value to the last one
                if (id(g), x, q, "step") not in seen:
                    seen.add((id(g), x, q, "step"))
                    here = len(todo)
                    walk(g.node, {g.index: (x, q - g.shift)})
                    todo[here:] = [e for e in todo[here:] if e[0] is not g]
        else:
            raise MathError(f"This rule needs a starting value here, such as ${f.tex.replace('t', '0')}$.")
        return low.get(id(f))

    def steps(self, n, f, idx):
        """w_{t+1} from the rule w_{t+1} := w_t - η f'(w_t), in terms of w_t, which can be any number or vector."""
        at_, low = self.offset(idx.code), self.lowest(f)
        first = self.tex(n.but(sub=[Tok(str(1 if f.shift else 0), 0, 0)]))
        letter = self.env.nodes.get(low[0]) if low else None
        if not at_ or not letter or at_[1] < low[1] or at_[1] - low[1] > 12 or self.asleep or any(e[1] == at_[0] for e in self.scope.values()):
            raise MathError(f"The rule needs a starting value: define ${first}$.")
        base = n.but(sub=[Tok(letter.base, 0, 0)] + ([Tok("+" if low[1] > 0 else "-", 0, 0), Tok(str(abs(low[1])), 0, 0)] if low[1] else []))
        k = self.key(base)
        self.env.nodes.setdefault(k, base)
        self.free[k] = self.ver(k)
        for q in (low[0], "rule:" + self.key(n.but(sub=None))):
            self.uses[q] = self.ver(q)
        if n.bold:
            every = self.env.families.get(self.key(n.but(sub=None)))
            size = getattr(every, "size", None)
            whole = self.get(self.key(n.but(sub=None)))
            if size is None and not (whole and whole.ty == "m"):
                raise MathError(f"I need the size of ${self.tex(base)}$ first.", [{"label": f"${self.tex(base)}\\in\\mathbb{{R}}^{{d}}$", "insertBefore": f"{self.tex(base)}\\in\\mathbb{{R}}^{{d}}"}])
            size = self.gen(size).code if size is not None else f"{self.gen(n.but(sub=None)).code}.shape[0]"
            now = f"ws.vector({self.tex(base)!r}, {self.entries(base)!r}, {size}, 1)"
        else:
            now = self.symbol(base)
        for o in range(low[1] + 1, at_[1] + 1):
            before = f"p{len(self.lambdas)}_"
            saved, self.closing = self.closing, (f, at_[0], o - 1, before)
            self.lambdas.append(before)
            try:
                with self.binding((f.index, ("idx", f"({at_[0]} + {o - f.shift})"))):
                    self.uses.update(f.uses)
                    e = self.gen(f.node)
            finally:
                self.closing = saved
                self.lambdas.pop()
            now = f"(lambda {before}: {e.whole()})({now})"
        return E(now, ATOM, "m" if n.bold else "s", self.tex(n), ATOM)

    def unroll(self, n, i, f):
        """The value of M_2 from a rule such as M_t := ... with t = 2."""
        k, x = self.key(n), self.tex(n)
        self.steps_of.add(self.key(n.but(sub=None)))
        t = i - f.shift
        if t < (0 if f.shift > 0 else 1) and f.recursive:
            raise MathError(f"The rule needs a starting value: define ${x}$.")
        if len(self.stack) > 150:
            raise MathError("The rule goes back more than 150 steps without reaching a starting value.")
        a = self.auto.get(k) or (None if self.alone else self.env.auto.get(k))
        if not (a and a.rule == f.ver and self.current(a.uses)):
            saved, self.scope = (self.scope, self.free, self.uses, self.lambdas), {f.index: ("int", t)}
            self.free, self.uses, self.lambdas = {}, {k: self.ver(k)}, []
            self.stack.append(k)
            try:
                e = self.gen(f.node)
                free, uses = self.free, self.uses
            finally:
                self.scope, self.free, self.uses, self.lambdas = saved
                self.stack.pop()
            py = self.pyname(n)
            self.pre.append(f"{py} = {e.whole()}")
            self.syms.pop(py, None)
            self.defines.append(py)
            a = self.auto[k] = Def("value", ty=e.ty, py=py, cell=self.cell, tex=x, ver=("rule", f.ver), rule=f.ver, free=free, uses=uses, node=f.node, at=(f.index, ("int", t)), member=None)
        if any(q in a.uses for q in self.scope):
            self.uses.update(a.uses)
            return E(self.inline(a, [a.at]), ATOM, a.ty, x, ATOM)
        return E(self.val(a), ATOM, a.ty, x, ATOM)

    def g_neg(self, n):
        a = self.gen(n.a)
        if a.ty != "s":
            return E(f"ws.mul(-1, {a.code})", ATOM, "m", "-" + a.t(MUL), ADD, open=a.open)
        return E("-" + a.c(MUL), ADD, "s", "-" + a.t(MUL), ADD, a.isint, None if a.val is None else -a.val, a.open)

    def g_add(self, n):
        a, b = self.gen(n.a), self.gen(n.b)
        tex = f"{a.left(ADD)}{n.op}{b.t(MUL)}"
        val = None if a.val is None or b.val is None else a.val + b.val if n.op == "+" else a.val - b.val
        if a.ty == b.ty == "s":
            return E(f"{a.code} {n.op} {b.c(MUL)}", ADD, "s", tex, ADD, a.isint and b.isint, val, b.open)
        if a.ty != b.ty:
            self.lost_bold(n.a if a.ty == "s" else n.b)
        return E(f"ws.add({a.code}, {b.code}{'' if n.op == '+' else ', -1'})", ATOM, "m", tex, ADD, open=b.open)

    def twin(self, n):
        """Is n a plain name without a meaning, next to a vector with the same letter in bold?"""
        return n.k == "sym" and not n.bold and n.sub is None and not n.star and self.get(self.key(n)) is None and self.key(n) not in self.scope and self.get(self.key(n.but(bold=True))) is not None

    def lost_bold(self, n, much=""):
        """Xw - y, where the vector is a bold y."""
        while n.k in ("neg", "paren") or n.k == "mul" and n.op != "\\odot":
            n = n.b if n.k == "mul" else n.a
        if self.twin(n):
            raise MathError(f"{much}Here ${self.tex(n)}$ is a plain number, and ${self.tex(n.but(bold=True))}$ is the vector. Make it bold with ⌘B.")

    def at_number(self, n):
        """df/dx(3), where f(x) := ..., is f'(3) and not a product."""
        d = n.a.b if n.a.k == "mul" and n.a.op == "" else n.a
        if d.k != "deriv" or not d.lone or n.b.k != "paren":
            return None
        f, single = self.applied(d.a, d.vs[:1]), n.b.a.k in ("num", "sym", "neg", "div")
        if f is d.a and not single:
            return None
        if f is d.a or len(f.args) != 1 or not single:
            raise MathError("A bracket after a derivative can mean its value at a point or a product. For the value, write |_{x=3} after it. For a product, put a · before the bracket.")
        d = d.but(a=f.but(args=[n.b.a]))
        return N("mul", op="", a=n.a.a, b=d) if n.a.k == "mul" else d

    def standard(self, f, k):
        """Is f the Φ or Γ that everyone means, and not a name of this sheet?"""
        return f.base in (r"\Phi", r"\Gamma") and f.sub is None and not f.bold and not f.acc and k not in self.scope and not self.get(k)

    def powered(self, n):
        """Φ²(x), Φ⁻¹(p), and f²(3), where f(x) := ..., are not products."""
        e, b, outer_ = n.a.b if n.a.k == "mul" and n.a.op == "" else n.a, n.b, []
        while b.k in ("pow", "fact"):
            outer_.append(b)
            b = b.a
        if n.op or e.k != "pow" or e.a.k != "sym" or b.k != "paren":
            return None
        f, k, p = e.a, self.key(e.a), e.b
        d = None if k in self.scope else self.get(k)
        if not (d and d.kind in ("func", "unknown") or not d and self.standard(f, k)):
            return None
        x = self.tex(f)
        if p.k == "neg" and p.a.k == "num" and p.a.v == "1" and not d and f.base == r"\Phi":
            m = N("call", f="quantile", args=[b.a], base=None)
        elif p.k == "num" and p.v.isdigit() and int(p.v) > 0:
            m = N("pow", a=N("juxt", f=f, args=[b.a], primes=0, post=N("hole")), b=p)
        else:
            raise MathError(f"${x}^{{{self.gen(p).tex}}}$ can mean an inverse function or a power of ${x}$. For the power, write the exponent after the brackets.")
        for q in outer_[::-1]:
            m = q.but(a=m)
        return n.but(a=n.a.a, b=m) if n.a.k == "mul" and n.a.op == "" else m

    def random_in(self, n):
        if isinstance(n, (list, tuple)):
            return any(map(self.random_in, n))
        if not isinstance(n, N):
            return False
        d = self.get(self.key(n)) if n.k == "sym" else None
        return bool(d and getattr(d, "random", False)) or n.k != "sym" and self.random_in(list(n.__dict__.values()))

    def g_mul(self, n):
        if n.op == "" and (m := self.at_number(n) or self.powered(n)):
            return self.gen(m)
        e = n.a.b if n.a.k == "mul" else n.a
        if n.op == "" and e.k == "sym" and self.key(e) == "|||E|" and self.get("|||E|") is None and self.random_in(n.b):
            raise MathError("Write an expected value with square brackets, as in E[X²]. If E is a number, define it first.")
        a, b = self.gen(n.a), self.gen(n.b)
        if n.op in ("\\odot", "\\oslash"):
            if "mat" in (a.mix, b.mix):
                raise MathError("⊙ next to a matrix product can be read two ways. Put brackets around one of them.")
            return E(f"ws.had({a.code}, {b.code}{'' if n.op == chr(92) + 'odot' else ', ' + repr('div')})", ATOM, "m",
                     f"{a.left(MUL)}{n.op} {b.t(POW)}", MUL, open=b.open, mix="had")
        val = None if a.val is None or b.val is None else a.val * b.val
        if a.ty == b.ty == "s":
            return E(f"{a.c(MUL)}*{b.c(POW)}", MUL, "s", f"{a.left(MUL)}\\cdot {b.right(POW)}", MUL, a.isint and b.isint, val, b.open)
        if n.op == "\\times" and a.ty == b.ty == "m":
            raise MathError("× between vectors would be a cross product, which is not supported. Leave it out for a matrix product.")
        if a.ty == b.ty == "m" and "had" in (a.mix, b.mix):
            raise MathError("⊙ next to a matrix product can be read two ways. Put brackets around one of them.")
        for e, o in ((n.a, b), (n.b, a)):
            if o.ty == "m" and self.twin(e):
                self.say(f"${self.tex(e)}$ is a plain number here, not the vector ${self.tex(e.but(bold=True))}$.")
        return E(f"ws.mul({a.code}, {b.code})", ATOM, "m", f"{a.left(MUL)}{dot(b)}{b.t(POW)}", MUL, open=b.open, mix="mat" if a.ty == b.ty else a.mix or b.mix)

    def g_div(self, n):
        a, b = self.gen(n.a), self.gen(n.b)
        tex = f"\\frac{{{a.tex}}}{{{b.tex}}}"
        if a.isint and b.isint:
            if b.val == 0:
                raise MathError("This divides by zero.")
            return E(f"sp.Rational({a.code}, {b.code})", ATOM, "s", tex, ATOM)
        if a.ty == b.ty == "s":
            return E(f"ws.div({a.whole()}, {b.whole()})" if b.isint or not b.code.startswith("sp.") and re.fullmatch(r"\w+", b.code) and b.val == 0 else f"{a.big() if a.isint else a.c(MUL)}/{b.big() if b.isint else b.c(ATOM)}", MUL if not b.isint else ATOM, "s", tex, ATOM)
        return E(f"ws.div({a.whole()}, {b.whole()})", ATOM, "m" if a.ty == "m" else "s", tex, ATOM)

    def g_pow(self, n):
        a, b = self.gen(n.a), self.gen(n.b)
        tex = f"{a.raised()}^{{{b.tex}}}"
        if a.code == "sp.E" and b.ty == "m":
            return E(f"ws.each(sp.exp, {b.code}, 'e^x')", ATOM, "m", f"\\mathrm{{e}}^{{{b.tex}}}", ATOM)
        exp = b.c(ATOM) if b.ty == "s" else f"ws.scalar({b.code}, 'An exponent')"
        if a.ty == "s":
            return E(f"{a.big()}**{exp}", POW, "s", tex, ATOM, val=None if a.val is None or b.val is None or not 0 <= b.val < 20 or abs(a.val) > 99 else a.val**b.val)
        return E(f"ws.power({a.code}, {b.code})", ATOM, "m", tex, ATOM)

    def g_hpow(self, n):
        a, b = self.gen(n.a), self.gen(n.b)
        return E(f"ws.hpow({a.code}, {b.whole()})", ATOM, "m", f"{a.raised()}^{{\\odot {b.tex}}}", ATOM)

    def g_T(self, n):
        a = self.gen(n.a)
        if a.ty == "s" and not n.sure:
            self.powers.append(getattr(n, "at", None))
            return self.g_pow(N("pow", a=n.a, b=N("sym", base="T", acc=None, style=None, bold=False, sub=None, star="")))
        self.turned.append(getattr(n, "at", None))
        return E(f"ws.T({a.whole()})", ATOM, a.ty, f"{a.raised()}^{{\\top}}", ATOM)

    def number(self, e, what):
        return e.whole() if e.ty == "s" else f"ws.scalar({e.code}, {what!r})"

    def g_fact(self, n):
        a = self.gen(n.a)
        return E(f"sp.factorial({self.number(a, 'A factorial')})", ATOM, "s", f"{a.raised()}!", ATOM)

    def g_sqrt(self, n):
        a = self.gen(n.a)
        if a.ty == "m" and n.n is None:
            return E(f"ws.each(sp.sqrt, {a.code}, '√')", ATOM, "m", f"\\sqrt{{{a.tex}}}", ATOM)
        code = self.number(a, "A square root")
        if n.n is None:
            return E(f"sp.sqrt(ws.may_square({code}))" if getattr(n, "square", False) else f"sp.sqrt({code})", ATOM, "s", f"\\sqrt{{{a.tex}}}", ATOM)
        r = self.gen(n.n)
        return E(f"ws.root({code}, {self.number(r, 'A root')})", ATOM, "s", f"\\sqrt[{r.tex}]{{{a.tex}}}", ATOM)

    def g_at(self, n):
        """F|_{x=3} is subs(F, x=3). [F]_0^1 is the difference of two such values."""
        body = n.a.a if n.a.k == "paren" else n.a
        names = list(n.names)
        if None in names:
            seen = {}
            self.names_in(body, seen)
            if len(names) > 1 or len(seen) != 1:
                pos, braced = n.open_
                raise MathError("Say which name gets this value, as in " + ("[F]_{x=0}^{1}." if n.up else "F|_{x=3}."),
                                [{"label": f"${self.tex(m)}$", "cut": (pos, pos), "put": f"{self.tex(m)}="} for m in seen.values()] if braced and len(names) == 1 else [])
            names = [*seen.values()]
        for m in names:
            if (d := self.get(self.key(m))) and d.kind == "value" and not m.bold:
                raise MathError(f"${self.tex(m)}$ has a value from a line above, so nothing is left to evaluate. Use another letter, or free this one first with ${self.tex(m)}\\in\\mathbb{{R}}$.")
        F = self.gen(body)
        left, right = ("\\left[", "\\right]") if n.square else ("\\left.", "\\right|")
        if n.up is None:
            r = self.gen(N("call", f="subs", args=[body, *[N("eq", sides=[m, v], rel="=") for m, v in zip(names, n.low)]], base=None))
            if self.slopes(body):
                r = E("ws.slope_at" + r.code[len("ws.subs"):], r.prec, r.ty, r.tex, ATOM)
            where = ",".join(f"{self.tex(m)}={self.gen(v).tex}" for m, v in zip(names, n.low))
            return E(r.code, r.prec, r.ty, f"\\left.{F.tex}\\right|_{{{where}}}", ATOM)
        a, b = self.limits(n.low[0], n.up)
        x = self.g_sym(names[0])
        t = self.tex(names[0])
        return E(f"ws.fromto({self.number(F, 'an evaluation')}, {x.code}, {a.code}, {b.code})", ATOM, "s",
                 f"{left}{F.tex}{right}_{{{t}={a.tex}}}^{{{t + '=' if n.upname or n.names[0] is None else ''}{b.tex}}}", ATOM)

    def slopes(self, n):
        """Is there a derivative in n?"""
        if isinstance(n, (list, tuple)):
            return any(map(self.slopes, n))
        return isinstance(n, N) and (n.k in ("deriv", "grad") or any(self.slopes(v) for a, v in n.__dict__.items() if a not in ("k", "src", "sub")))

    def names_in(self, n, seen):
        """The names in n that have no value."""
        if isinstance(n, (list, tuple)):
            for x in n:
                self.names_in(x, seen)
        elif isinstance(n, N):
            if n.k == "sym":
                d = self.get(self.key(n))
                if n.base not in ("e", "\\pi") and (d is None or getattr(d, "assume", None)):
                    seen.setdefault(self.key(n), n)
            else:
                self.names_in(list(n.__dict__.values()), seen)

    def g_abs(self, n):
        inner = n.a.a if n.a.k == "paren" else n.a
        if inner.k == "abs" and self.gen(inner.a).ty == "m":      # ||Xw - y||
            return self.g_norm(inner.but(kind=None))
        a = self.gen(n.a)
        if a.ty == "m" and inner.k in ("sym", "pow") and (inner if inner.k == "sym" else inner.a).k == "sym" and (inner if inner.k == "sym" else inner.a).base.lstrip("\\")[:1].isupper():
            self.say(f"$|{a.tex}|$ is read as a determinant.")          # ln|𝚺|
            return E(f"ws.det({a.code})", ATOM, "s", f"\\left|{a.tex}\\right|", ATOM)
        if a.ty == "m" and inner.k not in ("mul", "add", "neg"):
            raise MathError("An absolute value needs a number, not a vector. For the length of a vector, type norm or two bars on each side.")
        if a.ty == "m":                             # |xᵀy|, if this is a number
            return E(f"ws.bars({a.whole()})", ATOM, "s", f"\\left|{a.tex}\\right|", ATOM)
        return E(f"{'ws.modulus' if re.search(r'sqrt|ln|log|frac|\^', a.tex) and r'\mathrm{i}' not in a.tex else 'sp.Abs'}({self.number(a, 'An absolute value')})", ATOM, "s", f"\\left|{a.tex}\\right|", ATOM)

    def g_norm(self, n):
        a = self.gen(n.a)
        return E(f"ws.norm({a.whole()}{', ' + repr(n.kind) if n.kind else ''})", ATOM, "s",
                 f"\\left\\lVert {a.tex}\\right\\rVert" + (f"_{{{n.kind}}}" if n.kind else ""), ATOM)

    def g_matrix(self, n):
        rows = [[self.gen(c) for c in r] for r in n.rows]
        return E("ws.mat([" + ", ".join("[" + ", ".join(c.code for c in r) + "]" for r in rows) + "])", ATOM, "m",
                 "\\begin{bmatrix}" + "\\\\".join("&".join(c.tex for c in r) for r in rows) + "\\end{bmatrix}", ATOM)

    def g_ref(self, n):
        d = self.env.labels.get(n.id)
        if not d:
            raise MathError("This refers to a line that is gone, is below this one, or has no result.")
        if d.ty == "plot":
            raise MathError("That line is a plot, so it has no value to use here.")
        return E(self.val(d), ATOM, d.ty, d.tex, ATOM)

    # ---- things with a variable of their own
    def variable(self, n, what):
        if n.bold:
            raise MathError(f"The variable of {what} must be a number, not a vector.")
        if n.sub is not None:
            n, idx = self.subst(n)
            if idx:
                raise MathError(f"The variable of {what} must be a plain name.")
        self.env.nodes.setdefault(self.key(n), n)
        return self.key(n), self.local(n), self.tex(n)

    def limits(self, *xs):
        out = [self.gen(x) for x in xs]
        return [E(self.number(e, "A limit"), ATOM, "s", e.tex, e.tp, val=e.val) for e in out]

    def g_int(self, n):
        lim = self.limits(*[x for x in (n.lo, n.hi) if x is not None])
        k, py, v = self.variable(n.v, "an integral")
        x = None
        if not lim:
            x = self.g_sym(n.v)
            if self.get(k) and self.get(k).kind == "value":
                raise MathError(f"${v}$ already has a value, so an integral in ${v}$ needs limits.")
        with self.binding((k, ("var", py, n.lo, n.hi) if lim else ("var", py))):
            a = self.gen(n.a)
        if lim:
            return E(f"ws.integral(lambda {py}: {a.whole()}, {v!r}, {lim[0].code}, {lim[1].code})", ATOM, a.ty,
                     f"\\int_{{{lim[0].tex}}}^{{{lim[1].tex}}}{a.t(MUL)}\\,\\mathrm{{d}}{v}", MUL)
        return E(f"ws.antiderivative(lambda {py}: {a.whole()}, {x.code})", ATOM, a.ty, f"\\int {a.t(MUL)}\\,\\mathrm{{d}}{v}", MUL)

    def whole_limits(self, n):
        """A name that appears only as the limit of a sum is taken to be a whole number."""
        if isinstance(n, N):
            if n.k == "sym" and not n.bold:
                m, idx = self.subst(n)
                k = self.key(m)
                if not idx and k not in self.scope and self.get(k) is None and self.ver(k) == 0 and m.base not in ("e", "\\pi"):
                    self.env.nodes[k] = m
                    self.whole_number(m, WHOLE if k in self.below else WHOLE0)
            elif n.k in ("add", "mul", "paren", "neg"):
                for c in (getattr(n, "a", None), getattr(n, "b", None)):
                    self.whole_limits(c)

    def indexed(self, n, letter):
        """Does a subscript inside n contain this letter?"""
        if isinstance(n, N):
            if n.k == "sym" and n.sub is not None and any(self.plain(t) == letter for t in n.sub if is_letter(t)):
                return True
            up = re.fullmatch(r"\((\\?[a-zA-Z]+)\)", n.star) if n.k == "sym" else None
            if up and self.plain(Tok(up[1], 0, 0)) == letter and self.labeled_values(n):
                return True
            d = self.env.defs.get(self.key(n.f)) if n.k == "juxt" and isinstance(n.f, N) and n.f.k == "sym" else None
            if d and d.kind == "func" and any(self.key(p) in getattr(d, "counters", ()) and self.contains(a, letter) for p, a in zip(d.params, n.args)):
                return True
            return any(self.indexed(v, letter) for a, v in n.__dict__.items() if a not in ("k", "src", "sub"))
        return any(self.indexed(v, letter) for v in n) if isinstance(n, (list, tuple)) else False

    def labeled_values(self, n):
        """Does one of the x^{(1)}, x^{(2)}, ... have a value of its own?"""
        return any(d.kind == "value" and self.key(q.but(star="(1)")) == self.key(n.but(star="(1)")) and re.fullmatch(r"\(\d+\)", q.star) for k, d in self.env.defs.items() for q in [self.env.nodes.get(k)] if q is not None and isinstance(q, N) and q.k == "sym")

    def g_sum(self, n):
        self.whole_limits(n.lo)
        self.whole_limits(n.hi)
        lo, hi = self.limits(n.lo, n.hi)
        k, py, v = self.variable(n.v, "a sum")
        a = self.shown(n.a, k, py)
        last = n.a
        while last.k == "mul":
            last = last.b
        body = f"\\left({a.tex}\\right)" if n.a.k == "mul" and not self.contains(last, k) else a.t(MUL)
        tex = f"\\{n.op}_{{{v}={lo.tex}}}^{{{hi.tex}}}{body}"
        if self.indexed(n.a, k):
            if lo.val is not None and hi.val is not None:
                if hi.val - lo.val > 200:
                    raise MathError("I can write out sums with subscripts up to 200 terms.")
                terms = []
                for j in range(lo.val, hi.val + 1):
                    with self.binding((k, ("int", j))):
                        terms.append(self.gen(n.a))
                if not terms:
                    return E("0" if n.op == "sum" else "1", ATOM, "s", tex, MUL, True, open=True)
                ty = "m" if any(t.ty == "m" for t in terms) else "s"
                if ty == "s":
                    code = (" + " if n.op == "sum" else "*").join(t.c(MUL if n.op == "sum" else POW) for t in terms)
                    return E(f"sp.sympify({code})" if all(t.isint for t in terms) else code, (ADD if n.op == "sum" else MUL) if not all(t.isint for t in terms) else ATOM, ty, tex, MUL, open=True)
                code = terms[0].whole()
                for t in terms[1:]:
                    code = f"ws.{'add' if n.op == 'sum' else 'mul'}({code}, {t.whole()})"
                return E(code, ATOM, ty, tex, MUL, open=True)
        outer, self.vectors_in = self.vectors_in, frozenset()
        zero, self.from_zero = self.from_zero, self.from_zero or lo.val is not None and lo.val < 1
        with self.binding((k, ("idx", py))):
            a = self.gen(n.a)
        self.from_zero = zero
        over = any(re.search(rf"\b{re.escape(py)}\b", c) for c in self.vectors_in)
        self.vectors_in |= outer
        if over:
            if n.op != "sum":
                raise MathError("A product over vectors is not supported.")
            return E(f"ws.vector_sum(lambda {py}: {a.whole()}, {v!r}, {lo.code}, {hi.code})", ATOM, a.ty, tex, MUL, open=True)
        return E(f"ws.total(lambda {py}: {a.whole()}, {v!r}, {lo.code}, {hi.code}{'' if n.op == 'sum' else ', ' + repr('prod')})", ATOM, a.ty, tex, MUL, open=True)

    def shown(self, body, k, py):
        """The reading of a sum's body or a rule, without side effects on this line."""
        g = Reader(self.env, self.cell, self.labels, self.src)
        g.bare = self.bare
        with g.binding(*[(q, ("var", "")) for q in [*self.scope, k]]):
            return g.gen(body)

    def occurs(self, n, k):
        """Is a name like the one with key k used in n as a number, with any subscript?"""
        if isinstance(n, N):
            return n.k == "sym" and self.key(self.base(n)) == k or any(self.occurs(v, k) for a, v in n.__dict__.items() if a not in ("k", "src", "sub") and not (n.k == "juxt" and a == "f"))
        return any(self.occurs(v, k) for v in n) if isinstance(n, (list, tuple)) else False

    def contains(self, n, k):
        if isinstance(n, N):
            return n.k == "sym" and (self.key(n) == k or self.indexed(n, k)) or any(self.contains(v, k) for a, v in n.__dict__.items() if a not in ("k", "src", "sub"))
        return any(self.contains(v, k) for v in n) if isinstance(n, (list, tuple)) else False

    def labeled(self, n, t):
        """Does n use a name such as μ_B, with the letter t as its subscript, that was given a value of its own?"""
        if isinstance(n, N):
            d = self.env.defs.get(self.key(n)) if n.k == "sym" and n.sub is not None and any(q.v == t.v and q.v != "word" for q in n.sub) else None
            return bool(d and d.kind == "value" and not (n.bold and getattr(self.env.families.get(self.key(n.but(sub=None))), "size", None) is not None)) or any(self.labeled(v, t) for a, v in n.__dict__.items() if a not in ("k", "src", "sub"))
        return any(self.labeled(v, t) for v in n) if isinstance(n, (list, tuple)) else False

    def g_lim(self, n):
        to, = self.limits(n.to)
        k, py, v = self.variable(n.v, "a limit")
        with self.binding((k, ("var", py, n.to, n.to))):
            a = self.gen(n.a)
        side = "" if n.side == "+-" else f"^{{{n.side}}}"
        return E(f"ws.limit(lambda {py}: {a.whole()}, {v!r}, {to.code}{', ' + repr(n.side) if side else ''})", ATOM, "s", f"\\lim_{{{v}\\to {to.tex}{side}}}{a.t(MUL)}", MUL, open=True)

    # ---- derivatives
    def pointed(self, n, vs):
        """∇_w J(ŵ) and d/dx f(3), where J(w) and f(x) are functions defined above: the derivative is taken first, and its value at the argument second.
        Returns the call with its own variable, and the arguments."""
        f = n
        while f.k == "paren":
            f = f.a
        if f.k != "juxt" or f.primes or f.post.k != "hole" or self.key(f.f) in self.scope:
            return None
        d, ks, x = self.get(self.key(f.f)), [self.key(v) for v in vs], self.tex(f.f)
        if not d or d.kind not in ("func", "unknown") or len(f.args) != d.n or any(self.contains(a, k) for a in f.args for k in ks) or getattr(d, "counters", ()):
            return None
        own = {self.key(p): i for i, p in enumerate(d.params)} if d.kind == "func" else {}
        saved, self.free, self.uses, self.touched = (self.free, self.uses, self.touched), {}, {}, set()
        try:
            args = [self.gen(a) for a in f.args]
            seen = set(self.free) | set(self.uses) | self.touched
        finally:
            self.free, self.uses, self.touched = saved
        shown = f"{x}\\left({', '.join(a.tex for a in args)}\\right)"
        if any(k not in own for k in ks):
            if not seen:
                raise MathError(f"${shown}$ does not contain ${self.tex(vs[0])}$, so this derivative would be 0." + (f" For the derivative at this point, write ${x}'\\left({args[0].tex}\\right)$." if d.n == 1 and args[0].ty == "s" else ""))
            return None
        if any(k in seen for k in ks):
            v = self.tex(vs[0])
            raise MathError(f"This can mean the derivative of ${x}$ at this point, or the change of ${shown}$ when ${v}$ changes. For the first, write ${x}\\left({', '.join(map(self.tex, d.params))}\\right)$ and then $|_{{{v}={args[own[ks[0]]].tex}}}$. For the second, write out the argument.")
        return f.but(args=[p if self.key(p) in ks else a for p, a in zip(d.params, f.args)]), {k: f.args[own[k]] for k in ks}

    def mentions(self, k):
        return [k in x for x in (self.free, self.uses, self.touched)]

    def forget(self, k, had):
        """The variable of a derivative at a point is not part of the result: θ₁ := θ₀ - η dJ/dθ(θ₀) does not depend on θ."""
        for x, was in zip((self.free, self.uses), had):
            if not was:
                x.pop(k, None)
        if not had[2]:
            self.touched.discard(k)

    def applied(self, n, vs):
        """df/dx, where f(x) := ..., is the derivative of f(x)."""
        f = n
        while f.k == "paren":
            f = f.a
        d = self.get(self.key(f)) if f.k == "sym" and self.key(f) not in self.scope else None
        if not d or d.kind not in ("func", "unknown"):
            return n
        x = self.tex(f)
        if d.kind == "func":
            own = [self.key(p) for p in d.params]
            if any(self.key(v) not in own and self.key(v) not in d.free for v in vs):
                raise MathError(f"${x}$ is a function of ${', '.join(map(self.tex, d.params))}$" + (f". Write its argument, as in ${x}\\left({self.tex(vs[0])}\\right)$." if d.n == 1 else "."))
            args = list(d.params)
            for p in args:                          # y := x after f(x, y) := x²y
                v = self.get(self.key(p))
                if v and v.kind == "value" and p not in vs and any(self.key(q) in v.free for q in vs):
                    q = self.tex(next(q for q in vs if self.key(q) in v.free))
                    raise MathError(f"${self.tex(p)}$ now stands for something that contains ${q}$, so this can mean two things. Write the arguments of ${x}$, as in ${x}\\left({', '.join(map(self.tex, d.params))}\\right)$.")
        elif d.n == 1 and len(vs) == 1:
            args = list(vs)
        else:
            return n
        return N("juxt", f=f, args=args, primes=0, post=N("hole"))

    def body_of(self, n, vs):
        """Generate n and report whether it involves each of the variables vs."""
        n = self.applied(n, vs)
        saved, self.free, self.uses, self.touched = (self.free, self.uses, self.touched), {}, {}, set()
        try:
            e = self.gen(n)
            free, seen = self.free, set(self.free) | set(self.uses) | self.touched
        finally:
            self.free, self.uses, self.touched = {**saved[0], **self.free}, {**saved[1], **self.uses}, saved[2] | self.touched
        for v in vs:
            m, idx = self.subst(v)
            k, fam = self.key(m), self.kin(m) if m.bold else "#" + self.key(self.base(m))
            v2 = m.but(bold=True)
            if not m.bold and m.sub is None and self.key(v2) in seen and k not in seen:
                raise MathError(f"This does not contain ${self.tex(m)}$, only the vector ${self.tex(v2)}$.", [{"label": f"Use ${self.tex(v2)}$", "replace": self.src.replace(f"\\nabla_{{{self.tex(m)}}}", f"\\nabla_{{{self.tex(v2)}}}").replace(f"\\nabla_{self.tex(m)}", f"\\nabla_{{{self.tex(v2)}}}")}] if "\\nabla" in self.src else [])
            if k in seen or fam in seen:
                continue
            p = self.parent(m)
            if p and (p[0] in seen or p[0] in free):
                continue
            d = self.get(k)
            if d and d.kind == "value" and not getattr(d, "declared", False):      # z := Wx, and the body is written with W and x
                same = [q for q in d.free if q in free and q[:1] not in "#@"]
                if same:
                    raise MathError(f"This is written with ${self.tex(self.env.nodes[same[0]])}$, and so is ${self.tex(m)}$, so I cannot tell how it changes with ${self.tex(m)}$. Write it with ${self.tex(m)}$ first.")
            loose = [q for q in free if q[:1] not in "#@" and self.ver(q) == 0]
            if loose:
                x, a = self.tex(m), self.tex(self.env.nodes[loose[0]])
                src = "\\mathbb{R}\\to\\mathbb{R}"
                pos = [t for t in (self.toks or lex(self.src)) if t.v == self.env.nodes[loose[0]].base]
                fix = [{"label": f"${a}$ does not depend on ${x}$", "insertBefore": f"{a}\\in\\mathbb{{R}}"}]
                if not m.bold and len(pos) == 1 and self.env.nodes[loose[0]].sub is None:
                    fix.append({"label": f"${a}$ is an unknown function of ${x}$", "insertBefore": f"{a}:{src}", "replace": f"{self.src[:pos[0].end]}\\left({x}\\right){self.src[pos[0].end:]}"})
                raise MathError(f"${a}$ has no formula containing ${x}$ above this line, so this derivative would be 0. If ${a}$ does depend on ${x}$, define it first with ${a}:=\\ldots$.", fix)
        return e

    def score(self, a, vs):
        """Is this ∂ℓ/∂μ, where ℓ(μ) := ... contains a random X? X stays fixed when the argument μ of ℓ changes."""
        while a.k == "paren":
            a = a.a
        f = a if a.k == "sym" else a.f if a.k == "juxt" and a.post.k == "hole" and not a.primes else None
        d = self.get(self.key(f)) if f is not None and f.k == "sym" else None
        return bool(d and d.kind == "func" and all(self.key(v) in [self.key(p) for p in d.params] for v in vs)) and self.has_random(d.node)

    def g_deriv(self, n):
        if any(v.bold for v in n.vs):
            if (e := self.gen(n.a)).ty == "m" and n.a.k == "sym":
                raise MathError(f"The derivative of a vector with respect to a vector is a matrix with two layout conventions, so it is not supported. The gradient of a number is: with a fixed vector $\\mathbf{{v}}$, take $\\nabla_{{{self.tex(n.vs[0])}}}\\left(\\mathbf{{v}}^{{\\top}}{e.tex}\\right)$.")
            raise MathError(f"A fraction with a vector on the bottom has two layout conventions. Use the gradient sign instead, as in $\\nabla_{{{self.tex(n.vs[0])}}}$.")
        for v in n.vs:
            if row := self.row(v):
                raise MathError(f"${self.tex(v)}$ is an entry of the vector ${self.tex(row[0])}$ here. Use the gradient $\\nabla_{{{self.tex(row[0])}}}$ instead.")
        sq = {self.key(n.vs[i]) for i in getattr(n, "squares", ())}      # ∂L/∂σ²
        if mixed := [v for i, v in enumerate(n.vs) if self.key(v) in sq and i not in n.squares]:
            raise MathError(f"Differentiate with respect to ${self.tex(mixed[0])}$ or ${self.tex(mixed[0])}^{{2}}$, not both at once.")
        order, had = {}, {self.key(v): self.mentions(self.key(v)) for v in n.vs}
        for v in n.vs:
            m, idx = self.subst(v)
            order.setdefault(self.key(m) + ("|" + ",".join(i.code for i in idx) if idx else ""), [m, 0])[1] += 1
        plain, now, names = True, [], []
        for k, (v, c) in order.items():
            d = self.get(k)
            f = self.family(v)
            if k in self.scope or d and d.kind == "value" or f:
                plain = False
                if self.scope.get(k, ("",))[0] in ("int", "idx"):
                    raise MathError(f"${self.tex(v)}$ takes whole numbers here, so I cannot differentiate with respect to it.")
            now.append(self.g_sym(v))
            names.append(self.tex(v))
        d = "\\partial" if len(order) > 1 or len(self.free) > 1 else "\\mathrm{d}"
        total = len(n.vs)
        bot = " ".join((f"{d} {x}^{{2}}" if c == 1 else f"{d} \\left({x}^{{2}}\\right)^{{{c}}}") if k in sq else f"{d} {x}" + (f"^{{{c}}}" if c > 1 else "") for x, (k, (_, c)) in zip(names, order.items()))
        top = d + (f"^{{{total}}}" if total > 1 else "")
        vs = [v for v, _ in order.values()]
        at = self.pointed(n.a, vs) if set(order) == {self.key(v) for v in vs} else None
        if at:
            n, now, plain = n.but(a=at[0]), [self.gen(at[1][self.key(v)]) for v in vs], False
        inside = [e[1] for e in self.scope.values() if e[0] == "var"]
        if inside and all(v.sub is None for v in vs):
            plain = False                           # inside g(x), the argument may contain the variable of this derivative
        plain = plain and not sq and not self.score(n.a, vs)
        if plain:
            a = self.body_of(n.a, vs)
            code = f"ws.diff({a.whole()}, {', '.join(e.code if c == 1 else f'({e.code}, {c})' for e, (_, c) in zip(now, order.values()))}{f", given=[{', '.join(inside)}]" if inside else ''})"
        else:
            entries, taken = [], []
            for k, (v, c) in order.items():
                py = self.local(v)
                while py in taken:
                    py += "_"
                taken.append(py)
                entries.append((k, ("var", py)))
            seen = self.through, self.steps_of
            self.through, self.steps_of = set(), set()
            with self.binding(*entries):
                a = self.body_of(n.a, vs)
            for v in vs:                            # L := Σ z_k² and then z_k := w x_k: ∂L/∂z_1 is about the formula of L before that
                if v.sub is not None and self.key(v.but(sub=None)) in (self.through if self.numbers(v) else self.through | self.steps_of):
                    raise MathError(f"${self.tex(v)}$ has a formula above, so I cannot take this derivative of a sum here. Take it above the line with that formula, as in ${'D_k' if v.base != 'D' else 'C_k'}:=\\ldots$, and use the result below.")
            self.through, self.steps_of = self.through | seen[0], self.steps_of | seen[1]
            code = f"ws.deriv(lambda {', '.join(taken)}: {a.whole()}, {', '.join(f'({e.whole()}, {c}, {x!r}' + (', True)' if k in sq else ')') for e, x, (k, (_, c)) in zip(now, names, order.items()))})"
        body = f"\\left({a.tex}\\right)" if n.a.k == "paren" else a.t(ATOM)
        tex = f"\\frac{{{top} {body}}}{{{bot}}}" if n.lone else f"\\frac{{{top}}}{{{bot}}}{body}"
        if at:
            for k in had:
                self.forget(k, had[k])
            return E(code, ATOM, a.ty, f"\\left.{tex}\\right|_{{{','.join(f'{x}={e.tex}' for x, e in zip(names, now))}}}", ATOM)
        return E(code, ATOM, a.ty, tex, MUL)

    def g_grad(self, n):
        here = None
        if n.v is None:                             # ∇J(w), where J(w) is defined above, is with respect to w
            f = n.a
            while f.k == "paren":
                f = f.a
            d = self.get(self.key(f.f)) if f.k == "juxt" else None
            if not d or d.kind != "func" or d.n != 1:
                raise MathError("Say what the gradient is with respect to, as in ∇ with a bold w below it.")
            if getattr(d, "squares", ()):
                raise MathError(f"Write this derivative as a fraction, with $\\partial {self.tex(d.params[0])}^2$ at the bottom.")
            n = n.but(v=d.params[0])
            if f.post.k == "hole" and not (f.args[0].k == "sym" and self.key(f.args[0]) == self.key(n.v)):       # ∇J(2w) is the gradient of J at 2w
                here = f.but(args=[n.v]), {self.key(n.v): f.args[0]}
        v, x = n.v, self.tex(n.v)
        k = self.key(v)
        if n.a.k == "num":                          # (∇1)/2 ‖Xw - y‖², where the ∇ has slipped into the fraction
            raise MathError(f"Here ∇ applies only to the number ${n.a.v}$, so the result would be 0. Put everything that ∇ applies to in brackets after it.")
        had = self.mentions(k)
        now = self.g_sym(v)
        d = self.get(k)
        hess = n.order == 2
        at = here or self.pointed(n.a, [v])
        if not at and n.a.k == "juxt" and len(n.a.args) == 1 and n.a.post.k == "hole" and (g := self.get(self.key(n.a.f))) and g.kind == "func" and self.contains(n.a.args[0], k) and not (n.a.args[0].k == "sym" and self.key(n.a.args[0]) == k):
            y = self.gen(n.a.args[0]).tex
            self.say(f"This is the gradient of ${self.tex(n.a.f)}\\left({y}\\right)$ as a function of ${x}$. For the gradient of ${self.tex(n.a.f)}$ at ${y}$, leave out the subscript of ∇.")
        if at:
            own, now, py = now, self.gen(at[1][k]), self.local(v)
            if now.ty != "s" and d and d.kind == "value":
                now.code = f"ws.fit({own.code}, {now.code})[1]"       # the 0 in ∇J(0) has the size of w
            with self.binding((k, ("var", py))):
                a = self.body_of(at[0], [v])
            self.forget(k, had)
            return E(f"ws.grad_at(lambda {py}: {a.whole()}, {now.code}, {x!r}, {self.entries(v)!r}{', ws.hess' if hess else ''})", ATOM, "m",
                     f"\\left.\\nabla_{{{x}}}{'^{2}' if hess else ''}{a.t(ATOM)}\\right|_{{{x}={now.tex}}}", ATOM)
        tex = lambda a: f"\\nabla_{{{x}}}{'^{2}' if hess else ''}" + (f"\\left({a.tex}\\right)" if n.a.k == "paren" else a.t(ATOM))
        if not any(e[0] == "var" for e in self.scope.values()) and k not in self.scope and (not d or d.kind == "name" or getattr(d, "declared", False) and self.val(d) == d.py):
            a = self.body_of(n.a, [v])
            return E(f"ws.{'hess' if hess else 'grad'}({a.whole()}, {now.code})", ATOM, "m", tex(a), MUL)
        py = self.local(v)
        with self.binding((k, ("var", py))):
            a = self.body_of(n.a, [v])
        return E(f"ws.grad_at(lambda {py}: {a.whole()}, {now.code}, {x!r}, {self.entries(v)!r}{', ws.hess' if hess else ''})", ATOM, "m", tex(a), MUL)

    # ---- calls
    def g_juxt(self, n):
        """f(x) or β(1−x): a call or a product, decided by what the name is, never guessed."""
        f, idx = self.subst(n.f)
        k, x = self.key(f), self.tex(f)
        d = None if k in self.scope or idx else self.get(k)
        if d and d.kind in ("func", "unknown"):
            for p, a in zip(d.params if d.kind == "func" else (), n.args):
                if p.bold:
                    self.lost_bold(a, f"${x}$ takes a vector. ")
                if self.key(p) in getattr(d, "counters", ()) and a.k == "sym" and not a.bold and self.key(a) not in self.scope and self.get(self.key(a)) is None:
                    self.env.nodes[self.key(a)] = a
                    self.whole_number(a, WHOLE)
            return self.posted(n.post, self.call(d, x, [self.gen(a) for a in n.args], n.primes))
        if not d and f.base == r"\Phi" and self.standard(f, k) and k not in self.bare and not n.primes and len(n.args) == 1:
            a = self.gen(n.args[0])
            if a.ty == "m":
                return self.posted(n.post, E(f"ws.each(ws.Phi, {a.code}, {x!r})", ATOM, "m", f"{x}\\left({a.tex}\\right)", ATOM))
            return self.posted(n.post, E(f"ws.Phi({self.number(a, 'The normal distribution function')})", ATOM, "s", f"{x}\\left({a.tex}\\right)", ATOM))
        if not d and f.base == r"\Phi" and self.standard(f, k) and k not in self.bare and n.primes and len(n.args) == 1:
            a = self.gen(n.args[0])
            return self.posted(n.post, E(f"ws.primed(ws.Phi, {a.code}, {n.primes}, {x!r})", ATOM, a.ty, f"{x}{chr(39) * n.primes}\\left({a.tex}\\right)", ATOM))
        if not d and f.base in (r"\Gamma", "B") and f.sub is None and not f.bold and not f.acc and not n.primes and len(n.args) == (1 if f.base != "B" else 2) and (f.style == "word" or f.base != "B") and k not in self.scope and k not in self.bare:
            es = [self.gen(a) for a in n.args]
            a = ", ".join(self.number(e, "The gamma function" if f.base != "B" else "The beta function") for e in es)
            return self.posted(n.post, E(f"ws.{'gamma' if f.base != 'B' else 'beta'}({a})", ATOM, "s", f"{x}\\left({', '.join(e.tex for e in es)}\\right)", ATOM))
        if getattr(n, "must", None):
            raise MathError(f"I cannot tell where the argument of {n.must} ends. Put it in brackets.")
        known = k in self.scope or idx or d or k in self.bare or self.family(f) or self.parent(f) or k in self.env.nodes or f.bold or f.base in ("e", "\\pi") and not f.sub
        if n.primes or len(n.args) != 1:
            raise MathError(f"${x}$ is not a function yet.", [self.asfunc(x, len(n.args))])
        letters = [t for t in f.sub or [] if is_letter(t)]
        inner = n.args[0].k in ("add", "neg") and not f.acc and not f.style and (f.base in FACTORS if f.sub is None else f.base in FACTORS or len(f.base) == 1 and f.base not in "fghFGHPE" and f.sub[0].v != "word")
        if not known and (inner or self.occurs(n.args[0], self.key(self.base(f))) or len(letters) > 1 and f.sub[0].v != "word" and n.args[0].k in ("add", "neg")):
            if not self.occurs(n.args[0], self.key(self.base(f))):
                self.say(f"${x}$ is read as a number times the bracket, not as a function.")
            return self.gen(N("mul", op="\\cdot", a=n.f, b=self.replug(n.post, N("paren", a=n.args[0]))))      # x(x − 1), and X_ik(y_i − p_i). The reading shows the dot
        if not known:
            more = [{"label": "It is an expected value", "replace": re.sub(r"(?<![a-zA-Z\\])E(\\left)?\(", lambda m: "E" + (m[1] or "") + "[", self.src, count=1).replace("\\right)", "\\right]", 1)}] if x == "E" and self.src.count("(") == 1 else []
            raise MathError(f"Is ${x}$ a function here, or a number times the bracket?", [
                {"label": f"${x}$ is a number", "insertBefore": f"{x}\\in\\mathbb{{R}}"}, self.asfunc(x, 1)] + more)
        return self.gen(N("mul", op="", a=n.f, b=self.replug(n.post, N("paren", a=n.args[0]))))

    def call(self, d, x, args, primes=0):
        if len(args) != d.n:
            raise MathError(f"${x}$ takes {d.n} argument{'s' * (d.n != 1)}, not {len(args)}.")
        self.uses[d.key] = d.ver
        if d.kind == "unknown":
            f = d.py
            self.syms[f] = f"{f} = sp.Function({x!r}, real=True)"
        else:
            params = [self.key(p) for p in d.params]
            for i, (a, p) in enumerate(zip(args, d.params)):       # f(𝟎): the zero vector is as long as the 𝐮 in f(𝐮)
                if p.bold and a.code in ("ws.Flex(0)", "ws.Flex(1)", "ws.Ones()") and self.key(p) not in self.scope:
                    try:
                        like = self.gen(p)
                    except MathError:
                        continue
                    args = [*args[:i], E(f"ws.sized({a.code}, {like.code})", ATOM, "m", a.tex, ATOM), *args[i + 1:]]
            counters = getattr(d, "counters", ())
            as_number = {k: a.val for k, a in zip(params, args) if k in counters and a.val is not None}
            if not as_number and self.current(d.uses) and not any(k in d.uses for k in self.scope):
                self.need(d)
                self.uses.update(d.uses)
                self.free.update(d.free)
                f = d.py
            else:                                   # something in the formula has changed since, so write it out again
                if len(self.stack) > 60:
                    raise MathError("These functions refer to each other in a circle.")
                self.stack.append(d)
                names = []
                for p in d.params:
                    py = self.local(p)
                    while py in names:
                        py += "_"
                    names.append(py)
                try:
                    with self.binding(*[(k, ("int", as_number[k]) if k in as_number else ("idx" if k in counters else "var", py)) for k, py in zip(params, names)]):
                        f = f"(lambda {', '.join(names)}: {self.gen(d.node).whole()})"
                finally:
                    self.stack.pop()
        squared = lambda t: t[6:-1] if t.startswith("\\sqrt{") and closing_brace(t, 5) == len(t) - 1 else t + "^{2}"
        tex = f"{x}{chr(39) * primes}\\left({', '.join(squared(a.tex) if i in getattr(d, 'squares', ()) else a.tex for i, a in enumerate(args))}\\right)"
        if d.kind == "func":
            self.later(d)
        many = [a.ty == "m" and not (d.kind == "func" and p.bold) for a, p in zip(args, d.params if d.kind == "func" else args)]
        if primes:
            if d.n != 1:
                raise MathError("A prime works only on a function of one variable.")
            if getattr(d, "counters", ()):
                raise MathError(f"${self.tex(d.params[0])}$ is also a subscript in the formula of ${x}$, so it is read as a counter, and there is no derivative. For a name with a label, use another letter in its subscript, or a word.")
            u = "u" if d.kind == "unknown" else self.tex(d.params[0])
            f = f"(lambda t_: ws.deriv({f}, (t_, {primes}, {u!r})))"
        if any(many):
            if d.n != 1:
                raise MathError(f"${x}$ takes numbers, and one of these arguments is a vector.")
            return E(f"ws.each({f}, {args[0].code}, {x!r})", ATOM, "m", tex, ATOM)
        return E(f"{f}({', '.join(a.whole() for a in args)})", ATOM, d.ty, tex, ATOM)

    def asfunc(self, x, n):
        src = "\\mathbb{R}" + (f"^{{{n}}}" if n > 1 else "")
        return {"label": f"${x}$ is an unknown function", "insertBefore": f"{x}:{src}\\to\\mathbb{{R}}"}

    def replug(self, post, x):
        if post.k == "hole":
            return x
        return post.but(a=self.replug(post.a, x))

    def posted(self, post, e):
        return e if post.k == "hole" else self.gen(self.replug(post, N("done", e=e)))

    def g_done(self, n):
        return n.e

    def g_plot(self, n):
        lim = self.limits(n.lo, n.hi)
        k, py, v = self.variable(n.v, "a plot")
        with self.binding((k, ("var", py))):
            es = [self.gen(a) for a in n.fs]
        for e in es:
            self.number(e, "A plot")
        fs = ", ".join(f"lambda {py}: {e.whole()}" for e in es)
        return E(f"ws.Plot([{fs}], {v!r}, {lim[0].code}, {lim[1].code}, {[e.tex for e in es]!r})", ATOM, "plot", f"\\operatorname{{plot}}\\left({', '.join(e.tex for e in es)},\\,{v}\\in[{lim[0].tex},{lim[1].tex}]\\right)", ATOM)

    def g_entry(self, n):
        a = self.gen(n.a)
        if a.ty != "m":
            raise MathError(f"${a.tex}$ is a number, so it has no entries.")
        parts = split(n.sub, {","})[0]
        if len(parts) == 1 and len(parts[0]) == 2 and any(is_letter(t) for t in parts[0]):
            parts = [[t] for t in parts[0]]
        idx = [self.index(Parser(p).full()) for p in parts]
        return E(f"ws.entry_at({a.whole()}, {', '.join(i.code for i in idx)})", ATOM, "s", f"{a.tex}_{{{','.join(i.tex for i in idx) if any(len(i.tex) > 1 for i in idx) else ''.join(i.tex for i in idx)}}}", ATOM)

    def g_pdf(self, n):
        x, m, v = (self.gen(a) for a in (n.x, n.m, n.v))
        self.say("This is the density of a normal distribution with this mean and variance.")
        return E(f"ws.normal_density({x.whole()}, {m.whole()}, {v.whole()})", ATOM, "s", f"\\mathcal{{N}}\\left({x.tex};\\,{m.tex},\\,{v.tex}\\right)", ATOM)

    def g_primed(self, n):
        a, shown = self.gen(n.a), f"\\{n.f}" if n.f in NAMED else f"\\operatorname{{{n.f}}}"
        return E(f"ws.primed(sp.{SCALARF[n.f]}, {a.code}, {n.primes}, {shown!r})", ATOM, a.ty, f"{shown}{chr(39) * n.primes}\\left({a.tex}\\right)", ATOM)

    def g_call(self, n):
        f = n.f
        if f in ("softmax", "relu"):
            if len(n.args) != 1:
                raise MathError(f"{f} takes one argument.")
            a = self.gen(n.args[0])
            if f == "softmax" and a.ty != "m":
                raise MathError("softmax takes a vector, and vectors have bold names here. Select the name and press ⌘B.")
            return E(f"ws.{f}({a.code})", ATOM, a.ty, f"\\operatorname{{{f}}}\\left({a.tex}\\right)", ATOM)
        if f == "quantile":
            a = self.gen(n.args[0])
            return E(f"ws.quantile({self.number(a, 'The inverse of Φ')})", ATOM, "s", f"\\Phi^{{-1}}\\left({a.tex}\\right)", ATOM)
        if f == "taylor":
            if len(n.args) != 3 or n.args[1].k != "eq" or n.args[1].rel != "=" or n.args[1].sides[0].k != "sym" or n.args[0].k == "eq":
                raise MathError("Write a Taylor expansion as taylor(f(x), x=0, 3), with the point and the highest power.")
            a, order = self.limits(n.args[1].sides[1], n.args[2])
            x = self.g_sym(n.args[1].sides[0])
            k, py, v = self.variable(n.args[1].sides[0], "a Taylor expansion")
            with self.binding((k, ("var", py))):
                e = self.gen(n.args[0])
            return E(f"ws.taylor(lambda {py}: {self.number(e, 'taylor')}, {x.code}, {v!r}, {a.code}, {order.code})", ATOM, "s", f"\\operatorname{{taylor}}\\left({e.tex},\\,{v}={a.tex},\\,{order.tex}\\right)", ATOM)
        if f in ("solve", "subs"):
            self.solving = f == "solve"             # a solution must not make a denominator 0, also one that cancels
            square = f == "solve" and [a.a for a in n.args[1:] if a.k == "pow" and a.a.k == "sym" and not a.a.bold and a.b.k == "num" and a.b.v == "2"]
            if square and len(n.args) != 2:
                raise MathError(f"Solve for ${self.tex(square[0])}^2$ on its own, or solve for ${self.tex(square[0])}$.")
            try:
                args = [self.gen(a) for a in ([n.args[0], *square] if square else n.args)]
            finally:
                self.solving = False
            if f == "solve" and args[0].ty == "list":
                raise MathError("This is already a solution.")
            if square:                              # solve(∂L/∂σ² = 0, σ²)
                return E(f"ws.solve_square({args[0].whole()}, {args[1].whole()})", ATOM, "list", f"\\operatorname{{solve}}\\left({args[0].tex}, {args[1].tex}^{{2}}\\right)", ATOM)
            return E(f"ws.{f}({', '.join(a.whole() for a in args)})", ATOM, "list" if f == "solve" else args[0].ty,
                     f"\\operatorname{{{f}}}\\left({', '.join(a.tex for a in args)}\\right)", ATOM)
        args = [self.gen(a) for a in n.args]
        texs = ", ".join(a.tex for a in args)
        name = f"\\{f}" if f in NAMED else f"\\operatorname{{{f}}}"
        tex = f"{name}\\left({texs}\\right)"
        if f in ("expand", "factor", "simplify", "together", "apart", "collect"):
            if len(args) != (2 if f == "collect" else 1) and not (f == "apart" and len(args) == 2):
                raise MathError("collect needs an expression and a name, as in collect(ax + bx, x)." if f == "collect" else f"{f} takes one expression.")
            return E(f"ws.op({f!r}, {', '.join(a.whole() for a in args)})", ATOM, args[0].ty, tex, ATOM)
        if any(a.ty in ("list", "eq") for a in args):
            raise MathError(f"{f} works on an expression, not on an equation.")
        if f in ("tr", "det", "inv", "rank", "diag", "eigenvals", "rref"):
            if len(args) != 1 and f != "diag":
                raise MathError(f"{f} takes one matrix.")
            a = args[0].whole()
            code = {"tr": f"ws.trace({a})", "det": f"ws.det({a})", "inv": f"ws.power({a}, -1)", "rank": f"ws.rank_of({a})",
                    "diag": f"ws.diag({', '.join(x.whole() for x in args)})", "eigenvals": f"ws.eigenvals({a})", "rref": f"ws.numeric({a}, 'rref').rref()[0]"}[f]
            if args[0].ty == "s" and f != "diag":
                raise MathError(f"{f} needs a matrix.")
            return E(code, ATOM, "s" if f in ("tr", "det", "rank") else "m", tex, ATOM)
        if f not in SCALARF:
            raise MathError(f"{f} is not supported yet.")
        if f == "binom" and len(args) != 2 or f not in ("binom", "max", "min") and len(args) != 1:
            raise MathError(f"{f} takes {'two arguments' if f == 'binom' else 'one argument'}.")
        shown = f"\\ln\\left({texs}\\right)" if f == "log" else f"\\binom{{{args[0].tex}}}{{{args[1].tex}}}" if f == "binom" else tex
        if n.base is not None:
            if f != "log":
                raise MathError(f"I do not know what the subscript on {f} means.")
            b = self.gen(n.base)
            return E(f"sp.log({self.number(args[0], 'log')}, {self.number(b, 'The base of a logarithm')})", ATOM, "s", f"\\log_{{{b.tex}}}\\left({texs}\\right)", ATOM)
        if f in ("max", "min") and sum(a.ty == "m" for a in args) == 1 and len(args) > 1:       # ReLU
            i = next(i for i, a in enumerate(args) if a.ty == "m")
            return E(f"ws.each(lambda x_: sp.{SCALARF[f]}(x_, {', '.join(a.whole() for j, a in enumerate(args) if j != i)}), {args[i].code}, {name!r})", ATOM, "m", shown, ATOM)
        if len(args) == 1 and args[0].ty != "s" and f in ("max", "min"):
            return E(f"ws.largest({args[0].code}, {name!r})", ATOM, "s", shown, ATOM)
        if len(args) == 1 and args[0].ty != "s":
            return E(f"ws.each({'ws.sgn' if SCALARF[f] == 'sign' else 'sp.' + SCALARF[f]}, {args[0].code}, {name!r})", ATOM, "m", shown, ATOM)
        return E(f"{'ws.ln' if SCALARF[f] == 'log' else 'ws.sgn' if SCALARF[f] == 'sign' else 'sp.' + SCALARF[f]}({', '.join(self.number(a, f) for a in args)})", ATOM, "s", shown, ATOM)

    def g_eq(self, n):
        es = [self.gen(s) for s in n.sides]
        self.said = [e.tex for e in es]                 # how each side is read
        rel = n.rel if isinstance(n.rel, (list, tuple)) else [n.rel] * (len(es) - 1)
        digits = [self.decimals(a, b) if r == r"\approx" else None for a, b, r in zip(n.sides, n.sides[1:], rel)]
        extra = "" if all(r == "=" for r in rel) else f", rel={rel[0] if len(set(rel)) == 1 else list(rel)!r}" if len(set(rel)) > 1 else f", rel={rel[0]!r}"
        if any(x is not None for x in digits):
            extra += f", digits={digits!r}"
        tex = es[0].tex + "".join(f" {r} {e.tex}" for r, e in zip(rel, es[1:]))
        must, where, seen = [], [], {**self.uses, **self.free}
        for kind, f, uses, owner in self.env.facts:
            if kind not in ("sum", "norm") and self.current(uses) and any(v in (seen.get(k), self.ver(k)) for k, v in owner.items()):
                (must if kind == "given" else where).append(self.quietly(kind, f))
        for kind, f, inside in self.conditions(n.sides):
            where.append(self.quietly("least" if kind == "limit" else kind, f, inside, kind == "limit"))
        for word, codes in (("given", must), ("where", where)):
            codes = [c for c in dict.fromkeys(codes) if c]
            if codes:
                extra += f", {word}=[{', '.join(codes)}]"
        known = self.given_totals()
        extra += f", equal={known}" if known else ""
        d = self.env.labels.get(n.sides[0].id) if n.sides[0].k == "last" and n.sides[0].eq else None
        extra += f", after=({self.val(d)}, {d.tex!r})" if d else ""
        return E(f"ws.Check({', '.join(e.whole() for e in es)}{extra})", ATOM, "eq", tex, 0)

    def quietly(self, kind, n, inside=(), ends=False):
        """Code for a condition on the names of this line, or None when it is about other names or needs no saying."""
        saved = [dict(x) for x in (self.free, self.uses, self.syms, self.deps, self.new)], list(self.pre), list(self.notes)
        self.free = {}
        out = None
        try:
            around, self.vectors_in = self.vectors_in, frozenset()
            with self.binding(*[(k, ("idx", py)) for k, py, *_ in inside]):
                e = self.gen(n)
            many, self.vectors_in = bool(inside and self.vectors_in), around
            if many:                                # p_i > 0 where p_i contains 𝐱_i: test points that break it have no real value there, so they are not used
                raise MathError("a condition on vectors")
            random = [k for k in self.free if k[:1] not in "#@" and self.is_random(self.env.nodes[k])]
            if random and not inside and kind == "least" and n.k != "moment" and not getattr(n, "event", False):
                e = self.gen(N("moment", op="E", args=[n]))
            elif random or any(k.startswith("#") and getattr(self.env.families.get(k[1:]), "law", None) for k in self.free):
                e = None
            if e and self.free and all(k in saved[0][0] for k in self.free if k[:1] != "@") and (e.ty == "s") == (kind in ("given", "least", "nonzero")):
                out = e.whole()
                d = self.get(self.key(n)) if n.k == "sym" else None
                known = getattr(d, "assume", "") or ""
                if kind == "least" and ("positive" in known or "nonnegative" in known) or kind == "nonzero" and "positive" in known:
                    out = None
                if ends and inside and out:         # the length of a sum inside another one: what is assumed about it
                    out = f"ws.total(lambda one: sp.Integer(1), 'one', sp.Integer(1), {out})"
                for k, py, v, lo, hi in inside[::-1] if out else ():          # w_i >= 0 for every i, as one number
                    lo, hi = self.gen(lo), self.gen(hi)
                    out = f"ws.total(lambda {py}: {out if ends else f'sp.Min({out}, 0)'}, {v!r}, {lo.code}, {hi.code})"
                if ends and inside and out:
                    out = f"ws.assumed(lambda: {out})"
                if out and kind in ("nonzero", "regular", "semidefinite"):
                    out = f"ws.{kind}({out})"
        except MathError:
            out = None
        keep = saved[0][:2] if out else saved[0]
        self.free, self.uses = keep[:2]
        if not out:
            self.syms, self.deps = saved[0][2:4]
        self.new, self.pre, self.notes = saved[0][4], saved[1], saved[2]
        return out

    def conditions(self, sides):
        """What must hold for these formulas, and for the definitions behind them, to make sense: 1 - ρ² >= 0 when √(1 - ρ²) appears in one of them.
        The test points keep to it even where the root has cancelled. Each is (kind, node, sums around it)."""
        out, seen, draws, named, tops, event = [], set(), {}, {}, {}, []

        def add(kind, n, inside):
            if event:                               # P(ln X > 0) needs no X > 0: outcomes without a logarithm are not in the event
                n = n.but(event=True)
            used = [b for b in inside if self.contains(n, b[0])]
            if n.k != "num" and all(b[1] for b in used) and (kind in ("least", "limit") or not used):
                out.append((kind, n, used))

        def walk(n, inside):
            if isinstance(n, (list, tuple)):
                for x in n:
                    walk(x, inside)
            if not isinstance(n, N) or n.k in ("vector", "deriv") and not hasattr(n, "a"):
                return
            if n.k == "ref":
                d = self.env.labels.get(n.id)
                if d and (d.ver, bool(event)) not in seen and isinstance(d.node, N) and self.current(d.uses):
                    seen.add((d.ver, bool(event)))
                    walk(d.node, [])
                return
            if n.k == "sym":
                k, b = self.key(n), self.key(self.base(n))
                if any(k == q[0] for q in inside):
                    return
                d = self.get(k) or self.family(n) or self.parent(n) and self.get(self.parent(n)[0])
                nums = self.numbers(n)
                if nums and len(nums) == 1 and getattr(self.env.families.get(b), "law", None):
                    draws.setdefault(b, set()).add(nums[0])
                elif n.sub is not None and len(n.sub) == 1 and is_letter(n.sub[0]) and getattr(self.env.families.get(b), "law", None) and not any(self.plain(n.sub[0]) == q[0] for q in inside):
                    named.setdefault(b, {})[self.plain(n.sub[0])] = N("sym", base=n.sub[0].v, sub=None, star="", bold=False, acc=None, style=None)
                if n.sub is not None and getattr(self.env.families.get(b), "law", None):
                    for q in inside:
                        if q[1] and self.indexed(n, q[0]):
                            tops.setdefault(b, []).append(q[4])
                if d and (d.ver, bool(event)) not in seen and d.kind in ("value", "func", "rule") and isinstance(d.node, N) and (d.kind == "rule" or self.current(d.uses)):
                    seen.add((d.ver, bool(event)))
                    walk(d.node, [(self.key(p), None) for p in d.params] if d.kind == "func" else [(d.index, None)] if d.kind == "rule" else [])
                return
            if n.k == "juxt" and getattr(n, "post", None) is not None and n.post.k != "hole":
                walk([n.f, self.replug(n.post, N("paren", a=n.args[0]))], inside)
                return
            if n.k == "sqrt" and (n.n is None or n.n.k == "num" and n.n.v.isdigit() and int(n.n.v) % 2 == 0):
                add("least", n.a, inside)
            elif n.k == "call" and n.f in ("ln", "log"):
                add("least", n.args[0], inside)
                if self.solving:
                    add("nonzero", n.args[0], inside)
            elif n.k == "call" and n.f == "inv":
                add("regular", n.args[0], inside)
            elif n.k == "call" and n.f == "quantile":
                add("least", n.args[0], inside)
                add("least", N("add", op="-", a=N("num", v="1"), b=n.args[0]), inside)
            elif n.k == "mul" and (m := self.powered(n)):
                walk(m, inside)
                return
            elif n.k == "div" and (self.whole(n.b) or self.solving):
                add("nonzero", n.b, inside)
            elif n.k == "pow":
                p, sign = n.b, 1
                while p.k in ("paren", "neg"):
                    p, sign = p.a, -sign if p.k == "neg" else sign
                if p.k == "div" and p.b.k == "num" and p.b.v.isdigit() and int(p.b.v) % 2 == 0 or p.k == "num" and "." in p.v:
                    add("least", n.a, inside)
                if p.k == "num" and sign < 0:
                    add("regular", n.a, inside)
                    if self.whole(n.a):
                        add("nonzero", n.a, inside)
            if n.k in ("sum", "int", "lim", "call", "deriv", "grad") and getattr(n, "v", None) is not None and isinstance(n.v, N):
                k = self.key(n.v)
                limits = [getattr(n, q, None) for q in ("lo", "hi")]
                walk([q for q in limits if q is not None], inside)
                if n.k == "sum":
                    lo, hi = limits
                    if not (lo.k == "num" and lo.v in ("0", "1") and hi.k == "sym") and not (lo.k == hi.k == "num") and hi.k != "const":
                        add("limit", N("add", op="+", a=N("add", op="-", a=hi, b=lo if lo.k in ("num", "sym") else N("paren", a=lo)), b=N("num", v="1")), inside)
                    walk(n.a, inside + [(k, self.local(n.v), self.tex(n.v), lo, hi)])
                else:
                    walk(n.a, inside + [(k, None)] if n.k in ("int", "lim") else inside)
                return
            event.extend([1] * (n.k == "prob"))
            for a, v in n.__dict__.items():
                if a not in ("k", "src", "sub", "v", "vs"):
                    walk(v, inside)
            del event[len(event) - (n.k == "prob"):]
        walk(list(sides), [])
        for b, js in named.items():
            for hi in {self.key(q): q for q in tops.get(b, ()) if q.k == "sym"}.values():
                out += [("limit", N("add", op="-", a=hi, b=j), []) for j in js.values() if self.key(j) != self.key(hi)]
        for b, js in draws.items():                 # X_5 is one of the X_1, ..., X_n of a sum
            for hi in {self.key(q): q for q in tops.get(b, ()) if q.k == "sym"}.values():
                if max(js) > 1:
                    out.append(("limit", N("add", op="-", a=hi, b=N("num", v=str(max(js)))), []))
        return out

    def whole(self, n):
        """Is this a formula in names that stand for whole numbers, such as n(n - 1)?"""
        if n.k == "sym":
            return "integer" in (getattr(self.get(self.key(n)), "assume", "") or "")
        return n.k in ("add", "mul", "paren") and any(self.whole(getattr(n, q)) for q in "ab" if hasattr(n, q))

    def decimals(self, a, b):
        """How many decimals the rounded side of a ≈ b shows."""
        def count(n):
            if n.k in ("neg", "paren"):
                return count(n.a)
            if n.k == "num":
                return len(n.v.partition(".")[2])
            if n.k == "mul" and n.a.k == "num" and n.b.k == "pow" and n.b.a.k == "num" and n.b.a.v == "10":
                p, sign = n.b.b, 1
                if p.k == "neg":
                    p, sign = p.a, -1
                return count(n.a) - sign * int(p.v) if p.k == "num" and p.v.isdigit() else None
            return None
        found = [c for c in map(count, (b, a)) if c is not None]
        return min(found) if found else None

    # ---- statements
    def scan(self, n):
        """Names that appear on their own, which makes them numbers in this line."""
        if isinstance(n, N):
            if n.k == "mul" and n.op == "":         # the Φ in Φ⁻¹(p) is not on its own
                e = n.a.b if n.a.k == "mul" and n.a.op == "" else n.a
                if e.k == "pow" and e.a.k == "sym" and e.a.base in (r"\Phi", r"\Gamma") and self.standard(e.a, self.key(e.a)):
                    return self.scan([n.b] + [n.a.a] * (e is not n.a))
            if n.k == "sym":
                self.bare.add(self.key(n))
            for a, v in n.__dict__.items():
                if not (n.k == "juxt" and a == "f") and not (n.k == "sym") and a != "v" and a != "vs":
                    self.scan(v)
        elif isinstance(n, (list, tuple)):
            for v in n:
                self.scan(v)

    def parse(self, toks):
        n = Parser(toks).full()
        if any(getattr(d, "squares", ()) for d in self.env.defs.values()):
            n = self.unsquared(n)
        self.trees.append(n)
        self.divisors(n, False)
        self.scan(n)
        return n

    def unsquared(self, n):
        """After ℓ(μ, σ²) := ..., the formula contains σ. So ℓ(μ, v) stands for that formula at σ = √v."""
        if isinstance(n, (list, tuple)):
            return type(n)(self.unsquared(x) for x in n)
        if not isinstance(n, N):
            return n
        n = n.but(**{a: self.unsquared(v) for a, v in n.__dict__.items() if a not in ("k", "src", "sub") and isinstance(v, (N, list, tuple))})
        d = self.get(self.key(n.f)) if n.k == "juxt" and n.f.k == "sym" else None
        if not d or d.kind != "func" or not getattr(d, "squares", ()):
            return n
        if n.primes:
            raise MathError(f"${self.tex(n.f)}$ is a function of a square, so write its derivative as a fraction, with $\\partial {self.tex(d.params[d.squares[0]])}^2$ at the bottom.")
        same = lambda a, p: a.k == "pow" and a.a.k == "sym" and self.key(a.a) == self.key(p) and a.b.k == "num" and a.b.v == "2"
        return n.but(args=[(a.a if same(a, d.params[i]) else N("sqrt", a=a, n=None, square=True)) if i in d.squares else a for i, a in enumerate(n.args)])

    def divisors(self, n, under):
        """Remember the names below a fraction bar: n is not 0 in (1/n) Σ x_i."""
        if isinstance(n, (list, tuple)):
            for x in n:
                self.divisors(x, under)
        elif isinstance(n, N):
            if n.k == "sym" and under:
                self.below.add(self.key(n))
            for a, v in n.__dict__.items():
                if a not in ("k", "src", "sub"):
                    self.divisors(v, under or n.k == "div" and a == "b")

    def defined(self):
        """The names that this statement gives a meaning to, as (key, name)."""
        toks, out = self.toks or [], []
        at = next((s for s in (":=", r"\sim", r"\in") if split(toks, {s})[1]), None)
        for p in split(split(toks, {at})[0][0], {","})[0] if at else []:
            try:
                r = Parser(p)
                n = r.name()
                if r.i < len(p) and (at != ":=" or p[r.i].v != "(" and [t.v for t in p[r.i:]] not in (["^", "2"], ["^", "{", "2", "}"])):
                    continue                        # X + Y ∼ N(0, 2) says nothing about X alone
                out.append((self.key(n), self.tex(n)))
                if n.sub is not None and any(is_letter(t) for t in n.sub):
                    out.append(("rule:" + self.key(n.but(sub=None)), self.tex(n)))
            except Exception:
                pass
        return out

    def run(self):
        """Compile one statement."""
        toks = lex(self.src) if self.toks is None else self.toks
        self.words(toks)
        parts, seps = split(toks, {":="})
        if seps:
            if len(parts) != 2:
                raise MathError("Use := only once in a definition.")
            return self.fix_total(*parts) or self.assign(*parts)
        parts, seps = split(toks, {r"\sim"})
        if len(seps) == 1:
            return self.distribution(*parts, seps[0])
        parts, seps = split(toks, {r"\perp"})
        if seps:
            return self.independence(parts)
        parts, seps = split(toks, {r"\in"})
        if len(seps) == 1:
            return self.declare(*parts)
        parts, seps = split(toks, {":"})
        if len(seps) == 1:
            return self.declare_function(*parts)
        parts, seps = relations(toks)
        if len(parts) > 1 and not parts[-1]:
            parts, seps = parts[:-1], seps[:-1]
        if not seps:
            n = self.parse(parts[0])
            e = self.gen(n)
            known = self.given_totals() if e.ty in "sm" else ""
            return self.done(f"ws.knowing({e.whole()}, {known})" if known else e.whole(), e.tex, e.ty, n)
        return self.equation(parts, seps)

    def words(self, toks):
        """softmax typed as seven letters is a word, not a product of seven unknown numbers."""
        for t in toks:
            if t.v == r"\propto":
                raise MathError("∝ is not supported. Write the constant as a letter, as in $p(x):=c\\,e^{-x^2/2}$.")
            if t.v in (r"\mapsto", r"\longmapsto"):
                raise MathError("Define a function with :=, as in $f(x):=x^2$.")
            if t.v == "word" and t.arg == "choose":
                raise MathError("Write a binomial coefficient as binom(n, k).")
        run = []
        for t in [*toks, None]:
            if t is not None and len(t.v) == 1 and t.v.isalpha() and t.v.isascii() and (not run or run[-1].end == t.pos and run[-1].bold == t.bold):
                run.append(t)
                continue
            w = "".join(q.v for q in run)
            if len(w) > 3 and len(set(w)) > 2 and not ("d" in w and any(t.v == r"\int" for t in toks)) and not any(self.get(k := self.plain(q)) or k in self.scope or self.env.families.get(k) for q in run):
                a, b = run[0].pos, run[-1].end
                raise MathError(f"Is this the name ${chr(92)}mathrm{{{w}}}$, or a product of {len(w)} letters?", [
                    {"label": f"The name $\\mathrm{{{w}}}$", "cuts": [(a, b, f"\\mathrm{{{w}}}")]}, {"label": "A product", "cuts": [(a, b, "\\,".join(w))]}])
            run = [t] if t is not None and len(t.v) == 1 and t.v.isalpha() and t.v.isascii() else []

    def fixed_form(self, lhs):
        """(kind, name, formula) for 1ᵀy, Σ π_k, and ‖u‖ (kind "norm", with uᵀu as its formula), or None."""
        try:
            n = Parser(lhs).full()
        except MathError:
            return None
        strip = lambda q: strip(q.a) if q.k == "paren" else q
        n, root = strip(n), False
        if n.k == "pow" and n.a.k == "norm" and n.b.k == "num" and n.b.v == "2":
            n = n.a
        elif n.k == "norm":
            root = True
        one = lambda q: q.k == "sym" and q.bold and q.base == "1"
        vec = lambda q: q.k == "sym" and q.bold and q.base not in ("0", "1", "I")
        if n.k == "norm" and vec(strip(n.a)) and getattr(n, "kind", None) in (None, "", "2"):
            u = strip(n.a)
            return "root" if root else "norm", u, N("mul", op="", a=N("T", a=u), b=u)
        if n.k == "mul" and n.op == "" and n.a.k == "T":
            x, y = strip(n.a.a), strip(n.b)
            if one(x) and vec(y) or one(y) and vec(x):
                y = y if vec(y) else x
                return "sum", y, N("mul", op="", a=N("T", a=x if one(x) else strip(n.b)), b=y)
            if vec(x) and vec(y) and self.key(x) == self.key(y):
                return "norm", x, n
        if n.k == "sum" and n.op == "sum" and n.v.k == "sym":
            x = strip(n.a)
            if x.k == "sym" and not x.bold and x.sub is not None and self.subtext(x) == n.v.base and not n.v.bold:
                return "sum", x, n.but(a=x)
        return None

    def holder(self, x):
        """The key of the names that a line such as Σ π_k := 1 speaks about, and whether they have no value of their own."""
        if x.bold:
            k = self.key(x)
            d = self.get(k)
            return k, d is not None and bool(d.kind == "name" or getattr(d, "declared", False)) and not self.is_random(x)
        k = self.key(self.base(x))
        f = self.env.families.get(k)
        return "#" + k, not self.is_random(x) and self.family(x) is None and self.parent(x) is None and not any(d.kind == "value" and d.member == "#" + k for d in self.env.defs.values()) and not (f and getattr(f, "law", None))

    def fix_total(self, lhs, rhs):
        """1ᵀy := 1, Σ_k π_k := 1, and ‖u‖ := 1 say something about names that stay unknown."""
        got = self.fixed_form(lhs) if lhs and rhs else None
        if got is None:
            return None
        kind, x, form = got
        e = self.gen(form)
        key, free = self.holder(x)
        shown = self.tex(x)
        if not free:
            if self.parent(x):
                raise MathError(f"Write this with the vector, as in $\\mathbf{{1}}^{{\\top}}{self.tex(self.parent(x)[1])}:=1$.")
            raise MathError(f"${shown}$ already has a value or a distribution above, so this cannot be assumed about it. To check it, write = in place of :=.")
        value = self.parse(rhs)
        v = self.gen(value)
        if v.ty != "s":
            raise MathError("Give a number on the right side.")
        if self.contains(value, self.key(x)):
            raise MathError(f"The right side must not contain ${shown}$.")
        root, kind = kind == "root", "norm" if kind == "root" else kind
        value = N("pow", a=N("paren", a=value), b=N("num", v="2")) if root else value
        if any(f[0] in ("sum", "norm") and key in f[3] and self.current(f[2]) and f[0] != kind for f in self.env.facts):
            raise MathError(f"A line above already fixes a sum over ${shown}$. Only one such fact about a name is supported.")
        self.facts.append((kind, (form, value), set(self.free) | set(self.uses), key))
        what = f"the entries of ${shown}$ add up to" if x.bold and kind == "sum" else f"the ${shown}$ add up to" if kind == "sum" else f"the length of ${shown}$ is" if root else f"the squares of the entries of ${shown}$ add up to"
        self.say(f"From here on, {what} ${v.tex}$. This is put in after everything else on a line is worked out, so $\\nabla$ still changes one entry at a time.")
        return self.done(None, f"{e.tex}:={v.tex}", "s", None)

    def given_totals(self):
        """What the lines above say about sums over the names on this line, as code."""
        out, seen = {}, {**self.uses, **self.free}
        about = set(seen) | {"#" + self.key(self.base(n)) for q in seen if isinstance(n := self.env.nodes.get(q), N) and n.k == "sym" and n.sub is not None and not n.bold}      # w_1 is one of the w_i
        about |= {self.parent(n)[0] for q in seen if isinstance(n := self.env.nodes.get(q), N) and n.k == "sym" and n.sub is not None and self.parent(n)}
        for f in self.env.facts:
            if f[0] in ("sum", "norm") and f[3] & about and not self.current(f[2]) and all(self.ver(k) == f[2].get(k) for k in f[3]) and not any(g is not f and g[0] == f[0] and g[3] == f[3] and self.current(g[2]) for g in self.env.facts if len(g) == 4):
                x = self.env.nodes[next(iter(f[3]))]
                raise MathError(f"The line above that says what ${x if isinstance(x, str) else self.tex(x)}$ adds up to, or how long it is, was written before a name in it got its value. Put that line again just above this one.")
            if f[0] in ("sum", "norm") and self.current(f[2]) and (f[3] & about or any("@" + k[1:] in seen or "#" + k[1:] in seen for k in f[3])):
                saved = dict(self.free), dict(self.uses), list(self.notes)
                try:
                    a, b = (self.gen(q).whole() for q in f[1])
                    out[a] = f"({f[0]!r}, {a}, {b})"             # the latest one counts
                except MathError:
                    pass
                self.free, self.uses, self.notes = saved
        return f"[{', '.join(out.values())}]" if out else ""

    def equation(self, parts, seps):
        first = None
        if not parts[0]:
            if not self.env.prev:
                raise MathError("There is no line above to continue from.")
            pid, last = self.env.prev
            if last == "plot":
                raise MathError("The line above is a plot, so it cannot be continued.")
            if last == "list":
                raise MathError("The line above is a list of solutions, so it cannot be continued.")
            first = N("last", id=pid, eq=last == "eq")
        elif len(parts) == 2:
            self.offer(parts, seps[0])
        n = N("eq", sides=([first] if first else []) + [self.parse(p) for p in parts[bool(first):]], rel=[s.v for s in seps])
        e = self.g_eq(n)
        said = [self.env.said if first else self.said[0], *self.said[1:]]
        return dict(self.done(e.code, e.tex, "eq", n), same=[a == b and r.v == "=" for a, b, r in zip(said, said[1:], seps)], end=said[-1])

    def g_last(self, n):
        e = self.g_ref(n)
        return E(e.code + ".sides[-1]" * n.eq, ATOM, "m" if n.eq else e.ty, e.tex, ATOM)

    def offer(self, parts, sep):
        """x = 5 for an unknown x is probably meant as a definition, and x > 0 as an assumption."""
        def name(toks):
            p = Parser(toks)
            try:
                n = p.name() if bare(toks[:1]) or toks[0].v in (r"\hat", r"\widehat", r"\bar", r"\overline", r"\tilde", r"\mathcal") else None
            except MathError:
                return None, []
            if n is not None and p.i < len(toks) and p.peek().v == "(":
                try:
                    args = p.parens()
                except MathError:
                    return None, []
                return (n, args) if p.i == len(toks) and all(a.k == "sym" for a in args) else (None, [])
            return (n, []) if n is not None and p.i == len(toks) else (None, [])
        if sep.v != "=" and (q := name(parts[0])[0]) is not None and q.sub is not None and getattr(self.env.families.get(self.key(self.base(q))), "assume", None) not in (None, "real=True"):
            return
        got = self.fixed_form(parts[0]) if sep.v == "=" and parts[1] and not any(is_letter(t) for t in parts[1]) else None
        if got and self.holder(got[1])[1] and not any(f[0] in ("sum", "norm") and self.holder(got[1])[0] in f[3] and self.current(f[2]) for f in self.env.facts):
            raise MathError("Should I assume this from here on?", [{"label": "Assume this", "replace": self.src[:sep.pos] + ":=" + self.src[sep.end:]}])
        n, args = name(parts[0])
        if n is None or self.known(n):
            return
        x = self.tex(n)
        if sep.v == "=":
            call = f"{x}\\left({', '.join(map(self.tex, args))}\\right)" if args else x
            fix = [{"label": f"Define ${call}$", "replace": self.src[:sep.pos] + ":=" + self.src[sep.end:], "define": (sep.pos, sep.end)}]
            fix.append(self.asfunc(x, len(args)) if args else {"label": f"No, ${x}$ is an unknown number", "insertBefore": f"{x}\\in\\mathbb{{R}}"})
            raise MathError(f"Does this line define ${call}$?", fix)
        if not args and len(parts[1]) == 1 and parts[1][0].v == "0" and sep.v in (">", r"\geq"):
            s = ">0" if sep.v == ">" else "\\geq 0"
            raise MathError(f"Should I assume this about ${x}$ from here on?", [
                {"label": f"Assume ${x}{s}$", "replace": f"{x}\\in\\mathbb{{R}}_{{{s}}}"}])

    def known(self, n):
        return n.bold or n.base in ("\\Gamma", "\\Phi") and n.sub is None or n.base == "B" and n.style == "word" or self.env.defs.get(self.key(n)) or self.family(n) or self.parent(n)

    def assign(self, lhs, rhs):
        if not lhs or not rhs:
            raise MathError("Both sides of := must be filled in.")
        if any(t.v == r"\approx" for t in rhs):
            raise MathError("Put the approximation on the next line, starting with ≈.")
        p = Parser(lhs)
        if not bare(lhs[:1]) and lhs[0].v not in (r"\hat", r"\widehat", r"\bar", r"\tilde", r"\dot", r"\vec", r"\overline", r"\mathcal", r"\mathfrak", r"\mathscr"):
            raise MathError("The left side of := must be a name, such as x, M₁, or f(x).")
        n = p.name()
        if p.peek().v == "(":
            args = p.parens()
            square = [i for i, a in enumerate(args) if a.k == "pow" and a.a.k == "sym" and not a.a.bold and a.b.k == "num" and a.b.v == "2"]      # ℓ(μ, σ²)
            args = [a.a if i in square else a for i, a in enumerate(args)]
            if p.i < len(lhs) or any(a.k != "sym" for a in args):
                raise MathError("Define a function with plain names in the brackets, as in f(x) := x².")
            return self.assign_function(n, args, rhs, square)
        square = "".join(t.v for t in lhs[p.i:]) in ("^2", "^{2}") and not n.bold       # σ² := 4 defines σ
        if p.i < len(lhs) and not square:
            s = "".join(t.v for t in lhs)
            if s.isascii() and s.isalpha() and not any(t.bold for t in lhs):
                raise MathError(f"Is ${s}$ one name, or a product?", [{"label": f"$\\mathrm{{{s}}}$ is one name", "replace": self.src[:lhs[0].pos] + f"\\mathrm{{{s}}}" + self.src[lhs[-1].end:]}])
            raise MathError("The left side of := must be a single name.")
        rule = self.rule(n, rhs, square)
        if rule:
            return rule
        node = self.parse(rhs)
        e = self.gen(node)
        x, k = self.tex(n), self.key(n)
        if square:
            inner, node = e, N("sqrt", a=node, n=None)
            e = E(f"sp.sqrt(ws.may_square({self.number(e, 'A square')}))", ATOM, "s", f"\\sqrt{{{e.tex}}}", ATOM)
            self.say(f"This defines ${x}$ as the square root, which is not negative.")
        if k in self.free:
            raise MathError(f"This defines ${x}$ in terms of itself.")
        if e.ty in ("list", "eq", "plot"):
            raise MathError("I can only give a name to a number, a vector, or a matrix.")
        if e.ty == "s" and n.bold:
            raise MathError(f"Bold names are for vectors and matrices, and this is a number. Write ${self.tex(n.but(bold=False))}$ instead.")
        nums, up = self.numbers(n), self.parent(n)
        if nums and up and not getattr(self.get(up[0]), "declared", False):
            raise MathError(f"${x}$ is an entry of ${self.tex(up[1])}$, which already has a value. Change ${self.tex(up[1])}$ instead.")
        if row := self.row(n):
            raise MathError(f"${x}$ is entry {row[1]} of the vector ${self.tex(row[0])}$ here. Give the whole vector a value instead, as in ${self.tex(row[0])}:=\\ldots$.")
        if nums and any(f[0] in ("sum", "norm") and (up and up[0] in f[3] or not n.bold and "#" + self.key(self.base(n)) in f[3]) and self.current(f[2]) for f in self.env.facts):
            raise MathError(f"A line above fixes a sum that contains ${x}$, so ${x}$ cannot get a value of its own after it.")
        py = self.pyname(n)
        code = e.whole()
        if n.bold and code in ("ws.Flex(0)", "ws.Flex(1)", "ws.Ones()"):      # 𝐰 := 𝟎 after 𝐰 ∈ ℝ^d
            like = self.env.defs.get(k)
            every = self.env.families.get(self.key(n.but(sub=None))) if n.sub else None
            if like and like.kind == "value" and like.ty == "m":
                code = f"ws.sized({code}, {self.val(like)})"
            elif getattr(every, "size", None) is not None:
                code = f"ws.sized({code}, ws.vector({x!r}, {self.entries(n)!r}, {self.gen(every.size).code}, 1))"
        if nums and up:
            kept = dict(self.free), dict(self.uses)
            self.pre.append(f"ws.may_set({self.val(self.get(up[0]))}, {x!r})")
            self.free, self.uses = kept
        was = self.env.defs.get(k)
        was = was if was and was.kind == "name" else getattr(was, "under", None)
        if was and getattr(was, "assume", None) not in (None, "", "real=True") and not getattr(was, "random", False):
            like = f"sp.Symbol({x!r}, {was.assume})" if was.node is None else was.node(self, "_").partition(" = ")[2]
            code = f"ws.allowed({code}, {like})"
        if n.bold and n.sub is None:
            own = [(q, d) for q, d in self.env.defs.items() if d.kind == "value" and d.member == "#" + self.key(self.base(n))]
            if own:
                self.pre.append(f"{py} = {code}")
                self.pre.append(f"ws.agree({py}, {self.tex(self.base(n))!r}, " + ", ".join(f"_{'_'.join(map(str, self.numbers(self.env.nodes[q])))}={self.val(d)}" for q, d in own) + ")")
                code = None
        if code:
            self.pre.append(f"{py} = {code}")
        self.syms.pop(py, None)
        self.env.nodes[k] = n
        self.new[k] = Def("value", ty=e.ty, py=py, cell=self.cell, tex=x, node=node, val=e.val, free=dict(self.free), uses={**self.uses, **{q: self.ver(q) for q in self.free}}, under=was, through=set(self.through), letters=self.letters_in(self.free), by=self.varied(node),
                          member="#" + self.key(self.base(n)) if nums and not n.bold else None)
        self.defines.append(py)
        if square:
            r = self.done(f"{py}**2", f"{x}^{{2}} := {inner.tex}", "s", node)
            r["name"], r["rhs"] = f"{x}^{{2}}", inner.tex
            return r
        r = self.done(py, f"{x} := {e.tex}", e.ty, node)
        r["name"], r["rhs"] = x, e.tex
        return r

    def rule(self, n, rhs, square=False):
        """M_t := ... where the right side also uses t is a rule for every t."""
        if not n.sub or n.sub[0].v == "word" or not any(is_letter(t) for t in n.sub):
            return None
        letters = [t for t in n.sub if is_letter(t)]
        body = N("sqrt", a=self.parse(rhs), n=None) if square else self.parse(rhs)
        idx = letters[0]
        ik = self.plain(idx)
        if not self.contains(body, ik):
            if len(n.sub) > 1 or idx.v not in ("i", "j", "k", "t") or self.get(ik) and self.get(ik).kind == "value" or n.bold and getattr(self.env.families.get(self.key(n.but(sub=None))), "size", None) is None:
                return None                         # σ_x := 2 is one name, but w_i := 1/n holds for every i
        if len(n.sub) == 1 and self.labeled(body, idx):
            return None                             # μ_B has a value of its own, so B is a label here and not an index
        if len(letters) > 1:
            raise MathError("A rule can have one subscript letter so far.")
        d = self.get(ik)
        if d and d.kind == "value":
            raise MathError(f"${idx.v}$ already has a value, so I cannot tell whether this is a rule for every ${idx.v}$. Use another letter for the subscript.")
        with self.binding((ik, ("int", 0))):
            shift = self.index(Parser(n.sub).full()).val
        if shift not in (0, 1):
            raise MathError("Write a rule for index t or t + 1.")
        base = n.but(sub=None)
        own = self.key(base)
        if (up := self.parent(n)) and getattr(self.get(up[0]), "declared", False):
            v = self.tex(up[1])
            raise MathError(f"${self.tex(n)}$ is an entry of ${v}$, which is declared above. Define the whole vector, as in ${v}:=2\\cdot\\mathbf{{1}}$, or use another letter here.")
        if getattr(self.env.families.get(own), "law", None):         # no longer a sample
            self.new["family:" + own] = Def("family", assume="real=True")

        fixed, moving = set(), set()

        def own_values(m):
            if isinstance(m, (list, tuple)):
                for q in m:
                    own_values(q)
            elif isinstance(m, N):
                if m.k == "sym" and m.sub and m.sub[0].v not in WORDY and self.key(m.but(sub=None)) == own:
                    (fixed if all(digit(t.v) for t in m.sub) else moving).add(self.key(m))
                for a, v in m.__dict__.items():
                    if a not in ("k", "src", "sub"):
                        own_values(v)
        own_values(body)
        tex = self.shown(body, ik, "").tex
        g = Def("rule", index=ik, shift=shift, node=body, cell=self.cell, recursive=bool(moving), given=() if moving else fixed, tex=self.tex(n))       # η_t := η₀/(1 + kt) says nothing about η₀
        self.new["rule:" + own] = g
        if square:
            self.say(f"This defines ${self.tex(n)}$ as the square root, which is not negative.")
        return dict(code="", reading=f"{self.tex(n)} := {tex}\\quad\\text{{for }}{idx.v}={1 - shift},{2 - shift},\\ldots", ty="rule", free={}, uses={}, node=None,
                    defines=[], deps={}, kind="rule", syms={}, notes=self.notes)

    def assign_function(self, n, args, rhs, square=()):
        x, k = self.tex(n), self.key(n)
        if n.sub is not None and any(is_letter(t) for t in n.sub) and any(is_letter(t) and t.v in [s.v for s in n.sub] for t in rhs):
            raise MathError("A function whose name has a letter as its subscript is not supported. Make the subscript an argument, as in f(x, k).")
        if len({self.key(a) for a in args}) < len(args):
            raise MathError("The names in the brackets must differ.")
        body = self.parse(rhs)
        names = []
        for a in args:
            self.env.nodes.setdefault(self.key(a), a)
            py = self.local(a)
            while py in names:
                py += "_"
            names.append(py)
        counters = [self.key(a) for a in args if not a.bold and a.sub is None and a.base in INDEX | set("abc") and self.indexed(body, self.key(a))]
        self.asleep = bool(counters)
        try:
            with self.binding(*[(self.key(a), ("idx" if self.key(a) in counters else "var", py)) for a, py in zip(args, names)]):
                e = self.gen(body)
        finally:
            self.asleep = False
        if k in self.uses:
            raise MathError(f"This defines ${x}$ in terms of itself.")
        if e.ty in ("list", "eq", "plot"):
            raise MathError("A function must give a number, a vector, or a matrix.")
        py = self.pyname(n)
        self.pre.append(f"def {py}({', '.join(names)}):\n    return {e.whole()}")
        self.env.nodes[k] = n
        uses = {**self.uses, **{q: self.ver(q) for q in self.free}}
        self.new[k] = Def("func", ty=e.ty, py=py, cell=self.cell, tex=x, node=body, params=args, n=len(args), key=k, free=dict(self.free), uses=uses, counters=counters, squares=square, through=set(self.through), letters=self.letters_in(self.free, args))
        self.defines.append(py)
        self.syms.pop(py, None)
        vs = ", ".join(self.tex(a) + ("^{2}" if i in square else "") for i, a in enumerate(args))
        tex = f"{x}\\left({vs}\\right) := {e.tex}"
        show = []
        for a in args:
            q, d = self.key(a), self.get(self.key(a))
            if a.bold and not d:
                show = None
                break
            if q in counters:                       # f(k) := x_k² is shown as it is
                show = None
                break
            if d and d.kind != "name" and not getattr(d, "declared", False):
                show.append(f"sp.Symbol({self.tex(a)!r}, real=True)")
                self.free[q] = -1
            else:
                show.append(self.g_sym(a).whole())
        r = self.done(f"{py}({', '.join(show)})" if show is not None else None, tex, e.ty if show is not None else "rule", body)
        r["name"], r["rhs"] = f"{x}\\left({vs}\\right)", e.tex
        return r

    def declare(self, lhs, rhs):
        names = []
        for toks in split(lhs, {","})[0]:
            p = Parser(toks)
            names.append(p.name())
            if p.i < len(toks):
                raise MathError(f"Put commas between the names on the left of ∈, as in $x,y\\in\\mathbb{{R}}$." if all(is_letter(t) for t in toks) else "On the left of ∈ I expect names, with commas between them.")
        tex = ", ".join(map(self.tex, names))
        if rhs and rhs[0].v in ("(", "["):
            return self.interval(names, tex, rhs)
        if rhs and rhs[0].v in ("R", "N", "Z", "C") and not rhs[0].bold and self.get(self.plain(rhs[0])) is None:
            rhs = [Tok("bb", rhs[0].pos, rhs[0].end, arg=rhs[0].v)] + rhs[1:]              # X in R^d
        if not rhs or rhs[0].v != "bb" or rhs[0].arg not in {**SETS, "S": ""}:
            raise MathError("After ∈ I expect ℝ, ℤ, ℕ, ℂ, an interval such as (0, 1), or a size such as ℝ².")
        s, rest = rhs[0].arg, rhs[1:]
        p, dims, cond, pd = Parser(rest), None, "", True
        while p.i < len(rest):
            o = p.next().v
            if o in ("x", r"\times", r"\cdot", "*") and dims and len(dims) == 1:       # R^n x d
                dims, p.i = [dims[0], rest[p.i:]], len(rest)
                break
            a = p.argtoks()
            txt = "".join(t.arg or t.v for t in a)
            if o == "^" and txt != "+":
                dims = split(a, {r"\times"})[0]
                if len(dims) == 1 and len(by := split(a, {"x"})[0]) == 2 and all(by) and self.get("|||x|") is None:
                    dims = by                                      # R^(n x d)
                elif len(dims) == 1 and len(split(a, {r"\cdot"})[0]) == 2 and all(n.bold and n.base.isupper() for n in names):
                    dims = split(a, {r"\cdot"})[0]                 # n*d is easier to type than n × d
                elif len(dims) == 1 and any(t.v == r"\cdot" for t in a):
                    raise MathError("Is this a vector or a matrix? Write the length of a vector without a product, and the size of a matrix with ×, as in $\\mathbb{R}^{2\\times2}$.")
            elif s == "S" and o in ("_", "^") and txt in ("++", ">0", r"\succ0", "+", r"\geq0", "+0", r"\succeq0"):
                pd = "definite" if txt in ("++", ">0", r"\succ0") else "semidefinite"
            elif o in ("_", "^") and txt in (">0", "+", "++"):
                cond = "positive=True"
            elif o == "_" and txt in (r"\geq0", "+0"):
                cond = "nonnegative=True"
            else:
                raise MathError("I do not know how to read this set.")
        shown = {"positive=True": "_{>0}", "nonnegative=True": "_{\\geq 0}"}.get(cond, "") or {"definite": "_{++}", "semidefinite": "_{+}"}.get(pd, "")
        if not dims:
            if s == "S":
                raise MathError("Give the size of the symmetric matrix, as in 𝕊³.")
            assume = cond if s == "R" and cond else SETS[s] + (", " + cond if cond and cond not in SETS[s] else "")
            for n in names:
                if n.bold:
                    raise MathError(f"Bold names are vectors or matrices. Give a size, as in ${self.tex(n)}\\in\\mathbb{{R}}^{{n}}$.")
                self.env.nodes[self.key(n)] = n
                if n.sub is not None and any(is_letter(t) and t.v not in LABELS for t in n.sub) and n.sub[0].v != "word":      # x_i in R>0 speaks about every entry
                    self.new["family:" + self.key(self.base(n))] = Def("family", assume=assume)
                    self.renewed_family(n)
                    continue
                py = self.pyname(n)
                self.new[self.key(n)] = Def("name", py=py, tex=self.tex(n), cell=self.cell, assume=assume, line=f"{py} = sp.Symbol({self.tex(n)!r}{', ' + assume if assume else ''})")
            return self.declared(f"{tex}\\in\\mathbb{{{s}}}{shown}")
        if s not in "RS":
            raise MathError("Vectors and matrices have real entries here. Write ℝ with the size.")
        if len(dims) > 2 or not all(dims):
            raise MathError("Write a size as ℝⁿ or as ℝ with m × n.")
        sizes = []
        for d in dims:
            node = Parser(d).full()
            if node.k == "sym" and not node.bold and self.get(self.key(node)) is None and self.key(node) not in self.new:
                self.env.nodes[self.key(node)] = node
                self.whole_number(node, WHOLE)
            e = self.gen(node)
            if e.ty != "s":
                raise MathError("A size must be a whole number.")
            sizes.append(e)
        if s == "S":
            sizes = [sizes[0], sizes[0]]
        elif len(sizes) == 1:
            sizes.append(E("1", ATOM, "s", "1", ATOM, True, 1))
        for n in names:
            if n.bold and n.base in ("I", "0", "1") and n.sub is not None:
                raise MathError(f"${self.tex(n)}$ has this meaning already: {'the identity matrix of this size' if n.base == 'I' else 'every entry is ' + n.base}. This line is not needed.")
            if not n.bold:
                raise MathError(f"Vectors and matrices have bold names here. Select ${self.tex(n)}$ and press ⌘B.")
            k, py = self.key(n), self.pyname(n)
            if n.sub is not None and len(n.sub) == 1 and is_letter(n.sub[0]) and n.sub[0].v != "word" and s == "R" and len(dims) == 1:      # x_i ∈ ℝ^d speaks about every x_i
                self.new["family:" + self.key(n.but(sub=None))] = Def("family", assume="real=True", size=Parser(dims[0]).full(), extra=", " + cond if cond else "")
                self.renewed_family(n)
            fam = self.kin(n)
            if getattr(self.env.families.get(fam[1:]), "law", None):
                raise MathError(f"${self.tex(self.base(n))}_i$ is a sample above. For a random vector, write ${self.tex(n)}\\in\\mathbb{{R}}^n$ and then ${self.tex(n)}\\sim\\mathcal{{N}}(\\mathbf{{0}},\\sigma^2\\mathbf{{I}})$, without the line for the sample.")
            own = [d for d in self.env.defs.values() if d.kind == "value" and d.member == fam]
            if own and not (self.get(k) and self.get(k).kind == "value"):
                raise MathError(f"${own[0].tex}$ already has a value above, and this line would make it an entry of ${self.tex(n)}$. Use another letter for one of them, or define the whole vector.")
            self.env.nodes[k], self.env.nodes[fam] = n, self.entries(n)
            extra = (f", sym={pd!r}" if s == "S" else "") + (", " + cond if cond else "")
            self.pre.append(f"{py} = ws.vector({self.tex(n)!r}, {self.entries(n)!r}, {sizes[0].code}, {sizes[1].code}{extra})")
            free = {**self.free, fam: self.ver(fam)}
            self.new[k] = Def("value", ty="m", py=py, cell=self.cell, tex=self.tex(n), free=free, uses={**self.uses, **free}, member=None, declared=True,
                              node=N("vector", bold=self.tex(n), plain=self.entries(n), dims=[Parser(d).full() for d in dims], sym=s == "S", extra=extra))
            self.defines.append(py)
        shape = sizes[0].tex + (f"\\times {sizes[1].tex}" if len(dims) == 2 else "")
        return self.declared(f"{tex}\\in\\mathbb{{{s}}}{shown}^{{{shape}}}")

    def renewed_family(self, n):
        """x_i ∈ ℝ speaks about every x_i, so what a line above said about one name x_i, or a rule for it, ends here."""
        for k in (self.key(n), "rule:" + self.key(n.but(sub=None))):
            if k in self.env.defs and self.env.defs[k].kind != "broken":
                del self.env.defs[k]

    def g_vector(self, n):
        ds = [self.gen(d) for d in n.dims]
        ds = [ds[0], ds[0]] if n.sym else ds if len(ds) == 2 else ds + [E("1", ATOM, "s", "1", ATOM)]
        return E(f"ws.vector({n.bold!r}, {n.plain!r}, {ds[0].code}, {ds[1].code}{n.extra})", ATOM, "m", n.bold, ATOM)

    def interval(self, names, tex, rhs):
        a, b = rhs[0].v, rhs[-1].v
        ends = split(rhs[1:-1], {","})[0]
        if b not in (")", "]") or len(ends) != 2 or not all(ends):
            if names[0].bold and any(t.v == "^" for t in rhs):
                v = self.tex(names[0])
                raise MathError(f"An interval is for single numbers here. For a vector with positive entries, write ${v}\\in\\mathbb{{R}}_{{>0}}^{{n}}$. For probabilities, add a line $\\mathbf{{1}}^{{\\top}}{v}:=1$.")
            raise MathError("Write an interval as (0, 1) or [0, 1].")
        lo, hi = (self.gen(Parser(e).full()) for e in ends)
        given = dict(self.free)
        if lo.ty != "s" or hi.ty != "s":
            raise MathError("The ends of an interval must be numbers.")
        for n in names:
            if n.bold or n.sub is not None and any(is_letter(t) for t in n.sub) and n.sub[0].v != "word":
                raise MathError("Only single numbers can be declared in an interval so far.")
            self.ranged(n, [Parser(e).full() for e in ends], lo, hi, given, a, b)
        return self.declared(f"{tex}\\in{a}{lo.tex},{hi.tex}{b}")

    def ranged(self, n, ends, lo, hi, given, a, b, now=False):
            k, py = self.key(n), self.pyname(n)
            if k in self.free:
                raise MathError(f"This interval for ${self.tex(n)}$ depends on ${self.tex(n)}$ itself.")
            self.env.nodes[k] = n
            line = f"{py} = ws.between({self.tex(n)!r}, {lo.whole()}, {hi.whole()}, '{a}{b}')"
            self.pre.append(line)
            self.defines.append(py)
            if not now and any(q[:1] not in "#@" for q in given):       # θ in (a, b) says that a < b
                for u, v, shut in ((ends[1], ends[0], a == "[" and b == "]"), (n, ends[0], a == "["), (ends[1], n, b == "]")):
                    if any((e.a if e.k == "neg" else e).k == "const" and (e.a if e.k == "neg" else e).v == "oo" for e in (u, v)):
                        continue
                    self.facts.append(("least" if shut else "given", N("add", op="-", a=u, b=N("paren", a=v)), {q: self.ver(q) for q in given}))

            def again(g, py, x=self.tex(n), ends=ends):
                u, v = (g.gen(e) for e in ends)
                return f"{py} = ws.between({x!r}, {u.whole()}, {v.whole()}, '{a}{b}')"
            self.new[k] = Def("name", py=py, tex=self.tex(n), cell=self.cell, line="", deps={py: self.cell}, free=given, uses=dict(self.uses), node=again, assume=f"in {a}{lo.code}, {hi.code}{b}", **({"now": True, "ver": self.env.tick(), "member": None} if now else {}))

    # ---- random variables
    def has_random(self, n):
        """Such a parameter is checked when the distribution is made, from the values that its variables can have."""
        if isinstance(n, (list, tuple)):
            return any(map(self.has_random, n))
        return isinstance(n, N) and (n.k == "sym" and self.is_random(n) or any(self.has_random(v) for a, v in n.__dict__.items() if a not in ("k", "src", "sub")))

    def loose(self, n):
        """A name that nothing has been said about."""
        return n.k == "sym" and not n.bold and self.key(n) not in self.scope and self.get(self.key(n)) is None and self.ver(self.key(n)) == 0 and n.base not in ("e", "\\pi") and (n.sub is None or not any(is_letter(t) for t in n.sub) or n.sub[0].v == "word")

    def presume(self, kind, args):
        """The parameters of a distribution are in the range that it allows."""
        num = lambda v: N("num", v=v)

        def every(n):
            """λ_i in X_i ~ Exp(λ_i), when nothing has been said about it."""
            if n.k != "sym" or n.bold or n.sub is None or len(n.sub) != 1 or self.scope.get(self.plain(n.sub[0]), ("",))[0] != "idx" or self.get(self.key(n)) or self.family(n) or self.parent(n):
                return False
            fam = self.env.families.get(self.key(self.base(n)))
            return fam is None or fam.assume == "real=True" and not getattr(fam, "law", None)

        def all_of(n, assume, words):
            self.env.families[self.key(self.base(n))] = Def("family", ver=self.env.tick(), assume=assume)
            self.say(f"Every ${self.tex(n)}$ is taken to be {words}.")

        def positive(n):
            if n.k in ("paren", "neg") and n.k == "paren":
                positive(n.a)
            elif every(n):
                all_of(n, "positive=True", "positive")
            elif n.k == "pow" or n.k in ("mul", "frac", "div"):
                positive(n.a)
                if n.k != "pow":
                    positive(n.b)
            elif self.loose(n):
                k = self.key(n)
                d = Def("name", tex=self.tex(n), py=self.pyname(n), cell=self.cell, ver=self.env.tick(), now=True, member=None, assume="positive=True")
                d.line = f"{d.py} = sp.Symbol({self.tex(n)!r}, positive=True)"
                self.env.nodes[k], self.new[k] = n, d
                self.say(f"${self.tex(n)}$ is taken to be positive.")

        def inside(n, lo, hi, words):
            if every(n) and hi.k == "num":
                all_of(n, "positive=True, unit=True", words)
            elif self.loose(n):
                self.env.nodes[self.key(n)] = n
                saved, self.free = self.free, {}
                a, b = self.gen(lo), self.gen(hi)
                given, self.free = dict(self.free), saved
                self.ranged(n, [lo, hi], a, b, given, "(", ")", now=True)
                self.say(f"${self.tex(n)}$ is taken to be {words}.")
        def fact(n):
            """Test points keep n positive when that does not follow from one name."""
            m = n
            while m.k in ("paren", "pow"):
                m = m.a
            if m.k != "num" and not self.loose(m) and not self.has_random(m) and not any(e[0] == "idx" for e in self.scope.values()):
                self.facts.append(("given", n))
        for a in args if kind in ("exponential", "poisson", "gamma", "beta") else args[1:] if kind in ("normal", "moments") else args[-1:] if kind in ("bernoulli", "binomial") else []:
            fact(a)
            if kind in ("bernoulli", "binomial"):
                fact(N("add", op="-", a=num("1"), b=a))
        if kind == "uniform" and args[0].k == "num" and every(args[1]):
            return positive(args[1])
        if kind == "uniform" and args[0].k == "neg" and args[0].a.k == "sym" and self.key(args[0].a) == (self.key(args[1]) if args[1].k == "sym" else ""):
            return positive(args[1])                # Uniform(-θ, θ)
        if kind == "uniform" and (self.contains(args[0], self.key(args[1])) if args[1].k == "sym" else self.contains(args[1], self.key(args[0])) if args[0].k == "sym" else True):
            fact(N("add", op="-", a=args[1], b=args[0]))
            return
        if kind in ("exponential", "poisson", "gamma", "beta"):
            for a in args:
                positive(a)
        elif kind in ("normal", "moments"):
            positive(args[1])
        elif kind == "binomial" and self.loose(args[0]):
            self.env.nodes[self.key(args[0])] = args[0]
            self.whole_number(args[0], WHOLE)
        elif kind == "binomial" and args[0].k in ("add", "mul", "paren"):
            self.whole_limits(args[0])
            self.facts.append(("least", args[0]))
        if kind in ("bernoulli", "binomial"):
            inside(args[-1], num("0"), num("1"), "between 0 and 1")
        if kind == "uniform":
            a, b = args
            if self.loose(b):
                inside(b, a, N("const", v="oo"), f"greater than ${self.gen(a).tex}$")
            elif self.loose(a):
                inside(a, N("neg", a=N("const", v="oo")), b, f"less than ${self.gen(b).tex}$")

    def distribution(self, lhs, rhs, sim):
        """X ~ N(0, 1), and X_i ~ ... for an independent sample."""
        called = text(rhs, self.src).replace("\\left", "").replace("\\right", "").replace(" ", "") if rhs else ""
        if any(t.v in (r"\ldots", r"\dots", r"\cdots") for t in lhs):
            raise MathError("Write a whole sample with a letter as its subscript, as in X_i ∼ N(0, 1).")
        bar, on = given_bar(lhs), []
        if bar is not None:                         # X | Y ~ N(Y, 1), or X | Y = y ~ N(y, 1)
            for p in split(lhs[bar + 1:], {","})[0]:
                sides = split(p, {"="})[0]
                y = self.only_name(sides[0])
                if y.bold and self.is_random(y):
                    raise MathError(f"The distribution of a vector given another random vector is not supported yet. For the posterior in Bayesian regression, check its algebra as matrices: declare the names as fixed ones, without $\\sim$.")
                if not self.is_random(y) or y.bold or y.sub is not None and any(is_letter(t) for t in y.sub) and y.sub[0].v != "word":
                    raise MathError(f"After the bar I expect a random variable without a letter as its subscript. Declare ${self.tex(y)}$ first, as in ${self.tex(y)}\\sim\\mathcal{{N}}(0,1)$.")
                if len(sides) == 2:
                    v = self.only_name(sides[1])
                    if len(sides[1]) != 1 or self.get(self.key(v)):
                        raise MathError("Write the value after the bar as a new letter, as in X | Y = y ∼ N(y, 1), or write X | Y ∼ N(Y, 1).")
                    rhs = [q for t in rhs for q in (sides[0] if t.v == sides[1][0].v and t.bold == sides[1][0].bold else [t])]
                on.append(y)
            lhs = lhs[:bar]
        names = [self.only_name(p) for p in split(lhs, {","})[0] if p]
        if not names or not rhs:
            raise MathError("Write a distribution as X ∼ N(0, 1).")
        for n in names:
            fam = self.env.families.get(self.key(self.base(n))) if n.sub is not None and self.numbers(n) else None
            if getattr(fam, "law", None):
                raise MathError(f"${self.tex(n)}$ already belongs to the sample ${self.tex(self.base(n))}_i$. Use another letter.")
            if n.sub is not None and any(is_letter(t) for t in n.sub) and n.sub[0].v != "word" and (up := self.parent(n)) and getattr(self.get(up[0]), "declared", False):
                v = self.tex(up[1])
                raise MathError(f"${self.tex(n)}$ is an entry of ${v}$, which is declared above. For independent entries with mean 0 and variance 1, write ${v}\\sim\\mathcal{{N}}(\\mathbf{{0}},\\mathbf{{I}})$ or, for any distribution, ${v}\\sim(\\mathbf{{0}},\\mathbf{{I}})$. For a sample ${self.tex(n)}$, leave out the line that declares ${v}$.")
        p, args = Parser(rhs), []
        if rhs[0].v == "(":
            kind, args, shown = "moments", p.parens(), ""
            if len(args) != 2:
                raise MathError("X ∼ (μ, σ²) gives a mean and a variance.")
        else:
            m = p.name()
            shown = self.tex(m)
            if p.peek().v == "(":
                args = p.parens()
                kind = LAWS.get(m.base) if not m.bold and m.sub is None and not m.acc else None
                if kind is None:
                    raise MathError(f"I do not know the distribution ${shown}$. I know N, Bernoulli, Binomial, Poisson, Exponential, Uniform, Gamma, and Beta." + (made(m.base) or " For any distribution, write X ∼ P."))
            else:
                kind = "unknown"
                if made(m.base):
                    raise MathError(f"I do not know this distribution.{made(m.base)}")
                if m.sub is not None or m.bold or LAWS.get(m.base) and m.style:
                    raise MathError(f"I do not know the distribution ${shown}$ in this form. I know N, Bernoulli, Binomial, Poisson, Exponential, Uniform, Gamma, and Beta, with their parameters in brackets. For any distribution, write X ∼ P.")
        if p.i < len(rhs):
            raise MathError("I do not know how to read what follows the distribution.")
        for n in names:
            if n.sub is not None and any(is_letter(t) for t in n.sub) and n.sub[0].v != "word":
                self.renewed_family(n)
        want = {"normal": 2, "binomial": 2, "uniform": 2, "gamma": 2, "beta": 2, "moments": 2, "unknown": 0}.get(kind, 1)
        if len(args) != want:
            raise MathError(f"${shown}$ needs {want} parameter{'s' * (want != 1)}.")
        how = getattr(sim, "arg", None)
        iid = how in ("iid", "ind")
        index = next((self.plain(n.sub[0]) for n in names if n.sub is not None and len(n.sub) == 1 and is_letter(n.sub[0]) and not self.get(self.plain(n.sub[0]))), None)
        varies = bool(index) and any(self.contains(a, index) for a in args)
        if varies and how != "ind":                 # y_i ~ N(βx_i, σ²)
            call = self.src[:sim.pos] + "\\overset{\\mathrm{ind}}{\\sim}" + self.src[sim.end:]
            raise MathError(f"The distribution of ${self.tex(names[0])}$ changes with its subscript, so the draws are not identically distributed. Are they independent?", [{"label": "Yes, independent draws", "replace": call}])
        bind = [(index, ("idx", "ws.IDX"))] if varies else []
        with self.binding(*bind):
            self.presume(kind, args)
            es = [self.gen(a) for a in args]
        chance = [self.env.nodes[k] for k in self.free if k[:1] not in "#@" and self.is_random(self.env.nodes[k])]
        extra_ = [y for y in chance if self.key(y) not in {self.key(q) for q in on}]
        if extra_:
            xs = ", ".join(self.tex(y) for y in extra_)
            sure = bar is None and not any(is_letter(t) for y in extra_ if y.sub for t in y.sub)
            raise MathError(f"${xs}$ is random. Is this the distribution for a given value of ${xs}$?", [{"label": f"Yes, ${','.join(self.tex(n) for n in names)}\\mid {xs}$", "replace": f"{self.src[:sim.pos]}\\mid {xs}{self.src[sim.pos:]}"}] if sure else [])
        unused = [y for y in on if self.key(y) not in self.free]
        if unused:
            raise MathError(f"This distribution does not contain ${self.tex(unused[0])}$. If the two are independent, leave out the bar and add a line ${self.tex(names[0])}\\perp {self.tex(unused[0])}$.")
        if on and any(n.bold for n in names):
            raise MathError("A conditional distribution of a random vector is not supported yet.")
        cond = lambda g: f", given=[{', '.join(g.gen(y).whole() for y in on)}]" if on else ""
        given = dict(self.free)
        extra = [f"sp.Symbol({shown + '~'!r}, real=True)"] if kind == "unknown" else []      # X ~ P and Y ~ P have the same distribution
        extra2 = ["ws.IDX"] * (kind == "moments" and how == "ind")      # the same mean and variance, but perhaps not the same distribution
        make = lambda es: f"ws.law({', '.join([repr(kind)] + extra + [self.number(e, 'A parameter') for e in es] + extra2)}{cond(self)})"

        def redo(g, args):
            with g.binding(*bind):
                return f"ws.law({', '.join([repr(kind)] + extra + [g.number(g.gen(a), 'A parameter') for a in args] + extra2)}{cond(g)})"
        self.facts += [("least" if k == "limit" else k, f) for k, f, inside in self.conditions(args) if not inside]
        for i, (word, f) in enumerate(self.facts):
            saved = dict(self.free), dict(self.uses), dict(self.syms), dict(self.deps)
            self.free = {}
            e = self.gen(f)
            self.facts[i] = (word, f, {q: self.ver(q) for q in self.free})
            self.free, self.uses, self.syms, self.deps = saved
            if word == "given" and f.k != "sym" and not all((getattr(self.get(q), "assume", "") or "").find("positive") >= 0 for q in self.facts[i][2]):
                self.say(f"${e.tex}$ is taken to be positive.")
        singles, samples = [], []
        for n in names:
            k, py = self.key(n), self.pyname(n)
            self.renewed.add(self.tex(n) if n.sub is None or n.sub[0].v == "word" or not any(is_letter(t) for t in n.sub) else self.tex(self.base(n)) + "_i")
            if n.bold:
                self.random_vector(n, k, py, kind, args, es, given)
                singles.append(self.tex(n))
                continue
            if k in self.free:
                raise MathError(f"The distribution of ${self.tex(n)}$ cannot depend on ${self.tex(n)}$ itself.")
            self.env.nodes[k] = n
            if n.sub is not None and n.sub[0].v != "word" and any(is_letter(t) for t in n.sub):
                if len(n.sub) != 1:
                    raise MathError("Write a sample with one letter as its subscript, as in X_i ∼ N(0, 1).")
                if not iid:
                    call = self.src[:sim.pos] + "\\overset{\\mathrm{iid}}{\\sim}" + self.src[sim.end:]
                    raise MathError(f"Are the draws ${self.tex(n)}$ independent?", [{"label": "Yes, independent draws", "replace": call}])
                b = self.key(self.base(n))
                samples.append(self.tex(self.base(n)) + "_i")
                law = self.pyname(self.base(n)) + "_law"
                self.pre.append(f"{law} = {make(es)}")
                self.defines.append(law)

                def again(g, py, args=args):
                    return f"{py} = {redo(g, args)}"
                self.new["family:" + b] = Def("family", assume="real=True", law=law, py=law, cell=self.cell, free=given, uses=dict(self.uses), node=again, deps={law: self.cell}, called=called)
                continue
            line = f"{py} = ws.Random({self.tex(n)!r}, {make(es)})"
            self.pre.append(line)
            self.defines.append(py)

            def again(g, py, x=self.tex(n), args=args):
                return f"{py} = ws.Random({x!r}, {redo(g, args)})"
            self.new[k] = Def("name", py=py, tex=self.tex(n), cell=self.cell, line="", deps={py: self.cell}, free=given, uses=dict(self.uses), node=again, random=True, called=called)
            singles.append(self.tex(n))
        if iid:
            self.apart += [frozenset(singles + samples)] * (len(singles + samples) > 1)
        elif len(singles) > 1:
            self.say("These are not taken to be independent. To say that they are, write iid above ∼, or add a line with ⊥.")
        says = {"normal": "The second parameter is the variance.", "moments": "Only the mean and the variance are given.", "exponential": "The parameter is the rate, so the mean is 1 divided by it.", "gamma": "The parameters are the shape and the rate."}.get(kind)
        if any(n.bold for n in names):
            says = {"normal": "The second parameter is the covariance matrix.", "moments": "Only the mean and the covariance matrix are given."}.get(kind)
        if says:
            self.say(says)
        law = shown + (f"\\left({', '.join(e.tex for e in es)}\\right)" if es else "")
        return self.declared(f"{', '.join(map(self.tex, names))}{(chr(92) + 'mid ' + ', '.join(map(self.tex, on))) if on else ''}{f'\\overset{{\\mathrm{{{how}}}}}{{\\sim}}' if iid else '\\sim'} {law}")

    def random_vector(self, n, k, py, kind, args, es, given):
        x, d = self.tex(n), self.get(k)
        if kind not in ("normal", "moments"):
            raise MathError(f"For a random vector, give its mean and its covariance matrix, as in ${x}\\sim\\mathcal{{N}}(\\boldsymbol\\mu,\\boldsymbol\\Sigma)$.")
        if n.sub is not None and any(is_letter(t) for t in n.sub) and n.sub[0].v != "word":
            raise MathError("A sample of random vectors is not supported yet.")
        if not d and n.sub is None:                 # x ~ N(μ, Σ) has the size of μ or Σ
            dims = self.rows(args[0]) or self.rows(args[1])
            if dims:
                d = Def("value", declared=True, node=N("vector", bold=x, plain=self.entries(n), dims=[dims], sym=False, extra=""))
                self.env.nodes[k] = n
                self.say(f"${x}\\in\\mathbb{{R}}^{{{self.gen(dims).tex}}}$, from the parameters.")
        if not d or d.kind != "value" or not getattr(d, "declared", False):
            raise MathError(f"I need the size of ${x}$ first.", [{"label": f"${x}\\in\\mathbb{{R}}^{{{s}}}$", "insertBefore": f"{x}\\in\\mathbb{{R}}^{{{s}}}"} for s in ("n", "d")])
        if k in given:
            raise MathError(f"The distribution of ${x}$ cannot depend on ${x}$ itself.")
        size = d.node.base if d.node.k == "rvector" else d.node
        self.facts = [("semidefinite", args[1], {})] if args[1].k != "num" else []
        s = self.get(self.key(args[1])) if args[1].k == "sym" else None
        if s and getattr(s, "node", None) and s.node.k == "vector" and "definite" not in s.node.extra:
            self.say(f"${es[1].tex}$ is taken to be positive semidefinite.")
        node = N("rvector", bold=x, plain=self.entries(n), base=size, args=args)
        self.pre.append(f"{py} = {self.g_rvector(node).code}")
        self.defines.append(py)
        fam = self.kin(n)
        self.env.nodes[fam] = self.entries(n)
        free = {**given, **self.free, fam: self.ver(fam)}
        self.new[k] = Def("value", ty="m", py=py, cell=self.cell, tex=x, free=free, uses={**self.uses, **free}, member=None, declared=True, random=True, node=node)

    def rows(self, n):
        """How many rows n has, from a declaration above, or None."""
        if n.k == "paren":
            return self.rows(n.a)
        if n.k == "sym" and n.bold:
            d = self.get(self.key(n))
            if d and getattr(d, "declared", False) and d.node.k in ("vector", "rvector"):
                return (d.node.base if d.node.k == "rvector" else d.node).dims[0]
            return Parser(n.sub).full() if not d and n.base in ("I", "0", "1") and n.sub is not None and n.sub[0].v != "word" else None
        if n.k in ("add", "mul"):
            return self.rows(n.a) or self.rows(n.b)
        return None

    def g_rvector(self, n):
        a, b = (self.gen(x) for x in n.args)
        return E(f"ws.rvector({n.bold!r}, {n.plain!r}, {self.gen(n.base).code}, {a.whole()}, {b.whole()})", ATOM, "m", n.bold, ATOM)

    def only_name(self, toks):
        p = Parser(toks)
        if not toks or not (is_letter(toks[0]) or toks[0].bold or toks[0].v in (r"\hat", r"\widehat", r"\bar", r"\overline", r"\tilde", r"\mathcal", "word")):
            raise MathError("Only a name can stand here, such as X. Give an expression a name first, as in Z := X + Y.")
        n = p.name()
        if p.i < len(toks):
            raise MathError("Only a name can stand here, such as X. Give an expression a name first, as in Z := X + Y.")
        return n

    def independence(self, parts):
        names = [self.only_name(q) for p in parts if p for q in split(p, {","})[0]]
        for n in names:
            if not self.is_random(n) and not self.is_sample(n):
                raise MathError(f"${self.tex(n)}$ is not a random variable yet. Give it a distribution first, as in X ∼ N(0, 1) or X ∼ P.")
        one = next((n for n in names if self.key(n) not in self.env.defs and self.numbers(n)), None)
        if one is not None:
            x, y = self.tex(one), self.tex(self.base(one)) + "_i"
            raise MathError(f"${x}$ is one draw of a sample, and I can record independence only for the whole sample.", [{"label": f"Every ${y}$", "replace": self.src.replace(x, y).replace(x.replace("{", "").replace("}", ""), y)}])
        xs = [self.tex(self.base(n)) + "_i" if self.key(n) not in self.env.defs else self.tex(n) for n in names]
        for n in names:                             # results found before this line can use the independence too
            if self.key(n) in self.env.defs:
                d = self.new[self.key(n)] = copy.copy(self.env.defs[self.key(n)])
                d.ver = self.env.tick()
        if len(set(xs)) < len(xs):
            raise MathError("A variable is not independent of itself. Each one can appear once.")
        self.apart.append(frozenset(xs))
        return self.declared("\\perp ".join(map(self.tex, names)))

    def is_random(self, n):
        d = self.get(self.key(n)) if n.k == "sym" else None
        f = self.env.families.get(self.key(self.base(n))) if n.sub is not None else None
        return bool(getattr(d, "random", False) or getattr(f, "law", None))

    def is_sample(self, n):
        return n.sub is None and bool(getattr(self.env.families.get(self.key(n)), "law", None))

    def g_moment(self, n):
        saved, self.free, bound, self.bound = self.free, {}, self.bound, set()
        try:
            args = [self.gen(a) for a in n.args]
            on, ontex, inner = [], [], dict(self.free)
            for y in getattr(n, "on", None) or []:
                y, v = (y.sides if y.k == "eq" else (y, None))
                d = self.get(self.key(y))
                if y.sub is not None and any(is_letter(t) for t in y.sub) and y.sub[0].v != "word" or y.bold:
                    raise MathError("After the bar I expect single random variables, such as $Y$ or $Y=y$, without a letter as their subscript.")
                if not self.is_random(y) and d and d.kind != "name":
                    raise MathError(f"After the bar I can take only variables declared with $\\sim$, and ${self.tex(y)}$ is defined as an expression.")
                if not self.is_random(y):
                    raise MathError(f"Is ${self.tex(y)}$ random? Declare it first, as in ${self.tex(y)}\\sim\\mathcal{{N}}(\\mu,\\sigma^2)$.", [] if d and d.kind != "name" else [{"label": f"${self.tex(y)}$ is random, with any distribution", "insertBefore": f"{self.tex(y)}\\sim Q"}])
                e = self.gen(y)
                w = self.gen(v) if v is not None else None
                on.append(f"({e.whole()}, {self.number(w, 'The value of a random variable')})" if w else e.whole())
                ontex.append(e.tex + (f"={w.tex}" if w else ""))
            free, here = self.free, {k for k in self.bound if k in self.scope}
        finally:
            self.free, self.bound = {**saved, **self.free}, bound | self.bound
        if len(args) != (2 if n.op == "Cov" else 1):
            raise MathError(f"{n.op} takes {'two arguments' if n.op == 'Cov' else 'one argument'}.")
        free = {k: v for k, v in free.items() if not k.startswith("@")}
        rv = [k for k in free if k in inner and (getattr(self.env.families.get(k[1:]), "law", None) if k.startswith("#") else self.is_random(self.env.nodes[k]))]
        given = {q for k in rv for q in (self.env.families[k[1:]] if k.startswith("#") else self.get(k)).free} if all(k.startswith("#") or self.get(k) for k in rv) else set()
        maybe = [self.env.nodes[k] for k in free if k not in given and not k.startswith("#") and self.ver(k) == 0 and not self.is_random(self.env.nodes[k]) and self.env.nodes[k].base[:1].isupper()]
        if maybe or not rv:
            n0 = maybe[0] if maybe else next((self.env.nodes[k] for k in free if not k.startswith("#") and self.ver(k) == 0), None)
            if n0 is None:
                raise MathError("Nothing inside these brackets is random. Declare a random variable first, as in X ∼ N(0, 1) or X ∼ P.")
            x = self.tex(n0)
            if more := self.statistic(n0):
                raise MathError(f"Define ${x}$ first.", more)
            raise MathError(f"Is ${x}$ random? Declare it first, as in ${x}\\sim\\mathcal{{N}}(\\mu,\\sigma^2)$.", [
                {"label": f"${x}$ is random, with any distribution", "insertBefore": f"{x}\\sim P"}, {"label": f"${x}$ is a constant", "insertBefore": f"{x}\\in\\mathbb{{R}}"}])
        if getattr(n, "under", None):
            self.averaged(n.under, rv)
        pairs = sorted(tuple(sorted(p)) for p in self.env.apart)
        f = {"E": "expect", "Var": "var", "Cov": "cov"}[n.op]
        inside = [e[1] for e in self.scope.values() if e[0] == "var"]
        put = f", {{{', '.join(f'{self.tex(self.env.nodes[k])!r}: {self.scope[k][1]}' for k in sorted(here))}}}" if here else ""
        code = f"ws.{f}({', '.join(f'ws.under({a.whole()}{put})' if put else a.whole() for a in args)}{f', apart={pairs!r}' if pairs else ''}{f', given=[{chr(44).join(inside)}]' if inside else ''}{f', on=[{chr(44).join(on)}]' if on else ''})"
        return E(code, ATOM, "m" if any(a.ty == "m" for a in args) else "s", f"\\operatorname{{{n.op}}}\\left[{', '.join(a.tex for a in args)}{(chr(92) + 'mid ' + ', '.join(ontex)) if on else ''}\\right]", ATOM)

    def averaged(self, under, rv):
        """E_X[...], E_q[...], and E_{X∼q}[...] name what the average is over. That has to be the only random variable inside."""
        sides, seps = split(under, {r"\sim"})
        words = [text(p, self.src).replace("\\left", "").replace("\\right", "").replace(" ", "") for p in sides if p]
        shown = text(under, self.src) if under else ""
        if len(rv) != 1 or len(sides) > 2 or len(words) != len(sides):
            raise MathError(f"The subscript of an expected value works only when one random variable is inside. Without the subscript, the average is over all of them. To hold some fixed, write $\\operatorname{{E}}[\\ldots\\mid Y]$.")
        k = rv[0]
        d = self.env.families.get(k[1:]) if k.startswith("#") else self.get(k)
        name = self.env.nodes[k] if k.startswith("#") else self.tex(self.env.nodes[k])
        same = lambda p: bare(p) and self.key(self.base(q) if k.startswith("#") else q) == (k[1:] if k.startswith("#") else k) if (q := Parser(p).name() if bare(p) else None) else False
        law = getattr(d, "called", None)
        if not (same(sides[0]) and (len(sides) == 1 or words[1] == law) or len(sides) == 1 and words[0] == law):
            raise MathError(f"The random variable inside is ${name}$, and this subscript says ${shown}$. Declare the distribution on a line of its own, as in $X\\sim q$, and write $\\operatorname{{E}}[\\ldots]$, $\\operatorname{{E}}_X[\\ldots]$, or $\\operatorname{{E}}_q[\\ldots]$.")

    def statistic(self, n):
        """What to define when X̄ or S² appears after X_i ∼ ... and has no definition."""
        x, names = self.tex(n), [self.env.nodes[k] for k in self.env.nodes if isinstance(self.env.nodes[k], N) and self.env.nodes[k].k == "sym" and self.is_sample(self.base(self.env.nodes[k]))]
        bases = {self.tex(self.base(q)): self.base(q) for q in names}
        if n.acc == "bar" and (n.sub is None or self.tex(n).endswith("_{n}")):
            y = self.tex(self.base(n).but(acc=None))
            if y in bases:
                mean = f"{x}:=\\frac{{1}}{{n}}\\sum_{{i=1}}^{{n}}{y}_i"
                return [{"label": f"${mean}$", "insertBefore": mean}]
        if n.base == "S" and n.sub is None and not n.acc and not n.bold and len(bases) == 1:
            y = next(iter(bases))
            m = f"\\bar{{{y}}}:=\\frac{{1}}{{n}}\\sum_{{i=1}}^{{n}}{y}_i,\\;S^2:=\\frac{{1}}{{n-1}}\\sum_{{i=1}}^{{n}}\\left({y}_i-\\bar{{{y}}}\\right)^2"
            return [{"label": f"${m}$", "insertBefore": m}]
        return []

    def g_prob(self, n):
        bound, self.bound = self.bound, set()
        try:
            groups = [[[self.gen(a) for a in e.sides] for e in es] for es in (n.events, n.on)]
            here = {k for k in self.bound if k in self.scope}
        finally:
            self.bound = bound | self.bound
        put = f", {{{', '.join(f'{self.tex(self.env.nodes[k])!r}: {self.scope[k][1]}' for k in sorted(here))}}}" if here else ""      # G(θ) := P(X > 1) has to see the new θ
        if any(e.ty not in ("s", "m") or e.ty == "m" and a.k not in ("mul", "add", "neg", "paren") for g, h in zip(groups, (n.events, n.on)) for es, q in zip(g, h) for e, a in zip(es, q.sides)):
            raise MathError("An event compares numbers, not vectors.")
        groups = [[[e if e.ty == "s" else E(self.number(e, "Each side of an event"), ATOM, "s", e.tex, ATOM) for e in es] for es in g] for g in groups]
        used = [self.env.nodes[k] for k in self.free if k[:1] not in "#@" and k in self.env.nodes and self.ver(k) == 0 and not self.is_random(self.env.nodes[k]) and self.env.nodes[k].base[:1].isupper() and self.env.nodes[k].base != "B"]
        if used and not any(self.is_random(self.env.nodes[k]) for k in self.free if k[:1] not in "#@" and k in self.env.nodes):
            x = self.tex(used[0])
            raise MathError(f"Is ${x}$ random? Declare it first, as in ${x}\\sim\\mathcal{{N}}(\\mu,\\sigma^2)$.")
        pairs = sorted(tuple(sorted(p)) for p in self.env.apart)
        inside = [e[1] for e in self.scope.values() if e[0] == "var"]
        show = {"<=": "\\leq ", ">=": "\\geq "}
        code = lambda es, rels: f"[{', '.join(f'ws.under({e.whole()}{put})' if put else e.whole() for e in es)}], {rels!r}"
        read = lambda es, rels: es[0].tex + "".join(show.get(r, r) + e.tex for r, e in zip(rels, es[1:]))
        first, *more = [code(es, e.rels) for es, e in zip(groups[0], n.events)]
        on = [code(es, e.rels) for es, e in zip(groups[1], n.on)]
        extra = "".join(f", {word}=[{', '.join(f'({c})' for c in cs)}]" for word, cs in (("more", more), ("on", on)) if cs) + (", union=True" if n.union else "")
        needs = []                                  # what is under a root or in a logarithm, in case it cancels
        if not inside and not here:
            for kind, f, sums in self.conditions([s for es in (n.events, n.on) for e in es for s in e.sides]):
                if kind == "least" and not sums:
                    try:
                        needs.append(self.gen(f).whole())
                    except MathError:
                        pass
        out = f"ws.prob({first}{extra}{f', apart={pairs!r}' if pairs else ''}{f', given=[{chr(44).join(inside)}]' if inside else ''}{f', needs=[{chr(44).join(needs)}]' if needs else ''})"
        tex = ("\\cup " if n.union else ",\\,").join(read(es, e.rels) for es, e in zip(groups[0], n.events))
        return E(out, ATOM, "s", "P\\left(" + tex + ("\\mid " + ",\\,".join(read(es, e.rels) for es, e in zip(groups[1], n.on)) if on else "") + "\\right)", ATOM)

    def declared(self, reading):
        r = self.done(None, reading, "decl", None)
        r["kind"] = "decl"
        return r

    def declare_function(self, lhs, rhs):
        n = Parser(lhs).name()
        arrow, seps = split(rhs, {r"\to"})
        if len(seps) != 1 or not arrow[0] or arrow[0][0].v != "bb" or [t.arg for t in arrow[1]] != ["R"] or arrow[0][0].arg != "R":
            raise MathError("Declare an unknown function as f : ℝ → ℝ.")
        k = "".join(t.v for t in arrow[0][2:] if t.v not in "{}") or "1"
        if not k.isdigit() or not 0 < int(k) < 9:
            raise MathError("The number of arguments must be a number.")
        self.env.nodes[self.key(n)] = n
        self.new[self.key(n)] = Def("unknown", n=int(k), cell=self.cell, py=self.pyname(n), tex=self.tex(n), key=self.key(n))
        return self.declared(f"{self.tex(n)}:\\mathbb{{R}}{'^{' + k + '}' if k != '1' else ''}\\to\\mathbb{{R}}")

    def done(self, code, tex, ty, node):
        name = self.labels(self.cell)
        lines = list(self.pre)
        if code is not None:
            lines.append(f"{name} = {code}")
            self.defines.append(name)
        return dict(code="\n".join(lines), syms=self.syms, reading=tex, ty=ty, free=self.free, uses=self.uses, node=node, defines=self.defines,
                    deps={p: c for p, c in self.deps.items() if c != self.cell}, maybe={p: c for p, c in self.maybe.items() if c != self.cell and p not in self.deps}, kind="value" if code is not None else "decl", notes=self.notes)


class Reader(Gen):
    """Writes the reading only."""
    def subst(self, n):
        return n, None

    def g_sym(self, n):
        d = self.get(self.key(n))
        if d and d.kind in ("func", "unknown") and self.key(n) not in self.scope:
            raise MathError(f"${self.tex(n)}$ is a function, so it needs an argument.")
        return E("", ATOM, "m" if n.bold else d.ty if d else "s", self.tex(n), ATOM)

    def val(self, d):
        return ""

    def whole_limits(self, n):
        pass

    def body_of(self, n, vs):
        return self.gen(n)

    def g_moment(self, n):
        return E("", ATOM, "s", f"\\operatorname{{{n.op}}}\\left[{', '.join(self.gen(a).tex for a in n.args)}\\right]", ATOM)

    def indexed(self, n, letter):
        return False


def bare(toks):
    """True when the tokens are a single name."""
    p = Parser(toks)
    try:
        p.name()
        return bool(toks) and p.i == len(toks) and (is_letter(toks[0]) or toks[0].bold or toks[0].v in ("word", r"\hat", r"\widehat", r"\bar", r"\tilde", r"\dot", r"\vec", r"\mathcal"))
    except MathError:
        return False


def text(toks, src):
    return src[toks[0].pos:toks[-1].end]


def unwrap(toks):
    """(a, b) -> a, b"""
    if toks and toks[0].v == "(" and toks[-1].v == ")" and Parser(toks).close() == len(toks) - 1 and split(toks[1:-1], {","})[1]:
        return toks[1:-1]
    return toks


def statements(src):
    """Split a line such as  a := 1, b := 2; x, y in R  into its statements: (tokens, whether a semicolon follows, which hides the results before it)."""
    chunks, ends = split(lex(src), {";"})
    return [(st, i < len(ends)) for i, chunk in enumerate(chunks) if chunk for st in listed(chunk, src)]


TAKEN = ("let", "assume", "suppose", "given", "where", "with", "assume that", "suppose that", "given that")
LINKS = ("so", "then", "thus", "hence", "therefore", "and", "but", "also", "now", "i.e.", "so that", "it follows that")


def opening(toks, lead):
    """(tokens, whether they are an assumption) for a line such as Let x > 0. It is read as the declaration or the definition that says the same."""
    word = re.sub(r"\\[;,: ]|~", " ", toks[0].arg or "").strip(" ,").lower() if toks and toks[0].v == "word" else ""
    if len(toks) > 1 and word in TAKEN:
        lead, toks = True, toks[1:]
    elif len(toks) > 1 and word in LINKS:
        toks = toks[1:]
    elif len(toks) > 1 and word in ("if", "for", "when", "since", "for all", "for every"):
        raise MathError("Put a condition on a line of its own above, such as $x>0$ or $n\\in\\mathbb{N}$. It then holds from there on.")
    if not lead or split(toks, {":=", r"\sim", r"\in", r"\perp", ":"})[1]:
        return toks, lead
    parts, seps = relations(toks)
    rel = [s.v for s in seps]
    at = lambda v: Tok(v, seps[0].pos, seps[0].end)
    if rel == ["="] and parts[0] and parts[1]:
        return [*parts[0], at(":="), *parts[1]], lead
    if rel and all(r in ("<", r"\leq") for r in rel) or rel and all(r in (">", r"\geq") for r in rel):
        up = rel[0] in ("<", r"\leq")
        ps, rs = (parts, rel) if up else (parts[::-1], rel[::-1])
        i = next((i for i, p in enumerate(ps) if p and bare(p)), None)
        if i is not None and len(ps) == 2 and i == 1 and [t.v for t in ps[0]] == ["0"]:
            return [*ps[1], at(r"\in"), *lex(r"\mathbb{R}_{>0}" if rs[0] in "<>" else r"\mathbb{R}_{\geq0}")], lead
        if i is not None and (len(ps) == 2 or len(ps) == 3 and i == 1):
            low = ("(" if rs[i - 1] in "<>" else "[", ps[i - 1]) if i > 0 else ("(", lex(r"-\infty"))
            top = (")" if rs[i] in "<>" else "]", ps[i + 1]) if i + 1 < len(ps) else (")", lex(r"\infty"))
            return [*ps[i], at(r"\in"), at(low[0]), *low[1], at(","), *top[1], at(top[0])], lead
    raise MathError("I can take on facts such as $x>0$, $0<p<1$, $n\\in\\mathbb{N}$, $X\\sim\\mathcal{N}(0,1)$, $a=3$, $\\sum_{k=1}^{K}\\pi_k=1$, and $\\lVert\\mathbf{u}\\rVert=1$. This one has another form.")


def listed(toks, src):
    """The statements in a comma-separated list."""
    if any(t.v in (r"\ldots", r"\dots", r"\cdots") for t in toks) and any(t.v == r"\sim" for t in toks):
        raise MathError("Write a whole sample with a letter as its subscript, as in X_i ∼ N(0, 1).")
    sides, assigns = split(toks, {":="})
    if len(assigns) == 1:                                            # (a, b) := (1, 2)
        lhs, rhs = unwrap(sides[0]), unwrap(sides[1])
        names, values = split(lhs, {","})[0], split(rhs, {","})[0]
        if len(names) > 1 and all(map(bare, names)):
            if len(values) == 1 and values[0]:
                chain = ":=".join(text(n, src) for n in names)
                raise MathError("There are several names but one value.", [
                    {"label": "Give them all this value", "replace": f"{chain}:={text(values[0], src)}"}])
            if len(values) != len(names) or not all(values):
                raise MathError(f"There are {len(names)} names but {sum(map(bool, values))} values.")
            g = Gen(Env(), "", str, src)
            left = {g.key(Parser(n).name()) for n in names}
            for v in values:
                q = Gen(Env(), "", str, src)
                q.scan(Parser(v).full())
                if q.bare & left:
                    raise MathError("A value here uses one of the names being defined. Put these on separate lines, so the order is clear.")
            return [n + [assigns[0]] + v for n, v in zip(names, values)]
    parts, commas = split(toks, {","})
    if commas and not parts[-1]:
        parts.pop()
    if any(not p for p in parts):
        raise MathError("There is an empty place next to a comma.") if commas else MathError("")
    for a, b in zip(parts, parts[1:]):
        if digit(a[-1].v) and len(b) == 3 and all(digit(t.v) for t in b):
            raise MathError("Is this comma inside a number? Write 1000 rather than 1,000.")
    out, wait = [], []
    for i, p in enumerate(parts):
        ops = {t.v for t in split(p, {":=", r"\in", ":", r"\sim"})[1]}
        if not ops and bare(p):
            nxt = next((o for q in parts[i + 1:] for o in [{t.v for t in split(q, {":=", r"\in", ":", r"\sim"})[1]}] if o or not bare(q)), set())
            if nxt & {r"\in", r"\sim"}:
                wait += p + [Tok(",", p[-1].end, p[-1].end)]
                continue
            if ":=" in nxt:
                raise MathError(f"${text(p, src)}$ has no value here. Write := after each name, or put the names first and then the values, as in a, b := 1, 2.")
        sides = split(p, {":="})[0]
        if len(sides) > 2 and all(map(bare, sides[:-1])):            # a := b := 0
            eq = split(p, {":="})[1][0]
            out += [n + [eq] + sides[-1] for n in sides[:-1]]
        else:
            out.append(wait + p)
        wait = []
    return out


def intended(env, pid, labels, src):
    """The names that a line with an error was to define, as (key, name). Without them, b would be taken for a free letter after b := √ with an empty root."""
    lines, out = [], {}
    try:
        lines = [opening(t, False)[0] for t, _ in statements(re.sub(r"\\placeholder\{[^{}]*\}", "0", src))]
    except Exception:
        for i, chunk in enumerate(src.split(":=")[:-1]):        # what stands before each :=, for the later ones without the value of the one before
            for piece in (chunk, re.split("[,;]", chunk)[-1])[::-1 if i else 1]:
                try:
                    ts = lex(piece)
                    lines.append((ts[1:] if len(ts) > 1 and ts[0].v == "word" else ts) + [Tok(":=", 0, 0)])
                    break
                except Exception:
                    pass
    for t in lines:
        try:
            out.update(Gen(env, pid, labels, src, t).defined() if any(x.v == ":=" for x in t) else {})
        except Exception:
            pass
    return list(out.items())


@contextmanager
def contained(cell, c, env, labels):
    """Whatever goes wrong while one line is read stays with that line: it gets an error, and what it began to define has no meaning below."""
    before, families = dict(env.defs), dict(env.families)
    try:
        yield
    except Exception as err:
        cell.pop("num", None)
        cell["parts"] = [problem(err, c["id"], c["latex"])]
        env.prev, env.families = None, families
        for k, d in env.defs.items():
            if before.get(k) is not d:
                env.defs[k] = Def("broken", ver=env.tick(), cell=c["id"], tex=getattr(d, "tex", "") or k, uses={}, free={})
        for k, x in intended(env, c["id"], labels, c["latex"]):
            env.defs[k] = Def("broken", ver=env.tick(), cell=c["id"], tex=x, uses={}, free={})


def compile_sheet(cells, labels, extra=None):
    """cells: [{id, latex}]. labels(id) -> Python name for that line's result. Returns one record per cell, each with its parts.
    A part's code is complete on its own (given its deps); short leaves out names that the code above already made.
    extra(env, id, labels, source, tokens, part) is kept with a part. It sees what the lines above it have established."""
    env, out, num = Env(), [], 0
    for c in cells:
        cell = dict(id=c["id"], parts=[])
        out.append(cell)
        with contained(cell, c, env, labels):
            try:
                stmts = statements(c["latex"]) if c["latex"].strip() else []
            except Exception as err:
                cell["parts"].append(problem(err, c["id"], c["latex"]))
                env.prev = None
                for k, x in intended(env, c["id"], labels, c["latex"]):
                    env.defs[k] = Def("broken", ver=env.tick(), cell=c["id"], tex=x, uses={}, free={})
                continue
            many, lead, turned = len(stmts) > 1, False, []
            for i, (toks, hide) in enumerate(stmts):
                pid = f"{c['id']}.{i}" if many else c["id"]
                try:
                    toks, lead = opening(toks, lead)
                except Exception as err:
                    cell["parts"].append(problem(err, pid, c["latex"]))
                    env.prev = None
                    for k, x in intended(env, pid, labels, c["latex"]) if len(stmts) == 1 else ():
                        env.defs[k] = Def("broken", ver=env.tick(), cell=pid, tex=x, uses={}, free={})
                    continue
                g = Gen(env, pid, labels, c["latex"], toks)
                before = dict(env.families)
                try:
                    if many and toks[0].v in ("=", r"\approx", "<", ">"):
                        raise MathError("A line that starts with = must be on its own.")
                    r = g.run()
                    if set(env.families) != set(before):    # the line itself showed that x_i is indexed, so read it again knowing that
                        g = Gen(env, pid, labels, c["latex"], toks)
                        r = g.run()
                except Exception as err:
                    r = problem(err, pid, c["latex"])
                    env.prev, env.families = None, before
                    for k, x in g.defined():
                        env.defs[k] = Def("broken", ver=env.tick(), cell=pid, tex=x, uses={}, free={})
                if "error" not in r:
                    if extra:
                        r["extra"] = extra(env, pid, labels, c["latex"], toks, r)
                    for k in g.fresh:
                        if k in env.defs and env.defs[k].kind == "broken":
                            del env.defs[k]
                    for k, d in g.new.items():
                        if not d.ver:
                            d.ver = env.tick()
                        if d.kind == "name" and (getattr(d, "assume", "") or "") not in ("", "real=True"):
                            env.sets[d.ver] = d.assume
                        if k.startswith("family:"):
                            env.families[k[7:]] = d
                        else:
                            env.defs[k] = d
                            if d.kind in ("value", "func"):
                                d.uses.pop(k, None)
                    env.auto.update(g.auto)
                    owner = {k: g.ver(k) for q, d in g.new.items() if getattr(d, "random", False) or getattr(d, "law", None) or str(getattr(d, "assume", "")).startswith("in ") for k in ["#" + q[7:] if q.startswith("family:") else q]}
                    env.facts += [(*f, owner) for f in g.facts if len(f) == 3]
                    env.facts += [(f[0], f[1], {k: g.ver(k) for k in f[2]}, {f[3]}) for f in g.facts if len(f) == 4]
                    env.apart = {y for y in (x - g.renewed for x in env.apart) if len(y) > 1} | set(g.apart)      # a new X is not known to be independent of anything
                    r["short"] = "\n".join(env.fresh_lines(r["syms"], r["defines"]) + ([r["code"]] if r["code"] else []))
                    r["code"] = "\n".join([l for l in r["syms"].values() if l] + ([r["code"]] if r["code"] else []))
                    if r["kind"] == "value" and not many:
                        num += 1
                        cell["num"] = num
                        env.labels[pid] = Def("value", ty=r["ty"], py=labels(pid), cell=pid, tex=f"({num})", node=r["node"], ver=env.tick(), free=dict(r["free"]),
                                              uses={**r["uses"], **{q: g.ver(q) for q in r["free"] if q not in r["uses"]}}, member=None)
                        env.prev = (pid, r["ty"])
                        env.said = r.get("end") if r["ty"] == "eq" else r.get("rhs") or r["reading"]      # the side that a line starting with = continues
                    elif many:
                        env.prev = None
                turned += [t for t in toks if t.after is not None and not any(t is x for x in g.powers) and (any(t is x for x in g.turned) or bold_letter(t.after))]
                r["id"] = pid
                r["quiet"] = hide and r.get("kind") == "value" and r["ty"] not in ("eq", "plot")      # a verdict is never hidden, and neither is a plot
                cell["parts"].append(r)
            if (top := with_top(c["latex"], turned)) != c["latex"]:
                cell["top"] = top
            ask = [ch for r in cell["parts"] for ch in r.get("choices", []) if "define" in ch]
            if len(ask) > 1:
                src = c["latex"]
                for a, b in sorted((ch["define"] for ch in ask), reverse=True):
                    src = src[:a] + ":=" + src[b:]
                for r in cell["parts"]:
                    r["choices"] = [ch for ch in r.get("choices", []) if "define" not in ch]
                next(r for r in cell["parts"] if "error" in r)["choices"].insert(0, {"label": "Define all of these", "replace": src})
    return out


def bold_letter(n):
    """Is this a vector or a matrix by its look alone? A line such as z_i := w^T x_i is computed only when it is used."""
    return n.k == "sym" and bool(n.bold) or n.k in ("paren", "neg", "add") and isinstance(getattr(n, "a", None), N) and bold_letter(n.a)


def with_top(src, turned):
    """The line with every transpose written as ^{\\top}, however it was typed: T, \\mathsf{T}, \\intercal. An exponent T of a number stays."""
    for t in sorted(turned, key=lambda t: t.pos, reverse=True):
        if src[t.pos:t.end] != r"\top":
            src = src[:t.pos] + (r"{\top}" if src[:t.pos].rstrip().endswith("^") else r"\top") + (" " if src[t.end:t.end + 1].isalpha() and not src[:t.pos].rstrip().endswith("^") else "") + src[t.end:]
    return re.sub(r"\\(?:mathbf|boldsymbol|bm|mathit)\{\\top\}", r"{\\top}", src).replace(r"{{\top}}", r"{\top}")


def problem(err, pid, src=""):
    if isinstance(err, MathError):
        for ch in err.choices:
            if "cut" in ch:
                ch["cuts"] = [(*ch.pop("cut"), ch.pop("put"))]
            if "cuts" in ch:
                ch["replace"] = src
                for a, b, put in sorted(ch.pop("cuts"), reverse=True):
                    ch["replace"] = ch["replace"][:a] + put + ch["replace"][b:]
        return dict(id=pid, error=str(err), choices=err.choices)
    if isinstance(err, RecursionError):
        return dict(id=pid, error="This formula is nested too deeply.", choices=[])
    return dict(id=pid, error=f"I could not read this line. This is a mistake in Sycamore ({type(err).__name__}: {str(err)[:80]}).", choices=[])
