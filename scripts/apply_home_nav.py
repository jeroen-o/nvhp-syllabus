#!/usr/bin/env python3
"""Zet een knop "Home" vooraan in de hoofdnavigatie van elke pagina (ook de begrippenpagina's).

Idempotent: pagina's die de knop al hebben, worden overgeslagen. Draai na scripts die de
header opnieuw opbouwen (build.py, build_woordenlijst.py, apply_seo_geo.py).
"""
import glob, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = '<a href="/" class="nav-home">Home</a>'
done = 0
for path in sorted(glob.glob(os.path.join(ROOT, "*.html")) + glob.glob(os.path.join(ROOT, "woordenlijst", "*.html"))):
    html = open(path, encoding="utf-8").read()
    if 'class="nav-home"' in html:
        continue
    new, n = re.subn(r'(<nav class="header-nav"[^>]*>\n)(\s*)(<a href="/?boek1\.html">Boek 1</a>)',
                     lambda m: m.group(1) + m.group(2) + HOME + "\n" + m.group(2) + m.group(3), html, count=1)
    if n:
        open(path, "w", encoding="utf-8").write(new)
        done += 1
print(f"Home-knop toegevoegd aan {done} pagina's")
