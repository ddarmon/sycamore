# Changes to MathLive 0.111.4

`mathlive.min.mjs` differs from the published file in one function, `scanSmartFence`. The published version loses the inner brackets when LaTeX such as `\ln((a+b)c)` is loaded into a field and then edited: the field then shows and returns `\ln(a+bc)`. The changed version reads nested brackets recursively. `tests/verdicts.mjs` checks this.

Published:

    for(;!this.end()&&e!==0;)this.match("(")&&(e+=1),this.match(")")&&(e-=1),e!==0&&this.parseExpression();

Here:

    for(;!this.end()&&e!==0;){if(this.match(")")){e=0;break}if(this.peek()==="("){let n=this.scanSmartFence();n&&this.mathlist.push(n);continue}this.parseExpression()}

When MathLive is updated, make this change again unless the new version passes `tests/verdicts.mjs` without it.
