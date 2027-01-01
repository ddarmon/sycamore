"""Looks for words inside sheets. Math is stored as LaTeX, and people look for it as they type it, so both are brought to one form: \\frac{1}{x^{2}} is 1/x^2."""
import re
import unicodedata

GREEK = dict(zip("αβγδεζηθικλμνξοπρστυφχψω", "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau upsilon phi chi psi omega".split()))
SIGNS = str.maketrans({"≤": "<=", "≥": ">=", "≠": "!=", "∞": "inf", "→": "->", "·": "*", "×": "*", "−": "-", "’": "'", "‘": "'", "“": '"', "”": '"', "ς": "σ", "∂": "partial", "∇": "nabla", "∑": "sum", "∏": "prod", "∫": "int", "√": "sqrt", "∈": "in", "∉": "notin", "ℝ": "RR", "ℕ": "NN"})
SAME = {"leq": "<=", "le": "<=", "geq": ">=", "ge": ">=", "neq": "!=", "ne": "!=", "cdot": "*", "times": "*", "ast": "*", "to": "->", "rightarrow": "->", "infty": "inf", "coloneq": ":=", "coloneqq": ":=", "lbrack": "[", "rbrack": "]",
        "mid": "|", "vert": "|", "lvert": "|", "rvert": "|", "Vert": "||", "lVert": "||", "rVert": "||", "|": "||", "sim": "~", "differentialD": "d", "exponentialE": "e", "top": "t", "prime": "'", "doubleprime": "''",
        "varepsilon": "epsilon", "varphi": "phi"}
QUIET = {"lbrace", "rbrace", "left", "right", "Bigr", "Bigl", "bigr", "bigl", "mathbf", "boldsymbol", "bm", "mathrm", "mathsf", "operatorname", "text", "quad", "qquad", "placeholder", "limits", "displaystyle"}


OPENS = re.compile(r"\$\$?|\\[(\[]")


def split(text):
    """(the words, [formulas]) of a paragraph. Formulas are in $ $, $$ $$, \\( \\), or \\[ \\]."""
    out, math, at, missing = [], [], 0, set()
    m = OPENS.search(text)
    while m:
        end, after = {"\\(": "\\)", "\\[": "\\]"}.get(m[0], m[0]), m.end()
        i = -1 if end in missing else text.find(end, after)
        if i < 0:
            missing.add(end)                        # there is none further down either
        elif i > m.end():
            out.append(text[at:m.start()])
            math.append(text[m.end():i])
            at = after = i + len(end)
        m = OPENS.search(text, after)
    return " ".join([*out, text[at:]]), math


def plain(s):
    """Small letters without accents, and Greek ones by their names."""
    s = s.translate(SIGNS)                          # before, since it makes = of ≠, and after, for the other forms of these signs
    s = "".join(unicodedata.normalize("NFKD", s[i:i + 1000]) for i in range(0, len(s), 1000)).translate(SIGNS)      # in pieces: a long run of accents takes very long
    return "".join(GREEK.get(c, c) for c in "".join(c for c in s if not unicodedata.combining(c)).lower())


def typed(tex):
    """(the formula as it is typed, the places in it where a letter, a name, or a sign starts). Without spaces and round brackets, which are often only there to group."""
    tex = re.sub(r"\\(?:mathbf|boldsymbol|bm)\s*\{([^{}]*)\}", r"{\1}", tex)
    tex = re.sub(r"\\imaginaryI(?![a-zA-Z])|\\mathrm\s*\{\s*i\s*\}", "{ii}", tex)      # as it is typed
    tex = re.sub(r"\\mathbb\s*\{?([A-Z])\}?", r"{\1\1}", tex)
    tex = re.sub(r"\\(?:over|wide)?(bar|hat|tilde|line)\s*(?:\{\{([^{}]*)\}\}|\{([^{}]*)\}|([a-zA-Z]))", lambda m: "{" + (m[2] or m[3] or m[4] or "") + {"line": "bar"}.get(m[1], m[1]) + "}", tex)
    out, fractions, boxes = [], [], []              # fractions: how many of its two parts each one still waits for

    def part():                                     # a letter, a command, or a box has ended
        while fractions:
            fractions[-1] -= 1
            if fractions[-1]:
                return out.append("/")
            fractions.pop()                         # it is complete, and can itself be a part of another one
    for t in re.findall(r"\\[a-zA-Z]+|\\.|[^\s\\]", tex, re.S):
        if t == "{":
            boxes.append(fractions)
            fractions = []
        elif t == "}":
            if boxes:
                fractions = boxes.pop()
                part()
        elif t in ("\\frac", "\\dfrac", "\\tfrac"):
            fractions.append(2)
        elif t[0] == "\\" and t[1:] in QUIET or t in "()$" or t[0] == "\\" and t != "\\|" and not t[1].isalpha():
            pass
        else:
            t = plain(SAME.get(t[1:], t[1:]) if t[0] == "\\" else t)
            if t[:1] == "'" and out and out[-1] == "^":
                out.pop()
            out.append(t)
            part()
    starts, n = set(), 0
    for t in out:
        starts.add(n)
        n += len(t)
    return "".join(out), starts


def words(q):
    """What someone looks for, in one or two ways: every word must be there, as it is in names and text, or as math. hat x is also xhat, as formulas have it here."""
    other = re.sub(r"(?<![a-zA-Z])(bar|hat|tilde)(?: +|\()([a-zA-Z]+)\)?", r"\2\1", q)
    return [every(q)] + ([every(other)] if other != q else [])


def every(q):
    out = []
    for w in q.split():
        math = re.sub(r"norm\(([^()]*)\)", r"||\1||", re.sub(r"abs\(([^()]*)\)", r"|\1|", w))
        math = re.sub("^grad|(?<![a-z])grad", "nabla", typed(math)[0])
        if math or not re.fullmatch(r"[(){}$\\]+", w):
            out.append((plain(w), math))
    return out


def searchable(cells):
    """[(type, what is shown, its words, its formulas)], one for each formula and each paragraph."""
    out = []
    for c in cells:
        if c["type"] == "math":
            if c["latex"].strip():
                out.append(("math", c["latex"], "", [typed(c["latex"])]))
        else:
            for part in re.split(r"\n\s*\n", c["text"]):
                if part.strip():
                    text, math = split(part)
                    out.append((c["type"], part.strip(), plain(text), [typed(x) for x in math]))
    return out


def has(part, word):
    text, math = word
    if text in part[2]:
        return True
    for s, starts in part[3] if math else ():       # not in the middle of a name: eta is not in theta
        i = s.find(math)
        while i >= 0:
            if i in starts:
                return True
            i = s.find(math, i + 1)
    return False


def find(ways, name, parts):
    return next((hit for hit in (look(want, name, parts) for want in ways) if hit is not None), None)


def look(want, name, parts):
    """None when a word is missing. Otherwise the place to show: the first one with all the words that the name lacks, or else with one of them."""
    name = plain(name)
    left = [w for w in want if w[0] not in name]
    if not all(any(has(p, w) for p in parts) for w in left):
        return None
    best = next((p for p in parts if left and all(has(p, w) for w in left)), None) or next((p for p in parts if any(has(p, w) for w in left)), None)
    return {"type": best[0], "text": best[1] if best[0] == "math" else best[1][:400]} if best else {}
