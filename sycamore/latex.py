"""LaTeX (as MathLive writes it) -> tokens -> syntax tree. Refuses what it does not know."""
import re


class MathError(Exception):
    """A message for the reader, with optional one-click fixes."""
    def __init__(self, msg, choices=()):
        super().__init__(msg)
        self.choices = list(choices)


EXTREME = "Minimizing over a variable is not supported. Set the derivative to 0 instead, as in solve(df/dx = 0, x)."


class Tok:
    __slots__ = ("v", "pos", "end", "bold", "side", "arg", "after")
    def __init__(self, v, pos, end, bold=False, side=None, arg=None):
        self.v, self.pos, self.end, self.bold, self.side, self.arg = v, pos, end, bold, side, arg
        self.after = None                           # for the T of a^T, what it follows
    def __repr__(self):
        return self.v


def vectors(n):
    """Is there a bold name in this expression?"""
    if isinstance(n, N):
        return bool(getattr(n, "bold", False)) or any(vectors(v) for a, v in n.__dict__.items() if a not in ("k", "src"))
    return any(vectors(v) for v in n) if isinstance(n, (list, tuple)) else False


class N:
    """Syntax tree node: a kind plus whatever fields that kind needs."""
    def __init__(self, k, **f):
        self.k = k
        self.__dict__.update(f)
    def but(self, **f):
        """A copy with some fields changed."""
        return N(**{**self.__dict__, **f})
    def __repr__(self):
        return "N(" + ", ".join(f"{a}={b!r}" for a, b in self.__dict__.items()) + ")"


SKIP = {r"\,", r"\;", r"\:", r"\!", r"\ ", r"\quad", r"\qquad", r"\displaystyle", r"\textstyle", r"\limits",
        r"\nolimits", "~", r"\big", r"\Big", r"\bigl", r"\bigr", r"\Bigl", r"\Bigr", r"\bigg", r"\biggl", r"\biggr",
        r"\thinspace"}
SAME = {r"\lbrack": "[", r"\rbrack": "]", r"\lparen": "(", r"\rparen": ")", r"\lbrace": r"\{", r"\rbrace": r"\}",
        r"\le": r"\leq", r"\ge": r"\geq", r"\ne": r"\neq", r"\leqslant": r"\leq", r"\geqslant": r"\geq",
        r"\colonequals": ":=", r"\coloneq": ":=", r"\coloneqq": ":=", r"\differentialD": "d!", r"\exponentialE": "e!",
        r"\imaginaryI": "i!", "*": r"\cdot", r"\ast": r"\cdot", r"\mathsf": r"\mathrm", r"\intercal": r"\top",
        r"\approxeq": r"\approx", r"\R": r"\RR", r"\colon": ":", r"\dfrac": r"\frac", r"\tfrac": r"\frac",
        r"\circledot": r"\odot", r"\to": r"\to", r"\rightarrow": r"\to", r"\star": r"\star", "−": "-", "·": r"\cdot"}
BOLD = {r"\mathbf", r"\boldsymbol", r"\bm", r"\mathbfit", r"\bold"}
WORD = {r"\mathrm", r"\mathsf", r"\operatorname", r"\text", r"\mathit", r"\textrm"}
OPEN, CLOSE = {"(", "[", "{", r"\{"}, {")", "]", "}", r"\}"}
GREEK = {"\\" + g for g in """alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi
rho varrho sigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega ell""".split()}
ACCENT = {r"\hat": "hat", r"\widehat": "hat", r"\bar": "bar", r"\overline": "bar", r"\tilde": "tilde",
          r"\widetilde": "tilde", r"\dot": "dot", r"\vec": "vec"}
FANCY = {r"\mathcal": "cal", r"\mathfrak": "frak", r"\mathscr": "scr"}
FUNCS = {"\\" + f for f in "sin cos tan cot sec csc arcsin arccos arctan sinh cosh tanh ln log exp det max min".split()}
WORDFUNCS = {"taylor", "expand", "factor", "simplify", "solve", "collect", "apart", "together", "subs", "tr", "det", "inv", "diag",
             "eigenvals", "rank", "rref", "sign", "sgn", "relu", "ReLU", "softmax", "binom", "erf", "max", "min", "sin", "cos", "tan", "exp", "log", "ln"}
MOMENTS = {"E", "Var", "Cov"}


