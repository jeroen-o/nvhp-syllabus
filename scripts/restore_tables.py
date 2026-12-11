#!/usr/bin/env python3
"""Herstelt tabellen die bij de PDF-conversie tot één regel zijn platgeslagen.

Werkwijze: elke alinea met kolomwit (3+ spaties) wordt teruggezocht in de opmaaktekst van
de bron-PDF (pdftotext -layout, bron/*.pdf). Uit de regels en kolomposities van de PDF volgt
de tabelstructuur; de celinhoud komt uit de HTML (dus inclusief latere actualisaties).
Cijfers worden bij het zoeken gemaskeerd, zodat geactualiseerde bedragen toch matchen.
Alleen regelmatige tabellen worden omgezet; al het andere blijft ongewijzigd.
Idempotent. Draaien ná build.py en de apply_2026-scripts, vóór apply_lists.py.
"""
import html
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Bron-PDF's: standaard bron/ in de repository; met SYLLABUS_BRON een map buiten de repository
BRON = os.environ.get("SYLLABUS_BRON")


def bron(rel):
    return os.path.join(BRON, os.path.basename(rel)) if BRON else os.path.join(ROOT, rel)


BOOKS = {
    "boek1.html": "bron/boek1-recht-en-fiscaliteit.pdf",
    "boek2.html": "bron/boek2-planning.pdf",
    "boek3.html": "bron/boek3-financieren.pdf",
    "boek4.html": "bron/boek4-de-klant-in-beeld.pdf",
}
MAX_LINES = 60


def key(s):
    """Vergelijkingssleutel: witruimte weg, cijfers gemaskeerd."""
    s = html.unescape(s).replace("﻿", "").replace("\t", " ")
    return re.sub(r"\d", "#", re.sub(r"\s+", "", s))


def pdf_lines(pdf):
    txt = subprocess.run(["pdftotext", "-layout", bron(pdf), "-"],
                         capture_output=True, text=True, check=True).stdout
    return [l.rstrip() for l in txt.replace("\f", "\n").split("\n") if l.strip()]


def candidate(text):
    t = text.rstrip()
    t = re.sub(r" {3,}\d{1,3}$", "", t)
    if re.match(r"\d{1,3} [A-Z]", t) and len(t) < 200:
        return False  # voetnoot
    return bool(re.search(r"\S {3,}\S", t)) and "•" not in t


def find(lines, keys, first, target):
    """Zoek opeenvolgende PDF-regels waarvan de sleutel samen gelijk is aan target."""
    for start in first.get(target[:12], []):
        acc, n = "", start
        while n < len(lines) and n - start < MAX_LINES and target.startswith(acc + keys[n]):
            acc += keys[n]
            n += 1
            if acc == target:
                return start, n
        # afgebroken woord aan regeleinde ("verre-" + "kend")
    return None


def columns(rows):
    """Kolomgrenzen: posities die in alle regels leeg zijn. Een gat van één spatie telt alleen
    als grens wanneer er in minstens drie regels aan beide kanten een cijfer staat (getalkolommen)."""
    width = max(len(r) for r in rows)
    padded = [r.ljust(width + 1) for r in rows]
    used = [any(r[i] != " " for r in padded) for i in range(width)]
    spans, i = [], 0
    while i < width:
        if used[i]:
            j = i
            while j < width and used[j]:
                j += 1
            spans.append((i, j))
            i = j
        else:
            i += 1
    merged = []
    for s in spans:
        if merged and s[0] - merged[-1][1] < 2:
            g = merged[-1][1]  # positie van de enkele spatie
            numeric = sum(1 for r in padded if r[g - 1].isdigit() and r[g + 1].isdigit())
            if numeric >= 3:
                merged.append(s)
            else:
                merged[-1] = (merged[-1][0], s[1])
        else:
            merged.append(s)
    return merged


