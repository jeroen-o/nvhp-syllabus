#!/usr/bin/env python3
"""Plaatst de NVHP-sloganbanner ("Voor een hypotheek die klopt") direct boven de footer.

Idempotent: bestaande banner (tussen de markers) wordt vervangen. Opnieuw draaien na build.py.
"""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START, END = "<!-- slogan-banner:start -->", "<!-- slogan-banner:end -->"
HEART = ('<svg class="slogan-heart" viewBox="0 0 24 24" aria-hidden="true">'
         '<path d="M12 21s-7.5-4.6-10-9.3C.3 8.4 1.9 4.5 5.6 4.1c2-.2 3.7.8 4.7 2.3L12 8.6l1.7-2.2'
         'c1-1.5 2.7-2.5 4.7-2.3 3.7.4 5.3 4.3 3.6 7.6C19.5 16.4 12 21 12 21z"/></svg>')
BANNER = f'''{START}
<aside class="slogan-banner no-print" aria-label="NVHP — Voor een hypotheek die klopt">
  <p class="slogan-line" aria-hidden="true">Voor een hypotheek die <span class="slogan-nowrap">kl{HEART}pt</span></p>
  <p class="slogan-sub">Nederlandse Vereniging van Hypothecair Planners</p>
</aside>
{END}
'''


def main():
    for path in sorted(glob.glob(os.path.join(ROOT, "*.html"))):
        html = open(path, encoding="utf-8").read()
        new = re.sub(re.escape(START) + r".*?" + re.escape(END) + r"\n?", "", html, flags=re.S)
        new, n = re.subn(r'(<footer class="site-footer-rich)', lambda m: BANNER + m.group(1), new, count=1)
        if not n:
            print(f"OVERGESLAGEN (geen footer): {os.path.basename(path)}")
            continue
        if new != html:
            open(path, "w", encoding="utf-8").write(new)
            print(f"bijgewerkt: {os.path.basename(path)}")


if __name__ == "__main__":
    main()
