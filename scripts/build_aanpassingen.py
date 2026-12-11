#!/usr/bin/env python3
"""Bouwt aanpassingen.html: het afgeschermde log met gewenste aanpassingen aan de syllabus.

De bevindingen staan versleuteld in de pagina (AES-256-GCM, sleutel via PBKDF2 uit het
wachtwoord, niet hoofdlettergevoelig). Het wachtwoord staat nergens in de repository; geef het
mee via de omgevingsvariabele AANPASSINGEN_PW.

  AANPASSINGEN_PW=... python3 scripts/build_aanpassingen.py                 # opnieuw opbouwen
  AANPASSINGEN_PW=... python3 scripts/build_aanpassingen.py --import MAP    # *.json uit MAP toevoegen
  AANPASSINGEN_PW=... python3 scripts/build_aanpassingen.py --besluiten BESTAND   # besluiten van de planner verwerken
  AANPASSINGEN_PW=... python3 scripts/build_aanpassingen.py --besluiten BESTAND --publiceer
      # idem, en bevindingen met een nieuwe tekst doorvoeren in boek1-4.html (blijven in het log staan)
Na --publiceer: build_search_index.py, build_woordenlijst.py en apply_seo_geo.py opnieuw draaien.

Vereist het Python-pakket 'cryptography'.
"""
import base64
import glob
import hashlib
import html
import json
import os
import re
import sys

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "aanpassingen.html")
TEMPLATE = os.path.join(ROOT, "wijzigingen.html")
ITER = 250000
BOOKS = {1: "Boek 1 — Recht en fiscaliteit", 2: "Boek 2 — Planning", 3: "Boek 3 — Financieren", 4: "Boek 4 — De klant in beeld"}
STATUSES = ("open", "aangepast", "geaccepteerd", "genegeerd", "gepubliceerd")
FIELDS = ("boek", "pagina", "sectie", "anker", "categorie", "ernst", "citaat", "probleem", "voorstel", "bron", "bron_url", "zekerheid")


def key_for(password, salt):
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITER)
    return kdf.derive(password.strip().lower().encode("utf-8"))


def encrypt(data, password):
    salt, iv = os.urandom(16), os.urandom(12)
    ct = AESGCM(key_for(password, salt)).encrypt(iv, json.dumps(data, ensure_ascii=False).encode("utf-8"), None)
    return {"iter": ITER, "salt": base64.b64encode(salt).decode(), "iv": base64.b64encode(iv).decode(),
            "ct": base64.b64encode(ct).decode()}


def decrypt(blob, password):
    key = key_for(password, base64.b64decode(blob["salt"]))
    return json.loads(AESGCM(key).decrypt(base64.b64decode(blob["iv"]), base64.b64decode(blob["ct"]), None))


def load_existing(password):
    if not os.path.exists(PAGE):
        return {"items": [], "bijgewerkt": ""}
    m = re.search(r'<script id="ap-data" type="application/json">(.*?)</script>', open(PAGE, encoding="utf-8").read(), re.S)
    return decrypt(json.loads(m.group(1)), password) if m else {"items": [], "bijgewerkt": ""}


def clean(item):
    out = {k: item.get(k, "") for k in FIELDS}
    out["boek"] = int(out["boek"] or 0)
    try:
        out["pagina"] = int(out["pagina"])
    except (TypeError, ValueError):
        out["pagina"] = 0
    for k in FIELDS[2:]:
        out[k] = re.sub(r"\s+", " ", str(out[k] or "")).strip()
    if not re.match(r"https://", out["bron_url"]):
        out["bron_url"] = ""
    out["ernst"] = out["ernst"].lower() if out["ernst"].lower() in ("hoog", "middel", "laag") else "middel"
    out["zekerheid"] = out["zekerheid"].lower() if out["zekerheid"].lower() in ("hoog", "middel", "laag") else "laag"
    for k in ("status", "nieuwe_tekst", "notitie", "besluit_datum", "gepubliceerd_op"):
        out[k] = item.get(k, "")
    out["editie"] = item.get("editie", "")
    out["pagina_nieuw"] = item.get("pagina_nieuw", 0)
    out["status"] = out["status"] if out["status"] in STATUSES else "open"
    out["id"] = item.get("id") or hashlib.sha1(f'{out["boek"]}|{out["pagina"]}|{out["citaat"][:80]}'.encode("utf-8")).hexdigest()[:10]
    return out


def apply_decisions(data, path):
    """Besluiten van de planner (gedownload vanaf de pagina) in het log verwerken."""
    by_id = {i["id"]: i for i in data["items"]}
    n = 0
    for d in json.load(open(path, encoding="utf-8")).get("besluiten", []):
        item = by_id.get(d.get("id"))
        if not item or item["status"] == "gepubliceerd" or d.get("status") not in ("open", "aangepast", "geaccepteerd", "genegeerd"):
            continue
        item["status"] = d["status"]
        item["nieuwe_tekst"] = re.sub(r"\s+", " ", str(d.get("nieuwe_tekst", ""))).strip()
        item["notitie"] = re.sub(r"\s+", " ", str(d.get("notitie", ""))).strip()
        item["besluit_datum"] = str(d.get("datum", ""))[:10]
        n += 1
    print(f"{n} besluiten verwerkt")


