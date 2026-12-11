#!/usr/bin/env python3
"""Voegt de link 'Woordenlijst' toe aan header-navigatie en footer van alle pagina's. Idempotent."""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    for path in sorted(glob.glob(os.path.join(ROOT, "*.html"))):
        name = os.path.basename(path)
        if name == "woordenlijst.html":
            continue  # wordt gegenereerd uit 404.html
        html = open(path, encoding="utf-8").read()
        if "woordenlijst.html" in html:
            continue
        new = re.sub(r'(\n\s*)<a href="(/?)bijlagen\.html">Bijlagen</a>',
                     lambda m: f'{m.group(0)}{m.group(1)}<a href="{m.group(2)}woordenlijst.html">Woordenlijst</a>', html, count=1)
        new = re.sub(r'(\n\s*)<li><a href="(/?)bijlagen\.html">Bijlagen</a></li>',
                     lambda m: f'{m.group(0)}{m.group(1)}<li><a href="{m.group(2)}woordenlijst.html">Woordenlijst</a></li>', new, count=1)
        if new != html:
            open(path, "w", encoding="utf-8").write(new)
            print(f"bijgewerkt: {name}")


if __name__ == "__main__":
    main()
