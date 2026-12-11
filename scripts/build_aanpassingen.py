#!/usr/bin/env python3
"""Bouwt aanpassingen.html: het afgeschermde log met gewenste aanpassingen aan de syllabus.

De bevindingen staan versleuteld in de pagina (AES-256-GCM, sleutel via PBKDF2 uit het
wachtwoord, niet hoofdlettergevoelig). Het wachtwoord staat nergens in de repository; geef het
mee via de omgevingsvariabele AANPASSINGEN_PW.

  AANPASSINGEN_PW=... python3 scripts/build_aanpassingen.py                 # opnieuw opbouwen
  AANPASSINGEN_PW=... python3 scripts/build_aanpassingen.py --import MAP    # *.json uit MAP toevoegen

Vereist het Python-pakket 'cryptography'.
"""
import base64
import glob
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
    out["status"] = item.get("status", "open")
    return out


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
.ap-tag.middel {{ background: #fff3d1; color: #7a5600; }}
.ap-card h2 {{ font-size: 1rem; margin: 0 0 8px; color: var(--nvhp-navy); }}
.ap-card h2 a {{ color: inherit; }}
.ap-quote {{ margin: 0 0 8px; padding: 8px 12px; background: #f6f8fa; border-radius: 6px; font-style: italic; color: #333; }}
.ap-card p {{ margin: 0 0 6px; }}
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
  <p class="ap-lead">Log met gewenste aanpassingen aan de syllabus, per bevinding met vindplaats (boek, pagina in de drukversie, paragraaf), voorstel en bron. Deze pagina is afgeschermd.</p>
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
  var data = null, view = [];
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
    var where = (BOOKS[it.boek] || "Boek " + it.boek) + (it.pagina ? ", p. " + it.pagina : "");
    var link = "boek" + it.boek + ".html" + (it.anker ? "#" + encodeURIComponent(it.anker) : "");
    var src = it.bron_url ? '<a href="' + esc(it.bron_url) + '" target="_blank" rel="noopener">' + esc(it.bron || it.bron_url) + "</a>" : esc(it.bron || "geen bron gevonden");
    return '<article class="ap-card ' + esc(it.ernst) + '"><div class="ap-meta"><span class="ap-tag ' + esc(it.ernst) + '">' + esc(it.ernst) +
      '</span><span class="ap-tag">' + esc(it.categorie) + "</span><span>" + esc(where) + "</span><span>zekerheid: " + esc(it.zekerheid) + "</span></div>" +
      '<h2><a href="' + link + '">' + esc(it.sectie || "Zonder paragraaf") + "</a></h2>" +
      (it.citaat ? '<p class="ap-quote">“' + esc(it.citaat) + "”</p>" : "") +
      "<p><b>Probleem:</b> " + esc(it.probleem) + "</p><p><b>Voorstel:</b> " + esc(it.voorstel) + "</p>" +
      '<p class="ap-src"><b>Bron:</b> ' + src + "</p></article>";
  }}
  function apply() {{
    var f = function (id) {{ return document.getElementById(id).value; }};
    var q = f("ap-q").toLowerCase(), order = {{hoog: 0, middel: 1, laag: 2}};
    view = data.items.filter(function (it) {{
      return (!f("ap-boek") || String(it.boek) === f("ap-boek")) && (!f("ap-ernst") || it.ernst === f("ap-ernst")) &&
        (!f("ap-cat") || it.categorie === f("ap-cat")) &&
        (!q || [it.sectie, it.citaat, it.probleem, it.voorstel, it.bron].join(" ").toLowerCase().indexOf(q) >= 0);
    }});
    if (f("ap-sort") === "ernst") view.sort(function (a, b) {{ return order[a.ernst] - order[b.ernst] || a.boek - b.boek || a.pagina - b.pagina; }});
    else view.sort(function (a, b) {{ return a.boek - b.boek || a.pagina - b.pagina; }});
    document.getElementById("ap-count").textContent = view.length + " van " + data.items.length + " bevindingen";
    document.getElementById("ap-list").innerHTML = view.map(card).join("") || "<p>Geen bevindingen met deze filters.</p>";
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
      '<p class="ap-count">Bijgewerkt: ' + esc(data.bijgewerkt) + ". De bevindingen zijn geautomatiseerd opgesteld en moeten door een vakdocent worden beoordeeld voordat de tekst wordt aangepast.</p>" +
      '<div class="ap-filters"><select id="ap-boek" aria-label="Boek"><option value="">Alle boeken</option>' +
      [1, 2, 3, 4].map(function (b) {{ return '<option value="' + b + '">' + esc(BOOKS[b]) + "</option>"; }}).join("") + "</select>" +
      '<select id="ap-ernst" aria-label="Ernst"><option value="">Elke ernst</option><option>hoog</option><option>middel</option><option>laag</option></select>' +
      '<select id="ap-cat" aria-label="Categorie"><option value="">Alle categorieën</option>' + cats.map(function (c) {{ return "<option>" + esc(c) + "</option>"; }}).join("") + "</select>" +
      '<select id="ap-sort" aria-label="Sortering"><option value="plek">Op boek en pagina</option><option value="ernst">Op ernst</option></select>' +
      '<input type="search" id="ap-q" placeholder="Zoek in bevindingen" aria-label="Zoek in bevindingen">' +
      '<button class="ap-btn alt" id="ap-print" type="button">Print</button><button class="ap-btn alt" id="ap-csv" type="button">Download CSV</button></div>' +
      '<p class="ap-count" id="ap-count"></p><div id="ap-list"></div>';
    app.hidden = false;
    ["ap-boek", "ap-ernst", "ap-cat", "ap-sort"].forEach(function (id) {{ document.getElementById(id).addEventListener("change", apply); }});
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
      var cols = ["boek", "pagina", "sectie", "categorie", "ernst", "zekerheid", "citaat", "probleem", "voorstel", "bron", "bron_url"];
      var csv = "\\ufeff" + cols.join(";") + "\\r\\n" + view.map(function (it) {{
        return cols.map(function (c) {{ return '"' + String(it[c] == null ? "" : it[c]).replace(/"/g, '""') + '"'; }}).join(";");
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
    data["items"].sort(key=lambda i: (i["boek"], i["pagina"]))
    open(PAGE, "w", encoding="utf-8").write(page_html(encrypt(data, password)))
    print(f"aanpassingen.html: {len(data['items'])} bevindingen")


if __name__ == "__main__":
    main()