def publish(data):
    """Aangepaste/geaccepteerde bevindingen met een nieuwe tekst doorvoeren in de boeken.

    Het citaat moet precies één keer in het boek voorkomen; anders blijft de bevinding staan.
    De bevinding blijft in het log, met status 'gepubliceerd', datum en oude en nieuwe tekst.
    """
    import datetime
    today = datetime.date.today().strftime("%d-%m-%Y")
    done, skipped = 0, []
    for num in BOOKS:
        path = os.path.join(ROOT, f"boek{num}.html")
        text = open(path, encoding="utf-8").read()
        for item in data["items"]:
            if item["boek"] != num or item["status"] not in ("aangepast", "geaccepteerd") or not item["nieuwe_tekst"]:
                continue
            words = [re.escape(html.escape(w, quote=False)) for w in item["citaat"].split()]
            pat = re.compile(r"\s+".join(words))
            hits = pat.findall(text)
            if len(hits) != 1:
                skipped.append(f'boek {num} p.{item["pagina"]}: citaat {len(hits)}x gevonden')
                continue
            text = pat.sub(lambda _m: html.escape(item["nieuwe_tekst"], quote=False), text, count=1)
            item["status"], item["gepubliceerd_op"] = "gepubliceerd", today
            done += 1
        open(path, "w", encoding="utf-8").write(text)
    print(f"{done} aanpassingen doorgevoerd in de boeken; {len(skipped)} overgeslagen")
    for line in skipped:
        print("  overgeslagen:", line)


def hertoets(data):
    """Na een nieuwe editie: staat het citaat van elke bevinding nog letterlijk in de boeken?

    Zet per bevinding editie ("ja"/"nee"), het anker van de paragraaf in de nieuwe tekst en,
    als SYLLABUS_SRC de tekstbestanden per pagina bevat, het paginanummer in de nieuwe editie.
    """
    def norm(t):
        return re.sub(r"\s+", "", html.unescape(t).replace("\u00ad", ""))

    src = os.environ.get("SYLLABUS_SRC")
    found = 0
    for num in BOOKS:
        page = open(os.path.join(ROOT, f"boek{num}.html"), encoding="utf-8").read()
        a = page.index('<main class="content">'); b = page.index("</main>", a)
        text, marks, pos = [], [], 0
        for m in re.finditer(r'<(h[2-4])[^>]*id="([^"]+)"[^>]*>|<[^>]+>|[^<]+', page[a:b]):
            if m.group(2):
                marks.append((pos, m.group(2)))
            elif not m.group(0).startswith("<"):
                t = norm(m.group(0)); text.append(t); pos += len(t)
        text = "".join(text)
        pages, starts = "", []
        if src and os.path.exists(os.path.join(src, f"boek{num}.txt")):
            for pg in open(os.path.join(src, f"boek{num}.txt"), encoding="utf-8").read().split("\x0c"):
                starts.append(len(pages)); pages += norm(re.sub(r"-\n\s*", "", pg))
        for item in data["items"]:
            if item["boek"] != num or item["status"] == "gepubliceerd":
                continue
            k = norm(item["citaat"])
            at = text.find(k) if len(k) >= 12 else -1
            if at < 0:
                item["editie"], item["pagina_nieuw"] = "nee", 0
                continue
            found += 1
            item["editie"] = "ja"
            item["anker"] = next((mid for p0, mid in reversed(marks) if p0 <= at), item["anker"])
            at2 = pages.find(k) if pages else -1
            item["pagina_nieuw"] = (max(i for i, s0 in enumerate(starts) if s0 <= at2) + 1) if at2 >= 0 else 0
    data["editie_label"] = "2026"
    print(f"hertoets: {found} van {len(data['items'])} citaten staan nog letterlijk in de tekst")


