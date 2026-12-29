"""Writes a line again with numbers in place of the names that stand for numbers, before anything is worked out.
This is for reading only: it runs next to a line, on copies, and never takes part in a result."""
import copy
import re
from contextlib import contextmanager
import sympy as sp
from sympy.core.function import AppliedUndef
from .codegen import ADD, ATOM, E, Gen, MUL, POW, SCALARF
from .latex import N, is_letter

TERMS, LONG, SIDE = 8, 400, 6                       # the most terms a sum is written out with, characters in a formula, and rows or columns in a matrix
OPEN_KINDS = {"num", "const", "paren", "sym", "neg", "add", "mul", "div", "pow", "hpow", "sqrt", "T", "fact", "abs", "norm", "call", "juxt", "sum", "int", "matrix", "entry", "hole", "eq", "ref", "last"}
SLOT = re.compile(r"\\slot\{(\d+)\}")


class Hidden(Exception):
    """This cannot be written out."""


class Substituted(Gen):
    """A name with a value becomes \\slot{i}, and slots[i] is (code for its value, the name, how its value was typed)."""
    def __init__(self, env, cell, labels, src, toks):
        env = copy.copy(env)
        for k, v in list(vars(env).items()):
            if isinstance(v, (dict, list, set)):
                setattr(env, k, copy.copy(v))
        super().__init__(env, cell, labels, src, toks)
        self.slots, self.given, self.fixed, self.written = [], {}, [], False

    @contextmanager
    def writing(self, body, *entries):
        """Within this block, body is written out for certain values of its variables. That only works when the formula shows where they go:
        R(θ) := E[X²] does not, because θ is in the distribution of X."""
        def plain(n):
            if isinstance(n, (list, tuple)):
                return all(map(plain, n))
            return not isinstance(n, N) or n.k in OPEN_KINDS and (n.k != "call" or n.f in SCALARF or n.f in ("softmax", "relu")) and all(plain(v) for a, v in vars(n).items() if a not in ("k", "src", "sub"))
        if not plain(body):
            raise Hidden
        had, was = len(self.slots), dict(self.given)
        self.fixed.append({k for k, _ in entries})
        try:
            with self.binding(*entries):
                yield
        except Exception:
            del self.slots[had:]
            raise
        finally:
            self.fixed.pop()
            self.given = was

    def visible(self, d):
        """A name whose own definition uses one of these variables hides it."""
        if any(k in q for q in self.fixed for k in (*d.uses, *d.free)):
            raise Hidden

    def slot(self, e, typed=None):
        if e.code.startswith("ws.Flex") or any(re.search(rf"\b{re.escape(v)}\b", e.code) for v in self.lambdas):      # it changes with the variable of a sum or an integral
            return e
        self.slots.append((e.whole(), e.tex, typed))
        return E(e.code, e.prec, e.ty, f"\\slot{{{len(self.slots) - 1}}}", ATOM, e.isint, e.val)

    # ---- names
    def g_sym(self, n):
        k = self.key(n)
        if k in self.given and self.scope.get(k) == self.given[k][0]:
            return self.given[k][1]
        e = super().g_sym(n)
        m, idx = self.subst(n)
        k = self.key(m)
        if idx or k in self.scope:
            if any(self.plain(t) in q for q in self.fixed for t in (n.sub or ()) if is_letter(t)):      # S_{ij} for j = 1, where i is a letter
                raise Hidden
            return e
        if d := self.get(k):
            self.visible(d)
            return self.slot(e, self.typed(d)) if d.kind == "value" and not getattr(d, "declared", False) else e
        if self.numbers(m):
            up, row = self.parent(m), self.row(m)
            d = self.get(up[0]) if up else self.get(self.key(row[0])) if row else self.auto.get(k) or self.env.auto.get(k)
            if d:
                self.visible(d)
            if d and d.kind == "value" and not getattr(d, "declared", False):
                return self.slot(e, "." if self.decimal(d) else None)
        return e

    def g_ref(self, n):
        return self.slot(super().g_ref(n), "." if self.decimal(self.env.labels[n.id]) else None)

    def g_last(self, n):
        e = Gen.g_ref(self, n)
        return self.slot(E(e.code + ".sides[-1]" * n.eq, ATOM, "m" if n.eq else e.ty, e.tex, ATOM), "." if self.decimal(self.env.labels[n.id]) else None)

    def typed(self, d):
        """0.9 and 10^{-8} are shown as they were typed. "." says that decimals led to this value."""
        n = d.node
        while isinstance(n, N) and n.k == "paren":
            n = n.a
        ten = lambda n: n.k == "pow" and n.a.k == "num" and n.a.v == "10" and (n.b.a if n.b.k == "neg" else n.b).k == "num"
        num = lambda n: n.k == "num" or n.k == "neg" and n.a.k == "num"
        if isinstance(n, N) and (ten(n) or n.k == "mul" and num(n.a) and ten(n.b)):
            e = Gen.gen(self, n)
            return e.tex, "pow" if ten(n) else "mul"
        return "." if self.decimal(d) else None

    def decimal(self, d, seen=()):
        def walk(n):
            if isinstance(n, (list, tuple)):
                return any(map(walk, n))
            return isinstance(n, N) and (n.k == "num" and "." in n.v or any(walk(v) for a, v in vars(n).items() if a not in ("k", "src", "sub")))
        if getattr(d, "dec", None) is None:
            d.dec = False                           # a rule can use itself
            d.dec = walk(d.node) or any(self.decimal(q) for k in d.uses if (q := self.env.defs.get(k) or self.env.auto.get(k) or self.auto.get(k)) or (q := self.env.defs.get("rule:" + k[1:] if k.startswith("#") else "")))
        return d.dec

    # ---- sums and functions are written out
    def g_sum(self, n):
        e = super().g_sum(n)
        lo, hi = self.limits(n.lo, n.hi)
        if e.ty != "s" or lo.val is None or hi.val is None or not 0 <= hi.val - lo.val < TERMS:
            return e
        k, had, terms = self.key(self.subst(n.v)[0]), len(self.slots), []
        try:
            for j in range(lo.val, hi.val + 1):
                with self.writing(n.a, (k, ("int", j))):
                    terms.append(self.gen(n.a))
            one = len(terms) == 1
            tex = terms[0].tex if one else "+".join(t.left(MUL) for t in terms) if n.op == "sum" else "\\cdot ".join(t.left(POW) for t in terms)
            if len(SLOT.sub("", tex)) > LONG:
                raise Hidden
        except Exception:
            del self.slots[had:]
            return e
        self.written = True
        return E(e.code, e.prec, e.ty, tex, terms[0].tp if one else ADD if n.op == "sum" else MUL, e.isint, e.val, one and terms[0].open)

    def shown(self, body, k, py):
        """The inside of a sum that keeps its sign."""
        had = len(self.slots)
        try:
            with self.binding((k, ("idx", py))):
                return self.gen(body)
        except Exception:
            del self.slots[had:]
            return super().shown(body, k, py)

    def call(self, d, x, args, primes=0):
        e = super().call(d, x, args, primes)
        self.visible(d)
        if primes or d.kind != "func" or not isinstance(d.node, N) or getattr(d, "squares", ()) or e.code.startswith("ws.each") or len(self.stack) > 20 or not all(map(concrete, args)):
            return e
        entries = []
        for p, a in zip(d.params, args):
            entries.append((self.key(p), ("int", a.val) if self.key(p) in getattr(d, "counters", ()) and a.val is not None else ("var", self.local(p) + "_" * (len(self.stack) + 1))))
        self.stack.append(d)
        try:
            with self.writing(d.node, *entries):
                self.given.update({k: (entry, a) for (k, entry), a in zip(entries, args) if entry[0] == "var"})
                body = self.gen(d.node)
                if len(SLOT.sub("", body.tex)) > LONG:
                    raise Hidden
        except Exception:
            return e
        finally:
            self.stack.pop()
        self.written = True
        return E(e.code, e.prec, e.ty, body.tex, body.tp, e.isint, e.val, body.open)