def build_table(rows, tokens):
    cols = columns(rows)
    if len(cols) < 2:
        return None
    table, t = [], 0
    for r in rows:
        cells = [[] for _ in cols]
        for m in re.finditer(r"\S+", r):
            c = next((k for k, (a, b) in enumerate(cols) if a <= m.start() < b), None)
            if c is None or t >= len(tokens):
                return None
            cells[c].append(tokens[t])
            t += 1
        table.append([" ".join(c) for c in cells])
    if t != len(tokens):
        return None
    # twijfel: twee getallen in één cel wijst op kolommen die in de PDF-tekst zijn samengevallen
    num = r"(?:€ ?)?-?\d[\d.,]*%?"
    for row in table:
        for c in row:
            if re.search(rf"^{num} {num}(?: |$)", c) or re.search(rf"[A-Za-z] {num} {num} ", c):
                return None
    # een kolom met alleen een los getal van 1-3 cijfers is een paginanummer (voetnotenblok)
    for k in range(len(cols)):
        col = [row[k] for row in table if row[k]]
        if len(col) == 1 and re.fullmatch(r"\d{1,3}", col[0]):
            return None
    if sum(1 for row in table if re.match(r"\d{1,3}$", row[0]) and re.match(r"(A ?rt\.|Zie|HR|Kamerstukken|Besluit|Wet|Stb)", row[1])) >= 2:
        return None
    cells = [c for row in table for c in row]
    empty = sum(1 for c in cells if not c) / len(cells)
    digit_rows = sum(1 for row in table if any(re.search(r"\d", c) for c in row)) / len(table)
    if digit_rows < 0.3 and empty > 0:
        return None  # schema of stroomdiagram, geen tabel
    if len(table) == 2 and (not re.search(r"[€%]", " ".join(cells)) or re.search(r"\d", " ".join(table[0]))):
        return None  # twee losse regels: meestal bijschriften van een figuur
    if len(cols) >= 5 and empty > 0.25:
        return None  # stamboom e.d.
    if empty > 0.25 and max(len(c) for c in cells) > 60:
        return None  # tekstschema met lange cellen
    if all(re.fullmatch(r"[a-z0-9–-]{1,2}\.?", row[0]) for row in table):
        return None  # opsomming a. b. c.
    if sum(1 for c in cells if re.match(r"- .* \d[\d.]*$", c)) >= 2:
        return None  # balans waarvan kolommen zijn samengevallen
    filled = sum(1 for row in table if sum(1 for c in row if c) >= 2)
    if len(table) < 2 or len(cols) > 8 or filled < 0.7 * len(table):
        return None
    return table


def render(table):
    table = [[re.sub(r"€ (?=\d)", "€\u00a0", c) for c in row] for row in table]
    head = table[0] if len(table) > 2 and all(table[0]) and not any(re.search(r"\d", c) for c in table[0]) else None
    body = table[1:] if head else table
    out = ['<div class="tbl-wrap"><table class="tbl">']
    if head:
        out.append("<thead><tr>" + "".join(f"<th>{c}</th>" for c in head) + "</tr></thead>")
    out.append("<tbody>")
    for row in body:
        out.append("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>")
    out.append("</tbody></table></div>")
    return "\n".join(out)


def process(fname, pdf, dry):
    path = os.path.join(ROOT, fname)
    src = open(path, encoding="utf-8").read().split("\n")
    lines = pdf_lines(pdf)
    keys = [key(l) for l in lines]
    first = {}
    for i, k in enumerate(keys):
        first.setdefault(k[:12], []).append(i)
    # sleutels korter dan 12 tekens ook vindbaar maken
    stats = {"kandidaten": 0, "tabellen": 0, "alinea's in tabellen": 0, "niet gevonden": 0, "onregelmatig": 0}

    def locate(text):
        target = key(text)
        starts = first.get(target[:12], []) if len(target) >= 12 else [i for i, k in enumerate(keys) if k and target.startswith(k)]
        for i in starts:
            acc, n = "", i
            while n < len(lines) and n - i < MAX_LINES and target.startswith(acc + keys[n]):
                acc += keys[n]
                n += 1
                if acc == target:
                    return i, n
        return None

    # 1) per kandidaat-alinea de PDF-regels opzoeken
    hits = {}
    for idx, line in enumerate(src):
        if line.startswith("<p>") and line.endswith("</p>") and candidate(line[3:-4]):
            stats["kandidaten"] += 1
            hit = locate(html.unescape(line[3:-4]))
            if hit:
                hits[idx] = hit
            else:
                stats["niet gevonden"] += 1

    # 2) aansluitende alinea's (in HTML en in de PDF) samenvoegen tot één tabel
    def tokens_of(idxs):
        return [html.escape(t, quote=False) for i in idxs for t in html.unescape(src[i][3:-4]).split()]

    out, idx = [], 0
    while idx < len(src):
        if idx not in hits:
            out.append(src[idx])
            idx += 1
            continue
        group = [idx]
        while group[-1] + 1 in hits and hits[group[-1] + 1][0] == hits[group[-1]][1]:
            group.append(group[-1] + 1)
        table = None
        while group:
            table = build_table(lines[hits[group[0]][0]:hits[group[-1]][1]], tokens_of(group))
            if table or len(group) == 1:
                break
            group.pop()  # probeer een kortere groep
        if table:
            stats["tabellen"] += 1
            stats["alinea's in tabellen"] += len(group)
            out.append(render(table))
        else:
            stats["onregelmatig"] += 1
            out.append(src[idx])
            group = [idx]
        idx = group[-1] + 1
    if not dry and stats["tabellen"]:
        open(path, "w", encoding="utf-8").write("\n".join(out))
    print(fname, stats)


def main():
    dry = "--dry-run" in sys.argv
    for fname, pdf in BOOKS.items():
        process(fname, pdf, dry)


if __name__ == "__main__":
    main()
