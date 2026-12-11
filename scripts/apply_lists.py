#!/usr/bin/env python3
"""Zet opsommingen die bij de PDF-conversie in één alinea zijn beland ("… : • a • b • c")
om naar echte HTML-lijsten.

- Tekst vóór het eerste opsommingsteken blijft een alinea.
- Een alinea die met een opsommingsteken begint direct na een lijst (pagina-overgang)
  wordt aan die lijst toegevoegd.
- "kop: - a - b - c" binnen een punt wordt een geneste lijst.
- Er wordt geen tekst verwijderd of verplaatst buiten de alinea.
Idempotent; draaien ná fix_flattened_figures.py en vóór build_search_index.py.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOOKS = ["boek1.html", "boek2.html", "boek3.html", "boek4.html"]
SUB_RE = re.compile(r"^(.*?:)\s+[-–]\s+(\S.*)$")
SUB_SPLIT = re.compile(r"\s+[-–]\s+")
CLOSE = "</ul>"


def item_html(text):
    m = SUB_RE.match(text)
    if m:
        parts = [x.strip() for x in SUB_SPLIT.split(m.group(2)) if x.strip()]
        if len(parts) >= 2:
            sub = "".join(f"<li>{x}</li>" for x in parts)
            return f"<li>{m.group(1)}<ul>{sub}</ul></li>"
    return f"<li>{text}</li>"


def convert(html):
    out, n = [], 0
    for line in html.split("\n"):
        if not (line.startswith("<p>") and line.endswith("</p>") and "•" in line):
            out.append(line)
            continue
        pre, *items = [re.sub(r"\s{2,}", " ", x).strip() for x in line[3:-4].split("•")]
        items = [x for x in items if x]
        if not items:
            out.append(line)
            continue
        n += 1
        lis = [item_html(x) for x in items]
        if not pre and out and out[-1] == CLOSE:
            out.pop()  # lijst loopt door over een pagina-overgang
        else:
            if pre:
                out.append(f"<p>{pre}</p>")
            out.append('<ul class="list">')
        out.extend(lis)
        out.append(CLOSE)
    return "\n".join(out), n


def main():
    dry = "--dry-run" in sys.argv
    for fname in BOOKS:
        path = os.path.join(ROOT, fname)
        html = open(path, encoding="utf-8").read()
        new, n = convert(html)
        if n and not dry:
            open(path, "w", encoding="utf-8").write(new)
        print(f"{fname}: {n} alinea's omgezet naar lijsten")


if __name__ == "__main__":
    main()