def page_html(blob):
    tpl = open(TEMPLATE, encoding="utf-8").read()
    head_end = tpl.index("<!-- seo-geo -->")
    head = tpl[:head_end]
    head = re.sub(r"<title>.*?</title>", "<title>Aanpassingen — NVHP Syllabus Hypothecair Planner</title>", head)
    head = re.sub(r'<meta name="description" content="[^"]*">',
                  '<meta name="description" content="Afgeschermd log met gewenste aanpassingen aan de syllabus.">', head)
    icons = "".join(re.findall(r'<link rel="(?:icon|apple-touch-icon)"[^>]*>\n|<meta name="theme-color"[^>]*>\n', tpl))
    body_start = tpl.index("<body")
    header = tpl[body_start:tpl.index("<main")]
    header = re.sub(r'<section class="book-intro">.*?</section>\s*', "", header, flags=re.S)
    header = header.replace(' aria-current="page"', "")
    tail = tpl[tpl.index("</main>") + len("</main>"):]
    cut = min(tail.index(m) for m in ("<style>", "<script>", "<script src") if m in tail)
    tail = tail[:cut]
    return f"""{head}<meta name="robots" content="noindex, nofollow">
{icons}<style>
.ap-wrap {{ max-width: 1100px; margin: 0 auto; padding: 28px 20px 48px; }}
.ap-wrap h1 {{ color: var(--nvhp-navy); margin: 0 0 6px; font-size: 1.7rem; }}
.ap-lead {{ color: #4a5a6a; margin: 0 0 22px; max-width: 70ch; }}
.ap-lock {{ max-width: 420px; background: #fff; border: 1px solid #dfe5ec; border-radius: 10px; padding: 22px; }}
.ap-lock label {{ display: block; font-weight: 500; color: var(--nvhp-navy); margin-bottom: 8px; }}
.ap-lock input {{ width: 100%; font: inherit; font-size: 1rem; padding: 10px 12px; border: 1px solid #b9c4d0; border-radius: 6px; box-sizing: border-box; }}
.ap-btn {{ font: inherit; font-weight: 500; background: var(--nvhp-navy); color: #fff; border: 0; border-radius: 6px; padding: 10px 16px; cursor: pointer; min-height: 44px; }}
.ap-btn.alt {{ background: #fff; color: var(--nvhp-navy); border: 1px solid var(--nvhp-navy); }}
.ap-lock .ap-btn {{ margin-top: 12px; width: 100%; }}
.ap-err {{ color: #b3261e; margin: 10px 0 0; min-height: 1.3em; }}
.ap-stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 10px; margin: 0 0 18px; }}
.ap-stat {{ background: #fff; border: 1px solid #dfe5ec; border-radius: 8px; padding: 12px 14px; }}
.ap-stat b {{ display: block; font-size: 1.5rem; color: var(--nvhp-navy); }}
.ap-stat span {{ font-size: .85rem; color: #5b6b7c; }}
.ap-filters {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin: 0 0 16px; }}
.ap-filters select, .ap-filters input {{ font: inherit; padding: 9px 10px; border: 1px solid #b9c4d0; border-radius: 6px; background: #fff; min-height: 44px; box-sizing: border-box; }}
.ap-filters input {{ flex: 1 1 220px; }}
.ap-count {{ color: #5b6b7c; font-size: .9rem; margin: 0 0 10px; }}
.ap-card {{ background: #fff; border: 1px solid #dfe5ec; border-left: 5px solid #9aa9b8; border-radius: 8px; padding: 14px 16px; margin: 0 0 12px; }}
.ap-card.hoog {{ border-left-color: var(--nvhp-red, #e7443b); }}
.ap-card.middel {{ border-left-color: #e0a100; }}
.ap-meta {{ display: flex; flex-wrap: wrap; gap: 6px 10px; align-items: center; font-size: .84rem; color: #5b6b7c; margin: 0 0 8px; }}
.ap-tag {{ background: #eef2f6; color: var(--nvhp-navy); border-radius: 999px; padding: 2px 10px; font-weight: 500; }}
.ap-tag.hoog {{ background: #fde8e6; color: #a1261f; }}
.ap-tag.ed-ja {{ background: #e3f1e6; color: #1d6b36; }}
.ap-tag.ed-nee {{ background: #eceff3; color: #51606f; }}
.ap-tag.middel {{ background: #fff3d1; color: #7a5600; }}
.ap-card h2 {{ font-size: 1rem; margin: 0 0 8px; color: var(--nvhp-navy); }}
.ap-card h2 a {{ color: inherit; }}
.ap-open {{ display: inline-block; margin: 2px 0 4px; font-weight: 600; color: var(--nvhp-red); text-decoration: none; }}
.ap-open:hover {{ text-decoration: underline; }}
.sr-only {{ position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }}
@media print {{ .ap-open {{ display: none; }} }}
.ap-quote {{ margin: 0 0 8px; padding: 8px 12px; background: #f6f8fa; border-radius: 6px; font-style: italic; color: #333; }}
.ap-card p {{ margin: 0 0 6px; }}
.ap-tag.st-aangepast, .ap-tag.st-geaccepteerd {{ background: #e3f3e6; color: #1d6b2f; }}
.ap-tag.st-genegeerd {{ background: #e9ecef; color: #5b6b7c; }}
.ap-tag.st-gepubliceerd {{ background: var(--nvhp-navy); color: #fff; }}
.ap-card.is-genegeerd {{ opacity: .62; }}
.ap-new {{ margin: 8px 0; padding: 8px 12px; background: #eef7f0; border-radius: 6px; }}
.ap-actions {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }}
.ap-actions .ap-btn {{ padding: 8px 14px; }}
.ap-btn.ok {{ background: #1d6b2f; }}
.ap-btn.quiet {{ background: #fff; color: #4a5a6a; border: 1px solid #b9c4d0; }}
.ap-edit {{ margin-top: 12px; padding: 12px; background: #f6f8fa; border-radius: 8px; }}
.ap-edit label {{ display: block; font-weight: 500; color: var(--nvhp-navy); margin: 0 0 4px; }}
.ap-edit textarea, .ap-edit input {{ width: 100%; box-sizing: border-box; font: inherit; padding: 9px 10px; border: 1px solid #b9c4d0; border-radius: 6px; margin: 0 0 10px; }}
.ap-edit textarea {{ min-height: 110px; resize: vertical; }}
.ap-decide {{ background: #fff; border: 1px solid #dfe5ec; border-radius: 8px; padding: 14px 16px; margin: 0 0 16px; }}
.ap-decide p {{ margin: 0 0 10px; color: #4a5a6a; }}
.ap-decide .ap-actions {{ margin-top: 0; }}
.ap-card {{ overflow-wrap: anywhere; min-width: 0; }}
.ap-filters select {{ max-width: 100%; min-width: 0; }}
.ap-wrap {{ box-sizing: border-box; width: 100%; }}
.ap-card p b {{ color: var(--nvhp-navy); }}
.ap-src {{ font-size: .88rem; color: #4a5a6a; overflow-wrap: anywhere; }}
@media (max-width: 600px) {{ .ap-wrap {{ padding: 20px 16px 40px; }} .ap-filters select {{ flex: 1 1 45%; }} }}
</style>
</head>
{header}<main class="ap-wrap">
  <h1>Aanpassingen</h1>
  <p class="ap-lead">Log met gewenste aanpassingen aan de syllabus, per bevinding met vindplaats (boek, pagina in editie 2026, paragraaf), voorstel en bron. Deze pagina is afgeschermd.</p>
  <form class="ap-lock" id="ap-lock" autocomplete="off">
    <label for="ap-pw">Wachtwoord</label>
    <input type="password" id="ap-pw" autocomplete="off" autocapitalize="none" spellcheck="false">
    <button class="ap-btn" type="submit">Openen</button>
    <p class="ap-err" id="ap-err" role="alert"></p>
  </form>
  <div id="ap-app" hidden></div>
  <noscript><p>Voor deze pagina is JavaScript nodig.</p></noscript>
</main>
{tail}<script id="ap-data" type="application/json">{json.dumps(blob)}</script>
<script>
(function () {{
  var BOOKS = {json.dumps(BOOKS, ensure_ascii=False)};
  var data = null, view = [], dec = {{}}, editing = null;
  var KEY = "nvhp-aanpassingen-besluiten";
  var LABEL = {{open: "open", aangepast: "aangepast", geaccepteerd: "geaccepteerd", genegeerd: "genegeerd", gepubliceerd: "gepubliceerd"}};
  function loadDec() {{ try {{ dec = JSON.parse(localStorage.getItem(KEY) || "{{}}") || {{}}; }} catch (e) {{ dec = {{}}; }} }}
  function saveDec() {{ try {{ localStorage.setItem(KEY, JSON.stringify(dec)); }} catch (e) {{}} }}
  function eff(it) {{
    var d = it.status === "gepubliceerd" ? null : dec[it.id];
    return {{status: d ? d.status : (it.status || "open"), nieuwe_tekst: d ? d.nieuwe_tekst : (it.nieuwe_tekst || ""),
      notitie: d ? d.notitie : (it.notitie || ""), lokaal: !!d}};
  }}
  function decide(id, status, tekst, notitie) {{
    dec[id] = {{status: status, nieuwe_tekst: tekst || "", notitie: notitie || "", datum: new Date().toISOString().slice(0, 10)}};
    saveDec();
  }}
  function today() {{ return new Date().toISOString().slice(0, 10); }}
  function b64(s) {{ var b = atob(s), a = new Uint8Array(b.length); for (var i = 0; i < b.length; i++) a[i] = b.charCodeAt(i); return a; }}
  function esc(s) {{ return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) {{ return {{"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}}[c]; }}); }}
  async function open(pw) {{
    var blob = JSON.parse(document.getElementById("ap-data").textContent);
    var enc = new TextEncoder();
    var base = await crypto.subtle.importKey("raw", enc.encode(pw.trim().toLowerCase()), "PBKDF2", false, ["deriveKey"]);
    var key = await crypto.subtle.deriveKey({{name: "PBKDF2", salt: b64(blob.salt), iterations: blob.iter, hash: "SHA-256"}}, base,
      {{name: "AES-GCM", length: 256}}, false, ["decrypt"]);
    var plain = await crypto.subtle.decrypt({{name: "AES-GCM", iv: b64(blob.iv)}}, key, b64(blob.ct));
    return JSON.parse(new TextDecoder().decode(plain));
  }}
  function card(it) {{
    var oud = data.editie_label ? " (editie 2025)" : "";
    var where = (BOOKS[it.boek] || "Boek " + it.boek) + (it.pagina ? ", p. " + it.pagina + oud : "");
    var ed = !data.editie_label || it.status === "gepubliceerd" ? "" : it.editie === "ja"
      ? '<span class="ap-tag ed-ja">editie ' + esc(data.editie_label) + ": citaat ongewijzigd" + (it.pagina_nieuw ? ", p. " + it.pagina_nieuw : "") + "</span>"
      : '<span class="ap-tag ed-nee">editie ' + esc(data.editie_label) + ": citaat niet meer gevonden</span>";
    var pg = it.pagina_nieuw || it.pagina;
    var link = "boek" + it.boek + ".html" + (it.citaat ? "?vind=" + encodeURIComponent(it.citaat.slice(0, 120)) : "") + (it.anker ? "#" + encodeURIComponent(it.anker) : "");
    var open = '<a class="ap-open" href="' + link + '" target="_blank" rel="noopener">Bekijk in boek ' + it.boek + (pg ? ", p. " + pg : "") + ' <span aria-hidden="true">↗</span><span class="sr-only"> (opent in nieuw tabblad)</span></a>';
    var src = it.bron_url ? '<a href="' + esc(it.bron_url) + '" target="_blank" rel="noopener">' + esc(it.bron || it.bron_url) + "</a>" : esc(it.bron || "geen bron gevonden");
    var e = eff(it), act = "";
    if (it.status === "gepubliceerd") {{
      act = '<p class="ap-src">Doorgevoerd in de syllabus op ' + esc(it.gepubliceerd_op) + ".</p>";
    }} else if (editing === it.id) {{
      act = '<div class="ap-edit"><label for="ap-nt">Nieuwe tekst (vervangt het citaat in het boek)</label><textarea id="ap-nt">' + esc(e.nieuwe_tekst || it.citaat) +
        '</textarea><label for="ap-no">Notitie voor het log (optioneel)</label><input id="ap-no" value="' + esc(e.notitie) +
        '"><div class="ap-actions"><button class="ap-btn" type="button" data-act="bewaar" data-id="' + it.id +
        '">Aanpassing bewaren</button><button class="ap-btn quiet" type="button" data-act="annuleer" data-id="' + it.id + '">Annuleren</button></div></div>';
    }} else {{
      act = '<div class="ap-actions"><button class="ap-btn alt" type="button" data-act="aanpassen" data-id="' + it.id + '">Aanpassen</button>' +
        '<button class="ap-btn ok" type="button" data-act="geaccepteerd" data-id="' + it.id + '">Accepteren</button>' +
        '<button class="ap-btn quiet" type="button" data-act="genegeerd" data-id="' + it.id + '">Negeren</button>' +
        (e.status !== "open" ? '<button class="ap-btn quiet" type="button" data-act="open" data-id="' + it.id + '">Terug naar open</button>' : "") + "</div>";
    }}
    var extra = (e.nieuwe_tekst ? '<p class="ap-new"><b>Nieuwe tekst:</b> ' + esc(e.nieuwe_tekst) + "</p>" : "") +
      (e.notitie ? "<p><b>Notitie:</b> " + esc(e.notitie) + "</p>" : "");
    return '<article class="ap-card ' + esc(it.ernst) + " is-" + esc(e.status) + '" id="ap-' + it.id + '"><div class="ap-meta"><span class="ap-tag st-' + esc(e.status) + '">' + esc(LABEL[e.status] || e.status) +
      (e.lokaal ? " · nog niet aangeleverd" : "") + '</span><span class="ap-tag ' + esc(it.ernst) + '">' + esc(it.ernst) +
      '</span><span class="ap-tag">' + esc(it.categorie) + "</span>" + ed + "<span>" + esc(where) + "</span><span>zekerheid: " + esc(it.zekerheid) + "</span></div>" +
      '<h2><a href="' + link + '" target="_blank" rel="noopener">' + esc(it.sectie || "Zonder paragraaf") + "</a></h2>" +
      (it.citaat ? '<p class="ap-quote">“' + esc(it.citaat) + "”</p>" : "") +
      "<p><b>Probleem:</b> " + esc(it.probleem) + "</p><p><b>Voorstel:</b> " + esc(it.voorstel) + "</p>" +
      '<p class="ap-src"><b>Bron:</b> ' + src + "</p>" + open + extra + act + "</article>";
  }}
  function apply() {{
    var f = function (id) {{ var el = document.getElementById(id); return el ? el.value : ""; }};
    var q = f("ap-q").toLowerCase(), order = {{hoog: 0, middel: 1, laag: 2}};
    view = data.items.filter(function (it) {{
      return (!f("ap-boek") || String(it.boek) === f("ap-boek")) && (!f("ap-ernst") || it.ernst === f("ap-ernst")) &&
        (!f("ap-cat") || it.categorie === f("ap-cat")) && (!f("ap-status") || eff(it).status === f("ap-status")) && (!f("ap-ed") || (it.editie || "nee") === f("ap-ed")) &&
        (!q || [it.sectie, it.citaat, it.probleem, it.voorstel, it.bron].join(" ").toLowerCase().indexOf(q) >= 0);
    }});
    if (f("ap-sort") === "ernst") view.sort(function (a, b) {{ return order[a.ernst] - order[b.ernst] || a.boek - b.boek || a.pagina - b.pagina; }});
    else view.sort(function (a, b) {{ return a.boek - b.boek || a.pagina - b.pagina; }});
    document.getElementById("ap-count").textContent = view.length + " van " + data.items.length + " bevindingen";
    document.getElementById("ap-list").innerHTML = view.map(card).join("") || "<p>Geen bevindingen met deze filters.</p>";
    var c = {{open: 0, aangepast: 0, geaccepteerd: 0, genegeerd: 0, gepubliceerd: 0}}, wacht = 0;
    data.items.forEach(function (it) {{ var e = eff(it); c[e.status] = (c[e.status] || 0) + 1; if (e.lokaal) wacht++; }});
    document.getElementById("ap-tally").textContent = c.open + " open · " + c.aangepast + " aangepast · " + c.geaccepteerd + " geaccepteerd · " +
      c.genegeerd + " genegeerd · " + c.gepubliceerd + " gepubliceerd. " + wacht + " besluit(en) staan alleen in deze browser en zijn nog niet aangeleverd.";
  }}
  function render() {{
    var n = function (k, v) {{ return data.items.filter(function (it) {{ return it[k] === v; }}).length; }};
    var cats = Array.from(new Set(data.items.map(function (it) {{ return it.categorie; }}))).sort();
    var app = document.getElementById("ap-app");
    app.innerHTML = '<div class="ap-stats"><div class="ap-stat"><b>' + data.items.length + "</b><span>bevindingen</span></div>" +
      '<div class="ap-stat"><b>' + n("ernst", "hoog") + "</b><span>ernst hoog</span></div>" +
      '<div class="ap-stat"><b>' + n("ernst", "middel") + "</b><span>ernst middel</span></div>" +
      '<div class="ap-stat"><b>' + n("ernst", "laag") + "</b><span>ernst laag</span></div>" +
      [1, 2, 3, 4].map(function (b) {{ return '<div class="ap-stat"><b>' + n("boek", b) + "</b><span>boek " + b + "</span></div>"; }}).join("") + "</div>" +
      '<p class="ap-count">Bijgewerkt: ' + esc(data.bijgewerkt) + ". " + (data.basis ? "De bevindingen zijn opgesteld bij editie " + esc(data.basis) + " (bijgewerkt tot 1 maart 2026); de paginanummers verwijzen naar die editie. " : "") + (data.editie_label ? "De bevindingen zijn opgesteld bij editie 2025. De site toont nu editie " + esc(data.editie_label) + ": bij " + n("editie", "ja") + " bevindingen staat het citaat nog letterlijk in de tekst, bij " + (data.items.length - n("editie", "ja")) + " niet meer (herschreven, vervallen of al aangepast). " : "") + "De bevindingen zijn geautomatiseerd opgesteld en moeten door een vakdocent worden beoordeeld voordat de tekst wordt aangepast.</p>" +
      '<div class="ap-filters"><select id="ap-boek" aria-label="Boek"><option value="">Alle boeken</option>' +
      [1, 2, 3, 4].map(function (b) {{ return '<option value="' + b + '">' + esc(BOOKS[b]) + "</option>"; }}).join("") + "</select>" +
      '<select id="ap-ernst" aria-label="Ernst"><option value="">Elke ernst</option><option>hoog</option><option>middel</option><option>laag</option></select>' +
      '<select id="ap-cat" aria-label="Categorie"><option value="">Alle categorieën</option>' + cats.map(function (c) {{ return "<option>" + esc(c) + "</option>"; }}).join("") + "</select>" +
      '<select id="ap-status" aria-label="Status"><option value="">Elke status</option><option>open</option><option>aangepast</option><option>geaccepteerd</option><option>genegeerd</option><option>gepubliceerd</option></select>' +
      (data.editie_label ? '<select id="ap-ed" aria-label="Editie ' + esc(data.editie_label) + '"><option value="">Editie ' + esc(data.editie_label) + ': alles</option><option value="ja">Citaat staat nog in de tekst</option><option value="nee">Citaat niet meer gevonden</option></select>' : "") +
      '<select id="ap-sort" aria-label="Sortering"><option value="plek">Op boek en pagina</option><option value="ernst">Op ernst</option></select>' +
      '<input type="search" id="ap-q" placeholder="Zoek in bevindingen" aria-label="Zoek in bevindingen">' +
      '<button class="ap-btn alt" id="ap-print" type="button">Print</button><button class="ap-btn alt" id="ap-csv" type="button">Download CSV</button></div>' +
      '<div class="ap-decide"><p><b>Besluiten.</b> Kies per bevinding Aanpassen, Accepteren of Negeren. Uw besluiten worden in deze browser bewaard. ' +
      'Bewaar ze als besluitenbestand en lever dat aan om te laten publiceren; een eerder bewaard bestand kunt u hier weer inladen. ' +
      'Na publicatie blijft de bevinding in dit log staan met de status gepubliceerd.</p><p id="ap-tally"></p>' +
      '<div class="ap-actions"><button class="ap-btn" id="ap-save" type="button">Besluitenbestand bewaren</button>' +
      '<button class="ap-btn alt" id="ap-load" type="button">Besluitenbestand inladen</button>' +
      '<input type="file" id="ap-file" accept="application/json,.json" hidden></div><p class="ap-err" id="ap-msg" role="status"></p></div>' +
      '<p class="ap-count" id="ap-count"></p><div id="ap-list"></div>';
    app.hidden = false;
    document.getElementById("ap-list").addEventListener("click", function (ev) {{
      var b = ev.target.closest("button[data-act]");
      if (!b) return;
      var id = b.getAttribute("data-id"), a = b.getAttribute("data-act");
      var it = data.items.filter(function (x) {{ return x.id === id; }})[0];
      if (!it) return;
      if (a === "aanpassen") editing = id;
      else if (a === "annuleer") editing = null;
      else if (a === "bewaar") {{
        var t = document.getElementById("ap-nt").value.replace(/\\s+/g, " ").trim();
        if (!t) {{ document.getElementById("ap-nt").focus(); return; }}
        decide(id, "aangepast", t, document.getElementById("ap-no").value.trim());
        editing = null;
      }} else if (a === "open") {{ delete dec[id]; saveDec(); if (it.status !== "open") decide(id, "open", "", ""); }}
      else decide(id, a, a === "geaccepteerd" ? eff(it).nieuwe_tekst : "", eff(it).notitie);
      apply();
      var el = document.getElementById("ap-" + id);
      if (el && a === "aanpassen") document.getElementById("ap-nt").focus();
    }});
    function msg(t) {{ document.getElementById("ap-msg").textContent = t; }}
    document.getElementById("ap-save").addEventListener("click", function () {{
      var list = Object.keys(dec).map(function (id) {{ var d = dec[id]; return {{id: id, status: d.status, nieuwe_tekst: d.nieuwe_tekst, notitie: d.notitie, datum: d.datum}}; }});
      var a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([JSON.stringify({{soort: "nvhp-aanpassingen-besluiten", gemaakt: today(), besluiten: list}}, null, 1)], {{type: "application/json"}}));
      a.download = "besluiten-aanpassingen-" + today() + ".json";
      document.body.appendChild(a);
      a.click();
      a.remove();
      msg(list.length + " besluit(en) bewaard in het besluitenbestand.");
    }});
    document.getElementById("ap-load").addEventListener("click", function () {{ document.getElementById("ap-file").click(); }});
    document.getElementById("ap-file").addEventListener("change", function () {{
      var file = this.files[0], input = this;
      if (!file) return;
      var r = new FileReader();
      r.onload = function () {{
        try {{
          var j = JSON.parse(r.result), n = 0, ids = {{}};
          if (j.soort !== "nvhp-aanpassingen-besluiten" || !Array.isArray(j.besluiten)) throw new Error("x");
          data.items.forEach(function (it) {{ ids[it.id] = it; }});
          j.besluiten.forEach(function (d) {{
            if (ids[d.id] && ids[d.id].status !== "gepubliceerd" && LABEL[d.status] && d.status !== "gepubliceerd") {{
              dec[d.id] = {{status: d.status, nieuwe_tekst: String(d.nieuwe_tekst || ""), notitie: String(d.notitie || ""), datum: String(d.datum || today())}};
              n++;
            }}
          }});
          saveDec();
          apply();
          msg(n + " besluit(en) ingeladen uit " + file.name + ".");
        }} catch (e) {{ msg("Dit is geen geldig besluitenbestand."); }}
        input.value = "";
      }};
      r.readAsText(file);
    }});
    ["ap-boek", "ap-ernst", "ap-cat", "ap-status", "ap-ed", "ap-sort"].forEach(function (id) {{ var el = document.getElementById(id); if (el) el.addEventListener("change", apply); }});
    document.getElementById("ap-q").addEventListener("input", apply);
    document.getElementById("ap-print").addEventListener("click", function () {{
      var w = window.open("", "_blank");
      if (!w) return;
      var rows = view.map(function (it) {{
        return "<tr><td>" + it.boek + "</td><td>" + (it.pagina || "") + "</td><td>" + esc(it.sectie) + "</td><td>" + esc(it.ernst) + "</td><td>" + esc(it.citaat) +
          "</td><td>" + esc(it.probleem) + "</td><td>" + esc(it.voorstel) + "</td><td>" + esc(it.bron) + (it.bron_url ? "<br>" + esc(it.bron_url) : "") + "</td></tr>";
      }}).join("");
      w.document.write('<!doctype html><html lang="nl"><head><meta charset="utf-8"><title>Gewenste aanpassingen syllabus</title><style>body{{font:10pt Roboto,Arial,sans-serif;color:#222}}h1{{color:#234765;font-size:15pt}}table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #bbb;padding:4px 6px;vertical-align:top;text-align:left;overflow-wrap:anywhere}}th{{background:#234765;color:#fff}}@page{{size:A4 landscape;margin:12mm}}</style></head><body><h1>Gewenste aanpassingen syllabus (' +
        view.length + ')</h1><table><thead><tr><th>Boek</th><th>Pag.</th><th>Paragraaf</th><th>Ernst</th><th>Citaat</th><th>Probleem</th><th>Voorstel</th><th>Bron</th></tr></thead><tbody>' + rows + "</tbody></table></body></html>");
      w.document.close();
      w.focus();
      w.print();
    }});
    document.getElementById("ap-csv").addEventListener("click", function () {{
      var cols = ["boek", "pagina", "sectie", "categorie", "ernst", "zekerheid", "status", "editie", "pagina_nieuw", "citaat", "probleem", "voorstel", "nieuwe_tekst", "notitie", "bron", "bron_url"];
      var csv = "\\ufeff" + cols.join(";") + "\\r\\n" + view.map(function (it) {{
        var e = eff(it), row = Object.assign({{}}, it, {{status: e.status, nieuwe_tekst: e.nieuwe_tekst, notitie: e.notitie}});
        return cols.map(function (c) {{ return '"' + String(row[c] == null ? "" : row[c]).replace(/"/g, '""') + '"'; }}).join(";");
      }}).join("\\r\\n");
      var a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([csv], {{type: "text/csv;charset=utf-8"}}));
      a.download = "aanpassingen-syllabus.csv";
      document.body.appendChild(a);
      a.click();
      a.remove();
    }});
    apply();
  }}
  document.getElementById("ap-lock").addEventListener("submit", function (e) {{
    e.preventDefault();
    var err = document.getElementById("ap-err");
    err.textContent = "";
    open(document.getElementById("ap-pw").value).then(function (d) {{
      data = d;
      loadDec();
      Object.keys(dec).forEach(function (id) {{  // besluiten die al in het log zijn verwerkt niet meer als lokaal tonen
        var it = d.items.filter(function (x) {{ return x.id === id; }})[0], l = dec[id];
        if (!it || it.status === "gepubliceerd" || (it.status === l.status && (it.nieuwe_tekst || "") === l.nieuwe_tekst && (it.notitie || "") === l.notitie)) delete dec[id];
      }});
      saveDec();
      document.getElementById("ap-lock").hidden = true;
      render();
    }}).catch(function () {{ err.textContent = "Onjuist wachtwoord."; }});
  }});
}})();
</script>
<script src="banner.js" defer></script>
<script src="search.js" defer></script>
</body>
</html>
"""