def concrete(e):
    """Is this argument made of numbers only?"""
    t = re.sub(r"\\(begin|end)\{\w+\}|\\slot\{\d+\}|\\mathrm\{e\}|\\(pi|frac|cdot|left|right|sqrt|ln|exp|mathsf\{T\}|,)(?![a-zA-Z])", " ", e.tex)
    return not re.search(r"[a-zA-Z]", t)


def substituted(env, cell, labels, src, toks, line):
    """{"code": ..., "deps": ..., "template": ...} for one compiled line, or None when there is nothing to put in."""
    node, ty = line.get("node"), line.get("ty")
    if line.get("kind") != "value" or ty not in ("s", "m", "eq") or not isinstance(node, N) or "\\left(" in line.get("name", ""):      # f(x) := ... has no numbers for x
        return None
    if line.get("name", "").endswith("^{2}") and node.k == "sqrt":      # σ² := ...
        node = node.a
    g = Substituted(env, cell, labels, src, toks)
    try:
        while node.k == "paren":
            node = node.a
        m = g.subst(node)[0] if node.k == "sym" else None
        nums = m is not None and g.numbers(m)
        rule = g.family(m) if nums and g.get(g.key(m)) is None else None
        if rule and len(nums) == 1:                 # M_2 on its own: one step of the rule for M_t
            with g.writing(rule.node, (rule.index, ("int", nums[0] - rule.shift))):
                e = g.gen(rule.node)
            g.written = True
        else:
            e = g.gen(node)
    except Exception:                               # the line has its result in any case
        return None
    if re.fullmatch(r"-?\\slot\{\d+\}", e.tex) or e.tex == line.get("rhs", line.get("reading")) or len(SLOT.sub("", e.tex)) > 2 * LONG:
        return None
    used = sorted({int(i) for i in SLOT.findall(e.tex)})
    code = "\n".join([*[l for l in g.syms.values() if l], *g.pre, f"values_ = [{', '.join(g.slots[i][0] for i in used)}]"])
    tex = SLOT.sub(lambda m: f"\\slot{{{used.index(int(m[1]))}}}", e.tex)
    return dict(code=code, deps={p: c for p, c in g.deps.items() if c != cell}, template=tex, names=[g.slots[i][1:] for i in used], written=g.written)


