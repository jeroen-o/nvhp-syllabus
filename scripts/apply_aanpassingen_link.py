#!/usr/bin/env python3
"""Voegt de link 'Aanpassingen' toe aan de footer van alle pagina's (na Wijzigingenlog). Idempotent."""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAT = re.compile(r'(<li><a href="(/?)wijzigingen\.html">Wijzigingenlog</a></li>)(?!\s*<li><a href="/?aanpassingen\.html")')


def main():
    n = 0
    for path in glob.glob(f"{ROOT}/*.html") + glob.glob(f"{ROOT}/woordenlijst/*.html") + [f"{ROOT}/scripts/apply_footer.py"]:
        text = open(path, encoding="utf-8").read()
        new = PAT.sub(lambda m: f'{m.group(1)}\n        <li><a href="{m.group(2)}aanpassingen.html">Aanpassingen</a></li>', text)
        if new != text:
            open(path, "w", encoding="utf-8").write(new)
            n += 1
    print(f"Aanpassingen-link toegevoegd in {n} bestanden")


if __name__ == "__main__":
    main()
