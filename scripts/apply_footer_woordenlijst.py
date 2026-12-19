#!/usr/bin/env python3
"""Eigen footerkolom "Woordenlijst" met veelgezochte begrippen, op elke pagina met de footer.

Idempotent: een bestaande kolom wordt vervangen. Draai na apply_footer.py en build_woordenlijst.py.
"""
import glob, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TERMS = ["hypotheekrente", "annuiteitenhypotheek", "nationale-hypotheek-garantie", "hypotheekrenteaftrek",
         "eigenwoningschuld", "bijleenregeling", "rentevaste-periode", "leencapaciteit"]


def title(slug):
    html = open(os.path.join(ROOT, "woordenlijst", slug + ".html"), encoding="utf-8").read()
    return re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S).group(1).strip()


def column(prefix):
    items = "\n".join(f'        <li><a href="{prefix}woordenlijst/{s}.html">{title(s)}</a></li>' for s in TERMS)
    n = len(glob.glob(os.path.join(ROOT, "woordenlijst", "*.html")))
    return (f'    <div class="footer-col footer-wl-col">\n      <h3><a href="{prefix}woordenlijst.html">Woordenlijst</a></h3>\n      <ul>\n'
            f'{items}\n        <li><a href="{prefix}woordenlijst.html" class="footer-more">Alle {n} begrippen A–Z →</a></li>\n      </ul>\n    </div>\n')


done = 0
for path in sorted(glob.glob(os.path.join(ROOT, "*.html")) + glob.glob(os.path.join(ROOT, "woordenlijst", "*.html"))):
    html = open(path, encoding="utf-8").read()
    if "site-footer-rich" not in html:
        continue
    prefix = "/" if (os.sep + "woordenlijst" + os.sep in path or 'href="/woordenlijst.html">Woordenlijst' in html) else ""
    html2 = re.sub(r'    <div class="footer-col footer-wl-col">.*?\n    </div>\n', "", html, flags=re.S)
    html2, n = re.subn(r'(    <div class="footer-col footer-contact-col">)', lambda m: column(prefix) + m.group(1), html2, count=1)
    if n and html2 != html:
        open(path, "w", encoding="utf-8").write(html2)
        done += 1
print(f"footerkolom Woordenlijst geplaatst op {done} pagina's")
