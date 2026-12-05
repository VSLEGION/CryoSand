"""Plain-text IEEE list from references.tex, for pasting into the IEEE Reference Preparation Assistant."""
import re
import sys
src, out = sys.argv[1], sys.argv[2]
s = open(src, encoding="utf-8").read()
items = re.findall(r"\\bibitem\{[^}]*\}(.*?)(?=\\bibitem|\\end\{thebibliography\})", s, re.S)
def plain(t):
    t = " ".join(t.split())
    t = re.sub(r"\\emph\{([^{}]*)\}", r"\1", t)
    for a, b in (("``", "\u201c"), ("''", "\u201d"), ("---", "\u2014"), ("--", "\u2013"), ("\\'e", "\u00e9"),
                 ("\\&", "&"), ("~", " "), ("\\,", " "), ("{", ""), ("}", "")):
        t = t.replace(a, b)
    return t.strip()
with open(out, "w", encoding="utf-8") as f:
    for n, it in enumerate(items, 1):
        f.write(f"[{n}] {plain(it)}\n")
print(len(items), "references")
