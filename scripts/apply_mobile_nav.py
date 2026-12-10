#!/usr/bin/env python3
"""Mobiele navigatie: menuknop in de header die de navigatie in- en uitklapt.

Zonder JavaScript blijft de navigatie gewoon zichtbaar (de knop en het inklappen
gelden alleen als de klasse 'nav-js' op <html> staat). Idempotent; opnieuw draaien na build.py.
"""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = "<!-- mobile-nav -->"
BUTTON = f'''{MARK}<script>document.documentElement.classList.add('nav-js');</script>
    <button type="button" class="nav-toggle" aria-expanded="false" aria-controls="site-nav"><span class="nav-toggle-icon" aria-hidden="true"><span></span></span><span class="nav-toggle-label">Menu</span></button>
    '''


def main():
    for path in sorted(glob.glob(os.path.join(ROOT, "*.html"))):
        html = open(path, encoding="utf-8").read()
        if MARK in html:
            continue
        new, n = re.subn(r'<nav class="header-nav"', lambda m: BUTTON + '<nav class="header-nav" id="site-nav"', html, count=1)
        if not n:
            print(f"OVERGESLAGEN (geen header-nav): {os.path.basename(path)}")
            continue
        open(path, "w", encoding="utf-8").write(new)
        print(f"bijgewerkt: {os.path.basename(path)}")


if __name__ == "__main__":
    main()