# ---------------------------------------------------------------- in the process that has the values
def entry(x, typed, tex):
    """(LaTeX, its kind, whether it is rounded) for a number, or None."""
    x = sp.sympify(x)
    if not isinstance(x, sp.Expr) or not x.is_number or x.has(sp.Integral, sp.Limit, sp.Sum, sp.oo, sp.zoo, sp.nan, AppliedUndef) or x.free_symbols:
        return None
    if isinstance(typed, (list, tuple)):
        return typed[0], "neg" if typed[0].startswith("-") else typed[1], False
    if x.is_Integer and abs(x) < 10**12:
        return str(x), "neg" if x < 0 else "atom", False
    if x.is_Rational:
        if typed == "." and (s := decimal(x)):
            return s, "neg" if x < 0 else "atom", False
        if len(str(x.p)) + len(str(x.q)) < 14:
            return ("-" if x < 0 else "") + (f"\\frac{{{abs(x.p)}}}{{{x.q}}}" if x.q > 1 else str(abs(x.p))), "neg" if x < 0 else "frac" if x.q > 1 else "atom", False
    elif x.count_ops() < 9 and len(t := tex(x)) < 60:
        return t, "sum" if x.is_Add else "neg" if t.startswith("-") else "atom" if x in (sp.pi, sp.E) else "mul" if x.is_Mul else "pow", False
    v = x.evalf(7)                                  # too long to read
    if not v.is_real:
        return None
    t = tex(v)
    return t, "neg" if v < 0 else "mul" if "cdot" in t else "atom", True


def decimal(x):
    """0.1 for 1/10, when it ends after a few digits."""
    q, k = x.q, 0
    while q % 10 == 0:
        q //= 10
        k += 1
    while q % 2 == 0 or q % 5 == 0:
        q //= 2 if q % 2 == 0 else 5
        k += 1
    if q != 1 or k > 8:
        return None
    p = abs(x.p) * 10**k // x.q
    s = f"{p // 10**k}.{p % 10**k:0{k}d}".rstrip("0").rstrip(".") if k else str(p)
    return ("-" if x < 0 else "") + s if len(s) < 13 else None


def value(x, typed, tex):
    if isinstance(x, sp.MatrixBase):
        if max(x.shape) > SIDE:
            return None
        rows = [[entry(c, "." if typed == "." else None, tex) for c in x.row(i)] for i in range(x.rows)]
        if any(c is None for r in rows for c in r):
            return None
        return "\\begin{bmatrix}" + "\\\\".join("&".join(c[0] for c in r) for r in rows) + "\\end{bmatrix}", "matrix", any(c[2] for r in rows for c in r)
    try:
        return entry(x, typed, tex)
    except (TypeError, ValueError, AttributeError, sp.SympifyError):      # a vector of unknown size
        return None


OPENS = ("{", "(", "[", "|", "&", "\\\\", "\\lVert", "=", "<", ">", "\\leq", "\\geq", "\\neq", "\\approx", ",", ";", "\\mid")
CLOSES = ("}", ")", "]", "&", "\\\\", "\\right", "=", "<", ">", "\\leq", "\\geq", "\\neq", "\\approx", ",", ";")


def fill(template, names, written, values, tex):
    """{"tex": the formula with its numbers, "near": whether one of them is rounded}, or None when it says nothing new. written: a sum or a function was written out."""
    got = [value(v, typed, tex) for v, (_, typed) in zip(values, names)]
    if not written and not any(got):
        return None
    out, at = "", 0
    for m in SLOT.finditer(template):
        out += template[at:m.start()]
        at, i = m.end(), int(m[1])
        t, kind, _ = got[i] or (names[i][0], "atom", False)
        before, after = re.sub(r"(\\[,;:! ]|\s)+$", "", out), re.sub(r"^(\\[,;:! ]|\s)+", "", template[at:])
        first, last, raised = not before or before.endswith(OPENS), not after or after.startswith(CLOSES), after.startswith(("^", "!", "_"))
        plain = {"atom": True, "matrix": True, "neg": first and not raised, "sum": first and last, "mul": not raised, "frac": not raised, "pow": not raised}[kind]
        if kind != "matrix" and got[i] and re.search(r"[^,;]\\,\s*$", out):      # a number after a product of vectors
            out = re.sub(r"\\,\s*$", r"\\cdot ", out)
        out += t if plain else f"\\left({t}\\right)"
    return dict(tex=out + template[at:], near=any(g and g[2] for g in got))
