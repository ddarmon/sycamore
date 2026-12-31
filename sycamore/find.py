"""Looks for words inside sheets. Math is stored as LaTeX, and people look for it as they type it, so both are brought to one form: \\frac{1}{x^{2}} is 1/x^2."""
import re

SAME = {"leq": "<=", "le": "<=", "geq": ">=", "ge": ">=", "neq": "!=", "ne": "!=", "cdot": "*", "times": "*", "ast": "*", "to": "->", "rightarrow": "->", "infty": "inf", "coloneq": ":=", "coloneqq": ":=",
        "lbrack": "[", "rbrack": "]", "mid": "|", "vert": "|", "lvert": "|", "rvert": "|", "sim": "~", "differentialD": "d", "exponentialE": "e", "top": "T", "prime": "'"}
QUIET = {"lbrace", "rbrace", "left", "right", "mathbf", "boldsymbol", "bm", "mathrm", "mathbb", "mathsf", "operatorname", "text", "quad", "qquad", "placeholder", "limits", "displaystyle"}
IN_TEXT = re.compile(r"\$\$?([^$]+)\$\$?|\\\((.+?)\\\)|\\\[(.+?)\\\]", re.S)


def typed(tex):
    """Without spaces and round brackets, which are often only there to group. A fraction becomes top/bottom."""
    out, fractions, open_boxes = [], [], []         # fractions: how many of its two parts each one still waits for

    def part():                                     # a letter, a command, or a box has ended
        while fractions:
            fractions[-1] -= 1
            if fractions[-1]:
                return out.append("/")
            fractions.pop()                         # it is complete, and can itself be a part of another one
    for t in re.findall(r"\\[a-zA-Z]+|\\.|[^\s\\]", tex, re.S):
        if t == "{":
            open_boxes.append(fractions)
            fractions = []
        elif t == "}":
            if open_boxes:
                fractions = open_boxes.pop()
                part()
        elif t in ("\\frac", "\\dfrac", "\\tfrac"):
            fractions.append(2)
        elif t[0] == "\\" and t[1:] in QUIET or t in "()" or t[0] == "\\" and not t[1].isalpha():
            pass
        else:
            out.append(SAME.get(t[1:], t[1:]) if t[0] == "\\" else t)
            part()
    return "".join(out).lower()


def words(q):
    """What someone looks for: every word must be there, as it is in names and text, or as math."""
    return [(w.lower(), typed(w)) for w in q.split()]


def searchable(cells):
    """[(type, what is shown, its words, its math)], one for each formula and each paragraph."""
    out = []
    for c in cells:
        if c["type"] == "math":
            if c["latex"].strip():
                out.append(("math", c["latex"], "", typed(c["latex"])))
        else:
            for part in re.split(r"\n\s*\n", c["text"]):
                if part.strip():
                    out.append((c["type"], part.strip(), IN_TEXT.sub(" ", part).lower(), "\n".join(typed(m[1] or m[2] or m[3]) for m in IN_TEXT.finditer(part))))
    return out


def find(want, name, parts):
    """None when a word is missing. Otherwise the place to show: the first one with all the words that the name lacks, or else with one of them."""
    name = name.lower()
    left = [w for w in want if w[0] not in name]

    def has(p, w):
        return w[0] in p[2] or bool(w[1]) and w[1] in p[3]
    if not all(any(has(p, w) for p in parts) for w in left):
        return None
    best = next((p for p in parts if left and all(has(p, w) for w in left)), None) or next((p for p in parts if any(has(p, w) for w in left)), None)
    return {"type": best[0], "text": best[1] if best[0] == "math" else best[1][:400]} if best else {}