def lex(src):
    raw = [(m.group(), m.start(), m.end()) for m in re.finditer(r"\\[a-zA-Z]+\*?|\\.|\S", src)]
    out, i, half = [], 0, []

    def braces(j):
        """Return the source text inside the {...} starting at raw[j], and the index after it."""
        if j >= len(raw) or raw[j][0] != "{":
            if j >= len(raw):
                raise MathError("The formula stops in the middle of a command.")
            return raw[j][0], j + 1
        depth, k = 0, j
        while k < len(raw):
            depth += {"{": 1, "}": -1}.get(raw[k][0], 0)
            if depth == 0:
                return src[raw[j][2]:raw[k][1]], k + 1
            k += 1
        raise MathError("A brace is not closed.")

    while i < len(raw):
        v, a, b = raw[i]
        v = v.rstrip("*") if v.startswith("\\") and len(v) > 2 else v
        if v in SKIP or v == r"\middle":
            i += 1
        elif v in (r"\left", r"\right"):
            if i + 1 >= len(raw):
                raise MathError("A bracket is not closed.")
            d, _, e = raw[i + 1]
            d = SAME.get(d, d)
            if v == r"\left":
                half.append(d == ".")
            elif half and half.pop():               # \left. F \right|_{x=3}
                if d not in ("|", r"\vert", r"\rvert"):
                    raise MathError("A bracket with an invisible side is read only in an evaluation, as in F|_{x=3}.")
                out += [Tok(")", a, a), Tok("|", a, e, arg="eval")]
                i += 2
                continue
            if d == "." and v == r"\right":
                raise MathError("A bracket with an invisible side is read only in an evaluation, as in F|_{x=3}.")
            d = "(" if d == "." else d
            d = "||" if d in (r"\|", r"\Vert", r"\lVert", r"\rVert") else "|" if d in (r"\vert", r"\lvert", r"\rvert") else d
            out.append(Tok(d, a, e, side="L" if v == r"\left" else "R"))
            i += 2
        elif v in (r"\lvert", r"\rvert", r"\vert", "|", r"\mid"):
            out.append(Tok("|", a, b, side={r"\lvert": "L", r"\rvert": "R"}.get(v), **({"arg": "mid"} if v == r"\mid" else {})))
            i += 1
        elif v in (r"\lVert", r"\rVert", r"\Vert", r"\|"):
            out.append(Tok("||", a, b, side={r"\lVert": "L", r"\rVert": "R"}.get(v)))
            i += 1
        elif v in BOLD:
            text, j = braces(i + 1)
            base = src.index(text, raw[i + 1][1]) if text else b
            script, last, owner = 0, "", ""
            for t in lex(text):                     # in A^2 and x_i the 2 and the i are not bold, even when all of A^2 or x_i is set in bold. In ∇_w the w is
                script = script + (t.v == "{") - (t.v == "}") if script else int(t.v == "{" and last in ("^", "_"))
                inside = script or last in ("^", "_")
                t.pos, t.end, t.bold = t.pos + base, t.end + base, not inside or t.bold or owner == r"\nabla" and not digit(t.v)
                owner = owner if inside or t.v in ("^", "_", "}") else t.v
                last = t.v
                out.append(t)
            i = j
        elif v in WORD:
            text, j = braces(i + 1)
            text = re.sub(r"\\(?:mathrm|operatorname|text)\{([^{}]*)\}", r"\1", text).strip()
            tok = {"d": "d!", "e": "e!", "i": "i!", "T": r"\top"}.get(text)
            out.append(Tok(tok, a, raw[j - 1][2]) if tok else Tok("word", a, raw[j - 1][2], arg=text))
            i = j
        elif v in (r"\htmlData", r"\class", r"\cssId"):
            key, j = braces(i + 1)
            text, j = braces(j)
            m = re.fullmatch(r"ref=([\w-]+)", key.strip())
            if not m:
                raise MathError("This formula carries markup I do not use.")
            if re.fullmatch(r"\(\s*(\d+|\?)\s*\)", text.strip()):
                out.append(Tok("ref", a, raw[j - 1][2], arg=m.group(1)))
            else:                                   # typed over: what is shown is what counts
                base = src.index(text, raw[i + 1][1]) if text else b
                for t in lex(text):
                    t.pos, t.end = t.pos + base, t.end + base
                    out.append(t)
            i = j
        elif v in (r"\begin", r"\end"):
            text, j = braces(i + 1)
            out.append(Tok(v[1:], a, raw[j - 1][2], arg=text))
            if v == r"\begin" and j < len(raw) and raw[j][0] == "{" and text == "array":
                _, j = braces(j)
            i = j
        elif v == r"\mathbb":
            text, j = braces(i + 1)
            out.append(Tok("bb", a, raw[j - 1][2], arg=text))
            i = j
        elif v == r"\overset":
            top, j = braces(i + 1)
            text, j = braces(j)
            word = re.search(r"i\W*i\W*d|i\W*n\W*d", re.sub(r"\\[a-z]+|[{}.\s]", "", top))
            if text.strip() != r"\sim" or not word:
                raise MathError("I do not know how to read a symbol stacked on another one.")
            if out and out[-1].v == r"\sim" and not out[-1].arg:             # ~ iid N(0, 1)
                out.pop()
            out.append(Tok(r"\sim", a, raw[j - 1][2], arg="ind" if "n" in word[0] else "iid"))
            i = j
        elif v == r"\placeholder":
            raise MathError("" if re.search(r"=\s*\\placeholder(\{\})?\s*$", src) else "There is still an empty box to fill in.")
        elif v == ":" and i + 1 < len(raw) and raw[i + 1][0] == "=":
            out.append(Tok(":=", a, raw[i + 1][2]))
            i += 2
        else:
            v = SAME.get(v, v)
            if v == r"\RR":
                out.append(Tok("bb", a, b, arg="R"))
            else:
                out.append(Tok(v, a, b))
            i += 1
    return out


def split(toks, seps):
    """Split a token list at separators outside every bracket. Returns parts and the separators."""
    parts, found, depth, cur = [], [], 0, []
    for t in toks:
        if t.v in OPEN or t.v == "begin" or (t.v in ("|", "||") and t.side == "L"):
            depth += 1
        elif t.v in CLOSE or t.v == "end" or (t.v in ("|", "||") and t.side == "R"):
            depth -= 1
        if depth == 0 and t.v in seps:
            parts.append(cur)
            found.append(t)
            cur = []
        else:
            cur.append(t)
    return parts + [cur], found


def given_bar(toks):
    """The position of the bar that starts a condition, as in E[X | Y], or None. The other bars belong to absolute values."""
    depth, shut, at = 0, True, []
    for q, t in enumerate(toks):
        if t.v in OPEN or t.v == "begin" or t.v == "|" and t.side == "L":
            depth += 1
        elif t.v in CLOSE or t.v == "end" or t.v == "|" and t.side == "R":
            depth -= 1
        elif t.v == "|" and depth == 0:
            at.append(q)
    named = [q for q in at if toks[q].arg == "mid"]
    if len(named) == 1:
        return named[0]
    for n, q in enumerate(at):
        if not shut:
            shut = True                             # the end of an absolute value
        elif q and toks[q - 1].v not in ("+", "-", r"\cdot", ",", "=", "|") and (len(at) - n) % 2:
            return q
        elif q and toks[q - 1].v == "|" and at[n - 1] == q - 1 and (len(at) - n) % 2:
            return q
        else:
            shut = False
    return None


def digit(v):
    return len(v) == 1 and v in "0123456789"


def relations(toks):
    """Split at =, <, and so on outside brackets."""
    return split(toks, {"=", r"\approx", "<", ">", r"\leq", r"\geq", r"\neq"})


def is_letter(t):
    return (len(t.v) == 1 and t.v.isalpha()) or t.v in GREEK


def uses(n, letter):
    """Does n use this index, other than as the index of its own sum or product?"""
    if isinstance(n, (list, tuple)):
        return any(uses(x, letter) for x in n)
    if isinstance(n, Tok):
        return n.v == letter
    if not isinstance(n, N):
        return False
    if n.k == "sum" and n.v.base == letter and not n.v.sub:
        return uses([n.lo, n.hi], letter)
    return n.k == "sym" and n.base == letter and not n.sub or any(uses(x, letter) for a, x in n.__dict__.items() if a not in ("k", "src"))


