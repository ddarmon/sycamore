"""Helpers that the generated SymPy code calls. This file is copied into every saved notebook."""
import bisect
import functools
import itertools
import random
import re
import signal
import threading
import time
from collections import namedtuple
import mpmath
from mpmath import iv
import sympy as sp
from sympy.core.evalf import evalf
from sympy.core.function import AppliedUndef
from sympy.printing.latex import LatexPrinter
from sympy.solvers.simplex import InfeasibleLPError, UnboundedLPError, lpmin
from sympy.printing.precedence import PRECEDENCE

Matrix = sp.ImmutableMatrix
ASSUMED = []                                        # what the line being evaluated takes to be at least 0


class Notes(list):
    def clear(self):
        super().clear()
        ASSUMED.clear()


NOTES = Notes()                                     # remarks about the line being evaluated


class MathError(Exception):
    pass


class Finding(MathError):
    """An error that answers the question, such as that an equation has no solution. Practice mode keeps it back like a result."""


class Timeout(Exception):
    pass


def note(s):
    if s not in NOTES:
        NOTES.append(s)


def grow(e, **hints):
    """e multiplied out. The exponential of a sum stays one, because SymPy would write it as a product of exponentials."""
    e = sp.sympify(e)
    if e.has(sp.Sum):
        hints.setdefault("power_exp", False)
    return sp.expand(e, **hints)


def within(seconds, f, default=None):
    """f(), or the default if it takes too long or SymPy fails."""
    if threading.current_thread() is not threading.main_thread():
        return f()

    def ring(*_):
        raise Timeout()
    old, left, start = signal.signal(signal.SIGALRM, ring), signal.getitimer(signal.ITIMER_REAL)[0], time.monotonic()
    signal.setitimer(signal.ITIMER_REAL, min(seconds, left) if left else seconds)
    try:
        return f()
    except (Timeout, NotImplementedError, NameError, ValueError, TypeError, AttributeError, RecursionError, ArithmeticError, LookupError, StopIteration, AssertionError, sp.PolynomialError):
        return default
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)
        if left:                                    # the limit around this one still counts
            signal.setitimer(signal.ITIMER_REAL, max(left - (time.monotonic() - start), 0.001))


# ---------------------------------------------------------------- printing
OPEN, SHUT, BOUND = "\ue000", "\ue001", "\ue002"       # around a sum over vectors in a text, and the letter that it counts with


def with_letters(s):
    """The text with a letter for each sum over vectors: the first of i, j, k, ... that is not in use in it or next to it."""
    if BOUND not in s:
        return s.replace(OPEN, "").replace(SHUT, "")

    def used(text):
        return set(re.findall(r"(?<![a-zA-Z\\])[a-z](?![a-zA-Z])", re.sub(r"\\[a-zA-Z]+", r"\\ ", text)))

    def fill(text, taken):
        """Choose the letter of the outer sum first, and then those of the sums in it."""
        parts, depth, start = [], 0, 0
        for p, c in enumerate(text):
            if c == OPEN:
                if depth == 0:
                    parts.append((False, text[start:p]))
                    start = p + 1
                depth += 1
            elif c == SHUT:
                depth -= 1
                if depth == 0:
                    parts.append((True, text[start:p]))
                    start = p + 1
        parts.append((False, text[start:]))
        own = "".join(q for inside, q in parts if not inside)
        mine = next((x for x in "ijklmpqrs" if x not in taken and x not in used(text)), "i") if BOUND in own else None
        near_ = taken | used(own) | {mine} - {None}
        return "".join(fill(q, near_) if inside else q.replace(BOUND, mine or "i") for inside, q in parts)

    bound = set(re.findall(r"\\(?:sum|prod)(?:\\limits)?_\{([a-z])(?:=|\})", s))      # their own letters may be used again
    return fill(s, frozenset(used(s) - bound))


def texts(x):
    """The same for every text in a result."""
    return with_letters(x) if isinstance(x, str) else {k: texts(v) for k, v in x.items()} if isinstance(x, dict) else [texts(v) for v in x] if isinstance(x, (list, tuple)) else x


class Printer(LatexPrinter):
    def _print_Pow(self, e):
        if isinstance(e.base, Atom) and e.base.kind == "inner" and e.base.square and not veiled(e.base.word) and e.exp.is_Rational and e.exp != 0:
            p = 2 * e.exp                           # (xᵀx)^(1/2) is the norm of x
            out = e.base.norm() + ("" if abs(p) == 1 else f"^{{{self._print(abs(p))}}}")
            return out if p > 0 else rf"\frac{{1}}{{{out}}}"
        return super()._print_Pow(e)

    def _print_Mul(self, e):
        if e.as_coeff_Mul()[0].is_negative:         # 1/(1 - r) rather than -1/(r - 1)
            for q in e.args:
                if q.is_Pow and q.exp.is_Integer and q.exp < 0 and q.exp % 2 and q.base.is_Add and q.base.as_coeff_Add()[0].is_negative:
                    return self._print(sp.Mul(-1, *[a for a in e.args if a != q], sp.Add(*[-a for a in q.base.args])**q.exp))
        return super()._print_Mul(e)

    def _as_ordered_terms(self, e, order=None):
        ts = super()._as_ordered_terms(e, order=order)
        if len(ts) == 2 and ts[0].could_extract_minus_sign() and not ts[1].could_extract_minus_sign():
            ts = ts[::-1]                           # x - a rather than -a + x
        if len(ts) == 2 and e.is_number and ts[0].has(sp.I) and not ts[1].has(sp.I):
            ts = ts[::-1]                           # -1 + 2i rather than 2i - 1
        return ts

    def primes(self, f, k, x, exp=None):
        """g'(x), g''(x), ..."""
        out = self._print(sp.Symbol(str(f.func))) + ("'" * k if k < 4 else f"^{{({k})}}") + rf"\left({self._print(x)}\right)"
        return out if exp is None else rf"{out}^{{{exp}}}"

    def _print_Derivative(self, e, exp=None):
        if isinstance(e.expr, AppliedUndef) and len(e.variable_count) == 1 and e.expr.args == (e.variable_count[0][0],) and e.variable_count[0][1].is_Integer:
            return self.primes(e.expr, int(e.variable_count[0][1]), e.expr.args[0], exp)
        out = super()._print_Derivative(e)
        return out if exp is None else rf"\left({out}\right)^{{{exp}}}"

    def _print_Subs(self, e, exp=None):
        d = e.expr
        if isinstance(d, sp.Derivative) and len(e.variables) == 1 and isinstance(d.expr, AppliedUndef) and d.expr.args == e.variables and len(d.variable_count) == 1 and d.variable_count[0][1].is_Integer:
            return self.primes(d.expr, int(d.variable_count[0][1]), e.point[0], exp)
        out = super()._print_Subs(e)
        return out if exp is None else rf"\left({out}\right)^{{{exp}}}"

    def _print_Indexed(self, e):
        name = e.base.label.name
        if r"\cdot" in name:                        # x^{(i)}, and x_{1,i} for the entries of 𝐱_1
            return name.replace(r"\cdot", ",".join(self._print(i) for i in e.indices))
        return super()._print_Indexed(e)

    def _print_Heaviside(self, e, exp=None):
        return rf"\mathbf{{1}}_{{{self._print(e.args[0])}>0}}" + (f"^{{{exp}}}" if exp else "")

    def _print_Atom(self, e):
        return e.norm() + "^{2}" if e.kind == "inner" and e.square and not veiled(e.word) else e.name

    def _print_Mat(self, m):
        return m.latex()


def tex(e):
    if isinstance(e, (Mat, Flex, Ones)):
        return e.latex()
    return Printer(dict(ln_notation=True, imaginary_unit="ri")).doprint(e)


# ---------------------------------------------------------------- names
def order(a, b):
    """SymPy sorts names with this. Two of them can have the same name and differ in what they carry, such as a distribution."""
    if type(a) is not type(b):
        return sp.Symbol.compare(a, b)
    x, y = ((q.name, str([getattr(q, k, "") for k in ("law", "word", "dom")])) for q in (a, b))
    return 0 if a == b else (x > y) - (x < y) or (hash(a) > hash(b)) - (hash(a) < hash(b))


class Ranged(sp.Symbol):
    """A number known to lie in an interval."""
    compare = order
    __slots__ = ("dom",)

    def __new__(cls, name, dom, **assume):
        s = sp.Symbol.__xnew__(cls, name, **assume)
        s.dom = dom
        return s

    def _hashable_content(self):
        return sp.Symbol._hashable_content(self) + (self.dom,)


class Entry(sp.Symbol):
    """An entry A_12 of a positive (semi)definite matrix. whole is (name, size, "definite" or "semidefinite")."""
    compare = order
    __slots__ = ("whole",)

    def __new__(cls, name, whole, **assume):
        s = sp.Symbol.__xnew__(cls, name, real=True, **assume)
        s.whole = whole
        return s

    def _hashable_content(self):
        return sp.Symbol._hashable_content(self) + (self.whole,)


class Family(sp.Symbol):
    """The x of x_i. It is never equal to a plain x."""


class Unit(Family):
    """The p of p_i when every p_i is between 0 and 1."""


class Twin(Family):
    """The S of S_ij for a symmetric matrix, where S_ij = S_ji."""


class Bound(sp.Symbol):
    """The variable of a finished sum."""


def between(name, lo, hi, ends="()"):
    lo, hi = sp.sympify(lo), sp.sympify(hi)
    if lo.is_number and hi.is_number and not lo < hi:
        raise MathError("This interval is empty.")
    a = {"real": True}
    if lo.is_nonnegative:
        a["positive" if ends[0] == "(" or lo.is_positive else "nonnegative"] = True
    elif hi.is_nonpositive:
        a["negative" if ends[1] == ")" or hi.is_negative else "nonpositive"] = True
    return Ranged(name, (lo, hi, ends), **a)


def item(name, *idx, law=None, **assume):
    """x_i, where i may be a name."""
    idx = [sp.sympify(i) for i in idx]
    if any(i.is_integer is False for i in idx):
        raise MathError(f"The subscript in ${item_name(name, [tex(i) for i in idx])}$ has to be a whole number.")
    free_ = next((s for i in idx for s in i.free_symbols if isinstance(s, sp.Dummy) and not s.is_integer and not isinstance(s, Running)), None)
    if free_ is not None:
        raise MathError(f"${tex(free_)}$ takes all real values here, so it cannot be the subscript in ${item_name(name, [tex(i) for i in idx])}$. If that is a label, use another letter or a word for it.")
    if running(idx):
        if law:
            raise MathError(f"The numbers ${name}_i$ are random, which is not supported in a sum over vectors.")
        n = next(iter(sp.sympify(idx[0]).atoms(Running)), idx[0]).n if len(idx) == 1 else sp.Integer(1)
        return at_running(Mat(n, sp.Integer(1), {(hidden_list(name, n, next((k for k in assume if k in ("positive", "nonnegative")), "")),): sp.Integer(1)}), idx)
    if law:
        return Random(item_name(name, idx), draw_law(law, idx[0]), name) if idx[0].is_Integer else sp.IndexedBase(Sample(name, law), real=True)[idx[0]]
    unit, sym = assume.pop("unit", False), assume.pop("sym", False)
    if sym and len(idx) == 2:
        idx = sorted(idx, key=sp.default_sort_key)
    if all(i.is_Integer for i in idx):
        return between(item_name(name, idx), 0, 1) if unit else sp.Symbol(item_name(name, idx), **{"real": True, **assume})
    assume = {"real": True, **{k: v for k, v in assume.items() if k in ("real", "positive", "nonnegative", "negative", "integer")}}     # on the label too, because SymPy rebuilds the base from it
    return sp.IndexedBase((Unit if unit else Twin if sym else Family)(name, **assume), **assume)[tuple(idx)]


def known(base):
    """What is known about every x_i."""
    return {**base.assumptions0, "unit": isinstance(base.label, Unit), "sym": isinstance(base.label, Twin)}


def join(idx):
    s = [str(i) for i in idx]
    return "".join(s) if len(s) == 1 or all(len(x) == 1 for x in s) else ",".join(s)


def item_name(name, idx):
    """x_{1}, or x^{(1)} for the family x^{(i)}, or x_{2,1} for the entries of 𝐱_2."""
    return name.replace(r"\cdot", join(idx)) if r"\cdot" in name else f"{name}_{{{join(idx)}}}"


def no_letter(name):
    raise MathError(f"${name}$ has a value, so this subscript has to be a number.")


def item_index(s, name, count):
    """The indices when s is the name of an entry of the family: (1, 2) for A_{12}. None otherwise."""
    a, b = name.split(r"\cdot", 1) if r"\cdot" in name else (name + "_{", "}")
    if not (s.startswith(a) and s.endswith(b)):
        return None
    t = s[len(a):-len(b)].split(",")
    if not all(x.isdigit() for x in t):
        return None
    if len(t) == 1 and count == 2 and len(t[0]) == 2:
        t = list(t[0])
    return tuple(map(int, t)) if len(t) == count else None


def is_mat(x):
    return isinstance(x, sp.MatrixBase)


def is_any(x):
    return isinstance(x, (sp.MatrixBase, Mat, Flex, Ones))


def tidy(x):
    """A 1x1 matrix is a number."""
    return x[0, 0] if is_mat(x) and x.shape == (1, 1) else x


def mat(rows):
    if any(is_any(tidy(x)) for r in rows for x in r):
        raise MathError("The entries of a matrix must be numbers.")
    return tidy(Matrix([[tidy(x) for x in r] for r in rows]))


SPECIAL = {r"\mathbf{1}": lambda r, c: Matrix(sp.ones(r, c)), r"\mathbf{0}": lambda r, c: Matrix(sp.zeros(r, c)), r"\mathbf{I}": lambda r, c: eye(sp.Integer(1), r, c)}


def vector(bold, plain, r, c=1, sym=False, **assume):
    """A vector or matrix whose entries are names. With a named size it stays a single letter."""
    r, c = sp.sympify(r), sp.sympify(c)
    if r.is_integer is False or c.is_integer is False or r.is_nonpositive or c.is_nonpositive:
        raise MathError(f"A size must be a positive whole number, not {dims(r, c)}.")
    if bold in SPECIAL and (bold != r"\mathbf{1}" or r.is_Integer and c.is_Integer):
        return tidy(SPECIAL[bold](int(r), int(c))) if r.is_Integer and c.is_Integer else zero(r, c) if "0" in bold else eye(sp.Integer(1), r, c)
    if not (r.is_Integer and c.is_Integer):
        return Mat(r, c, {(Letter(bold, plain, r, c, False, False, sym, None, next((k for k in assume if k in ("positive", "nonnegative")), "")),): sp.Integer(1)})
    if not (0 < r <= 40 and 0 < c <= 40):
        raise MathError("Sizes given as numbers must be from 1 to 40.")

    def entry(i, j):
        i, j = (j, i) if sym and i > j else (i, j)
        if sym in ("definite", "semidefinite"):
            return Entry(item_name(plain, [i + 1, j + 1] if r > 1 else [1]), (plain, int(r), sym), **({"positive" if sym == "definite" else "nonnegative": True} if i == j else {}))
        return item(plain, *([i + 1, j + 1] if c > 1 and r > 1 else [i + j + 1]), **assume)
    return tidy(Matrix(int(r), int(c), entry))


def entries(bold, plain, value):
    """The names to replace when a vector or matrix gets a new value."""
    out = {bold: value}
    if isinstance(value, Mat):
        out["#" + plain] = value
    if is_mat(value):
        r, c = value.shape
        for i, j in itertools.product(range(r), range(c)):
            out[item_name(plain, [i + 1, j + 1] if r > 1 and c > 1 else [i + j + 1])] = value[i, j]
    return out


def entry(x, plain, *idx):
    """x_i for a vector x, or A_ij for a matrix A."""
    if running(idx):
        if not isinstance(x, Mat):
            raise MathError(f"The size of ${plain}$ has to be the upper limit of the sum here.")
        return at_running(x, idx)
    if isinstance(x, Mat):
        return mentry(x, plain, *idx)
    if not is_mat(x):
        raise MathError(f"${plain}_{{{join(idx)}}}$ would be an entry of a vector, but the bold letter is a number.")
    r, c = x.shape
    one = r == 1 or c == 1
    if len(idx) == 1 and not one and 11 <= idx[0] <= 99:
        idx = divmod(int(idx[0]), 10)
    if len(idx) == 2 and one:
        idx = [int(join(idx))] if all(0 <= i < 10 for i in idx) else idx
    if len(idx) != (1 if one else 2):
        raise MathError(f"An entry of {article(x)} needs {'one subscript' if one else 'two subscripts'}.")
    if not all(sp.sympify(i).is_Integer for i in idx):
        if x[0, 0].is_Symbol and item_index(x[0, 0].name, plain, len(idx)) is not None and len(idx) == (1 if one else 2):
            return item(plain, *idx, **{k: True for k in ("positive", "nonnegative") if x[0, 0].assumptions0.get(k)}, sym=not one and r > 1 and r == c and x == x.T)
        raise MathError(f"This is {article(x)}, so a sum over its entries needs numbers as limits.")
    i, j = (idx[0], 1) if one and c == 1 else (1, idx[0]) if one else idx
    if not (1 <= i <= r and 1 <= j <= c):
        raise MathError(f"There is no entry {join(idx)}: this is {article(x)}.")
    return x[int(i) - 1, int(j) - 1]


def agree(x, plain, **own):
    """Entries that already have values must match the vector that is being defined."""
    for k, v in own.items():
        idx = [int(t) for t in k[1:].split("_")]
        try:
            e = entry(x, plain, *idx)
        except MathError:
            continue
        if sp.simplify(e - v) != 0:
            raise MathError(f"${plain}_{{{join(idx)}}}$ already has the value ${tex(v)}$, which differs from this entry. Use another letter for one of them.")


# ---------------------------------------------------------------- vectors and matrices of unspecified size
Letter = namedtuple("Letter", "name plain r c t inv sym node sign", defaults=[""])      # sign: what is known about every entry, such as "positive"


def flip(l):
    return l if l.sym else l._replace(t=not l.t)


def shape(l):
    return (l.c, l.r) if l.t else (l.r, l.c)


def turn(w):
    """The transpose of a product of letters."""
    return tuple(flip(l) for l in reversed(w))


def wkey(w):
    return tuple((l.plain, l.name, l.t, l.inv) for l in w)


# A sum over vectors x_1, ..., x_n of unspecified number is worked out with the matrix that has them as its rows: x_i is Xᵀe_i, and
# Σ c_i x_i x_iᵀ is Xᵀ diag(c) X. The matrix, and the vector y with the entries y_i, are written back as sums.
class Running(sp.Dummy):
    """The index of such a sum. n is its upper limit."""
    __slots__ = ("n",)

    def __new__(cls, name, n):
        s = sp.Dummy.__new__(cls, name, integer=True, positive=True)
        s.n = n
        return s


def veil(l):
    return l.name.startswith(r"\left[")


def veiled(w):
    return any(veil(l) for l in w)


def rows(name, d, n, sign=""):
    """The matrix with the rows x_1, ..., x_n."""
    return Letter(rf"\left[{name}_1\;\cdots\;{name}_{{{tex(n)}}}\right]^{{\top}}", "@" + name, n, d, False, False, False, None, sign)


def hidden_list(name, n, sign=""):
    """The vector of the numbers y_1, ..., y_n."""
    return Letter(rf"\left[{name}_1\;\cdots\;{name}_{{{tex(n)}}}\right]^{{\top}}", name, n, sp.Integer(1), False, False, False, None, sign)


def unit(i):
    """The vector that is 1 in place i and 0 elsewhere. Each sum has its own."""
    return Letter(rf"\left[e_{{{i.dummy_index}}}\right]", "@e", i.n, sp.Integer(1), False, False, False, None)


def member(name, plain, d, i, **assume):
    """x_i inside a sum over i."""
    d, i = sp.sympify(d), sp.sympify(i)
    if i.is_Integer:
        return vector(f"{name}_{{{i}}}", f"{plain}_{{{i},\\cdot}}", d, 1, **assume)
    if not isinstance(i, Running):
        raise MathError(f"Inside this sum I can use the vectors ${name}$ only with the letter of the sum as their subscript.")
    if d.is_Integer:
        raise MathError(f"In a sum with a letter as its limit, the size of the vectors ${name}_i$ has to be a letter too, as in $\\mathbb{{R}}^{{d}}$.")
    return Mat(d, sp.Integer(1), {(flip(rows(name, d, i.n, next((k for k in assume if k in ("positive", "nonnegative")), ""))), unit(i)): sp.Integer(1)})


def running(idx):
    return any(q.atoms(Running) for q in map(sp.sympify, idx))


def at_running(m, idx):
    """An entry y_i of the vector m inside a sum over vectors."""
    if len(idx) != 1 or not isinstance(sp.sympify(idx[0]), Running):
        raise MathError("Inside a sum over vectors I can use only entries with the letter of the sum as their one subscript.")
    if m.shape != (idx[0].n, 1):
        raise MathError(f"This vector has {tex(m.shape[0])} entries, and the sum has ${tex(idx[0].n)}$ terms.")
    return sp.sympify(scalar(tidy(mul(Mat(sp.Integer(1), m.r, {(flip(unit(idx[0])),): sp.Integer(1)}), m)), "An entry"))      # e_iᵀy, which keeps y_i apart from the y_j of another sum


def vector_sum(f, name, lo, hi):
    """The sum of f(i) for i from 1 to n, where f(i) contains vectors x_i."""
    lo, hi = sp.sympify(scalar(lo, "A limit")), sp.sympify(scalar(hi, "A limit"))
    if lo.is_Integer and hi.is_Integer:
        return total(f, name, lo, hi)
    if lo != 1 or not hi.is_Symbol or isinstance(hi, Atom):
        raise MathError("A sum over vectors has to go from 1 to a letter, as in $\\sum_{i=1}^{n}$.")
    i = Running(name, hi)
    e = unit(i)
    no = MathError("I cannot take this sum over vectors. I can do it when each term is a number, a vector, or a matrix in which the vectors with this subscript appear at most twice, as in $c_i\\mathbf{x}_i\\mathbf{x}_i^{\\top}$.")

    def count(w):
        return sum(l.name == e.name for l in w)

    def split_(k):
        """k as numbers in the entries of vectors, and separately the coefficients of the x_iᵀAx_i."""
        plain, pairs = sp.Integer(0), []
        for t in sp.Add.make_args(sp.expand(k)):
            twice = [a for a in t.free_symbols if isinstance(a, Atom) and count(a.word) == 2]
            put = {}
            for a in t.free_symbols:
                if isinstance(a, Atom) and count(a.word) == 1:
                    if a.kind != "inner" or a.word[0].name != e.name and a.word[-1].name != e.name:
                        raise no
                    put[a] = cell(a.word[1:] if a.word[0].name == e.name else turn(a.word[:-1]))
            if not twice:
                plain += t.xreplace(put)
                continue
            c, a = t.as_independent(*twice, as_Add=False)
            if len(twice) > 1 or a != twice[0] or a.kind != "inner" or a.word[0].name != e.name or a.word[-1].name != e.name:
                raise no
            pairs.append((c.xreplace(put), a.word[1:-1]))
        for q in [plain, *[c for c, _ in pairs]]:
            if q.has(i) or any(l.name == e.name for l in letters(q) | set().union(set(), *[letters(l) for s in slots(q) for l in s.word])):
                raise no
        return plain, pairs

    def number(k):
        out, rest = sp.Integer(0), []
        for t in sp.Add.make_args(sp.expand(k)):    # Σ_i c_i Σ_j α_j y_j x_iᵀx_j: the inner sum is 1ᵀ(α ⊙ y ⊙ XXᵀe_i), and e_i becomes c
            deep = [a for a in t.free_symbols if isinstance(a, Atom) and not count(a.word) and any(l.name == e.name for l in letters(a))]
            c = t / deep[0] if len(deep) == 1 else None
            a = deep[0] if c is not None and not c.has(deep[0]) else None
            node = a.word[1].node if a is not None and a.kind == "inner" and len(a.word) == 2 and a.word[0].name == r"\mathbf{1}" and a.word[1].node else None
            far = [s for s in slots(node[1]) if count(s.word)] if node and node[0] == "each" else []
            g = grow(node[1]).coeff(far[0]) if len(far) == 1 and far[0].word[-1].name == e.name and count(far[0].word) == 1 else None
            if g is None or g.has(far[0]) or grow(node[1] - g * far[0]) != 0:
                rest.append(t)
                continue
            plain, pairs = split_(c)
            if pairs:
                raise no
            out += add_entries(g * sp.Add(*[q * cell(far[0].word[:-1] + v) for q, v in in_terms(plain, hi, sp.Integer(1))]), a.word[1].r)
        plain, pairs = split_(sp.Add(*rest))
        out += add_entries(plain, hi)
        for c, w in pairs:
            for j, v in in_terms(c, hi, hi, "diag") if slots(c) else [(c, ())]:
                out += j * trace(build(hi, hi, [(sp.Integer(1), v + w)]))
        return out

    body = tidy(f(i))
    if isinstance(body, (Flex, Ones)):
        return mul(hi, body)
    if not is_any(body):
        return number(sp.sympify(body))
    if is_mat(body):
        raise no
    terms = []
    for k, w in body.list():
        at_ = [p for p, l in enumerate(w) if l.name == e.name]
        if not at_:
            terms.append((number(k), w))
            continue
        plain, pairs = split_(k)
        if pairs or len(at_) > 2 or len(at_) == 2 and at_[1] != at_[0] + 1:
            raise no
        p = at_[0]
        if len(at_) == 2:
            new = in_terms(plain, hi, hi, "diag") if slots(plain) else [(plain, ())]
        else:
            new = [(j, turn(v) if w[p].t else v) for j, v in in_terms(plain, hi, 1)]
        terms += [(j, w[:p] + v + w[p + len(at_):]) for j, v in new]
    out = build(body.r, body.c, terms)
    if any(l.name == e.name for l in letters(out)):
        raise no
    return out


def entry_text(w, tight=False):
    """Entry i of a product of letters, in words of x_i and y_i."""
    l = w[0]
    if l.name == r"\mathbf{1}" and len(w) == 1:
        return "1"
    if l.node and l.node[0] in ("each", "diag"):
        s = etex(l.node[1], tight, True)
        return s + wtex(w[1:]) if len(w) > 1 else s
    if veil(l) and not l.t:
        name = l.plain[1:] if l.plain.startswith("@") else l.plain
        s = f"{name}_{{{BOUND}}}" + (r"^{\top}" if l.plain.startswith("@") else "") + wtex(w[1:])
        return rf"\left({s}\right)" if tight and len(w) > 1 else s
    if len(w) == 1 and l.c == 1:
        return f"{l.plain}_{{{BOUND}}}"
    return rf"\left({wtex(w)}\right)_{{{BOUND}}}"


def column_text(w):
    """The text of (the entries c_i or the vectors x_i in) a product that ends in one of the vectors x_i, and whether it is a number."""
    if len(w) == 1 and shape(w[0])[0] == 1:
        return entry_text(turn(w), True), True
    if veil(w[-1]) and w[-1].plain.startswith("@"):
        return wtex(w[:-1]) + f"{w[-1].plain[1:]}_{{{BOUND}}}", shape(w[0])[0] == 1
    return None, None


def sum_text(w):
    """A product of letters that contains the hidden matrix, written with sums over i."""
    n = next(l.r for l in w if veil(l))
    ends = lambda q: bool(q.node) and q.node[0] == "diag" and q.r == n
    here_ = lambda p: shape(w[p])[0] == n and not (veil(w[p]) and w[p].t) and not (veil(w[p - 1]) and not w[p - 1].t)       # d and n can be the same letter
    cut = next((p for p in range(1, len(w)) if here_(p) and not ends(w[p - 1])), None)
    if cut is None:
        return letters_text(w)
    q = cut + 1 if ends(w[cut]) else cut
    if q == len(w):
        return letters_text(w)
    here = [entry_text((w[cut],), True)] if q > cut else []
    more = next((p for p in range(q + 1, len(w)) if here_(p) or shape(w[p - 1])[1] == 1), None)
    end = len(w) if more is None else q + 1
    (a, na), (b, nb) = column_text(w[:cut]), column_text(turn(w[q:end]))
    if a is None or b is None:
        return letters_text(w)
    b = b if nb else b + r"^{\top}" if len(w[q:end]) == 1 else entry_text(w[q:end])
    nums, vecs = here + [s for s, k in ((a, na), (b, nb)) if k], [s for s, k in ((a, na), (b, nb)) if not k]
    if vecs and vecs == [a] or not vecs or vecs == [b] or len(vecs) == 2:
        nums = [s for s in nums if s != "1"]
        if len(nums + vecs) > 1:
            nums = [rf"\left({s}\right)" if "^{\\top}" in s and not s.startswith(r"\left(") and not whole(s) else s for s in nums]
            nums = [nums[0] + "^{2}"] if len(nums) == 2 and nums[0] == nums[1] else nums
        s = rf"{OPEN}\sum_{{{BOUND}=1}}^{{{tex(n)}}}" + ("".join(nums + vecs) or "1") + SHUT
        return s if end == len(w) else rf"\left({s}\right)" + (sum_text(w[end:]) if veiled(w[end:]) else wtex(w[end:]))
    return letters_text(w)


def whole(s):
    """Is this one power of e, or one fraction?"""
    at_, need = (s.index("{"), 1) if re.match(r"(\\mathrm\{e\}|e)\^\{", s) else (5, 2) if s.startswith(r"\frac{") else (0, 0)
    if s.startswith(r"\mathrm{e}^"):
        at_ = len(r"\mathrm{e}^")
    depth = 0
    for p in range(at_, len(s) if need else 0):
        depth += {"{": 1, "}": -1}.get(s[p], 0)
        if depth == 0:
            need -= 1
            if need == 0:
                return p == len(s) - 1
    return False


def wtex(w):
    return sum_text(w) if veiled(w) else letters_text(w)


def letters_text(w):
    out = ""
    for l in w:
        if veil(l):
            out += l.name[:-len(r"^{\top}")] if l.t and l.name.endswith(r"^{\top}") else l.name
            continue
        sup = "-" * l.inv + (r"\top" if l.t else "1" if l.inv else "")
        out += (rf"\left({l.name}\right)" if sup and "^" in l.name and (not l.node or not l.name.startswith(r"\left(")) else l.name) + (f"^{{{sup}}}" if sup else "")
    return out


class Atom(sp.Symbol):
    compare = order
    """A number made from letters: aᵀb, tr(A), or det(A). SymPy treats it as a single name."""
    __slots__ = ("kind", "word", "square")

    def __new__(cls, kind, word, name, square=False, **assume):
        s = sp.Symbol.__xnew__(cls, name, real=True, **assume)
        s.kind, s.word, s.square = kind, word, square
        return s

    def _hashable_content(self):
        return sp.Symbol._hashable_content(self) + (self.kind, self.word)

    @property
    def precedence(self):
        return PRECEDENCE["Mul" if self.kind == "inner" and not self.square else "Atom"]

    def norm(self):
        return rf"\left\lVert {wtex(self.word[len(self.word) // 2:])}\right\rVert"

    def _latex(self, printer, *_, **__):            # Jupyter prints numbers with SymPy's own printer
        out = Printer._print_Atom(printer, self)
        return out if isinstance(printer, Printer) else with_letters(out)

    def _sympystr(self, printer):
        return with_letters(self.name)


def inner(w):
    if entrywise(flip(w[0])) or entrywise(w[-1]):
        w = w if entrywise(w[-1]) else turn(w)
        return add_entries(cell(turn(w[:-1])) * cell(w[-1:]), w[-1].r)
    if len(w) == 2 and w[0].name == w[1].name == r"\mathbf{1}":
        return w[1].r                               # 1ᵀ1 counts the entries
    w = min(w, turn(w), key=wkey)
    h = len(w) // 2
    square = len(w) % 2 == 0 and w[:h] == turn(w[h:])
    form = len(w) % 2 == 1 and w[:h] == turn(w[h + 1:]) and w[h].sym in ("definite", "semidefinite")       # xᵀAx
    return Atom("inner", w, wtex(w), square, **({"nonnegative": True} if square or form else {}))


def trace_atom(w):
    turns = [w[i:] + w[:i] for i in range(len(w))]
    w = min(turns + [turn(t) for t in turns], key=wkey)
    h = len(w) // 2
    known = {"definite": "positive", "semidefinite": "nonnegative"}.get(w[0].sym) if len(w) == 1 else "nonnegative" if len(w) % 2 == 0 and any(t[:h] == turn(t[h:]) for t in turns) else None      # tr(AᵀA)
    return Atom("tr", w, trace_text(w) or rf"\operatorname{{tr}}\left({letters_text(w)}\right)", **({known: True} if known else {}))


def trace_text(w):
    """The trace of Xᵀ diag(c) X A is Σ c_i x_iᵀAx_i."""
    for t in [w[p:] + w[:p] for p in range(len(w))] + [turn(w)[p:] + turn(w)[:p] for p in range(len(w))] if veiled(w) else ():
        c, t = (entry_text(t[:1], True), t[1:]) if t[0].node and t[0].node[0] == "diag" else ("", t)
        if len(t) > 1 and veil(t[0]) and not t[0].t and veil(t[-1]) and t[-1].t and not veiled(t[1:-1]):
            name, last = f"{t[0].plain[1:]}_{{{BOUND}}}", f"{t[-1].plain[1:]}_{{{BOUND}}}"
            return rf"{OPEN}\sum_{{{BOUND}=1}}^{{{tex(t[0].r)}}}{c}" + (rf"\left\lVert {name}\right\rVert^{{2}}" if len(t) == 2 and name == last else name + r"^{\top}" + letters_text(t[1:-1]) + last) + SHUT
    return None


def cancel(w):
    """Remove A⁻¹A."""
    i = 0
    while i + 1 < len(w):
        if w[i + 1] == w[i]._replace(inv=not w[i].inv):
            w, i = w[:i] + w[i + 2:], max(0, i - 1)
        else:
            i += 1
    return w


def rewrite(k, w):
    """Products in standard form. Next to (XᵀX + λI)⁻¹, the product XᵀX becomes I - λ(XᵀX + λI)⁻¹, so equal expressions look equal."""
    todo, out = [(k, w)], []
    while todo:
        k, w = todo.pop()
        w = cancel(w)
        for i, l in enumerate(w):
            if not (l.inv and l.node and l.node[0] == "inv"):
                continue
            m = T(l.node[1]) if l.t else l.node[1]
            top = max([v for v, j in m.terms.items() if j.is_nonzero], key=lambda v: (len(v), wkey(v)), default=())      # t in A + tB may become 0 later
            n = len(top)
            if n and any(v != top and top in [v[p:p + n] for p in range(len(v))] for v in m.terms):      # (2A + aAS)⁻¹A would contain itself without end
                continue
            if n and w[i + 1:i + 1 + n] == top:
                before, after, side = w[:i], w[i + 1 + n:], lambda v: (l,) + v
            elif n and i >= n and w[i - n:i] == top:
                before, after, side = w[:i - n], w[i + 1:], lambda v: v + (l,)
            else:
                continue
            c = m.terms[top]
            todo.append((k / c, before + after))
            todo += [(-k * j / c, before + side(v) + after) for v, j in m.terms.items() if v != top]
            break
        else:
            out.append((k, w))
    return out


def build(r, c, terms):
    """Sum of coefficient * product of letters. Factors aᵀb inside a product are pulled out as numbers."""
    r, c, total, out = sp.sympify(r), sp.sympify(c), sp.Integer(0), {}
    for k, w in [t for k, w in terms for v in fold(k, w) for t in rewrite(*v)]:
        cuts = [0] + [p for p in range(1, len(w)) if shape(w[p - 1])[1] == 1] + [len(w)]
        segs = [w[a:b] for a, b in zip(cuts, cuts[1:])] if w else []
        keep = ()
        if r == 1 and c == 1:
            pass
        elif r == 1:
            keep, segs = (segs[-1] if segs else ()), segs[:-1]
        elif c == 1:
            keep, segs = (segs[0] if segs else ()), segs[1:]
        elif len(segs) > 1:
            keep, segs = segs[0] + segs[-1], segs[1:-1]
        else:
            keep, segs = w, []
        for s in segs:
            k = k * inner(s)
        if r == 1 and c == 1:
            total += k
        else:
            out[keep] = out.get(keep, 0) + k
    return total if r == 1 and c == 1 else Mat(r, c, out)


class Mat:
    """A vector or matrix of unspecified size: a sum of coefficient * product of letters."""
    def __init__(self, r, c, terms):
        self.r, self.c = sp.sympify(r), sp.sympify(c)
        self.terms = {}
        for w, k in terms.items():
            k = grow(k)
            if k != 0:
                self.terms[w] = k
        self.id = frozenset(self.terms.items())

    shape = property(lambda self: (self.r, self.c))
    free_symbols = property(lambda self: set().union(self.r.free_symbols, self.c.free_symbols, *[k.free_symbols for k in self.terms.values()]))

    def __eq__(self, o):
        return isinstance(o, Mat) and self.shape == o.shape and self.id == o.id

    def __hash__(self):
        return hash((self.r, self.c, self.id))

    def list(self):
        return [(k, w) for w, k in self.terms.items()]

    def map(self, f):
        return Mat(self.r, self.c, {w: f(k) for w, k in self.terms.items()})

    def latex(self):
        if not self.terms:
            return r"\mathbf{0}"
        out = ""
        for w, k in sorted(self.terms.items(), key=lambda t: wkey(t[0])):
            letters = wtex(w) or r"\mathbf{I}"
            top, below = sp.fraction(k)
            if len(w) == 1 and w[0].node and any(isinstance(s, Atom) for s in below.free_symbols):       # softmax
                minus = top.could_extract_minus_sign()
                top = -top if minus else top
                k, letters = -sp.Integer(1) if minus else sp.Integer(1), rf"\frac{{{'' if top == 1 else (tex(top) if not top.is_Add else rf'{chr(92)}left({tex(top)}{chr(92)}right)') + chr(92) + ','}{letters}}}{{{tex(below)}}}"
            s = "" if k == 1 else "-" if k == -1 else (rf"\left({tex(k)}\right)" if k.is_Add else tex(k)) + r"\,"
            out += ("" if not out or s.startswith("-") else "+") + s + letters
        return out

    _repr_latex_ = lambda self: with_letters(f"${self.latex()}$")


def entry_at(x, *idx):
    """(Ax)_i for the value of an expression."""
    x = tidy(x)
    if not is_any(x) or isinstance(x, (Flex, Ones)):
        raise MathError("I need the size of this vector or matrix to take an entry of it.")
    if is_mat(x) and any(not sp.sympify(i).is_Integer for i in idx):
        raise MathError("This has a size in numbers, so its entries need numbers as subscripts.")
    return entry(x, r"(\ldots)", *idx)


def normal_density(x, m, v):
    """The density of N(m, v) at x, also for vectors."""
    if not any(is_any(tidy(q)) for q in (x, m, v)):
        x, m, v = map(sp.sympify, (x, m, v))
        if v.is_nonpositive:
            raise MathError(f"The variance ${tex(v)}$ has to be positive.")
        return sp.exp(-(x - m)**2 / (2 * v)) / sp.sqrt(2 * sp.pi * v)
    d = add(x, m, -1)
    if not is_any(d) or isinstance(d, (Flex, Ones)) or d.shape[1] != 1 or not is_any(tidy(v)):
        raise MathError("The density of a random vector needs a vector, a mean vector, and a covariance matrix, as in $\\mathcal{N}(\\mathbf{x};\\boldsymbol{\\mu},\\sigma^2\\mathbf{I})$.")
    n, v = d.shape[0], tidy(v)
    size_ = v.k**n if isinstance(v, Flex) else det(v)
    return sp.exp(-scalar(mul(mul(T(d), power(v, -1)), d)) / 2) / sp.sqrt((2 * sp.pi)**n * size_)


def mentry(m, plain, *idx):
    """An entry of a vector or matrix whose size is a letter."""
    idx = [sp.sympify(i) for i in idx]
    r, c = m.shape
    one = r == 1 or c == 1
    if len(idx) == 1 and not one and idx[0].is_Integer and 11 <= idx[0] <= 99:
        idx = list(map(sp.Integer, divmod(int(idx[0]), 10)))
    if len(idx) != (1 if one else 2):
        raise MathError(f"An entry of {'a vector' if one else 'a matrix'} needs {'one subscript' if one else 'two subscripts'}.")
    i, j = (idx[0], sp.Integer(1)) if one and c == 1 else (sp.Integer(1), idx[0]) if one else idx
    for q, d in ((i, r), (j, c)):
        if q.is_Integer and (q < 1 or d.is_Integer and q > d):
            raise MathError(f"There is no entry ${item_name(plain, idx)}$.")
    return sp.Add(*[k * wentry(w, i, j) for k, w in m.list()])


def wentry(w, i, j):
    """An entry of a product of letters, as a sum over the entries of its factors."""
    if not w:
        return sp.Integer(1) if i == j else sp.KroneckerDelta(i, j)
    if len(w) == 1:
        return lentry(w[0], i, j)
    d = shape(w[0])[1]
    if d == 1:
        return lentry(w[0], i, sp.Integer(1)) * wentry(w[1:], sp.Integer(1), j)
    return total(lambda s: lentry(w[0], i, s) * wentry(w[1:], s, j), "k", 1, d)


def lentry(l, i, j):
    if veil(l) and l.plain.startswith("@") and not TESTING:
        raise MathError(f"I cannot work with single entries inside a sum over the vectors ${l.plain[1:]}_i$. Use numbers as limits.")
    if l.t:
        i, j = j, i
    if l.inv or l.node and l.node[0] not in ("sum", "each", "diag"):
        raise MathError("The entries of a random vector are not supported yet. Write this with the whole vector." if is_rand(l) else "I cannot write out the entries of an inverse with a named size.")
    if l.node:
        op, e = l.node[:2]
        if op == "sum":
            return sp.Add(*[k * wentry(w, i, j) for k, w in e.list()])
        return e.xreplace({s: wentry(s.word, i, sp.Integer(1) if op == "diag" else j) for s in slots(e)}) * (wentry((), i, j) if op == "diag" else 1)
    if l.name in SPECIAL:
        return sp.Integer(1) if "1" in l.name else sp.Integer(0) if "0" in l.name else wentry((), i, j)
    return item(l.plain, *([i] if l.c == 1 else [j] if l.r == 1 else [i, j]), **({l.sign: True} if l.sign else {}), sym=bool(l.sym))


def spelled(a):
    """An atom such as xᵀAx or tr(A) as a sum over entries."""
    if a.kind == "inner":
        return wentry(a.word, sp.Integer(1), sp.Integer(1))
    if a.kind == "tr":
        return total(lambda s: wentry(a.word, s, s), "i", 1, shape(a.word[0])[0])
    raise MathError(f"I cannot write ${tex(a)}$ out in entries when its size has no value.")


def spell(e, only=None):
    """e with its atoms written out in entries. only: just the atoms that contain the vector with this plain name."""
    e = sp.sympify(e)
    m = {a: spelled(a) for a in e.free_symbols if isinstance(a, Atom) and a.kind != "E" and (only is None or any(l.plain == only for l in letters(a)))}
    return clean(e.xreplace(m)) if m else e


def rank_of(a):
    """The rank of a matrix of numbers. With names in it, the rank depends on their values."""
    m = numeric(a, "rank")
    if m.free_symbols:
        raise MathError("The rank depends on the values of the names in this matrix. Give them values first.")
    return sp.Integer(m.rank())


def rank(l):
    """The number of subscripts of an entry."""
    return 1 if l.r == 1 or l.c == 1 else 2


class Flex:
    """A multiple of the identity matrix whose size follows from context. Zero also stands for a zero vector."""
    def __init__(self, k=1):
        self.k = sp.sympify(k)
        self.free_symbols = self.k.free_symbols

    def latex(self):
        return r"\mathbf{0}" if self.k == 0 else ("" if self.k == 1 else tex(self.k)) + r"\mathbf{I}"

    _repr_latex_ = lambda self: with_letters(f"${self.latex()}$")


class Ones:
    """A multiple of the vector of ones, whose size follows from context."""
    def __init__(self, k=1, t=False):
        self.k, self.t = sp.sympify(k), t
        self.free_symbols = self.k.free_symbols

    def sized(self, n):
        m = mul(self.k, vector(r"\mathbf{1}", "1", n) if n != 1 else sp.Integer(1))
        return T(m) if self.t else m

    @property
    def shape(self):
        raise MathError("I cannot tell the size of $\\mathbf{1}$ here. Give it one, as in $\\mathbf{1}_n$.")

    r = c = shape

    def latex(self):
        return ("" if self.k == 1 else "-" if self.k == -1 else rf"\left({tex(self.k)}\right)" if self.k.is_Add else tex(self.k) + r"\,") + r"\mathbf{1}" + r"^{\top}" * self.t

    _repr_latex_ = lambda self: with_letters(f"${self.latex()}$")


def like(a, b):
    """a and b, where a vector of ones takes its size from the other one."""
    if isinstance(a, Ones) and is_any(b) and not isinstance(b, (Flex, Ones)):
        a = a.sized(b.shape[1 if a.t else 0])
    if isinstance(b, Ones) and is_any(a) and not isinstance(a, (Flex, Ones)):
        b = b.sized(a.shape[1 if b.t else 0])
    return a, b


def eye(k, r, c):
    if k == 0:
        return zero(r, c)
    if r != c:
        raise MathError(f"The identity matrix is square, so it does not fit a size of {dims(r, c)}.")
    return Matrix(sp.eye(int(r)) * k) if sp.sympify(r).is_Integer else Mat(r, c, {(): k})


def sized(a, like):
    """The zero vector, the ones, or the identity, with the size of another vector or matrix."""
    if not is_any(like) or isinstance(like, (Flex, Ones)):
        return a
    r, c = like.shape
    return a.sized(r) if isinstance(a, Ones) else zero(r, c) if a.k == 0 else eye(a.k, r, c)


def zero(r, c):
    return Matrix(sp.zeros(int(r), int(c))) if sp.sympify(r).is_Integer and sp.sympify(c).is_Integer else Mat(r, c, {})


def dims(r, c):
    return f"{r}×{c}".replace("*", "")


def size(x):
    return dims(*x.shape) if isinstance(x, Mat) or is_mat(x) else "an identity matrix" if isinstance(x, Flex) else "a scalar"


def article(x):
    return "a vector with " + str(max(x.shape)) + " entries" if 1 in x.shape else f"a {size(x)} matrix"


def fail(a, b):
    named = [s for s in (a, b) if isinstance(s, Mat)]
    return f"The sizes do not match: {size(a)} and {size(b)}." + (" Different names may be different sizes." if named else "")


def add(a, b, sign=1):
    a, b = like(tidy(a), tidy(b))
    if isinstance(a, Flex) and isinstance(b, Flex):
        return Flex(a.k + sign * b.k)
    if isinstance(a, Ones) and isinstance(b, Ones) and a.t == b.t:
        return Ones(a.k + sign * b.k, a.t)
    if isinstance(a, Flex) and is_any(b):
        a = eye(a.k, *b.shape)
    if isinstance(b, Flex) and is_any(a):
        b = eye(b.k, *a.shape)
    if is_any(a) != is_any(b):
        m = a if is_any(a) else b
        if isinstance(m, (Flex, Ones)):
            raise MathError("I cannot add a number and a " + ("matrix. Write $\\lambda\\mathbf{I}$ for a number on the diagonal." if isinstance(m, Flex) else "vector. Write $a\\mathbf{1}$ for a vector whose entries are all $a$."))
        raise MathError(f"I cannot add {size(a)} and {size(b)}. " + ("Write a bold $\\mathbf{1}$ for a vector of ones." if 1 in m.shape else "Write $\\lambda\\mathbf{I}$ if you mean a multiple of the identity."))
    if not is_any(a):
        return a + sign * b
    if a.shape != b.shape:
        raise MathError(fail(a, b))
    if isinstance(a, Mat) or isinstance(b, Mat):
        return build(a.r, a.c, a.list() + [(sign * k, w) for k, w in b.list()])
    return a + b if sign == 1 else a - b


def mul(a, b):
    a, b = tidy(sp.sympify(a) if isinstance(a, (int, float)) else a), tidy(sp.sympify(b) if isinstance(b, (int, float)) else b)
    if isinstance(a, Flex) and isinstance(b, Flex):
        return Flex(a.k * b.k)
    for x, y in ((a, b), (b, a)):                   # 𝟎ᵀ𝐱 is a number and 𝐗𝟎 is a vector, and the size of this 𝟎 is not known
        if isinstance(x, Flex) and x.k == 0 and is_any(y):
            out = Flex(0)
            out.vague = True
            return out
    if isinstance(a, Ones) or isinstance(b, Ones):
        a, b = (a.k, b) if isinstance(a, Flex) else (a, b.k) if isinstance(b, Flex) else (a, b)
        for x, y in ((a, b), (b, a)):
            if isinstance(x, Ones) and not is_any(y):
                return Ones(x.k * y, x.t)
        if isinstance(b, Ones) and not b.t and not isinstance(a, Ones):
            b = b.sized(a.shape[1])
        elif isinstance(a, Ones) and a.t and not isinstance(b, Ones):
            a = a.sized(b.shape[0])
        return mul(a, b) if not isinstance(a, Ones) and not isinstance(b, Ones) else (a if isinstance(a, Ones) else b).shape
    if isinstance(a, Flex):
        return mul(a.k, b) if is_any(b) else Flex(a.k * b)
    if isinstance(b, Flex):
        return mul(b.k, a) if is_any(a) else Flex(b.k * a)
    if not is_any(a) and not is_any(b):
        return a * b
    if not is_any(a) or not is_any(b):
        k, m = (b, a) if is_any(a) else (a, b)
        return m.map(lambda x: k * x) if isinstance(m, Mat) else m * k
    if a.shape[1] != b.shape[0]:
        hint = " For a dot product, write the first one with ᵀ." if a.shape == b.shape and a.shape[1] == 1 else ""
        raise MathError(f"The sizes do not fit: {size(a)} times {size(b)}.{hint}")
    if isinstance(a, Mat):
        return build(a.r, b.c, [(j * k, v + w) for j, v in a.list() for k, w in b.list()])
    return tidy(a * b)


def div(a, b):
    a, b = tidy(a), tidy(b)
    if is_any(b):
        raise MathError("I cannot divide by a matrix or vector. Use an inverse, or ⊘ for entry-by-entry division.")
    if b == 0:
        raise MathError("This divides by zero.")
    return mul(1 / sp.sympify(b), a) if is_any(a) else a / b


def composite(op, name, r, c, node, sym=False, inv=False):
    return Mat(r, c, {(Letter(name, name, r, c, False, inv, sym, (op,) + node),): sp.Integer(1)})


def single(m):
    """(coefficient, one-word matrix) for a matrix that is a multiple of a single product."""
    if len(m.terms) != 1:
        return sp.Integer(1), m
    (w, k), = m.terms.items()
    return k, Mat(m.r, m.c, {w: sp.Integer(1)})


def had(a, b, op="mul"):
    a, b = like(tidy(a), tidy(b))
    if isinstance(a, Ones) and isinstance(b, Ones) and a.t == b.t:
        return Ones(a.k * b.k if op == "mul" else a.k / b.k, a.t)
    if not (is_any(a) and is_any(b)) or isinstance(a, Flex) or isinstance(b, Flex) or a.shape != b.shape:
        raise MathError(f"Entry-by-entry operations need two vectors or matrices of the same size, not {size(a)} and {size(b)}.")
    if is_mat(a):
        return Matrix(a.rows, a.cols, lambda i, j: a[i, j] * b[i, j] if op == "mul" else a[i, j] / b[i, j])
    if op == "div" and not b.terms:
        raise MathError("This divides by zero.")
    return by_entry((lambda x, y: x * y) if op == "mul" else lambda x, y: x / y, a, b)


def hpow(a, p):
    a, p = tidy(a), sp.sympify(p)
    if not is_any(a) or isinstance(a, Flex):
        raise MathError("An entry-by-entry power needs a matrix or vector.")
    if is_mat(a):
        return a.applyfunc(lambda x: x**p)
    return by_entry(lambda x: x**p, a)


# ---------------------------------------------------------------- functions of the entries of vectors with a named size
class Slot(Bound):
    """One entry of a vector or matrix, inside a function that is taken entry by entry."""
    compare = order
    __slots__ = ("word",)

    def __new__(cls, word):
        known = {word[0].sign: True} if len(word) == 1 and word[0].sign else {}
        s = sp.Symbol.__xnew__(cls, entry_text(word) if veiled(word) else wtex(word), real=True, **known)
        s.word = word
        return s

    def _hashable_content(self):
        return sp.Symbol._hashable_content(self) + (self.word,)


def slots(e):
    return sorted((s for s in e.free_symbols if isinstance(s, Slot)), key=lambda s: wkey(s.word))


def entrywise(l):
    return bool(l.node) and l.node[0] == "each" and not l.t


def ones(r):
    return Letter(r"\mathbf{1}", "1", r, sp.Integer(1), False, False, False, None)


def cell(w):
    """An entry of a product of letters."""
    if all(l.name == r"\mathbf{1}" for l in w) and w:
        return sp.Integer(1)
    if len(w) == 1 and w[0].node and w[0].node[0] == "each":
        return w[0].node[1].xreplace({s: Slot(turn(s.word)) for s in slots(w[0].node[1])}) if w[0].t else w[0].node[1]
    if not w or any(l.node and l.node[0] == "diag" for l in w):
        raise MathError("I cannot take a function of the entries of a diagonal matrix with a named size.")
    return Slot(w)


def tame(e):
    """An expression in the entries as a sum of terms, with logarithms of products split."""
    e = sp.sympify(e)
    if e.has(sp.log):
        e = e.replace(sp.log, lambda x: sp.expand_log(sp.log(within(1, lambda: sp.factor(sp.together(x)), x))))
    e = e.replace(lambda p: p.is_Pow and p.base.is_Add and p.exp.is_Integer and p.exp > 1, lambda p: sp.expand(p, deep=False))
    return sp.expand_mul(sp.expand_power_exp(e), deep=False) if e.count_ops() < 400 else e


def neat(e, prove=False):
    """The shortest of a few ways to write an expression in the entries, or 0 when it is 0."""
    out = [tame(e)]
    for s in slots(e):
        t = sp.Dummy(positive=True)
        for sign in (-1, 1):                        # a fraction in e^z or in e^-z
            q = sp.expand_power_exp(e).xreplace({sp.exp(k * s): t**(k * sign) for k in range(-6, 7)})
            if q.has(t) and not q.has(s) or q.has(t) and q.is_rational_function(t):
                r = within(1, lambda: sp.apart(sp.together(q), t)) if q.is_rational_function(t) else None
                if r is not None:
                    out.append(tame(r.subs(t, sp.exp(sign * s))))
    if prove and out[0] != 0 and (0 in out or within(3, lambda: vanishes(e.xreplace({s: sp.Dummy(real=True) for s in slots(e)})), False)):
        return sp.Integer(0)
    return min(out, key=lambda x: (len(sp.Add.make_args(x)), x.count_ops() + x.count(sp.exp), x is not out[0], len(str(x))))


def etex(e, tight=False, one=False):
    """LaTeX for an expression in the entries of vectors."""
    up = lambda x: rf"\left({x}\right)"
    if one and slots(e) or any(veiled(s.word) for s in slots(e)):       # inside a sum over i: ordinary products of numbers
        names = {s: entry_text(s.word, len(s.word) > 1) for s in slots(e)}
        s = tex(e.xreplace({s: sp.Symbol(n, real=True) for s, n in names.items()}))
        for n in names.values():                    # e^{(x)} and ((x))^2
            s = s.replace(up(n), n).replace(f"e^{{{n}}}", f"e^{{{unwrap(n)}}}").replace(rf"\frac{{{n}}}", rf"\frac{{{unwrap(n)}}}") if n.startswith(r"\left(") else s
        return up(s) if tight and e.is_Add else s
    if not slots(e):
        s = tex(e)
        return up(s) if tight and e.is_Add else s
    if isinstance(e, Slot):
        return up(e.name) if tight and (len(e.word) > 1 or "^" in e.name) else e.name
    if e.is_Add:
        ts = sorted(e.args, key=lambda t: (bool(slots(t)), t.could_extract_minus_sign(), wkey(slots(t)[0].word) if slots(t) else ()))
        out = ""
        for t in ts:
            s = etex(t)
            out += s if not out or s.startswith("-") else "+" + s
        return up(out) if tight else out
    if e.is_Mul:
        if e.could_extract_minus_sign():
            s = "-" + etex(-e, e.is_Mul and (-e).is_Add)
            return up(s) if tight else s
        a, b = sp.fraction(e)
        up_ = [f for f in sp.Mul.make_args(b) if f.is_Pow and f.base == sp.E or isinstance(f, sp.exp)]
        if up_ and sp.Mul(*up_) != b:               # e^-z / (1 + e^-z)^2
            a, b = a / sp.Mul(*up_), b / sp.Mul(*up_)
        if b != 1 and slots(b):
            fs = [f for f in sp.Mul.make_args(a) if isinstance(f, Slot)]
            if not a.is_number and slots(a) and all(isinstance(f, Slot) or f.is_Pow and isinstance(f.base, Slot) and f.base != sp.E for q in (a, b) for f in sp.Mul.make_args(q) if slots(f)):
                s = rf"{etex(a, True)}\oslash {etex(b, True)}"
                return up(s) if tight else s
            rest = a / sp.Mul(*fs)
            s = r"\odot ".join([*[etex(f, True) for f in fs], rf"\frac{{{etex(rest)}}}{{{etex(b)}}}"])
            return up(s) if tight and fs else s
        k, fs = e.as_independent(*slots(e), as_Add=False)
        if isinstance(fs, Slot) and sp.fraction(k)[0] in (1, -1) and not sp.fraction(k)[1].is_Integer:      # Kq/√d
            s = rf"\frac{{{fs.name}}}{{{tex(sp.fraction(k)[1])}}}"
            return up(s) if tight else s
        fs = sorted(sp.Mul.make_args(fs), key=lambda f: (not isinstance(f, Slot), wkey(slots(f)[0].word)))
        s = (tex(k) if not k.is_Add else up(tex(k))) if k != 1 else ""
        s += (r"\," if s else "") + r"\odot ".join(etex(f, True) for f in fs)
        return up(s) if tight and len(fs) > 1 else s
    if isinstance(e, sp.exp) or e.is_Pow and e.base == sp.E:
        return rf"\mathrm{{e}}^{{{unwrap(etex(e.exp if e.is_Pow else e.args[0]))}}}"
    if e.is_Pow:
        b, p = e.as_base_exp()
        if p == sp.Rational(1, 2):
            return rf"\sqrt{{{etex(b)}}}"
        if p.is_negative and not isinstance(b, Slot):
            return rf"\frac{{1}}{{{etex(1 / e)}}}"
        s = etex(b, True)
        return rf"{s if isinstance(b, Slot) or s.startswith(chr(92) + 'left(') else up(s)}^{{\odot {etex(p)}}}"
    x = sp.Symbol("ENTRY", **({"real": True} if isinstance(e, sp.DiracDelta) else {"positive": True}))      # ln(…), tanh(…), and so on
    return tex(e.func(x)).replace("ENTRY", etex(e.args[0])) if len(e.args) == 1 else tex(e)


def unwrap(s):
    """Without the brackets around all of it: e^{(x)} is e^{x}."""
    if not (s.startswith(r"\left(") and s.endswith(r"\right)")):
        return s
    depth = 0
    for m in re.finditer(r"\\(left|right)(?![a-zA-Z])", s):
        depth += 1 if m[1] == "left" else -1
        if depth == 0:
            return s[6:-7] if m.end() == len(s) - 1 else s
    return s


def by_letter(g, r, c, op="each"):
    """The vector with entries g, or the diagonal matrix with g on its diagonal, as one letter."""
    name = etex(g, True)
    name = name if op == "each" or name.startswith(r"\left(") else rf"\left({name}\right)"
    name = rf"\operatorname{{diag}}{name}" if op == "diag" else name
    return Letter(name, name, sp.sympify(r), sp.sympify(c), False, False, op == "diag", (op, g, *[Mat(r, 1 if op == "diag" else c, {s.word: sp.Integer(1)}) for s in slots(g)]))


def in_terms(e, r, c, op="each"):
    """The terms of a vector (or a diagonal matrix) with the entries e."""
    out = []
    for t in sp.Add.make_args(tame(e)):
        k, g = t.as_independent(*slots(t), as_Add=False) if slots(t) else (t, sp.Integer(1))
        one = () if op == "diag" else (ones(r),) if c == 1 else (flip(ones(c)),) if r == 1 else (ones(r), flip(ones(c)))
        out.append((k, one if g == 1 else g.word if isinstance(g, Slot) and op == "each" else (by_letter(g, r, c, op),)))
    return out


def by_entry(f, *ms):
    """f taken entry by entry."""
    r, c = ms[0].shape
    if r == 1 and c != 1:
        return T(by_entry(f, *map(T, ms)))
    return build(r, c, in_terms(f(*[sp.Add(*[k * cell(w) for k, w in m.list()]) for m in ms]), r, c))


def add_entries(e, r):
    """The sum of the entries of a vector with the entries e."""
    out = sp.Integer(0)
    for t in sp.Add.make_args(tame(e)):
        k, g = t.as_independent(*slots(t), as_Add=False) if slots(t) else (t, sp.Integer(1))
        ws = [f.base.word if f.is_Pow else f.word for f in sp.Mul.make_args(g) for _ in range(int(f.exp) if f.is_Pow else 1)] if all(isinstance(f, Slot) or f.is_Pow and isinstance(f.base, Slot) and f.exp == 2 for f in sp.Mul.make_args(g)) else []
        if g == 1:
            out += k * r
        elif 0 < len(ws) < 3:
            out += k * inner((turn(ws[1]) if len(ws) == 2 else (flip(ones(r)),)) + ws[0])
        else:
            bare = [f for f in sp.Mul.make_args(g) if isinstance(f, Slot)][:1]
            name = rf"{OPEN}\sum_{{{BOUND}=1}}^{{{tex(r)}}}" + etex(g, True) + SHUT if any(veiled(s.word) for s in slots(g)) else (wtex(turn(bare[0].word)) + etex(g / bare[0], True)) if bare else r"\mathbf{1}^{\top}" + etex(g, True)
            out += k * Atom("inner", (flip(ones(r)), by_letter(g, r, 1)), name, **({"positive": True} if g.is_positive else {"nonnegative": True} if g.is_nonnegative else {}))
    return out


def fold(k, w):
    """diag(u) v is u ⊙ v."""
    todo, out = [(k, w)], []
    while todo:
        k, w = todo.pop()
        i = next((i for i, l in enumerate(w) if l.node and l.node[0] == "diag" and not l.inv), None)
        while i is not None:
            e, r = w[i].node[1], w[i].r
            end = next((p for p in range(i + 1, len(w)) if shape(w[p])[1] == 1), None)
            start = next((p for p in range(i - 1, -1, -1) if shape(w[p])[0] == 1), None)
            if end is not None and all(shape(l)[0] != 1 for l in w[i + 1:end + 1]):
                todo += [(k * j, w[:i] + v + w[end + 1:]) for j, v in in_terms(e * cell(w[i + 1:end + 1]), r, 1)]
            elif start is not None and all(shape(l)[1] != 1 for l in w[start:i]):
                todo += [(k * j, w[:start] + turn(v) + w[i + 1:]) for j, v in in_terms(e * cell(turn(w[start:i])), r, 1)]
            elif i + 1 < len(w) and w[i + 1].node and w[i + 1].node[0] == "diag" and not w[i + 1].inv:
                todo += [(k * j, w[:i] + v + w[i + 2:]) for j, v in in_terms(e * w[i + 1].node[1], r, r, "diag")]
            else:
                i = next((q for q in range(i + 1, len(w)) if w[q].node and w[q].node[0] == "diag" and not w[q].inv), None)
                continue
            break
        else:
            out.append((k, w))
    return out


def with_values(l, e, ms):
    """The letter with the entries e, after its vectors became ms."""
    ms = [zero(l.r, 1 if l.node[0] == "diag" else l.c) if isinstance(m, Flex) else m for m in ms]
    old = slots(l.node[1])
    if all(isinstance(m, Mat) for m in ms):
        r, c = ms[0].shape
        x = e.xreplace({s: sp.Add(*[k * cell(w) for k, w in m.list()]) for s, m in zip(old, ms)})
        c = r if l.node[0] == "diag" else c
        return build(r, c, in_terms(x, r, c, l.node[0]))
    ms = [m if is_mat(m) else Matrix([[m]]) for m in ms]
    out = Matrix(*ms[0].shape, lambda i, j: on_corner(e, lambda q: q.xreplace({s: m[i, j] for s, m in zip(old, ms)})))
    return Matrix(sp.diag(*out)) if l.node[0] == "diag" else tidy(out)


def gather(d, prove=False):
    """Terms Pu + Pv of a vector as P(u + v), where the entries of u + v can be simplified together."""
    if isinstance(d, Mat) and d.r == 1 and d.c != 1:
        return T(gather(T(d), prove))
    if not isinstance(d, Mat):
        return d
    if d.c != 1:
        for side in (lambda x: x, T) if any(l.node and l.node[0] == "each" for w in d.terms for l in w) else ():       # u xᵀ + v xᵀ is (u + v) xᵀ
            d, parts, rest = side(d), {}, []
            for w, k in d.terms.items():
                i = next((i for i in range(1, len(w)) if shape(w[i])[0] == 1), None)
                if i is None:
                    rest.append((k, w))
                else:
                    parts.setdefault(w[i:], {})[w[:i]] = k
            d = side(build(d.r, d.c, rest + [(k, w + q) for q, ws in parts.items() for w, k in gather(Mat(d.r, 1, ws), prove).terms.items()]))
        for v in sorted({(w[:i], w[i + 1:]) for w in d.terms for i, l in enumerate(w) if l.node and l.node[0] == "diag"}, key=lambda v: -len(v[0] + v[1])):
            p, q = v
            mine = {w: w[len(p)].node[1] if w != p + q else sp.Integer(1) for w in d.terms if w == p + q or len(w) == len(p + q) + 1 and w[:len(p)] == p and w[len(p) + 1:] == q and w[len(p)].node and w[len(p)].node[0] == "diag"}
            r = shape(q[0])[0] if q else d.r
            new = neat(sp.Add(*[d.terms[w] * e for w, e in mine.items()]), prove)
            d = build(d.r, d.c, [(k, w) for w, k in d.terms.items() if w not in mine] + [(k, p + w + q) for k, w in in_terms(new, r, r, "diag") if new != 0])
        return d
    for p in sorted({w[:-1] for w in d.terms if w and entrywise(w[-1])}, key=lambda p: -len(p)):
        mine = [w for w in d.terms if len(w) > len(p) and w[:len(p)] == p]
        r = shape(p[-1])[1] if p else d.r
        new = neat(sp.Add(*[d.terms[w] * cell(w[len(p):]) for w in mine]), prove)
        d = build(d.r, d.c, [(k, w) for w, k in d.terms.items() if w not in mine] + [(k, p + w) for k, w in in_terms(new, r, 1) if new != 0])
    return d


def gather_sums(e):
    """1ᵀu + 1ᵀv as 1ᵀ(u + v), where the entries of u + v can be simplified together."""
    of = lambda x: {a for a in x.free_symbols if isinstance(a, Atom) and a.kind == "inner" and len(a.word) == 2 and entrywise(a.word[1]) and a.word[0].name == r"\mathbf{1}"}
    for r in {a.word[1].r for a in of(e)}:
        seen, u, rest = {s for a in of(e) for s in slots(a.word[1].node[1])}, sp.Integer(0), sp.Integer(0)
        for t in sp.Add.make_args(grow(e)):
            f = next((a for a in of(t) if a.word[1].r == r and sp.degree(t, a) == 1), None)
            if f is not None:
                u += t / f * f.word[1].node[1]
                continue
            best = None
            for a in sorted((a for a in t.free_symbols if isinstance(a, Atom) and a.kind == "inner" and t.is_polynomial(a) and sp.degree(t, a) == 1), key=str):
                for i in range(1, len(a.word)):
                    if shape(a.word[i])[0] == r:
                        x, y = cell(turn(a.word[:i])), cell(a.word[i:])
                        best = max([best, (len({x, y} & seen), i, t / a * x * y)] if best else [(len({x, y} & seen), i, t / a * x * y)], key=lambda q: q[:2])
            if best and best[0]:
                u += best[2]
            elif not best and r.free_symbols and not (t / r).has(*r.free_symbols):
                u += t / r
            else:
                rest += t
        e = rest + add_entries(neat(u, True), r)
    return e


def inside(e, l):
    """The numbers in e, such as wᵀw, that depend on the letter l."""
    return sorted((s for s in e.free_symbols if isinstance(s, Atom) and any(l.name in names(x) for x in s.word)), key=str)


def pull(g, w, l):
    """The gradient of gᵀw with respect to the letter l, where g is held fixed. This is one step of backpropagation."""
    out = zero(l.r, l.c)
    for i, x in enumerate(w):
        if l.name not in names(x) - {s.name for d in (x.r, x.c) for s in d.free_symbols}:
            continue
        left, right = w[:i], w[i + 1:]
        if entrywise(x) and not right:
            back = mul(T(Mat(shape(w[0])[0], x.r, {left: sp.Integer(1)})), g) if left else g
            e = x.node[1]
            for s in slots(e):
                if any(l.name in names(q) for q in s.word):
                    out = add(out, pull(by_entry(lambda a: a * diff_(e, s), back), s.word, l))
            for s in inside(e, l):                  # a number such as wᵀw in tanh((wᵀw) u)
                out = add(out, mul(tidy(mul(T(by_entry(lambda a: a * diff_(e, s), back)), Mat(x.r, 1, {(ones(x.r),): sp.Integer(1)}))), grad(s, Mat(l.r, l.c, {(l,): sp.Integer(1)}))))
        elif x.name == l.name and not x.node:
            for k, v in g.list():
                v = turn(v) + left
                out = add(out, build(l.r, l.c, [(-k, turn(v + (x,)) + turn((x,) + right) if not x.t else (x,) + right + v + (x,))] if x.inv else [(k, turn(v) + turn(right) if not x.t else right + v)]))
        else:
            raise MathError(f"${l.name}$ is inside an inverse here, and I cannot differentiate that with a named size. Use a number for the size.")
    return out


def jacobian(d, l):
    """The derivative of a vector with respect to the row vector lᵀ."""
    w = Mat(l.r, l.c, {(l,): sp.Integer(1)})
    out = zero(d.r, l.r)
    for k, v in d.list():
        if any(l.name in names(x) for x in v[:-1]):
            raise MathError("I cannot take this second derivative with a named size. Use a number for the size.")
        out = add(out, mul(Mat(d.r, 1, {v: sp.Integer(1)}), T(grad(k, w))))
        if v and v[-1].name == l.name and not v[-1].t and not v[-1].inv:
            out = add(out, Mat(d.r, l.r, {v[:-1]: k}))
        elif v and entrywise(v[-1]) and l.name in names(v[-1]):
            e, r = v[-1].node[1], v[-1].r
            for s in slots(e):
                if any(l.name in names(q) for q in s.word):
                    part = mul(build(r, r, in_terms(diff_(e, s), r, r, "diag")), jacobian(Mat(r, 1, {s.word: sp.Integer(1)}), l))
                    out = add(out, mul(k, mul(Mat(d.r, r, {v[:-1]: sp.Integer(1)}), part) if v[:-1] else part))
            for s in inside(e, l):
                part = mul(build(r, 1, in_terms(diff_(e, s), r, 1)), T(grad(s, w)))
                out = add(out, mul(k, mul(Mat(d.r, r, {v[:-1]: sp.Integer(1)}), part) if v[:-1] else part))
        elif v and l.name in names(v[-1]):
            raise MathError("I cannot take this second derivative with a named size. Use a number for the size.")
    return out


def inverse(a):
    if isinstance(a, Flex):
        return Flex(1 / a.k)
    if a.shape[0] != a.shape[1]:
        raise MathError(f"Only a square matrix has an inverse, and this one is {size(a)}.")
    if is_mat(a):
        if a.det().equals(0):
            raise Finding("This matrix has no inverse, because its determinant is 0.")
        return a.inv()
    if not a.terms:
        raise MathError("The zero matrix has no inverse.")
    note("Inverses are assumed to exist.")
    k, m = single(a)
    if len(m.terms) == 1:
        w = next(iter(m.terms))
        if all(l.r == l.c for l in w):
            out = Mat(a.r, a.c, {(): 1 / k})
            for l in reversed(w):
                if l.node and l.node[0] == "inv" and l.inv:
                    out = mul(out, T(l.node[1]) if l.t else l.node[1])
                else:
                    out = mul(out, Mat(l.r, l.c, {(l._replace(inv=not l.inv),): sp.Integer(1)}))
            return out
    return mul(1 / k, composite("inv", rf"\left({m.latex()}\right)", a.r, a.c, (m,), T(m) == m, True))


def power(a, n):
    a, n = tidy(a), scalar(n, "An exponent")
    if isinstance(a, Flex):
        return Flex(a.k**n)
    if not is_any(a):
        return sp.sympify(a)**n
    if a.shape[0] != a.shape[1]:
        raise MathError(f"I can only raise a square matrix to a power, and this one is {size(a)}. For entry-by-entry powers, write ⊙ before the exponent.")
    n = sp.sympify(n)
    if not n.is_Integer or abs(n) > 50:
        if is_mat(a) and n.is_integer is False or n.is_Rational:
            raise MathError("A matrix power needs a whole number as its exponent.")
        if is_mat(a) and n.is_integer:
            return Matrix(a**n)
        raise MathError("A matrix power needs a whole number as its exponent.")
    base, out = (inverse(a) if n < 0 else a), eye(sp.Integer(1), *a.shape)
    for _ in range(abs(int(n))):
        out = mul(out, base)
    return out


def T(a):
    a = tidy(a)
    if isinstance(a, Ones):
        return Ones(a.k, not a.t)
    if isinstance(a, Mat):
        return build(a.c, a.r, [(k, turn(w)) for k, w in a.list()])
    return a.T if is_mat(a) else a


def trace(a):
    a = square(a, "A trace")
    if not is_any(a):
        return a
    if is_mat(a):
        return a.trace()
    total = sp.Integer(0)
    for k, w in a.list():
        if not w:
            total += k * a.r
            continue
        if len(w) == 1 and w[0].node and w[0].node[0] == "diag" and not w[0].inv:
            total += k * add_entries(w[0].node[1], a.r)
            continue
        for i in range(len(w)):                     # tr(abᵀ) = bᵀa
            if shape(w[i])[0] == 1:
                total += k * build(1, 1, [(1, w[i:] + w[:i])])
                break
        else:
            m = around(w)
            if m is not None:
                total += k * trace(m)
                continue
            v = w
            while len(v) > 1 and v[-1] == v[0]._replace(inv=not v[0].inv):
                v = v[1:-1]
            v = cancel(v)
            total += k * (trace_atom(v) if v else a.r)
    return total


def around(w):
    """A simpler matrix with the same trace: tr(X (XᵀX)⁻¹ Xᵀ) = tr((XᵀX)⁻¹ XᵀX), which counts the columns of X."""
    for i, l in enumerate(w):
        if l.inv and l.node and l.node[0] == "inv":
            turned = w[i:] + w[:i]
            m = build(l.r, l.r, [(sp.Integer(1), turned)])
            if m.terms != {turned: 1}:
                return m
    return None


def det(a):
    a = square(a, "A determinant")
    if not is_any(a):
        return a
    if is_mat(a):
        return grow(sp.Matrix(a).det()) if a.free_symbols else sp.Matrix(a).det()
    if not a.terms:
        return sp.Integer(0)
    k, m = single(a)
    if () in a.terms and len(a.terms) == 2:         # det(cI + uvᵀ) = c^(n-1) (c + vᵀu)
        (w, c), = [(w, c) for c, w in a.list() if w]
        i = next((i for i in range(1, len(w)) if shape(w[i - 1])[1] == 1 and shape(w[i])[0] == 1), None)
        if i:
            one = a.terms[()]
            return one**(a.r - 1) * (one + c * trace(build(a.r, a.r, [(sp.Integer(1), w)])))
    if len(m.terms) == 1:
        w, out = next(iter(m.terms)), sp.Integer(1)
        if all(l.r == l.c for l in w):
            for l in w:
                d = Atom("det", (l._replace(t=False, inv=False),), rf"\det\left({l.name}\right)", **({{"definite": "positive", "semidefinite": "nonnegative"}[l.sym]: True} if l.sym in ("definite", "semidefinite") else {}))
                out *= 1 / d if l.inv else d
            return k**a.r * out
    node = Letter(m.latex(), m.latex(), a.r, a.c, False, False, T(m) == m, ("sum", m))
    return k**a.r * Atom("det", (node,), rf"\det\left({m.latex()}\right)")


def square(a, what):
    a = tidy(a)
    if isinstance(a, Flex):
        raise MathError(f"{what} of $\\mathbf{{I}}$ needs its size. Declare it, as in $\\mathbf{{I}}\\in\\mathbb{{R}}^{{n\\times n}}$.")
    if is_any(a) and a.shape[0] != a.shape[1]:
        raise MathError(f"{what} needs a square matrix, and this one is {size(a)}.")
    return a


def numeric(a, what):
    if not is_mat(a):
        raise MathError(f"{what} needs a matrix whose size is a number.")
    return a


def no_bar(sym, x):
    """The name z̄, which is a name of its own, as for a mean. Not next to a z that is not real, where it would be read as the conjugate."""
    try:
        x = x()
    except (NameError, MathError):                  # z has no value
        return sym
    if any(isinstance(q, sp.Basic) and not is_any(q) and (unreal(q) or type(q) is sp.Dummy and q.is_real is None) and grow(sp.im(q)) != 0 for q in (x if is_mat(x) else [x])):
        raise MathError("I do not know complex conjugates yet. For $z\\bar{z}$, write $|z|^2$.")
    return sym


def unreal(e):
    """Can e be a number that is not real? It has the imaginary unit in it, or a name declared with ℂ."""
    return isinstance(e, sp.Basic) and (e.has(sp.I) or any(type(q) is sp.Symbol and q.is_real is None for q in loose(e)) or any(q.is_real is None for q in e.atoms(sp.Indexed)))


def modulus(a):
    """|a|, refused where a is not a real number, as in |ln(-2)|."""
    a = sp.sympify(a)
    if a.is_number and a.is_real is False:
        raise MathError("What is inside this absolute value has no real value here.")
    return sp.Abs(a)


def bars(a):
    """|xᵀy|, or the determinant |2𝚺|."""
    a = tidy(a)
    if is_any(a) and not isinstance(a, (Flex, Ones)) and a.shape[0] == a.shape[1]:
        note("The bars around a matrix are read as a determinant.")
        return det(a)
    return modulus(scalar(a, "An absolute value"))


def norm(a, kind=None):
    a = tidy(a)
    if not is_any(a):
        return sp.Abs(a)
    if isinstance(a, Flex) and a.k == 0:
        return sp.Integer(0)
    if isinstance(a, Flex) or 1 not in a.shape and kind != "F":
        raise MathError("Say which matrix norm you mean, such as ‖A‖ with subscript F.")
    if isinstance(a, Mat) and complex_parts(a):
        raise MathError("I know the norm of a vector or matrix with complex entries only when its size is a number.")
    if kind in (None, "2", "F"):
        if is_mat(a):
            return sp.sqrt(sum(sp.Abs(x)**2 if unreal(x) else x**2 for x in a))
        return sp.sqrt(trace(mul(T(a), a)) if a.shape[0] != 1 else mul(a, T(a)))
    if not is_mat(a):
        raise MathError("With a named size, only the usual (Euclidean) norm is supported.")
    if kind == "1":
        return sum(sp.Abs(x) for x in a)
    if kind in (r"\infty", "oo"):
        return sp.Max(*[sp.Abs(x) for x in a])
    raise MathError(f"I do not know the norm with subscript {kind}.")


def scalar(a, what="This function"):
    a = tidy(a)
    if is_any(a):
        raise MathError(f"{what} needs a number, not {size(a) if 1 not in getattr(a, 'shape', ()) else 'a vector'}." + (" For the square root of each entry, use the exponent ⊙1/2." if what == "A square root" else ""))
    return a


def each(f, x, name):
    """A function of a number, used on a vector entry by entry."""
    x = tidy(x)
    if not is_any(x):
        return f(x)
    if isinstance(x, Ones):
        return Ones(f(x.k), x.t)
    if is_mat(x) and 1 in x.shape:
        note(f"${name}$ is applied to each entry of the vector.")
        return x.applyfunc(f)
    if isinstance(x, Mat) and 1 in x.shape:
        note(f"${name}$ is applied to each entry of the vector.")
        return by_entry(f, x)
    raise MathError(f"${name}$ works on numbers and vectors, not on a matrix.")


def largest(x, name):
    """max(z) and min(z) of one vector."""
    x = tidy(x)
    if not is_any(x):
        return x
    if is_mat(x):
        return (sp.Max if "max" in name else sp.Min)(*x)
    raise MathError(f"The {'largest' if 'max' in name else 'smallest'} entry of a vector whose size is a letter is not supported. For the maximum of each entry and 0, write ${name}(\\mathbf{{z}},0)$.")


def softmax(z):
    z = tidy(z)
    if not is_any(z) or isinstance(z, (Flex, Ones)) or 1 not in z.shape:
        raise MathError("softmax takes a vector.")
    e = each(sp.exp, z, "e^x")
    return mul(e, 1 / scalar(sum(e) if is_mat(e) else mul(Ones(sp.Integer(1), True), e if e.shape[1] == 1 else T(e))))


def relu(x):
    return each(lambda u: sp.Max(u, 0), x, r"\max(x, 0)")


def primed(f, x, k, name):
    """f'(x) for a function that is built in."""
    u = sp.Dummy("u", real=True)
    g = f(u)
    for _ in range(k):
        g = diff_(g, u)
    return each(lambda q: g.xreplace({u: q}), x, name + "'" * k)


def may_square(a):
    """The right side of σ² := a."""
    if sp.sympify(a).is_negative:
        raise MathError("A square cannot be negative.")
    return a


def gamma(a):
    a = sp.sympify(a)
    if a.is_Integer and a <= 0:
        raise MathError("The gamma function is not defined at 0, -1, -2, and so on.")
    return sp.gamma(a)


def beta(a, b):
    return gamma(a) * gamma(b) / gamma(a + b)


def root(a, n):
    """A real root when one exists: the cube root of -8 is -2."""
    n = sp.sympify(n)
    if n.is_Integer and n > 1 and n % 2 and not a.is_nonnegative and a.is_real is not False and not a.has(sp.I):
        return -sp.root(-a, n) if a.is_nonpositive else sp.sign(a) * sp.root(sp.Abs(a), n)
    return sp.root(a, n)


# ---------------------------------------------------------------- names that got a new meaning after a result was found
def at(value, new):
    """An earlier result with names replaced by what they stand for now."""
    if isinstance(value, Check):
        return Check(*[at(s, new) for s in value.sides], rel=value.rel, digits=value.digits, given=[at(g, new) for g in value.given], where=[(k, at(g, new)) for k, g in value.where])
    for s in symbols(value) if isinstance(value, (sp.Basic, Mat, Flex)) or is_mat(value) else ():
        v = new.get(s.name) if isinstance(s, sp.Symbol) and not isinstance(s, (sp.Dummy, Atom, Random, Sample)) and not label(s) else None
        if isinstance(v, sp.Basic) and v.is_number and not okay(s, v):
            raise MathError(f"This was found when ${tex(s)}$ was {kind_of(s)}, and now it is ${tex(v)}$. Put the definition again below the new value.")
    try:
        out = refill(value, new)
    except TypeError as e:
        if "non-real" not in str(e):
            raise
        raise MathError("With these values this has no real value.")
    if isinstance(out, sp.Basic) and out.has(sp.I) and (randoms(value) or value.has(sp.Integral, sp.Piecewise)) and not value.has(sp.I):
        raise MathError("With these values this contains the square root or logarithm of a negative number, so it has no real value.")
    return out


def refill(value, new):
    if isinstance(value, (Solutions, Region, list, tuple)):
        raise MathError("This uses a list of solutions whose names have changed since. Run solve again below the new definition.")
    if isinstance(value, Flex):
        return Flex(fill(value.k, new))
    if isinstance(value, Ones):
        return Ones(fill(value.k, new), value.t)
    if isinstance(value, Mat):
        out = zero(fill(value.r, new), fill(value.c, new))
        for k, w in value.list():
            c = fill(k, new)
            if c.has(sp.zoo, sp.nan) and not k.has(sp.zoo, sp.nan):
                raise MathError("With these values this divides by zero.")
            out = add(out, mul(c, product(w, new, value.r)))
        return out
    if is_mat(value):
        return value.applyfunc(lambda e: fill(e, new))
    return fill(value, new) if isinstance(value, sp.Basic) else value


def product(w, new, r):
    if not w:
        return eye(sp.Integer(1), fill(r, new), fill(r, new))
    return tidy_product([meaning(l, new) for l in w])


def tidy_product(ms):
    """Multiply left to right, starting where a 1x1 result cannot hide a size."""
    out = ms[0]
    for m in ms[1:]:
        out = mul(out, m) if is_any(out) and is_any(m) else out * m if not is_any(m) else mul(out, m)
    return out


def meaning(l, new):
    """What one letter of a product stands for now."""
    if l.node and not (is_rand(l) and l.name in new):
        op, args = l.node[0], [at(x, new) for x in l.node[1:]]
        if op == "rand":
            m = rvector(l.name, l.plain, zero(fill(l.r, new), sp.Integer(1)), *args)
            return T(m) if l.t else m
        m = {"inv": lambda: args[0], "sum": lambda: args[0], "each": lambda: with_values(l, args[0], args[1:]), "diag": lambda: with_values(l, args[0], args[1:])}[op]()
    elif veil(l) and l.name not in new:             # a sum over the vectors x_1, ..., x_n
        r, c = fill(l.r, new), fill(l.c, new)
        name = l.plain.lstrip("@")
        if l.plain.startswith("@") and (r.is_Integer or c.is_Integer) and not TESTING:
            raise MathError(f"A sum over ${name}_i$ was found when its sizes were letters. Put that line again below the line that gives ${tex(l.r if r.is_Integer else l.c)}$ its value.")
        m = Mat(r, c, {(rows(name, c, r, l.sign) if l.plain.startswith("@") else hidden_list(name, r, l.sign),): sp.Integer(1)}) if not r.is_Integer and not c.is_Integer else vector(l.name, l.plain, r, c, l.sym, **({l.sign: True} if l.sign else {}))
    elif l.name == r"\mathbf{1}":                   # its size is its own: 1ᵀ X 1 has two of them
        m = vector(l.name, l.plain, fill(l.r, new), fill(l.c, new))
    elif l.name in new:
        m = new[l.name]
        r, c = fill(l.r, new), fill(l.c, new)
        if isinstance(m, Flex):                     # x := 0
            m = eye(m.k, r, c)
        if is_any(m) and m.shape != (r, c):
            raise MathError(f"${l.name}$ was declared as {dims(r, c)}, but its value is {size(m)}. Give the size a value too.")
    else:
        one = next((n for n in new if item_index(n, l.plain, rank(l)) is not None), None)
        if one:
            raise MathError(f"The size of ${l.name}$ is a letter, so its entry ${one}$ cannot change on its own. Give the size a number, or give all of ${l.name}$ a value.")
        m = vector(l.name, l.plain, fill(l.r, new), fill(l.c, new), l.sym, **({l.sign: True} if l.sign else {}))
    if l.sign and is_mat(m) and any(q.is_number and (q < 0) == True or l.sign == "positive" and q == 0 for q in m):
        raise MathError(f"A line above says that the entries of ${l.name}$ are {'positive' if l.sign == 'positive' else 'at least 0'}, and this was found with that. Put the definition again below the new value.")
    if l.inv:
        m = inverse(m) if is_any(m) else 1 / m
    return T(m) if l.t else m


def fill(e, new):
    e = sp.sympify(e)
    m = {}
    for s in e.free_symbols:
        if isinstance(s, Atom):
            changed = any(touches(x, new) for x in s.word)
            if changed:
                w = s.word
                if s.kind == "E":
                    m[s] = expect(fill(w[0], new), new.get("⊥", w[1]))
                elif s.kind == "inner":
                    m[s] = tidy_product([meaning(l, new) for l in w])
                else:
                    x = product(w, new, w[0].r)
                    m[s] = trace(x) if s.kind == "tr" else det(x)
        elif isinstance(s, Cond) and s.name not in new:
            if any(names(q) & set(new) for q in s.law[1:]):
                m[s] = expect(fill(s.law[1], new), new.get("⊥", s.apart), on=[fill(y, new) for y in s.law[2:]])
        elif isinstance(s, (Random, Sample)) and s.name not in new and any(names(q) & set(new) for q in s.law[1:]):
            q = (s.law[0],) + tuple(fill(x, new) for x in s.law[1:])
            m[s] = Random(s.name, q, s.iid) if isinstance(s, Random) else Sample(s.name, q)
        elif isinstance(s, sp.Symbol) and not isinstance(s, sp.Dummy) and s.name in new and not label(s):
            v = new[s.name]
            if is_any(v):
                raise MathError(f"${s.name}$ was a number and is now a vector or matrix. Use another letter for one of them.")
            if v != s:
                m[s] = v
    if m:
        e = on_corner(e, lambda q: q.subs(m, simultaneous=True)) if e.has(sp.Heaviside, sp.DiracDelta, sp.sign) else e.subs(m, simultaneous=True)
    vectors = {n[1:]: v for n, v in new.items() if n.startswith("#") and isinstance(v, Mat)}
    if vectors:                                     # the vector behind x_1 and x_i is an expression with a named size
        put = {}
        for s in e.free_symbols | e.atoms(sp.Indexed):
            for p, v in vectors.items():
                q = 1 if 1 in v.shape else 2
                idx = s.indices if isinstance(s, sp.Indexed) and s.base.label.name == p else item_index(s.name, p, q) if isinstance(s, sp.Symbol) and not label(s) and not isinstance(s, sp.Indexed) else None
                if idx is not None:
                    put[s] = mentry(v, p, *idx)
        if put:
            e = clean(e.xreplace(put))
    items = [s for s in e.atoms(sp.Indexed) if s.free_symbols] if m or e.has(sp.Indexed) else []
    if m and e.has(sp.Sum, sp.Product, sp.Integral, sp.Subs, sp.Derivative):
        e = clean(e)
    back = {s: new.get(item_name(s.base.label.name, s.indices), named(s) if is_random(s) else item(s.base.label.name, *s.indices, **known(s.base)))
            for s in items_of(e) if all(i.is_Integer for i in s.indices)}
    for s, v in back.items():
        if v.is_number and (s.base.is_positive and not v > 0 or s.base.is_nonnegative and not v >= 0):
            raise MathError(f"A line above says that every ${s.base.label.name}_i$ is {'positive' if s.base.is_positive else 'at least 0'}, and this was found with that. Put the definition again below the new values.")
    e = e.xreplace(back) if back else e
    if items and any(n.startswith("#") for n in new):
        left = {s.base.label.name for s in items_of(e)}
        for n, v in new.items():
            if n[1:] in left and not isinstance(v, Mat):
                raise MathError(f"Some entries ${n[1:]}_1, {n[1:]}_2, \\ldots$ have values, but this sum runs to a limit that has none. Give the limit a value first.")
    return e


def under(e, new):
    """e with new parameters in the distributions of its random variables, as in R(θ) := E[X]."""
    if is_mat(e):
        return e.applyfunc(lambda x: under(x, new))
    if isinstance(e, (Mat, Flex, Ones)):
        return e.map(lambda k: under(k, new)) if isinstance(e, Mat) else Flex(under(e.k, new))
    e, m = sp.sympify(e), {}
    for s in e.free_symbols:
        if isinstance(s, (Random, Sample)) and any(names(q) & set(new) for q in s.law[1:]):
            q = (s.law[0],) + tuple(fill(x, new) if isinstance(x, sp.Basic) else x for x in s.law[1:])
            if not isinstance(s, Cond) and all(x.is_number for x in q[1:]):
                law(*q)                             # is this parameter allowed?
            m[s] = condition(fill(s.law[1], new), {fill(y, new) for y in s.law[2:]}, s.apart) if isinstance(s, Cond) else Random(s.name, q, s.iid) if isinstance(s, Random) else Sample(s.name, q)
        elif isinstance(s, Atom) and s.kind == "E":
            m[s] = expect(under(s.word[0], new), s.word[1])
    return e.subs(m, simultaneous=True) if m else e


def touches(x, new):
    """Does a new value reach this letter?"""
    return bool(names(x) & set(new)) or any(item_index(n, l.plain, rank(l)) is not None for n in new if n.endswith("}") for l in letters(x))


def may_set(x, name):
    """An entry can get a value of its own only when the vector is written out."""
    if isinstance(x, Mat):
        raise MathError(f"The size of this vector or matrix is a letter, so ${name}$ cannot get a value on its own. Give the size a number first, or give the whole vector or matrix a value.")


def kind_of(v):
    """What is known about the name v, in words."""
    if isinstance(v, Ranged):
        return f"in ${v.dom[2][0]}{tex(v.dom[0])},{tex(v.dom[1])}{v.dom[2][1]}$"
    return "a whole number" + (" from 1 up" if v.is_positive else " from 0 up" if v.is_nonnegative else "") if v.is_integer else "positive" if v.is_positive else "at least 0" if v.is_nonnegative else "negative" if v.is_negative else "in a smaller set"


def allowed(x, v):
    """x, if a name that was declared like v can have this value."""
    if isinstance(x, sp.Basic) and not okay(v, x):
        raise MathError(f"A line above says that ${v.name}$ is {kind_of(v)}, and results may depend on that. Declare it again first, as in ${v.name}\\in\\mathbb{{R}}$, or use another letter.")
    return x


def items_of(e):
    return e.atoms(sp.Indexed) if isinstance(e, sp.Basic) else set()


def label(s):
    return isinstance(s, (Family, Bound))


def names(l):
    """Every name inside a letter."""
    if isinstance(l, Letter):
        inside = set().union(*[names(x) for x in l.node[1:]], {l.name} if is_rand(l) else ()) if l.node else {l.name}
        return inside | {s.name for d in (l.r, l.c) for s in d.free_symbols}
    if isinstance(l, Mat):
        out = {s.name for s in l.r.free_symbols | l.c.free_symbols}
        for k, w in l.list():
            out |= names(k).union(*[names(x) for x in w])
        return out
    if isinstance(l, sp.Basic):
        out = set()
        for s in l.free_symbols:
            if isinstance(s, Atom):
                out |= set().union(*[names(x) for x in s.word])
            elif isinstance(s, sp.Symbol) and not label(s) and not isinstance(s, sp.Dummy):
                out.add(s.name)
            if isinstance(s, (Random, Sample)):
                out |= set().union(set(), *[names(q) for q in s.law[1:]])
        return out
    return set()


# ---------------------------------------------------------------- sums, products, integrals, limits
RANGES = []                                         # the letters and the limits of the sums around this one


def assumed(f):
    """What f() takes to be at least 0, as one number that is 0 where all of it holds and negative elsewhere."""
    notes, before = list(NOTES), list(ASSUMED)
    ASSUMED.clear()
    try:
        f()
        return sp.Add(*[sp.Min(q, 0) for q in ASSUMED])
    finally:
        ASSUMED[:] = before
        NOTES[:] = notes


def implied(gap):
    """Is this at least 0, by itself or because of what is already assumed on this line?"""
    return bool(gap.is_nonnegative) or any(grow(gap - q).is_nonnegative for q in ASSUMED)


def suppose(gap, why):
    ASSUMED.append(gap)
    note(why)


class Cut(Exception):
    """The sum over k has to be split after this value of k, because a sum inside it is empty on one side."""


def least(e, ranges):
    """The smallest value of e over these ranges, or None if e is not linear in their letters."""
    for k, lo, hi in reversed(ranges):
        if e.has(k):
            c = e.coeff(k)
            if not c.is_Integer or grow(e - c * k).has(k):
                return None
            e = grow(e.xreplace({k: lo if c > 0 else hi}))
    return e


def room(lo, hi):
    """Notes or checks that a sum from lo to hi does not have a negative number of terms, for all values of the letters of the sums around it. False when it has no terms."""
    gap = grow(hi - lo + 1)
    if hi.is_finite is False or lo.is_finite is False or implied(gap):
        return True
    if implied(-gap):
        return False
    if not any(gap.has(k) for k, *_ in RANGES):
        if not gap.has(sp.Dummy) and not implied(gap):
            suppose(gap, f"${tex(hi)}$ is taken to be at least ${tex(lo - 1)}$.")
        return True
    low, high = least(gap, RANGES), least(-gap, RANGES)
    if low is not None and implied(low):
        return True
    if high is not None and implied(high):
        return False
    n = max(i for i, (k, *_) in enumerate(RANGES) if gap.has(k))
    k, a, b = RANGES[n]
    c = gap.coeff(k)
    if low is not None and c in (1, -1) and not (rest := grow(gap - c * k)).has(k):
        cut = rest if c == -1 else -rest - 1        # the last k before the change
        fits = [least(grow(q), RANGES[:n]) for q in (cut - a + 1, b - cut)]
        if low.is_number or all(q is not None and implied(q) for q in fits):
            raise Cut(k, cut)
        if not any(low.has(q) for q, *_ in RANGES) and not low.has(sp.Dummy):
            ends = [grow(q.xreplace({k: a if c > 0 else b})) for q in (hi, lo - 1)]
            if not any(q.has(sp.Dummy) for q in ends):
                if not implied(low):
                    suppose(low, f"${tex(ends[0])}$ is taken to be at least ${tex(ends[1])}$.")
                return True
    raise MathError("The inner sum here is empty for some values of the outer letter, and I cannot tell for which. Use numbers as limits.")


def total(f, name, lo, hi, op="sum"):
    """The sum (or product) of f(k) for k from lo to hi."""
    lo, hi = scalar(lo, "A limit"), scalar(hi, "A limit")
    lo, hi = sp.sympify(lo), sp.sympify(hi)
    for x in (lo, hi):
        if randoms(x):
            raise MathError(f"The limit ${tex(x)}$ of this sum is random, which is not supported yet.")
        if x.is_integer is False and not x.is_infinite:
            raise MathError(f"The limits of a sum must be whole numbers, not ${tex(x)}$.")
    if lo.is_Integer and hi.is_Integer and hi - lo < 300:
        out = sp.Integer(0 if op == "sum" else 1)
        for j in range(int(lo), int(hi) + 1):
            out = add(out, f(sp.Integer(j))) if op == "sum" and (is_any(out) or j > lo) else mul(out, f(sp.Integer(j))) if op == "prod" else f(sp.Integer(j))
        return out
    if grow(hi - lo).is_zero:
        return f(lo)
    if not room(lo, hi):
        return sp.Integer(0 if op == "sum" else 1)
    k = sp.Dummy(name, integer=True, **({"nonnegative": True} if lo.is_nonnegative else {}))
    depth = len(RANGES)
    RANGES.append((k, lo, hi))
    try:
        body = visible(tidy(f(k)), k, "take a sum")
    except Cut as cut:
        if cut.args[0] != k:
            raise
        del RANGES[depth:]
        parts = [total(f, name, *ends, op) for ends in ((lo, cut.args[1]), (grow(cut.args[1] + 1), hi)) if not grow(ends[1] - ends[0] + 1).is_zero]
        out = parts[0] if len(parts) == 1 else add(*parts) if op == "sum" else mul(*parts)
        return shorter(out) if op == "sum" and isinstance(out, sp.Expr) and not out.has(sp.Sum, sp.Indexed) else out
    finally:
        del RANGES[depth:]
    if is_any(body) and op == "sum":                # only the coefficients may change with k: Σ y_i w = (Σ y_i) w
        if isinstance(body, Flex):
            return Flex(sums(sp.sympify(body.k), k, lo, hi))
        if is_mat(body):
            return body.applyfunc(lambda e: sums(e, k, lo, hi))
        if isinstance(body, Mat) and k not in symbols(body.map(lambda c: sp.Integer(1))):
            return body.map(lambda c: sums(c, k, lo, hi))
    if is_any(body):
        raise MathError("I cannot take this " + ("product of matrices" if op != "sum" else "sum of vectors") + ". Use numbers as limits.")
    return (sums if op == "sum" else prods)(sp.sympify(body), k, lo, hi)


def by_rule(step, start, first, t, name):
    """The value at t of M_t = a M_{t-1} + b_t: a^(t-first) M_first + the sum of a^(t-s) b_s."""
    t, start = sp.sympify(t), sp.sympify(scalar(start, "A starting value"))
    if t.is_Integer:
        for j in range(first + 1, int(t) + 1):
            start = step(sp.Integer(j), start)
        return start
    s, m = sp.Dummy("s", integer=True, positive=True), sp.Dummy("m", real=True)
    e = sp.sympify(scalar(tidy(step(s, m)), "A rule"))
    a = grow(sp.diff(grow(e), m)) if not e.has(sp.Derivative) else m
    if a.has(m) or a.has(s) or randoms(a) or rletters(a):
        raise MathError(f"I can work out ${name}$ for a letter only when the rule is a fixed multiple of the value before it, plus something else. Give the subscript as a number.")
    b = grow(e).xreplace({m: sp.Integer(0)})
    placed = all(any(q == k for k, *_ in RANGES) for q in t.atoms(sp.Dummy))      # the ranges of the letters in t are known
    if placed and not holds(t - first, RANGES):
        raise MathError(f"This needs ${name}$ from before its first value, whose subscript is {first}.")
    if a == 0:                                      # the value before counts only at the start
        if not placed:
            raise MathError(f"Whether this is the first value of ${name}$ depends on ${tex(t)}$, and I cannot tell. Give the subscript as a number.")
        return b.xreplace({s: t}) if holds(t - first - 1, RANGES) else start
    if not placed and not (t - first).is_nonnegative:
        note(f"${tex(t)}$ is taken to be at least ${first}$.")
    b = shorter(b) if not b.has(sp.Sum, sp.Indexed) else sp.collect(b, list(b.atoms(sp.Indexed)), sp.factor) if b.has(sp.Indexed) and not b.has(sp.Sum) else b
    if not b.has(s):                                # a^n M_0 + b (1 + a + ... + a^(n-1))
        return mend(a**(t - first) * start + b * total(lambda k: a**k, "s", 0, t - first - 1))
    return a**(t - first) * start + total(lambda k: a**(t - k) * b.xreplace({s: k}), "s", first + 1, t)


def bound(name, *taken):
    """A bound variable for a finished sum. The same name gives the same symbol, so equal sums compare equal."""
    for n in [name] + [x for x in ("j", "k", "l", "m") if x != name]:
        s = Bound(n, integer=True)
        if not any(t.has(s) for t in taken):
            return s
    return sp.Dummy(name, integer=True)


def mend(e):
    """(1 - β) times (t if β = 1, otherwise (1 - β^t)/(1 - β)) is 1 - β^t for every β."""
    for cond in {p.args[0][1] for p in e.atoms(sp.Piecewise) if len(p.args) == 2 and p.args[1][1] == True and isinstance(p.args[0][1], sp.Eq)} if e.has(sp.Piecewise) and e.count_ops() < 300 else ():
        if len(cond.free_symbols) != 1:             # 1 - ηh = 1
            z = cond.lhs - cond.rhs
            if len(cond.free_symbols) > 4 or not z.is_rational_function(*z.free_symbols):
                continue
            ps = [p for p in e.atoms(sp.Piecewise) if len(p.args) == 2 and p.args[0][1] == cond]
            there, q = e.xreplace({p: p.args[0][0] for p in ps}), e.xreplace({p: p.args[1][0] for p in ps})
            q = min(q, within(1, lambda: sp.factor(sp.cancel(q)), q), key=lambda x: (bool(sp.fraction(x)[1].free_symbols & cond.free_symbols), x.count_ops()))
            root = next(((v, r) for v in sorted(z.free_symbols, key=str) for r in [within(1, lambda: sp.solve(z, v), [])] if len(r) == 1), None)
            if root and not sp.fraction(q)[1].free_symbols & z.free_symbols and grow((there - q).subs(root[0], root[1][0])) == 0:
                e = q
            continue
        v, ps = next(iter(cond.free_symbols)), [p for p in e.atoms(sp.Piecewise) if len(p.args) == 2 and p.args[0][1] == cond]
        zeros = within(1, lambda: sp.solveset(cond, v, sp.S.Reals), None) if (cond.lhs - cond.rhs).is_rational_function(v) else None
        if not isinstance(zeros, sp.FiniteSet) or not all(z.is_number for z in zeros):
            continue
        zeros = [z for z in zeros if not (v.is_positive and z.is_nonpositive or v.is_negative and z.is_nonnegative)]
        there, q = e.xreplace({p: p.args[0][0] for p in ps}), e.xreplace({p: p.args[1][0] for p in ps})
        q = min(q, within(1, lambda: sp.factor(sp.cancel(q)), q), key=lambda x: (bool(sp.fraction(x)[1].free_symbols & cond.free_symbols), x.count_ops()))
        left = []
        for z in zeros:
            a, b = there.subs(v, z), q.subs(v, z)
            if a.has(sp.nan, sp.zoo) or b.has(sp.nan, sp.zoo, sp.oo, -sp.oo) or grow(a - b) != 0:
                left.append((a, sp.Eq(v, z)))
        if len(left) < 3 and not any(a.has(sp.nan, sp.zoo) for a, _ in left):
            e = sp.Piecewise(*left, (q, True))
    return e


def sums(body, k, lo, hi):
    return mend(add_up(body, k, lo, hi))


def add_up(body, k, lo, hi):
    if body.is_Mul:                                 # Σ (1 - β) β^(t-s) = (1 - β) Σ β^(t-s)
        c, r = body.as_independent(k, as_Add=False)
        if c.has(sp.Add) and r != 1:
            return c * add_up(r, k, lo, hi)
    if not body.has(sp.Indexed, sp.KroneckerDelta, AppliedUndef) and not body.has(sp.Sum, sp.Product):
        got = binomial_sum(body, k, lo, hi)
        if got is None:
            got = closed(body, k, lo, hi)
        if not got.has(sp.Sum) and matches(body, k, lo, hi, got):
            return got
    if (lo.is_infinite or hi.is_infinite) and len(sp.Add.make_args(grow(body))) > 1:
        got = tail_sum(body, k, lo, hi)
        if got is not None:
            return got
        parts = [add_up(t, k, lo, hi) for t in sp.Add.make_args(grow(body))]
        if any(q.has(sp.oo, -sp.oo, sp.nan, sp.zoo) and not isinstance(q, sp.Sum) and any(not isinstance(w, sp.Sum) and w.has(sp.oo, -sp.oo, sp.nan, sp.zoo) for w in sp.Add.make_args(q)) for q in parts):       # the terms cancel, and their sums do not exist one by one
            s = bound(k.name, body)
            return sp.Sum(body.xreplace({k: s}), (s, lo, hi))
        return sp.Add(*parts)
    out = sp.Integer(0)
    for t in sp.Add.make_args(grow(body)):
        c, r = t.as_independent(k, as_Add=False)
        deltas = [d for d in sp.Mul.make_args(r) if isinstance(d, sp.KroneckerDelta)]
        if deltas:
            d = next((d for d in deltas if grow(d.args[0] - d.args[1]).coeff(k) in (1, -1)), None)
            other = None if d is None else grow(k - (d.args[0] - d.args[1]) * grow(d.args[0] - d.args[1]).coeff(k))
            if other is not None and not other.has(k):
                if not in_range(other, lo, hi):
                    continue                        # that term is not in the sum
                rest_ = sums_free((r / d).subs(k, other))
                out += c * rest_
                continue
        if r == 1:
            out += c * (hi - lo + 1)
        elif r.has(sp.Indexed, AppliedUndef, sp.KroneckerDelta, sp.Sum, sp.Product):
            s = bound(k.name, r)
            out += c * sp.Sum(r.xreplace({k: s}), (s, lo, hi))
        else:
            got = binomial_sum(r, k, lo, hi)
            got = closed(r, k, lo, hi) if got is None else got
            if not matches(r, k, lo, hi, got):
                s = bound(k.name, r)
                got = sp.Sum(r.xreplace({k: s}), (s, lo, hi))
            out += c * got
    return out


def tail_sum(body, k, lo, hi):
    """The sum over k of c - sum of m(j) for j up to k + b, where m is not negative and all its values add up to c: each m(j) is counted once for every k before it."""
    if hi != sp.oo or not lo.is_Integer:
        return None
    e = grow(body)
    inner_ = [t for t in sp.Add.make_args(e) if t.has(sp.Sum)]
    if len(inner_) != 1:
        return None
    c, q = inner_[0].as_independent(sp.Sum, as_Add=False)
    if not isinstance(q, sp.Sum) or len(q.limits) != 1 or c.has(k) or q.function.has(k) or q.function.has(sp.Indexed, AppliedUndef, sp.Sum):
        return None
    (j, a, b), rest = q.limits[0], e - inner_[0]
    shift = grow(b - k)
    if rest.has(k) or not shift.is_Integer or not a.is_Integer:
        return None
    i = sp.Dummy("i", integer=True, nonnegative=True)
    m = (-c * q.function).xreplace({j: i})
    if m.is_nonnegative is not True:
        return None
    whole = closed(m, i, a, sp.oo)
    if whole.has(sp.Sum) or vanishes(whole - rest) is not True:
        return None
    first = lo + shift + 1                          # the first j that is missing for k = lo
    got = closed((i - first + 1) * m, i, a, sp.oo)
    early = sp.Add(*[(sp.Integer(t) - first + 1) * m.subs(i, t) for t in range(int(a), int(first))]) if first - a < 200 else None
    return None if got.has(sp.Sum) or early is None or first < a else shorter(got - early)


def closed(body, k, lo, hi):
    """SymPy's formula for a sum, or the sum itself."""
    got = within(6, lambda: sp.summation(body, (k, lo, hi)))
    if hi is sp.oo and got is not None and got.is_finite is not False and body.free_symbols == {k}:
        far = within(3, lambda: max(abs(sp.N(body.subs(k, q))) for q in (10**4, 10**4 + 1, 10**5, 10**5 + 1)))
        if far is not None and far.is_number and (far > 0.5) == True:
            raise Finding("This sum does not converge, because its terms do not tend to 0.")
    return sp.Sum(body, (k, lo, hi)) if got is None or got.has(sp.AccumBounds, sp.nan, sp.zoo) else got


def matches(body, k, lo, hi, got):
    """Does this closed form equal the sum written out, for short sums?"""
    if got.has(sp.hyper, sp.meijerg, sp.lerchphi):
        return False
    if hi.is_infinite or lo.is_infinite or not (lo.free_symbols | hi.free_symbols):
        return True
    rng, ends = random.Random(11), sorted(lo.free_symbols | hi.free_symbols, key=str)
    others = sorted((body.free_symbols | got.free_symbols) - {k} - set(ends), key=str)
    if any(isinstance(s, (Atom, Family, sp.Indexed, sp.IndexedBase)) for s in [*ends, *others]):
        return True
    seen = set()
    small = list(itertools.islice(itertools.product(*[range(1 if s.is_positive else 0, 4) for s in ends]), 16))      # with the empty sum at k = 0
    for t in range(60):
        point = dict(zip(ends, map(sp.Integer, small[t]))) if t < len(small) else {s: sp.Integer(rng.randint(1 if s.is_positive else 0, 6)) for s in ends}
        a, b = lo.subs(point), hi.subs(point)
        if not (a.is_Integer and b.is_Integer and 0 <= b - a + 1 <= 6) or (key := tuple(point.values())) in seen:
            continue
        seen.add(key)
        point.update({s: draw(s, len(seen), i, rng, {}) or sp.Integer(1) for i, s in enumerate(others)})
        right, mine = sp.Add(*[body.subs(k, j).subs(point) for j in range(int(a), int(b) + 1)]), got.subs(point)
        if right.has(sp.nan, sp.zoo):
            continue
        if mine.has(sp.nan, sp.zoo, sp.oo, -sp.oo) or compare(mine, right) in (1, -1):      # a formula that is 0/0 for n = 0 is not used either
            return False
        if len(seen) > 7 and t >= min(len(small), 9):
            break
    return True


def sums_free(e):
    """x[1] left by a sum is the plain name x_1."""
    m = {s: named(s) if is_random(s) else item(s.base.label.name, *s.indices, **known(s.base)) for s in items_of(e) if all(i.is_Integer for i in s.indices)}
    return e.xreplace(m) if m else e


def binomial_sum(body, k, lo, hi):
    """Sum of poly(k) * C(n,k) * a^k * b^(n-k) from the binomial theorem. The range may leave out a few terms at either end."""
    n = next((f.args[0] for f in sp.Mul.make_args(sp.powsimp(body)) if isinstance(f, sp.binomial) and f.args[1] == k and not f.args[0].has(k)), None)
    if n is None or not lo.is_Integer or not 0 <= lo <= 5:
        return None
    gap = grow(n - hi)
    if not gap.is_Integer or not 0 <= gap <= 5:
        return None
    a, b, poly, const = sp.Integer(1), sp.Integer(1), sp.Integer(1), sp.Integer(1)
    seen = False
    for f in sp.Mul.make_args(sp.powsimp(body)):
        if f == sp.binomial(n, k) and not seen:
            seen = True
        elif not f.has(k):
            const *= f
        elif f.is_polynomial(k):
            poly *= f
        elif f.is_Pow and not f.base.has(k):
            e = grow(f.exp)
            s = e.coeff(k, 1)
            if grow(e - s * k).has(k) or not s.is_number:
                return None
            if s == -1:                             # b^(n-k)
                b *= f.base
                const *= f.base**grow(e - n + k)
            else:
                a *= f.base**s
                const *= f.base**grow(e - s * k)
        else:
            return None
    base = sp.simplify(a + b)
    if base == 0 and poly.has(k):
        return None
    u, v = sp.Dummy("u", positive=True), sp.Dummy("v", positive=True)
    g, out = (u + v)**n, sp.Integer(0)
    for p, coeff in reversed(list(enumerate(reversed(sp.Poly(poly, k).all_coeffs())))):
        t = g
        for _ in range(p):
            t = u * sp.diff(t, u)
        out += coeff * t
    out = sp.simplify(const * out.subs({u: a, v: b}) if base != 1 else const * sp.simplify(out.subs(v, 1 - u)).subs(u, a))
    return out - sp.Add(*[body.subs(k, j) for j in [*range(int(lo)), *[hi + q for q in range(1, int(gap) + 1)]]])


def prods(body, k, lo, hi):
    if not body.has(sp.Indexed, AppliedUndef, sp.Sum, sp.Product):
        got = sp.product(body, (k, lo, hi))
        if not got.has(sp.Product):
            return got
    out, keep = sp.Integer(1), sp.Integer(1)
    for f in sp.Mul.make_args(sp.powsimp(sp.factor_terms(body))):
        if not f.has(k):
            out *= f**(hi - lo + 1)
        elif isinstance(f, sp.exp) or f.is_Pow and not f.base.has(k):
            out *= f.base**sums(grow(f.exp), k, lo, hi)
        else:
            keep *= f
    if keep != 1:
        s = bound(k.name, keep)
        out *= sp.Product(keep.xreplace({k: s}), (s, lo, hi)) if keep.has(sp.Indexed, AppliedUndef, sp.Sum, sp.Product) else sp.product(keep, (k, lo, hi))
    return out


def clean(e):
    """Evaluate the sums, products, and integrals that have become easier, and split the rest into standard form."""
    e = sp.sympify(e)

    def one_sum(f, v, lo, hi):
        """The inner sums have to see the range of the letter of this one."""
        inner_ = one(f) if not f.has(sp.KroneckerDelta) else None
        if inner_ == f:
            return sp.Sum(f, (v, lo, hi))
        return total(lambda i: one(f.xreplace({v: i})), v.name, lo, hi)

    def one(x):
        if isinstance(x, sp.Piecewise) and undone(x.args[-1][0]):       # the last case stays as it is while another one can apply
            return sp.Piecewise(*[(one(v), c) for v, c in x.args[:-1]], x.args[-1])
        if isinstance(x, sp.Sum) and len(x.limits) > 1:
            x = one_sum(sp.Sum(x.function, *x.limits[:-1]), *x.limits[-1])
            return x
        if isinstance(x, sp.Sum) and x.function.has(sp.KroneckerDelta) and x.function.has(sp.Sum) and not (x.limits[0][1].is_Integer and x.limits[0][2].is_Integer):
            return one_sum(x.function, *x.limits[0])
        x = x.func(*[one(a) for a in x.args]) if x.args and not isinstance(x, (sp.Indexed, sp.IndexedBase)) and x.has(sp.Sum, sp.Product, sp.Integral, sp.Subs, sp.Derivative) else x
        if isinstance(x, (sp.Sum, sp.Product)) and len(x.limits) == 1:
            v, lo, hi = x.limits[0]
            k = sp.Dummy(v.name, integer=True, **({"nonnegative": True} if lo.is_nonnegative else {}))
            if lo.is_Integer and hi.is_Integer:
                if hi - lo > 400 or not x.function.has(sp.Sum, sp.Product):
                    return x.doit()
                terms = [one(x.function.subs(v, j)) for j in range(int(lo), int(hi) + 1)]      # SymPy would first look for a formula for the inner sum, and those can be wrong
                return sp.Add(*terms) if isinstance(x, sp.Sum) else sp.Mul(*terms)
            return (sums if isinstance(x, sp.Sum) else prods)(x.function.xreplace({v: k}), k, lo, hi)
        if isinstance(x, sp.Integral) and len(x.limits) == 1 and len(x.limits[0]) == 3:
            v, lo, hi = x.limits[0]
            y = sp.Dummy(v.name, real=True)
            return definite(x.function.subs(v, y), y, lo, hi)
        if isinstance(x, (sp.Integral, sp.Subs, sp.Derivative)):
            return x.doit()
        return x
    return one(e)


class Constant(sp.Dummy):
    """The constant of an indefinite integral. Its attribute over holds the variables of integration."""


def constant(over):
    c = Constant("C", real=True)
    c.over = frozenset(over)
    return c


def settle(e):
    """C + C, or 2C, is just another constant."""
    e = sp.sympify(e)
    cs = e.atoms(Constant)
    if not cs:
        return e
    terms = sp.Add.make_args(grow(e) if len(cs) > 1 else e)
    loose = [t for t in terms if t.has(Constant) and t.free_symbols <= cs]
    return sp.Add(*[t for t in terms if t not in loose], *([constant(set().union(*[c.over for t in loose for c in t.atoms(Constant)]))] if loose else []))


def integral(f, name, lo, hi):
    if any(unreal(q) for q in (lo, hi)) and kinked(f, 1):
        raise MathError("I can integrate between complex numbers only a formula without absolute values, and without roots or logarithms that depend on the branch.")
    try:
        out, plain_ = integral_(f, name, lo, hi)
    except TypeError as e:
        if "non-real" not in str(e):
            raise
        raise MathError("I cannot find this integral between complex numbers.")
    far = any(unreal(q) for q in (lo, hi))
    x = sp.Dummy(name) if far else sp.Dummy(name, real=True)
    for body, value in pairs_of(f(x), out) if far or any(unreal(q) for q in (plain_ if is_mat(plain_) else [plain_])) else ():
        if far or unreal(body):
            ok = False if not isinstance(value, sp.Integral) and (wraps(body, x) or new_cuts(body, x, sp.sympify(lo), sp.sympify(hi), value)) else along(body, x, sp.sympify(lo), sp.sympify(hi), value)
            if ok is False or ok is None and (cut_in(body, [x]) or cut_in(value, value.free_symbols) or far and any(q.exp.is_negative and q.base.has(x) for q in body.atoms(sp.Pow))):
                raise MathError("I cannot confirm this integral for complex numbers: there can be a point on the way where the function has no value, or where a root or a logarithm changes its branch.")
    if not isinstance(out, sp.Basic) or is_any(out):
        return out
    if out.has(sp.I):
        raise MathError("The formula that SymPy finds here contains the imaginary unit. Either the function is not a real number on the whole interval, or the integral needs a narrower set for its letters.")
    if isinstance(out, sp.Piecewise) and (names_ := sorted(set().union(*[c.free_symbols for _, c in out.args if isinstance(c, sp.Basic)]), key=str)) and all(isinstance(q, sp.Symbol) and not isinstance(q, (Atom, Random)) for q in names_):
        cases, hit = [c for e, c in out.args if not e.has(sp.Integral)], False
        for t in range(40):
            known, point, rng = {}, {}, random.Random(t)
            for i, q in enumerate(names_):
                known[q.name] = point[q] = draw(q, t % 14, i, rng, known)
            if None in point.values() or any(sp.sympify(c).subs(point) == True for c in cases):
                hit = True
                break
        if not hit:
            raise Finding("I have a formula for this integral only outside the sets of its letters. For the values that they can have, it is infinite or has no value, as far as I can see.")
    return out


def integral_(f, name, lo, hi):
    lo, hi = sp.sympify(scalar(lo, "A limit")), sp.sympify(scalar(hi, "A limit"))
    x = sp.Dummy(name, real=True)
    body = tidy(f(x))
    if is_mat(body):
        return body.applyfunc(lambda e: definite(visible(e, x, "integrate"), x, lo, hi)), body
    return definite(visible(scalar(body, "An integral"), x, "integrate"), x, lo, hi), body


def one_infinity(e):
    """∞ + iπ is ∞ here, because SymPy takes logarithms of negative numbers on the way."""
    parts = sp.Add.make_args(e)
    big = [q for q in parts if q.has(sp.oo, -sp.oo)]
    return big[0] if len(big) == 1 and big[0] in (sp.oo, -sp.oo) and all(q.is_number for q in parts) else e


def plain_condition(c):
    """1/t > -1 or 1/t > 0 as a statement about t."""
    for w in {q.args[0] for q in c.atoms(sp.arg) if q.args[0].is_real}:        # arg is 0 for a positive number, and π or -π for a negative one
        up, down = c.subs(sp.arg(w), 0), sp.Or(*[c.subs(sp.arg(w), t) for t in (sp.pi, -sp.pi)])
        if {up, down} <= {sp.true, sp.false}:
            c = sp.Ne(w, 0) if up and down else w > 0 if up else w < 0 if down else sp.false
    c = c.replace(lambda r: isinstance(r, (sp.Lt, sp.Le)) and isinstance(r.lhs, sp.Abs) and isinstance(r.lhs.args[0], sp.arg) and r.lhs.args[0].args[0].is_real and r.rhs.is_number and 0 < r.rhs < sp.pi, lambda r: r.lhs.args[0].args[0] > 0)      # |arg σ| < π/4
    if len(c.free_symbols) != 1 or c.count_ops() < 4 or c.atoms(sp.Eq, sp.Ne):
        return c
    v = next(iter(c.free_symbols))
    u = sp.Dummy(real=True)

    def go(q):
        if isinstance(q, sp.Or):
            return sp.Union(*map(go, q.args))
        if isinstance(q, sp.And):
            return sp.Intersection(*map(go, q.args))
        return sp.solveset(q, u, sp.S.Reals)
    s = within(3, lambda: go(c.subs(v, u)).intersect(sp.Interval.open(0, sp.oo) if v.is_positive else sp.S.Reals))
    if s is None or s.has(sp.ConditionSet, sp.ImageSet, sp.Intersection, sp.Complement):
        return c
    q = s.as_relational(u)
    q = q.xreplace({r: sp.true for r in q.atoms(sp.core.relational.Relational) if r.has(sp.oo, -sp.oo) or v.is_positive and r in (u > 0, sp.Lt(0, u))})
    q = q.subs(u, v)
    return q if q.count_ops() < c.count_ops() else c


def gauss(e):
    """The hypergeometric function at 1, in gamma functions. Returns the expression and its condition."""
    cond = sp.true
    for h in e.atoms(sp.hyper):
        if len(h.ap) == 2 and len(h.bq) == 1 and h.argument == 1:
            a, b, c = *h.ap, h.bq[0]
            cond = sp.And(cond, sp.simplify(c - a - b) > 0)
            e = e.xreplace({h: sp.gamma(c) * sp.gamma(c - a - b) / sp.gamma(c - a) / sp.gamma(c - b)})
    return (min((e, sp.gammasimp(e), sp.simplify(e)), key=sp.count_ops), cond) if cond is not sp.true else (e, cond)


def crossings(u, x, lo, hi):
    """Every place between the numbers lo and hi where u changes its sign, or None when some may be missing."""
    lo, hi = min(lo, hi), max(lo, hi)
    if u.free_symbols != {x}:
        return None
    s = within(3, lambda: sp.solveset(u, x, sp.Interval(lo, hi)))
    roots_ = list(s) if isinstance(s, sp.FiniteSet) else within(3, lambda: sp.solve(u, x), [])
    roots_ = sorted({r for r in roots_ if r.is_real and lo < r < hi}, key=float)
    g, cuts = sp.lambdify(x, u, NUMERIC), [float(r) for r in roots_]
    a, b = (float(q) if q.is_finite else None for q in (lo, hi))
    n = 1500
    grid_ = [a + (b - a) * (i + 0.5) / n for i in range(n)] if a is not None and b is not None else \
        [a + 400 * ((i + 0.5) / n)**2 for i in range(n)] if a is not None else [b - 400 * ((i + 0.5) / n)**2 for i in range(n)][::-1] if b is not None else [400 * (2 * (i + 0.5) / n - 1) * abs(2 * (i + 0.5) / n - 1) for i in range(n)]
    last = None
    for q in grid_:
        try:
            v = mpmath.mpmathify(g(q))
        except (ZeroDivisionError, ValueError, OverflowError):
            last = None
            continue
        now = (bisect.bisect(cuts, q), v.real > 0) if abs(v) > 1e-12 else None
        if now and last and now[0] == last[0] and now[1] != last[1]:
            return None
        last = now or last
    return roots_


def by_pieces(body, x, lo, hi):
    """The integral of a function with |x - 1| in it, taken between the places where the sign changes, because SymPy can mishandle it."""
    body = body.replace(lambda q: isinstance(q, (sp.Max, sp.Min)) and q.has(x) and len(q.args) == 2, lambda q: (q.args[0] + q.args[1] + (1 if isinstance(q, sp.Max) else -1) * sp.Abs(q.args[0] - q.args[1])) / 2)
    kinks = [a for a in body.atoms(sp.Abs, sp.sign) if a.has(x)]
    if not (lo.is_number and hi.is_number) or not kinks:
        return None
    found = [crossings(a.args[0], x, lo, hi) for a in kinks]
    if any(q is None or len(q) > 60 for q in found):
        return None
    cuts = sorted({r for q in found for r in q}, key=float)
    ends, out = [lo, *(cuts if lo < hi else cuts[::-1]), hi], sp.Integer(0)
    for a, b in zip(ends, ends[1:]):
        mid = (a + b) / 2 if (a + b).is_finite else sp.Integer(0) if not (a.is_finite or b.is_finite) else a + (1 if b > a else -1) if a.is_finite else b + (1 if a > b else -1)
        side = lambda u: 1 if u.subs(x, mid) > 0 else -1
        out += sp.integrate(grow(body.replace(sp.Abs, lambda u: sp.Abs(u) if not u.has(x) else u * side(u)).replace(sp.sign, lambda u: sp.sign(u) if not u.has(x) else sp.Integer(side(u)))), (x, a, b))
    out = one_infinity(out)
    return None if out.has(sp.Integral, sp.nan, sp.zoo, sp.Piecewise) or agrees(body, x, lo, hi, out) is not True else sp.simplify(out)


def gaussian(body, x):
    """The integral of a polynomial times exp(-c x² + b x + a) over all real x, found from the moments of a normal distribution. None when body has another form."""
    if not any(q.has(x) for q in body.atoms(sp.exp)) or body.has(sp.Sum, sp.Integral, sp.Piecewise, sp.Indexed, AppliedUndef):
        return None
    out, flat = sp.Integer(0), sp.expand(sp.expand_log(body, force=True), power_exp=False, power_base=False)
    rng, names_ = random.Random(3), sorted(body.free_symbols, key=str)
    for t in range(12 if flat != body else 0):      # the logarithms are taken apart as if everything in them were positive. Is that right?
        point = {s: draw(s, t, i, rng, {}) for i, s in enumerate(names_)}
        a, b = (sp.N(q.subs(point), 20) for q in (body, flat)) if None not in point.values() else (sp.nan, sp.nan)
        if a.is_real and a.is_finite and not (b.is_real and abs(a - b) <= 1e-12 * (1 + abs(a))):
            return None
    for t in sp.Add.make_args(flat):
        up, rest = sp.Integer(0), sp.Integer(1)
        for f in sp.Mul.make_args(t):
            if isinstance(f, sp.exp) and f.has(x):
                up += f.args[0]
            else:
                rest *= f
        rest = sp.expand(rest)
        if not up.is_polynomial(x) or not rest.is_polynomial(x) or sp.degree(up, x) != 2:
            return None
        q, p = sp.Poly(up, x), sp.Poly(rest, x)
        c, b, a = -q.coeff_monomial(x**2), q.coeff_monomial(x), q.coeff_monomial(1)
        if not all(k.is_positive or (1 / k).is_nonnegative for k in sp.Add.make_args(sp.expand(c))):       # 1/(2σ²) is positive wherever it is finite
            return None
        c = sp.together(c)
        m, v = sp.cancel(b / (2 * c)), sp.cancel(1 / (2 * c))
        z = [sp.binomial(2 * j, j) * sp.factorial(j) / 2**j * v**j for j in range(p.degree() // 2 + 1)]      # E[Z^(2j)] for Z ~ N(0, v)
        mean = sum(k * sum(sp.binomial(n, 2 * j) * z[j] * m**(n - 2 * j) for j in range(n // 2 + 1)) for (n,), k in p.terms())
        out += sp.exp(sp.cancel(a + b**2 / (4 * c))) * sp.sqrt(2 * sp.pi * v) * mean
    return shorter(clean(out))


def definite(body, x, lo, hi):
    body = sp.sympify(body)
    if lo == -sp.oo and hi == sp.oo and (out := within(4, lambda: gaussian(body, x))) is not None:
        return out
    if (out := within(4, lambda: by_pieces(body, x, lo, hi))) is not None:
        return out
    bends = [q for q in body.atoms(sp.Abs, sp.sign, sp.Max, sp.Min) if q.has(x)]
    if bends and not (lo.is_number and hi.is_number) and any(t.has(x) for q in bends for t in q.atoms(sp.sin, sp.cos, sp.tan)):
        raise MathError("The sign inside this function changes at infinitely many places, so give the limits of the integral as numbers.")
    out = sp.integrate(body, (x, lo, hi))
    if isinstance(out, sp.Piecewise):
        out = sp.piecewise_fold(out.replace(lambda c: c.is_Relational and c.lhs.has(sp.arg), real_condition))
    if not out.has(sp.nan, sp.zoo) and not out.has(sp.AccumBounds):
        out = one_infinity(out)
    if out.has(sp.nan, sp.zoo, sp.AccumBounds) or out.has(sp.oo, -sp.oo) and not isinstance(out, sp.Piecewise) and out not in (sp.oo, -sp.oo):
        if converges(body, x, lo, hi) is False:
            raise Finding("This integral does not converge.")
        return sp.Integral(body, (x, lo, hi))       # SymPy found nothing usable
    if out.has(sp.Integral) and not isinstance(out, sp.Piecewise) or body.has(sp.Indexed, AppliedUndef):
        return out
    inside, cond = poles(body, x, lo, hi)
    if out.has(sp.hyper):
        if isinstance(out, sp.Piecewise):
            v, more = gauss(out.args[0][0])
            out = sp.Piecewise((v, sp.And(out.args[0][1], more)), *out.args[1:])
        else:
            out, more = gauss(out)
            cond = sp.And(cond, more)
    for q in {q for q in out.atoms(sp.Pow) if q.base == 0}:        # 0^(a+1) is 0 only when a + 1 > 0
        cond, out = sp.And(cond, q.exp > 0), out.xreplace({q: sp.Integer(0)})
    if inside:
        parts = [sp.integrate(body, (x, a, b)) for a, b in zip([lo, *inside], [*inside, hi])]
        if any(q.has(sp.oo, -sp.oo, sp.nan, sp.zoo) for q in parts):
            if lo.is_number and hi.is_number and out.is_infinite:
                return out
            raise Finding(f"This integral does not converge: the function is not finite at ${tex(x)}={tex(inside[0])}$, which is between the limits.")
        out = sp.Add(*parts)
    if cond != True:
        good = out.args[0] if isinstance(out, sp.Piecewise) else (out, sp.true)
        if isinstance(good[1], sp.Ne) and within(2, lambda: sp.simplify(sp.And(cond, sp.Not(good[1])))) == False:
            good = (good[0], sp.true)
        out = sp.Piecewise((good[0], sp.And(good[1], cond)), (sp.Integral(body, (x, lo, hi)), True))
    out = out.replace(lambda q: isinstance(q, sp.Piecewise) and undone(q.args[-1][0]), lambda q: sp.Piecewise(*[(v, plain_condition(c)) for v, c in q.args]))
    right = agrees(body, x, lo, hi, out)
    if right is not True:
        raise Finding("SymPy gives a result for this integral that a numerical check contradicts, so I do not show it." + sign_hint(body, x) + (f" The value is about ${tex(sp.N(right, 8))}$." if right is not False else ""))
    return out


def quadrature(f, x, a, b):
    """(value, error estimate) of a numerical integral of f from a to b, taken in many parts."""
    g, conv = sp.lambdify(x, f, NUMERIC), lambda e: mpmath.mpf(str(sp.N(e, 20))) if e.is_finite else mpmath.inf if e > 0 else -mpmath.inf
    lo, hi, sign = (conv(a), conv(b), 1) if not a > b else (conv(b), conv(a), -1)
    inner = [mpmath.mpf(q) for q in (-64, -16, -8, -4, -2, -1, -0.5, 0, 0.5, 1, 2, 4, 8, 16, 64)]
    cuts = [lo + (hi - lo) * i / 16 for i in range(1, 16)] if mpmath.isfinite(lo) and mpmath.isfinite(hi) else \
        [lo + q for q in inner if q > 0] if mpmath.isfinite(lo) else [hi + q for q in inner if q < 0] if mpmath.isfinite(hi) else inner
    for q in f.atoms(sp.Abs, sp.sign, sp.Max, sp.Min):
        if q.has(x):
            u = q.args[0] if len(q.args) == 1 else q.args[0] - q.args[1]
            cuts += [conv(r) for r in crossings(u, x, *((a, b) if not a > b else (b, a))) or [] if lo < conv(r) < hi]
    cuts = [lo, *sorted(set(cuts)), hi]
    total_, err = mpmath.mpf(0), mpmath.mpf(0)
    for p, q in zip(cuts, cuts[1:]):
        v, e = mpmath.quad(g, [p, q], error=True)
        total_, err = total_ + v, err + e
    return sign * total_, err


def converges(body, x, lo, hi):
    """True or False when numbers settle it, else None."""
    if (body.free_symbols | lo.free_symbols | hi.free_symbols) - {x}:
        return None

    def look():
        v, e = quadrature(body, x, lo, hi)
        if mpmath.isfinite(v) and e < 1e-6 * (1 + abs(v)):
            return True
        return False if not mpmath.isfinite(v) or e > 1e-2 * (1 + abs(v)) else None
    return within(4, look)


def removable(body, x, r):
    """Does the function stay near one value around r, as sin(x)/x does at 0?"""
    if not r.is_number or body.free_symbols - {x} or body.has(sp.Sum, sp.Product, sp.Integral, AppliedUndef):
        return False

    def look():
        vs = [body.subs(x, r + s * sp.Rational(1, 10**m)).evalf(20, maxn=400) for m in (6, 9) for s in (1, -1)]
        return all(v.is_real and v.is_finite for v in vs) and max(vs) - min(vs) < 1e-4 * (1 + max(map(abs, vs))) and all(abs(v) < 1e6 for v in vs)
    return within(2, look, False)


def poles(body, x, lo, hi):
    """Places between the limits where the function is not finite, and the condition under which there are none."""
    inside, cond = [], sp.true
    body = body.replace(lambda q: isinstance(q, (sp.tan, sp.sec)) and q.has(x), lambda q: q.rewrite(sp.cos)).replace(lambda q: isinstance(q, (sp.cot, sp.csc)) and q.has(x), lambda q: q.rewrite(sp.sin))
    for q in {q for q in sp.preorder_traversal(body) if q.is_Pow and q.exp.is_negative and q.base.has(x)}:
        if q.exp.is_number and q.exp > -1:
            continue
        if q.base.has(sp.sin, sp.cos) and any(t.has(x) for t in q.base.atoms(sp.sin, sp.cos)):      # infinitely many
            if lo.is_finite and hi.is_finite and lo.is_number and hi.is_number:
                s = within(3, lambda: sp.solveset(q.base, x, sp.Interval(min(lo, hi), max(lo, hi))))
                roots = list(s) if isinstance(s, sp.FiniteSet) else None
            else:
                s = within(3, lambda: sp.solveset(q.base, x, sp.S.Reals))
                if s is not sp.S.EmptySet:
                    raise MathError("This function may be infinite at infinitely many places, so give the limits of the integral as numbers.")
                roots = []
        else:
            roots = within(3, lambda: sp.solve(q.base, x))
        if roots is None:
            if not (lo.is_number and hi.is_number) or q.base.free_symbols - {x}:
                note("I did not check whether the function is finite between the limits.")
            continue
        for r in roots:
            if r.is_real is False or r.has(sp.I) and not sometimes_real(r) or removable(body, x, r):
                continue
            a, b = r - lo, hi - r
            up, down = (a.is_extended_positive, b.is_extended_positive), (a.is_extended_negative, b.is_extended_negative)
            if a == 0 or b == 0 or down[0] and up[1] or up[0] and down[1] or r in inside:
                continue
            if all(up) or all(down) or a.is_finite and b.is_finite and grow(a * b).is_nonnegative:
                inside.append(r)
            else:
                cond = sp.And(cond, sp.Or(sp.And(r < lo, r < hi), sp.And(r > lo, r > hi)))
    return (sorted(inside) if all(r.is_number for r in inside) else inside), cond


def sometimes_real(r):
    rng = random.Random(3)
    for t in range(6):
        v = r.subs({s: draw(s, t, i, rng, {}) or 1 for i, s in enumerate(sorted(r.free_symbols, key=str))})
        if v.is_real or v.is_real is None and abs(sp.im(sp.N(v))) < 1e-12:
            return True
    return False


def sign_hint(body, x):
    free = sorted((s for s in body.free_symbols if type(s) is sp.Symbol and s != x and s.is_real and s.is_positive is None and s.is_negative is None), key=str)
    return f" It may depend on the sign of ${tex(free[0])}$. If that is positive, say so first with ${tex(free[0])}\\in\\mathbb{{R}}_{{>0}}$." if free else ""


def agrees(body, x, lo, hi, out):
    """Does the result match numerical integration at a few points? True also when that cannot be checked. Otherwise the numerical value, or False when it depends on names."""
    if isinstance(out, sp.Piecewise) and (x in out.free_symbols or all(undone(v) for v, _ in out.args)):
        return False                                # its cases depend on the variable of the integral
    names_ = sorted((body.free_symbols | lo.free_symbols | hi.free_symbols) - {x}, key=str)
    if any(isinstance(s, (Atom, Family, sp.Indexed, sp.IndexedBase, Constant)) for s in names_) or body.has(sp.Sum, sp.Product, sp.Integral) or len(names_) > 5:
        return True
    rng, start, told = random.Random(5), time.monotonic(), {}       # told: how often each case of the result was compared
    cases = [v for v, _ in out.args if not undone(v)] if isinstance(out, sp.Piecewise) else [out]
    each_ = 3 if len(cases) == 1 and not body.has(sp.Abs, sp.sign, sp.Max, sp.Min) else 2 if len(cases) < 4 else 1
    for t in range(1 if not names_ else 40):
        if time.monotonic() - start > 8 or min((told.get(v, 0) for v in cases), default=0) >= each_ and sum(told.values()) >= (8 if body.has(sp.Abs, sp.sign, sp.Max, sp.Min) else 3):
            break
        point = {}
        for i, s in enumerate(names_):
            v = draw(s, t, i, rng, {q.name: w for q, w in point.items()})
            point[s] = sp.Integer(1) if v is None else v
        put = lambda e: e.subs(point, simultaneous=True)
        case = out
        if isinstance(out, sp.Piecewise):
            try:
                case = next((v for v, c in out.args if put(c) == True), None)
            except TypeError:
                case = None
            if case is None or undone(case) or told.get(case, 0) >= 3 and min((told.get(v, 0) for v in cases), default=0) < each_:
                continue
        told[case] = told.get(case, 0) + 1

        def look():
            try:
                want = put(out)
            except TypeError:                       # its conditions compare numbers that are not real here
                return False
            if want.has(sp.Integral, sp.oo, -sp.oo):
                return True
            got, err = quadrature(put(body), x, put(lo), put(hi))
            if want.has(sp.nan, sp.zoo):
                return True if err > 1e-9 * (1 + abs(got)) else got
            want = mpmath.mpmathify(sp.N(want, 20))
            size_ = 1 + abs(got)
            return True if abs(got - want) < 1e-6 * size_ or err > 1e-9 * size_ and abs(got - want) < 300 * err else got
        ok = within(3, look, True)
        if ok is not True:
            return False if names_ else ok
    return True


def real_condition(c):
    """SymPy writes |arg(s)| < π/2 for s > 0."""
    a = c.lhs.args[0] if isinstance(c.lhs, sp.Abs) else c.lhs
    if isinstance(a, sp.arg) and a.args[0].is_real and (c.rhs in (sp.pi / 2, sp.pi) and isinstance(c, sp.StrictLessThan) or c.rhs == sp.pi / 2 and isinstance(c, sp.LessThan)):
        return a.args[0] > 0
    return c


def antiderivative(f, x):
    if not getattr(x, "is_Symbol", False):
        raise MathError("This variable already has a value, so the integral needs limits.")
    body = f(x)

    def one(e):
        out = sp.integrate(visible(e, x, "integrate"), x)
        if unreal(e) and not out.has(sp.Integral):
            told = [within(2, lambda: agree_at(slope, e, p)) for slope in [out.diff(x)] for p in places(slope, e)]
            if wraps(e, x) or False in told or True not in told and cut_in(e, [x]):
                raise MathError(BRANCH)
        return settle(out + constant([x]))
    return body.applyfunc(one) if is_mat(body) else one(scalar(body, "An integral"))


def limit(f, name, to, side="+-"):
    try:
        out = limit_(f, name, to, side)
    except TypeError as e:
        if "non-real" not in str(e):
            raise
        raise MathError("I cannot find this limit at a complex number.")
    if isinstance(to, sp.Basic) and unreal(to) and side == "+-":     # from every direction, not only from the left and the right
        u = sp.Dummy()
        body, told = f(u), []

        def look(point, way):
            want, off = case_at(out, point), []
            for k in (20, 60):
                near_ = case_at(body, point | {u: to.subs(point) + sp.Rational(1, 10**k) * way})
                if want is None or near_ is None or not (want.is_number and near_.is_number):
                    return None
                a, b = sp.N(near_, 30, maxn=400), sp.N(want, 30)
                if not (a.is_finite and b.is_finite):
                    return False
                off.append(abs(a - b))
                if off[0] < 1e-6 * (1 + abs(b)):
                    return True
            return bool(off[1] < off[0] / 2)        # 1/ln x goes to 0 slowly
        for point in places(to, out, body) if isinstance(body, sp.Basic) and not is_any(body) else ():
            told += [within(1, lambda: look(point, way)) for way in (1, -1, sp.I, -sp.I, 3 + 2 * sp.I, -2 + 3 * sp.I, -3 - 2 * sp.I, 2 - 3 * sp.I)]
            if False in told or not point.keys() - {u}:
                break
        if False in told or out.has(sp.oo, -sp.oo, sp.zoo) or True not in told and cut_in(body, [u]):
            raise MathError("I cannot confirm this limit from every direction in the complex plane.")
    return out


def limit_(f, name, to, side):
    to = sp.sympify(scalar(to, "A limit"))
    x = sp.Dummy(name, real=True)
    body = visible(sp.sympify(scalar(f(x), "A limit")), x, "take a limit")
    if unreal(to) and kinked(f, 1):
        raise MathError("I can take a limit at a complex number only of a formula without absolute values, and without roots or logarithms that depend on the branch.")
    if to.is_infinite:
        return one_limit(body, x, to, "+")
    if side != "+-":
        return one_limit(body, x, to, side)
    right, left = one_limit(body, x, to, "+"), one_limit(body, x, to, "-")
    if right == left or sp.simplify(right - left) == 0:
        return right
    if right.has(sp.Limit) or left.has(sp.Limit):
        if body.has(AppliedUndef) and (q := by_rates(body, x, to)) is not None:
            note("The functions are taken to be differentiable.")
            return q
        raise MathError("SymPy has no method for this limit.")
    raise Finding(f"This limit does not exist: from the left it is ${tex(left)}$, and from the right ${tex(right)}$. For one side only, write ${tex(to)}^+$ or ${tex(to)}^-$.")


def by_rates(body, x, to):
    """(f(x + h) - f(x))/h as h goes to 0: when top and bottom are both 0, compare their derivatives."""
    top, bottom = sp.fraction(sp.together(body))
    for _ in range(4):
        a, b = (sp.simplify(q.subs(x, to).doit()) for q in (top, bottom))
        if b != 0:
            return a / b
        if a != 0:
            return None
        top, bottom = top.diff(x).doit(), bottom.diff(x).doit()
    return None


def branch(body, x, p):
    """max(x, 0), |x|, and similar functions of x alone, replaced by the formula that they follow near p."""
    simple = lambda *qs: all(q.free_symbols <= {x} and q.is_rational_function(x) for q in qs)
    at_ = lambda q: q.subs(x, p)

    def pick(q):
        if not q.has(x) or not simple(*q.args[:1] if isinstance(q, sp.Heaviside) else q.args):
            return q
        if isinstance(q, (sp.Max, sp.Min)):
            return (max if isinstance(q, sp.Max) else min)(q.args, key=at_)
        s = sp.sign(at_(q.args[0]))
        return q if s not in (1, -1) else s * q.args[0] if isinstance(q, sp.Abs) else s if isinstance(q, sp.sign) else sp.Integer((s + 1) / 2)
    return body.replace(lambda q: isinstance(q, (sp.Max, sp.Min, sp.Abs, sp.sign, sp.Heaviside)), pick) if to_number(p) and body.has(sp.Max, sp.Min, sp.Abs, sp.sign, sp.Heaviside) else body


def to_number(p):
    return p.is_number and p.is_real and p.is_finite


def one_limit(body, x, to, side):
    """The limit from one side. A value with separate cases for a parameter keeps them."""
    near_ = sp.Integer(10)**9 if to == sp.oo else -sp.Integer(10)**9 if to == -sp.oo else to + sp.Rational(1, 10**9) * (1 if side == "+" else -1)
    body = branch(body, x, near_)
    if not body.has(sp.Piecewise):
        return checked_limit(body, x, to, side)
    folded = within(4, lambda: sp.piecewise_fold(body), body)
    if not isinstance(folded, sp.Piecewise):
        return checked_limit(body, x, to, side)
    out = []
    for v, c in folded.args:
        if isinstance(c, sp.Eq) and isinstance(c.lhs, Ranged) and c.rhs.is_number and not (c.lhs.dom[0] < c.rhs < c.lhs.dom[1]):
            continue
        if c is not sp.true and c.has(x):
            c = c.xreplace({r: sp.false if isinstance(r, sp.Eq) else sp.true for r in c.atoms(sp.Eq, sp.Ne) if r.has(x)})
            c = c.subs(x, near_) if c.has(x) else c
        if c == False:
            continue
        if undone(v) and out:
            out.append((sp.Limit(v, x, to, side), c))
        else:
            out.append((checked_limit(v, x, to, side), c))
        if c == True:
            break
    return sp.piecewise_fold(sp.Piecewise(*out))


def settles(body, x, to, side, out):
    """Do the values of body come closer to the limit that SymPy found? None when that cannot be seen."""
    names_ = sorted(body.free_symbols - {x}, key=str)
    if out.has(sp.Limit, sp.Sum, sp.Integral) or body.has(sp.Sum, sp.Product, sp.Integral, sp.Indexed, AppliedUndef) or any(isinstance(s, (Atom, Family, sp.IndexedBase, Constant)) or is_random(s) for s in names_) or len(names_) > 4:
        return None
    rng = random.Random(9)
    for t in range(6 if names_ else 1):
        point = {}
        for i, s in enumerate(names_):
            v = draw(s, t, i, rng, {q.name: w for q, w in point.items()})
            point[s] = sp.Integer(1) if v is None else v
        want = out.subs(point, simultaneous=True)
        if not want.is_number or want.has(sp.nan, sp.zoo):
            continue
        far = []
        for m in (3, 5, 7):
            u = sp.Integer(10)**m * (1 if to == sp.oo else -1) if to.is_infinite else to.subs(point) + sp.Rational(1, 10**m) * (1 if side == "+" else -1)
            if any(p.is_Pow and p.exp.has(x) for p in sp.preorder_traversal(body)):      # (1/3)^10000000 as a fraction is too long
                u = sp.Float(u, 60)
            q = sp.N(body.subs(point, simultaneous=True).subs(x, u), 30, maxn=400)
            if not q.is_number or q.has(sp.nan, sp.zoo):
                break
            far.append((sp.re(q), sp.im(q)))
        if len(far) < 3 or any(abs(b) > 1e-9 for _, b in far) and want.is_real:
            continue
        if want.is_infinite:
            if not (far[2][0] > far[0][0] if want == sp.oo else far[2][0] < far[0][0]) or abs(far[2][0]) < 2:
                return False
        elif abs(far[2][0] - sp.re(sp.N(want, 30))) > 1e-4 and not abs(far[2][0] - sp.re(sp.N(want, 30))) < 0.7 * abs(far[0][0] - sp.re(sp.N(want, 30))):
            return False
    return True


def checked_limit(body, x, to, side):
    out = bare_limit(body, x, to, side)
    if within(6, lambda: settles(body, x, to, side, out)) is False:
        free = [s for s in body.free_symbols if type(s) is sp.Symbol and s != x and s.is_real and s.is_positive is None and s.is_negative is None]
        raise MathError("SymPy gives a result for this limit that a numerical check contradicts, so I do not show it." + (f" The limit may depend on the sign of ${tex(free[0])}$. If that is positive, say so first with ${tex(free[0])}\\in\\mathbb{{R}}_{{>0}}$." if free else ""))
    return out


def small_base(b):
    """Is |b| < 1 for every value of its letters, as in 1 - ηλ with η and λ between 0 and 1?"""
    vs = sorted(b.free_symbols, key=str)
    if not 0 < len(vs) < 5 or not all(isinstance(v, Ranged) and v.dom[0].is_finite and v.dom[1].is_finite for v in vs) or not b.is_polynomial(*vs) or any(sp.degree(b, v) != 1 for v in vs):
        return False
    ends = [b.xreplace(dict(zip(vs, q))) for q in itertools.product(*[(sp.sympify(v.dom[0]), sp.sympify(v.dom[1])) for v in vs])]      # linear in each letter, so the extremes are at the corners
    return all(abs(e) <= 1 for e in ends) and len(set(ends)) > 1


def geometric(body, x, to):
    """The limit of terms such as n^2 r^n, which is 0 when |r| < 1."""
    e, bases = sp.powsimp(grow(body, power_base=False)), {}
    up = 1 if to == sp.oo else -1
    for q in {q for q in sp.preorder_traversal(e) if q.is_Pow and q.exp.has(x)}:
        b, p = q.base, grow(q.exp)
        if b.has(x) or not p.is_polynomial(x) or sp.degree(p, x) != 1 or not p.coeff(x).is_number:
            return None
        k = p.coeff(x) * up
        b = b if k > 0 else 1 / b
        if b.is_number or not (b.is_Symbol or (1 / b).is_Symbol or small_base(b)):
            return None
        bases.setdefault(b, []).append(q)
    if len(bases) != 1:
        return None
    (b, qs), = bases.items()
    s, y = b if b.is_Symbol or small_base(b) else 1 / b, sp.Dummy("y")
    dom = getattr(s, "dom", None)
    small = small_base(b) or dom and (dom[0] >= -1 and dom[1] <= 1 if b.is_Symbol else dom[0] >= 1 or dom[1] <= -1)
    if dom and not small:
        if e in qs and (b.is_Symbol and dom[0] >= 1 or not b.is_Symbol and dom[0] >= 0 and dom[1] <= 1):
            return sp.oo
        return None
    if not small and (sp.log(s).is_positive or sp.log(s).is_negative):
        return None
    top, bottom = sp.fraction(sp.together(e.xreplace({q: y for q in qs})))
    if any(not t.is_polynomial(x, y) for t in (top, bottom)):
        return None
    top, bottom = (grow(t.xreplace({}).subs(y, 0)) for t in (top, bottom))       # a power of n does not change this
    if bottom == 0 or grow(e.xreplace({q: y for q in qs})).subs(y, 0).has(sp.zoo, sp.nan):
        return None
    out = sp.limit(sp.cancel(top / bottom), x, to)
    return out if small else sp.Piecewise((out, sp.Abs(s) < 1 if b.is_Symbol else sp.Abs(s) > 1), (sp.Limit(body, x, to), True))


def bare_limit(body, x, to, side):
    if to in (sp.oo, -sp.oo) and (got := geometric(body, x, to)) is not None:
        return got
    if to is sp.oo:                                 # a^t converges or not, depending on |a|
        for q in sorted(body.atoms(sp.Pow), key=str):
            if q.exp.has(x) and not q.base.has(x) and not q.base.is_number and (q.exp / x).is_positive and not q.base.is_positive:
                raise MathError(f"This depends on whether ${tex(q.base)}$ is between -1 and 1. Give it a name first, as in $r\\in(-1,1)$, and write $r^{{{tex(q.exp)}}}$ in its place.")
    unit = {s: 1 / (1 + sp.Dummy(positive=True)) for s in body.free_symbols if isinstance(s, Ranged) and s.dom[0] == 0 and s.dom[1] == 1}      # so that SymPy knows ln β < 0
    try:
        out = sp.limit(body.xreplace(unit), x, to, side)
    except NotImplementedError:
        out = None
    if out is None or out.has(sp.sign, sp.Limit) and out.has(sp.oo, -sp.oo):
        free = [s for s in body.free_symbols if isinstance(s, sp.Symbol) and s != x and not (s.is_positive or s.is_negative)]
        raise MathError("SymPy has no method for this limit." + (f" It may depend on the sign of ${tex(free[0])}$. If that is positive, say so first with ${tex(free[0])}\\in\\mathbb{{R}}_{{>0}}$." if free else ""))
    if out.has(sp.AccumBounds) or out.has(sp.zoo, sp.nan) and any(q.is_Pow and q.base.is_negative and q.exp.has(x) for q in sp.preorder_traversal(body)):
        raise Finding("This limit does not exist, because the value keeps moving up and down.")
    if out.has(sp.zoo, sp.nan) or out.has(sp.AccumBounds):
        free = [s for s in body.free_symbols if s != x and isinstance(s, sp.Symbol) and not (s.is_positive or s.is_negative)]
        raise MathError("SymPy has no method for this limit." + (f" It may depend on the sign of ${tex(free[0])}$. If that is positive, say so first with ${tex(free[0])}\\in\\mathbb{{R}}_{{>0}}$." if free else ""))
    return sp.simplify(out.xreplace({next(iter(v.free_symbols)): 1 / s - 1 for s, v in unit.items()})) if unit else out


# ---------------------------------------------------------------- derivatives
def diff(f, *vs, given=()):
    """The derivative of f. Each v is a name, or a pair (name, order). given: arguments of a function around it, which must not contain v."""
    f = tidy(f)
    for v in vs:
        v = v[0] if isinstance(v, tuple) else v
        if any(v in symbols(tidy(g)) for g in given):
            raise MathError(f"The derivative by ${tex(v)}$ is inside this function, and ${tex(v)}$ is also in its argument. Use another letter for one of them.")
    for v in vs:
        v, n = v if isinstance(v, tuple) else (v, 1)
        if not (getattr(v, "is_Symbol", False) or isinstance(v, sp.Indexed)):
            raise MathError("I can only differentiate with respect to a name that has no value here.")
        for _ in range(n):
            f = f.applyfunc(lambda e: diff1(e, v)) if is_mat(f) else mdiff(f, v) if isinstance(f, Mat) else Flex(diff1(f.k, v)) if isinstance(f, Flex) else diff1(f, v)
    return gathered(f)


def symbols(l):
    """Every SymPy name inside a letter or an expression, bound variables included."""
    if isinstance(l, Letter):
        return (set().union(*[symbols(x) for x in l.node[1:]]) if l.node else set()) | l.r.free_symbols | l.c.free_symbols
    if isinstance(l, Mat):
        return l.r.free_symbols | l.c.free_symbols | set().union(set(), *[symbols(k).union(*[symbols(x) for x in w]) for k, w in l.list()])
    if isinstance(l, Flex):
        return symbols(l.k)
    if not isinstance(l, sp.Basic):
        return set()
    out = set()
    for s in l.free_symbols:
        out |= set().union(set(), *[symbols(x) for x in s.word]) if isinstance(s, Atom) else {s}
        if isinstance(s, (Random, Sample)):
            out |= set().union(set(), *[symbols(q) for q in s.law[1:]])
    return out


def depends(l, v):
    return v in symbols(l) or not isinstance(v, sp.Dummy) and v.name in names(l)


def hidden(e, v):
    """Does v sit inside an atom of e, where SymPy cannot see it?"""
    return isinstance(v, sp.Symbol) and any(depends(l, v) for s in getattr(e, "free_symbols", ()) if isinstance(s, (Atom, Random, Sample)) for l in (s.word if isinstance(s, Atom) else s.law[1:]))


def visible(e, v, what):
    if hidden(e, v):
        tied = next((sorted(a.word[0].atoms(sp.Indexed), key=str) for a in e.free_symbols if isinstance(a, Atom) and a.kind == "E" and hidden(a, v) and len({q.base for q in a.word[0].atoms(sp.Indexed) if is_random(q)}) > 1), None)
        if tied:
            raise MathError(f"I do not know how {' and '.join(f'${tex(q)}$' for q in tied if is_random(q))} depend on each other. If they are independent, say so on one line with ⊥.")
        raise MathError(f"${v.name}$ is inside an expected value or a matrix operation with a named size, and I cannot {what} there.")
    return e


def dletter(l, v):
    """The derivative of a composite letter, such as (XᵀX + λI)⁻¹, with respect to the number v."""
    op, args = l.node[0], l.node[1:]
    if op == "rand":
        raise MathError(f"The distribution of ${l.name}$ depends on ${v.name}$, so I cannot differentiate it.")
    if op in ("inv", "sum"):
        d = diff(args[0], v)
    elif op == "each":
        r, c = l.r, l.c
        d = build(r, c, in_terms(diff1(args[0], v), r, c))
        for s in slots(args[0]):
            if any(depends(x, v) for x in s.word):
                d = add(d, had(build(r, c, in_terms(diff_(args[0], s), r, c)), dword(s.word, v)))
    else:
        raise MathError(f"${v.name}$ is inside an entry-by-entry operation, and I cannot differentiate that with a named size. Use a number for the size.")
    if l.inv:
        inv = Mat(l.r, l.c, {(l._replace(t=False),): sp.Integer(1)})
        d = mul(-1, mul(mul(inv, d), inv))
    return T(d) if l.t else d


def dword(w, v):
    """The derivative of a product of letters with respect to the number v, or None if v is not in it."""
    out = None
    for i, l in enumerate(w):
        if l.node and any(depends(x, v) for x in l.node[1:]):
            d = dletter(l, v)
            if w[:i]:
                d = mul(Mat(shape(w[0])[0], shape(w[i - 1])[1], {w[:i]: sp.Integer(1)}), d)
            if w[i + 1:]:
                d = mul(d, Mat(shape(w[i + 1])[0], shape(w[-1])[1], {w[i + 1:]: sp.Integer(1)}))
            out = d if out is None else add(out, d)
    return out


def datom(a, v):
    """The derivative of an atom."""
    if a.kind == "E":
        if any(depends(q, v) for x in randoms(a.word[0]) for q in lawof(x)[1:]) or v in randoms(a.word[0]):
            raise MathError("The distribution itself depends on this name, so I cannot differentiate inside the expected value.")
        note("The derivative was moved inside the expected value.")
        return expect(diff1(a.word[0], v), a.word[1])
    d = dword(a.word, v)
    if d is None:
        raise MathError(f"I cannot differentiate ${tex(a)}$ with respect to ${v.name}$.")
    if a.kind == "inner":
        return scalar(d)
    if a.kind == "tr":
        return trace(d)
    return a * trace(mul(inverse(product(a.word, {}, a.word[0].r)), d))


def diff1(e, v):
    e = sp.sympify(e)
    if e.has(sp.log) and e.has(sp.Sum, sp.Product):      # ln L is the sum of the logarithms, up to a constant that a derivative does not see
        e = e.replace(lambda x: isinstance(x, sp.log) and x.args[0].has(sp.Sum, sp.Product) and not any(q.as_base_exp()[1].has(v) and q.as_base_exp()[0] != sp.E for q in sp.Mul.make_args(x.args[0])), lambda x: clean(parts_of_log(x.args[0], lambda q, lims: True)))
    mine = {l.plain for a in e.free_symbols if isinstance(a, Atom) for l in letters(a) if entry_of(v, l)}
    for p in mine:
        e = spell(e, p)
    if hidden(e, v):
        inside = [a for a in e.free_symbols if isinstance(a, Atom) and hidden(a, v)]
        if any(not isinstance(a, Atom) and hidden(a, v) for a in e.free_symbols):
            raise MathError(f"The distribution depends on ${v.name}$, so I cannot differentiate this random variable.")
        seen = {a: sp.Dummy(real=True) for a in inside}
        e1, back = e.xreplace(seen), {d: a for a, d in seen.items()}
        return sp.Add(diff1(e1, v), *[diff_(e1, d) * datom(a, v) for a, d in seen.items()]).xreplace(back)
    return by_name(e, v)


KINKED = (sp.Abs, sp.sign, sp.Max, sp.Min, sp.re, sp.im, sp.arg, sp.conjugate)


PLACES = [sp.Rational(a, 10) + sp.I * sp.Rational(b, 10) for a, b in ((7, 4), (-20, 30), (-13, -8), (3, -26), (-4, 53), (31, -47), (-62, 19), (17, 91), (-33, -74), (2, 1), (-83, 31), (-210, 430), (350, -1200), (-900, 2700))]


def places(*es):
    """Values for the names in es: real numbers, or complex ones for names declared with ℂ. Nothing where a name stands for more than a number."""
    names_ = sorted({q for e in es for q in e.free_symbols | e.atoms(sp.Indexed) if not isinstance(q, sp.IndexedBase)}, key=str)
    if any(isinstance(q, (Atom, Family, Constant, Random)) or is_random(q) for q in names_) or any(e.has(AppliedUndef, sp.Sum, sp.Product) for e in es):
        return
    inner = {k for q in names_ if isinstance(q, sp.Indexed) for k in q.free_symbols}
    for t, _ in enumerate(PLACES):
        rng, point, known = random.Random(t), {}, {}
        for i, q in enumerate(names_):
            if q not in inner:
                v = PLACES[(t + 3 * i) % len(PLACES)] if q.is_real is None else draw(sp.Dummy(**q.assumptions0) if isinstance(q, sp.Indexed) else q, t + 6, i, rng, known)
                if v is None:
                    break
                point[q] = v
                known[str(q)] = v
        else:
            yield point


def case_at(e, point):
    """e at this point as a formula without cases, or None."""
    try:
        e = e.xreplace({q: point[q] for q in point if isinstance(q, sp.Indexed)}).subs(point, simultaneous=True)
        return None if e.has(sp.Piecewise, sp.Integral, sp.nan, sp.zoo, sp.oo, -sp.oo) else e
    except TypeError:                               # a condition compares numbers that are not real
        return None


def agree_at(a, b, point):
    """Are a and b the same number here? None when that cannot be told."""
    u, v = case_at(a, point), case_at(b, point)
    if u is None or v is None or not (u.is_number and v.is_number):
        return None
    u, v = sp.N(u, 20), sp.N(v, 20)
    return bool(abs(u - v) < 1e-9 * (1 + abs(u))) if u.is_finite and v.is_finite else None


def one_case(e):
    """The formula in a value with cases, where the others say only what holds at single points or have no formula. Otherwise e."""
    def pick(q):
        good = [(v, c) for v, c in q.args if not v.has(sp.Integral)]
        return good[0][0] if good and (len(good) == 1 or all(not isinstance(r, (sp.Lt, sp.Le, sp.Gt, sp.Ge)) or r.has(sp.oo, -sp.oo) for _, c in good if isinstance(c, sp.Basic) for r in c.atoms(sp.core.relational.Relational))) else q
    return e.replace(lambda q: isinstance(q, sp.Piecewise), pick)


def kinked(f, n):
    """Is the function f of n numbers another formula for complex numbers than for real ones? It is with an absolute value, and √(x²) is |x| for a real x only."""
    us, vs = [sp.Dummy() for _ in range(n)], [sp.Dummy(real=True) for _ in range(n)]
    g, h = f(*us), f(*vs)
    if not all(isinstance(e, sp.Basic) and not is_any(e) or is_mat(e) for e in (g, h)):
        return True
    back = dict(zip(vs, us))
    for a, b in zip(g, h) if is_mat(g) else [(g, h)]:
        a, b = one_case(a), one_case(b).xreplace(back)
        if any(e.has(sp.Piecewise, *KINKED) for e in (a, b)) or any(wraps(a, u) for u in us) and not any(wraps(b, u) for u in us):
            return True
        if a != b:
            told = [within(2, lambda: agree_at(a, b, p)) for p in places(a, b)]
            if False in told or True not in told and grow(a - b) != 0:
                return True
    return False


BRANCH = "There is a root or a logarithm of a complex number in here, whose branch I cannot follow."


def cut_in(e, vs):
    """Is there a root or a logarithm of a complex number in e that changes with one of the names vs?"""
    return isinstance(e, sp.Basic) and not is_any(e) and any((isinstance(q, sp.log) or not q.exp.is_integer and q.base != sp.E) and q.args[0].has(*vs) and unreal(q.args[0]) for q in e.atoms(sp.log, sp.Pow)) if vs else False


CUTS = (sp.log, sp.atan, sp.acot, sp.atanh, sp.acoth, sp.asin, sp.acos, sp.asinh, sp.acosh)


def cuts_of(e):
    """The roots, logarithms, and inverse functions of complex numbers in e."""
    return [q for q in e.atoms(sp.Pow, *CUTS) if (isinstance(q, CUTS) or not q.exp.is_integer and q.base != sp.E) and unreal(q.args[0])]


def wraps(e, x):
    """Is there a root or a logarithm of an exponential in e, such as ln(e^z), which is z only near 0?"""
    return any(any(q.has(x) and unreal(q) for q in [*u.args[0].atoms(sp.exp), *(p for p in u.args[0].atoms(sp.Pow) if p.exp.free_symbols)]) for u in cuts_of(e))


def straight(u, s, zero=False):
    """Does u move along a straight line that meets the real numbers only at p ≥ 0, or that is parallel to them? Then it cannot cross the negative numbers without going through 0. With zero, p has to be 0."""
    c, change = sp.expand(u).as_independent(s, as_Add=True)
    parts = {}
    for q in sp.Add.make_args(change):
        k, r = q.as_independent(s, as_Add=False)
        if r.as_base_exp()[0] != s or not r.as_base_exp()[1].is_real:
            return False
        parts[r] = parts.get(r, 0) + k
    ks = [k for k in map(grow, parts.values()) if k != 0]
    if not zero and all(k.is_real for k in ks):
        return True
    real = lambda q: q.is_real or sp.cancel(sp.expand(q)).is_real
    if not all(real(k / ks[0]) for k in ks):
        return False
    ends = [sp.Integer(0)] if zero else [c, grow(c + sum(ks)), c.as_independent(*c.free_symbols, as_Add=True)[0] if c.free_symbols else c]
    return any(p.is_nonnegative and real((c - p) / ks[0]) for p in ends)


def along_way(x, lo, hi):
    """(s, a function that puts the place at s > 0 on the way from lo to hi for x), or None for the function."""
    s = sp.Dummy(positive=True)
    way = lo + (hi - lo) * s if lo.is_finite is not False and hi.is_finite is not False else s if lo.is_finite is False and hi.is_finite is False else lo + s if hi == sp.oo else hi - s if lo == -sp.oo else None
    return s, None if way is None else lambda u: u.xreplace({x: way})


def straight_way(body, x, lo, hi):
    """Can the roots and logarithms that an integral of body brings in be followed from lo to hi? They can when everything in body that can be 0 below a fraction line, or inside of a root or a logarithm, moves along a straight line."""
    s, here = along_way(x, lo, hi)
    if here is None:
        return False
    v = sp.Dummy(positive=True) if lo.is_nonnegative and hi.is_nonnegative else sp.Dummy(real=True)
    real = lambda u: not unreal(lo) and not unreal(hi) and not unreal(u) and bool(u.xreplace({x: v}).is_real)      # a real function of a real x, as next to a complex constant, stays on the real line
    if any(q.has(x) and not all(map(real, q.args)) and not isinstance(q, (sp.exp, sp.sin, sp.cos, sp.sinh, sp.cosh, *CUTS)) for q in body.atoms(sp.Function)):
        return False
    for q in body.atoms(sp.Pow, *CUTS):
        u = q.args[0]
        if not u.has(x) or isinstance(q, sp.Pow) and q.exp.is_integer and q.exp.is_nonnegative or real(u):
            continue
        if isinstance(q, sp.Pow) and q.exp.is_integer:      # only where it is 0 counts, so each factor can be looked at by itself
            parts = [g for g, _ in sp.factor_list(u)[1]] if u.is_polynomial(x) else [u]
            if not any(all(straight(here(g), s) or straight(here(-g), s) for g in gs if g.has(x)) for gs in (parts, [u])):
                return False
        elif not straight(here(u), s, zero=isinstance(q, CUTS) and not isinstance(q, sp.log)):
            return False
    return True


ONE_VALUED = (sp.exp, sp.sin, sp.cos, sp.tan, sp.cot, sp.sec, sp.csc, sp.sinh, sp.cosh, sp.tanh, sp.coth, sp.sech, sp.csch, sp.erf, sp.erfc, sp.erfi, sp.Si, sp.Shi, sp.fresnels, sp.fresnelc, sp.gamma)


def branched(e):
    """Is there a function in e that can have several branches, such as a logarithm or Ci, of something with a name in it?"""
    return any(q.args[0].free_symbols for q in cuts_of(e)) or any(q.free_symbols and not isinstance(q, (*ONE_VALUED, *CUTS, sp.Piecewise)) for q in e.atoms(sp.Function))


def merged(body, x, lo, hi, out):
    """Is there one logarithm in out for two factors that turn around 0 by themselves? Each angle is less than π, but not their sum."""
    us = {q.args[0] for q in body.atoms(sp.Pow, *CUTS) if q.args[0].has(x) and q.args[0].is_polynomial(x) and not (isinstance(q, sp.Pow) and q.exp.is_integer and q.exp.is_nonnegative)}
    s, here = along_way(x, lo, hi)
    parts = lambda u: [u] if straight(here(u), s) or straight(here(-u), s) else [g for g, _ in within(2, lambda: sp.factor_list(u)[1], [(u, 1)]) if g.has(x)]      # x³ + 1 from 0 turns as one
    factors = {g for u in us for g in parts(u)}
    both = [[g.xreplace({x: v}) for v in (lo, hi) if v.is_finite is not False] for g in factors]
    ends = [[e for e in es if e.free_symbols] for es in both]
    if len([e for e in ends if e]) < 2:
        return False
    slopes = [sp.diff(here(g), s) for g in factors]
    free = lambda u: not within(2, lambda: sp.cancel(sp.expand(u)), u).free_symbols
    given = {q.args[0] for q in cuts_of(body) if not q.has(x)}

    def own(u):
        """Is the logarithm of u that of one factor, which can be divided by its slope, or of two whose angles cancel, as those of 1 + iz and 1 - iz do? Their sum is a real number p ≥ 0."""
        top, below = sp.fraction(sp.together(u))
        groups = [g for n in (2, 3) for g in itertools.combinations([es for es in ends if es], n)]
        for g in groups:
            for es in itertools.product(*g):
                if free(top * below / sp.Mul(*es)) and not (len(es) == 2 and not below.free_symbols and sp.expand(sum(es)).is_nonnegative):
                    return False                    # it can be that of these factors, whatever else has the same value
        if any(w != 0 and free(top * below / w) for es, k in zip(both, slopes) for e in (*es, sp.Mul(*es)) for w in ([e] if k.has(s) else [e, e * k])):
            return True
        pairs = [(a, b) for m, es in enumerate(ends) for other in ends[m + 1:] for a in es for b in other]
        return not below.free_symbols and any(sp.expand(a + b).is_nonnegative and free(top / (a * b)) for a, b in pairs)

    def few(u):
        """Has u something to do with no more than one factor?"""
        roots = lambda e: {r for r in e.atoms(sp.Pow) if r.free_symbols and not r.exp.is_integer and r.base != sp.E}
        shares = lambda e: bool(roots(e) - roots(u)) or within(2, lambda: bool(sp.gcd(sp.numer(sp.together(u)), sp.numer(sp.together(e)), extension=True).free_symbols), True)
        return sum(any(map(shares, es)) for es in ends) < 2

    def safe(q):
        u = q.args[0]
        if own(u):
            return True
        if u in given:                              # it was in the integral already
            return few(u)
        plain = isinstance(q, sp.log) and not any(r.free_symbols and not r.exp.is_integer and r.base != sp.E for r in u.atoms(sp.Pow))
        return not plain and few(u)                 # no common factor found is not enough for ln(z² + 2·10⁶)
    shown = out.replace(lambda q: isinstance(q, sp.Integral), lambda q: sp.Integer(0))      # a case can be the integral as it was
    return any(not safe(q) for q in cuts_of(shown) if q.args[0].free_symbols)


def new_cuts(body, x, lo, hi, out):
    """Can a root or a logarithm that the integral brings in change its branch on the way? ln(1 + z) cannot. ln((1 + z)² + 1) can, and so can ln(10 + e^z)."""
    if not (body.free_symbols | lo.free_symbols | hi.free_symbols) - {x}:
        return False                                # numbers only, which along checks
    old = {q.args[0].xreplace({x: v}) for q in cuts_of(body) for v in (lo, hi)}
    for q in cuts_of(out):
        u = q.args[0]
        rest, terms = sp.expand(u).as_independent(*u.free_symbols, as_Add=True) if u.free_symbols else (u, sp.Integer(0))
        if u.free_symbols and u not in old and not any(grow(u - w) == 0 for w in old) and (len(sp.Add.make_args(terms)) > 1 or not rest.is_nonnegative or rest != 0 and not isinstance(q, (sp.log, sp.Pow))):
            return True
    if straight_way(body, x, lo, hi):
        return merged(body, x, lo, hi, out)
    if branched(out):
        return True
    way = within(5, lambda: sp.integrate(body, x))  # the logarithms at the two ends can cancel, although one of them has changed its branch
    return way is None or way.has(sp.Integral) or branched(way.xreplace({x: sp.Symbol("x")}))


def along(body, x, lo, hi, out):
    """Does the result of an integral with complex numbers match numbers? SymPy can miss a pole on the way, and the branch of a logarithm. None when that cannot be told."""
    if isinstance(out, sp.Integral):
        return True
    t, finite, told = sp.Dummy(real=True), lo.is_finite is not False and hi.is_finite is not False, 0
    f = body.xreplace({x: lo + (hi - lo) * t}) * (hi - lo) if finite else body
    cuts = [mpmath.mpf(q) for q in ("0", "0.0001", "0.017", "0.137", "0.291", "0.433", "0.578", "0.719", "0.853", "0.981", "0.9999", "1")]

    def value(point):
        if not isinstance(out, sp.Piecewise):
            return case_at(one_case(out), point)
        for v, c in out.args:
            try:
                holds = c.subs(point) if isinstance(c, sp.Basic) else c
            except TypeError:                       # z > -2 is SymPy's condition for a real z
                holds = None
            if holds == False:
                continue
            return case_at(one_case(v), point)
        return None

    def look(point):
        want, large = value(point), max(abs(q) for q in point.values()) > 20
        if want is None or not want.is_number or large and not finite:
            return None
        want = mpmath.mpmathify(sp.N(want, 20))
        g = f.xreplace({q: point[q] for q in point if isinstance(q, sp.Indexed)}).subs(point, simultaneous=True)
        if g.has(sp.Integral, sp.Piecewise):
            return None
        if finite:
            h, w = sp.lambdify(t, g, NUMERIC), cuts[1]
            again = mpmath.quad(h, [cuts[1], *(cuts[-2] * i / 23 for i in range(1, 23)), cuts[-2]]) if large else None
            parts = [mpmath.quad(lambda s: h(w * s**40) * 40 * w * s**39, [0, 1], error=True),      # this also adds up x^(-9/10) near 0
                     *(mpmath.quad(h, [p, q], error=True) for p, q in zip(cuts[1:], cuts[2:-1])), mpmath.quad(lambda s: h(1 - w * s**40) * 40 * w * s**39, [0, 1], error=True)]
            got, err = mpmath.fsum(v for v, _ in parts), mpmath.fsum(e for _, e in parts)
            if not mpmath.isfinite(got) or max(e for _, e in parts[1:-1]) > 0.05 * (1 + abs(got)):
                return None if large else False      # a pole on the way, or many turns that are hard to add up
            if large and not abs(again - mpmath.fsum(v for v, _ in parts[1:-1])) < 1e-8 * (1 + abs(got)):
                return None
        else:
            got, err = quadrature(g, x, *(sp.sympify(q).subs(point) for q in (lo, hi)))
        if not mpmath.isfinite(got) or err > 0.05 * (1 + abs(got)):
            return None
        return bool(abs(got - want) < 1e-6 * (1 + abs(got)) + 20 * err)
    for point in places(f.xreplace({x: t}), out, lo, hi):
        point.pop(t, None)
        point.pop(x, None)
        point = point or {sp.Dummy(): sp.Integer(0)}
        ok = within(3, lambda: look(point))
        if ok is False:
            return False
        told += ok is True
    return True if told else None


def pairs_of(a, b):
    return list(zip(a, b)) if is_mat(a) and is_mat(b) else [(sp.sympify(a), sp.sympify(b))] if not is_any(a) and not is_any(b) else []


def smooth_in(e, v):
    """|z| has no derivative as a function of a complex number z."""
    if any(q.has(v) for q in sp.sympify(e).atoms(*KINKED)):
        raise MathError(f"This has an absolute value or the like in it, so it has no derivative by the complex number ${tex(v)}$.")


def diff_(e, v):
    """The derivative, where the square of the indicator of x > 0 is the indicator, and δ(x) max(x, 0) is 0."""
    if type(v) is sp.Symbol and v.is_real is None:
        smooth_in(e, v)
    d = sp.diff(e, v)
    SLOPES.update(u for s in d.atoms(sp.sign) - e.atoms(sp.sign) for u in (s.args[0], -s.args[0]))
    if not d.has(sp.Heaviside, sp.DiracDelta):
        return d
    d = d.replace(lambda q: q.is_Pow and isinstance(q.base, sp.Heaviside) and q.exp.is_positive, lambda q: q.base)
    for spike in d.atoms(sp.DiracDelta):
        u, k = spike.args[0], sp.Dummy()
        a = sp.diff(u, v)
        if len(spike.args) > 1 or a.has(v) or a == 0:
            continue
        g = d.xreplace({spike: k})
        if sp.expand(sp.diff(g, k).subs(v, v - u / a)) == 0:
            d = g.xreplace({k: sp.Integer(0)})
    return d


TYPED = set()                                      # u for every sgn(u) that was typed, which is 0 at u = 0. The sign in the derivative of |u| has no value there.


def sgn(u):
    out = sp.sign(u)
    for s in out.atoms(sp.sign):
        TYPED.update((s.args[0], -s.args[0]))
    return out


def steps(e):
    """The signs in e that come from a derivative of |u|."""
    return {s for s in e.atoms(sp.sign) if s.args[0] not in TYPED or s.args[0] in SLOPES}


SLOPES = set()                                     # u for every |u| that a derivative was taken of


EASY = []                                           # not empty while a derivative is evaluated by a function that looks at both sides itself


def on_corner(e, put):
    """Replace names by values with put. The derivative of max(x, 0) at 0 is refused, unless it is multiplied by 0."""
    jumps = {}
    for q in e.atoms(sp.Heaviside, sp.DiracDelta) | (set() if EASY else steps(e)):
        v = put(q.args[0])
        if isinstance(v, sp.Basic) and v.is_number and not q.args[0].is_number and compare(v, 0) == 0:
            jumps[q] = sp.Dummy(real=True)
    out = put(e.xreplace(jumps))
    if jumps and out.free_symbols & set(jumps.values()):
        out = sp.expand(out)
        if out.free_symbols & set(jumps.values()):
            raise Finding("There is no derivative at this point, because of a corner: the slopes on its two sides differ.")
    return out


def slope(e, v):
    """The derivative of e. Where e has a separate value at one point, such as ∫ e^(tx) dx at t = 0, the derivative there is the limit of the other formula's."""
    at_one = {r for p in e.atoms(sp.Piecewise) for _, c in p.args for r in c.atoms(sp.Eq, sp.Ne) if r.has(v)}
    if not at_one:
        return diff_(e, v)
    points = {s for r in at_one for s in within(2, lambda: sp.solve(r.lhs - r.rhs, v), []) if s.is_real is not False}
    general = e.xreplace({r: sp.false if isinstance(r, sp.Eq) else sp.true for r in at_one})
    d, out = sp.diff(general, v), []
    for p in sorted(points, key=str):
        there, near_ = (within(4, lambda: sp.limit(q, v, p)) for q in (general, d))
        smooth_ = there is not None and near_ is not None and not near_.has(sp.oo, -sp.oo, sp.nan, sp.zoo, sp.Limit, sp.AccumBounds) and within(3, lambda: sp.simplify(there - e.subs(v, p).doit())) == 0
        out.append((near_ if smooth_ else sp.nan, sp.Eq(v, p)))
    return sp.Piecewise(*out, (d, True))


def holds(gap, ranges, kept=0, limits=()):
    """Is the whole number gap at least 0? A sum around this one is split where the answer changes with its letter. For names it is taken to be so, with a note.
    With kept = 1, the terms after the split are the ones that stay, and there is taken to be at least one."""
    gap = grow(gap)
    if implied(gap):
        return True
    if implied(-gap - 1):
        return False
    if not any(gap.has(k) for k, *_ in ranges):
        if gap.has(sp.Dummy):
            raise MathError("Whether a term is in this sum depends on the outer letter, and I cannot tell for which values. Use numbers as limits.")
        if len({q for q in limits if gap.has(q)}) > 1:
            raise MathError(f"This depends on whether {' or '.join(f'${tex(q)}$' for q in limits if gap.has(q))} is larger, and I do not know that. Use the same letter for both limits, or numbers.")
        gap = grow(gap - kept)
        more = sp.Add(*[t for t in sp.Add.make_args(gap) if not t.could_extract_minus_sign()])
        suppose(gap, f"${tex(more)}$ is taken to be at least ${tex(more - gap)}$.")
        return True
    low, high = least(gap, ranges), least(-gap - 1, ranges)
    if low is not None and implied(low):
        return True
    if high is not None and implied(high):
        return False
    n = max(i for i, (k, *_) in enumerate(ranges) if gap.has(k))
    k, a, b = ranges[n]
    c = gap.coeff(k)
    if c not in (1, -1) or (rest := grow(gap - c * k)).has(k):
        raise MathError("Whether a term is in this sum depends on the outer letter in a way that I cannot work out. Use numbers as limits.")
    cut = rest if c == -1 else -rest - 1            # the last k before the change
    below, above = grow(cut - a + 1), sp.oo if b == sp.oo else grow(b - cut)
    if implied(-below) or not holds(below, ranges[:n], int(c == -1), limits):
        return c == 1
    if above != sp.oo and (implied(-above) or not holds(above, ranges[:n], int(c == 1), limits)):
        return c == -1
    raise Cut(k, cut)


def in_range(i, lo, hi):
    """Is i one of lo, ..., hi?"""
    below, above = grow(i - lo), sp.oo if hi == sp.oo else grow(hi - i)
    if below.is_negative or above.is_negative:
        return False
    if below.is_nonnegative and above.is_nonnegative or below.is_nonnegative and above == sp.oo:
        return True
    if not any(q.has(k) for q in (below, above) if q != sp.oo for k, *_ in RANGES) and not (below.has(sp.Dummy) or above.has(sp.Dummy)):
        need = [q for q in (below, above) if q != sp.oo and not q.is_nonnegative and not implied(q)]
        if need:
            ASSUMED.extend(need)
            note(f"${tex(i)}$ is taken to be between ${tex(lo)}$ and ${tex(hi)}$.")
        return True
    ends = [s for q in dict.fromkeys([*(b for *_, b in RANGES), hi]) for s in [grow(q - q.as_coeff_Add()[0])] if s.is_Symbol and not any(s == k for k, *_ in RANGES)]
    return holds(below, RANGES, 0, ends) and (above == sp.oo or holds(above, RANGES, 0, ends))


def by_name(e, v):
    """The derivative by a name that may be an entry: x_1 is one of the x_i of a sum, and x_j may be x_1."""
    fams = {(s.base.label.name, len(s.indices)): s.base for s in [*items_of(e), *([v] if isinstance(v, sp.Indexed) else [])]}
    put = {}
    for (name, count), base in fams.items():
        for s in {x for x in e.free_symbols | {v} if isinstance(x, sp.Symbol) and not label(x) and not isinstance(x, (sp.Indexed, sp.Dummy))}:
            idx = item_index(s.name, name, count)
            if idx is not None:
                put[s] = base[tuple(map(sp.Integer, idx))]
            elif s == v and s.name.startswith(name + "_{"):
                raise MathError(f"I cannot tell whether ${tex(v)}$ is one of the ${tex(next(x for x in items_of(e) if x.base == base))}$ in this sum.")
    if isinstance(v, sp.Symbol) and (at_ := next((s for s in items_of(e) if any(i.has(v) for i in s.indices)), None)) is not None:
        raise MathError(f"${tex(v)}$ is a subscript in ${tex(at_)}$, so I cannot differentiate by it. If that is a label, use another letter or a word for it.")
    if isinstance(v, sp.Indexed) and any(n == v.base.label.name and c != len(v.indices) for n, c in fams):
        raise MathError(f"${v.base.label.name}$ has one subscript in one place and two in another.")
    if not put:
        d = slope(e, v)
        return clean(d) if d.has(sp.Sum, sp.Product) else d
    d = clean(slope(e.xreplace(put), put.get(v, v)))
    return sums_free(d.xreplace({b: a for a, b in put.items()}))


def entry_of(v, l):
    """Is the name v an entry of the vector or matrix l?"""
    return v.base.label.name == l.plain if isinstance(v, sp.Indexed) else isinstance(v, sp.Symbol) and item_index(v.name, l.plain, rank(l)) is not None


def mdiff(m, v):
    if any(entry_of(v, l) for l in letters(m)):
        raise MathError(f"I can differentiate a number by the entry ${tex(v)}$, but not a vector or matrix whose size is a letter.")
    out = m.map(lambda k: diff1(k, v))
    for k, w in m.list():
        d = dword(w, v)
        if d is not None:
            out = add(out, mul(k, d))
    return out


def taylor(f, x, name, a, order):
    """The Taylor polynomial of f around a, as a polynomial in x."""
    a, order = sp.sympify(a), sp.sympify(order)
    if not order.is_Integer or not 0 <= order <= 30:
        raise MathError("The highest power must be a whole number from 0 to 30.")
    out = []
    for k in range(int(order) + 1):
        c = deriv(f, (a, k, name)) if k else at_point(f, a, name)
        if sp.sympify(c).has(sp.nan, sp.zoo, sp.oo, -sp.oo):
            raise MathError(f"This function has no Taylor expansion at ${name}={tex(a)}$, because " + (f"its derivative of order {k}" if k else "the function") + " is not finite there.")
        out.append(c * (x - a)**k / sp.factorial(k))
    return sp.Add(*out)


def at_point(f, a, name):
    v = f(a)
    if sp.sympify(v).has(sp.nan, sp.zoo):
        u = sp.Dummy(name, real=True)
        w = within(3, lambda: sp.limit(f(u), u, a))         # sin(x)/x at 0
        return v if w is None or w.has(sp.Limit) else w
    return v


def gathered(e):
    """Sums with the same limits as one sum, where that is shorter, as in Σ (σ(w x_i) - y_i) x_i."""
    if not isinstance(e, sp.Basic) or not e.has(sp.Sum) or not e.has(sp.exp) or e.count_ops() > 1200:
        return e
    groups, rest = {}, []
    for t in sp.Add.make_args(e):
        s = [f for f in sp.Mul.make_args(t) if isinstance(f, sp.Sum)]
        if len(s) != 1 or len(s[0].limits) != 1 or s[0].function.has(sp.Sum) or (t / s[0]).has(sp.Sum):
            rest.append(t)
        else:
            groups.setdefault(s[0].limits, []).append((t / s[0], s[0].function))
    out = []
    for lims, ts in groups.items():
        c = sp.Mul(*[f for f in sp.Mul.make_args(ts[0][0]) if f.is_Symbol and all(k.has(f) for k, _ in ts)]) if len(ts) > 1 else ts[0][0]
        f = sp.Add(*[k / c * g for k, g in ts])
        names_ = {q: sp.Dummy(real=True) for q in f.atoms(sp.Indexed) | {lims[0][0]}}
        x, back = f.xreplace(names_), {d: q for q, d in names_.items()}
        best, now = None, sum(g.count_ops() + 2 for _, g in ts)
        for z in {q.args[0].as_coeff_Mul()[1] for q in x.atoms(sp.exp)}:
            for sign in (-1, 1):
                t = sp.Dummy(positive=True)
                q = x.xreplace({sp.exp(k * z): t**(k * sign) for k in range(-6, 7)})
                if not q.has(sp.exp) and q.is_rational_function(t):
                    y = within(1, lambda: sp.factor_terms(sp.apart(sp.together(q), t)))
                    y = y and y.subs(t, sp.exp(sign * z))
                    if y is not None and (best is None or y.count_ops() < best.count_ops()):
                        best = y
        if best is not None and best.count_ops() * 1.3 < now:
            out.append(c * sp.Sum(best.xreplace(back), *lims))
        else:
            out += [k * sp.Sum(g, *lims) for k, g in ts]
    return sp.Add(*rest, *out)


def deriv(f, *vs):
    """The derivative of the function f, taken first and then evaluated. Each v is (value, order, name), and also True for a derivative with respect to the square of that name."""
    if any(len(v) > 3 for v in vs):
        return deriv_square(f, vs)
    us = [sp.Symbol(name + "\u2009" * (i + 1), real=True) for i, (_, _, name) in enumerate(vs)]       # names nobody can type, so that at() finds them inside atoms too
    if any(not is_any(v[0]) and unreal(sp.sympify(v[0])) for v in vs) and kinked(f, len(vs)):
        raise MathError("I can take a derivative at complex numbers only of a formula without absolute values, and without roots or logarithms that depend on the branch.")
    d = diff(f(*us), *[(u, n) for u, (_, n, _) in zip(us, vs)])
    EASY.append(1)
    try:
        out = at(d, {u.name: v for u, (v, _, _) in zip(us, vs)})
    finally:
        EASY.pop()
    if len(us) == 1 and isinstance(out, sp.Basic) and not is_any(out) and out.has(sp.nan, sp.zoo) and sp.sympify(vs[0][0]).is_number:
        sides = two_sides(d, us[0], sp.sympify(vs[0][0]))       # (e^{tθ} - 1)/t at t = 0
        if sides and grow(sides[0] - sides[1]) != 0 and vanishes(sides[0] - sides[1]) is not True:
            raise Finding(f"There is no derivative here, because of a corner: the slope is ${tex(sides[0])}$ on the left and ${tex(sides[1])}$ on the right.")
        near_ = sides and sides[0]
        for k in range(vs[0][1]) if near_ is not None else ():        # f'' of sin(x|x|)/x has a limit at 0, although f' jumps there
            g = diff(f(us[0]), (us[0], k)) if k else sp.sympify(f(us[0]))
            two = two_sides(g, us[0], sp.sympify(vs[0][0]))
            if two is None:
                raise MathError("The formula divides by zero here, and I cannot tell whether it has a derivative.")
            if grow(two[0] - two[1]) != 0 and vanishes(two[0] - two[1]) is not True:
                raise Finding("There is no derivative here, because " + (f"the derivative of order {k} jumps." if k else "the value jumps."))
        if near_ is not None and not near_.has(sp.nan, sp.zoo, sp.oo, sp.Limit):
            note("The formula divides by zero here, so this is its limit.")
            return near_
    if len(us) == 1 and isinstance(out, sp.Basic) and not is_any(out) and sp.sympify(vs[0][0]).is_number:
        value = corner(d, us[0], sp.sympify(vs[0][0]), f(us[0]), vs[0][1])
        out = out if value is None else value
    else:
        smooth_at(d, {u.name: v for u, (v, _, _) in zip(us, vs)})
    return gathered(out)


def deriv_square(f, vs):
    """∂²L/∂μ∂σ², where L is a formula in σ: a derivative with respect to σ² is the one with respect to σ, divided by 2σ."""
    us = [sp.Symbol(name + "\u2009" * (i + 1), real=True, **({"positive": True} if square and sp.sympify(v).is_positive else {})) for i, (v, _, name, square) in enumerate((*v, False)[:4] for v in vs)]
    d = f(*us)
    for u, (_, n, _, square) in zip(us, [(*v, False)[:4] for v in vs]):
        for _ in range(n):
            d = diff(d, u)
            if square:
                d = mul(d, 1 / (2 * u))
    out = at(d, {u.name: v[0] for u, v in zip(us, vs)})
    smooth_at(d, {u.name: v[0] for u, v in zip(us, vs)})
    if isinstance(out, sp.Basic) and not is_any(out) and out.has(sp.nan, sp.zoo):
        raise Finding("This derivative does not exist here.")
    return gathered(out)


def turning(e):
    """The numbers in e whose sign decides which formula holds: x for |x| and its derivative."""
    if isinstance(e, Mat):
        return set().union(set(), *[turning(k).union(*[turning(l) for l in w]) for k, w in e.list()])
    if isinstance(e, Letter):
        return set().union(set(), *[turning(q) for q in e.node[1:]]) if e.node else set()
    if is_mat(e):
        return set().union(set(), *map(turning, e))
    if not isinstance(e, sp.Basic):
        return set()
    out = {s.args[0] for s in e.atoms(sp.sign, sp.Heaviside)} | {r.lhs - r.rhs for q in e.atoms(sp.Piecewise) for _, c in q.args for r in getattr(c, "atoms", lambda *_: [])(sp.core.relational.Relational)}
    return out.union(*[turning(l) for a in e.free_symbols if isinstance(a, Atom) for l in a.word])


def smooth_at(d, new):
    """Refuse a derivative d at a point where its formula changes, as for |x| at 0, unless both formulas give the same there."""
    def entry_now(s):
        x = product(s.word, new, s.word[0].r)
        if isinstance(x, Mat) and all(len(w) == 1 and w[0].name == r"\mathbf{1}" for w in x.terms):
            return sp.Add(*x.terms.values())
        return s

    for q in turning(d):
        v = refill(q.xreplace({s: entry_now(s) for s in slots(q)}), new)
        if not (isinstance(v, sp.Basic) and v.is_number and compare(v, 0) == 0) or q.is_number:
            continue
        if isinstance(d, sp.Basic) or is_mat(d):
            put = lambda s: {sp.sign(q): sp.Integer(s), sp.Heaviside(q): sp.Integer((1 + s) // 2), sp.sign(-q): sp.Integer(-s), sp.Heaviside(-q): sp.Integer((1 - s) // 2)}
            a, b = (refill(d.xreplace(put(s)), new) for s in (1, -1))
            if not (add(a, b, -1) != 0 if not is_any(a) else any(x != 0 for x in add(a, b, -1))):
                continue
        raise Finding("There is no derivative at this point, because of a corner: the slopes on its two sides differ.")


def slope_at(d, *pairs):
    """A derivative, evaluated at a point."""
    EASY.append(1)
    try:
        out = subs(d, *pairs)
    finally:
        EASY.pop()
    new = {}
    if len(pairs) == 1 and isinstance(d, sp.Basic) and not is_any(d) and getattr(pairs[0].sides[0], "is_Symbol", False) and sp.sympify(pairs[0].sides[1]).is_number:
        corner(d, pairs[0].sides[0], sp.sympify(pairs[0].sides[1]))
    for a, b in (p.sides for p in pairs):
        new.update({x.name: y for x, y in zip(a, b)} if is_mat(a) else {letter_of(a).name if letter_of(a) else a.name: b})
    smooth_at(d, new)
    return out


def two_sides(g, x, p):
    """The one-sided limits of g at p: exact when SymPy finds them, otherwise from decimals. None when there are none."""
    out = [within(3, lambda: one_limit(g, x, p, side)) for side in "-+"]
    if all(v is not None and not v.has(sp.Limit, sp.nan) for v in out):
        return out
    out = []
    for side in (-1, 1):                            # the values at p ± h and p ± h/2 give the limit up to h²
        a, b = (digits60(g.subs(x, p + side * sp.Rational(1, 10**12 * k))) for k in (1, 2))
        if a is None or b is None or abs(a - b) > 1e-6 * (1 + abs(a)):
            return None
        out.append(sp.nsimplify(sp.Float(str(2 * b - a), 25), rational=True, tolerance=1e-15))
    return out


def corner(d, x, p, f=None, n=1):
    """Refuse the derivative of |x| at 0 and similar ones, where the slopes on the two sides differ. d: the derivative of f of order n. When the slopes agree, the result is their value."""
    if not isinstance(d, sp.Basic) or is_any(d) or not p.is_real:
        return
    turns = [q for s in d.atoms(sp.sign, sp.Heaviside) | (f.atoms(sp.sign, sp.Heaviside) if isinstance(f, sp.Basic) else set()) for q in [s.args[0]]] + [r.lhs - r.rhs for q in d.atoms(sp.Piecewise) for _, c in q.args for r in getattr(c, "atoms", lambda *_: [])(sp.core.relational.Relational)]
    if not any(q.has(x) and (v := q.subs(x, p)).is_number and compare(v, 0) == 0 for q in turns):
        return
    sides = two_sides(d, x, p)
    if sides is None:
        raise MathError("The formula changes at this point, and I cannot tell whether it has a derivative there.")
    left, right = sides
    if grow(left - right) != 0 and vanishes(left - right) is not True:
        raise Finding(f"There is no derivative here, because of a corner: the slope is ${tex(left)}$ on the left and ${tex(right)}$ on the right.")
    elif f is None:
        if left.is_finite and compare(left, d.subs(x, p)) != 0:
            raise MathError(f"The formula changes at this point. Define a function first, as in $f({tex(x)}):=\\ldots$, and then ask for $f'({tex(p)})$.")
    else:
        for k in range(n):                          # g' of g = ||x| - x²| jumps at 0, although g'' is the same on both sides
            g = diff(f, (x, k)) if k else sp.sympify(f)
            sides = two_sides(g, x, p)
            if sides is None:
                raise MathError("The formula changes at this point, and I cannot tell whether it has a derivative there.")
            a, b = sides
            if k == 0 and (now := sp.sympify(f).subs(x, p)).is_finite and a.is_finite and vanishes(now - a) is not True and compare(now, a) != 0:
                raise Finding("There is no derivative here: the value jumps.")
            if grow(a - b) != 0 and vanishes(a - b) is not True:
                raise Finding("There is no derivative here: " + (f"the slope is ${tex(a)}$ on the left and ${tex(b)}$ on the right." if k == 1 else "the value jumps." if k == 0 else f"the derivative of order {k} jumps."))
        return left if left.is_finite else None
    return None


def letter_of(w):
    """The single letter that a declared vector of unspecified size consists of."""
    if isinstance(w, Mat) and len(w.terms) == 1:
        (word, k), = w.terms.items()
        if k == 1 and len(word) == 1 and not (word[0].node or word[0].inv or word[0].t):
            return word[0]
    return None


def grad(f, w):
    f, w = tidy(f), tidy(w)
    if is_any(f):
        raise MathError("The gradient needs a number to differentiate, and this is " + ("a vector." if 1 in getattr(f, "shape", ()) else "a matrix."))
    f = sp.sympify(f)
    if isinstance(w, Mat):
        l = letter_of(w)
        if l is None:
            if isinstance(w, Mat) and any(is_rand(q) for word in w.terms for q in word):
                raise MathError(f"${tex(w)}$ is random from the line with $\\sim$ on, so there is no gradient with respect to it. Take the gradient above that line.")
            raise MathError("I can take a gradient only with respect to a declared vector or matrix.")
        if l.sym:
            raise MathError("A gradient with respect to a symmetric matrix has two conventions, so it is not supported.")
        if any(veil(q) and q.plain.startswith("@") and l.name.startswith(q.plain[1:] + "_") for q in letters(f)):
            raise MathError(f"The sum over all ${next(q for q in letters(f) if veil(q) and l.name.startswith(q.plain[1:] + '_')).plain[1:]}_i$ contains ${l.name}$ too, and I cannot take the gradient with respect to one of them. Give the limit a value, such as $n:=3$.")
        if any(entry_of(s, l) for s in items_of(f) | {x for x in f.free_symbols if isinstance(x, sp.Symbol) and not label(x) and not isinstance(x, Atom)}):
            raise MathError(f"This is written with the entries ${l.plain}_i$. Write it with vectors, such as ${l.name}^{{\\top}}{l.name}$, or give the size as a number.")
        out = zero(*w.shape)
        for a in f.free_symbols:
            if isinstance(a, Atom):
                g = atom_grad(a, l)
                if g is not None:
                    out = add(out, mul(sp.diff(f, a), g))
        return gather(out)
    if not is_any(w):
        return diff(f, w)
    if not all(x.is_Symbol for x in w):
        raise MathError("That vector has values here, so I cannot differentiate with respect to it.")
    if len(set(w)) < len(w):
        raise MathError("A gradient with respect to a symmetric matrix has two conventions, so it is not supported.")
    return w.applyfunc(lambda x: diff1(f, x))


def atom_grad(a, l):
    """Gradient of aᵀXb, tr(AXB), or det(X) with respect to the letter X."""
    if a.kind == "E":
        if l.name in names(a.word[0]):
            raise MathError("Gradients inside an expected value are not supported yet.")
        return None
    if a.kind == "inner" and entrywise(a.word[-1]) and l.name in names(a.word[-1]):
        return pull(Mat(a.word[-1].r, 1, {(ones(a.word[-1].r),): sp.Integer(1)}), a.word[1:], l)
    if any(l.name in names(x) and x.node for x in a.word):
        raise MathError(f"${l.name}$ is inside an inverse or an entry-by-entry operation, and I cannot differentiate that with a named size. Use a number for the size.")
    hits = [i for i, x in enumerate(a.word) if x.name == l.name]
    if not hits:
        return None
    if a.kind == "det":
        return mul(a, T(inverse(Mat(l.r, l.c, {(l,): sp.Integer(1)}))))
    out = zero(l.r, l.c)
    for i in hits:
        x, left, right = a.word[i], a.word[:i], a.word[i + 1:]
        sign = 1
        if x.inv:                                   # d(X⁻¹) = -X⁻¹ dX X⁻¹
            left, right, sign = left + (x,), (x,) + right, -1
        ends = right + left if a.kind == "tr" else None
        if a.kind == "tr":
            g = turn(ends) if not x.t else ends
        elif x.t:                                   # L Xᵀ R -> R L
            g = right + left
        else:                                       # L X R -> Lᵀ Rᵀ
            g = turn(left) + turn(right)
        out = add(out, build(l.r, l.c, [(sp.Integer(sign), g)]))
    return out


def fresh(w, bold, plain):
    """A copy of w whose entries are names that nobody can type."""
    if is_mat(w):
        return Matrix(w.rows, w.cols, lambda i, j: sp.Symbol(f"{plain}_{{{i + 1}{',' + str(j + 1) if w.cols > 1 else ''}}}\u2009", real=True))
    return Mat(w.r, w.c, {(Letter(bold + "'", plain + "\u2009", w.r, w.c, False, False, False, None),): sp.Integer(1)})


def grad_at(f, w, bold, plain, g=None):
    """The gradient of the function f, taken first and then evaluated at w."""
    g, w = g or grad, tidy(w)
    if not is_any(w):
        return deriv(f, (w, 1, plain))
    if isinstance(w, Flex):
        raise MathError("Give this matrix a size first.")
    if isinstance(w, Mat) and letter_of(w) and letter_of(w).sym or is_mat(w) and w.rows == w.cols > 1 and w == w.T and all(x.is_Symbol for x in w):
        raise MathError("A gradient with respect to a symmetric matrix has two conventions, so it is not supported.")
    u = fresh(w, bold, plain)
    d = g(f(u), u)
    new = {x.name: y for x, y in zip(u, w)} if is_mat(w) else entries(bold + "'", plain + "\u2009", w)
    smooth_at(d, new)
    return at(d, new)


def hess(f, w):
    d, w = grad(f, w), tidy(w)
    if not is_any(d):
        return diff(d, w)
    if w.shape[1] != 1:
        raise MathError("Second derivatives are supported for vectors only.")
    if is_mat(d):
        return Matrix(w.rows, w.rows, lambda i, j: diff1(d[i, 0], w[j, 0]))
    return gather(jacobian(d, letter_of(w)))


# ---------------------------------------------------------------- random variables
class Random(sp.Symbol):
    """A random variable. law is (name, parameters...), and iid says whether X_1, X_2, ... are independent draws."""
    compare = order
    __slots__ = ("law", "iid")

    def __new__(cls, name, law, iid=""):
        known = {"exponential": {"positive": True}, "gamma": {"positive": True}, "beta": {"positive": True}, "poisson": {"integer": True, "nonnegative": True}, "binomial": {"integer": True, "nonnegative": True},
                 "bernoulli": {"integer": True, "nonnegative": True}, "uniform": {"positive": True} if law[0] == "uniform" and law[1].is_nonnegative else {}}.get(law[0], {})
        s = sp.Symbol.__xnew__(cls, name, **{"real": True, **known})
        s.law, s.iid = law, iid
        return s

    def _hashable_content(self):
        return sp.Symbol._hashable_content(self) + (self.law, self.iid)


class Cond(Random):
    """E[g | Y], where the joint distribution is not known. It is a random variable, a function of Y, and its law is ("cond", g, Y, ...)."""
    __slots__ = ("apart",)

    def __new__(cls, g, on, apart):
        on = sorted(on, key=lambda y: y.name)
        s = sp.Symbol.__xnew__(cls, rf"\operatorname{{E}}\left[{tex(g)}\mid {', '.join(map(tex, on))}\right]", **{"real": True, **({"nonnegative": True} if g.is_nonnegative else {})})
        s.law, s.iid, s.apart = ("cond", g, *on), "", apart
        return s


class Sample(Family):
    """The X of an independent sample X_1, X_2, ..."""
    compare = order
    __slots__ = ("law",)

    def __new__(cls, name, law):
        s = sp.Symbol.__xnew__(cls, name, real=True)
        s.law = law
        return s

    def _hashable_content(self):
        return sp.Symbol._hashable_content(self) + (self.law,)


LAWS = {"normal": (2, "with mean {0} and variance {1}"), "bernoulli": (1, "with success probability {0}"), "binomial": (2, "with {0} trials and success probability {1}"),
        "poisson": (1, "with mean {0}"), "exponential": (1, "with rate {0}, so the mean is $1/${0}"), "uniform": (2, "on the interval from {0} to {1}"),
        "gamma": (2, "with shape {0} and rate {1}"), "beta": (2, "with parameters {0} and {1}"), "moments": (2, "with mean {0} and variance {1}"), "unknown": (0, "")}


LIMITS = {"normal": lambda p: [(p[1], "the variance")], "bernoulli": lambda p: [(p[-1], "a probability"), (1 - p[-1], "")], "poisson": lambda p: [(p[0], "the mean")],
          "exponential": lambda p: [(p[0], "the rate")], "uniform": lambda p: [(p[1] - p[0], "the length of the interval")], "gamma": lambda p: [(p[0], "the first parameter"), (p[1], "the second parameter")]}
LIMITS.update(moments=LIMITS["normal"], binomial=LIMITS["bernoulli"], beta=LIMITS["gamma"])


def within_limits(kind, ps):
    """Refuse X | Y ~ N(0, Y) when Y can be negative, and say what is assumed when that depends on other names."""
    word, counts = "", {"bernoulli", "binomial", "poisson"}
    if kind == "binomial" and (odd := [x for x in randoms(ps[0]) if not isinstance(x, Cond) and lawof(x)[0] not in counts]):
        raise MathError(f"The number of trials has to be a whole number, and ${tex(odd[0])}$ can take other values.")
    if kind in ("exponential", "gamma", "beta", "uniform"):
        for q, what in LIMITS[kind](ps):
            xs = randoms(q)
            if xs and all(not isinstance(x, (Cond, sp.Indexed)) and lawof(x)[0] in counts for x in xs) and (v := q.xreplace({x: sp.Integer(0) for x in xs})).is_number and side_of(v) == 0:
                raise MathError(f"This uses ${tex(q)}$ as {what or 'a parameter'}, which has to be positive. But it can be 0.")
    for q, what in LIMITS.get(kind, lambda p: [])(ps):
        word, vs = what or word, sorted(randoms(q), key=str)
        if not vs or any(isinstance(x, (Cond, sp.Indexed)) for x in vs):
            continue
        rng, low = random.Random(5), None
        others = sorted((q.free_symbols | set().union(*[sp.sympify(p).free_symbols for x in vs for p in x.law[1:] if x.law[0] != "unknown"])) - set(vs), key=str)
        if any(isinstance(s, (Atom, Family)) for s in others):
            continue
        for t in range(24):
            named, point = {}, {}
            for i, s in enumerate(others + vs):
                named[s.name] = point[s] = draw(s, t, i, rng, named)
            if None not in point.values() and (v := q.xreplace(point)).is_number and side_of(v) == -1:
                low = point
                break
        if low is None:
            continue
        if others:
            note(f"${tex(q)}$ is taken to be positive.")
            continue
        raise MathError(f"This uses ${tex(ps[-1] if kind in ('bernoulli', 'binomial') else q)}$ as {word}, which " + ("has to lie between 0 and 1" if word == "a probability" else "cannot be negative") + f". But it can be ${tex((1 - q if not what else q).xreplace(low))}$ here.")


def possible(x, v):
    """Refuse a condition such as X = 1/2 for a variable that is 0 or 1."""
    kind, *ps = x.law
    if not v.is_number or not v.is_real or kind in ("normal", "moments", "unknown", "cond"):
        return
    whole, top = kind in ("bernoulli", "binomial", "poisson"), {"bernoulli": sp.Integer(1), "beta": sp.Integer(1), "binomial": ps[0], "uniform": ps[-1]}.get(kind, sp.oo)
    low = ps[0] if kind == "uniform" else sp.Integer(0)
    if whole and not v.is_integer or low.is_number and v < low or top.is_number and v > top:
        raise MathError(f"${tex(x)}$ cannot be ${tex(v)}$.")


def law(kind, *ps, given=()):
    """A distribution. Its parameters may contain the random variables in given: X | Y ~ N(Y, 1)."""
    ps = tuple(sp.sympify(scalar(p, "A parameter")) for p in ps)
    if any(isinstance(x, sp.Indexed) for x in given):
        raise MathError("Give the condition a name without a letter as its subscript.")
    for x in set().union(set(), *[roots(randoms(p)) for p in ps]) - set(given):
        raise MathError(f"${tex(x)}$ is random. If this is the distribution for a given value of ${tex(x)}$, write $\\mid {tex(x)}$ before the $\\sim$.")
    bad = {"normal": lambda: ps[1].is_negative, "moments": lambda: ps[1].is_negative, "bernoulli": lambda: ps[0].is_negative or (ps[0] - 1).is_positive, "binomial": lambda: ps[0].is_negative or ps[0].is_integer is False or ps[1].is_negative or (ps[1] - 1).is_positive,
           "poisson": lambda: ps[0].is_negative, "exponential": lambda: ps[0].is_nonpositive, "uniform": lambda: (ps[1] - ps[0]).is_nonpositive, "gamma": lambda: ps[0].is_nonpositive or ps[1].is_nonpositive, "beta": lambda: ps[0].is_nonpositive or ps[1].is_nonpositive}
    if kind in bad and bad[kind]():
        raise MathError("Here $\\pi$ is the number 3.14159…, which is outside the range this distribution allows. Use another name, such as $p$." if any(p.has(sp.pi) for p in ps) else "These parameters are outside the range this distribution allows.")
    within_limits(kind, ps)
    return (kind,) + ps


IDX = Bound("i", integer=True, positive=True)       # the i in y_i ~ N(βx_i, σ²)


def varies(law_):
    return any(isinstance(q, sp.Basic) and IDX in q.free_symbols for q in law_[1:])


def draw_law(law_, i):
    """The distribution of draw i."""
    return (law_[0],) + tuple(sums_free(q.xreplace({IDX: i})) for q in law_[1:]) if varies(law_) else law_


def is_random(x):
    return isinstance(x, Random) or isinstance(x, sp.Indexed) and isinstance(x.base.label, Sample)


def randoms(e):
    return {x for x in e.atoms(Random, sp.Indexed) if is_random(x)}


def lawof(x):
    return x.law if isinstance(x, Random) else draw_law(x.base.label.law, x.indices[0])


def independent(x, y, apart):
    """Are two random variables independent? None when it depends on an index."""
    nx, ny = owner(x), owner(y)
    fx, fy = (x.iid if isinstance(x, Random) else x.base.label.name for x in (x, y))
    if fx and fx == fy:
        i, j = (sp.sympify(int(x.name[len(x.iid) + 2:-1])) if isinstance(x, Random) else x.indices[0] for x in (x, y))
        z = grow(i - j).is_zero
        return None if z is None else not z
    return any(nx in g and ny in g for g in apart)


# ---- random vectors
def rvector(bold, plain, like, mean, cov):
    """A random vector whose size is a letter. Only its mean and its covariance matrix are used."""
    if not isinstance(like, Mat) or like.c != 1:
        raise MathError(f"Random vectors need a letter as their size, as in ${bold}\\in\\mathbb{{R}}^n$.")
    n = like.r
    mean, cov = tidy(mean), tidy(cov)
    mean = eye(mean.k, n, 1) if isinstance(mean, Flex) and mean.k == 0 else mean
    if not is_any(mean) or isinstance(mean, Flex) or mean.shape != (n, 1):
        raise MathError(f"The mean of ${bold}$ must be a vector of size {dims(n, 1)}, not {size(mean)}.")
    if not is_any(cov):
        raise MathError(f"The covariance of ${bold}$ must be a matrix. For equal variances, write $\\sigma^2\\mathbf{{I}}$.")
    cov = eye(cov.k, n, n) if isinstance(cov, Flex) else cov
    if cov.shape != (n, n):
        raise MathError(f"The covariance matrix of ${bold}$ must have size {dims(n, n)}, not {size(cov)}.")
    if T(cov) != cov:
        raise MathError("A covariance matrix is symmetric. Declare it with 𝕊, as in $\\boldsymbol{\\Sigma}\\in\\mathbb{S}^n$.")
    if any(rletters(x) for x in (mean, cov)):
        raise MathError("The mean and the covariance cannot be random here.")
    return Mat(n, sp.Integer(1), {(Letter(bold, plain, n, sp.Integer(1), False, False, False, ("rand", mean, cov)),): sp.Integer(1)})


def is_rand(l):
    return bool(l.node) and l.node[0] == "rand"


def rletters(x):
    """The random vectors in x, also those inside inverses and entry-by-entry products."""
    if isinstance(x, Letter):
        return {x._replace(t=False)} if is_rand(x) else set().union(set(), *[rletters(y) for y in (x.node or ())[1:]])
    if isinstance(x, Mat):
        return set().union(set(), *[rletters(k).union(*[rletters(l) for l in w]) for k, w in x.list()])
    if isinstance(x, sp.Basic):
        return set().union(set(), *[rletters(l) for s in x.free_symbols if isinstance(s, Atom) and s.kind != "E" for l in s.word])
    return set()


def owner(x):
    """The name by which independence is declared."""
    return x.name if isinstance(x, Letter) else x.iid + "_i" if isinstance(x, Random) and x.iid else x.name if isinstance(x, Random) else x.base.label.name + "_i"


def together(xs, apart):
    """Are these variables independent as a group, and not only in pairs?"""
    ns = {owner(x) for x in xs}
    return len(ns) < 2 or any(ns <= g for g in apart)


def chain(*ms):
    """The product of the parts that are there."""
    out = None
    for m in ms:
        if m is not None:
            out = m if out is None else mul(out, m)
    return out


def piece(w):
    return build(shape(w[0])[0], shape(w[-1])[1], [(sp.Integer(1), w)]) if w else None


def moment_of_words(words, outer, apart):
    """E of a product of numbers such as aᵀx, given as words, and at most one vector or matrix word."""
    every = [(i, j, l) for i, w in enumerate(words + ([outer] if outer is not None else [])) for j, l in enumerate(w)]
    for _, _, l in every:
        if l.node and not is_rand(l) and (rletters(l) or any(map(is_random, symbols(l)))):
            raise MathError("I cannot find the expected value of an inverse or an entry-by-entry operation that contains a random vector.")
    hits = [(i, j, l) for i, j, l in every if is_rand(l)]
    if not hits:
        out = sp.Mul(*[piece(w) for w in words])
        return out if outer is None else mul(out, piece(outer))
    seen = {l._replace(t=False) for _, _, l in hits}
    x = min(seen, key=lambda l: l.name)
    if len(seen) > 1 and not together(seen, apart):
        names_ = " and ".join(f"${l.name}$" for l in sorted(seen, key=lambda l: l.name))
        raise MathError(f"I do not know how {names_} depend on each other. If they are independent, say so on one line with ⊥.")
    mine = [(i, j, l) for i, j, l in hits if l._replace(t=False) == x]
    if len(mine) > 2:
        raise MathError("I know the mean and the covariance of a random vector, but not its third and higher moments.")
    mean, cov = x.node[1:]
    allw = words + ([outer] if outer is not None else [])
    last = len(words)
    rest = [w for i, w in enumerate(words) if i not in {i for i, _, _ in mine}]
    keep = outer if outer is not None and last not in {i for i, _, _ in mine} else None
    if len(mine) == 1:
        (i, j, l), = mine
        w = allw[i]
        new = chain(piece(w[:j]), T(mean) if l.t else mean, piece(w[j + 1:]))
    else:
        (i, j, l), (p, q, m) = mine
        second = add(cov, mul(mean, T(mean)))
        w, v = allw[i], allw[p]
        if i == p:
            if l.t and not m.t:                     # xᵀ Q x
                new = trace(chain(piece(w[1:q]), second))
            else:                                   # P x xᵀ R
                new = chain(piece(w[:j]), second, piece(w[q + 1:]))
        else:                                       # (aᵀ x) times something with x in it
            w = turn(w) if l.t else w
            left = piece(w[:-1])                    # aᵀ
            if p != last or outer is None:
                v = turn(v) if m.t else v
                new = chain(left, second, T(piece(v[:-1])))
            elif not m.t:
                new = chain(piece(v[:q]), second, T(left), piece(v[q + 1:]))
            else:
                new = chain(piece(v[:q]), left, second, piece(v[q + 1:]))
    k = sp.Mul(*[piece(w) for w in rest])
    out = mul(k, new)
    if keep is not None:
        out = mul(out, piece(keep))
    return expect(out, apart)


def unfolded(w):
    """A word with diag(s) ε in place of s ⊙ ε, where ε is random, so that ε stands alone. In a number, aᵀ(ε ⊙ ε) becomes εᵀ diag(a) ε."""
    out = []
    for i, l in enumerate(w):
        if not (l.node and l.node[0] == "each" and l.c == 1 and rletters(l)):
            out.append(l)
            continue
        g, xs = [], []
        for f in sp.Mul.make_args(l.node[1]):
            b, n = f.as_base_exp()
            if isinstance(b, Slot) and any(rletters(q) for q in b.word) and n.is_Integer and 0 < n < 3:
                xs += [b.word] * int(n)
            else:
                g.append(f)
        g = sp.Mul(*g)
        if any(shape(s.word[-1])[1] != 1 for s in slots(l.node[1])) or any(rletters(q) for s in slots(g) for q in s.word) or randoms(g):
            return w
        d = lambda e: () if e == 1 else (by_letter(e, l.r, l.r, "diag"),)
        if len(xs) == 1:
            out += turn(d(g) + xs[0]) if l.t else d(g) + xs[0]
            continue
        rest = turn(w[1:]) if l.t and i == 0 else w[:-1] if not l.t and i == len(w) - 1 else ()
        if len(xs) != 2 or not rest or shape(rest[0])[0] != 1 or any(rletters(q) for q in rest):
            return w
        try:
            return turn(xs[0]) + d(g * cell(turn(rest))) + xs[1]
        except MathError:
            return w
    return tuple(out)


def split_words(r, apart):
    """A product of random factors as (its random numbers, its words with random vectors)."""
    plain, words = [], []
    for f in sp.Mul.make_args(r):
        if not rletters(f):
            plain.append(f)
            continue
        b, n = f.as_base_exp()
        if not (isinstance(b, Atom) and b.kind == "inner" and n.is_Integer and n > 0):
            raise MathError("For random vectors I can find expected values of sums and products only, up to the second power.")
        words += [unfolded(b.word)] * int(n)
    p = sp.Mul(*plain)
    if p != 1:
        xs = randoms(p) | set().union(*[rletters(piece(w)) for w in words])
        for x in randoms(p):
            for w in words:
                for l in w:
                    if is_rand(l) and not together({x, l}, apart):
                        raise MathError(f"I do not know how ${tex(x)}$ and ${l.name}$ depend on each other. If they are independent, say so with ⊥.")
        if not together(xs, apart):
            raise MathError("These are declared independent in pairs only, which does not settle this product. Write all of them on one line with ⊥.")
    return p, words


def expect_mat(m, apart):
    out = zero(m.r, m.c)
    for k, w in [(k, unfolded(w)) for k, w in m.list()]:
        for c, r in spread(k):
            p, words = split_words(r, apart)
            if p != 1 and any(is_rand(l) for l in w) and not together(randoms(p) | {l for l in w if is_rand(l)}, apart):
                raise MathError("I do not know how these depend on each other. If they are independent, say so on one line with ⊥.")
            got = moment_of_words(words, w, apart) if w else eye(moment_of_words(words, None, apart) if words else sp.Integer(1), m.r, m.c)
            out = add(out, mul(c * joint(p, apart), got))
    return out


def spread(e):
    """e as a list of (coefficient, random part)."""
    for a in sp.sympify(e).free_symbols:
        if isinstance(a, Atom) and a.kind != "E":
            for x in set().union(*[symbols(l) for l in a.word]):
                if is_random(x):
                    raise MathError(f"${tex(x)}$ is inside a matrix operation with a named size, and I cannot find an expected value there. Give the size a number.")
    e = grow(clean(sp.expand_log(grow(sp.sympify(e)), force=False)))
    out = []
    for t in sp.Add.make_args(e):
        fs = sp.Mul.make_args(t)
        out.append((sp.Mul(*[f for f in fs if not (randoms(f) or rletters(f))]), sp.Mul(*[f for f in fs if randoms(f) or rletters(f)])))
    return out


def outside(given):
    """The arguments of a function around E[...] must not be random, because the E inside would average over them too."""
    for g in given:
        g = tidy(g)
        for x in rletters(g) | {x for q in (g if is_mat(g) else [g]) if isinstance(q, sp.Basic) for x in randoms(q)}:
            raise MathError(f"This function takes an expected value inside, and its argument ${x.name if isinstance(x, Letter) else tex(x)}$ is random. That would be a conditional expected value, which is not supported yet.")


# ---- conditional expected values
def roots(xs):
    """The variables that these are made of: E[X | Y] is a function of Y."""
    return set().union(set(), *[roots(x.law[2:]) if isinstance(x, Cond) else {x} for x in xs])


def parents(x):
    """The variables that the distribution of x is conditional on."""
    l = lawof(x)
    return set() if l[0] == "cond" else set().union(set(), *[randoms(q) for q in l[1:]])


def ancestry(xs):
    """These variables and everything that their distributions are conditional on."""
    xs = set(xs)
    more = set().union(xs, *[parents(x) for x in xs])
    return xs if more == xs else ancestry(more)


def settled(vs, on, apart):
    """Is the joint distribution of vs given on known?"""
    if any(isinstance(x, Cond) for x in vs):
        return False
    if any(parents(x) for x in vs):
        return all(parents(x) == set(on) for x in vs) and together(vs, apart)
    return together({*vs, *on}, apart)


def hold(es, on):
    """The expressions es with the variables in on, and functions of them, taken as known numbers. Also returns how to undo that."""
    fixed = {*on, *[c for e in es for c in randoms(e) if isinstance(c, Cond) and roots([c]) <= set(on)]}
    put = {x: sp.Dummy(x.name, **{k: v for k, v in x.assumptions0.items() if v is not None}) for x in fixed}
    return [pinned(fill(e, {x.name: d for x, d in put.items()}), put) for e in es], {d: x for x, d in put.items()}


def pinned(e, put):
    """X_i in e when X_1 is known: X_i is X_1 for i = 1, and independent of it for every other i."""
    draws = [(x, d) for x, d in put.items() if isinstance(x, Random) and x.iid and not isinstance(x, Cond)]
    if not draws:
        return e
    if isinstance(e, (sp.Sum, sp.Product)):
        return e.func(pinned(e.function, put), *e.limits)
    if e.is_Add or e.has(sp.Sum, sp.Product) and e.args:
        return e.func(*[pinned(a, put) for a in e.args])
    for s in sorted((q for q in e.atoms(sp.Indexed) if is_random(q)), key=str):
        for x, d in draws:
            if s.base.label.name == x.iid:
                same = sp.KroneckerDelta(s.indices[0], sp.Integer(int(x.name[len(x.iid) + 2:-1])))
                e = e + same * (e.xreplace({s: d}) - e)
    return e


def release(e, back):
    """Undo hold. None when a held name is inside an expected value that could not be found."""
    if any(isinstance(a, (Atom, Random, Sample)) and any(isinstance(q, sp.Basic) and symbols(q) & set(back) for q in (a.word[:1] if isinstance(a, Atom) else a.law[1:])) for a in e.free_symbols):
        return None
    return e.xreplace(back)


def backward(y, x, v=None):
    """y with its distribution given x, or given x = v, when x | y and y are declared: Bayes' theorem. None when that is not a distribution known here."""
    if any(isinstance(q, Cond) or not isinstance(q, Random) for q in (x, y)) or parents(x) != {y} or parents(y):
        return None
    (kind, *ps), (prior, *qs), at = x.law, y.law, x if v is None else v
    new = None
    if prior == "normal" and kind == "normal" and not ps[1].has(y):
        slope = grow(sp.diff(ps[0], y))
        if not slope.has(y):
            shift, total_ = grow(ps[0] - slope * y), ps[1] + slope**2 * qs[1]
            if total_.is_zero:
                return None
            new = ("normal", shorter((qs[0] * ps[1] + slope * qs[1] * (at - shift)) / total_), shorter(ps[1] * qs[1] / total_))
    elif (prior == "beta" or prior == "uniform" and qs == [0, 1]) and kind in ("bernoulli", "binomial") and ps[-1] == y:
        a, b = qs if prior == "beta" else (sp.Integer(1), sp.Integer(1))
        new = ("beta", a + at, b + (ps[0] if kind == "binomial" else 1) - at)
    elif prior in ("gamma", "exponential") and kind in ("poisson", "exponential", "gamma") and not (c := sp.cancel(ps[-1] / y)).has(y) and not (kind == "gamma" and ps[0].has(y)):
        a, b = qs if prior == "gamma" else (sp.Integer(1), qs[0])
        new = ("gamma", a + at, b + c) if kind == "poisson" else ("gamma", a + (ps[0] if kind == "gamma" else 1), b + c * at)
    elif prior == "bernoulli" and v is not None:
        at0, at1 = ([sp.sympify(p).xreplace({y: sp.Integer(k)}) for p in ps] for k in (0, 1))
        if kind == "normal":                        # the ratio of the two densities at v
            ratio = sp.sqrt(at1[1] / at0[1]) * sp.exp(shorter(sp.expand((v - at1[0])**2 / (2 * at1[1]) - (v - at0[0])**2 / (2 * at0[1]))))
            new = ("bernoulli", qs[0] / (qs[0] + (1 - qs[0]) * ratio))
        elif kind in ("bernoulli", "binomial", "poisson"):
            f0, f1 = (measure(Random(x.name, (kind, *q), x.iid), v, v, [True, True], frozenset()) for q in (at0, at1))
            if (f0 + f1).is_zero:
                return None
            new = ("bernoulli", sp.cancel(qs[0] * f1 / (qs[0] * f1 + (1 - qs[0]) * f0)))
    return new and Random(y.name, new, y.iid)


def turned(r, on):
    """r with its one other variable replaced by the same variable given the one in on, as in E[Y | X] after X | Y ~ N(Y, 1)."""
    vs = randoms(r) - set(on)
    if len(vs) == len(on) == 1:
        (y,), (x,) = vs, on
        z = backward(y, x)
        return r if z is None else r.xreplace({y: z})
    return r


def cond1(r, on, apart):
    """E[r | on] for a product r of random factors."""
    on, fs = set(on), sp.Mul.make_args(r)
    known = sp.Mul(*[f for f in fs if roots(randoms(f)) <= on])
    fs = [f for f in fs if not roots(randoms(f)) <= on]
    if not fs:
        return known
    rest = turned(sp.Mul(*fs), on)
    inner_ = [f for f in fs if any(isinstance(x, Cond) for x in randoms(f))]
    if inner_:                                      # E[E[X | Y, Z] | Y] = E[X | Y]
        others = [f for f in fs if f not in inner_]
        c = inner_[0]
        if len(inner_) == 1 and isinstance(c, Cond) and on <= roots([c]) and all(roots(randoms(f)) <= roots([c]) for f in others):
            return known * condition(c.law[1] * sp.Mul(*others), on, apart)
    elif settled(randoms(rest) - on, on, apart):
        (e,), back = hold([rest], on)
        got = release(expect(e, apart), back)
        if got is not None:
            return known * got
    return known * Cond(rest, on, apart)


def condition(e, on, apart):
    return shorter(sp.Add(*[c * cond1(r, on, apart) for c, r in spread(e)]))


def conditions(on):
    """The variables after the bar, and the values they are given."""
    ys, values = [], {}
    for y in on:
        y, v = y if isinstance(y, tuple) else (y, None)
        if not isinstance(y, Random) or isinstance(y, Cond):
            raise MathError("After the bar I expect random variables, such as $Y$ or $Y=y$, without a letter as their subscript.")
        ys.append(y)
        if v is not None:
            values[y] = sp.sympify(scalar(v, "The value of a random variable"))
            possible(y, values[y])
    return ys, values


def unknown_given(vs, on):
    """Why the distribution of vs given the variables in on is not known."""
    if vs and all(parents(v) and parents(v) <= set(on) for v in vs):
        return "I have no formula for this conditional expected value."
    if len(vs) == len(on) == 1 and parents(next(iter(on))) == set(vs):
        return f"I cannot find the distribution of ${tex(next(iter(vs)))}$ given ${tex(next(iter(on)))}$ here. I know it for the standard pairs only: a normal variable whose mean is a normal one, Bernoulli or binomial with beta, Poisson or exponential with gamma, and a Bernoulli variable given a normal or a discrete one."
    return f"I do not know how these variables depend on ${', '.join(sorted(map(tex, on)))}$. Declare the conditional distribution first, as in $X\\mid Y\\sim\\mathcal{{N}}(Y,1)$."


def put_values(e, values, apart):
    for c in [x for x in randoms(e) if isinstance(x, Cond)] if len(values) == 1 else []:
        vs, on = randoms(c.law[1]) - set(values), set(c.law[2:])
        if on == set(values) and len(vs) == 1:
            (x, v), (y,) = *values.items(), vs
            z = backward(y, x, v)
            if z is not None:
                e = e.xreplace({c: expect(c.law[1].xreplace({y: z, x: v}), apart)})
    left = [x for x in randoms(e) if isinstance(x, Cond)] if values else []
    if left:
        raise MathError(unknown_given(randoms(left[0].law[1]) - set(left[0].law[2:]), left[0].law[2:]))
    return e.xreplace(values)


NO_LAYERS = "I cannot find this expected value, because the distribution of one of these variables depends on another one and there is no formula for the inner expected value."


def layers(r, apart):
    """E[r] when a distribution in r is conditional: first given the variables it is conditional on, then over those."""
    vs = randoms(r)
    every = ancestry(roots(vs))
    leaves = {x for x in vs if parents(x) and not any(x in parents(y) for y in every)}
    on = every - leaves
    if not leaves or not settled(leaves, on, apart):
        raise MathError(f"I do not know how ${', '.join(sorted(map(tex, vs)))}$ depend on each other. The declarations settle only the distribution of a variable given what is after its bar.")
    got = cond1(r, on, apart)
    if any(isinstance(a, Atom) and a.kind == "E" for a in got.free_symbols) or any(isinstance(x, Cond) for x in randoms(got) - vs):
        raise MathError(NO_LAYERS)
    return expect(got, apart)


def smooth(r, apart):
    """E[r] when r contains E[X | Y]. Uses E[h(Y) E[X | Y]] = E[h(Y) X], and turns X into E[X | Y] next to another function of Y that is not known."""
    fs = sp.Mul.make_args(r)
    conds = {x for x in randoms(r) if isinstance(x, Cond)}
    most = max((frozenset(roots([c])) for c in conds), key=len)
    if all(roots([c]) <= most for c in conds):
        outer_ = [f for f in fs if not roots(randoms(f)) <= most]
        if outer_:
            got = condition(sp.Mul(*outer_), most, apart)
            return expect(sp.Mul(*[f for f in fs if f not in outer_]) * got, apart)
        top = [c for c in conds if roots([c]) == most]
        if len(top) == 1 and top[0] in fs and not any(top[0] in randoms(f) for f in fs if f != top[0]):
            return expect(sp.Mul(*[f for f in fs if f != top[0]]) * top[0].law[1], apart)
    return Atom("E", (r, apart), rf"\operatorname{{E}}\left[{tex(r)}\right]", **({"nonnegative": True} if r.is_nonnegative else {}))


def ccov(a, b, on, apart):
    """Cov[a, b | on]"""
    a, b = turned(a, on), turned(b, on)
    vs = (randoms(a) | randoms(b)) - set(on)
    if vs and settled(vs, on, apart):
        (x, y), back = hold([a, b], on)
        got = release(cov(x, y, apart), back)
        if got is not None:
            return got
    if a.has(sp.Sum) or b.has(sp.Sum):
        raise MathError("I do not know how the terms of this sum depend on each other under this condition.")
    return shorter(sp.Add(*[c * d * (cond1(r * s, on, apart) - cond1(r, on, apart) * cond1(s, on, apart)) for c, r in spread(a) for d, s in spread(b)]))


def real_only(e):
    if isinstance(e, sp.Basic) and not is_any(e) and e.has(sp.I):       # √(-X) for X > 0
        raise Finding("This has no real value for some values of the random variable, so it has no expected value.")


def expect(e, apart=(), given=(), on=()):
    outside(given)
    if any(cut_in(q, randoms(q)) for q in (e if is_mat(e) else [e]) if isinstance(q, sp.Basic) and not is_any(q)):
        raise MathError(BRANCH)
    e, apart = tidy(e), frozenset(map(frozenset, apart))
    real_only(e)
    if on:
        ys, values = conditions(on)
        return put_values(condition(sp.sympify(scalar(e, "A conditional expected value")), ys, apart), values, apart)
    if is_mat(e):
        return e.applyfunc(lambda x: expect(x, apart))
    if isinstance(e, Mat):
        return expect_mat(e, apart)
    if isinstance(e, Flex):
        return Flex(expect(e.k, apart))
    if len(randoms(e)) == 1 and any(q.is_Pow and q.exp.is_negative and randoms(q.base) for q in sp.preorder_traversal(e)) and not e.has(sp.Sum):
        q = within(2, lambda: sp.cancel(e), e)      # (X² - 1)/(X - 1) = X + 1
        e = q if q.count_ops() < e.count_ops() else e
    terms = spread(e)
    try:
        out = shorter(sp.Add(*[c * joint(r, apart) for c, r in terms]))
        real_only(out)
        return out
    except NoMean:                                  # E[1/Y - e^(-Y)/Y] can be finite when neither term is
        xs = randoms(e)
        if len(terms) < 2 or len(xs) != 1 or not is_random(x := next(iter(xs))) or lawof(x)[0] not in ("normal", "exponential", "gamma", "uniform", "beta"):
            raise
        y = sp.Dummy("y", real=True)
        lo, hi, pdf = density(*lawof(x)[:1], lawof(x)[1:], y)
        body = e.subs(x, y) * pdf
        if converges(body, y, *map(sp.sympify, (lo, hi))) is not True:
            raise
        got = within(5, lambda: definite(body, y, *map(sp.sympify, (lo, hi))))
        return got if got is not None and not got.has(sp.Integral) else Atom("E", (e, apart), rf"\operatorname{{E}}\left[{tex(e)}\right]")


class NoMean(MathError):
    """An expected value that is infinite or does not exist."""


def shorter(e):
    """e, or e multiplied out when that is shorter."""
    e = mend(sp.sympify(e))
    x = grow(e, log=False, power_base=False)
    x = x if x.count_ops() < sp.sympify(e).count_ops() else e
    below = x.is_Add and any(q.is_Pow and q.exp.is_negative and q.base.is_Add for a in x.args for q in sp.Mul.make_args(a))
    if x.is_Add and (2 < len(x.args) or below) and len(x.args) < 30 and x.free_symbols and all(q.is_Symbol for q in x.free_symbols) and (x.is_rational_function(*x.free_symbols) if below else x.is_polynomial(*x.free_symbols)):        # σ²(1 - β)²(1 + β² + β⁴), a/(a + b) + 1/(a + b)
        f = within(1, lambda: sp.factor(x), x)
        return f if f.count_ops() * 3 <= x.count_ops() * (2.9 if below else 2) else x
    return x


def joint(r, apart):
    """E[r] for a product r of random factors."""
    fixed = sp.Mul(*[f for f in sp.Mul.make_args(r) if not randoms(f) and not rletters(f)])
    if fixed != 1:
        return fixed * joint(sp.Mul(*[f for f in sp.Mul.make_args(r) if randoms(f) or rletters(f)]), apart)
    if r == 1:
        return sp.Integer(1)
    if rletters(r):
        p, words = split_words(r, apart)
        return joint(p, apart) * scalar(moment_of_words(words, None, apart))
    if any(parents(x) for x in randoms(r)):
        return layers(r, apart)
    if any(isinstance(x, Cond) for x in randoms(r)):
        return smooth(r, apart)
    fs = [(f.base, int(f.exp)) if f.is_Pow and f.exp.is_Integer and f.exp > 0 and f.base.has(sp.Sum) else (f, 1) for f in sp.Mul.make_args(r)]
    if any(f.has(sp.Sum, sp.Product) for f, _ in fs):
        flat = [f for f, n in fs for _ in range(n)]
        whole = [f for f in flat if isinstance(f, sp.Sum)]
        if len(whole) != len([f for f in flat if f.has(sp.Sum, sp.Product)]) or len(flat) - len(whole) > 1 or len(flat) > 2:
            raise MathError("Expected values of a sum's third or higher power, or of a function of a sum, are not supported yet.")
        if len(flat) == 1:
            k, body = opened(flat[0])
            return term_by_term(lambda q: expect(q, apart), flat[0], k, body)
        a, b = flat
        return cov1(a, b, apart) + joint(a, apart) * joint(b, apart)
    parts = []                                      # groups of factors that share no dependent variables
    for f, n in fs:
        vs, group = randoms(f), [f]
        for p in [p for p in parts if any(linked(x, y, apart) for x in vs for y in p[0])]:
            parts.remove(p)
            vs, group = vs | p[0], p[1] + group
        parts.append((vs, group))
    every = set().union(set(), *[vs for vs, _ in parts])
    if len(parts) > 1 and len({owner(x) for x in every}) > 2 and not together(every, apart):
        raise MathError("These are declared independent in pairs only, which does not settle the expected value of a product of three. Write all of them on one line with ⊥.")
    return sp.Mul(*[single_moment(sp.Mul(*g), vs, apart) for vs, g in parts])


def linked(x, y, apart):
    if x == y:
        return True
    d = independent(x, y, apart)
    if d is None:
        raise MathError(f"Whether ${tex(x)}$ and ${tex(y)}$ are the same variable depends on their subscripts.")
    return not d


def opened(s):
    k = s.limits[-1][0]
    v = sp.Dummy(k.name, integer=True, positive=True)
    return v, (sp.Sum(s.function, *s.limits[:-1]) if len(s.limits) > 1 else s.function).xreplace({k: v})


def term_by_term(f, s, k, body):
    """The sum of f(term) over the outer index of s. A range such as i+1, ..., n is counted from 0, which keeps i + 1 + d different from i."""
    lo, hi = s.limits[-1][1:]
    if lo.is_Integer:
        return total(lambda i: f(body.xreplace({k: i})), k.name, lo, hi)
    return total(lambda i: f(body.xreplace({k: lo + i})), k.name, 0, hi - lo)


def cov1(a, b, apart):
    """Covariance of two random terms, each a product of variables or a sum over an independent sample."""
    if isinstance(b, sp.Sum) and not isinstance(a, sp.Sum):
        a, b = b, a
    if not isinstance(a, sp.Sum):
        return joint(a * b, apart) - joint(a, apart) * joint(b, apart)
    both = randoms(a) | randoms(b)
    if any(isinstance(x, Cond) for x in both):
        raise MathError("Covariances of a sum with a conditional expected value are not supported yet.")
    if any(parents(x) for x in both):               # Cov[a, b] = E[Cov[a, b | Y]] + Cov[E[a | Y], E[b | Y]]
        every = ancestry(both)
        leaves = {x for x in both if parents(x)}
        if not settled(leaves, every - leaves, apart):
            raise MathError(f"I do not know how ${', '.join(sorted(map(tex, both)))}$ depend on each other. The declarations settle only the distribution of a variable given what is after its bar.")
        on = every - leaves
        return expect(ccov(a, b, on, apart), apart) + cov(condition(a, on, apart), condition(b, on, apart), apart)
    if len(a.limits) > 1 or isinstance(b, sp.Sum) and len(b.limits) > 1:
        raise MathError("Covariances of double sums are not supported yet.")
    k, f = opened(a)
    own = randoms(f)
    if any(not isinstance(x, sp.Indexed) or x.indices != (k,) for x in own):
        raise MathError("I can only handle sums in which term $i$ uses draw $i$ of a sample.")
    if isinstance(b, sp.Sum):
        j, g = opened(b)
        g = g.xreplace({j: k})
        other = randoms(g)
        if any(not isinstance(x, sp.Indexed) or x.indices != (k,) for x in other):
            raise MathError("I can only handle sums in which term $i$ uses draw $i$ of a sample.")
        if all(owner(x) != owner(y) and together({*own, *other}, apart) for x in own for y in other):
            return sp.Integer(0)
        if a.limits[0][1:] != b.limits[0][1:]:
            raise MathError("These two sums run over different ranges, which is not supported yet.")
        if len({x.base.label.name for x in own | other}) > 1 and not together(own | other, apart):     # q_1 k_1 and q_2 k_2 share nothing when q and k are independent
            raise MathError("I do not know how two different samples depend on each other. If they are independent, say so with ⊥.")
        return total(lambda i: cov1(f.xreplace({k: i}), g.xreplace({k: i}), apart), k.name, *a.limits[0][1:])
    vs = randoms(b)
    name = {x.base.label.name for x in own}
    if all(owner(x) != owner(v) for x in own for v in vs) and together({*own, *vs}, apart):
        return sp.Integer(0)
    draws = {(v.iid, sp.Integer(int(v.name[len(v.iid) + 2:-1]))) if isinstance(v, Random) and v.iid else (None, None) if isinstance(v, Random) else (v.base.label.name, v.indices[0]) for v in vs}
    if len({i for _, i in draws}) == 1 and (len(name) == 1 or together({*own, *vs}, apart)):      # one draw, or q_1 k_1
        if {q for q, _ in draws} <= name:
            i = next(iter(draws))[1]
            lo, hi = a.limits[0][1:]
            if not in_range(i, lo, hi):             # that draw is not in the sum
                return sp.Integer(0)
            return joint(f.xreplace({k: i}).replace(lambda x: isinstance(x, sp.Indexed) and is_random(x) and x.indices[0].is_Integer, named) * b, apart) - joint(f.xreplace({k: i}).replace(lambda x: isinstance(x, sp.Indexed) and is_random(x) and x.indices[0].is_Integer, named) , apart) * joint(b, apart)
    raise MathError("I do not know how these variables depend on each other. If they are independent, say so with ⊥.")


def named(x):
    return item(x.base.label.name, *x.indices, law=x.base.label.law)


def cov(a, b, apart=(), given=(), on=()):
    outside(given)
    a, b = tidy(a), tidy(b)
    real_only(a)
    real_only(b)
    if complex_names(a) | complex_names(b) or any(isinstance(x, sp.Basic) and x.has(sp.I) for x in (a, b)):
        raise MathError("I know variances and covariances only for real numbers.")
    if on:
        ys, values = conditions(on)
        return put_values(ccov(sp.sympify(scalar(a, "A conditional covariance")), sp.sympify(scalar(b, "A conditional covariance")), ys, frozenset(map(frozenset, apart))), values, apart)
    if is_any(a) or is_any(b):
        if not (isinstance(a, Mat) and isinstance(b, Mat) and a.c == b.c == 1):
            raise MathError("A covariance needs two numbers, or two vectors whose sizes are letters.")
        return add(expect(mul(a, T(b)), apart), mul(expect(a, apart), T(expect(b, apart))), -1)
    a, b, apart = scalar(a, "A covariance"), scalar(b, "A covariance"), frozenset(map(frozenset, apart))
    return shorter(sp.Add(*[c * d * cov1(r, s, apart) for c, r in spread(a) if r != 1 for d, s in spread(b) if s != 1]))


def var(a, apart=(), given=(), on=()):
    return cov(a, a, apart, given, on)


def single_moment(g, vs, apart):
    """E[g] for variables that may depend on each other."""
    if any(parents(x) or isinstance(x, Cond) for x in vs):
        raise MathError(NO_LAYERS)
    if len(vs) == 1:
        x = next(iter(vs))
        kind, *ps = lawof(x)
        u = sp.Dummy("x", real=True)
        got = None if kind == "unknown" else by_law(g.xreplace({x: u}), u, kind, ps)
        if got is not None:
            if got.has(sp.I) and not g.has(sp.I):
                raise Finding("This has no real value for some values of the random variable, so it has no expected value.")
            return got
        if (isinstance(x, sp.Indexed) or x.iid) and not varies(x.base.label.law if isinstance(x, sp.Indexed) else ()) and not any(isinstance(q, sp.Basic) and q.has(sp.Indexed) for q in lawof(x)[1:]) and kind == "unknown":      # all draws have the same distribution
            first = item(x.base.label.name if isinstance(x, sp.Indexed) else x.iid, 1, law=lawof(x))
            g = g.xreplace({x: first})
    return Atom("E", (g, apart), rf"\operatorname{{E}}\left[{tex(g)}\right]", **({"nonnegative": True} if g.is_nonnegative else {}))


def by_law(g, x, kind, ps):
    """E[g(x)] for a known distribution, or None."""
    poly = sp.Poly(g, x) if g.is_polynomial(x) else None
    if poly is not None:
        ms = [raw(kind, ps, k) for (k,), _ in poly.terms()]
        return None if None in ms else grow(sum(c * m for (_, c), m in zip(poly.terms(), ms)))
    if kind == "moments":
        return None
    c, rest = g.as_independent(x, as_Add=False)
    k, a = 0, None                                  # x^k e^(ax), from the moment generating function
    for f in sp.Mul.make_args(sp.powsimp(rest)):
        b, p = f.as_base_exp()
        if b == x and p.is_Integer and p > 0:
            k += int(p)
        elif a is None and not b.has(x) and b.is_positive and grow(p).is_polynomial(x) and sp.degree(grow(p), x) == 1:
            q = sp.Poly(grow(p), x)
            a, c = q.coeff_monomial(x) * sp.log(b), c * b**q.coeff_monomial(1)
        else:
            a = None
            break
    if a is not None and k < 12:
        t = sp.Dummy("t", real=True)
        m = {"normal": lambda: sp.exp(ps[0] * t + ps[1] * t**2 / 2), "bernoulli": lambda: 1 - ps[0] + ps[0] * sp.exp(t), "binomial": lambda: (1 - ps[1] + ps[1] * sp.exp(t))**ps[0],
             "poisson": lambda: sp.exp(ps[0] * (sp.exp(t) - 1)), "exponential": lambda: ps[0] / (ps[0] - t), "gamma": lambda: (ps[1] / (ps[1] - t))**ps[0],
             "uniform": lambda: (sp.exp(t * ps[1]) - sp.exp(t * ps[0])) / (t * (ps[1] - ps[0]))}.get(kind)
        if m:
            if kind in ("exponential", "gamma"):
                r = ps[-1]
                if (r - a).is_nonpositive:
                    raise NoMean("This expected value is infinite.")
            v = sp.simplify(sp.diff(m(), t, k).subs(t, a)) if kind != "uniform" or a != 0 else None
            if kind in ("exponential", "gamma") and not (r - a).is_positive:
                y = sp.Dummy("x", real=True)
                pdf = density(kind, ps, y)[2]
                return sp.Piecewise((c * v, a < r), (sp.Integral(c * y**k * sp.exp(a * y) * pdf, (y, 0, sp.oo)), True))
            if v is not None:
                return c * v
    if kind in ("beta", "gamma", "exponential"):
        got = powers(g, x, kind, ps)
        if got is not None:
            return got
    out = within(4, lambda: integrated(g, x, kind, ps))
    if kind == "uniform" and out is not None and not isinstance(out, sp.Piecewise) and ps[0].is_nonnegative is None and any(q == x for q, _ in demands(g)):       # E[√X] needs a >= 0
        y = sp.Dummy("y", real=True)
        return sp.Piecewise((out, ps[0] > 0 if out.has(sp.log) or any(q.is_Pow and q.exp.is_negative and q.base == ps[0] for q in sp.preorder_traversal(out)) else ps[0] >= 0), (sp.Integral(g.subs(x, y) / (ps[1] - ps[0]), (y, ps[0], ps[1])), True))
    return out


def raw(kind, ps, k):
    """E[x^k]"""
    if k == 0:
        return sp.Integer(1)
    if kind in ("normal", "moments"):
        m = [sp.Integer(1), ps[0]]
        if kind == "moments" and k > 2:
            return None
        for j in range(2, k + 1):
            m.append(grow(ps[0] * m[j - 1] + (j - 1) * ps[1] * m[j - 2]))
        return m[k]
    if kind == "bernoulli":
        return ps[0]
    if kind == "binomial":
        return sp.Add(*[sp.functions.combinatorial.numbers.stirling(k, j) * sp.expand_func(sp.ff(ps[0], j)) * ps[1]**j for j in range(1, k + 1)])
    if kind == "poisson":
        return sp.Add(*[sp.functions.combinatorial.numbers.stirling(k, j) * ps[0]**j for j in range(1, k + 1)])
    if kind == "exponential":
        return sp.factorial(k) / ps[0]**k
    if kind == "uniform":
        return sp.cancel((ps[1]**(k + 1) - ps[0]**(k + 1)) / ((k + 1) * (ps[1] - ps[0])))
    if kind == "gamma":
        return sp.prod([ps[0] + j for j in range(k)]) / ps[1]**k
    return sp.prod([(ps[0] + j) / (ps[0] + ps[1] + j) for j in range(k)])


def density(kind, ps, y):
    """(lower end, upper end, density) of a continuous distribution."""
    return {"normal": lambda: (-sp.oo, sp.oo, sp.exp(-(y - ps[0])**2 / (2 * ps[1])) / sp.sqrt(2 * sp.pi * ps[1])), "exponential": lambda: (0, sp.oo, ps[0] * sp.exp(-ps[0] * y)),
            "uniform": lambda: (ps[0], ps[1], 1 / (ps[1] - ps[0])), "gamma": lambda: (0, sp.oo, ps[1]**ps[0] * y**(ps[0] - 1) * sp.exp(-ps[1] * y) / sp.gamma(ps[0])),
            "beta": lambda: (0, 1, y**(ps[0] - 1) * (1 - y)**(ps[1] - 1) * sp.gamma(ps[0] + ps[1]) / sp.gamma(ps[0]) / sp.gamma(ps[1]))}[kind]()


# ---- probabilities
class Phi(sp.Function):
    """The distribution function of N(0, 1)."""
    nargs = 1

    @classmethod
    def eval(cls, x):
        if x == sp.oo or x == -sp.oo or x == 0:
            return {sp.oo: sp.Integer(1), -sp.oo: sp.Integer(0)}.get(x, sp.Rational(1, 2))
        if x.as_coeff_Mul()[0].is_negative:
            return 1 - cls(-x)
        if isinstance(x, Quantile):
            return x.args[0]

    def fdiff(self, i=1):
        return sp.exp(-self.args[0]**2 / 2) / sp.sqrt(2 * sp.pi)

    def _eval_rewrite_as_erf(self, x, **_):
        return (1 + sp.erf(x / sp.sqrt(2))) / 2

    def _eval_evalf(self, prec):
        return self.rewrite(sp.erf)._eval_evalf(prec)

    def _eval_is_real(self):
        return self.args[0].is_real

    def _eval_is_positive(self):
        return self.args[0].is_real


class Quantile(sp.Function):
    """The inverse of Phi."""
    nargs = 1

    @classmethod
    def eval(cls, p):
        if p.is_number and p.is_real and not 0 <= p <= 1:
            return sp.nan
        if p in (0, 1, sp.Rational(1, 2)):
            return {0: -sp.oo, 1: sp.oo}.get(p, sp.Integer(0))
        if isinstance(p, Phi):
            return p.args[0]

    def fdiff(self, i=1):
        return sp.sqrt(2 * sp.pi) * sp.exp(self**2 / 2)

    def _eval_rewrite_as_erf(self, p, **_):
        return sp.sqrt(2) * sp.erfinv(2 * p - 1)

    def _eval_evalf(self, prec):
        return self.rewrite(sp.erf)._eval_evalf(prec)

    def _eval_is_real(self):
        return self.args[0].is_real

    def _eval_is_positive(self):
        return (self.args[0] - sp.Rational(1, 2)).is_positive or None

    def _eval_is_negative(self):
        return (self.args[0] - sp.Rational(1, 2)).is_negative or None

    def _latex(self, printer, exp=None):
        s = rf"\Phi^{{-1}}{{\left({printer.doprint(self.args[0])} \right)}}"
        return s if exp is None else rf"\left({s}\right)^{{{exp}}}"


def quantile(p):
    p = sp.sympify(p)
    if p.is_number and Quantile(p) is sp.nan:
        raise MathError(f"$\\Phi^{{-1}}$ takes numbers between 0 and 1, and ${tex(p)}$ is not one.")
    return Quantile(p)


NUMERIC = [{"Phi": mpmath.ncdf, "Quantile": lambda p: mpmath.sqrt(2) * mpmath.erfinv(2 * p - 1)}, "mpmath"]
FLIP = {"<": ">", ">": "<", "<=": ">=", ">=": "<=", "=": "="}


def side_of(x):
    """1, 0, or -1 when the sign of x is certain, else None."""
    x = sp.sympify(x)
    c, r = x.as_coeff_Mul()
    if isinstance(r, Quantile) and c:               # Φ⁻¹(p) > 0 when p > 1/2
        s = side_of(grow(r.args[0] - sp.Rational(1, 2)))
        return s if s is None or c > 0 else -s
    if x.is_zero:
        return 0
    if x.is_positive or x.is_negative:
        return 1 if x.is_positive else -1
    if x.is_number:
        return compare(x, 0)
    if x.has(Quantile) and x.is_Mul and None not in (each := [side_of(f) for f in x.args]):
        return int(sp.prod(each))
    return 1 if surely(x) else -1 if surely(-x) else within(2, lambda: range_sign(x))


def sign_or_ask(x, what="This probability depends on"):
    s = side_of(x)
    if s is None:
        y = next(iter(x.free_symbols)) if len(x.free_symbols) == 1 and x.is_Symbol else None
        raise MathError(f"{what} the sign of ${tex(x)}$." + (f" If it is positive, say so first with ${tex(y)}\\in\\mathbb{{R}}_{{>0}}$." if y is not None else " Say more about its letters first, or use numbers."))
    return s


def preimage(f, lo, hi, shut, depth=0):
    """The event lo <= f <= hi, as events about a simpler quantity that are added up: [(1 or -1, quantity, lo, hi, shut)].
    Outcomes for which f has no value, such as ln X for a negative X, are in none of them. shut: whether each end is included."""
    if depth > 12:
        raise MathError("I cannot solve this event for the random variable.")
    if f.has(sp.I):
        raise MathError("Something in this event is the logarithm or the root of a negative number.")
    go = lambda g, a, b, ends: preimage(g, a, b, ends, depth + 1)
    far = lambda t: t in (sp.oo, -sp.oo)
    if len([t for t in sp.Add.make_args(f) if randoms(t)]) != 1:
        f = grow(f)
    rnd = [t for t in sp.Add.make_args(f) if randoms(t)]
    rest = f - sp.Add(*rnd)
    f, move = sp.Add(*rnd), lambda t, c: t if far(t) else t - c
    lo, hi = move(lo, rest), move(hi, rest)
    xs = list(randoms(f))
    if f.is_Add and len(xs) == 1 and f.is_polynomial(xs[0]) and sp.degree(f, xs[0]) == 2:      # X² - 2X is (X - 1)² - 1
        a, b = f.coeff(xs[0], 2), f.coeff(xs[0], 1)
        f, lo, hi = a * (xs[0] + b / (2 * a))**2, move(lo, -b**2 / (4 * a)), move(hi, -b**2 / (4 * a))
    k = sp.Integer(1) if isinstance(f, sp.Sum) else (sp.Add.make_args(f)[0] if f.is_Add else f).as_independent(*randoms(f), as_Add=False)[0]
    if k != 1:
        s = side_of(k)
        if s is None and f.is_Add:
            return [(1, f, lo, hi, shut)]
        s = sign_or_ask(k)
        f = grow(f / k) if f.is_Add else f / k
        lo, hi = (t if far(t) else t / k for t in (lo, hi))
        if s < 0:
            lo, hi, shut = -sp.oo if hi == sp.oo else hi, sp.oo if lo == -sp.oo else lo, shut[::-1]
    p = f.exp if f.is_Pow and f.base != sp.E else None
    if isinstance(f, sp.Abs) or p is not None and p.is_Integer and p > 0 and p % 2 == 0:
        h, up = f.args[0], (lambda c: c) if p is None else lambda c: root(c, p)
        sign = side_of if p is None else sign_or_ask
        if hi == sp.oo:
            out = go(h, -sp.oo, sp.oo, [True, True])
        elif sign(hi) == -1:
            return []
        else:
            out = go(h, -up(hi), up(hi), [shut[1]] * 2)
        s = -1 if lo == -sp.oo else sign(lo)
        if s == -1 or s == 0 and shut[0]:
            return out
        if hi != sp.oo:
            t = sign_or_ask(hi - lo)
            if t < 0 or t == 0 and not all(shut):
                return []
            if t == 0:
                if side_of(hi) is None:             # for 0 the two outcomes are one
                    note(f"${tex(hi)}$ is taken to be positive.")
                return go(h, up(hi), up(hi), shut) + go(h, -up(hi), -up(hi), shut)
        return out + [(-c, *q) for c, *q in go(h, -up(lo), up(lo), [not shut[0]] * 2)]
    if isinstance(f, sp.exp) or f.is_Pow and f.base == sp.E:
        if hi != sp.oo:
            if sign_or_ask(hi) <= 0:
                return []
            hi = sp.log(hi)
        if lo != -sp.oo:
            lo = sp.log(lo) if sign_or_ask(lo) > 0 else -sp.oo
        return go(f.exp, lo, hi, shut)
    if isinstance(f, sp.log):
        return go(f.args[0], sp.Integer(0) if lo == -sp.oo else sp.exp(lo), hi if hi == sp.oo else sp.exp(hi), [lo != -sp.oo and shut[0], shut[1]])
    if p is not None and p.is_Rational and not p.is_Integer and p > 0:                         # a root has a value for 0 and up
        if hi != sp.oo:
            if sign_or_ask(hi) < 0:
                return []
            hi = hi**(1 / p)
        s = -1 if lo == -sp.oo else sign_or_ask(lo)
        return go(f.base, lo**(1 / p) if s > 0 else sp.Integer(0), hi, [shut[0] or s < 0, shut[1]])
    if p is not None and p.is_Integer and p > 0:
        return go(f.base, *(t if far(t) else root(t, p) for t in (lo, hi)), shut)
    return [(1, f, lo, hi, shut)]


def cancelled(needs, es):
    """The formulas under a root or in a logarithm that are gone from es, as in (√x)² = x, so that their condition is lost."""
    left = set().union(set(), *[{grow(w) for w, _ in demands(e)} for e in es])
    return [w for w in map(sp.sympify, needs) if not w.is_nonnegative and grow(w) not in left]


def prob(sides, rels, apart=(), given=(), more=(), on=(), union=False, needs=()):
    """The probability of an event such as a < X <= b, of several events together or of any one of them, and given the events in on."""
    outside(given)
    apart = frozenset(map(frozenset, apart))
    clean_ = lambda ss, rs: ([sp.sympify(s) if s in (sp.oo, -sp.oo) else sp.sympify(scalar(tidy(s), "Each side of an event")) for s in ss], list(rs))
    events, on = [clean_(*e) for e in ((sides, rels), *more)], [clean_(*e) for e in on]
    for w in cancelled(needs, [s for ss, _ in events + on for s in ss]):
        if randoms(w) and not (all(is_random(q) and lawof(q)[0] in ("exponential", "gamma", "beta") for q in randoms(w)) and is_random(w)):
            raise MathError(f"The root or logarithm of ${tex(w)}$ cancels here, and with it the condition that ${tex(w)}$ is not negative. Write the event without the root or logarithm, and add the condition to it.")
    for s in (s for ss, _ in events for s in ss if rletters(s)):
        two = within(5, lambda: (expect(s, apart), var(s, apart))) if all(sum(is_rand(l) for l in q.word) < 2 for q in s.free_symbols if isinstance(q, Atom)) and s.is_Atom else None
        raise MathError("I find probabilities only for single random variables, not for the entries of random vectors." + (f" If the vector is normal, so is this number. Write $U\\sim\\mathcal{{N}}\\left({tex(two[0])},\\,{tex(two[1])}\\right)$ and use $U$ in its place." if two else ""))
    if not any(randoms(s) for ss, _ in events for s in ss):
        raise MathError("Nothing inside these brackets is random. Declare a random variable first, as in X ∼ N(0, 1).")
    fixed, rest = {}, []
    for ss, rs in on:                               # given Y = y
        y, v = (ss[0], ss[-1]) if is_random(ss[0]) else (ss[-1], ss[0])
        if rs == ["="] and is_random(y) and not randoms(v) and not isinstance(y, Cond):
            possible(y, v)
            fixed[y] = v
        else:
            rest.append((ss, rs))
    if fixed:
        got = [settle_at(e, fixed, apart) for e in events + rest]
        if None not in got:
            events, rest = got[:len(events)], got[len(events):]
        elif all(lawof(y)[0] in ("bernoulli", "binomial", "poisson") for y in fixed):
            rest += [([y, v], ["="]) for y, v in fixed.items()]
        else:
            raise MathError(unknown_given(set().union(set(), *[randoms(s) for ss, _ in events + rest for s in ss]) - set(fixed), fixed))
    if union:                                       # P(A or B) = P(A) + P(B) - P(A and B)
        if len(events) > 5:
            raise MathError("I can combine at most five events with ∪.")
        top = sp.Add(*[(-1)**(k + 1) * chance(list(some) + rest, apart) for k in range(1, len(events) + 1) for some in itertools.combinations(events, k)])
    else:
        top = chance(events + rest, apart)
    if not rest:
        return shorter(sp.piecewise_fold(top) if top.has(sp.Piecewise) else top)
    below = chance(rest, apart)
    if below == 0:
        raise MathError("The event after the bar has probability 0.")
    q = top / below
    q = sp.piecewise_fold(q) if q.has(sp.Piecewise) else q
    s = within(3, lambda: sp.simplify(q), q) if q.free_symbols or q.has(sp.exp) else sp.nsimplify(q) if q.is_Rational else q
    return s if s.count_ops() <= q.count_ops() else q


def settle_at(event, fixed, apart):
    """The event when the variables in fixed have these values, or None when the declarations do not say what that means."""
    put, (sides, rels) = dict(fixed), event
    others = set().union(set(), *map(randoms, sides)) - set(fixed)
    for x in others:
        ps = parents(x)
        if len(fixed) == len(others) == 1 and parents(next(iter(fixed))) == {x}:
            z = backward(x, *next(iter(fixed.items())))
            if z is None:
                return None
            put[x] = z
            continue
        if ps and ps <= set(fixed) and isinstance(x, Random):
            put[x] = Random(x.name, (x.law[0],) + tuple(sp.sympify(q).xreplace(fixed) for q in x.law[1:]), x.iid)
            within_limits(put[x].law[0], put[x].law[1:])
        elif ps or isinstance(x, Cond) or any(linked(x, y, apart) for y in fixed) or not together({x, *fixed}, apart):
            return None
    return [s.xreplace(put) for s in sides], rels


def chance(events, apart):
    """The probability that all of these events happen."""
    every = {x for ss, _ in events for s in ss for x in randoms(s)}
    above = set().union(set(), *map(parents, every))
    if above:                                       # P(X > 0) = the sum of P(X > 0 | Y = k) P(Y = k)
        y = next((y for y in sorted(above, key=str) if not parents(y)), None)
        kind, *ps = lawof(y) if y is not None else ("",)
        n = {"bernoulli": sp.Integer(1), "binomial": ps[0] if ps else None}.get(kind)
        if n is None or not n.is_Integer or n > 60 or isinstance(y, Cond):
            raise MathError(f"This probability is an average over ${', '.join(sorted(map(tex, above)))}$. I can only average over variables with a few values, such as Bernoulli ones. Give the value after a bar, as in P(X ≤ 1 | Y = y).")
        out = []
        for k in range(int(n) + 1):
            got = [settle_part(e, y, sp.Integer(k), apart) for e in events]
            out.append(measure(y, sp.Integer(k), sp.Integer(k), [True, True], apart) * chance(got, apart))
        return sp.Add(*out)
    terms = [(sp.Integer(1), [])]                   # each: a sign, and an interval for every quantity in it
    for e in events:
        found = one_event(*e)
        terms = [t for c, boxes in terms for t in [combined(c * d, boxes, q) for d, q in found]]
    return sp.Add(*[c * box_chance(boxes, apart) for c, boxes in terms])


def settle_part(event, y, k, apart):
    """The event given Y = k, for a Y that other variables here depend on. The rest must be independent of Y."""
    sides, rels = event
    put = {y: k}
    for x in set().union(set(), *map(randoms, sides)) - {y}:
        if y in parents(x):
            put[x] = Random(x.name, (x.law[0],) + tuple(sp.sympify(q).xreplace({y: k}) for q in x.law[1:]), x.iid)
        elif linked(x, y, apart):
            raise MathError(f"I do not know how ${tex(x)}$ and ${tex(y)}$ depend on each other. If they are independent, say so with ⊥.")
    return [s.xreplace(put) for s in sides], rels


def one_event(sides, rels):
    """An event as a list of (sign, interval of one quantity or None for everything)."""
    pairs = []
    for (a, b), r in zip(zip(sides, sides[1:]), rels):
        if randoms(a) or randoms(b):
            pairs.append((a, b, r))
            continue
        s = sign_or_ask(b - a, "This event depends on")                # 0 < 1 < X
        if not {"<": s > 0, "<=": s >= 0, ">": s < 0, ">=": s <= 0, "=": s == 0}[r]:
            return []
    spans = []
    for a, b, r in pairs:                           # a r b, as a < f, f < b, or a - b < 0
        f, c, r = (a, b, r) if not randoms(b) else (b, a, FLIP[r]) if not randoms(a) else (a - b, sp.Integer(0), r)
        if r in ("<", "<=", "="):
            spans.append((f, -sp.oo, c, [True, r != "<"]))
        if r in (">", ">=", "="):
            spans.append((f, c, sp.oo, [r != ">", True]))
    if not spans:
        return [(1, None)]
    if len({f for f, *_ in spans}) == 1:            # both sides of a < X < b are about the same X
        return [(c, q) for c, *q in preimage(*meet(spans))]
    out = [(1, [])]
    for q in spans:                                 # X < 1 < Y, and X - 1 < 2 < X
        out = [(c * d, boxes + [p]) for c, boxes in out for d, *p in preimage(*q)]
    out = [(c, joined(boxes)) for c, boxes in out]
    return [(c, boxes[0] if len(boxes) == 1 else tuple(boxes)) for c, boxes in out]


def joined(boxes):
    """Intervals of the same quantity become one."""
    out = []
    for q in boxes:
        same = next((i for i, p in enumerate(out) if p[0] == q[0]), None)
        if same is None:
            out.append(tuple(q))
        else:
            out[same] = meet([out[same], q])
    return out


def combined(c, boxes, q):
    return c, joined(boxes + ([] if q is None else list(q) if isinstance(q, tuple) and q and isinstance(q[0], (tuple, list)) else [q]))


def box_chance(boxes, apart):
    """The probability that each quantity is in its interval, when the quantities are independent."""
    boxes = [b for b in boxes if not (b[1] == -sp.oo and b[2] == sp.oo)] or boxes[:1]
    vs = [randoms(f) for f, *_ in boxes]
    if len(boxes) > 1 and (any(linked(x, y, apart) for a, b in itertools.combinations(vs, 2) for x in a for y in b) or not together(set().union(*vs), apart)):
        raise MathError("These events are about quantities that depend on each other, which is not supported yet." if any(a & b for a, b in itertools.combinations(vs, 2)) else "I do not know how these variables depend on each other. If they are independent, say so with ⊥.")
    return sp.Mul(*[span_chance(*b, apart) for b in boxes])


def span_chance(f, lo, hi, shut, apart):
    """P(lo <= f <= hi) for one quantity."""
    if not randoms(f):
        raise MathError("I cannot solve this event for the random variable.")
    if len(xs := randoms(f)) == 1 and not is_random(f) and is_random(x := next(iter(xs))) and not isinstance(f, sp.Sum) and not (lawof(x)[0] == "normal" and jointly_normal(f)):
        q = regions(f, lo, hi, shut, x, apart)
        if q is None:
            unknown_law()
        return q
    return measure(f, lo, hi, shut, apart)


def meet(spans):
    """The part that intervals of one quantity have in common."""
    f, lo, hi, shut = spans[0]
    shut = list(shut)
    for _, a, b, ends in spans[1:]:
        if a != -sp.oo and (lo == -sp.oo or sign_or_ask(a - lo) >= 0):
            shut[0] = ends[0] and (shut[0] or a != lo)
            lo = a
        if b != sp.oo and (hi == sp.oo or sign_or_ask(hi - b) >= 0):
            shut[1] = ends[1] and (shut[1] or b != hi)
            hi = b
    return f, lo, hi, shut


def unknown_law():
    raise MathError("I know the distribution of a single random variable, and of a sum of normal ones. The distribution of this quantity is not known here.")


def reader(e, x):
    """A function that gives the value of e at x = p with 60 digits, or None where e is not a real number."""
    f = sp.lambdify(x, [e, *[w for w, _ in demands(e)]], NUMERIC)
    strict = [s for _, s in demands(e)]

    def at_(p):
        with mpmath.workdps(60):
            try:
                y, *ws = [mpmath.mpmathify(q) for q in f(mpmath.mpmathify(p))]
            except (ZeroDivisionError, ValueError, OverflowError, TypeError, mpmath.libmp.NoConvergence):
                return None
            for w, s in zip(ws, strict):
                if not mpmath.isfinite(w) or abs(mpmath.im(w)) > 1e-25 * (1 + abs(w)) or mpmath.re(w) < -1e-45 or s and mpmath.re(w) <= 1e-45:
                    return None
            return mpmath.re(y) if mpmath.isfinite(y) and abs(mpmath.im(y)) <= 1e-20 * (1 + abs(y)) else None
    return at_


def digits60(s):
    """A number as a 60-digit decimal, or None if it is not real."""
    z = within(3, lambda: sp.N(s, 60))
    if z is None or not z.is_number or z.has(sp.zoo, sp.nan, sp.oo):
        return None
    with mpmath.workdps(60):
        re_, im_ = z.as_real_imag()
        re_, im_ = mpmath.mpmathify(re_), mpmath.mpmathify(im_)
        return re_ if abs(im_) <= 1e-30 * (1 + abs(re_)) else None


def is_root(at_, p):
    """Is p a zero of this function, as far as 60 digits show?"""
    with mpmath.workdps(60):
        y = at_(p)
        if y is None:
            return False
        if y == 0:
            return True
        near_ = [at_(p + h * (1 + abs(p))) for h in (mpmath.mpf(10)**-12, -mpmath.mpf(10)**-12)]
        far = [at_(p + h * (1 + abs(p))) for h in (mpmath.mpf(10)**-6, -mpmath.mpf(10)**-6)]
        size_ = min([abs(q) for q in far if q is not None], default=0)
        return abs(y) < 1e-20 * size_ or abs(y) < 1e-3 * size_ and any(q is not None and (q < 0) != (y < 0) for q in near_)


SPOTS = sorted([sp.Rational(737 * i, 10007) for i in range(-420, 421)] + [s * sp.Rational(10007, 10**k) * m for k in range(0, 10) for m in (1, 3) for s in (1, -1)] + list(map(sp.Integer, range(-60, 61))))


def holding(f, parts, x, lo=-sp.oo, hi=sp.oo):
    """The numbers x from lo to hi for which an event or inequality holds, first among all numbers, and then between lo and hi only."""
    got = held(f, parts, x, lo, hi, sp.S.Reals)
    return got if got is not None or lo == -sp.oo and hi == sp.oo else held(f, parts, x, lo, hi, sp.Interval(lo, hi))


def held(f, parts, x, lo, hi, dom):
    """The set of numbers x from lo to hi where f(x) is related to c, for each (relation, c) in parts, and the period of f if the set repeats without end.
    SymPy's answer is compared with f itself at many points. None when there is no answer that passes."""
    period = None
    if f.has(sp.sin, sp.cos, sp.tan, sp.cot, sp.sec, sp.csc):       # SymPy looks at one period only
        period = within(3, lambda: sp.periodicity(f, x))
        if not period:
            raise MathError("Sines and cosines are supported here only when the whole expression repeats, as in $\\sin x>0$.")
        dom = sp.Interval.Ropen(0, period)
    found = within(6, lambda: sp.Intersection(*[sp.solve_univariate_inequality(than(f, c), x, relational=False, domain=dom) for than, c in parts]))
    if period and found is not None and spans_of(found) is not None:
        if lo.is_finite and hi.is_finite:
            a, b = int(sp.floor(lo / period)), int(sp.ceiling(hi / period))
            if b - a > 60:
                raise MathError("This set has more than 60 separate parts.")
            found, period = within(6, lambda: sp.Intersection(sp.Union(*[moved_by(found, k * period) for k in range(a, b + 1)]), sp.Interval(lo, hi))), None
        elif found.contains(sp.Integer(0)) == True and (last := next((q for q in spans_of(found) if q.end == period), None)) and last.start != 0:      # (-π/2, π/2) for cos x > 0
            found = sp.Union(*[moved_by(q, -period if q == last else 0) for q in spans_of(found)])
    bits = None if found is None else spans_of(found)
    if bits is None:
        return None
    if period and (not bits or len(bits) == 1 and bits[0].end - bits[0].start == period and not (bits[0].left_open and bits[0].right_open)):
        found, bits, period = (sp.S.Reals, spans_of(sp.S.Reals), None) if bits else (found, bits, None)
    at_ = reader(f, x)
    ends = [(digits60(q.start) if q.start.is_finite else q.start, digits60(q.end) if q.end.is_finite else q.end, q) for q in bits]
    turn = digits60(period) if period else None
    low, high = (float(t) for t in (lo, hi))
    spots = [q for q in SPOTS if low <= q <= high]
    if low > -1e300 and high < 1e300:
        spots += [lo + (hi - lo) * sp.Rational(k, 173) for k in range(174)]
    conds = [(than, digits60(c)) for than, c in parts]
    with mpmath.workdps(60):
        for s in spots:
            p = digits60(s)
            y = at_(p)
            true = y is not None and all({sp.Ge: y >= c, sp.Gt: y > c, sp.Le: y <= c, sp.Lt: y < c, sp.Ne: y != c}[than] for than, c in conds)
            if turn:
                p = p - mpmath.floor((p - (ends[0][0] if ends else 0)) / turn) * turn
            if any(abs(p - e) < 1e-9 for a, b, _ in ends for e in (a, b) if not isinstance(e, sp.Basic)):
                continue
            if any((a == -sp.oo or p > a) and (b == sp.oo or p < b) for a, b, _ in ends) != true:
                return None
    return found, period


def spans_of(s):
    """A set as a list of intervals from left to right, or None."""
    parts = [] if s is sp.S.EmptySet else [sp.Interval(-sp.oo, sp.oo)] if s is sp.S.Reals else list(s.args) if isinstance(s, sp.Union) else [s]
    out = []
    for q in parts:
        if isinstance(q, sp.FiniteSet):
            out += [Piece(v, v, False, False) for v in q]
        elif isinstance(q, sp.Interval):
            out.append(Piece(q.start, q.end, q.left_open == True, q.right_open == True))
        else:
            return None
    return sorted(out, key=lambda q: float(q.start) if q.start.is_finite else -1e400)


Piece = namedtuple("Piece", "start end left_open right_open")


def inner_points(spans):
    """Some numbers in each interval, close to its ends and between them."""
    out = []
    for q in spans:
        a, b = (digits60(t) if t.is_finite else None for t in (q.start, q.end))
        with mpmath.workdps(60):
            a, b = (b - 1000 if b is not None else mpmath.mpf(-1000)) if a is None else a, (a + 1000 if a is not None else mpmath.mpf(1000)) if b is None else b
            out += [a + (b - a) * t for t in (mpmath.mpf(10)**-9, mpmath.mpf(10)**-4, 0.1, 0.35, 0.5, 0.75, 0.9, 1 - mpmath.mpf(10)**-9)]
    return out


def moved_by(s, by):
    return sp.Union(*[sp.Interval(q.start + by, q.end + by, q.left_open, q.right_open) for q in ([s] if isinstance(s, Piece) else spans_of(s))])


def support(x):
    """The smallest and the largest value of a random variable, where those are numbers."""
    kind, *ps = lawof(x)
    lo, hi = {"uniform": lambda: ps[:2], "beta": lambda: (0, 1), "bernoulli": lambda: (0, 1), "binomial": lambda: (0, ps[0])}.get(kind, lambda: (-sp.oo, sp.oo) if kind == "normal" else (0, sp.oo))()
    lo, hi = sp.sympify(lo), sp.sympify(hi)
    return (lo if lo.is_number else -sp.oo), (hi if hi.is_number else sp.oo)


def within_event(at_, cs, k):
    """Does the event hold when the variable is k?"""
    v = at_(k)
    if v is None:
        return False
    v = next((c for _, c in cs if abs(v - c) < 1e-30), v)
    return all({sp.Ge: v >= c, sp.Gt: v > c, sp.Le: v <= c, sp.Lt: v < c}[than] for than, c in cs)


def regions(f, lo, hi, shut, x, apart):
    """The probability of an event about one variable in numbers, from the intervals where it holds."""
    y = sp.Symbol("y", real=True)
    g = f.subs(x, y)
    if any(not t.is_number for t in (lo, hi)) or g.free_symbols != {y}:
        return None
    parts = [(sp.Ge if shut[0] else sp.Gt, lo)] * (lo != -sp.oo) + [(sp.Le if shut[1] else sp.Lt, hi)] * (hi != sp.oo)
    if not parts:
        return None
    if not parents(x) and lawof(x)[0] in ("bernoulli", "binomial") and support(x)[1].is_Integer and support(x)[1] <= 60:      # look at each value
        y = sp.Symbol("y", integer=True, nonnegative=True)
        at_, cs, out = reader(f.subs(x, y), y), [(than, digits60(c)) for than, c in parts], sp.Integer(0)
        for k in range(int(support(x)[1]) + 1):
            if within_event(at_, cs, k):
                out += measure(x, sp.Integer(k), sp.Integer(k), [True, True], apart)
        return shorter(out)
    if lo == hi:
        return None
    got = holding(g, parts, y, *support(x))
    if got is None:
        return None
    if got[1]:
        raise MathError("This event consists of infinitely many intervals, and I cannot add up their probabilities.")
    found, out = got[0], sp.Integer(0)
    for q in (found.args if isinstance(found, sp.Union) else [found]):
        if q is sp.S.EmptySet:
            continue
        if q is sp.S.Reals:
            return sp.Integer(1)
        if not isinstance(q, (sp.Interval, sp.FiniteSet)):
            return None
        for lo, hi, shut in ([(q.start, q.end, [not q.left_open, not q.right_open])] if isinstance(q, sp.Interval) else [(v, v, [True, True]) for v in q]):
            out += measure(x, lo, hi, shut, apart)
    if not parents(x) and lawof(x)[0] in ("binomial", "poisson"):       # single values at which the formula is undefined
        k = sp.Symbol("k", integer=True, nonnegative=True)
        at_, cs = reader(f.subs(x, k), k), [(than, digits60(c)) for than, c in parts]
        odd = [(j, true) for j in range(80) if (true := within_event(at_, cs, j)) != (found.contains(sp.Integer(j)) == True)]
        if len(odd) > 5:
            return None
        for j, true in odd:
            out += (1 if true else -1) * measure(x, sp.Integer(j), sp.Integer(j), [True, True], apart)
        out = shorter(out) if odd else out
    return out


def measure(f, lo, hi, shut, apart):
    """P(lo <= f <= hi). shut: whether each end is included."""
    x = f if is_random(f) else None
    law_ = lawof(x) if x is not None else None
    if x is not None and law_[0] in ("unknown", "moments", "cond"):
        raise MathError(f"This needs the distribution of ${tex(x)}$, and only {'its mean and variance are' if law_[0] == 'moments' else 'its name is'} known here." if law_[0] != "cond" else "The probability of an event about a conditional expected value is not supported yet.")
    if x is not None and not parents(x) and law_[0] in ("bernoulli", "binomial", "poisson"):
        return lumps(x, law_[0], law_[1:], lo, hi, shut)
    if x is None or parents(x):
        if not jointly_normal(f):
            unknown_law()
        m, v = expect(f, apart), var(f, apart)
        if any(isinstance(s, Atom) or is_random(s) for s in (m.free_symbols | v.free_symbols)):
            raise MathError("I do not know how these variables depend on each other. If they are independent, say so with ⊥.")
        law_ = ("normal", m, sp.factor(v))
    if lo == -sp.oo and hi == sp.oo:
        return sp.Integer(1)
    kind, ps = law_[0], law_[1:]
    if kind == "normal" and side_of(ps[1]) == 0:    # no spread at all: the event holds or it does not
        low, high = (1 if t in (sp.oo, -sp.oo) else sign_or_ask(d) for t, d in ((lo, ps[0] - lo), (hi, hi - ps[0])))
        return sp.Integer((low > 0 or low == 0 and shut[0]) and (high > 0 or high == 0 and shut[1]))
    if kind == "normal" and (x is None or parents(x)):
        own = {q for t in randoms(f) for q in sp.sympify(lawof(t)[2]).free_symbols}
        w = ps[1].subs({q: sp.Dummy(positive=True) for q in own})      # σ > 0 goes without saying, and n > 1 does not
        if not w.is_positive and not surely(w) and side_of(ps[1]) != 1:
            note(f"${tex(ps[1])}$ is taken to be positive.")
    elif kind == "normal" and not ps[1].is_positive and (zero_ := sorted((q for q in ps[1].free_symbols if q.is_nonnegative and not q.is_positive), key=str)):
        note(f"${tex(zero_[0])}$ is taken to be positive.")
    if (hi - lo).is_zero:
        return sp.Integer(0)
    if kind == "normal":
        F = lambda t: Phi(tidy_ratio(t - ps[0], sp.sqrt(ps[1])))
        low, high = -sp.oo, sp.oo
    else:
        low, high = {"uniform": ps[:2], "beta": (sp.Integer(0), sp.Integer(1))}.get(kind, (sp.Integer(0), sp.oo))
        y = sp.Dummy("y", real=True)

        def inner_(t):
            if kind == "exponential":
                return 1 - sp.exp(-ps[0] * t)
            if kind == "uniform":
                return (t - low) / (high - low)
            return definite(density(kind, ps, y)[2], y, low, t)

        def F(t):
            if t in (sp.oo, -sp.oo):
                return sp.Integer(t == sp.oo)
            a, b = side_of(t - low), side_of(high - t) if high != sp.oo else 1
            if a is not None and a <= 0:
                return sp.Integer(0)
            if b is not None and b <= 0:
                return sp.Integer(1)
            cases = ([(sp.Integer(0), t <= low)] if a is None else []) + ([(sp.Integer(1), t >= high)] if b is None else [])
            return sp.Piecewise(*cases, (inner_(t), True)) if cases else inner_(t)
    if lo == -sp.oo or hi == sp.oo:
        return (F(hi) if hi != sp.oo else 1) - (F(lo) if lo != -sp.oo else 0)
    s = side_of(grow(hi - lo))
    if s is not None:
        return F(hi) - F(lo) if s > 0 else sp.Integer(0)
    d = grow(hi - lo)
    return sp.Piecewise((F(hi) - F(lo), hi >= lo if d.is_Add else d / abs(d.as_coeff_Mul()[0]) >= 0), (sp.Integer(0), True))


def tidy_ratio(a, b):
    """a / b with common factors cancelled: 1.96σ/√n over σ/√n is 1.96."""
    return within(2, lambda: sp.simplify(a / b) if (a / b).has(sp.Pow) and len((a / b).free_symbols) > 1 and sp.simplify(a / b).count_ops() < (a / b).count_ops() else a / b, a / b)


def jointly_normal(f):
    """Is f a sum of constants times normal variables, whose own means are such sums?"""
    for t in sp.Add.make_args(grow(f)):
        g = t.function if isinstance(t, sp.Sum) else t
        if t.is_Mul and any(isinstance(q, sp.Sum) for q in t.args):
            c = [q for q in t.args if not isinstance(q, sp.Sum)]
            if any(randoms(q) for q in c) or len(t.args) - len(c) != 1:
                return False
            g = next(q for q in t.args if isinstance(q, sp.Sum)).function
        for u in sp.Add.make_args(grow(g)):
            xs = randoms(u)
            if not xs:
                continue
            x = next(iter(xs))
            l = lawof(x)
            if len(xs) > 1 or not is_random(x) or l[0] != "normal" or (u / x).has(x) or randoms(l[2]) or randoms(l[1]) and not jointly_normal(l[1]):
                return False
    return True


def lumps(x, kind, ps, lo, hi, shut):
    """The same for whole-number distributions."""
    n = {"bernoulli": sp.Integer(1), "binomial": ps[0]}.get(kind, sp.oo)
    p = ps[-1]
    mass = (lambda k: sp.exp(-p) * p**k / sp.factorial(k)) if kind == "poisson" else lambda k: sp.binomial(n, k) * p**k * (1 - p)**(n - k)
    for t in (lo, hi):
        if t.is_number and t.is_finite and compare(t, sp.floor(t)) is None:
            raise MathError("I cannot tell which whole numbers this event contains.")
        if not t.is_number and not t.is_integer:
            y = tex(t)
            raise MathError(f"${tex(x)}$ takes whole numbers only. Say first that ${y}$ is one, with ${y}\\in\\mathbb{{N}}$." if t.is_Symbol else f"${tex(x)}$ takes whole numbers only, and I do not know whether ${y}$ is one.")
    if (hi - lo).is_zero:
        if not all(shut):
            return sp.Integer(0)
        if lo.is_number and not (lo.is_Integer and lo >= 0 and not (n.is_number and lo > n)):
            return sp.Integer(0)
        if not lo.is_number and not lo.is_nonnegative:
            raise MathError(f"Say first that ${tex(lo)}$ is not negative, with ${tex(lo)}\\in\\mathbb{{N}}$.")
        return mass(lo)
    a = sp.Integer(0) if lo == -sp.oo else (sp.ceiling(lo) if shut[0] else sp.floor(lo) + 1)
    b = n if hi == sp.oo else (sp.floor(hi) if shut[1] else sp.ceiling(hi) - 1)
    a = sp.Integer(0) if a.is_number and a < 0 else a
    b = n if b.is_number and n.is_number and b > n else b
    if a.is_number and b.is_number and b < a:
        return sp.Integer(0)
    if a == 0 and b == n:
        return sp.Integer(1)
    few = lambda i, j: i.is_Integer and j.is_Integer and j - i < 400
    if few(a, b):
        return sp.Add(*[mass(sp.Integer(k)) for k in range(int(a), int(b) + 1)])
    if b == n and few(sp.Integer(0), a):
        return 1 - sp.Add(*[mass(sp.Integer(k)) for k in range(int(a))])
    j = next(s for s in "kjirsm" if s not in {q.name for t in (a, b, n, p) for q in sp.sympify(t).free_symbols})
    if kind == "bernoulli":
        raise MathError(f"${tex(x)}$ is 0 or 1. Compare it with a number.")
    j = bound(j, sp.Symbol(j))
    span = lambda lo_, hi_: sp.Sum(mass(j), (j, lo_, hi_))
    if b == n and a != 0:
        return 1 - span(sp.Integer(0), a - 1)
    s = side_of(b - a + 1)
    return sp.Integer(0) if s is not None and s <= 0 else span(a, b) if s else sp.Piecewise((span(a, b), a <= b), (sp.Integer(0), True))


def powers(g, x, kind, ps):
    """E[x^m (1-x)^n] for a beta distribution and E[x^m] for a gamma or exponential one, for any real m and n. None for other functions."""
    c, rest = g.as_independent(x, as_Add=False)
    m = n = sp.Integer(0)
    for f in sp.Mul.make_args(sp.factor(rest)):
        b, p = f.as_base_exp()
        if not f.has(x):
            c *= f
        elif b == x and not p.has(x):
            m += p
        elif kind == "beta" and not p.has(x) and grow(b - 1 + x) == 0:
            n += p
        elif kind == "beta" and p.is_integer and grow(b + 1 - x) == 0:
            n, c = n + p, c * (-1)**p
        else:
            return None
    a, b = (sp.Integer(1), ps[0]) if kind == "exponential" else ps
    if kind == "beta":
        v, cond = sp.gammasimp(sp.gamma(a + m) * sp.gamma(b + n) * sp.gamma(a + b) / (sp.gamma(a) * sp.gamma(b) * sp.gamma(a + b + m + n))), sp.And(a + m > 0, b + n > 0)
    else:
        v, cond = sp.gammasimp(sp.gamma(a + m) / sp.gamma(a)) / b**m, a + m > 0
    if cond == False:
        raise NoMean("This expected value is infinite.")
    y = sp.Dummy("x", real=True)
    lo, hi, pdf = density(kind, ps, y)
    return c * v if cond == True else sp.Piecewise((c * v, cond), (sp.Integral(g.subs(x, y) * pdf, (y, lo, hi)), True))


def integrated(g, x, kind, ps):
    y = sp.Dummy("y", integer=True, nonnegative=True) if kind in ("bernoulli", "binomial", "poisson") else sp.Dummy("y", real=True)
    g = g.subs(x, y)
    no = "This has no real value for some values of the random variable, so it has no expected value."
    last = {"bernoulli": sp.Integer(1), "binomial": ps[0], "poisson": sp.Integer(20)}.get(kind)
    if last is not None and any((e.subs(y, q) < 0) == True for q in {*range(int(last) + 1 if last.is_Integer and last < 50 else 3), last} for e, _ in demands(g)):
        raise MathError(no)
    if kind == "bernoulli":
        return ps[0] * g.subs(y, 1) + (1 - ps[0]) * g.subs(y, 0)
    if kind == "binomial":
        got = total(lambda k: g.subs(y, k) * sp.binomial(ps[0], k) * ps[1]**k * (1 - ps[1])**(ps[0] - k), "k", 0, ps[0])
    elif kind == "poisson":
        got = total(lambda k: g.subs(y, k) * sp.exp(-ps[0]) * ps[0]**k / sp.factorial(k), "k", 0, sp.oo)
    else:
        lo, hi, pdf = density(kind, ps, y)
        lo, hi = sp.sympify(lo), sp.sympify(hi)
        for q in {"normal": [-1000, -3, -1, 1, 3], "beta": [sp.Rational(1, 100), sp.Rational(1, 2), sp.Rational(99, 100)], "uniform": [lo + (hi - lo) * sp.Rational(k, 100) for k in (1, 50, 99)]}.get(kind, [sp.Rational(1, 100), 1, 1000]):
            if any((e.subs(y, q) < 0) == True for e, _ in demands(g)):
                raise MathError(no)
        if poles(g * pdf, y, lo, hi)[0]:
            raise NoMean("This expected value does not exist, because the function is not finite at a point the random variable can come close to.")
        got = definite(g * pdf, y, lo, hi)
        if isinstance(got, sp.Piecewise) and len(got.args) == 2 and undone(got.args[1][0]) and not got.args[0][0].has(sp.Integral, sp.Piecewise, sp.oo):
            return got
    if got.has(sp.Integral, sp.Sum, sp.nan, sp.zoo, sp.Piecewise):
        return None
    if got.is_infinite:
        raise NoMean("This expected value is infinite.")
    if got.has(sp.I):                               # erf(i x) is i erfi(x), and the rest is real
        got = sp.simplify(got.replace(lambda q: isinstance(q, sp.erf) and q.args[0].has(sp.I), lambda q: sp.I * sp.erfi(sp.expand(-sp.I * q.args[0]))))
        if got.has(sp.I):
            if any(e.has(y) for e, _ in demands(g)):
                raise MathError(no)
            return None
    return sp.simplify(got)


def tables(atoms, rng):
    """A small distribution for the variables inside E[...] atoms whose law is not given, as {variable: values} and joint probabilities."""
    vs = sorted({x for a in atoms for x in randoms(a.word[0])}, key=lambda x: x.name if isinstance(x, sp.Symbol) else str(x))
    if any(lawof(x)[0] != "unknown" for x in vs) or not all(isinstance(x, Random) for x in vs) or len(vs) > 3:
        return None
    apart = frozenset().union(*[a.word[1] for a in atoms])
    pairs = list(itertools.combinations(vs, 2))
    if any(independent(x, y, apart) for x, y in pairs):
        if not all(independent(x, y, apart) for x, y in pairs):
            return None
        w = {lawof(x): [rng.randint(1, 3) for _ in range(2)] for x in vs}       # variables with the same distribution get the same table
        values = {q: rng.sample([-1, 0, 1, 2, 3], 2) for q in w}
        points = list(itertools.product(range(2), repeat=len(vs)))
        weights = [sp.prod([sp.Rational(w[lawof(x)][i], sum(w[lawof(x)])) for x, i in zip(vs, p)]) for p in points]
        return vs, [({x: sp.Integer(values[lawof(x)][i]) for x, i in zip(vs, p)}, q) for p, q in zip(points, weights)]
    same = len({lawof(x) for x in vs}) < len(vs)
    w = [1, 1, 1] if same else [rng.randint(1, 3) for _ in range(3)]
    base = {lawof(x): rng.sample([-1, 0, 1, 2, 3, 4], 3) for x in vs}
    values = {x: rng.sample(base[lawof(x)], 3) if same else base[lawof(x)] for x in vs}
    return vs, [({x: sp.Integer(values[x][i]) for x in vs}, sp.Rational(w[i], sum(w))) for i in range(3)]


def gram(m, kind):
    """A positive definite or semidefinite matrix made from the square matrix m."""
    if kind == "semidefinite":                      # leave out one direction, so that it is not definite
        m = Matrix(m.rows, m.cols, lambda i, j: m[i, j] if j else 0)
        return tidy(Matrix(m * m.T))
    return tidy(Matrix(m * m.T + sp.eye(m.rows)))


def mixed(sides):
    """The random variables in a claim about conditional expected values: they need values from one joint distribution."""
    xs = {x for e in sides for q in (e if is_mat(e) else [e]) if isinstance(q, sp.Basic) for x in randoms(q).union(*[randoms(a.word[0]) for a in q.free_symbols if isinstance(a, Atom) and a.kind == "E"])}
    return xs if any(isinstance(x, Cond) for x in xs) else set()


def grid(xs, atoms, rng, n):
    """A small joint distribution for the variables behind xs, as rows of (values, probability). None when the declarations rule out the simple ones built here."""
    def base(x):
        return set().union(*[base(y) for q in x.law[1:] for y in randoms(q)]) if isinstance(x, Cond) else {x}
    vs = sorted(set().union(*[base(x) for x in xs]), key=str)
    apart = frozenset().union(*[a.word[1] for a in atoms], *[x.apart for x in xs if isinstance(x, Cond)])
    if len(vs) > 3 or any(not isinstance(x, Random) or lawof(x)[0] != "unknown" for x in vs) or any(independent(x, y, apart) for x, y in itertools.combinations(vs, 2)):
        return None
    same = len({lawof(x) for x in vs}) < len(vs)
    if same and len(vs) != 2:
        return None
    n = min(n, 4 - len(vs)) if len(vs) > 1 else n    # two or three values for each
    n = max(n, 2)
    values = {lawof(x): sorted(rng.sample([0, 1] if n == 2 and rng.random() < 0.5 else [-2, -1, 0, 1, 2, 3], n)) for x in vs}
    points = list(itertools.product(range(n), repeat=len(vs)))
    w = {q: rng.randint(1, 4) for q in points}
    w = {q: w[tuple(sorted(q))] if same else w[q] for q in points}
    return [({x: sp.Integer(values[lawof(x)][i]) for x, i in zip(vs, q)}, sp.Rational(w[q], sum(w.values()))) for q in points]


def in_row(e, row, rows):
    """e with the values of one row. E[g | Y] is the average of g over the rows with the same Y."""
    put = dict(row)
    for c in randoms(e):
        if isinstance(c, Cond):
            on = [in_row(y, row, rows) for y in c.law[2:]]
            alike = [(r, p) for r, p in rows if [in_row(y, r, rows) for y in c.law[2:]] == on]
            put[c] = sp.Add(*[p * in_row(c.law[1], r, rows) for r, p in alike]) / sp.Add(*[p for _, p in alike])
    return e.xreplace(put)


# ---------------------------------------------------------------- operations the reader asks for
def op(name, x, *rest):
    f = {"expand": lambda e: clean(sp.expand_log(grow(e), force=False)), "factor": sp.factor, "simplify": tidy_up, "together": sp.together,
         "apart": sp.apart, "collect": sp.collect}[name]
    if isinstance(x, Check):
        return Check(*[op(name, s, *rest) for s in x.sides], rel=x.rel, digits=x.digits)
    if isinstance(x, (Solutions, Region)):
        raise MathError(f"{name} works on an expression, not on a list of solutions.")
    x = tidy(x)
    if isinstance(x, Mat):
        return x.map(lambda e: f(e, *rest))
    if isinstance(x, Flex):
        return Flex(f(x.k, *rest))
    return x.applyfunc(lambda e: settle(f(e, *rest))) if is_mat(x) else settle(f(sp.sympify(x), *rest))


def tidy_up(e):
    e = sp.expand_log(clean(e), force=False) if e.has(sp.log) else clean(e)
    out = sp.simplify(e)
    if e.has(sp.KroneckerDelta, sp.Sum):
        out = min(out, sp.factor(e), e, key=sp.count_ops)
    return out


def diag(*xs):
    xs = [tidy(x) for x in xs]
    xs = list(xs[0]) if len(xs) == 1 and is_mat(xs[0]) else xs
    if len(xs) == 1 and isinstance(xs[0], Mat) and 1 in xs[0].shape:
        v = xs[0] if xs[0].c == 1 else T(xs[0])
        return build(v.r, v.r, in_terms(sp.Add(*[k * cell(w) for k, w in v.list()]), v.r, v.r, "diag"))
    if any(is_any(x) for x in xs):
        raise MathError("diag needs numbers or one vector.")
    return Matrix(sp.diag(*xs))


def eigenvals(a):
    if not is_mat(a) or a.rows != a.cols:
        raise MathError("Eigenvalues need a square matrix whose size is a number.")
    return Matrix([v for v, m in a.eigenvals().items() for _ in range(m)])


class Solutions(list):
    """Alternatives, each a list of (name, value) pairs."""
    extra = ""


class Region:
    """A set of real numbers."""
    extra = ""

    def __init__(self, var, where):
        self.var, self.where = var, where


def domain(v):
    if isinstance(v, Ranged) and v.dom[0].is_number and v.dom[1].is_number:
        lo, hi, e = v.dom
        return sp.Interval(lo, hi, e[0] == "(", e[1] == ")")
    return (sp.S.Naturals if v.is_positive else sp.S.Naturals0 if v.is_nonnegative else sp.S.Integers) if v.is_integer else sp.Interval.open(0, sp.oo) if v.is_positive else sp.Interval(0, sp.oo) if v.is_nonnegative else sp.Interval.open(-sp.oo, 0) if v.is_negative else sp.S.Reals


def real_at(sides, v, s):
    """Is every logarithm and root in the sides a real number at v = s?"""
    for q in sides:
        for w, strict in demands(q):
            c = compare(w.subs(v, s), 0) if w.subs(v, s).is_number else None
            if c is not None and (c < 0 or strict and c == 0):
                return False
    return True


def solve_vector(e, v):
    """w from an equation such as 2XᵀXw - 2Xᵀy = 0, where the sizes are letters."""
    l = letter_of(v)
    if not l or l.t or l.inv or l.node or v.c != 1:
        raise MathError("I can only solve for a vector that has no value yet.")
    x = v.latex()
    if not isinstance(e, Mat) or e.c != 1:
        raise MathError(f"Write an equation between column vectors, such as $\\nabla_{{{x}}}J=\\mathbf{{0}}$.")
    share = min([sp.Integer(1), *[k for k in e.terms.values() if k.is_nonzero]], key=lambda c: (sum(sp.count_ops(k / c) + int(k != c) for k in e.terms.values()), str(c)))
    A, b = zero(e.r, v.r), zero(e.r, 1)
    for k, w in e.map(lambda k: k / share).list():
        inside = [any(q.plain == l.plain for q in letters(m)) for m in w]
        if any(any(q.plain == l.plain for q in letters(s)) for s in k.free_symbols if isinstance(s, Atom)) or sum(inside) > 1 or any(inside) and w[-1] != l:
            raise MathError(f"This equation is not linear in ${x}$, so I cannot solve it in general.")
        A, b = (add(A, Mat(e.r, v.r, {w[:-1]: k})), b) if any(inside) else (A, add(b, Mat(e.r, 1, {w: k}), -1))
    if not A.terms:
        raise MathError(f"This equation does not contain ${x}$.")
    if A.r != A.c:
        raise MathError(f"This has {A.r} equations for {A.c} unknowns, so it has no solution formula. For least squares, solve $\\nabla_{{{x}}}J=\\mathbf{{0}}$.")
    return Solutions([[(v, mul(1 / A.terms[()], b) if set(A.terms) == {()} else mul(inverse(A), b))]])


def flat(q, x, dom):
    """The solutions of q = 0 when they fill a whole interval, as for max(0, 1 - x) = 0. None when they do not."""
    if not q.has(sp.Abs, sp.Max, sp.Min, sp.Piecewise, sp.sign, sp.Heaviside, sp.log, sp.Pow):
        return None
    g, run = reader(q, x), 0
    for i in range(-300, 301):
        p = mpmath.mpf(i) / 10 + mpmath.mpf(1) / 37
        y = g(p) if dom.contains(sp.Float(p)) == True else None
        run = run + 1 if y is not None and abs(y) < mpmath.mpf(10)**-25 else 0
        if run > 4:
            break
    else:
        return None
    turns = {a for f in q.atoms(sp.Abs, sp.sign, sp.Heaviside, sp.log) for a in f.args[:1]} | {f.base for f in q.atoms(sp.Pow) if not f.exp.is_Integer and f.base.has(x)}
    turns |= {a - b for f in q.atoms(sp.Max, sp.Min) for a, b in itertools.combinations(f.args, 2)} | {r.lhs - r.rhs for f in q.atoms(sp.Piecewise) for _, c in f.args for r in c.atoms(sp.core.relational.Relational)}
    ends = [within(3, lambda: sp.solveset(a, x, sp.S.Reals)) for a in turns if a.has(x)]
    no = MathError("This holds on a whole interval, and I cannot tell where the interval ends.")
    if not all(isinstance(h, (sp.FiniteSet, sp.sets.sets.EmptySet)) for h in ends):
        raise no
    ends = sorted(set().union(set(), *ends), key=lambda c: sp.N(c, 40))
    here = lambda c: (y := g(mpmath.mpf(str(sp.N(c, 50))))) is not None and abs(y) < mpmath.mpf(10)**-25
    def smooth_(c):
        """A derivative has no value where it jumps."""
        if not any((u := digits60(s.args[0].subs(x, c))) is not None and abs(u) < 1e-20 for s in steps(q) | q.atoms(sp.Heaviside)):
            return True
        p = digits60(c)
        return p is not None and all((y := g(p + h)) is not None and abs(y) < 1e-9 for h in (mpmath.mpf(10)**-15, -mpmath.mpf(10)**-15))

    out = [sp.FiniteSet(c) for c in ends if here(c) and smooth_(c)]
    for a, b in zip([-sp.oo, *ends], [*ends, sp.oo]):
        lo, hi = a if a.is_finite else (b - 20 if b.is_finite else sp.Integer(-10)), b if b.is_finite else (a + 20 if a.is_finite else sp.Integer(10))
        hits = [here(lo + (hi - lo) * sp.Rational(k, 23)) for k in range(1, 23)]
        if any(hits) and not all(hits) and sum(hits) > 2:
            raise no
        out += [sp.Interval.open(a, b)] * all(hits)
    got = sp.Union(*out)
    closed = [c for c in ends if not any(c in p for p in out if isinstance(p, sp.FiniteSet)) and any(c in (p.inf, p.sup) for p in out if isinstance(p, sp.Interval))]
    for c in closed:                                # max(x², 2) = 2 also holds at √2
        v = within(2, lambda: q.subs(x, c))
        p = within(2, lambda: sp.N(v, 60)) if v is not None else None
        if p is None or not p.is_number or not steps(q) and not q.has(sp.Heaviside) and p.is_finite and abs(p) < sp.Float("1e-45"):
            got = sp.Union(got, sp.FiniteSet(c)) if p is not None else got
    return got.intersect(dom)


def by_search(q, x, dom):
    """Roots of q found from sign changes, as decimals: first from -30 to 30, and then further out when that is quick."""
    out = []
    for wide in (False, True):
        within(5 - 3 * wide, lambda: signs(q, x, dom, wide, out))
    return sorted(set(out))


def signs(q, x, dom, wide, out):
    """Adds the roots to out as it finds them."""
    g, ten = reader(q, x), mpmath.mpf(10)
    core = sorted([mpmath.mpf(i) / 50 for i in range(-1500, 1501)] + [s * ten**(-mpmath.mpf(i) / 4) for i in range(8, 40) for s in (1, -1)])
    for points in [[s * 30 * ten**(mpmath.mpf(i) / 40) for i in range(0, 161)] for s in (1, -1)] if wide else [core]:
        last = None
        for p in points:
            y = g(p) if dom.contains(sp.Float(p)) == True else None
            if y is None:
                last = None
                continue
            r = p if y == 0 else None
            if last and last[1] * y < 0:
                with mpmath.workdps(60):
                    try:
                        r = mpmath.findroot(lambda t: g(t) if g(t) is not None else mpmath.mpf("nan"), (last[0], p), solver="anderson", verify=False, maxsteps=300)
                    except (ValueError, ZeroDivisionError, TypeError):
                        r = None
                    if r is None or not mpmath.isfinite(r) or not min(last[0], p) < r < max(last[0], p) or not is_root(g, r):        # a pole
                        r = None
            if r is not None:
                out.append(sp.Float(sp.Float(r, 40), 15))
            last = (p, y)


def found_by_search(v, x, q, roots_):
    """The roots closest to 0. A short fraction that solves the equation exactly is shown as one."""
    near_ = sorted(roots_, key=abs)
    out, rounded = [], False
    for r in near_[:6]:
        nice = sp.Rational(str(r)).limit_denominator(200)
        exact = r.is_Float and abs(nice - r) < 1e-12 and (z := q.subs(x, nice)).is_number and compare(z, 0) == 0
        rounded = rounded or r.is_Float and not exact
        out.append(nice if exact else r)
    sols = Solutions([(v, s)] for s in sorted(out))
    sols.extra = ("Found numerically and rounded. " if rounded else "") + ("These are the ones closest to 0." if len(near_) > 6 else "There may be other solutions.")
    return sols


def fitting(e, v, found):
    """The solutions that contain letters, without those that do not solve the equation for any values of the letters, such as the wrong sign of a root."""
    keep, some = [], False
    for s in found:
        names_ = sorted((s.free_symbols | e.free_symbols) - {v}, key=str)
        if s.has(sp.Sum, sp.Integral, AppliedUndef) or any(isinstance(q, (Atom, Family, sp.Indexed, sp.IndexedBase)) or is_random(q) for q in names_) or e.has(sp.Sum, sp.Integral, AppliedUndef, sp.Derivative):
            keep.append(s)
            continue
        rng, good, bad = random.Random(17), 0, 0
        x = sp.Dummy(real=True)
        for t in range(24):
            known, point = {}, {}
            for i, q in enumerate(names_):
                known[q.name] = point[q] = draw(q, t, i, rng, known)
            if None in point.values():
                continue
            w = digits60(s.xreplace(point))
            if w is None or not okay(v, sp.Float(w, 40)):
                continue
            now = e.xreplace({**point, v: x})
            if now.has(sp.zoo, sp.nan, sp.oo):      # x/a at a = 0
                continue
            if is_root(reader(now, x), w):
                good += 1
            else:
                bad += 1
            if good + bad > 9:
                break
        if good or not bad:
            keep.append(s)
        some = some or good and bad
    return keep, some


def solve_square(e, v):
    """solve(∂L/∂σ² = 0, σ²)."""
    out = solve(e, v)
    if isinstance(out, Region):
        raise MathError(f"Solve this for ${tex(v)}$ instead.")
    new = Solutions()
    for s in out:
        s = [(sp.Symbol(tex(k) + "^{2}") if k == v else k, gathered(x**2) if k == v else x) for k, x in s]
        if s not in new:
            new.append(s)
    new.extra = out.extra
    return new


def solve(e, *vs):
    es = [e]
    while vs and isinstance(vs[0], Check):          # solve(x + y = 3, x - y = 1, x, y)
        es, vs = es + [vs[0]], vs[1:]
    if len(es) > 1:
        return system(es, vs)
    region = isinstance(e, Check) and e.rel not in ("=", "\\approx")
    if isinstance(e, Check):
        e.require()
        sides = [Flex(0) if not is_any(q) and q == 0 and any(map(is_any, e.sides)) else q for q in map(tidy, e.sides)]
        eqs = [add(a, b, -1) for a, b in zip(sides, sides[1:])]
    else:
        eqs = [e]
    if len(eqs) == len(vs) == 1 and isinstance(vs[0], Mat):
        return solve_vector(eqs[0], vs[0])
    if any(isinstance(q, (Mat, Flex, Ones)) for q in [*eqs, *vs]):
        raise MathError("I can solve for vectors only when their sizes are numbers.")
    eqs = [sp.sympify(x) for q in eqs for x in (list(q) if is_mat(q) else [q])]
    vs = [x for v in vs for x in (v if is_mat(v) else [v])]
    if not vs:
        free = sorted({s for q in eqs for s in q.free_symbols if isinstance(s, sp.Symbol) and not label(s)}, key=str)
        if len(free) != 1:
            raise MathError("Say what to solve for, as in solve(equation, x).")
        vs = free
    if not all((getattr(v, "is_Symbol", False) or isinstance(v, sp.Indexed)) and not isinstance(v, Atom) for v in vs):
        raise MathError("I can only solve for a name that has no value yet.")
    for q in eqs:
        for v in vs:
            visible(q, v, "solve")
    eqs = [q for q in (clean(grow(q) if q.has(sp.Sum) else q) for q in eqs) if q != 0]
    if not eqs and region and e.rel not in (r"\leq", r"\geq"):
        raise Finding("No value satisfies this: the two sides are always equal.")
    if not eqs:
        raise Finding("This holds for every value" + (" for which both sides are defined" if isinstance(e, Check) and e.where else "") + ", so there is nothing to solve.")
    v, params = vs[0], set().union(*[q.free_symbols for q in eqs]) - set(vs)
    if len(eqs) == len(vs) == 1 and not params:
        x, dom = sp.Dummy(v.name, real=True), domain(v)
        q = eqs[0].subs(v, x)
        TYPED.update(u.subs(v, x) for s in eqs[0].atoms(sp.sign) - steps(eqs[0]) for u in (s.args[0], -s.args[0]))
        whole = v.is_integer
        gone = cancelled([w for k, w in e.where if k == "least" and w.free_symbols == {v}], e.sides) if isinstance(e, Check) else []
        apart_ = [w for k, w in e.where if k == "nonzero" and w.has(v)] if isinstance(e, Check) else []
        lost = lambda s: any((p := digits60(w.subs(v, s))) is None or p < 0 for w in gone) or any((p := digits60(w.subs(v, s))) is None or abs(p) < 1e-40 for w in apart_)
        if region:
            rel = {"<": sp.Lt, ">": sp.Gt, r"\leq": sp.Le, r"\geq": sp.Ge, r"\neq": sp.Ne}[e.rel]
            line = sp.S.Reals if whole else dom
            if rel is sp.Ne:
                zeros = within(8, lambda: sp.solveset(q, x, line))
                got = (sp.Complement(line, zeros), None) if isinstance(zeros, (sp.FiniteSet, sp.sets.sets.EmptySet)) and not q.has(sp.sin, sp.cos, sp.tan) else None
            else:
                got = holding(q, [(rel, sp.Integer(0))], x, *((line.inf, line.sup) if line != sp.S.Reals else ()))
                got = got and (within(4, lambda: got[0].intersect(line), got[0]), got[1])
            if got is None:
                raise MathError("I have no reliable method for this inequality.")
            got, period = got
            if gone and (spans := spans_of(got)) is not None and (period or any(t is None or t < 0 for w in gone for r in [reader(w.subs(v, x), x)] for t in [r(z) for z in inner_points(spans)])):
                raise MathError(f"The root or logarithm of ${tex(gone[0])}$ cancels here, and with it the condition that ${tex(gone[0])}$ is not negative. Solve the inequality without the root or logarithm, and add the condition yourself.")
            holes = [within(3, lambda: sp.solveset(u, x, sp.S.Reals)) for w in apart_ for u in (w.subs(v, x), 1 / w.subs(v, x))]
            if any(not isinstance(h, (sp.FiniteSet, sp.sets.sets.EmptySet)) for h in holes):
                note("Values that make a denominator 0 are not left out here.")
            for h in holes:
                got = got - h if isinstance(h, sp.FiniteSet) else got
            if rel is sp.Ne:                        # √x ≠ 1 needs x to be at least 0
                roots = {(sp.Gt if w.is_Pow and w.exp.is_negative or isinstance(w, sp.log) else sp.Ge, w.args[0]) for s in e.sides for w in sp.sympify(s).subs(v, x).atoms(sp.Pow, sp.log)
                         if w.has(x) and (isinstance(w, sp.log) or w.exp.is_Rational and w.exp.q % 2 == 0 or not w.exp.is_Rational and w.base.has(x))}
                for r, w in sorted(roots, key=str):
                    where_ = holding(w, [(r, sp.Integer(0))], x)
                    if where_ is None or where_[1]:
                        raise MathError("I cannot tell where both sides are defined.")
                    got = got.intersect(where_[0])
            if whole:
                if period:
                    raise MathError("This set repeats without end, which is not supported for whole numbers.")
                got = within(4, lambda: got.intersect(dom), got)
                if got is sp.S.EmptySet:
                    raise MathError("No whole number satisfies this.")
                if isinstance(got, sp.FiniteSet):
                    return Solutions([(v, s)] for s in sorted(got))
            if period and dom != sp.S.Reals:
                raise MathError(f"This set repeats without end. Restrict ${v.name}$ to an interval first, as in ${v.name}\\in(0,2\\pi)$.")
            out = Region(v, got)
            out.extra = f"The same set shifted by any whole multiple of ${tex(period)}$ solves it too." if period else ""
            return out
        if (stretch := flat(q, x, dom)) is not None:
            for h in [within(3, lambda: sp.solveset(w.subs(v, x), x, sp.S.Reals)) for w in apart_]:
                stretch = stretch - h if isinstance(h, sp.FiniteSet) else stretch
            inside_ = lambda r: any(p.contains(sp.Float(r)) == True or any(abs(sp.N(c, 30) - r) < 1e-7 for c in (p.inf, p.sup) if c.is_finite) for p in (stretch.args if isinstance(stretch, sp.Union) else (stretch,)))
            alone = [r for r in by_search(q, x, dom) if not lost(r) and not inside_(r)]      # (x + 1) max(-x, 0) = 0 also holds at -1
            exact = [within(3, lambda: next((s for s in (sp.nsimplify(sp.Float(str(r), 25), rational=True, tolerance=1e-15), sp.nsimplify(sp.Float(str(r), 25), tolerance=1e-15)) if s.count_ops() < 12 and sp.simplify(q.subs(x, s)) == 0), None)) for r in alone]
            if None in exact:
                raise Finding(f"This holds on ${tex(stretch)}$ and also at " + ", ".join(f"${tex(v)}\\approx {tex(sp.Float(str(r), 8))}$" for r in alone) + ".")
            return Region(v, sp.Union(stretch, sp.FiniteSet(*exact)))
        got = within(8, lambda: sp.solveset(q, x, sp.S.Reals))
        inside = None if got is None else within(5, lambda: got.intersect(dom))
        at_ = reader(q, x)
        roots_ = [r for r in by_search(q, x, dom) if not lost(r)]
        jumps = [u for s in steps(q) | q.atoms(sp.Heaviside) for u in s.args[:1]]

        def jumped(s):
            """Is s a corner, where the derivative in this equation has no value?"""
            p = digits60(s)
            if p is None or not any((u := digits60(j.subs(x, s))) is not None and abs(u) < 1e-20 for j in jumps):
                return False
            with mpmath.workdps(60):
                near_ = [at_(p + h * (1 + abs(p))) for h in (mpmath.mpf(10)**-15, -mpmath.mpf(10)**-15)]
            return any(y is None or abs(y) > 1e-9 for y in near_)

        had, roots_ = roots_, [r for r in roots_ if not jumped(r)]
        if isinstance(inside, sp.FiniteSet):
            inside = sp.FiniteSet(*[s for s in inside if not jumped(s)])
        if len(had) > len(roots_) and not roots_ and not (isinstance(inside, sp.FiniteSet) and inside.args):
            raise Finding("I found no real solution. The derivative here changes its sign only at a corner, where it has no value.")
        with mpmath.workdps(60):
            if any((y := at_(mpmath.mpf(str(r)) + h)) is not None and abs(y) < 1e-45 for r in roots_ for h in (mpmath.mpf(10)**-7, -mpmath.mpf(10)**-7)):
                raise Finding(f"This holds on a whole interval near ${tex(sp.Float(str(roots_[0]), 5))}$, and I cannot tell where the interval ends.")
        if inside is not None and not isinstance(inside, sp.FiniteSet) and isinstance(got, sp.FiniteSet):
            inside = sp.FiniteSet(*[s for s in got if okay(v, s)])
        if isinstance(inside, sp.FiniteSet):        # ln(x - 1) must be a real number at a solution
            f = eqs_[0] if (eqs_ := [add(p, r, -1) for p, r in zip(e.sides, e.sides[1:])] if isinstance(e, Check) else []) else eqs[0]
            keep = [s for s in inside if not lost(s) and real_at([*e.sides] if isinstance(e, Check) else [f], v, s) and okay(v, s) and ((p := digits60(s)) is not None and is_root(at_, p))]
            if inside.args and not keep and not roots_:
                raise Finding("There is no real solution. The candidates make a side of the equation undefined." if q.is_algebraic_expr(x) else "I found no real solution. That is not a proof that none exists.")
            inside = sp.FiniteSet(*keep)
        if isinstance(inside, (sp.FiniteSet, sp.sets.sets.EmptySet)) and roots_ and (extra := [r for r in roots_ if not any(abs(sp.N(s, 30) - r) < 1e-7 * (1 + abs(r)) for s in inside)]):
            return found_by_search(v, x, q, [*inside, *extra])      # SymPy missed some
        if inside is sp.S.EmptySet:
            if not (q.is_rational_function(x) or got is sp.S.EmptySet and not q.has(sp.Abs, sp.sign) or got is not sp.S.EmptySet):
                raise Finding("I found no real solution. That is not a proof that none exists.")
            raise Finding("There is no real solution" + (f" with ${v.name}$ in the set you declared." if dom != sp.S.Reals and got is not sp.S.EmptySet else "."))
        if isinstance(inside, sp.FiniteSet):
            return Solutions([(v, s)] for s in sorted(inside, key=lambda s: float(s) if s.is_number else 0))
        if inside is not None and not inside.has(sp.ConditionSet) and inside.has(sp.ImageSet) and not inside.has(sp.Intersection):
            return Region(v, inside)
        if not region and not whole:
            try:
                found = within(8, lambda: [dict(s) for s in sp.solve(eqs, vs, dict=True)], [])
            except NotImplementedError:
                found = []
            good = [s for s in found if set(s) == {v} and not lost(s[v]) and okay(v, s[v]) and (p := digits60(s[v])) is not None and is_root(at_, p)]
            if not good and roots_:
                return found_by_search(v, x, q, roots_)
            if not good:
                raise Finding("I found no real solution. That is not a proof that none exists.")
            if good:
                out = Solutions([(v, s[v])] for s in good)
                out.extra = "" if eqs[0].is_polynomial(v) else "There may be other solutions."
                return out
        if whole:
            raise Finding(f"I found no solution with ${v.name}$ in the set you declared. That is not a proof that none exists.")
    if region:
        raise MathError("I can solve an inequality only when it contains one name.")
    p = sp.Poly(eqs[0], v) if len(eqs) == len(vs) == 1 and eqs[0].is_polynomial(v) else None
    if p is not None and p.degree() % 2 and p.degree() > 1 and all(m in (0, p.degree()) for m, in p.monoms()):
        c = p.LC()
        out = Solutions([[(v, root(-p.nth(0) / c, p.degree()))]])
        out.extra = "" if c.is_nonzero else "Special cases are not listed, such as a coefficient that is 0."
        return out
    try:
        found = sp.solve(eqs, vs, dict=True)
    except NotImplementedError:
        raise MathError("SymPy has no method for this equation.")
    good = []
    for s in found:
        if all(okay(k, x) for k, x in s.items()):
            good.append([(k, x) for k, x in s.items()])
    part = False
    if len(eqs) == len(vs) == 1 and all(len(s) == 1 for s in good):
        kept, part = fitting(eqs[0], v, [s[0][1] for s in good])
        if any(s.has(sp.I) for s in kept) and not all(s.has(sp.I) for s in kept):
            kept, part = [s for s in kept if not s.has(sp.I)], True
        good = [s for s in good if s[0][1] in kept]
    if not good:
        raise Finding("SymPy found no real solution. That is not a proof that none exists.")
    out = Solutions(good)
    leading = [sp.Poly(q, *vs).coeffs()[0] for q in eqs if q.is_polynomial(*vs)]
    out.extra = "This solves the equation for some values of the letters only." if part else "There may be other solutions." if len(leading) < len(eqs) or len(good) < len(found) and params else \
        "Special cases are not listed, such as a coefficient that is 0." if any(c.free_symbols and not c.is_nonzero for c in leading) or any(sp.denom(sp.together(x)).free_symbols for s in good for _, x in s) else ""
    return out


def system(es, vs):
    """Several equations for several numbers."""
    if any(q.rel != "=" for q in es) or any(is_any(s) for q in es for s in q.sides) or any(map(is_any, vs)):
        raise MathError("Several equations at once must be about numbers, and each needs an =.")
    for q in es:
        q.require()
    eqs = [q for q in (clean(grow(sp.sympify(a) - sp.sympify(b)) if (sp.sympify(a) - sp.sympify(b)).has(sp.Sum) else sp.sympify(a) - sp.sympify(b)) for e in es for a, b in zip(e.sides, e.sides[1:])) if q != 0]
    if not vs:
        vs = sorted({s for q in eqs for s in q.free_symbols if isinstance(s, sp.Symbol) and not label(s)}, key=str)
        if len(vs) != len(eqs):
            raise MathError("Say what to solve for by putting the names after the equations, as in solve(x + y = 3, x − y = 1, x, y).")
    vs = [sp.sympify(v) for v in vs]
    if not all((v.is_Symbol or isinstance(v, sp.Indexed)) and not isinstance(v, Atom) for v in vs):
        raise MathError("After the equations I expect names that have no value yet.")
    for q in eqs:
        for v in vs:
            visible(q, v, "solve")
    found = within(12, lambda: sp.solve(eqs, vs, dict=True), None)
    if found is None:
        raise MathError("SymPy has no method for these equations.")
    good = [s for s in found if all(okay(k, x) for k, x in s.items())]
    if not good:
        raise Finding("SymPy found no real solution. That is not a proof that none exists.")
    out = Solutions([(v, shorter(s.get(v, v))) for v in vs] for s in good)
    out.extra = "Special cases are not listed, such as a coefficient that is 0." if any(sp.denom(sp.together(x)).free_symbols for s in good for x in s.values()) else "" if all(q.is_polynomial(*vs) for q in eqs) else "There may be other solutions."
    return out


def okay(v, x):
    """Can the name v have the value x?"""
    if type(v) is sp.Symbol and v.is_real is None:  # ℂ
        return not x.has(sp.zoo, sp.nan, sp.oo, -sp.oo)
    if x.is_number:
        if x.is_real is False or x.is_real is None and not x.is_infinite and digits60(x) is None:
            return False
        p = digits60(x) if not x.is_infinite else None
        side = lambda c: compare(x, c) if (s := compare(x, c)) is not None or p is None else compare(sp.Float(p, 50), c)
        if v.is_positive and side(0) in (0, -1) or v.is_nonnegative and side(0) == -1 or v.is_negative and side(0) in (0, 1) or v.is_nonpositive and side(0) == 1:
            return False
        if v.is_integer and x.is_integer is not True:
            return x.is_integer is not False and (p := digits60(x)) is not None and compare(x, sp.Integer(int(mpmath.nint(p)))) == 0
        dom = domain(v) if isinstance(v, sp.Symbol) else sp.S.Reals
        if isinstance(dom, sp.Interval) and dom.is_Interval and x.is_finite is not False:
            a, b = side(dom.start) if dom.start.is_finite else 1, side(dom.end) if dom.end.is_finite else -1
            return not (a == -1 or a == 0 and dom.left_open or b == 1 or b == 0 and dom.right_open)
        return dom == sp.S.Reals or dom.contains(x) != sp.false
    if x.is_real is False or x.has(sp.zoo, sp.nan) or v.is_positive and x.is_nonpositive or v.is_negative and x.is_nonnegative:
        return False
    if x.is_real and not (v.is_positive or v.is_negative):
        return True
    rng, seen = random.Random(3), []                # the formula has names in it: look at a few values
    for t in range(14):
        got = within(2, lambda: example([x], t, rng))
        q = got and within(1, lambda: sp.N(got[2][0], 15))
        if q is not None and q is not False and q.is_number and not q.has(sp.nan, sp.zoo, sp.oo, -sp.oo):
            real = abs(sp.im(q)) < 1e-9 and not (abs(q) < 1e-9 and x.has(sp.I))      # one of the six solutions of x⁶ = a is real only at a = 0
            seen.append(bool(real and (not v.is_positive or sp.re(q) > 0) and (not v.is_negative or sp.re(q) < 0)))
    return any(seen) or not seen


def whole_sample(e, x):
    """x_1 = 2 cannot be put into Σ x_i, where x_1 is one of many."""
    if isinstance(e, sp.Basic) and any(item_index(x.name, s.base.label.name, len(s.indices)) is not None for s in items_of(e)):
        raise MathError(f"${tex(x)}$ is one of the terms of a sum here, and I cannot replace a single term.")


def beyond(x, v):
    """Refuse a value outside the set that x is declared to be in. True for an end point that is not in the set."""
    v = sp.sympify(v)
    if not isinstance(v, sp.Expr) or not v.is_number or not isinstance(x, sp.Symbol) or v.is_finite is False or okay(x, v):
        return False
    s = domain(x)
    if isinstance(s, sp.Interval) and any(e.is_finite and compare(v, e) == 0 for e in (s.start, s.end)):
        return True
    raise MathError(f"${tex(x)}$ is declared to be {kind_of(x)}, so it cannot be ${tex(v)}$ here. Declare it again without that restriction, as in ${tex(x)}\\in\\mathbb{{R}}$, and put the formula below that.")


def subs(e, *pairs):
    new = {}
    for p in pairs:
        if not isinstance(p, Check) or p.rel != "=" or len(p.sides) != 2:
            raise MathError("Write each substitution as an equation, as in subs(x², x = 3).")
        a, b = p.sides
        if is_mat(a):
            if not is_mat(b) or a.shape != b.shape:
                raise MathError(fail(a, b))
            new.update({x.name if x.is_Symbol else "": y for x, y in zip(a, b)})
        elif letter_of(a):
            new[letter_of(a).name] = b
        elif isinstance(a, sp.Symbol):
            whole_sample(e, a)
            beyond(a, b)
            new[a.name] = b
        else:
            raise MathError("The left side of a substitution must be a name without a value, as in subs(x², x = 3).")
    if "" in new:
        raise MathError("The left side of a substitution must be a name without a value, as in subs(x², x = 3).")
    return at(e, new)


def fromto(e, x, a, b):
    """[F]_a^b: F at b minus F at a. Where F has no value there, such as at infinity, its limit from inside."""
    out = []
    whole_sample(e, x)
    for v, side in ((b, "-" if (b - a).is_negative is not True else "+"), (a, "+" if (b - a).is_negative is not True else "-")):
        w = None if v.is_infinite or beyond(x, v) else at(e, {x.name: v})
        if w is None or w.has(sp.nan, sp.zoo, sp.oo, -sp.oo):
            w = limit(lambda u: at(e, {x.name: u}), x.name, v, side)
        if w.has(sp.nan, sp.zoo, sp.oo, -sp.oo, sp.Limit, sp.AccumBounds):
            raise MathError(f"This has no finite value at ${tex(x)}={tex(v)}$.")
        out.append(w)
    return out[0] - out[1]


# ---------------------------------------------------------------- deciding whether two sides agree
def as_integral(q):
    """E[g(X)] as an integral, when the distribution of X has a density without names in it."""
    if not isinstance(q, Atom) or q.kind != "E":
        return None
    xs = randoms(q.word[0])
    x = next(iter(xs)) if len(xs) == 1 else None
    if x is None or isinstance(x, Cond) or lawof(x)[0] not in ("normal", "exponential", "gamma", "uniform", "beta") or any(p.free_symbols for p in lawof(x)[1:]) or q.word[0].free_symbols - {x} - getattr(x, "free_symbols", set()):
        return None
    y = sp.Dummy("y", real=True)
    lo, hi, pdf = density(lawof(x)[0], lawof(x)[1:], y)
    return sp.Integral(q.word[0].xreplace({x: y}) * pdf, (y, lo, hi))


def numeric_integrals(e):
    """(value, error bound) for a number with integrals in it that SymPy could not find."""
    e = e.xreplace({q: w for q in e.free_symbols if (w := as_integral(q)) is not None})
    new, err = {}, sp.Integer(0)
    for q in e.atoms(sp.Integral):
        if len(q.limits) != 1 or len(q.limits[0]) != 3 or q.function.has(sp.Integral):
            return None
        got = within(4, lambda: quadrature(q.function, *q.limits[0]))
        if got is None or not mpmath.isfinite(got[0]) or got[0].imag or got[1] > 1e-9 * (1 + abs(got[0])):
            return None
        new[q], err = sp.Float(str(got[0].real), 25), err + sp.Float(str(max(got[1], mpmath.mpf(10)**-14 * (1 + abs(got[0])))), 25)
    v = number(e.xreplace(new))
    k = max([sp.Abs(sp.N(e.xreplace({**new, q: new[q] + 1}) - e.xreplace(new), 15)) for q in new] + [1])
    return v and (v[0], v[1] + 100 * k * err)


def number(e):
    """(value, error bound) for a real number, or None when it cannot be computed reliably."""
    e = sp.sympify(e)
    if e.is_Rational:
        return sp.Float(e, 40), sp.Integer(0)
    if e.is_number and e.has(sp.Integral) and not e.has(sp.Sum, sp.Product, sp.Limit, sp.Piecewise, Constant):
        return numeric_integrals(e)
    if not e.is_number or e.has(sp.oo, sp.zoo, sp.nan, sp.Integral, sp.Sum, sp.Product, sp.Limit, sp.Piecewise, Constant):
        return None
    re_, im_, a, b = evalf(e, 140, {"maxprec": 900 if e.has(sp.gamma, sp.factorial, sp.binomial, sp.loggamma, sp.polygamma, sp.erf, sp.uppergamma, sp.lowergamma, sp.hyper, sp.zeta, Phi) else 6000})      # these are slow to many digits
    if im_ is not None and im_[1] and im_[2] + im_[3] > -200:
        return None
    if re_ is None or re_[1] == 0:
        return sp.Integer(0), sp.Integer(0)
    v = sp.Float._new(re_, 140)
    return v, sp.Abs(v) * sp.Integer(2)**-int(min(a, 400)) if a > 0 else sp.Integer(2)**(re_[2] + re_[3] + 2)


def sure_sign(e):
    """1 or -1 when interval arithmetic proves the sign of e, None when it cannot, and "?" when e has a function it does not know."""
    unary = {sp.exp: iv.exp, sp.log: iv.log, sp.sin: iv.sin, sp.cos: iv.cos, sp.tan: iv.tan}

    def go(x):
        if x.is_Rational:
            return iv.mpf(int(x.p)) / int(x.q)
        if x.is_Float:
            return iv.mpf(x._to_mpmath(x._prec))
        if x is sp.pi or x is sp.E:
            return +iv.pi if x is sp.pi else +iv.e
        if x.is_Add or x.is_Mul:
            vs = [go(a) for a in x.args]
            return functools.reduce(lambda u, v: u + v if x.is_Add else u * v, vs)
        if x.func in unary:
            v = go(x.args[0])
            if x.func is sp.log and not v.a > 0 or x.func is sp.tan and iv.cos(v).a <= 0 <= iv.cos(v).b:
                raise ZeroDivisionError
            return unary[x.func](v)
        if x.is_Pow:
            b = go(x.base)
            if x.exp.is_Integer:
                if x.exp < 0 and b.a <= 0 <= b.b:
                    raise ZeroDivisionError
                return b ** int(x.exp) if x.exp > 0 else 1 / b ** int(-x.exp)
            if not b.a > 0:
                raise ZeroDivisionError
            return iv.exp(go(x.exp) * iv.log(b))
        if isinstance(x, sp.Abs):
            return abs(go(x.args[0]))
        raise NotImplementedError
    old = iv.prec
    try:
        for bits in (200, 1200, 8000):
            iv.prec = bits
            try:
                v = go(e)
            except ZeroDivisionError:
                continue
            if v.a > 0 or v.b < 0:
                return 1 if v.a > 0 else -1
        return None
    except (NotImplementedError, OverflowError, ValueError, TypeError):
        return "?"
    finally:
        iv.prec = old


def compare(a, b):
    """-1, 0, or 1 when the order of two numbers is certain ('0' means equal as far as can be seen), else None."""
    a, b = sp.sympify(a), sp.sympify(b)
    if (a - b).is_Rational:
        return int(sp.sign(a - b))
    x, y, d = number(a), number(b), number(a - b)
    if x is None or y is None or d is None:
        return None
    scale = 1 + abs(x[0]) + abs(y[0])
    if abs(d[0]) > 4 * d[1] and abs(d[0]) > scale * sp.Float("1e-25"):
        s = sure_sign(a - b)                        # SymPy's evalf can lose a term without a warning, as in 1 - 1/(1 + e^(-2500))
        if s != "?":
            return s
        slack = 8 * (x[1] + y[1] + d[1]) + scale * sp.Float("1e-30")
        return None if abs(x[0] - y[0] - d[0]) > slack else 1 if d[0] > 0 else -1
    return 0 if abs(d[0]) + d[1] < scale * sp.Float("1e-20") else None


NICE = [2, 3, 5, 1, 4, 7, 6, 8, 9, 10]


NEAR = {7: (1, 1000), 8: (999, 1000), 9: (1, 2)}      # where in an interval attempts 7 to 9 look


WIDE = []                                           # not empty while a claim without sums is tested, where large whole numbers cost nothing


SMALL = []                                          # not empty after attempts at which a logarithm or a root had no value


def draw(s, t, i, rng, known):
    """A value for the name s on attempt t. Early attempts use small whole numbers, which are easier to read."""
    if isinstance(s, Random):                       # a value that this distribution can produce
        kind, *ps = s.law
        ps = [fill(p, known) for p in ps] if kind != "unknown" else []
        if kind in ("uniform", "binomial") and not all(p.is_number for p in ps):
            return None
        s = {"bernoulli": lambda: None, "binomial": lambda: None, "poisson": lambda: sp.Dummy(integer=True, nonnegative=True), "exponential": lambda: sp.Dummy(positive=True), "gamma": lambda: sp.Dummy(positive=True),
             "beta": lambda: between("u", 0, 1), "uniform": lambda: between("u", *ps)}.get(kind, lambda: sp.Dummy(real=True))()
        if s is None:
            return sp.Integer((t + i) % 2 if kind == "bernoulli" else rng.randint(0, int(ps[0])))
    if isinstance(s, Ranged):
        lo, hi = (fill(x, known) for x in s.dom[:2])
        if not (lo.is_number and hi.is_number):
            return None
        if not lo < hi:
            return None
        ends = [x for x, e in ((lo, s.dom[2][0]), (hi, s.dom[2][1])) if e in "[]"]
        if ends and t in (1, 2):
            return ends[(t + i) % len(ends)]
        if lo.is_infinite or hi.is_infinite:
            r = [sp.Rational(1, 1000), sp.Integer(1000), sp.Integer(50)][t - 7] if t in NEAR else sp.Rational(rng.randint(1, 30), rng.randint(1, 6))
            return lo + r if hi.is_infinite and not lo.is_infinite else hi - r if not hi.is_infinite else r
        return lo + (hi - lo) * sp.Rational(*[(1, 2), (1, 3), (1, 4), (2, 3), (3, 4)][(t + i) % 5] if t < 5 else NEAR[t] if t in NEAR else (rng.randint(1, 39), 40))
    if s.is_integer:
        if t in NEAR and WIDE:
            return sp.Integer([20, 7, 100][t - 7]) * (-1 if not s.is_nonnegative and rng.random() < 0.5 else 1)
        if s.is_positive:
            return sp.Integer([2, 1, 3, 2, 1, 4][(t + i) % 6] if t < 2 else rng.randint(1, 3))
        return sp.Integer([2, 1, 3, 4, 0, 5, 6][(t + i) % 7]) * (-1 if not s.is_nonnegative and t % 3 == 2 else 1)
    if SMALL and not s.is_negative and not s.is_nonpositive:
        return sp.Rational(rng.randint(1, 19), 20) if rng.random() < 0.7 else sp.Rational(rng.randint(4, 12), 4)
    if t == 4 or t == 3 and i == 0:
        v = sp.Integer(0 if not (s.is_positive or s.is_negative) else 1)
    elif t < 6:
        v = sp.Integer(NICE[(t + i) % len(NICE)])
    elif t in NEAR:                                 # an inequality can fail only near 0 or far from it
        v = [sp.Rational(1, 1000), sp.Rational(1, 2), sp.Integer(50)][t - 7]
    else:
        v = sp.Rational(rng.randint(1, 40), rng.randint(2, 9))
    if s.is_positive or s.is_nonnegative:
        return v
    if s.is_negative or s.is_nonpositive:
        return -v
    return v * (-1 if t % 3 == 1 and i % 2 == 0 or t % 3 == 2 and (i % 2 or t > 6) else 1)


def letters(x):
    """Letters of unspecified size anywhere in x."""
    out = set()
    if isinstance(x, Letter):
        return set().union(*[letters(y) for y in x.node[1:]], {x._replace(t=False, node=None)} if is_rand(x) else ()) if x.node else {x._replace(t=False, inv=False)}
    if isinstance(x, Mat):
        for k, w in x.list():
            out |= letters(k).union(*[letters(l) for l in w])
    elif isinstance(x, sp.Basic):
        for s in x.free_symbols:
            if isinstance(s, Atom):
                out |= set().union(*[letters(l) for l in s.word])
    return out


def loose(x):
    """Plain names in x that still need a value."""
    if is_mat(x):
        return set().union(*[loose(e) for e in x])
    if isinstance(x, Mat):
        return set().union(loose(x.r), loose(x.c), *[loose(k) for _, k in ((w, k) for k, w in x.list())], *[loose(l) for _, w in x.list() for l in w])
    if isinstance(x, Letter):
        return set().union(loose(x.r), loose(x.c), *[loose(y) for y in (x.node or ())[1:]])
    if isinstance(x, Flex):
        return loose(x.k)
    if isinstance(x, sp.Basic):
        out = set()
        for s in x.free_symbols:
            if isinstance(s, Atom):
                inside = set().union(*[loose(l) for l in s.word])
                out |= {x for x in inside if not isinstance(x, Random)} if s.kind == "E" else inside
            elif isinstance(s, sp.Symbol) and not label(s):
                out.add(s)
                if isinstance(s, Ranged):
                    out |= loose(s.dom[0]) | loose(s.dom[1])
        return out
    return set()


def within_letters(x, g):
    """x with g applied to the expressions in the entries of its vectors."""
    if isinstance(x, Mat):
        out = zero(x.r, x.c)
        for k, w in x.list():
            m = [with_values(l, g(l.node[1]), [within_letters(q, g) for q in l.node[2:]]) if l.node and l.node[0] in ("each", "diag") else Mat(l.r, l.c, {(l._replace(t=False),): sp.Integer(1)}) for l in w]
            m = [T(q) if l.t else q for q, l in zip(m, w)]
            out = add(out, mul(within_letters(k, g), tidy_product(m) if m else eye(sp.Integer(1), x.r, x.c)))
        return out
    if not isinstance(x, sp.Basic):
        return x
    new = {a: tidy(within_letters(Mat(1, 1, {a.word: sp.Integer(1)}), g)) for a in x.free_symbols if isinstance(a, Atom) and a.kind == "inner" and any(l.node and l.node[0] == "each" for l in a.word)}
    return g(x.xreplace(new))


def functions(x):
    if isinstance(x, Letter):
        return {k: v for q in (x.node or ())[1:] for k, v in functions(q).items()}
    if isinstance(x, Mat):
        return {k: v for c, w in x.list() for q in (c, *w) for k, v in functions(q).items()}
    if not hasattr(x, "atoms"):
        return {}
    out = {f.func: len(f.args) for f in x.atoms(AppliedUndef)}
    for s in x.free_symbols:                        # also inside E[f(X)]
        if isinstance(s, Atom) and s.kind == "E" or isinstance(s, Cond):
            out.update(functions(s.word[0] if isinstance(s, Atom) else s.law[1]))
        elif isinstance(s, Atom):
            for l in s.word:
                out.update(functions(l))
    return out


def concrete(e, funs):
    """Replace unknown functions by given formulas, also inside f'(g(x)), which SymPy writes as a derivative with respect to g(x)."""
    if isinstance(e, Atom) and e.kind == "E" and functions(e):
        return expect(concrete(e.word[0], funs), e.word[1])
    if isinstance(e, Cond) and functions(e):
        return expect(concrete(e.law[1], funs), e.apart, on=e.law[2:])
    if isinstance(e, AppliedUndef):
        us, f = funs[e.func]
        return f.subs(dict(zip(us, [concrete(a, funs) for a in e.args])), simultaneous=True)
    if isinstance(e, sp.Derivative) and isinstance(e.expr, AppliedUndef) and any(v in e.expr.args for v, _ in e.variable_count):
        us, f = funs[e.expr.func]
        for v, n in e.variable_count:
            if v in e.expr.args:
                f = f.diff(us[e.expr.args.index(v)], n)
        return f.subs(dict(zip(us, [concrete(a, funs) for a in e.expr.args])), simultaneous=True)
    return e.func(*[concrete(a, funs) for a in e.args]) if e.args else e


def ranges(sides):
    """{name: [(lo, hi)]} for the free subscripts in a claim: k in x_k runs over the same numbers as i in a sum of x_i, or over the entries of x."""
    es = [q for x in sides for q in (x if is_mat(x) else [x]) if isinstance(q, sp.Basic)]
    known, out = {}, {}
    for l in set().union(*[letters(x) for x in sides]):
        known[l.plain, 0], known[l.plain, 1] = [(sp.Integer(1), l.r if l.c == 1 or rank(l) == 2 else l.c)], [(sp.Integer(1), l.c)]
    for e in es:
        for s in e.atoms(sp.Sum, sp.Product):
            for v, lo, hi in s.limits:
                for x in s.function.atoms(sp.Indexed):
                    for p, i in enumerate(x.indices):
                        if i == v:
                            known.setdefault((x.base.label.name, p), []).append((lo, hi))
    for e in es:
        for x in items_of(e):
            for p, i in enumerate(x.indices):
                if isinstance(i, sp.Symbol):
                    out.setdefault(i.name, set()).update(known.get((x.base.label.name, p), ()))
    return out


PIN = {}                                            # values that a test point has to use. "0" is there when all vectors are 0


def example(sides, t, rng, equal=()):
    """The sides with every name replaced by a value. Returns (point, functions, sides) or None."""
    point, funs, shown = {}, {}, {}
    tied, inside = {x.name for x in mixed(sides) if isinstance(x, sp.Symbol)}, ranges(sides)
    for _ in range(6):
        for f, n in sorted({k: v for s in sides for k, v in functions(s).items()}.items(), key=str):
            if f not in funs:
                us = [sp.Symbol(u, real=True) for u in ("u", "v", "w", "z")[:n]]
                c = [rng.randint(1, 3) for _ in range(4)]
                funs[f] = (us, sum((c[i] * u**(2 - (i + t) % 2) for i, u in enumerate(us)), sp.Integer(c[3])) + c[2] * sp.prod(us) * (t % 2))
        if funs:
            g = lambda e: concrete(e, funs).doit() if isinstance(e, sp.Basic) else e
            sides = [s.applyfunc(g) if is_mat(s) else within_letters(s, g) for s in sides]
        blocks = sorted({l for x in sides for l in letters(x) if l.name not in point}, key=lambda l: l.name)
        dims_ = {s.name for l in blocks for d in (l.r, l.c) for s in d.free_symbols}
        free = sorted({s for x in sides for s in loose(x) if s.name not in point and s.name not in tied and not any(entry_of(s, l) for l in blocks)}, key=lambda s: (s.name not in dims_, not s.is_integer, isinstance(s, Ranged) and bool(loose(s.dom[0]) | loose(s.dom[1])), s.name))
        if not free and not blocks:
            atoms = {a for x in sides for a in (x.atoms(Atom) if isinstance(x, sp.Basic) else ()) if a.kind == "E"}
            if tied:
                rows = grid(mixed(sides), atoms, rng, 2 if t < 12 else 3) if mixed(sides) else None
                if rows is None or any(is_mat(x) for x in sides):
                    return None
                row = rows[t % len(rows)][0]
                m = {a: sp.Add(*[p * in_row(a.word[0], r, rows) for r, p in rows]) for a in atoms}
                shown["#"] = (sorted(row, key=str), rows)
                shown.update({x: in_row(x, row, rows) for x in sorted(set().union(*[randoms(e) for e in sides]), key=lambda x: (isinstance(x, Cond), str(x)))})
                sides = [in_row(x.xreplace(m), row, rows) if isinstance(x, sp.Basic) else x for x in sides]
                return shown, funs, sides
            if atoms:
                table = tables(atoms, rng)
                if table is None:
                    return None
                vs, rows = table
                m = {a: sp.Add(*[p * a.word[0].subs(q, simultaneous=True) for q, p in rows]) for a in atoms}
                shown["#"] = (vs, rows)
                sides = [x.xreplace(m) for x in sides]
            return shown, funs, sides
        new = {}
        for name, size, kind in sorted({s.whole for s in free if isinstance(s, Entry)}):
            m = gram(Matrix(size, size, [rng.randint(-2, 3) for _ in range(size * size)]), kind)
            for i, j in itertools.combinations_with_replacement(range(size), 2):
                s = item_name(name, [i + 1, j + 1] if size > 1 else [1])
                new[s] = point[s] = m[i, j]
                shown[next((q for q in free if q.name == s), sp.Symbol(s))] = m[i, j]
        free = [s for s in free if s.name not in new]
        later = [q.function.base.label.name for l in sides[len(sides) - 2 * len(equal)::2] for q in l.atoms(sp.Sum) if isinstance(q.function, sp.Indexed)] if equal else []
        if any(item_index(s.name, f, 1) is None for s in free for f in later):       # π_1 waits until the number of π_k is known
            free = [s for s in free if all(item_index(s.name, f, 1) is None for f in later)]
        for i, s in enumerate(free):
            v = sp.Integer(max([2 + (t + i) % 2] + [q for x in sides for y in loose(x) for l in blocks if entry_of(y, l) for q, d in zip(item_index(y.name, l.plain, rank(l)), (l.r, l.c) if rank(l) == 2 else (l.r if l.c == 1 else l.c,)) if d == s])) if s.name in dims_ else draw(s, t, i, rng, point)
            if v is None:
                return None
            v = PIN[s.name] if s.name in PIN and okay(s, PIN[s.name]) else v
            new[s.name] = point[s.name] = shown[s] = v
        for (kind, _, _), l, c in zip(equal, sides[len(sides) - 2 * len(equal)::2], sides[len(sides) - 2 * len(equal) + 1::2]):       # Σ π_k = 1
            vs = sorted((s for s in free if s in l.free_symbols), key=lambda s: s.name) if not l.has(sp.Sum) else []
            if vs and not any(isinstance(s, Atom) for s in l.free_symbols):
                left = fill(c, point) - fill(l, {**point, **{s.name: sp.Integer(0) for s in vs}})
                got = level([new[s.name] for s in vs], kind, left, all(s.is_nonnegative for s in vs), rng)
                if got is None:
                    return None
                for s, v in zip(vs, got):
                    new[s.name] = point[s.name] = shown[s] = v
        for s in free:                              # a subscript stays among the numbers that the sums use
            for lo, hi in inside.get(s.name, ()):
                lo, hi = fill(lo, point), fill(hi, point)
                if lo.is_Integer and hi.is_Integer:
                    if hi < lo:
                        return None
                    if not lo <= new[s.name] <= hi:
                        new[s.name] = point[s.name] = shown[s] = lo + (new[s.name] - lo) % (hi - lo + 1)
        for l in blocks:
            r, c = (fill(x, point) for x in (l.r, l.c))
            if not (r.is_Integer and c.is_Integer):
                return None
            m = Matrix(int(r), int(c), [0 if "0" in PIN and c == 1 else rng.randint(-3, 4) or 1 for _ in range(int(r * c))])
            m = m / 2 if t in (7, 8) else m         # v <= v² holds for whole numbers only
            m = SPECIAL[l.name](int(r), int(c)) if l.name in SPECIAL else gram(m, l.sym) if l.sym in ("definite", "semidefinite") else tidy(Matrix(m + m.T) if l.sym else m)
            if l.sign:
                m = m.applyfunc(lambda x: abs(x) or sp.Integer(1))
            for (kind, q, _), c in zip(equal, sides[len(sides) - 2 * len(equal) + 1::2]):
                if isinstance(q, Atom) and l.name not in SPECIAL and any(w.name == l.name for w in q.word):
                    got = level(list(m), kind, fill(c, {**point, **new}), bool(l.sign), rng)
                    if got is None:
                        return None
                    m = Matrix(m.rows, m.cols, got)
            point[l.name] = m
            new.update(entries(l.name, l.plain, m))
            if l.name not in SPECIAL:
                shown[l.name] = m
        try:
            sides = [at(x, new) for x in sides]
        except MathError:                           # such as a singular matrix in an inverse
            return None
    return None


def demands(x):
    """Subexpressions that must be nonnegative or positive for x to be a real number."""
    out = set()
    for e in (x if is_mat(x) else [x]):
        for s in sp.preorder_traversal(e) if isinstance(e, sp.Basic) else ():
            if isinstance(s, sp.log):
                out.add((s.args[0], True))
            elif isinstance(s, (sp.asin, sp.acos)):
                out |= {(1 - s.args[0], False), (1 + s.args[0], False)}
            elif s.is_Pow and not s.exp.is_integer and s.base != sp.E:
                out.add((s.base, False))
    return out


def defined(sides):
    """Are all the pieces real numbers here?"""
    if any(isinstance(x, sp.Basic) and x.has(sp.I) for x in sides):
        return True
    for x in sides:
        for e, strict in demands(x):
            v = compare(e, 0) if e.is_number else None
            if v is None or v < 0 or strict and v == 0:
                return False
    return True


def level_points(d):
    """Points {name: value} at which d, a formula in one or two names, is 0."""
    d = sp.sympify(d)
    names_ = sorted((q for q in d.free_symbols if type(q) is sp.Symbol), key=str)
    if is_any(d) or not 0 < len(names_) < 3 or len(names_) != len(d.free_symbols) or d.atoms(sp.Sum, sp.Product, sp.Integral, AppliedUndef):
        return []
    x, more = names_[0], {q.name: sp.Integer(2) for q in names_[1:]}
    return [{x.name: r, **more} for r in sp.solve(d.subs({q: 2 for q in names_[1:]}), x) if r.is_Rational][:2]


def multiple(a, b):
    """Says so when the left side is -1, 2, or 1/2 times the right side, which are the most common slips."""
    if isinstance(a, (Flex, Ones)) or isinstance(b, (Flex, Ones)) or is_any(a) != is_any(b) or is_any(a) and a.shape != b.shape:
        return None
    if not is_any(b) and sp.sympify(b).is_number and sp.sympify(a).is_number:
        return None
    for r, words in ((-1, "The two sides have opposite signs and are otherwise equal."), (2, "The left side is 2 times the right side."), (sp.Rational(1, 2), "The left side is half of the right side."),
                     (-2, "The left side is -2 times the right side."), (-sp.Rational(1, 2), "The left side is -1/2 times the right side.")):
        d = add(a, mul(r, b), -1)
        if (all(within(1, lambda: sp.simplify(q), q) == 0 for q in d) if is_mat(d) else not d.terms if isinstance(d, Mat) else grow(d) == 0 or d.count_ops() < 300 and within(1, lambda: sp.simplify(d), d) == 0):
            return words
    return None


class Check:
    """A statement such as a = b, and whether it holds wherever both sides are defined."""
    def __init__(self, *sides, rel="=", digits=None, given=(), where=(), equal=(), after=None):
        self.after = after                              # the line that this one continues, and its number
        self.equal = [(k, sp.sympify(scalar(a, "This")), sp.sympify(scalar(b, "This"))) for k, a, b in equal]       # sums that a line above fixes, as in 1ᵀy := 1
        taken = [("least", q) for q in dict.fromkeys(ASSUMED) if not q.has(sp.Dummy, Atom)]       # the notes of this line, such as k ≤ n
        ASSUMED.clear()
        self.where = taken + [w if isinstance(w, tuple) else ("least", sp.sympify(w)) for w in where]      # must be at least 0 (or not 0, ...) for the definitions behind this to make sense
        self.given = [sp.sympify(g) for g in given]     # numbers that must be positive, such as the variance 1 - r²
        self.sides, self.rel = [tidy(s) if is_any(s) else sp.sympify(s) for s in sides], rel
        self.rels = list(rel) if isinstance(rel, list) else [rel] * (len(sides) - 1)
        self.digits = digits or [None] * (len(sides) - 1)

    def require(self):
        for a, b in zip(self.sides, self.sides[1:]):
            fit(a, b)

    def verdicts(self):
        out = [verdict(a, b, r, d, self.given, self.where, self.equal) for a, b, r, d in zip(self.sides, self.sides[1:], self.rels, self.digits)]
        if len(out) == 1 and out[0]["status"] == "false" and self.rel == "=":
            slip = within(9, self.slip)
            more = [q for q in (slip, within(3, lambda: multiple(*fit(*self.sides))), within(6, self.meant_unit)) if q]
            if slip:
                out[0]["slip"] = slip
            if more:
                out[0]["more"] = " ".join(more)
        return out

    def meant_unit(self):
        """A line that fails because its i is a variable, and holds when i is the imaginary unit."""
        i = sp.Symbol("i", real=True)
        put = lambda x: x.applyfunc(put) if is_mat(x) else sp.sympify(x).subs(i, sp.I)
        sides = [put(x) for x in self.sides if is_mat(x) or not is_any(x)]
        if len(sides) == 2 and any(i in x.free_symbols for x in self.sides) and not any(i in sp.sympify(q[1]).free_symbols for q in self.where if not is_any(q[1])) and verdict(*sides, "=", None, self.given, self.where, self.equal)["status"] == "true":
            return "Here $i$ is a variable. For the imaginary unit, type ii."

    def slip(self):
        """After a wrong step in a chain, a right one differs from the wrong line but still equals the line before it."""
        node, wrong = self.after or (None, None)
        while isinstance(node, Check) and node.rel == "=" and len(node.sides) == 2:
            if verdict(*node.sides, "=", None, node.given, node.where, node.equal)["status"] == "false":
                right = node.after[1] if node.after else None
                if verdict(node.sides[0], self.sides[-1], "=", None, self.given, [*self.where, *node.where], self.equal)["status"] == "true":
                    return f"The mistake is in line {wrong}. This line does equal " + (f"line {right}." if right else f"the left side of line {wrong}.")
            node, wrong = node.after or (None, None)

    def latex(self):
        return tex(self.sides[0]) + "".join(f" {r} {tex(s)}" for r, s in zip(self.rels, self.sides[1:]))

    def _repr_latex_(self):
        said = {"true": "True", "false": "Not always true:", "open": "Not proved"}
        out = with_letters("$" + self.latex() + "$")
        for v in self.verdicts():
            out += "<br>" + said[v["status"]] + (f" ${v['tex']}$" if v.get("tex") else " " + v.get("note", "")) + (" " + v["more"] if v.get("more") else "")
        return out


def fit(a, b):
    """Give 0, 1, and I the size of the other side."""
    a, b = like(a, b)
    if isinstance(a, Ones) and isinstance(b, Ones) and a.t == b.t:
        return a.k, b.k
    if is_any(b) and not isinstance(b, Flex):
        if isinstance(a, Flex):
            a = eye(a.k, *b.shape)
        elif not is_any(a) and a == 0:
            a = zero(*b.shape)
    if is_any(a) and not isinstance(a, Flex):
        if isinstance(b, Flex):
            b = eye(b.k, *a.shape)
        elif not is_any(b) and b == 0:
            b = zero(*a.shape)
    return a, b


HOLDS = {"=": lambda s: s == 0, "<": lambda s: s < 0, ">": lambda s: s > 0, r"\leq": lambda s: s <= 0, r"\geq": lambda s: s >= 0, r"\neq": lambda s: s != 0}
IS_NOT = {"=": "is not", "<": "is not less than", ">": "is not greater than", r"\leq": "is greater than", r"\geq": "is less than", r"\neq": "equals"}


def nonzero(e):
    return "nonzero", sp.sympify(e)


def regular(m):
    """For a claim about the inverse of m."""
    return ("nonzero", sp.sympify(m)) if not is_any(m) else ("regular", m)


def semidefinite(m):
    """For a claim about random vectors with the covariance matrix m."""
    return ("least", sp.sympify(m)) if not is_any(m) else ("least", m.k) if isinstance(m, Flex) else ("semidefinite", m)


def kept_in(a, b, where):
    """a and b with names that carry what the conditions say: Σ is positive semidefinite, and ρ is between -1 and 1 when 1 - ρ² >= 0."""
    for kind, w in where:
        if kind == "semidefinite" and (l := letter_of(w)) and l.sym is True and is_any(a) == is_any(b):
            new = {l.name: vector(l.name, l.plain, l.r, l.c, sym="semidefinite")}
            a, b = (refill(x, new) for x in (a, b))
        elif kind == "least" and not is_any(a) and not is_any(b) and isinstance(w, sp.Basic) and len(w.free_symbols) == 1 and w.is_polynomial():
            v = next(iter(w.free_symbols))
            if type(v) is not sp.Symbol or not v.is_real or v.is_integer or v.is_positive or v.is_nonnegative or w == v:
                continue
            u = sp.Dummy(real=True)
            s = within(2, lambda: sp.solveset(w.subs(v, u) >= 0, u, sp.S.Reals))
            if isinstance(s, sp.Interval) and s.start < s.end and (s.start.is_finite or s.end.is_finite):
                new = between(v.name, s.start, s.end, ("(" if s.left_open else "[") + (")" if s.right_open else "]"))
                a, b = (sp.sympify(x).subs(v, new) for x in (a, b))
    return a, b


def suits(kind, v):
    """Does the value v of a condition allow this test point? None when that is not known."""
    if kind in ("least", "nonzero"):
        s = compare(v, 0) if isinstance(v, sp.Basic) and v.is_number else None
        return None if s is None else s >= 0 if kind == "least" else s != 0
    if not is_mat(v) or v.free_symbols or v.rows != v.cols:
        return None
    if kind == "regular":
        return v.det() != 0
    return all(compare(v.extract(q, q).det(), 0) != -1 for r in range(1, v.rows + 1) for q in itertools.combinations(range(v.rows), r))


def names_in(x):
    """The names of the unknown numbers, families, and vectors in x."""
    out = {n for l in letters(x) for n in (l.name, l.plain)}
    for e in x if is_mat(x) else [k for _, k in ((w, k) for k, w in x.list())] if isinstance(x, Mat) else [x.k] if isinstance(x, Flex) else [sp.sympify(x)]:
        out |= {q.base.label.name for q in e.atoms(sp.Indexed)} | {s.name for s in e.free_symbols}
    return out - set(SPECIAL)


def about(l, x):
    """Does x contain a name whose sum l is fixed?"""
    mine, there = names_in(l) - {s.name for q in l.atoms(sp.Sum) for t in q.limits for r in t[1:] for s in r.free_symbols} - {s.name for q in letters(l) for r in (q.r, q.c) for s in r.free_symbols}, names_in(x)
    return bool(mine & there) or any(item_index(s, n, 1) is not None for n in mine for s in there)


def knowing(x, equal):
    """x with the sums that lines above fix, as in 1ᵀy := 1."""
    def put(e):
        e = sp.sympify(e)
        for _, l, c in equal:
            e = e.xreplace({l: c})
            if e.has(sp.Sum) and (s := rebound(spell(l))).has(sp.Sum):
                e = e.replace(lambda q: isinstance(q, sp.Sum) and rebound(q) == s, lambda q: c)
        return e
    x = tidy(x) if is_any(x) else sp.sympify(x)
    equal = [(k, sp.sympify(scalar(l, "This")), sp.sympify(scalar(c, "This"))) for k, l, c in equal]
    out = x.applyfunc(put) if is_mat(x) else within_letters(x, put)
    return out if is_any(out) or out == x else grow(clean(out)) if out.count_ops() < 200 else out


def eliminated(d, equal):
    """A number d with one entry of each fixed sum written in terms of the others, when the sizes are numbers."""
    for kind, l, c in equal:
        if l.has(sp.Sum) or any(isinstance(s, Atom) for s in l.free_symbols):
            continue
        x = max(l.free_symbols - c.free_symbols, key=lambda s: s.name, default=None)
        if x is not None and kind == "sum":
            d = d.xreplace({x: c - (l - x)}) if (l - x).free_symbols.isdisjoint({x}) else d
        elif x is not None:
            top, low = sp.fraction(sp.together(d))
            if top.is_polynomial(x):
                d = sp.rem(top, l - c, x) / low
    return d


def level(xs, kind, c, positive, rng):
    """The numbers xs moved so that they, or their squares, add up to c. None when that is not possible here."""
    if not c.is_number or not c.is_real or kind == "norm" and not c >= 0:
        return None
    if kind == "sum":
        if positive:
            return [abs(x) * c / sum(map(abs, xs)) for x in xs] if c > 0 and any(xs) else None
        if rng.random() < .3:                       # a label such as (0, 1, 0)
            i = rng.randrange(len(xs))
            return [c if i == j else sp.Integer(0) for j in range(len(xs))]
        return [*xs[:-1], c - sum(xs[:-1])]
    q = sum(x**2 for x in xs[:-1])                  # a point on the sphere with rational coordinates
    ys = [2 * x / (q + 1) for x in xs[:-1]] + [(q - 1) / (q + 1) * rng.choice((1, -1))]
    ys = [sp.sqrt(c) * (abs(y) if positive else y) for y in ys]
    return None if positive and 0 in ys else ys


def one_range(a, b):
    """x_1 is a row of the hidden matrix in a sum over x_i, which the algebra does not know, so both may not appear together."""
    ls = letters(a) | letters(b)
    for l in ls:
        if veil(l) and l.plain.startswith("@"):
            if any(q.plain == l.plain and q.r != l.r for q in ls):
                raise MathError(f"The two sides have sums over ${l.plain[1:]}_i$ with different limits, and I cannot compare those.")
            if any(q.name.startswith(l.plain[1:] + "_") for q in ls):
                raise MathError(f"One of the vectors ${l.plain[1:]}_i$ appears by itself next to a sum over all of them, and I cannot compare those.")


TESTING = []                                        # not empty while a claim is tested with numbers


def verdict(a, b, rel="=", digits=None, given=(), where=(), equal=()):
    TESTING.append(1)
    try:
        return verdict_(a, b, rel, digits, given, where, equal)
    finally:
        TESTING.pop()


NOT_COMPLEX = "I cannot compare complex numbers in a line of this kind."


def complex_names(x):
    return complex_parts(x) - {sp.I}


def complex_parts(x):
    """The imaginary unit and the names declared with ℂ, wherever they are in x: also in a vector, an expected value, the variable of a derivative, or the constant of an integral."""
    out, seen, todo = set(), set(), [x]
    while todo:
        q = todo.pop()
        if isinstance(q, Mat):
            todo += [y for k, w in q.list() for y in (k, *w)]
        elif isinstance(q, Letter):
            todo += [q.r, q.c, *(q.node or ())[1:]]
        elif isinstance(q, Flex):
            todo.append(q.k)
        elif is_mat(q) or isinstance(q, (tuple, list, set, frozenset)):
            todo += list(q)
        elif isinstance(q, sp.Basic) and q not in seen:
            seen.add(q)
            if q is sp.I or type(q) is sp.Symbol and q.is_real is None:
                out.add(q)
            elif isinstance(q, sp.Indexed):
                out |= {q} if q.is_real is None else set()
                todo += q.indices
            else:
                todo += [*q.args, getattr(q, "word", ()) if isinstance(q, Atom) else (), getattr(q, "law", ()) or (), getattr(q, "over", ())]
    return out


def in_halves(a, b, given, where):
    """Every name z declared with ℂ becomes Re z + i Im z, so that all names are real numbers."""
    parts = [sp.sympify(e) for x in (a, b) if not is_any(x) or is_mat(x) for e in (x if is_mat(x) else [x])]
    new = {q: sp.Symbol(HALVES[0] + q.name, real=True) + sp.I * sp.Symbol(HALVES[1] + q.name, real=True) for e in parts for q in loose(e) if type(q) is sp.Symbol and q.is_real is None}
    new |= {q: sp.IndexedBase(HALVES[0] + q.base.label.name, real=True)[q.indices] + sp.I * sp.IndexedBase(HALVES[1] + q.base.label.name, real=True)[q.indices] for e in parts for q in e.atoms(sp.Indexed) if q.is_real is None}
    if any(q in complex_names(t.args[1:]) for e in parts for t in e.atoms(sp.Derivative, sp.Integral, sp.Subs) for q in new) or any(complex_names(x) - set(new) for x in (a, b)):
        return a, b, given, where                   # a derivative by z, or the z in E[zX]: all of it stays as it is
    put = lambda x: x.applyfunc(put) if is_mat(x) else x.xreplace(new).replace(sp.Abs, sp.Abs) if new and isinstance(x, sp.Basic) else x
    for e in parts:
        for q in e.atoms(sp.sign) - steps(e):       # a typed sgn(z) stays one
            u = put(q.args[0])
            TYPED.update((u, -u))
    return put(a), put(b), [put(g) for g in given], [(k, put(w)) for k, w in where]


def real_side(x):
    """One side of < or >, which has to be a real number."""
    if is_any(x) or not unreal(sp.sympify(x)):
        return x
    re_, im_ = within(3, lambda: sp.expand(x, complex=True).as_real_imag(), (None, None))
    if im_ is None or im_ != 0 and within(3, lambda: sp.simplify(im_)) != 0:
        raise MathError("I cannot confirm that both sides are always real numbers, so I cannot compare them.")
    return re_


def told_apart(a, b, given, where):
    """A point at which a and b are certainly different, in words. For numbers that need not be real, so their two parts are compared."""
    if any(is_any(x) and not is_mat(x) for x in (a, b)) or is_mat(a) and a.shape != b.shape:
        return None
    needs = [e for e, _ in demands(a) | demands(b) if not unreal(e) and not any(label(q) or isinstance(q, sp.Dummy) for q in e.free_symbols)]      # √x and ln x mean that x is not negative, as everywhere else
    must = [("least", e) for e in needs] + [("least", g) for g in given] + list(where)
    rng, start, met, others = random.Random(7), time.monotonic(), False, []
    everything = {s.name for x in [a, b] for s in loose(x)}
    for t in range(16 if any(loose(x) | functions(x).keys() for x in (a, b)) else 1):
        if time.monotonic() - start > 5:
            break
        PIN.clear()
        PIN.update({n: sp.Integer(0) for n in everything if t == 5 or n.startswith(HALVES)} if t in (3, 5) else {})
        got = within(3, lambda: example([a, b, *[w for _, w in must]], t, rng))
        PIN.clear()
        if not got:
            continue
        point, funs, sides = got
        broken = [q for (k, q), w in zip(must, sides[2:]) if suits(k, w) is False]
        if any(q not in needs for q in broken):
            continue
        met = met or not broken and t not in (3, 4, 5)
        for x, y in zip(*sides[:2]) if is_mat(sides[0]) else [sides[:2]]:
            d = sp.sympify(x - y)
            if not d.is_number or d.has(sp.oo, sp.zoo, sp.nan):
                continue
            u, v = (within(1, lambda: sp.N(q, 30, maxn=60)) for q in (x, y))
            if u is None or v is None or abs(sp.N(u - v, 15)) < 1e-15 * (1 + abs(sp.N(u, 15))):       # nothing to find here, and to be certain that a difference is 0 takes long
                continue
            if any(within(2, lambda: compare(q, 0)) in (1, -1) for q in within(2, d.as_real_imag, ())):
                if not broken:
                    return story(point, funs, sides[:2], "=")
                others.append((broken, (point, funs, sides[:2])))
    if others and not met:                          # √x and √(-x): x cannot satisfy both, so these are principal values. A condition that can hold still has to
        against = lambda p, q: within(1, lambda: sp.simplify(p / q).is_negative)
        never = [p for p in needs if p.is_negative or any(q != 0 and p != 0 and against(p, q) for q in needs)]
        for broken, found in others:
            if all(q in never for q in broken):
                return story(*found, "=")


def verdict_(a, b, rel, digits, given, where, equal):
    if rel == r"\approx":
        return near(a, b, digits)
    a, b = fit(a, b)
    one_range(a, b)
    equal = [q for q in equal if about(q[1], a) or about(q[1], b)]
    zs = complex_names(a) | complex_names(b)
    if zs or any(unreal(e) for x in (a, b) for e in (x if is_mat(x) else [x])):
        if rel == "=" and any(isinstance(x, sp.Basic) and x.has(Constant) for x in (a, b)):
            return plain_verdict(a, b)              # it asks about the derivative, which comes back here
        if zs and equal:
            new = [x if isinstance(x, Flex) else knowing(x, equal) for x in (a, b)]
            if verdict(*new, rel, digits, given, where)["status"] == "true":
                return dict(status="true", note="This uses " + " and ".join(f"${tex(l)}={tex(c)}$" for _, l, c in equal) + ", from above.")
            return dict(status="open", note=NOT_COMPLEX)
        a, b, given, where = in_halves(a, b, given, where)
        if complex_names(a) | complex_names(b):     # some of them are where they cannot be split
            d = add(a, b, -1) if rel == "=" else None
            same_ = d is not None and (not d.terms if isinstance(d, Mat) else all(grow(e) == 0 for e in (d if is_mat(d) else [d])) if not isinstance(d, (Flex, Ones)) else False)
            return dict(status="true") if same_ else dict(status="open", note=NOT_COMPLEX)
        if rel in ("<", ">", r"\leq", r"\geq"):
            a, b = (real_side(x) for x in (a, b))
        elif rel == "=" and not equal:
            start = time.monotonic()
            if point := told_apart(a, b, given, where):       # before any algebra, which is made for real numbers
                return dict(status="false", tex=point)
            if zs and time.monotonic() - start > 4:           # the rest would take longer still
                return dict(status="true") if not is_any(a) and grow(a - b) == 0 else dict(status="open", note="I could not decide this one.")
    if equal and not (is_any(a) != is_any(b) or is_any(a) and not isinstance(a, Flex) and not isinstance(b, Flex) and a.shape != b.shape):
        got = verdict(a, b, rel, digits, given, where) if len(equal) and rel == "=" and not is_any(a) and grow(a - b) == 0 else None
        if got and got["status"] == "true":
            return got
        out = plain_verdict(*(x if isinstance(x, Flex) else knowing(x, equal) for x in (a, b)), rel, digits, given, where, equal)
        if out["status"] == "true":
            out["note"] = (out["note"] + " " if out.get("note") else "") + "This uses " + " and ".join(f"${tex(l)}={tex(c)}$" for _, l, c in equal) + ", from above."
        return out
    return plain_verdict(a, b, rel, digits, given, where)


def plain_verdict(a, b, rel="=", digits=None, given=(), where=(), equal=()):
    if is_any(a) != is_any(b) and any(isinstance(x, Flex) and x.k == 0 for x in (a, b)):
        if any(getattr(x, "vague", False) for x in (a, b)) and any(not is_any(x) and x == 0 for x in (a, b)):
            return dict(status="true")
        raise MathError("One side is a number and the other is the zero vector. Write 0 without bold, or give the zero vector its size, as in $\\mathbf{0}_n$.")
    if is_any(a) != is_any(b) or is_any(a) and not isinstance(a, Flex) and not isinstance(b, Flex) and a.shape != b.shape:
        return dict(status="false", note=f"The sizes differ: {size(a)} and {size(b)}.")
    if is_any(a) and rel != "=":
        return dict(status="open", note="I can compare only numbers this way.")
    if isinstance(a, Flex):
        a, b = a.k, b.k
    a, b = with_signs(a), with_signs(b)
    if rel == "=" and not is_any(a) and any(x in (sp.oo, -sp.oo) and sp.sympify(y).is_finite for x, y in ((a, b), (b, a))):
        return dict(status="false", note="One side is infinite and the other is a finite number.")
    if rel == "=" and all(isinstance(x, sp.Basic) and x in (sp.oo, -sp.oo) for x in (a, b)):
        return dict(status="true") if a == b else dict(status="false", note="The two sides are infinite with opposite signs.")
    constant = [c for x in (a, b) if isinstance(x, sp.Basic) for c in x.atoms(Constant)]
    if constant:
        return up_to_constant(a, b)
    least = {x: sp.Symbol(x.name, nonnegative=True) for k, x in where if k == "least" and type(x) is sp.Symbol and x.is_nonnegative is None and x.is_real}      # √a is in this line, so a >= 0
    least |= {x: sp.Symbol(x.name, integer=True, positive=True) for k, x in where if k == "nonzero" and type(x) is sp.Symbol and x.is_nonnegative and x.is_integer}
    least |= {g: sp.Symbol(g.name, positive=True) for g in given if type(g) is sp.Symbol and g.is_real and g.is_positive is None}
    least = least if not any(is_any(x) for x in (a, b)) else {}
    if least:
        given, where = [fill(sp.sympify(g).subs(least), {}) for g in given], [(k, x.subs(least) if isinstance(x, sp.Basic) else x) for k, x in where]
    if least:
        a, b = (sp.sympify(x).subs(least) for x in (a, b))
    a, b = kept_in(a, b, where)
    if rel not in ("=", r"\neq") and not is_any(a) and any(sp.sympify(x).has(sp.log) for x in (a, b)):       # ln u + c <= 0 says that u <= e^(-c)
        two = sp.Add.make_args(sp.expand(sp.sympify(a) - sp.sympify(b)))
        up, down = ([(s * t).args[0] for t in two if isinstance(s * t, sp.log) and (s * t).args[0].is_positive] for s in (1, -1))
        rest = sp.Add(*[t for t in two if not isinstance(t, sp.log) and not isinstance(-t, sp.log)])
        if len(up) < 2 and len(down) < 2 and len(up + down) == sum(t.has(sp.log) for t in two) > 0 and rest.is_real:
            u, v = sp.Mul(*up, sp.exp(rest)), sp.Mul(*down)
            if (got := within(9, lambda: plain_verdict(u, v, rel, None, given, where, equal))) and got["status"] == "true":
                return got
    real = not any(isinstance(x, sp.Basic) and x.has(sp.I) for e in (a, b) for x in (e if is_mat(e) else [e]))
    needs = [e for e, _ in demands(a) | demands(b) if not any(label(q) or isinstance(q, sp.Dummy) for q in e.free_symbols)] if real else []
    if not is_any(a):
        a, b = (rebound(x) if x.has(sp.Sum, sp.Integral, sp.Product) else x for x in map(sp.sympify, (a, b)))
    pairs = [(a, b)] if not is_mat(a) else list(zip(a, b))
    if rel == "=":
        d = add(a, b, -1)
        rest = [k for _, k in ((w, k) for k, w in d.list())] if isinstance(d, Mat) else list(d) if is_mat(d) else [d]
        if isinstance(d, Mat) and d.terms:
            d = gather(clear(d), True)
        rest = [k for _, k in ((w, k) for k, w in d.list())] if isinstance(d, Mat) else rest
        rest = [r for r in (within(4, lambda: grow(clean(e)), e) for e in rest) if r != 0]
        rest = [r for r in rest if not within(3, lambda: same_terms(r), False)]
        if not rest:
            return dict(status="true")
        rest = [r for r in (within(4, lambda: gather_sums(e), e) for e in rest) if r != 0]
        rest = [r for r in (standard(e) for e in rest) if r != 0]
        if equal:
            rest = [r for r in (grow(eliminated(knowing(e, equal), equal)) for e in rest) if r != 0]
        if not rest:
            return dict(status="true")
        rest, when = branches(rest)
        if not rest:
            return dict(status="true", tex=r"\text{when }" + when if when else "")
    else:
        rest, when = [a - b], ""
        if any(x.has(sp.nan, sp.zoo) for x in (a, b)):
            raise MathError("One side has no value.")
        try:
            r = {"<": sp.Lt, ">": sp.Gt, r"\leq": sp.Le, r"\geq": sp.Ge, r"\neq": sp.Ne}[rel](a, b)
        except TypeError:
            raise MathError("One side is not a real number, so the two sides cannot be compared.")
        if r in (sp.true, sp.false) or r == True or r == False:
            return dict(status="true" if r else "false", **({} if r else dict(tex=f"{tex(a)}\\text{{ {IS_NOT[rel]} }}{tex(b)}")))
    wholes = {x.whole for q in (a, b) if isinstance(q, sp.Basic) for x in q.free_symbols if isinstance(x, Entry)} if rel != "=" else ()
    for name, many, kind in wholes:                 # the minors of a positive definite matrix are positive
        m = Matrix(many, many, lambda i, j: vector(name, name, many, many, sym=kind)[i, j])
        low = [grow(m.extract(q, q).det()) for r in range(1, many + 1) for q in itertools.combinations(range(many), r)] if many < 5 else []
        given, where = ([*given, *low], where) if kind == "definite" else (given, [*where, *[("least", x) for x in low]])
    if rel == "=" and (got := by_cases(rest)) is not None and not when:
        return got
    if rel in (r"\leq", r"\geq", "<", ">") and not is_any(a) and within(3, lambda: sign_given(a - b, [*given, *([x for k, x in where if k == "least"] if rel in (r"\leq", r"\geq") else [])])) in ((1,) if rel in (r"\geq", ">") else (-1,)):
        return dict(status="true")
    if rel in (r"\leq", r"\geq") and not is_any(a) and within(3, lambda: shifted((a - b) * (1 if rel == r"\geq" else -1), [x for k, x in where if k == "least"])):
        return dict(status="true")
    rng, tried, free = random.Random(7), 0, bool(loose(a) | loose(b) | letters(a) | letters(b) | {s for x in (a, b) if isinstance(x, sp.Basic) for s in x.atoms(Atom)}) or bool(functions(a) or functions(b))
    start = time.monotonic()
    WIDE[:] = [1] if not any(is_any(x) or letters(x) or isinstance(x, sp.Basic) and x.has(sp.Sum, sp.Product, sp.Integral, sp.factorial, sp.Indexed, Atom) for x in (a, b)) else []
    logs = rel == "=" and real and not any(is_mat(x) or is_any(x) for x in (a, b)) and (a.has(sp.log) or b.has(sp.log)) and within(5, lambda: by_logs(a, b), False)
    for t in range(40 if free else 1):
        if time.monotonic() - start > 9:
            break
        SMALL[:] = [1] if needs and t > 6 and tried < 4 and t % 3 else []
        PIN.clear()
        if rel in ("<", ">", r"\neq") and 2 < t < 6:    # where are the two sides equal?
            roots = roots if t > 3 else within(2, lambda: level_points(a - b), [])
            PIN.update({"0": 0} if t == 3 else roots[t - 4] if t - 4 < len(roots) else {})
        got = within(5, lambda: example([a, b, *needs, *given, *[w for _, w in where], *[x for q in equal for x in q[1:]]], t, rng, equal))
        if not got:
            continue
        point, funs, sides = got
        if equal:                                   # only points at which the sums have the values that the lines above give them
            sides, sums_ = sides[:-2 * len(equal)], sides[-2 * len(equal):]
            if any(sp.simplify(x - y) != 0 for x, y in zip(sums_[::2], sums_[1::2])):
                continue
        sides, hold_ = sides[:len(sides) - len(where)], sides[len(sides) - len(where):]
        if any(suits(k, w) is False for (k, _), w in zip(where, hold_)):
            continue
        sides, must = sides[:2], sides[2:]
        if any(q.is_number and compare(q, 0) == -1 for q in must) or any(q.is_number and compare(q, 0) != 1 for q in must[len(needs):]) or real and any(q.has(sp.I) for x in sides for q in (x if is_mat(x) else [x])):
            continue                                # a square root or logarithm has no real value here
        ps = list(zip(*[(list(s) if is_mat(s) else [s]) for s in sides]))
        if not within(5, lambda: defined([x for p in ps for x in p]), False):
            continue
        signs = [within(5, lambda: compare(x, y)) for x, y in ps]
        if any(s is None for s in signs):
            bad = [p for p, s in zip(ps, signs) if s is not None and not HOLDS[rel](s)]
            if not bad:
                continue
        if any(s is not None and not HOLDS[rel](s) and not (s == 0 and rel in ("<", ">", r"\neq") and not all(x.is_Rational for p in ps for x in p)) for s in signs):
            return dict(status="false", tex=story(point, funs, sides, rel))
        if any(s is None for s in signs):
            continue
        tried += 1
        if tried >= (2 if logs else 12 if rel == "=" else 25):
            break
    SMALL[:] = []
    PIN.clear()
    if rel == "=":
        if not logs and all(within(6, lambda: vanishes(e), False) for e in rest):
            return dict(status="true", **({"tex": r"\text{when }" + when} if when else {}))
    elif within(4, lambda: ordered(a - b, rel), False):
        return dict(status="true")
    elif not is_any(a) and rel != r"\neq" and isinstance(a - b, sp.Basic) and within(4, lambda: by_factors(a - b, rel), False):
        return dict(status="true")
    elif not is_any(a) and (why := within(4, lambda: one_term(spell(clean(a - b)) if (a - b).has(Atom) else clean(a - b), rel, ranges([a, b])))):
        return dict(status="true", note=why, why=why)
    elif rel in (r"\leq", r"\geq") and (why := within(4, lambda: by_jensen(a - b, rel))):
        return dict(status="true", note=why, why=why)
    elif rel != r"\neq" and (why := within(5, lambda: by_convexity(a - b, rel))):
        return dict(status="true", note=why, why=why)
    if not is_any(a) and rel != r"\neq":
        if rel != "=" and within(3, lambda: by_facts(a - b, rel, given, [x for k, x in where if k == "least"]), False) or within(4, lambda: by_signs(a - b if rel != "=" else sp.Add(*rest) if len(rest) == 1 else sp.Symbol("x"), rel, given), False):
            return dict(status="true")
        if rel in (r"\leq", r"\geq"):
            low, high = (a, b) if rel == r"\leq" else (b, a)
            why = within(4, lambda: by_log_sum(high - low, equal)) if any(x.has(sp.log, Atom) for x in (a, b)) else None
            why = why or within(4, lambda: by_squares(high - low, r"\geq")) or within(4, lambda: by_cauchy(high - low)) and "This is the Cauchy–Schwarz inequality." or within(4, lambda: by_triangle(high - low)) and "This is the triangle inequality."
            if why:
                return dict(status="true", note=why, why=why)
        if rel != "=":                              # |u| < b says that -b < u < b
            low, high = (a, b) if rel in (r"\leq", "<") else (b, a)
            c, u = sp.sympify(low).as_independent(sp.Abs, as_Add=False)
            if isinstance(u, sp.Abs) and c.is_positive and all(within(9, lambda: plain_verdict(q * c * u.args[0], high, "<" if rel in ("<", ">") else r"\leq", None, given, where, equal)["status"] == "true", False) for q in (1, -1)):
                return dict(status="true")
    if logs and tried:
        return dict(status="true", note="This holds wherever every logarithm in it has a value.")
    if tried:
        return dict(status="open", note=f"It holds at {tried} test points, but I have no proof." if free else "Both sides agree to 25 digits, but I have no proof.")
    return dict(status="open", note="I could not decide this one.")


def parts_of_log(arg, positive, lims=()):
    """ln(arg) as a sum, using only factors for which positive(factor, limits of the sums around it) holds. At most one other factor stays in a logarithm."""
    out, loose = [], []
    for f in sp.Mul.make_args(arg):
        b, k = f.as_base_exp()
        if b == sp.E:
            (out if k.is_real else loose).append(k if k.is_real else f)
        elif isinstance(b, sp.Product) and k.is_real and len(b.limits) == 1:
            g = b.function
            if all(q == sp.E or positive(q, (*lims, *b.limits)) for q, _ in (h.as_base_exp() for h in sp.Mul.make_args(g))):
                out.append(k * sp.Sum(parts_of_log(g, positive, (*lims, *b.limits)), *b.limits))
            else:
                loose.append(f)
        elif k.is_real and (k != 1 or b.is_Mul) and positive(b, lims):
            out.append(k * (parts_of_log(b, positive, lims) if b.is_Mul else sp.log(b)))
        elif positive(f, lims):
            out.append(sp.log(f))
        else:
            loose.append(f)
    return sp.Add(*out, *([sp.log(sp.Mul(*loose))] if loose else []))


def surely(q, lims=()):
    return bool(q.is_positive) or any(isinstance(s, Ranged) for s in q.free_symbols) and bool(within(2, lambda: by_facts(q, ">", []), False))


def ln(a):
    """ln a. The logarithm of a product over a sample, or of a density, becomes a sum."""
    a = sp.sympify(a)
    if unreal(a) or not (a.is_Mul or a.is_Pow or isinstance(a, sp.Product)) or not a.has(sp.Sum, sp.Product) and not any(q.is_Pow and q.base == sp.E or isinstance(q, sp.exp) for q in sp.Mul.make_args(a)):
        return sp.log(a)
    e = parts_of_log(a, surely)
    return clean(e) if e != sp.log(a) else e


def by_logs(a, b):
    """Is a = b wherever every logarithm in it has a value? There, the logarithm of a product of powers b^k is the sum of the k ln|b|."""
    same = (sp.Integral, sp.Subs, sp.Derivative, sp.Limit, sp.Piecewise, sp.Indexed)

    def split(x):
        out = []
        for f in sp.Mul.make_args(x):
            b, k = f.as_base_exp()
            if b == sp.E:
                out.append(k)
            elif isinstance(b, sp.Product):
                out.append(k * sp.Sum(split(b.function), *b.limits))
            elif b.is_Mul or b.is_Pow or isinstance(b, sp.Abs):
                out.append(k * split(b.args[0] if isinstance(b, sp.Abs) else b))
            elif b.is_Add and (g := within(1, lambda: sp.factor(b), b)) != b and (g.is_Mul or g.is_Pow):
                out.append(k * split(g))
            else:
                out.append(k * (sp.expand_log(sp.log(abs(b)), factor=True) if b.is_Rational else sp.log(sp.Abs(b))))
        return sp.Add(*out)

    def go(e):
        if not e.args or isinstance(e, same):
            return e
        return split(go(e.args[0])) if isinstance(e, sp.log) else e.func(*[go(x) for x in e.args]) if not isinstance(e, (sp.Sum, sp.Product)) else e.func(go(e.function), *e.limits)
    d = standard(grow(clean(go(a) - go(b))))
    return d == 0 or vanishes(d)


def clear(d):
    """If a term starts or ends with M⁻¹ for a sum M, multiply by M. The result is zero exactly when d is."""
    for _ in range(4):
        for left in (True, False):
            l = next((w[0 if left else -1] for w in d.terms if w and w[0 if left else -1].node and w[0 if left else -1].node[0] == "inv" and w[0 if left else -1].inv), None)
            if l is None:
                continue
            m, out = l.node[1], zero(*d.shape)
            m = T(m) if l.t else m
            for w, k in d.terms.items():
                if w and w[0 if left else -1] == l:
                    out = add(out, build(d.r, d.c, [(k, w[1:] if left else w[:-1])]))
                else:
                    one = Mat(d.r, d.c, {w: k})
                    out = add(out, mul(m, one) if left else mul(one, m))
            d = out
            if not d.terms:
                return d
            break
        else:
            return d
    return d


def as_unknowns(e):
    """e with each sum as one unknown, where a double sum of x_i y_j is the product of two sums."""
    seen = {}

    def go(s):
        fs, out = sp.Mul.make_args(s.function), sp.Integer(1)
        ks = [l[0] for l in s.limits]
        if any(len(l) != 3 or l[1].has(*ks) or l[2].has(*ks) for l in s.limits) or any(len(f.free_symbols & set(ks)) > 1 for f in fs):
            ks, groups = [None], [(s.function, s.limits)]
        else:
            groups = [(sp.Mul(*[f for f in fs if l[0] in f.free_symbols]), (l,)) for l in s.limits]
            out = sp.Mul(*[f for f in fs if not f.free_symbols & set(ks)])
        for f, ls in groups:
            new = {l[0]: sp.Symbol(f"_i{n}", integer=True) for n, l in enumerate(ls)}
            out *= seen.setdefault((f.xreplace(new), *[sp.Tuple(*[q.xreplace(new) for q in l]) for l in ls]), sp.Dummy(real=True))
        return out
    sums = [s for s in sp.preorder_traversal(e) if isinstance(s, sp.Sum)]
    inner = {t for s in sums for t in sp.preorder_traversal(s.function) if isinstance(t, sp.Sum)}
    return e.xreplace({s: go(s) for s in set(sums) - inner})


def vanishes(e):
    if e.has(sp.Sum) and within(2, lambda: sp.cancel(sp.together(as_unknowns(e)))) == 0:
        return True
    if e.has(Quantile):                             # the quantiles of p and 1 - p are opposite
        e = e.replace(Quantile, lambda p: -Quantile(grow(1 - p)) if len(sp.Add.make_args(p)) > len(sp.Add.make_args(grow(1 - p))) else Quantile(p))
        names = {q: sp.Dummy(real=True) for q in e.atoms(Quantile)}
        if grow(e.xreplace(names)) == 0:
            return True
        if not e.has(Phi):                          # SymPy knows nothing more about the inverse error function
            return sp.simplify(e.xreplace(names)) == 0
    if sp.simplify(e) == 0:
        return True
    if e.has(sp.sign) and sp.simplify(e.replace(sp.sign, lambda x: x / sp.Abs(x))) == 0:
        return True
    if e.has(Phi, Quantile):
        e = e.rewrite(sp.erf)
    for f in (lambda x: sp.expand_log(grow(x)), lambda x: x.rewrite(sp.exp), lambda x: x.rewrite(sp.gamma), sp.factor, sp.radsimp):
        if sp.simplify(f(e)) == 0:
            return True
    return False


def ordered(d, rel):
    """Is d < 0 (and so on) for every allowed value?"""
    ask = {"<": "is_negative", ">": "is_positive", r"\leq": "is_nonpositive", r"\geq": "is_nonnegative", r"\neq": "is_nonzero"}[rel]
    for f in (lambda x: x, sp.expand, sp.factor, sp.simplify):
        if getattr(f(d), ask):
            return True
    for m in d.atoms(sp.Max, sp.Min):               # max(a, b) - a = max(0, b - a)
        c = grow(d).coeff(m)
        other = grow(d - c * m)
        if c in (1, -1) and not other.has(m) and getattr(c * m.func(*[grow(q + c * other) for q in m.args]), ask):
            return True
    free = d.free_symbols
    if len(free) == 1:
        v = next(iter(free))
        x = sp.Dummy(real=True)
        no = {"<": sp.Ge, ">": sp.Le, r"\leq": sp.Gt, r"\geq": sp.Lt, r"\neq": sp.Eq}[rel](d.subs(v, x), 0)
        return sp.solveset(no, x, domain(v)) is sp.S.EmptySet
    if free and sp.total_degree(sp.numer(sp.together(d))) == 2 and d.is_polynomial() and rel in (r"\leq", r"\geq"):
        vs = sorted(free, key=str)                  # a quadratic form: look at its matrix
        p = sp.Poly(d if rel == r"\geq" else -d, *vs)
        if all(sum(m) in (0, 2) for m in p.monoms()):
            h = sp.hessian(p.as_expr(), vs)
            return p.eval([0] * len(vs)) >= 0 and all(x >= 0 for x in h.eigenvals())
    return False


def by_signs(d, rel, given=()):
    """Prove d >= 0, d <= 0, or d = 0 when d has |u|, max, or min in it: each choice of signs leaves a claim without them,
    which holds when d vanishes, or by linear programming when everything is linear."""
    d = grow(d)
    d = d.replace(lambda q: isinstance(q, (sp.Max, sp.Min)) and len(q.args) > 1,
                  lambda q: functools.reduce(lambda u, v: (u + v + (1 if isinstance(q, sp.Max) else -1) * sp.Abs(u - v)) / 2, q.args))
    if grow(d) == 0:
        return rel in ("=", r"\leq", r"\geq")
    if d.has(sp.Sum, sp.Product, sp.Integral, sp.Piecewise, sp.Max, sp.Min) or not d.has(sp.Abs) and rel == "=":
        return False
    strict, same, d = rel in "<>", rel == "=", -d if rel in ("<", r"\leq") else d
    names_ = sorted(d.free_symbols.union(*[g.free_symbols for g in given]), key=str)
    linear = lambda e: bool(names_) and e.is_polynomial(*names_) and sp.Poly(e, *names_).total_degree() <= 1
    known_ = [g for g in given if linear(g)] + [s for s in names_ if s.is_nonnegative]

    def low(e, facts):                              # the smallest value of e, or None when there is no such point
        try:
            return lpmin(e, [f for f in facts if f != True])[0]
        except InfeasibleLPError:
            return None
        except UnboundedLPError:
            return -sp.oo

    def holds(e, facts, depth):
        e = grow(e)
        us = sorted({q.args[0] for q in e.atoms(sp.Abs) if not q.args[0].has(sp.Abs)}, key=str)
        if us and depth < 5:
            return all(holds(e.xreplace({sp.Abs(us[0]): s * us[0]}), [*facts, s * us[0]], depth + 1) for s in (1, -1))
        if us:
            return False
        if e == 0 and not strict:
            return True
        if not linear(e) or not all(map(linear, facts)):
            sign = {f: 1 for f in facts if f.is_Symbol} | {-f: -1 for f in facts if (-f).is_Symbol}
            put = {x: s * sp.Dummy(nonnegative=True) for x, s in sign.items()}
            v = grow(e.xreplace(put))
            return not same and bool(v.is_positive if strict else v.is_nonnegative)
        if strict and by_facts(e, ">", given, facts):
            return True
        lows = [low(w * e, [f >= 0 for f in [*facts, *known_]]) for w in ((1, -1) if same else (1,))]
        return all(v is None or v > 0 or v == 0 and not strict for v in lows)
    return holds(d, [], 0)


def by_log_sum(d, equal, strict=False):
    """Prove d >= 0 from the log-sum inequality, a Σ f ln f - Σ_j b_j Σ f ln g_j >= Σ_j b_j F ln(F / G_j), where F and G_j are the sums of f and g_j, and a = Σ b_j.
    Without a term in f ln f, from f <= 1 when f > 0 adds up to 1. Returns the reason, or None."""
    d = spell(d) if d.has(Atom) else d
    some = {l[2]: sp.Symbol(l[2].name, integer=True, positive=True) for _, l_, c in equal if c.is_nonzero for q in l_.atoms(sp.Sum) for l in q.limits if l[1] == 1 and type(l[2]) is sp.Symbol}
    d, equal = d.xreplace(some), [(k, l.xreplace(some), c.xreplace(some)) for k, l, c in equal]        # a sum that is not 0 has at least one term
    flat = lambda q: sp.expand_mul(sp.expand_log(q)) if q.has(sp.log) else q
    d = grow(clean(sp.sympify(d).replace(lambda q: isinstance(q, sp.Sum) and len(q.limits) == 1, lambda q: sp.Add(*[sp.Sum(t, *q.limits) for t in sp.Add.make_args(flat(q.function))]))))
    groups, rest, one = {}, sp.Integer(0), lambda e, k, lo, hi: knowing(sums(e, k, lo, hi), equal)
    for t in sp.Add.make_args(d):
        c, s = t.as_independent(sp.Sum, as_Add=False)
        if isinstance(s, sp.Sum) and len(s.limits) == 1 and len(s.limits[0]) == 3 and s.has(sp.log):
            k, lo, hi = s.limits[0]
            fs = sp.Mul.make_args(s.function)
            logs = [f for f in fs if isinstance(f, sp.log)]
            f = sp.Mul(*[q for q in fs if q not in logs])
            if len(logs) == 1 and f.is_positive and logs[0].args[0].is_positive and f.has(k):
                i = sp.Symbol("_k", integer=True)
                w = groups.setdefault((f.xreplace({k: i}), lo, hi), {})
                g = logs[0].args[0].xreplace({k: i})
                w[g] = w.get(g, 0) + c
                continue
        rest += t
    if not groups:
        return None
    i, whys = sp.Symbol("_k", integer=True), []
    for (f, lo, hi), w in groups.items():
        a, bs = w.pop(f, sp.Integer(0)), w
        k = sp.Dummy("k", integer=True)
        F = one(f.xreplace({i: k}), k, lo, hi)
        if a.is_nonnegative and a != 0 and all((-b).is_nonnegative for b in bs.values()) and (left := grow(a + sp.Add(*bs.values()))).is_nonnegative:
            for g, b in [*bs.items(), (sp.Integer(1), -left)]:
                if b != 0:
                    G = one(g.xreplace({i: k}), k, lo, hi) if g.has(i) else (hi - lo + 1) * g
                    if not G.is_positive or not F.is_positive:
                        return None
                    rest += -b * F * sp.log(F / G)
            whys.append("the log-sum inequality")
        else:                                       # -p ln q >= 0 when every q is at most 1
            for g, b in [*bs.items(), (f, a)]:
                G = one(g.xreplace({i: k}), k, lo, hi) if g.has(i) else g
                if b != 0 and not (b.is_nonpositive and (G - 1).is_nonpositive):
                    return None
            whys.append("$\\ln x\\leq0$ for $x\\leq1$, and none of these is more than 1 when their sum is")
    rest = grow(sp.expand_log(grow(rest)))
    good = rest.is_positive if strict else rest == 0 or rest.is_nonnegative or bool(within(2, lambda: vanishes(rest), False))
    return "This follows from " + " and ".join(dict.fromkeys(whys)) + "." if good else None


def by_cauchy(d):
    """Prove d >= 0 from |uᵀv| <= ‖u‖‖v‖. With uᵀv = r‖u‖‖v‖ and -1 <= r <= 1, a d that is concave in each r is least at r = 1 or r = -1."""
    d, put, rs = sp.sympify(d), {}, []
    for s in sorted((s for s in d.free_symbols if isinstance(s, Atom) and s.kind == "inner" and not s.square), key=str):
        for h in range(1, len(s.word)):
            u, v = s.word[:h], s.word[h:]
            a, b = inner(u + turn(u)), inner(turn(v) + v)
            if len(s.word) == 2 or a in d.free_symbols and b in d.free_symbols:
                rs.append(sp.Dummy("r", real=True))
                put[s] = rs[-1] * sp.sqrt(a) * sp.sqrt(b)
                break
    if not 0 < len(rs) < 4:
        return False
    d = sp.expand(d.xreplace(put))
    for t in sp.Add.make_args(d):
        c, x = t.as_independent(*rs)
        if x != 1 and not (x in rs or c.is_nonpositive and any(x in (sp.Abs(r), r**2) for r in rs)):
            return False
    return all(q == 0 or q.is_nonnegative or by_squares(q, r"\geq") for q in (grow(d.subs(dict(zip(rs, e)))) for e in itertools.product((1, -1), repeat=len(rs))))


def by_triangle(d):
    """Prove d >= 0 from ‖u + v‖ <= ‖u‖ + ‖v‖, where d is a sum of multiples of norms."""
    d = grow(d)
    es = sorted({s for s in d.free_symbols if isinstance(s, Atom)}, key=str)
    if not es or any(s.kind != "inner" for s in es) or d.free_symbols - set(es):
        return False
    base = [s for s in es if s.square]
    vecs = {s: s.word[len(s.word) // 2:] for s in base}
    more, less = [], []
    for t in sp.Add.make_args(d):
        c, r = t.as_coeff_Mul()
        if not r.is_Pow or r.exp != sp.S.Half or not r.base.is_polynomial(*es) or sp.Poly(r.base, *es).total_degree() != 1:
            return False
        p = sp.Poly(r.base, *es)
        q = Matrix(len(base), len(base), lambda i, j: p.coeff_monomial(base[i]) if i == j else sum(p.coeff_monomial(s) for s in es if not s.square and s.word in (turn(vecs[base[i]]) + vecs[base[j]], turn(vecs[base[j]]) + vecs[base[i]])) / 2)
        if not all(x.is_Rational for x in q):
            return False
        k = next((i for i in range(len(base)) if q[i, i] > 0), None)
        if k is None or tidy(q - q[:, k] * q[k, :] / q[k, k]) != sp.zeros(len(base)):
            return False                            # not the norm of one combination of these vectors
        v = q[:, k] / sp.sqrt(q[k, k])
        if not all(x.is_Rational for x in v):
            return False
        (more if c > 0 else less).append((abs(c), v))
    if len(less) != 1 or not more:
        return False
    ts = [sp.Dummy(f"t{i}") for i in range(len(more))]
    c0, v0 = less[0]
    eqs = [sum((t * v[i] for t, (_, v) in zip(ts, more)), -c0 * v0[i]) for i in range(len(base))]
    if any(e.is_number and e != 0 for e in eqs):
        return False
    try:
        lpmin(ts[0], [*[sp.Eq(e, 0) for e in eqs if e != 0], *[f for t, (c, _) in zip(ts, more) for f in (t <= c, t >= -c)]])
    except InfeasibleLPError:
        return False
    return True


def by_facts(d, rel, given, least=()):
    """Prove d > 0 or d >= 0 as a sum of positive multiples of the facts, as in 2θ > a + b from θ > a and θ > b. The facts in least are only >= 0."""
    d = grow(-d if rel in ("<", r"\leq") else d)
    given, least = ([grow(g) for g in gs if isinstance(g, sp.Basic) and g.free_symbols] for gs in (given, least))
    for s in sorted({s for e in [d, *given, *least] for s in e.free_symbols if isinstance(s, Ranged)}, key=str):
        for f, e in ((s - s.dom[0], s.dom[2][0]), (s.dom[1] - s, s.dom[2][1])):
            if not f.has(sp.oo, -sp.oo):
                (least if e in "[]" else given).append(grow(f))
    names_ = sorted(d.free_symbols.union(*[g.free_symbols for g in [*given, *least]]), key=str)
    if not given and not least or len(names_) > 8 or not all(e.is_polynomial(*names_) and sp.Poly(e, *names_).total_degree() == 1 for e in [d, *given, *least]):
        return False
    facts = [*given, *[s for s in names_ if s.is_positive], *least, *[s for s in names_ if s.is_nonnegative and not s.is_positive]]
    firm = len(given) + sum(bool(s.is_positive) for s in names_)
    ts = [sp.Dummy(f"t{i}") for i in range(len(facts))]
    rest = sp.Poly(d - sum(t * f for t, f in zip(ts, facts)), *names_)
    zero = [rest.coeff_monomial(s) for s in names_]
    try:                                            # the largest constant c with d = c + Σ t_i fact_i
        low, at_ = lpmin(-rest.coeff_monomial(1), [*[sp.Eq(z, 0) for z in zero if z != 0], *[t >= 0 for t in ts]])
    except (InfeasibleLPError, UnboundedLPError, ValueError):
        return False
    return -low > 0 or -low == 0 and (rel in (r"\leq", r"\geq") or any(at_.get(t, 0) > 0 for t in ts[:firm]))


def by_squares(d, rel):
    """Prove d >= 0 for d made of inner products: a sum of squares of vectors, or the Cauchy-Schwarz inequality. Returns the reason, or None."""
    d = grow(-d if rel == r"\leq" else d)
    es = [s for s in d.free_symbols if isinstance(s, Atom) and s.kind == "inner"]
    if not es or any(isinstance(s, Atom) and s.kind != "inner" for s in d.free_symbols):
        return None
    halves = {}
    for s in es:
        if s.square:
            halves[s] = s
    entry = {s: within(1, lambda: cell(turn(s.word[:1])) * cell(s.word[1:])) for s in es if s not in halves and len(s.word) == 2 and s.word[1].c == 1}      # 1ᵀ(v² ⊙ q) is a sum of v_i² q_i
    entry = {s: f for s, f in entry.items() if f is not None}
    halves.update({s: s for s, f in entry.items() if f.is_nonnegative})
    vecs = {s: tuple(s.word[len(s.word) // 2:]) for s in halves if s not in entry}
    cross = {}
    for s in es:
        for (p, v), (q, w) in itertools.combinations_with_replacement(vecs.items(), 2):
            if p != q and s.word in (turn(v) + w, turn(w) + v):
                cross[s] = (p, q)
    for s in entry:
        for p, q in itertools.combinations([p for p in halves if p in entry and p != s], 2):
            if s not in cross and entry[p].free_symbols | entry[q].free_symbols and grow(entry[p] * entry[q] - entry[s]**2) == 0:
                cross[s] = (p, q)
    if d.is_polynomial(*es) and sp.Poly(d, *es).total_degree() == 1 and all(s in halves or s in cross for s in es):
        ps = list(halves)                           # d = Σ Q_ij u_iᵀu_j
        p = sp.Poly(d, *es)
        q = Matrix(len(ps), len(ps), lambda i, j: p.coeff_monomial(ps[i]) if i == j else sum(p.coeff_monomial(s) for s, (a, b) in cross.items() if {a, b} == {ps[i], ps[j]}) / 2)
        c = p.coeff_monomial(1)
        if c.is_nonnegative and q.is_symmetric() and all(grow(sp.expand(q.extract(r, r).det())).is_nonnegative for k in range(1, len(ps) + 1) for r in itertools.combinations(range(len(ps)), k)):
            return "It is a sum of squares."
    lengths = {s: sp.Dummy("u", **({"positive": True} if s.is_positive else {"nonnegative": True})) for s in halves}
    for way in (1, -1, 2):                          # |uᵀv| <= ‖u‖ ‖v‖
        k = {s: sp.Dummy("k", nonnegative=True) for s in cross}
        put = {**{s: u**2 for s, u in lengths.items()}}
        if way == 2:
            e = grow(d)
            if not cross or not all(e.is_polynomial(s) and all(m[0] in (0, 2) for m in sp.Poly(e, s).monoms()) for s in cross):
                continue
            for s, (a, b) in cross.items():
                e = grow(e.subs(s, sp.Symbol("√", nonnegative=True)).subs(sp.Symbol("√", nonnegative=True)**2, a * b - k[s]))
            e = grow(sp.powdenest(e.xreplace(put), force=True))
        else:
            e = grow(sp.powdenest(d.xreplace({s: way * (lengths[a] * lengths[b] - k[s]) for s, (a, b) in cross.items()}).xreplace(put), force=True))
        if e.is_nonnegative:
            return "Because $|\\mathbf{u}^\\top\\mathbf{v}|\\leq\\lVert\\mathbf{u}\\rVert\\,\\lVert\\mathbf{v}\\rVert$ (Cauchy–Schwarz)."
    return None


def one_term(d, rel, spans):
    """x_i² <= Σ x_j²: a sum is at least each of its terms when no term is negative."""
    if rel not in (r"\leq", r"\geq"):
        return None
    top, bottom = sp.fraction(sp.together(d if rel == r"\geq" else -d))
    if not bottom.is_positive:
        return None
    top = grow(top)
    for s in top.atoms(sp.Sum):
        c = top.coeff(s)
        rest = grow(top - c * s)
        if len(s.limits) != 1 or not c.is_nonnegative or rest.has(sp.Sum) or c == 0:
            continue
        j, lo, hi = s.limits[0]
        if not s.function.is_nonnegative:
            continue
        for i in {q for x in rest.atoms(sp.Indexed) for q in x.indices}:
            if grow(rest + c * s.function.xreplace({j: i})) == 0 or grow(rest + c * s.function.subs(j, i)) == 0:
                if i.is_Symbol and (lo, hi) in {(a, b) for a, b in spans.get(i.name, ())} or i.is_Integer and lo.is_Integer and i >= lo and hi.is_integer:
                    need = "" if i.is_Integer and hi.is_Integer else rf" when ${tex(i)}\leq {tex(hi)}$" if i.is_Integer else rf" when ${tex(lo)}\leq {tex(i)}\leq {tex(hi)}$"
                    return f"The sum contains this term{need}, and no term of it is negative."
    return None


def curved(g, x):
    """1 if g is convex in x on an interval where it is defined, -1 if it is concave, 0 if neither is clear."""
    for q in sp.preorder_traversal(g):
        if not q.has(x) or q == x:
            continue
        b = q.base if q.is_Pow and not (q.exp.is_integer and q.exp.is_nonnegative) else q.args[0] if isinstance(q, sp.log) else None
        if b is not None and b.has(x) and not b.is_positive and not (b.is_polynomial(x) and sp.degree(b, x) == 1 and not (q.is_Pow and q.exp.is_integer)):
            return 0                                # there may be a pole or a gap inside
        if not (q.is_Add or q.is_Mul or q.is_Pow or isinstance(q, (sp.log, sp.exp))):
            return 0
    y = sp.Dummy(x.name, **({"positive": True} if x.is_positive else {"real": True}))
    h = sp.simplify(sp.diff(g.xreplace({x: y}), y, 2))
    return 0 if h == 0 else 1 if ordered(h, r"\geq") else -1 if ordered(h, r"\leq") else 0


def root_of(g):
    """z with z**2 == g for a product of even powers, or None."""
    fs = [f.as_base_exp() for f in sp.Mul.make_args(g)]
    return sp.Mul(*[b**(e / 2) for b, e in fs]) if all(e.is_Integer and e > 0 and e % 2 == 0 for _, e in fs) else None


def by_jensen(d, rel):
    """Prove d >= 0 from Var[Z] >= 0, from E[g(X)] >= g(E[X]) for convex g, and from Cov[Z, W]^2 <= Var[Z] Var[W]. Returns the reason, or None."""
    es = sorted((s for s in sp.sympify(d).free_symbols if isinstance(s, Atom) and s.kind == "E" or isinstance(s, Cond)), key=str)
    body = lambda s: s.word[0] if isinstance(s, Atom) else s.law[1]
    put, whys, spreads = {}, {}, {}

    def mean(z, s):
        return expect(z, s.word[1]) if isinstance(s, Atom) else condition(z, set(s.law[2:]), s.apart)

    def use(s, low, why, c=1):
        j = sp.Dummy("J", nonnegative=True)
        put[s], whys[j] = low + c * j, why
        return j
    for s in es:
        g, on = body(s), set(s.law[2:]) if isinstance(s, Cond) else set()
        bar = rf"\mid {', '.join(map(tex, s.law[2:]))}" if on else ""
        xs = [x for x in randoms(g) if not roots([x]) <= on]
        x = xs[0] if len(xs) == 1 else None
        if isinstance(s, Atom) and x is not None:   # E[g(X)] >= E[g(E[X | Y])]
            low = [(q, c) for q in es if q != s and isinstance(q, Atom) for c in randoms(body(q)) if isinstance(c, Cond) and c.law[1] == x and g.xreplace({x: c}) == body(q)]
            c = curved(g, x) if low else 0
            if c:
                use(s, low[0][0], rf"$\operatorname{{Var}}\left[{tex(x)}\mid {', '.join(map(tex, low[0][1].law[2:]))}\right]\geq0$" if g == x**2 else f"${tex(g)}$ is {'convex' if c > 0 else 'concave'} in ${tex(x)}$ (Jensen's inequality)", c)
                continue
        z = root_of(g)
        if z is not None:
            spreads[z, frozenset(on)] = use(s, mean(z, s)**2, rf"$\operatorname{{Var}}\left[{tex(z)}{bar}\right]\geq0$")
        elif x is not None and g != x and (c := curved(g, x)):
            use(s, g.xreplace({x: mean(x, s)}), f"${tex(g)}$ is {'convex' if c > 0 else 'concave'} in ${tex(x)}$ (Jensen's inequality)", c)
    if not put:
        return None
    pairs = {}
    for s in es:                                    # E[ZW] = E[Z] E[W] + C
        on = frozenset(s.law[2:]) if isinstance(s, Cond) else frozenset()
        for (z, on1), (w, on2) in itertools.combinations(spreads, 2):
            if s not in put and on1 == on2 == on and body(s) == z * w:
                c = sp.Dummy("C", real=True)
                put[s], pairs[c] = mean(z, s) * mean(w, s) + c, (spreads[z, on], spreads[w, on], z, w)
    e = d
    for _ in range(3):
        e = grow(e.xreplace(put))
    for c, (v, w, z, y) in pairs.items():
        if e.has(c) and e.is_polynomial(c) and all(m[0] in (0, 2) for m in sp.Poly(e, c).monoms()):
            k = sp.Dummy("K", nonnegative=True)
            e = grow(e.subs(c, sp.Symbol("√", nonnegative=True)).subs(sp.Symbol("√", nonnegative=True)**2, v * w - k))
            whys[k] = rf"$\operatorname{{Cov}}\left[{tex(z)}, {tex(y)}\right]^2\leq\operatorname{{Var}}\left[{tex(z)}\right]\operatorname{{Var}}\left[{tex(y)}\right]$ (Cauchy–Schwarz)"
    if ordered(e, rel):
        return f"Because {' and '.join(dict.fromkeys(w for j, w in whys.items() if e.has(j)))}." if e != 0 else ""
    return None


def by_convexity(d, rel, depth=2):
    """Prove d >= 0 (or >, <=, <) with one variable x: d is convex in x and is not negative where its derivative is 0, or d grows from a value that is not negative.
    Returns the reason, or None."""
    g, strict = d if rel in (r"\geq", ">") else -d, rel in ("<", ">")
    if g.has(sp.Abs, sp.sign, sp.Max, sp.Min, sp.Piecewise, sp.floor, sp.ceiling, sp.Heaviside, sp.KroneckerDelta, sp.Indexed, AppliedUndef, sp.Sum, sp.Product, sp.Integral, sp.I):
        return None
    inside = set()                                  # names inside atoms such as xᵀAx cannot be the variable
    for a in g.atoms(Atom):
        inside |= a.word[0].free_symbols if a.kind == "E" else set().union(*[symbols(l) for l in a.word])

    def enough(e, s):
        """Is e > 0 (or e >= 0) everywhere?"""
        if len(e.free_symbols) == 1:                # do not try to prove what a few values refute
            v = next(iter(e.free_symbols))
            for q in (0.03, 0.2, 0.5, 0.8, 0.97) if isinstance(v, Ranged) else (0.01, 0.3, 1, 2.5, 6, 20) if v.is_positive else (-9, -2.5, -1, -0.2, 0.2, 1, 2.5, 9):
                if isinstance(v, Ranged):
                    q = v.dom[0] + (v.dom[1] - v.dom[0]) * q
                w = sp.N(e.subs(v, q))
                if w.is_number and w.is_real and w < -1e-9:
                    return False
        waves = [t for t in e.atoms(sp.sin, sp.cos)]
        if len(waves) == 1:                         # 1 - cos(x): look at both ends of [-1, 1]
            c = sp.Dummy(real=True)
            q = e.xreplace({waves[0]: c})
            if q.is_polynomial(c) and sp.degree(q, c) == 1:
                return all(enough(q.subs(c, k), s) for k in (-1, 1)) or bool(depth and by_convexity(e, ">" if s else r"\geq", depth - 1))
        return bool((e.is_positive if s else e.is_nonnegative) or depth and (ordered(e, ">" if s else r"\geq") or by_convexity(e, ">" if s else r"\geq", depth - 1)))
    needs = [e for e, _ in demands(g) if not e.is_positive]
    known = {s: sp.Dummy(s.name, positive=True) for e in needs for s in [e] if isinstance(s, sp.Symbol) and s.is_positive is None and s.is_negative is None}
    for x in sorted((s for s in g.free_symbols if not isinstance(s, Atom) and s not in inside and not label(s)), key=str):
        tries = []
        mine = [e for e in needs if e.has(x)]
        others = {s: v for s, v in known.items() if s != x}
        if len(mine) == 1 and grow(mine[0]).is_polynomial(x) and sp.degree(mine[0], x) == 1:
            p, q = sp.Poly(grow(mine[0]), x).all_coeffs()
            if p.is_nonzero:
                y = sp.Dummy(x.name, positive=True)     # p x + q = y > 0
                tries.append((y, (y - q) / p))
        elif not mine:
            y = sp.Dummy(x.name, real=True)
            tries.append((y, y))
        if isinstance(x, Ranged):
            tries.append((x, x))
        elif x.is_positive or x.is_nonnegative:
            y = sp.Dummy(x.name, positive=True)
            tries.append((y, y))
        for y, as_y in tries:
            e = g.xreplace({x: as_y}).xreplace(others)
            bends = lambda q: (q.is_Pow and q.base.has(y) and not (q.exp.is_integer and q.exp.is_nonnegative) or isinstance(q, sp.log) and q.has(y))

            def above(b):
                """Is b > 0? Looks at one factor at a time, such as 1 - p with p in (0, 1)."""
                sign = 1
                for f in [] if b.is_positive else sp.Mul.make_args(sp.factor(b)):
                    f, n = f.as_base_exp()
                    one = len(f.free_symbols) == 1 and isinstance(next(iter(f.free_symbols)), Ranged)
                    if f.is_positive or one and ordered(f, ">"):
                        continue
                    if not (f.is_negative or one and ordered(f, "<")) or not n.is_integer:
                        return False
                    sign *= (-1)**n
                return sign == 1
            if any(not (above(b) or b.is_nonzero and q.is_Pow and q.exp.is_integer) for q in sp.preorder_traversal(e) if bends(q) for b in [q.base if q.is_Pow else q.args[0]]):
                continue
            if any(isinstance(q, (sp.tan, sp.cot, sp.sec, sp.csc, sp.gamma, sp.loggamma)) and q.has(y) for q in sp.preorder_traversal(e)):
                continue
            d1 = sp.simplify(sp.diff(e, y))
            back = lambda v: sp.simplify(as_y.subs(y, v)).xreplace({v_: s for s, v_ in others.items()})
            if (h := sp.simplify(sp.diff(d1, y))) != 0 and enough(h, False):
                guesses = [sp.Integer(0), sp.Integer(1), sp.Rational(1, 2), sp.Integer(-1), *sorted(e.free_symbols - {y}, key=str)]
                for r in [q for q in guesses if vanishes(d1.subs(y, q))][:1] or within(3, lambda: sp.solve(d1, y), []) or []:
                    if isinstance(r, dict) or r.has(sp.LambertW, sp.I) or not vanishes(d1.subs(y, r)):
                        continue
                    if isinstance(y, Ranged):
                        lo, hi = y.dom[:2]
                        if not (isinstance(r, Ranged) and r.dom == y.dom or r.is_number and lo.is_number and hi.is_number and lo < r < hi):
                            continue
                    elif not (r.is_positive if y.is_positive else r.is_real):
                        continue
                    low = sp.simplify(sp.expand_log(e.subs(y, r), force=False))
                    past = low == 0 and strict and x.is_positive and as_y.subs(y, r).is_nonpositive and enough(h, True)       # e^x > 1 + x for x > 0
                    if low == 0 and (not strict or past) or low != 0 and enough(low, strict):
                        return f"The difference is convex in ${tex(x)}$, and its smallest value is ${tex(low.xreplace({v_: s for s, v_ in others.items()}))}$, at ${tex(x)}={tex(back(r))}$."
            if e.free_symbols == {y}:
                lo, hi = domain(y).args[:2] if domain(y) is not sp.S.Reals else (-sp.oo, sp.oo)
                roots = within(3, lambda: sp.solveset(d1, y, sp.Interval.open(lo, hi)))
                if isinstance(roots, sp.FiniteSet) and len(roots) < 6 and all(r.is_real for r in roots):
                    ends = [within(2, lambda: sp.limit(e, y, q, side)) for q, side in ((lo, "+"), (hi, "-"))]
                    values = [sp.simplify(e.subs(y, r)) for r in roots]
                    if all(v is not None and (v.is_extended_nonnegative if not strict else v.is_extended_positive) for v in ends + values):
                        low, at_ = min(zip(values, roots), key=lambda q: sp.N(q[0]))
                        return f"The derivative of the difference is 0 only at ${tex(x)}={',\\;'.join(tex(back(r)) for r in roots)}$. The smallest value there is ${tex(low)}$, and the difference is not negative at either end."
            if y.is_positive and not isinstance(y, Ranged) and as_y == y and enough(d1, False):
                low = within(2, lambda: sp.limit(e, y, 0, "+"))
                if low is not None and not low.has(sp.Limit, sp.nan, sp.zoo, sp.AccumBounds) and low != sp.oo and (low.is_nonnegative if not strict else low.is_positive or low == 0 and d1.is_positive):
                    return f"The difference does not decrease in ${tex(x)}$, and it starts from ${tex(low.xreplace({v_: s for s, v_ in others.items()}))}$ at ${tex(x)}=0$."
    return None


def undone(x):
    """Is this a piece that SymPy could not find, such as a sum or an integral that diverges?"""
    return x.has(sp.Integral, sp.Limit, sp.nan, sp.oo, -sp.oo) or any(q.is_infinite for t in x.atoms(sp.Sum) for l in t.limits for q in l[1:])


def pieces(p):
    """[(value, condition)] of a Piecewise. The value is None where SymPy found none. Cases in which a side has no value are left out."""
    before, out, each = [], [], []
    for x, c in p.args:                             # φ² = 1 is φ = 1 and φ = -1, one at a time
        for q in sp.Or.make_args(c) if isinstance(c, (sp.Or, sp.Eq)) else [c]:
            v = next(iter(q.free_symbols)) if isinstance(q, sp.Eq) and len(q.free_symbols) == 1 else None
            sols = [r for r in within(2, lambda: sp.solve(q.lhs - q.rhs, v), []) if okay(v, r)] if v is not None and q.lhs != v else []
            some = [f for f in sp.Mul.make_args(q.lhs) if f.is_Symbol] if isinstance(q, sp.Eq) and q.rhs == 0 and q.lhs.is_Mul else []
            each += [(x, sp.Eq(v, r)) for r in sols] if 1 < len(sols) < 5 else [(x, sp.Eq(f, 0)) for f in some if okay(f, sp.Integer(0))] if len(some) > 1 and len(some) == len([f for f in sp.Mul.make_args(q.lhs) if f.free_symbols]) else [(x, q)]      # ηλ = 0
    for x, c in each:
        c, before = sp.And(c, *[sp.Not(q) for q in before]), before + [c]
        c = within(2, lambda: sp.simplify_logic(c), c)
        if c == False:
            continue
        never = False
        for q in sp.And.make_args(c):
            if isinstance(q, sp.Eq) and len(q.free_symbols) == 1:
                v = next(iter(q.free_symbols))
                sols = [r for r in within(2, lambda: sp.solve(q.lhs - q.rhs, v), []) if okay(v, r)]
                never = never or not sols
                x = x.subs(v, sols[0]) if len(sols) == 1 else x
        if never or x.has(sp.nan, sp.zoo):
            continue
        out.append((None if undone(x) else x, c))
    return out


def branches(rest):
    """Split off the cases in which a side is not defined, such as an integral that diverges."""
    if not any(e.has(sp.Piecewise) for e in rest):
        return rest, ""
    out, when = [], sp.true
    for e in rest:
        p = within(4, lambda: sp.piecewise_fold(e), e)
        if not isinstance(p, sp.Piecewise):
            out.append(p)
            continue
        found = pieces(p)
        good = [(x, c) for x, c in found if x is not None]
        if not good:
            return rest, ""
        if len(good) < len(found):
            when = sp.And(when, sp.Or(*[c for _, c in good]))
        out += [x for x, _ in good if within(4, lambda: sp.simplify(x), x) != 0]
    return (rest, "") if when == False else (out, "" if when is sp.true else tex(when))


def whose(v):
    """Two variables with the same mean and variance need not have the same distribution, but two draws of one sample do."""
    return "" if lawof(v)[0] != "moments" else v.base.label.name if isinstance(v, sp.Indexed) else v.iid or v.name


def same_terms(e):
    """Is Σ f_i - Σ g_i zero because f_i = g_i for every i? The sums inside a term count as plain numbers, and e^s as a positive one."""
    if not isinstance(e, sp.Basic) or not e.has(sp.Sum):
        return False
    groups = {}
    for t in sp.Add.make_args(rebound(e)):
        outer = [q for q in sp.Mul.make_args(t) if isinstance(q, sp.Sum)]
        if len(outer) != 1:
            return False
        same = {l[0]: sp.Symbol(f"_term{k}", integer=True) for k, l in enumerate(outer[0].limits)}       # the index has one name in every sum
        groups.setdefault(tuple(l.xreplace(same) for l in outer[0].limits), []).append(t.xreplace({outer[0]: sp.Integer(1)}) * outer[0].function.xreplace(same))
    plain_, powers = {}, {}

    def opaque(f):
        if isinstance(f, (sp.Sum, sp.Product, sp.Integral, sp.Indexed)):
            return plain_.setdefault(f, sp.Dummy(real=True))
        if isinstance(f, sp.exp):
            out = sp.Integer(1)
            for t in sp.Add.make_args(sp.expand_mul(f.args[0])):
                k, s = t.as_coeff_Mul()
                out *= powers.setdefault(opaque(s), sp.Dummy(positive=True))**k if s != 1 else sp.exp(k)
            return out
        return f.func(*[opaque(a) for a in f.args]) if f.args else f
    return all(sp.cancel(sp.together(opaque(sp.Add(*fs)))) == 0 for fs in groups.values())


def standard(e):
    """e with sums in one form, so that equal sums cancel. Atoms such as xᵀx become sums when e also has entries."""
    def go():
        x = e.xreplace({a: Atom("E", (a.word[0].xreplace({v: Random("_" + whose(v), lawof(v))}), a.word[1]), a.name.replace(tex(v), "_" + whose(v))) for a in e.free_symbols if isinstance(a, Atom) and a.kind == "E" for v in randoms(a.word[0])
                        if len(randoms(a.word[0])) == 1 and not isinstance(v, Cond)})       # E[Y] = E[X] when X and Y have the same distribution
        try:
            if x.has(sp.Indexed) or any(isinstance(a, Atom) and any(l.name in SPECIAL or entry_of(q, l) for l in letters(a) for q in e.free_symbols if isinstance(q, sp.Symbol) and not isinstance(q, Atom) and not label(q)) for a in x.free_symbols):
                x = spell(x)
        except MathError:
            pass
        x = canon(x)
        return e if within(3, lambda: grow(x)) is None else grow(x)
    return within(5, go, e) if e.has(sp.Sum, sp.Product) or any(isinstance(a, Atom) for a in e.free_symbols) else e


def rebound(e):
    """e with the index of each sum, product, and integral renamed by its depth, so that equal ones look equal. SymPy's as_dummy gives nested sums the same index."""
    kinds = (sp.Sum, sp.Product, sp.Integral)
    if not isinstance(e, sp.Basic) or not e.args or not e.has(*kinds):
        return e
    if not isinstance(e, kinds):
        return e.func(*[rebound(a) for a in e.args])
    f, lims = rebound(e.function), [sp.Tuple(*[rebound(q) for q in l]) for l in e.limits]
    n = max([int(l[0].name[1:]) + 1 for q in (f, *lims) for t in q.atoms(*kinds) for l in t.limits], default=0)
    new = {l[0]: Bound(f"_{n + i}", **{k: v for k, v in l[0].assumptions0.items() if k in ("integer", "positive", "nonnegative", "real") and v}) for i, l in enumerate(lims)}
    return e.func(f.xreplace(new), *[l.xreplace(new) for l in lims])


def canon(e):
    """Each finished sum in one form: ∑_{k=1}^{n-1} x_{k+1} becomes ∑_{k=1}^{n} x_k - x_1."""
    depth = lambda f: max([int(l[0].name[2:]) + 1 for q in f.atoms(sp.Sum) for l in q.limits if l[0].name[:2] == "__"], default=0)
    kept = lambda f: f.replace(lambda x: isinstance(x, sp.Indexed) and isinstance(x.base.label, Twin), lambda x: x.base[tuple(sorted(x.indices, key=sp.default_sort_key))])       # S_ij = S_ji

    def flat(f):
        """The factors of f, with each sum among them opened: (Σ a_j)² is one sum over j and k."""
        c, lims = [], []
        for q in sp.Mul.make_args(f):
            b, n = (q.base, int(q.exp)) if q.is_Pow and q.exp.is_Integer and 0 < q.exp <= 3 else (q, 1)
            if not isinstance(b, sp.Sum):
                c.append(q)
                continue
            for _ in range(n):
                new = {l[0]: sp.Dummy(l[0].name, integer=True) for l in b.limits}
                g, more = flat(b.function.xreplace(new))
                c.append(g)
                lims += more + [(new[l[0]], *[x.xreplace(new) for x in l[1:]]) for l in b.limits]
        return sp.Mul(*c), lims

    def one(t):
        f, more = flat(t.function)
        lims = more + [tuple(l) for l in t.limits]
        if f.has(sp.exp):                           # 1/(1 + e^(-s)) is e^s/(1 + e^s)
            inner_ = {q: sp.Dummy(real=True) for q in f.atoms(sp.Sum, sp.Indexed)}
            f = within(2, lambda: sp.cancel(sp.together(f.xreplace(inner_))), f.xreplace(inner_)).xreplace({b: a for a, b in inner_.items()})
        else:
            f = grow(f)
        extra = sp.Integer(0)
        if f.is_Add and any(q.has(sp.Sum) and flat(q)[1] for q in f.args):
            return sp.Add(*[one(sp.Sum(q, *lims)) for q in f.args])
        if f.is_Add:
            return sp.Add(*[one(sp.Sum(q, *lims)) for q in f.args])
        c, f = f.as_independent(*[l[0] for l in lims], as_Add=False)
        for l in list(lims):                        # a sum over i of something without i
            if len(lims) > 1 and not f.has(l[0]) and not any(x.has(l[0]) for m in lims if m is not l for x in m[1:]):
                c *= l[2] - l[1] + 1
                lims.remove(l)
        n0 = depth(f)
        if len(lims) == 1:
            k, lo, hi = lims[0]
            if isinstance(f, sp.log) and (f.args[0] - k).is_Integer and lo.is_Integer and lo + f.args[0] - k >= 1:      # Σ ln k is ln n!
                return c * (sp.log(sp.factorial(f.args[0].xreplace({k: hi}))) - sp.log(sp.factorial(f.args[0].xreplace({k: lo}) - 1)))
            f = forward(f, k, lo, hi)
            shifts = [i - k for q in f.atoms(sp.Indexed) for i in q.indices if (i - k).is_Integer]
            if shifts and min(shifts) != 0:
                q = min(shifts)
                f, lo, hi = f.subs(k, k - q), lo + q, hi + q
            free = lambda j: sums_free(f.subs(k, j))
            q = hi.as_coeff_Add()[0]
            if hi.free_symbols and q.is_Integer and 0 < abs(q) <= 5:
                m = hi - q
                extra += sp.Add(*[free(m + j) for j in range(1, int(q) + 1)]) if q > 0 else -sp.Add(*[free(m - j) for j in range(int(-q))])
                hi = m
            if lo.is_Integer and hi.free_symbols and lo != 1 and abs(lo - 1) <= 5:
                extra += sp.Add(*[free(sp.Integer(j)) for j in range(int(lo), 1)]) if lo < 1 else -sp.Add(*[free(sp.Integer(j)) for j in range(1, int(lo))])
                lo = sp.Integer(1)
            b = Bound(f"__{n0}", integer=True)
            return c * (sp.Sum(kept(f.xreplace({k: b})), (b, lo, hi)) + extra)
        vs = [l[0] for l in lims]
        if len(lims) > 4 or any(q.has(*vs) for l in lims for q in l[1:]):
            return c * sp.Sum(f, *lims)
        best = None
        for order in itertools.permutations(lims):
            new = {l[0]: Bound(f"__{n0 + i}", integer=True) for i, l in enumerate(order)}
            t = sp.Sum(kept(f.xreplace(new)), *[(new[l[0]], *l[1:]) for l in order])
            if best is None or sp.srepr(t) < sp.srepr(best):
                best = t
        return c * best

    def product(t):
        """∏ x_i² is (∏ x_i)²."""
        if len(t.limits) != 1:
            return t
        k, lo, hi = t.limits[0]
        out = sp.Integer(1)
        for q in sp.Mul.make_args(forward(t.function, k, lo, hi)):
            b, c = q.as_base_exp()
            b, c = (b, c) if c.is_Integer else (q, sp.Integer(1))
            s = Bound("__0", integer=True)
            out *= sp.Product(b.xreplace({k: s}), (s, lo, hi))**c if not b.has(sp.Product, sp.Sum) else sp.Product(b, (k, lo, hi))**c
        return out
    if e.has(sp.Product):
        e = e.replace(lambda x: isinstance(x, sp.Product), product)
    out = []
    for t in sp.Add.make_args(grow(e)):
        f, lims = flat(t)
        out.append(t.replace(lambda x: isinstance(x, sp.Sum), one) if len([q for q in sp.Mul.make_args(t) if q.is_Pow and isinstance(q.base, sp.Sum) and q.exp.is_Integer and q.exp > 0 or isinstance(q, sp.Sum)]) < 2 and not any(q.is_Pow and isinstance(q.base, sp.Sum) and q.exp.is_Integer and q.exp > 0 for q in sp.Mul.make_args(t)) or len(lims) > 4 else one(sp.Sum(f, *lims)))
    return kept(sp.Add(*out))


def forward(f, k, lo, hi):
    """The terms of a sum in the other order when most indices run backwards, as in x_{n-i+1}."""
    back = lambda g: sum(1 if sp.Poly(i, k).coeff_monomial(k) == -1 else -1 for q in g.atoms(sp.Indexed) for i in q.indices if i.has(k) and i.is_polynomial(k))
    n = 0 if f.has(sp.Sum, sp.Product) else back(f)
    g = f.subs(k, lo + hi - k) if n >= 0 and any(i.has(k) for q in f.atoms(sp.Indexed) for i in q.indices) else f
    return g if n > 0 or g != f and sp.srepr(grow(g)) < sp.srepr(grow(f)) else f


def shifted(d, given):
    """Is d >= 0 because every term of it is, once n is written as 3 + m for a condition n >= 3?"""
    new = {}
    for w in given:
        ns = [s for s in w.free_symbols if s.is_integer and grow(w).coeff(s) == 1]
        if len(ns) == 1 and grow(w - ns[0]).is_Integer:
            low = -grow(w - ns[0])
            new[ns[0]] = max(low, new.get(ns[0], low))
    d = grow(d.subs({n: c + sp.Dummy(integer=True, nonnegative=True) for n, c in new.items()}))
    return d.is_nonnegative or sp.factor(d).is_nonnegative


def range_sign(q):
    """1 or -1 when the declared ranges fix the sign of q, as for 1 - c with c in (0, 1). None otherwise."""
    rs = [s for s in q.free_symbols if isinstance(s, Ranged)] if isinstance(q, sp.Basic) else []
    if not rs or q.has(sp.Sum, sp.Product, sp.Integral, sp.Limit):
        return None
    for _ in range(3):                              # c in (0, 1/a) is u/a with u in (0, 1)
        put = {s: s.dom[0] + (s.dom[1] - s.dom[0]) * Ranged("@" + s.name, (sp.Integer(0), sp.Integer(1), s.dom[2]), real=True, **({"nonnegative": True} if s.dom[2][0] == "[" else {"positive": True}))
               for s in q.free_symbols if isinstance(s, Ranged) and not (s.dom[0].is_number and s.dom[1].is_number) and not s.dom[0].has(sp.oo) and not s.dom[1].has(sp.oo)}
        q = q.xreplace(put)
        if not put:
            break
    out = 1
    for f in sp.Mul.make_args(sp.factor(sp.together(q))):
        b, p = f.as_base_exp()
        s = 1 if b.is_positive else -1 if b.is_negative else 1 if by_facts(b, ">", []) else -1 if by_facts(-b, ">", []) else None
        if s is None or not p.is_real or s == -1 and not p.is_integer:
            return None
        out *= 1 if s == 1 or p.is_even else -1 if p.is_odd else 0
    return out or None


def by_factors(d, rel):
    """Prove d >= 0 or d <= 0 from the signs of its factors, as for η(η - 2)‖w‖² with η in (0, 1)."""
    if d.has(sp.Integral, sp.Limit, sp.Piecewise, sp.nan, sp.zoo) or not d.is_real:
        return False
    out, strict = 1, True
    for f in sp.Mul.make_args(sp.factor(sp.together(d))):
        b, p = f.as_base_exp()
        s = 1 if f.is_positive else -1 if f.is_negative else range_sign(f)
        if s is None:
            if not (f.is_nonnegative or f.is_nonpositive or b.is_real and p.is_even and p.is_positive):
                return False
            s, strict = -1 if f.is_nonpositive and not f.is_nonnegative else 1, False
        out *= s
    return out == (1 if rel in (">", r"\geq") else -1) and (strict or rel in (r"\leq", r"\geq"))


def with_signs(x):
    """|1 - c| is 1 - c when c is in (0, 1), and max(c, 1) is 1."""
    if is_mat(x):
        return x.applyfunc(with_signs)
    if not isinstance(x, sp.Basic) or not x.has(sp.Abs, sp.Max, sp.Min) or not any(isinstance(s, Ranged) for s in x.free_symbols):
        return x

    def pick(q):
        out = []
        for u in q.args:
            for v in list(out):
                s = range_sign(u - v)
                if s is not None:
                    if (s == 1) == isinstance(q, sp.Max):
                        out.remove(v)
                    else:
                        break
            else:
                out.append(u)
        return q.func(*out)
    y = x.replace(sp.Abs, lambda u: u * s if (s := within(1, lambda: range_sign(u))) else sp.Abs(u))
    return y.replace(lambda q: isinstance(q, (sp.Max, sp.Min)), lambda q: within(1, lambda: pick(q), q))


def sign_given(d, given):
    """The sign of d when that follows from the numbers known to be positive, such as the variance 1 - r². None otherwise."""
    for i, g in enumerate(given):                   # 1 - r² has the factors 1 - r and 1 + r, whose signs are not known
        for q in () if g.is_number else (sp.cancel(d / g), sp.cancel(d * g)):
            if q.is_number or sp.count_ops(q) < sp.count_ops(d):
                return sign_given(q, given)
    out = 1
    for f in sp.Mul.make_args(sp.factor(d)):
        b, p = f.as_base_exp()
        s = 1 if b.is_positive else -1 if b.is_negative else range_sign(b)
        if s is None or s == -1 and not p.is_integer:
            return None
        out *= 1 if s == 1 or p.is_even else -1 if p.is_odd else 0
    return out or None


def by_cases(rest):
    """When δ_{1j}, ..., δ_{Kj} appear, look at j = 1, ..., K one at a time. A Bernoulli variable is 0 or 1."""
    coins = sorted({x for e in rest if isinstance(e, sp.Basic) for x in e.free_symbols if isinstance(x, Random) and x.law[0] == "bernoulli"}, key=str)
    if coins and len(coins) < 5 and all(within(3, lambda: vanishes(e.xreplace(dict(zip(coins, map(sp.Integer, q))))), False) for q in itertools.product((0, 1), repeat=len(coins)) for e in rest):
        return dict(status="true")
    ds = {d for e in rest if isinstance(e, sp.Basic) for d in e.atoms(sp.KroneckerDelta) if any(x.is_Integer for x in d.args)}
    js = {x for d in ds for x in d.args if isinstance(x, sp.Symbol) and not label(x)}
    if len(js) != 1 or any(not (d.args[0].is_Integer or d.args[1].is_Integer) or not js & set(d.args) for d in ds):
        return None
    j, top = next(iter(js)), max(int(x) for d in ds for x in d.args if x.is_Integer)
    if top > 12:
        return None
    zero = lambda e: e == 0 or within(4, lambda: vanishes(e), False)
    if not all(zero(fill(e, {j.name: sp.Integer(m)})) for m in range(1, top + 1) for e in rest):
        return None
    if all(zero(e.xreplace({d: sp.Integer(0) for d in ds})) for e in rest):
        return dict(status="true")
    return dict(status="true", tex=rf"\text{{when }}{tex(j)}\text{{ is }}" + (r",\ ".join(map(str, range(1, top))) + r"\text{ or }" if top > 1 else "") + str(top))


def up_to_constant(a, b):
    """Compare antiderivatives, which are fixed only up to a constant."""
    d = grow(a - b) if not is_any(a) and not is_any(b) else None
    cs = d.atoms(Constant) if d is not None else set()
    if d is None or any(d.coeff(c).free_symbols for c in cs) or d.has(*cs) and any(d.has(c) and not d.is_polynomial(c) for c in cs):
        return dict(status="open", note="An antiderivative is fixed only up to a constant, so I can compare it only when it stands alone or in a sum.")
    over = set().union(*[c.over for c in cs])
    d = d.subs({c: 0 for c in cs})
    out = [verdict(diff1(d, v), sp.Integer(0)) for v in sorted(over, key=str)] if d != 0 else []
    bad = [v for v in out if v["status"] != "true"]
    if bad and bad[0]["status"] == "false":
        return dict(status="false", note="The two sides differ by more than a constant.")
    return bad[0] if bad else dict(status="true", note="up to a constant")


def near(a, b, digits):
    if is_any(a) or is_any(b):
        return dict(status="open", note="I can check ≈ only between numbers.")
    x, y = number(a), number(b)
    if x is None or y is None:
        return dict(status="open", note="I can check ≈ only when both sides are numbers without names.")
    if digits is None:
        digits = 2
        ok = abs(x[0] - y[0]) <= sp.Float("0.005") * max(abs(x[0]), abs(y[0]))
        return dict(status="true" if ok else "false", **(dict(note="to within 0.5%") if ok else dict(tex=f"{tex(sp.N(a, 6))}\\text{{ and }}{tex(sp.N(b, 6))}")))
    one = sp.Rational(1, 10)**digits                # rounded or cut off at the last digit shown
    if a.is_Rational and (a / one).is_Integer and not (b.is_Rational and (b / one).is_Integer):
        a, b, x, y = b, a, y, x                     # the rounded side is b now
    v, shown = (x[0], sp.nsimplify(b)) if b.is_Rational else (y[0], sp.nsimplify(a)) if a.is_Rational else (x[0], y[0])
    ok = abs(v - shown) <= one / 2 * (1 + sp.Float("1e-12")) or 0 <= (v - shown) * (1 if v > 0 else -1) < one
    return dict(status="true", note="to the digits shown") if ok else dict(status="false", tex=rf"\text{{the value is }}{tex(sp.N(a, digits + 4) if b.is_Rational else sp.N(b, digits + 4))}")


HALVES = r"\operatorname{Re}", r"\operatorname{Im}"


def story(point, funs, sides, rel):
    """A counterexample in words."""
    where, halves = [], {s.name: v for s, v in point.items() if isinstance(s, sp.Symbol) and s.name.startswith(HALVES)}
    for n in sorted({k[len(HALVES[0]):] for k in halves}):
        where.append(f"{n}={tex(halves.get(HALVES[0] + n, 0) + sp.I * halves.get(HALVES[1] + n, 0))}")
    point = {s: v for s, v in point.items() if not (isinstance(s, sp.Symbol) and s.name in halves)}
    for s, v in point.items():
        s = s if isinstance(s, str) else tex(s)
        if s == "#":
            continue
        listed = re.match(r"\\left\[(.*?)_1\\;", s) if is_mat(v) else None
        if listed:                                  # x_1, x_2, ... of a sum over them
            where += [f"{listed[1]}_{{{i + 1}}}={tex(v[i, :].T if 'bf' in listed[1] or 'boldsymbol' in listed[1] else v[i, 0])}" for i in range(v.rows)]
        else:
            where.append(f"{s}={tex(v)}")
    if "#" in point:
        vs, rows = point["#"]
        name = tex(vs[0]) if len(vs) == 1 else f"({','.join(map(tex, vs))})"
        put = lambda q: tex(q[vs[0]]) if len(vs) == 1 else f"({','.join(tex(q[x]) for x in vs)})"
        where.append(f"{name}\\in\\{{{','.join(put(q) for q, _ in rows)}\\}}\\text{{ with probabilities }}{','.join(tex(p) for _, p in rows)}")
    where += [f"{f.__name__}\\left({', '.join(map(tex, us))}\\right)={tex(e)}" for f, (us, e) in funs.items()]
    sides = [x if is_mat(x) or x.count_ops() > 60 else within(3, lambda: sp.nsimplify(sp.simplify(x)) if x.is_Rational else sp.simplify(x), x) for x in sides]
    if any(not is_mat(x) and (sp.count_ops(x) > 12 or x.has(sp.exp) and x != sp.E) for x in sides):
        digits = next((d for d in (6, 10, 16) if len({str(sp.N(x, d)) for x in sides if not is_mat(x)}) > 1), 24)
        sides = [x if is_mat(x) else sp.N(x, digits) for x in sides]
    a, b = sides
    if is_mat(a) and is_mat(b) and a.shape == b.shape and any(q.count_ops() > 6 or q.has(sp.exp) for q in (*a, *b)):
        digits = next((d for d in (5, 10, 16) if any(sp.N(x, d) != sp.N(y, d) for x, y in zip(a, b))), 24)
        a, b = (Matrix(q.applyfunc(lambda e: e if e.is_Rational else sp.N(e, digits))) for q in (a, b))
    if is_mat(a) and is_mat(b) and a.shape == b.shape and len(a) > 3 and len(off := [i for i in range(len(a)) if a[i] != b[i]]) < min(len(a), 3):      # only the entries that differ
        spot = lambda i: str(i + 1) if 1 in a.shape else f"({i // a.cols + 1},{i % a.cols + 1})"
        return ",\\; ".join(f"\\text{{entry }}{spot(i)}\\text{{: }}{tex(a[i])}\\text{{ is not }}{tex(b[i])}" for i in off) + (r"\text{ at }" + ",\\; ".join(where) if where else "")
    return f"{tex(a)}\\;\\text{{ {IS_NOT[rel]} }}\\;{tex(b)}" + (r"\text{ at }" + ",\\; ".join(where) if where else "")


# ---------------------------------------------------------------- what to display
class Plot:
    """The graphs of up to four functions of one number, drawn without any other library."""
    W, H, L, R, TOP, B = 660, 330, 58, 14, 12, 30       # size and margins
    INK = ["#257de0", "#f47230", "#00b894", "#f2a600"]
    N = 400

    def __init__(self, fs, name, lo, hi, labels):
        if len(fs) > len(self.INK):
            raise MathError("One plot shows at most four functions.")
        self.name, self.labels = name, labels
        lo, hi = sp.sympify(lo), sp.sympify(hi)
        for q in (lo, hi):
            if not (q.is_number and q.is_real and q.is_finite):
                raise MathError("The ends of a plot must be numbers." if q.is_infinite is False or not q.is_number else "The ends of a plot must be finite.")
        self.lo, self.hi = float(lo), float(hi)
        if not self.lo < self.hi:
            raise MathError("The left end of a plot must be smaller than the right end.")
        u = sp.Dummy("u", real=True)
        self.xs = [self.lo + (self.hi - self.lo) * i / self.N for i in range(self.N + 1)]
        self.curves, self.ys = [], []
        for f in fs:
            e = scalar(tidy(f(u)), "A plot")
            e = sp.sympify(e)
            for s in sorted(e.free_symbols - {u}, key=str):
                if is_random(s) or isinstance(s, Atom):
                    raise MathError(f"${tex(s)}$ has no numerical value, so this cannot be plotted.")
                raise MathError(f"${tex(s)}$ needs a value before this can be plotted.")
            g = sp.lambdify(u, e, NUMERIC)

            def value(x, g=g):
                try:
                    y = mpmath.mpmathify(g(mpmath.mpf(x)))
                    y = y.real if abs(y.imag) <= 1e-9 * (1 + abs(y.real)) else mpmath.nan
                    return float(y) if mpmath.isfinite(y) else None
                except (ZeroDivisionError, ValueError, OverflowError, TypeError, mpmath.libmp.NoConvergence):
                    return None
            ys = [value(x) for x in self.xs]
            points = []
            for i, (x, y) in enumerate(zip(self.xs, ys)):
                if i and (y is None) != (ys[i - 1] is None):          # find where the function stops being defined
                    good, bad = (x, self.xs[i - 1]) if y is not None else (self.xs[i - 1], x)
                    for _ in range(20):
                        mid = (good + bad) / 2
                        good, bad = (mid, bad) if value(mid) is not None else (good, mid)
                    points += [(good, value(good)), (x, None)][::1 if y is None else -1]
                points.append((x, y))
            self.ys.append(ys)
            self.curves.append(points)
        every = sorted(y for ys in self.ys for y in ys if y is not None)
        if not every:
            raise MathError("This has no real value anywhere between these ends.")
        lo, hi = every[0], every[-1]
        a, b = every[len(every) // 20], every[-1 - len(every) // 20]
        if hi - lo > 6 * (b - a) > 0:                   # near a pole, show the part where most of the graph is
            lo, hi = max(lo, a - (b - a) / 4), min(hi, b + (b - a) / 4)
        if hi - lo < 1e-9 * (1 + abs(hi)):
            lo, hi = lo - 1, hi + 1
        pad = (hi - lo) * 0.04
        self.y0, self.y1 = lo - pad, hi + pad

    def px(self, x):
        return self.L + (x - self.lo) / (self.hi - self.lo) * (self.W - self.L - self.R)

    def py(self, y):
        return self.TOP + (self.y1 - y) / (self.y1 - self.y0) * (self.H - self.TOP - self.B)

    def path(self, points):
        out, last = [], None
        for x, y in points:
            if y is None:
                last = None
                continue
            side = -1 if y < self.y0 else 1 if y > self.y1 else 0
            if last:
                (a, b, was), edge = last, lambda s: self.y0 if s < 0 else self.y1
                cross = lambda s: (a + (x - a) * (edge(s) - b) / (y - b), edge(s))
                if was and not side:
                    out.append(("M", *cross(was)))
                if side and not was:
                    out.append(("L", *cross(side)))
            if not side:
                out.append(("L" if last and (not last[2] or out and out[-1][0] == "M") else "M", x, y))
            last = (x, y, side)
        return "".join(f"{c}{self.px(x):.1f} {self.py(y):.1f}" for c, x, y in out)

    @staticmethod
    def ticks(a, b, count):
        step = 10 ** int(mpmath.floor(mpmath.log10((b - a) / count)))
        step = next(step * m for m in (1, 2, 5, 10) if (b - a) / (step * m) <= count)
        return [k * step for k in range(int(mpmath.ceil(a / step - 1e-9)), int(mpmath.floor(b / step + 1e-9)) + 1)]

    @staticmethod
    def number(v):
        if v == 0 or 1e-3 <= abs(v) < 1e5:
            return f"{v:.6g}".replace("-", "\u2212")
        m, e = f"{v:.3e}".split("e")
        return (f"{float(m):g}" + "·10" + "".join("⁰¹²³⁴⁵⁶⁷⁸⁹"[int(c)] if c.isdigit() else "⁻" for c in str(int(e)))).replace("-", "\u2212")

    def svg(self):
        W, H, x0, x1, y0, y1 = self.W, self.H, self.L, self.W - self.R, self.TOP, self.H - self.B
        line = lambda a, b, c, d, w="var(--line,#dedbd3)": f'<line x1="{a:.1f}" y1="{b:.1f}" x2="{c:.1f}" y2="{d:.1f}" style="stroke:{w};stroke-width:1"/>'
        text = lambda x, y, s, how: f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{how}" style="fill:var(--dim,#6a6f76);font:13px system-ui,sans-serif;font-variant-numeric:tabular-nums">{s}</text>'
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Plot from {self.number(self.lo)} to {self.number(self.hi)}">']
        for v in self.ticks(self.y0, self.y1, 6):
            out += [line(x0, self.py(v), x1, self.py(v)), text(x0 - 7, self.py(v) + 4.5, self.number(v), "end")]
        for v in self.ticks(self.lo, self.hi, 8):
            out += [line(self.px(v), y1, self.px(v), y1 + 4, "var(--dim,#6a6f76)"), text(self.px(v), y1 + 19, self.number(v), "middle")]
        if self.y0 < 0 < self.y1:
            out.append(line(x0, self.py(0), x1, self.py(0), "var(--dim,#6a6f76)"))
        if self.lo < 0 < self.hi:
            out.append(line(self.px(0), y0, self.px(0), y1, "var(--dim,#6a6f76)"))
        for i, c in enumerate(self.curves):
            out.append(f'<path d="{self.path(c)}" style="fill:none;stroke:var(--s{i + 1},{self.INK[i]});stroke-width:2;stroke-linejoin:round;stroke-linecap:round"/>')
        return "".join(out) + "</svg>"

    def data(self):
        short = lambda v: None if v is None else float(f"{v:.5g}")
        return dict(svg=self.svg(), labels=self.labels, name=self.name, xs=[short(x) for x in self.xs], ys=[[short(y) for y in ys] for ys in self.ys],
                    box=[self.L, self.TOP, self.W - self.R, self.H - self.B], size=[self.W, self.H], range=[self.lo, self.hi, self.y0, self.y1])

    def _repr_html_(self):
        keys = "".join(f'<span style="margin-right:20px"><svg width="22" height="10"><line x1="1" y1="5" x2="21" y2="5" style="stroke:{self.INK[i]};stroke-width:2"/></svg> ${l}$</span>' for i, l in enumerate(self.labels))
        return self.svg() + (f"<div>{keys}</div>" if len(self.labels) > 1 else "")


def show(x):
    """{"tex": ..., "near": decimal value, "checks": verdicts, "says": remark, "aside": the part of it that is about the result, "plot": a graph}"""
    if isinstance(x, Plot):
        return dict(plot=x.data())
    if isinstance(x, Check):
        return dict(tex=x.latex(), checks=x.verdicts())
    if isinstance(x, Solutions):
        value = lambda v: sp.sympify(v) if not is_any(v) else sp.Symbol("v")
        if any(value(v).is_number and (v.has(sp.I, sp.CRootOf) or v.count_ops() > 25) and v.is_real is not False for s in x for _, v in s):       # three cube roots of complex numbers can add up to 1.532
            real = lambda v: sp.re(v.evalf(20)).n(8) if value(v).is_number else v
            said = " ".join(filter(None, ["The exact solutions are long, so these are rounded.", x.extra]))
            return dict(tex=r"\quad\text{or}\quad ".join(",\\; ".join(f"{tex(k)}{'=' if real(v) == v else chr(92) + 'approx '}{tex(real(v))}" for k, v in s) for s in x), says=said, aside=said)
        if any(isinstance(v, sp.Float) for s in x for _, v in s):
            return dict(tex=r"\quad\text{or}\quad ".join(",\\; ".join(f"{tex(k)}\\approx {tex(v.n(8))}" for k, v in s) for s in x), says=x.extra, aside=x.extra)
        plain = [value(v) for s in x for _, v in s]
        near_ = {"near": r",\;".join(tex(v.n(7)) for v in plain)} if len(plain) < 7 and all(v.is_number and v.is_real for v in plain) and not all(v.is_Integer for v in plain) else {}
        return dict(**near_, tex=r"\quad\text{or}\quad ".join(",\\; ".join(f"{tex(k)}={tex(v)}" for k, v in s) for s in x), says=x.extra, aside=x.extra)
    if isinstance(x, Region):
        return dict(tex=set_tex(x.where, tex(x.var)), says=x.extra, aside=x.extra)
    if isinstance(x, (Mat, Flex, Ones)):
        return dict(tex=x.latex())
    x = with_signs(tidy(x) if is_mat(x) else sp.sympify(x))
    if isinstance(x, sp.Piecewise) and len(x.args) == 2 and undone(x.args[1][0]) and not undone(x.args[0][0]):
        return dict(tex=f"{tex(x.args[0][0])}\\quad\\text{{when }}{tex(x.args[0][1])}")
    out = dict(tex=tex(x))
    if not isinstance(x, sp.logic.boolalg.Boolean):
        es = list(x) if is_mat(x) else [x]
        if len(es) == 1 and (es[0].is_number and es[0].has(sp.Integral) or es[0].free_symbols and all(as_integral(q) is not None for q in es[0].free_symbols)) and (v := numeric_integrals(es[0])):
            out["near"] = tex(v[0].n(7))
        elif all(e.is_number for e in es) and not any(e.has(sp.Integral, sp.Limit) for e in es) and any(not e.is_Integer and not e.is_Float and not (e.has(sp.I) and e == sp.expand(e) and all(q.is_Integer for q in e.as_real_imag())) for e in es) and not any(e.has(sp.oo, -sp.oo, sp.zoo, sp.nan) for e in es):
            out["near"] = tex(x.evalf(7))
        if any(e.has(sp.nan, sp.zoo) for e in es):
            raise MathError("This divides by zero.")
    return out


def set_tex(s, v):
    if isinstance(s, sp.Union) and all(isinstance(a, (sp.ImageSet, sp.FiniteSet)) for a in s.args) or isinstance(s, sp.ImageSet):
        parts = []
        for a in s.args if isinstance(s, sp.Union) else [s]:
            if isinstance(a, sp.ImageSet):
                n = sp.Symbol("n", integer=True)
                parts.append(f"{v}={tex(grow(a.lamda(n)))}")
            else:
                parts += [f"{v}={tex(e)}" for e in a]
        return r"\quad\text{or}\quad ".join(parts) + r"\qquad(n\in\mathbb{Z})"
    if s is sp.S.EmptySet:
        return r"\text{no real solution}"
    return f"{v}\\in{tex(s)}" if s != sp.S.Reals else f"\\text{{every real }}{v}"