def main():
    password = os.environ.get("AANPASSINGEN_PW")
    if not password:
        sys.exit("Zet het wachtwoord in AANPASSINGEN_PW.")
    data = load_existing(password)
    label = data.get("editie_label", "")
    if "--nieuw" in sys.argv:
        # Nieuw log op basis van de huidige editie: het oude log wordt versleuteld gearchiveerd,
        # alleen bevindingen waarvan het citaat nog letterlijk in de tekst staat gaan mee.
        folder = sys.argv[sys.argv.index("--nieuw") + 1]
        arch = os.path.join(ROOT, "scripts", "aanpassingen-editie2025.enc.json")
        if data["items"] and not os.path.exists(arch):
            json.dump(encrypt(data, password), open(arch, "w", encoding="utf-8"))
            print(f"archief: {len(data['items'])} bevindingen -> {os.path.relpath(arch, ROOT)}")
        keep = [i for i in data["items"] if i.get("editie") == "ja" or i.get("status") == "gepubliceerd"]
        for i in keep:
            if i.get("pagina_nieuw"):
                i["pagina"] = i["pagina_nieuw"]
        data = {"items": keep, "bijgewerkt": "", "basis": "2026", "editie_label": ""}
        label = ""
        sys.argv += ["--import", folder]
    if "--import" in sys.argv:
        folder = sys.argv[sys.argv.index("--import") + 1]
        seen = {(i["boek"], i["pagina"], i["citaat"][:60]) for i in data["items"]}
        for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
            for raw in json.load(open(path, encoding="utf-8")):
                item = clean(raw)
                k = (item["boek"], item["pagina"], item["citaat"][:60])
                if item["boek"] in BOOKS and item["probleem"] and k not in seen:
                    seen.add(k)
                    data["items"].append(item)
        import datetime
        data["bijgewerkt"] = datetime.date.today().strftime("%d-%m-%Y")
    data["items"] = [clean(i) for i in data["items"]]
    if "--besluiten" in sys.argv:
        apply_decisions(data, sys.argv[sys.argv.index("--besluiten") + 1])
    if "--publiceer" in sys.argv:
        publish(data)
    if "--hertoets" in sys.argv:
        hertoets(data)
    data.setdefault("editie_label", label)
    if "--nieuw" in sys.argv:
        hertoets(data)
        data["editie_label"] = ""
        mis = [i for i in data["items"] if i.get("editie") != "ja"]
        print(f"citaat niet letterlijk teruggevonden: {len(mis)}")
    data["items"].sort(key=lambda i: (i["boek"], i["pagina"]))
    open(PAGE, "w", encoding="utf-8").write(page_html(encrypt(data, password)))
    print(f"aanpassingen.html: {len(data['items'])} bevindingen")


if __name__ == "__main__":
    main()