class Parser:
    def __init__(self, toks):
        self.t, self.i, self.unit = toks, 0, -1         # unit: where a fraction or the limits of a sum end, so that [ starts a new factor

    def peek(self, k=0):
        return self.t[self.i + k] if self.i + k < len(self.t) else Tok("", 0, 0)

    def next(self):
        t = self.peek()
        self.i += 1
        return t

    def full(self):
        if not self.t:
            raise MathError("Something is missing here.")
        e = self.expr()
        if self.i < len(self.t):
            t = self.peek()
            if t.v == ",":
                raise MathError("I cannot use a comma here. Write 1000 rather than 1,000.")
            if t.v in (".", "?"):
                raise MathError("This looks like prose. Press Esc and then M to make it a text block.")
            raise MathError("An indicator such as 1{X > 0} is not supported. Its expected value is the probability P(X > 0)." if t.v == r"\{" and self.i and self.t[self.i - 1].v in ("1", "word", "bb") else f"I do not know how to read {t.arg or t.v} here.")
        return e

    def close(self):
        """Index of the bracket matching the one at the current position."""
        depth = 0
        for j in range(self.i, len(self.t)):
            v = self.t[j].v
            depth += (v in OPEN or v == "begin") - (v in CLOSE or v == "end")
            if depth == 0:
                return j
        raise MathError("A bracket is not closed.")

    def argtoks(self):
        t = self.peek()
        if t.v == "{":
            j = self.close()
            part = self.t[self.i + 1:j]
            self.i = j + 1
            return part
        if not t.v:
            raise MathError("Something is missing at the end.")
        self.i += 1
        return [t]

    def arg(self):
        return Parser(self.argtoks()).full()

    def events(self, toks):
        """X > 1, Y < 2 between the brackets of P, as (events, "and" or "or")."""
        for word, sign in (("or", r"\cup"), ("and", r"\cap")):               # P(X = 1 or X = 2)
            n, i = len(word), 1
            while i < len(toks) - n:
                if all(t.v == c and not t.bold for t, c in zip(toks[i:i + n], word)) and relations(toks[:i])[1] and relations(toks[i + n:])[1]:
                    toks = toks[:i] + [Tok(sign, toks[i].pos, toks[i + n - 1].end)] + toks[i + n:]
                i += 1
        out, seps = split(toks, {",", r"\cap", r"\cup", r"\land", r"\wedge", r"\lor", r"\vee", ";"})
        seps = {r"\cup" if s.v in (r"\cup", r"\lor", r"\vee") else r"\cap" for s in seps}
        if r"\cup" in seps and len(seps) > 1:
            raise MathError("Use only ∪ or only ∩ between the events.")
        return [self.event(q) for q in out], "or" if seps == {r"\cup"} else "and"

    def event(self, toks):
        """a < X <= b, or X in [a, b]"""
        while toks and toks[0].v == "(" and Parser(toks).close() == len(toks) - 1:
            toks = toks[1:-1]
        sides, rel = relations(toks)
        within, at = split(toks, {r"\in"})
        if at and len(at) == 1 and not rel and within[1] and within[1][0].v in "[(" and within[1][-1].v in "])" and len(ends := split(within[1][1:-1], {","})[0]) == 2 and all(ends):      # P(X in [0, 1])
            sides = [ends[0], within[0], ends[1]]
            rel = [Tok(r"\leq" if within[1][0].v == "[" else "<", at[0].pos, at[0].end), Tok(r"\leq" if within[1][-1].v == "]" else "<", at[0].pos, at[0].end)]
        if not rel or not all(sides):
            raise MathError("Write events such as P(X ≤ 1), P(a < X ≤ b), P(X > 1, Y > 1), or P(X > 2 | X > 1).")
        if any(r.v in (r"\neq", r"\approx") for r in rel):
            raise MathError("Write this event with =, <, or ≤.")
        return N("event", sides=[Parser(s).full() for s in sides], rels=[{r"\leq": "<=", r"\geq": ">="}.get(r.v, r.v) for r in rel])

    def moment(self):
        """The arguments of E, Var, or Cov, and what follows a bar: ([X], [Y]) for E[X | Y], and ([X], [Y = y]) for E[X | Y = y]."""
        j = self.close()
        inside, self.i = self.t[self.i + 1:j], j + 1
        cut = given_bar(inside)
        args = [Parser(p).full() for p in split(inside if cut is None else inside[:cut], {","})[0]]
        if cut is None:
            return args, []
        on = []
        for p in split(inside[cut + 1:], {","})[0]:
            sides, rel = relations(p)
            if len(sides) > 2 or rel and rel[0].v != "=":
                raise MathError("After the bar I expect random variables, such as Y or Y = y.")
            q = Parser(sides[0])
            if not sides[0] or not (is_letter(sides[0][0]) or sides[0][0].bold or sides[0][0].v in ACCENT or sides[0][0].v == "word"):
                raise MathError("After the bar I expect random variables, such as Y or Y = y.")
            y = q.name()
            if q.i < len(sides[0]):
                raise MathError("After the bar I expect only names, such as Y or Y = y. Give an expression a name first.")
            on.append(N("eq", sides=[y, Parser(sides[1]).full()], rel="=") if rel else y)
        return args, on

    def parens(self, eq=False):
        """Comma-separated contents of the bracket at the current position. With eq, they may be equations."""
        j = self.close()
        inside = self.t[self.i + 1:j]
        before = self.t[self.i - 1] if self.i else None
        bars = [q for q, t in enumerate(inside) if t.v == "|"]
        if len(bars) == 1 and before is not None and (is_letter(before) or before.v in ("word", "bb")):
            raise MathError("A conditional density or probability such as p(x | y) is not supported. Conditional expected values are, as in E[X | Y].")
        if len(bars) == 2 and bars[0] and bars[1] == len(inside) - 1 and before is not None and (is_letter(before) or before.v in ("word", "bb")) and (is_letter(inside[bars[0] - 1]) or inside[bars[0] - 1].v == "}"):
            raise MathError("This bar is read as the start of an absolute value. A conditional density such as p(x | y) is not supported. For a product, put a · before the bar.")
        parts, _ = split(inside, {","})
        self.i = j + 1
        return [Parser(p).statement() if eq else Parser(p).full() for p in parts]

    def statement(self):
        sides, rel = relations(self.t)
        if not rel:
            return self.full()
        if len({x.v for x in rel}) > 1:
            raise MathError("Use one kind of comparison at a time.")
        return N("eq", sides=[Parser(x).full() for x in sides], rel=rel[0].v)

    def expr(self):
        t, sign = self.peek(), None
        if t.v in "+-" and t.v:
            sign = self.next().v
        e, self.loose = self.term(), False
        if sign == "-":
            e = N("neg", a=e)
        while self.peek().v in ("+", "-"):
            op = self.next().v
            e = N("add", op=op, a=e, b=self.term())
            if getattr(self, "loose", False):
                raise MathError("This bar could apply to the whole sum or to its last term. Put brackets around what it applies to, as in (a + b)|_{x=3}.")
        if self.peek().v == r"\pm":
            raise MathError("± stands for two values. Write each one separately.")
        return e

    def starts(self):
        t = self.peek()
        return (is_letter(t) or digit(t.v) or t.v in ("(", "[", "word", "ref", "begin", "d!", "e!", "i!", r"\frac", r"\sqrt",
                r"\int", r"\sum", r"\prod", r"\lim", r"\nabla", r"\infty", r"\binom", r"\partial", ".", r"\Pr") or t.v == "bb" and t.arg in MOMENTS | {"P"} or t.v in FUNCS or t.v in ACCENT
                or t.v in FANCY or (t.v in ("|", "||") and t.side != "R" and not getattr(self, "bar", None) == t.v))

    def body(self, index=None):
        """What a derivative, sum, or limit applies to. A bar |_{x=3} after it belongs to the finished derivative."""
        old, self.inside = getattr(self, "inside", False), True
        try:
            return self.term(index)
        finally:
            self.inside = old

    def term(self, index=None):
        e, slash = self.factor(), False
        while True:
            t = self.peek()
            if t.v == "|" and self.peek(1).v == "_" and getattr(self, "bar", None) != "|":     # x²|_{x=3}, without \left.
                if getattr(self, "inside", False):
                    return e
                self.i += 1
                e, self.loose = self.evaluated(e), True
                continue
            if index and r"\prod" in (t.v, self.peek(1).v if t.v in (r"\cdot", r"\times") else ""):       # ∏ x_i ∏ y_i: a second product that does not use i stands beside the first
                save, self.i = self.i, self.i + (t.v != r"\prod")
                b, end, self.i = self.factor(), self.i, save
                if not uses(b, index):
                    return e
            if t.v in (r"\cdot", r"\times", r"\odot", r"\oslash", "/"):
                self.i += 1
                neg = self.peek().v == "-" and self.next()
                b = self.factor()
                b = N("neg", a=b) if neg else b
                slash = t.v == "/"
                e = N("div", a=e, b=b) if slash else N("mul", op=t.v, a=e, b=b)
            elif self.starts():
                if slash:
                    raise MathError("A product after / can be read two ways. Use a stacked fraction or brackets.")
                if t.v == "e" and not t.bold and e.k == "num" and digit(self.peek(-1).v) and self.peek(1).v == "-" and digit(self.peek(2).v):
                    j = self.i + 2
                    while j < len(self.t) and digit(self.t[j].v):
                        j += 1
                    p = "".join(q.v for q in self.t[self.i + 2:j])
                    raise MathError(f"Does e here mean “times ten to the power”? Write ${e.v}\\cdot 10^{{-{p}}}$ for that. For Euler's number, put a · before the e.",
                                    [{"label": f"${e.v}\\cdot 10^{{-{p}}}$", "cut": (t.pos, self.t[j - 1].end), "put": f"\\cdot 10^{{-{p}}}"}])
                if digit(t.v) and not t.bold:
                    raise MathError("A number right after a factor can be read two ways. Put a · between them, or finish the exponent.")
                e = N("mul", op="", a=e, b=self.factor())
            else:
                return e

    def factor(self):
        return self.scripts(self.primary())

    def evaluated(self, e, square=False):
        """F|_{x=3}, F|_{x=0}^{1}, and [F]_0^1, from the subscript on."""
        parts = {}
        while self.peek().v in ("_", "^") and self.peek().v not in parts:
            mark = self.next().v
            parts[mark] = (self.peek(), toks := self.argtoks())
            if not toks:
                raise MathError("Say where to evaluate, as in |_{x=3}.")
        if "_" not in parts:
            raise MathError("Say where to evaluate, as in |_{x=3}.")

        def pair(toks):
            sides, rel = relations(toks)
            if len(sides) > 2 or rel and rel[0].v != "=":
                raise MathError("Say where to evaluate, as in |_{x=3}.")
            values = [Parser(s).full() for s in sides]
            if len(values) == 2 and values[0].k != "sym":
                raise MathError("The left side of = must be a name here, as in |_{x=3}.")
            return values if len(values) == 2 else [None, values[0]]
        if getattr(self, "inside", False) and "^" not in parts:
            raise MathError("Is this value taken before the derivative or after it? For after, put brackets around the whole derivative, as in (∇f(x))|_{x=3}.")
        first, toks = parts["_"]
        low = [pair(p) for p in split(toks, {","})[0]]
        up = pair(parts["^"][1]) if "^" in parts else None
        if up and len(low) > 1:
            raise MathError("Two limits need one name, as in |_{x=0}^{1}.")
        if up and up[0] is not None and low[0][0] is None:
            low[0][0] = up[0]
        return N("at", a=e, names=[p[0] for p in low], low=[p[1] for p in low], up=up and up[1], upname=bool(up and up[0]), square=square, open_=(toks[0].pos, first.v == "{"))

    def scripts(self, e):
        while self.peek().v in ("^", "!", "'", "_") or self.peek().v == "|" and self.peek().arg == "eval":
            if self.peek().v == "_" and e.k == "paren" and vectors(e.a):                 # (Ax)_i and [Ax]_i
                save, self.i = self.i, self.i + 1
                toks = self.argtoks()
                if toks and not any(t.v in ("=", "word") for t in toks) and (self.peek().v != "^" or not getattr(e, "square", False)):
                    e = N("entry", a=e, sub=toks)
                    continue
                self.i = save
            if self.peek().v == "|" or self.peek().v == "_" and e.k == "paren" and getattr(e, "square", False):
                self.i += self.peek().v == "|"
                e = self.evaluated(e, getattr(e, "square", False))
                continue
            t = self.next()
            if t.v == "!":
                if self.peek().v == "!":
                    raise MathError("!! usually means a double factorial, which is not supported. For the factorial of a factorial, write (n!)!.")
                e = N("fact", a=e)
            elif t.v == "'":
                raise MathError("A prime needs a function, as in f′(x).")
            elif t.v == "_":
                raise MathError("A subscript belongs directly after a name.")
            else:
                toks = self.argtoks()
                if toks and toks[-1].v in (r"\top", "T"):
                    toks[-1].after = e
                if len(toks) == 2 and toks[0].v == "-" and toks[1].v in (r"\top", "T"):
                    e = N("T", a=N("pow", a=e, b=N("neg", a=N("num", v="1"))), sure=True, at=toks[1])
                elif len(toks) == 1 and toks[0].v in (r"\top", "T"):
                    e = N("T", a=e, sure=toks[0].v == r"\top", at=toks[0])
                elif not toks:
                    raise MathError("The exponent is empty.")
                elif toks[0].v == r"\odot":
                    e = N("hpow", a=e, b=Parser(toks[1:]).full())
                else:
                    e = N("pow", a=e, b=Parser(toks).full())
        return e

    def name(self):
        """A symbol with its accent, style, and subscript."""
        t = self.next()
        acc, style, bold, sub, star = None, None, t.bold, None, ""
        if t.v in ACCENT:
            inner = Parser(self.argtoks())
            n = inner.name()
            if inner.i < len(inner.t):
                raise MathError("An accent can cover only one name.")
            n.acc = ACCENT[t.v]
            n.bold = n.bold or t.bold
            base = n
        elif t.v in FANCY:
            toks = self.argtoks()
            base = N("sym", base="".join(x.v for x in toks), acc=None, style=FANCY[t.v], bold=bold, sub=None, star="", src=t)
        else:
            base = N("sym", base=t.arg if t.v == "word" else t.v, acc=None, style="word" if t.v == "word" else None,
                     bold=bold, sub=None, star="", src=t)
        if t.v == "word" and t.arg == "E" or t.v == "E" and self.peek().v == "^" and "[" in (self.peek(2).v, self.peek(4).v):
            raise MathError("Write an expected value with square brackets, as in E[X], and its square as E[X]^2.")
        if t.v == "word" and re.sub(r"\W", "", t.arg or "") in ("argmin", "argmax", "arg", "sup"):
            raise MathError(EXTREME)
        if t.v == "word" and t.arg in ("SD", "Std", "sd", "std", "V", "Corr", "corr", "Prob", "Pr") and self.peek().v in ("[", "("):
            raise MathError("I know E, Var, and Cov. Write a standard deviation as √Var[X].")
        if t.v == "word" and t.arg in WORDFUNCS | MOMENTS:
            raise MathError(f"{t.arg} needs brackets, as in {t.arg}(…).")
        self.label(base)
        if self.peek().v == "_":
            if base.sub is not None:
                raise MathError("This name has two subscripts.")
            self.i += 1
            sub = self.argtoks()
            while len(sub) > 2 and sub[0].v == "(" and sub[-1].v == ")":
                sub = sub[1:-1]
            if not sub:
                raise MathError("The subscript is empty.")
            if len(sub) == 3 and digit(sub[0].v) and sub[1].v == "," and digit(sub[2].v):       # A_{1,2} is A_{12}
                sub, base.pair = [sub[0], sub[2]], True
            base.sub = sub
        self.label(base)
        if self.peek().v == "^" and self.peek(1).v in (r"\star", r"\cdot"):
            self.i += 2
            base.star = "*"
        elif self.peek().v == "^" and self.peek(1).v == "{" and self.peek(2).v in (r"\star", r"\cdot") and self.peek(3).v == "}":
            self.i += 4
            base.star = "*"
        return base

    def label(self, base):
        """x^{(1)} is a name with a label, not a power."""
        if self.peek().v == "^" and self.peek(1).v == "{" and self.peek(2).v == "(" and base.base not in ("e", r"\pi"):
            j = self.i + 3
            while j < len(self.t) and (digit(self.t[j].v) or is_letter(self.t[j]) or self.t[j].v in "+-,"):
                j += 1
            inside = self.t[self.i + 3:j]
            if inside and [t.v for t in self.t[j:j + 2]] == [")", "}"]:
                if len(inside) > 1 and not all(digit(t.v) for t in inside):
                    raise MathError("Brackets around a whole exponent usually mark a step, as in θ⁽ᵗ⁺¹⁾, and not a power. For a power, leave the brackets out. For a step, use a subscript.",
                                    [{"label": "It is a power", "cut": (self.t[self.i + 2].pos, self.t[j].end), "put": "".join((" " if t.v.startswith("\\") else "") + t.v for t in inside)}])
                base.star += "(" + "".join(t.v for t in inside) + ")"
                self.i = j + 2
                return
        if base.base in ("e", r"\pi"):
            return
        p = [self.peek(k).v for k in range(5)]
        if p[:3] == ["^", "{", "("] and p[4] == ")" and self.peek(5).v == "}" and (p[3].isdigit() or is_letter(self.peek(3))):
            base.star += f"({p[3]})"
            self.i += 6

    def primes(self):
        c = 0
        while True:
            if self.peek().v in ("'", r"\prime"):
                self.i += 1
                c += 1
            elif self.peek().v == r"\doubleprime":
                self.i += 1
                c += 2
            elif self.peek().v == "^":
                save = self.i
                self.i += 1
                toks = self.argtoks()
                n = sum({"'": 1, r"\prime": 1, r"\doubleprime": 2}.get(x.v, 99) for x in toks)
                if n >= 99:
                    self.i = save
                    return c
                c += n
            else:
                return c

    def func(self, name):
        base = power = None
        if name in ("min", "max") and self.peek().v == "_":
            raise MathError(EXTREME)
        if (primes := self.primes()) and name not in ("min", "max", "det"):         # tanh'(x)
            if self.peek().v != "(":
                raise MathError(f"Write the argument of {name}′ in brackets, as in {name}′(x).")
            args = self.parens()
            if len(args) != 1:
                raise MathError(f"{name} takes one argument.")
            return N("primed", f=name, a=args[0], primes=primes)
        while self.peek().v in ("_", "^"):
            if self.next().v == "_":
                base = self.arg()
            else:
                power = self.arg()
        if power is not None and power.k == "neg":
            raise MathError(f"{name}⁻¹ can mean an inverse function or a reciprocal. Write arc{name} or 1/{name}(…).")
        if self.peek().v == "(":
            args = self.parens()
        else:
            t = self.peek()
            moment = t.v in ("word", "bb") and t.arg in MOMENTS and self.peek(1).v in ("[", "(") or t.v == "E" and self.peek(1).v == "["
            args = [self.factor() if moment or t.v in ("|", "||", "[", r"\frac", r"\sqrt", "ref") or self.peek().v in FUNCS or self.peek().v in (r"\sum", r"\prod", r"\int", "begin") or (t.v == r"\mathcal" or t.v == "N" and self.peek(1).v == "(") and any(q.v == ";" or q.v == "|" and q.arg == "mid" for q in self.t[self.i:self.i + 40]) else self.bare(name)]
        e = N("call", f=name, args=args, base=base)
        return N("pow", a=e, b=power) if power is not None else e

    def bare(self, name):
        """The argument of a function written without brackets, such as sin 2x."""
        def ok():
            t = self.peek()
            return is_letter(t) or digit(t.v) or t.v in (r"\frac", r"\sqrt", "e!") or t.v in ACCENT or t.v in FANCY
        if not ok():
            raise MathError(f"{name} needs an argument, as in {name}(x).")
        if is_letter(self.peek()) or self.peek().v in ACCENT or self.peek().v in FANCY:      # ln p(x) is ln(p(x)) when p is a function
            save, n = self.i, self.name()
            if self.peek().v == "(":
                return N("juxt", f=n, args=self.parens(), primes=0, post=self.scripts(N("hole")), must=name)
            self.i = save
        e = self.scripts(self.name() if is_letter(self.peek()) else self.primary())
        while ok() and not digit(self.peek().v):
            e = N("mul", op="", a=e, b=self.scripts(self.name() if is_letter(self.peek()) else self.primary()))
        if self.peek().v == "(":
            raise MathError(f"I cannot tell where the argument of {name} ends. Put it in brackets.")
        return e

    def after_power(self):
        """The token after the exponent that starts here."""
        save = self.i
        self.i += 1
        self.argtoks()
        t, self.i = self.peek(), save
        return t

    def deriv(self):
        """Read d/dx, d^2/dx^2, and df/dx. Returns None for an ordinary fraction."""
        save = self.i
        top, bot = self.argtoks(), self.argtoks()
        d = ("d", "d!", r"\partial")
        if not (top and bot and top[0].v in d and bot[0].v in d and len(bot) > 1 and not top[0].bold) or bot[0].v == "d" and bot[1].v in ("+", "-", ")", "|", "||", "^", "_", r"\cdot"):
            self.i = save                           # d may also be a number, as in d/(d + 1)
            if len(top) == 2 and top[0].v in ("d", "d!") and is_letter(top[1]) and (top[0].v == "d!" or any(q.v == top[1].v for q in bot)):
                raise MathError(f"This looks like the $\\mathrm{{d}}{top[1].v}$ of an integral. Put $\\int$ in front, or a · after the d if it is a number.")
            return None
        order, k = 1, 1
        if len(top) > 1 and top[1].v == "^":
            p = Parser(top[2:])
            n = p.arg()
            if n.k != "num" or not n.v.isdigit() or not 0 < int(n.v) < 20:
                raise MathError("The order of a derivative must be a whole number.")
            order, k = int(n.v), 2 + p.i
        body = top[k:]
        p, ops = Parser(bot), []
        while p.i < len(p.t):
            if p.next().v not in d:
                raise MathError("I cannot read the bottom of this derivative.")
            if p.peek().v == "(":                   # ∂(σ²)²
                inside = p.parens()
                if len(inside) != 1 or inside[0].k != "pow" or inside[0].a.k != "sym" or inside[0].a.bold or inside[0].b.k != "num" or inside[0].b.v != "2":
                    raise MathError("I cannot read the bottom of this derivative.")
                v, n = inside[0].a, 1
                if p.peek().v == "^":
                    p.i += 1
                    m = p.arg()
                    if m.k != "num" or not m.v.isdigit() or not 0 < int(m.v) < 20:
                        raise MathError("The order of a derivative must be a whole number.")
                    n = int(m.v)
                ops.append((v, n, True))
                continue
            v = p.name()
            n = 1
            if p.peek().v == "^":
                p.i += 1
                m = p.arg()
                if m.k != "num" or not m.v.isdigit() or not 0 < int(m.v) < 20:
                    raise MathError("The order of a derivative must be a whole number.")
                n = int(m.v)
            ops.append((v, n, False))
        if sum(n for _, n, _ in ops) != order and sum(n if sq or n != 2 else 1 for _, n, sq in ops) == order:      # dL/dσ² and ∂²L/∂μ∂σ²
            ops = [(v, 1, True) if n == 2 and not sq and not v.bold else (v, n, sq) for v, n, sq in ops]
        vs = [v for v, n, _ in ops for _ in range(n)]
        if len(vs) != order:
            raise MathError(f"The top says order {order} but the bottom says order {len(vs)}.")
        if not vs:
            raise MathError("I cannot read this derivative.")
        a = Parser(body).full() if body else self.body()
        return N("deriv", a=a, vs=vs, lone=bool(body), squares=[i for i, sq in enumerate(sq for _, n, sq in ops for _ in range(n)) if sq])

    def primary(self):
        t = self.peek()
        if digit(t.v) or (t.v == "." and digit(self.peek(1).v)):
            if t.bold:
                self.i += 1
                if t.v not in "01":
                    raise MathError("The only bold numbers I know are the zero vector and the vector of ones.")
                self.i -= 1
                return self.name()
            s = ""
            while digit(self.peek().v) and not self.peek().bold or (self.peek().v == "." and "." not in s and digit(self.peek(1).v)):
                s += self.next().v
            return N("num", v=s)
        if t.v in ("(", "["):
            if t.v == "[" and self.i and self.unit != self.i and (is_letter(self.t[self.i - 1]) or self.t[self.i - 1].v in ("word", "}", "bb") and self.i > 1 and self.t[self.i - 1].v != "}"):
                raise MathError("Square brackets directly after a name are read only for E, Var, and Cov.")
            xs = self.parens()
            if len(xs) != 1:
                raise MathError("A list in brackets works only as function arguments.")
            return N("paren", a=xs[0], square=t.v == "[")
        if t.v in ("|", "||"):
            self.i += 1
            old, self.bar = getattr(self, "bar", None), t.v
            e = self.expr()
            self.bar = old
            if self.peek().v != t.v:
                raise MathError("A | is not closed.")
            self.i += 1
            if t.v == "|" and not (e.k == "abs" and (self.peek().v == "_" or self.peek().v == "^" and self.after_power().v == "_")):
                return N("abs", a=e)
            e, kind = e.a if t.v == "|" else e, None                                       # ||A||_F, typed with four bars
            if self.peek().v == "^":                # ‖x‖^2_2 is ‖x‖_2^2
                save = self.i
                self.i += 1
                up = self.argtoks()
                if self.peek().v == "_":
                    self.i += 1
                    kind = "".join(x.arg or x.v for x in self.argtoks())
                    return N("pow", a=N("norm", a=e, kind=kind), b=Parser(up).full())
                self.i = save
            elif self.peek().v == "_":
                self.i += 1
                kind = "".join(x.arg or x.v for x in self.argtoks())
            return N("norm", a=e, kind=kind)
        if t.v == r"\frac":
            self.i += 1
            d = self.deriv()
            if not d:
                d = N("div", a=self.arg(), b=self.arg())
                self.unit = self.i
            return d
        if t.v == r"\sqrt":
            self.i += 1
            root = None
            if self.peek().v == "[":
                j = self.close()
                root = Parser(self.t[self.i + 1:j]).full()
                self.i = j + 1
            return N("sqrt", a=self.arg(), n=root)
        if t.v == r"\binom":
            self.i += 1
            return N("call", f="binom", args=[self.arg(), self.arg()], base=None)
        if t.v == "ref":
            self.i += 1
            return N("ref", id=t.arg)
        if t.v == "begin":
            return self.matrix()
        if t.v == r"\int":
            return self.integral()
        if t.v in (r"\sum", r"\prod"):
            self.i += 1
            lo = hi = None
            while self.peek().v in ("_", "^"):
                if self.next().v == "_":
                    lo = self.argtoks()
                else:
                    hi = self.arg()
            parts, eq = split(lo or [], {"="})
            if not lo or hi is None or len(eq) != 1 or not all(parts):
                raise MathError("A sum or product needs limits, as in k = 1 below and n above.")
            v = Parser(parts[0]).name()
            self.unit = self.i                      # Σ_{i=1}^n [x_i + 1]
            return N("sum", op=t.v[1:], v=v, lo=Parser(parts[1]).full(), hi=hi, a=self.body(v.base if t.v == r"\prod" else None))
        if t.v == r"\lim":
            self.i += 1
            if self.next().v != "_":
                raise MathError("A limit needs x → a below it.")
            parts, to = split(self.argtoks(), {r"\to"})
            if len(to) != 1:
                raise MathError("A limit needs x → a below it.")
            to, side = parts[1], "+-"
            for tail in ((["^", "+"], "+"), (["^", "-"], "-"), (["^", "{", "+", "}"], "+"), (["^", "{", "-", "}"], "-")):
                if [x.v for x in to[-len(tail[0]):]] == tail[0]:
                    to, side = to[:-len(tail[0])], tail[1]
            return N("lim", v=Parser(parts[0]).name(), to=Parser(to).full(), side=side, a=self.body())
        if t.v == r"\nabla":
            self.i += 1
            v, order = None, 1
            while self.peek().v in ("_", "^") and self.peek().v:
                if self.next().v == "_":
                    v = Parser(self.argtoks()).name()
                elif "".join(x.v for x in self.argtoks()) == "2":
                    order = 2
                else:
                    raise MathError("I know ∇ and ∇² only.")
            if v is None and is_letter(self.peek()) or v is None and self.peek().v in ACCENT or v is None and self.peek().v in FANCY:
                save, f = self.i, self.name()       # ∇J(w)ᵀH: the gradient without a subscript is that of the function that follows
                j = self.close() + 1 if self.peek().v == "(" else 0
                if j and "".join(x.v for x in self.t[j:j + 4] if x.v not in "{}" and x.v != r"\mathsf")[:2] in ("^T", "^\\", "^" + r"\top"[:1]) and self.t[j].v == "^":
                    return N("grad", v=None, a=N("juxt", f=f, args=self.parens(), primes=0, post=N("hole")), order=order)
                self.i = save
            return N("grad", v=v, a=self.body(), order=order)
        if t.v in ("e!", "i!", r"\infty"):
            self.i += 1
            return N("const", v={"e!": "e", "i!": "i", r"\infty": "oo"}[t.v])
        if t.v in FUNCS:
            self.i += 1
            return self.func(t.v[1:])
        if t.v == "word" and t.arg == "plot" and self.peek(1).v == "(":
            alone, self.i = self.i == 0, self.i + 1
            if not alone or self.close() != len(self.t) - 1:
                raise MathError("A plot needs a line of its own.")
            parts = split(self.t[2:-1], {","})[0]
            ends = split(parts[-1], {r"\in"})
            if len(parts) < 2 or len(ends[1]) != 1 or len(ends[0][1]) < 3 or ends[0][1][0].v not in ("[", "(") or ends[0][1][-1].v not in ("]", ")"):
                raise MathError("Write a plot as plot(f(x), x ∈ [0, 1]). Several functions can be separated by commas.")
            p, lim = Parser(ends[0][0]), split(ends[0][1][1:-1], {","})[0]
            v = p.name()
            if p.i < len(ends[0][0]) or len(lim) != 2:
                raise MathError("Write a plot as plot(f(x), x ∈ [0, 1]).")
            self.i = len(self.t)
            return N("plot", fs=[Parser(q).full() for q in parts[:-1]], v=v, lo=Parser(lim[0]).full(), hi=Parser(lim[1]).full())
        if t.v == "word" and t.arg in WORDFUNCS and self.peek(1).v == "(":
            self.i += 1
            t = Tok(t.v, t.pos, t.end, arg={"sgn": "sign", "ReLU": "relu"}.get(t.arg, t.arg))
            return N("call", f=t.arg, args=self.parens(t.arg in ("solve", "subs", "taylor")), base=None)
        if (t.v in ("P", r"\Pr") and not t.bold or t.v in ("word", "bb") and t.arg in ("P", "Pr", "Prob")) and self.peek(1).v in ("[", "("):      # P(a < X)
            self.i += 1
            j = self.close()
            inside = self.t[self.i + 1:j]
            cut = given_bar(inside)
            whole, on = (inside, []) if cut is None else (inside[:cut], inside[cut + 1:])
            if any(relations(p)[1] for p in split(whole, {","})[0]) or any(q.v == r"\in" for q in inside):
                self.i = j + 1
                events, how = self.events(whole)
                more, also = self.events(on) if on else ([], None)
                if also == "or":
                    raise MathError("Put one condition after the bar, or several with commas.")
                return N("prob", events=events, union=how == "or", on=more)
            if cut is not None:
                raise MathError("Write events with random variables, as in $P(T=1\\mid D=1)$ after $D\\sim\\operatorname{Bernoulli}(0.01)$ and $T\\mid D\\sim\\operatorname{Bernoulli}(0.05+0.9D)$.")
            self.i -= 1
            if t.v != "P":
                raise MathError("Write an event inside the brackets, such as P(X ≤ 1).")
        if (normal := 4 if t.v == r"\mathcal" and self.peek(1).v == "{" and self.peek(2).v == "N" and self.peek(3).v == "}" else 2 if t.v == r"\mathcal" and self.peek(1).v == "N" else 1 if t.v == "N" and not t.bold or t.v == "word" and t.arg in ("N", "Normal") else 0) and self.peek(normal).v == "(":
            self.i += normal                        # N(x; μ, σ²) is the density of a normal distribution at x
            j = self.close()
            inside = self.t[self.i + 1:j]
            cut = next((q for q, s in enumerate(inside) if s.v == ";"), None)
            cut = given_bar(inside) if cut is None else cut
            rest = split(inside[cut + 1:], {","})[0] if cut else []
            if len(rest) == 2 and all(rest):
                self.i = j + 1
                return N("pdf", x=Parser(inside[:cut]).full(), m=Parser(rest[0]).full(), v=Parser(rest[1]).full())
            self.i -= normal
        if (t.v in ("word", "bb") and t.arg in MOMENTS and self.peek(1).v in ("[", "(")) or t.v == "E" and not t.bold and self.peek(1).v == "[":
            self.i += 1
            first = self.peek()
            args, on = self.moment()
            last = self.t[self.i - 1]
            if first.v == "(" and self.peek().v == "^" and (t.arg or "E") == "E":
                j = self.i + 1
                if j == len(self.t):
                    raise MathError("The power is missing after ^.")
                end = self.t[j].end
                if self.t[j].v == "{":
                    while self.t[j].v != "}" and j + 1 < len(self.t):
                        j += 1
                    end = self.t[j].end
                raise MathError("Is the power inside the expected value or outside?", [
                    {"label": "Inside, $\\operatorname{E}\\left[(\\ldots)^2\\right]$", "cuts": [(first.pos, first.pos, "["), (end, end, "]")]},
                    {"label": "Outside, $\\operatorname{E}\\left[\\ldots\\right]^2$", "cuts": [(first.pos, first.end, "["), (last.pos, last.end, "]")]}])
            return N("moment", op=t.arg or "E", args=args, on=on)
        if (t.v in ("word", "bb") and t.arg in MOMENTS or t.v == "E") and self.peek(1).v == "_":
            save = self.i
            self.i += 2
            under = self.argtoks()
            if self.peek().v == "[" or self.peek().v == "(" and t.v != "E":
                args, on = self.moment()
                return N("moment", op=t.arg or "E", args=args, on=on, under=under)
            self.i = save
        if is_letter(t) or t.v in ACCENT or t.v in FANCY or t.v == "word":
            n = self.name()
            save, c = self.i, 0
            c = self.primes()
            if self.peek().v == "(":
                args = self.parens()
                post = self.scripts(N("hole"))
                return N("juxt", f=n, args=args, primes=c, post=post)
            if c:
                raise MathError("A prime needs a function, as in f′(x).")
            self.i = save
            return n
        if t.v == "d!":
            raise MathError("I found a d with nothing to integrate or differentiate.")
        if t.v == r"\{":
            raise MathError("Set braces are not supported. Use ( ) for grouping.")
        if t.v == "bb":
            raise MathError("An indicator such as 1{X > 0} is not supported. Its expected value is the probability P(X > 0)." if t.arg == "1" else "Write an expected value with square brackets, as in E[X]." if t.arg == "E" else f"The set {t.arg} belongs after ∈.")
        if not t.v:
            raise MathError("Something is missing at the end.")
        if t.v in (".", "?"):
            raise MathError("This looks like prose. Press Esc and then M to make it a text block.")
        raise MathError(EXTREME if t.v in (r"\arg", r"\argmin", r"\argmax", r"\sup", r"\inf") else f"I do not know how to read {t.arg or t.v}.")

    def integral(self):
        self.i += 1
        lo = hi = None
        while self.peek().v in ("_", "^"):
            if self.next().v == "_":
                lo = self.arg()
            else:
                hi = self.arg()
        if (lo is None) != (hi is None):
            raise MathError("Give both limits of the integral, or neither.")
        depth, need, j = 0, 1, self.i
        sure = any(x.v == "d!" for x in self.t[self.i:])
        while j < len(self.t):
            x = self.t[j]
            depth += (x.v in OPEN or x.v == "begin") - (x.v in CLOSE or x.v == "end")
            if depth == 0 and x.v == r"\int":
                need += 1
            if depth == 0 and (x.v == "d!" or (x.v == "d" and not sure)) and j + 1 < len(self.t) and (is_letter(self.t[j + 1]) or self.t[j + 1].v in ACCENT):
                need -= 1
                if need == 0:
                    break
            j += 1
        else:
            body = self.t[self.i:]
            for a, x in enumerate(body[:-1]):       # ∫ dx/x
                if x.v == r"\frac" and body[a + 1].v == "{":
                    b = Parser(body[a + 1:]).close() + a + 1
                    if b - 3 >= a + 1 and body[b - 2].v in ("d", "d!") and is_letter(body[b - 1]) and all(q.v in CLOSE for q in body[b + 1:][Parser(body[b + 1:]).close() + 1:]):
                        return N("int", a=Parser(body[:a + 2] + (body[a + 2:b - 2] or [Tok("1", 0, 0)]) + body[b:]).full(), v=Parser(body[b - 1:b]).name(), lo=lo, hi=hi, all=setattr(self, "i", len(self.t)))
            raise MathError("Finish the integral with d and its variable, as in dx.")
        body = self.t[self.i:j]
        self.i = j + 1
        v = self.name()
        return N("int", a=Parser(body).full() if body else N("num", v="1"), v=v, lo=lo, hi=hi)

    def matrix(self):
        kind = self.peek().arg
        j = self.close()
        body = self.t[self.i + 1:j]
        self.i = j + 1
        if kind not in ("bmatrix", "pmatrix", "matrix", "vmatrix"):
            raise MathError(f"I do not know how to read a {kind} block.")
        rows = [split(r, {"&"})[0] for r in split(body, {r"\\"})[0]]
        rows = [r for r in rows if r != [[]]]
        if not rows or len({len(r) for r in rows}) != 1 or any(not c for r in rows for c in r):
            raise MathError("Every entry of the matrix must be filled in.")
        m = N("matrix", rows=[[Parser(c).full() for c in r] for r in rows])
        return N("call", f="det", args=[m], base=None) if kind == "vmatrix" else m
