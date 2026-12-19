(function () {
  "use strict";

  var input = document.getElementById("site-search");
  var resultsEl = document.getElementById("search-results");
  var form = document.getElementById("site-search-form");
  if (!input || !resultsEl) return;

  var ROOT = document.body && document.body.dataset.root === "1" ? "/" : "";
  var BOOK_FILE = { 1: "boek1.html", 2: "boek2.html", 3: "boek3.html", 4: "boek4.html" };
  var index = null;
  var indexPromise = null;
  var activeIndex = -1;
  var currentItems = [];
  var debounceTimer = null;

  function normalize(s) {
    return (s || "")
      .toLowerCase()
      .normalize("NFD")
      .replace(/[̀-ͯ]/g, ""); // strip diacritics (é -> e, etc.)
  }

  function loadIndex() {
    if (indexPromise) return indexPromise;
    var books = fetch(ROOT + "search-index.json").then(function (r) { return r.json(); }).catch(function () { return []; });
    var mc = fetch(ROOT + "scripts/masterclasses_data.json").then(function (r) { return r.json(); }).catch(function () { return []; });
    var wl = fetch(ROOT + "woordenlijst.json").then(function (r) { return r.json(); }).catch(function () { return []; });
    indexPromise = Promise.all([books, mc, wl]).then(function (results) {
      var bookEntries = results[0] || [];
      var mcPayload = results[1] || [];
      var mcEntries = (mcPayload.items || mcPayload).map(function (m) {
        return {
          b: "mc",
          bt: m.type === "opleiding" ? "Opleiding" : "Masterclass",
          url: m.url,
          t: m.titel,
          x: (m.omschrijving || "") + (m.prijs ? " (" + m.prijs + (m.punten ? ", PE " + m.punten : "") + ")" : ""),
        };
      });
      var wlEntries = (results[2] || []).map(function (w) {
        return { b: "wl", bt: "Woordenlijst", url: "woordenlijst/" + w.s + ".html", t: w.t, x: w.d };
      });
      index = wlEntries.concat(bookEntries, mcEntries).map(function (e) {
        return {
          raw: e,
          nt: normalize(e.t),
          nx: normalize(e.x),
        };
      });
      return index;
    }).catch(function () {
      index = [];
      return index;
    });
    return indexPromise;
  }

  function score(entry, q, qWords) {
    var s = 0;
    if (entry.nt.indexOf(q) === 0) s += 100;
    else if (entry.nt.indexOf(q) !== -1) s += 60;
    qWords.forEach(function (w) {
      if (w.length < 2) return;
      if (entry.nt.indexOf(w) !== -1) s += 12;
      if (entry.nx.indexOf(w) !== -1) s += 3;
    });
    if (entry.nx.indexOf(q) !== -1) s += 20;
    if (entry.raw.b === "wl" && entry.nt === q) s += 60;
    // shorter / higher-level titles (hoofdstukken/delen) rank slightly higher on ties
    if (entry.raw.lv === "deel") s += 2;
    if (entry.raw.lv === "chap") s += 1;
    return s;
  }

  function snippetAround(text, q) {
    if (!text) return "";
    var nt = normalize(text);
    var i = nt.indexOf(q);
    if (i === -1) return text.slice(0, 140) + (text.length > 140 ? "…" : "");
    var start = Math.max(0, i - 50);
    var end = Math.min(text.length, i + q.length + 90);
    var snippet = (start > 0 ? "…" : "") + text.slice(start, end) + (end < text.length ? "…" : "");
    return snippet;
  }

  function highlight(snippet, q) {
    if (!q) return escapeHtml(snippet);
    var nSnippet = normalize(snippet);
    var out = "";
    var pos = 0;
    var i;
    while ((i = nSnippet.indexOf(q, pos)) !== -1) {
      out += escapeHtml(snippet.slice(pos, i));
      out += "<mark>" + escapeHtml(snippet.slice(i, i + q.length)) + "</mark>";
      pos = i + q.length;
    }
    out += escapeHtml(snippet.slice(pos));
    return out;
  }

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function render(items, q) {
    currentItems = items;
    activeIndex = -1;
    if (!q) {
      resultsEl.hidden = true;
      resultsEl.innerHTML = "";
      return;
    }
    if (!items.length) {
      resultsEl.innerHTML = '<p class="sr-empty">Niets gevonden voor “' + escapeHtml(q) + '”.</p>';
      resultsEl.hidden = false;
      return;
    }
    var html = items.map(function (it, i) {
      var e = it.raw;
      var snippet = snippetAround(e.x, normalize(q));
      var isMc = e.b === "mc";
      var isWl = e.b === "wl";
      var href = isMc ? e.url : (isWl ? ROOT + e.url : ROOT + BOOK_FILE[e.b] + "#" + e.a);
      var extraAttrs = isMc ? ' target="_blank" rel="noopener"' : "";
      var bookLabel = (isMc || isWl) ? escapeHtml(e.bt) : "Boek " + e.b + " — " + escapeHtml(e.bt);
      return (
        '<a class="sr-item' + (isMc ? " sr-item-mc" : "") + (isWl ? " sr-item-wl" : "") + '" data-idx="' + i + '" href="' + href + '"' + extraAttrs + '>' +
        '<div class="sr-book">' + bookLabel + "</div>" +
        '<div class="sr-title">' + highlight(e.t, normalize(q)) + "</div>" +
        (snippet ? '<div class="sr-snippet">' + highlight(snippet, normalize(q)) + "</div>" : "") +
        "</a>"
      );
    }).join("");
    resultsEl.innerHTML = html;
    resultsEl.hidden = false;
  }

  function search(q) {
    var nq = normalize(q.trim());
    if (!nq) { render([], ""); return Promise.resolve(); }
    return loadIndex().then(function (idx) {
      var qWords = nq.split(/\s+/);
      var scored = idx
        .map(function (entry) { return { raw: entry.raw, s: score(entry, nq, qWords) }; })
        .filter(function (r) { return r.s > 0; })
        .sort(function (a, b) { return b.s - a.s; })
        .slice(0, 20);
      render(scored, q.trim());
    });
  }

  input.addEventListener("input", function () {
    clearTimeout(debounceTimer);
    var q = input.value;
    debounceTimer = setTimeout(function () { search(q); }, 150);
  });
  input.addEventListener("focus", function () { loadIndex(); });

  input.addEventListener("keydown", function (e) {
    var items = resultsEl.querySelectorAll(".sr-item");
    if (e.key === "Escape") {
      render([], "");
      input.blur();
    } else if (e.key === "ArrowDown" && items.length) {
      e.preventDefault();
      activeIndex = Math.min(activeIndex + 1, items.length - 1);
      updateActive(items);
    } else if (e.key === "ArrowUp" && items.length) {
      e.preventDefault();
      activeIndex = Math.max(activeIndex - 1, 0);
      updateActive(items);
    } else if (e.key === "Enter" && items.length) {
      e.preventDefault();
      var target = activeIndex >= 0 ? items[activeIndex] : items[0];
      navigateTo(target);
    }
  });

  function navigateTo(el) {
    var href = el.getAttribute("href");
    if (el.classList.contains("sr-item-mc")) {
      window.open(href, "_blank", "noopener");
    } else {
      window.location.href = href;
    }
  }

  if (form) {
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      clearTimeout(debounceTimer);
      search(input.value).then(function () {
        var items = resultsEl.querySelectorAll(".sr-item");
        if (items.length) {
          var target = activeIndex >= 0 ? items[activeIndex] : items[0];
          navigateTo(target);
        } else {
          input.focus();
        }
      });
    });
  }

  function updateActive(items) {
    items.forEach(function (el, i) { el.classList.toggle("is-active", i === activeIndex); });
    if (activeIndex >= 0) items[activeIndex].scrollIntoView({ block: "nearest" });
  }

  document.addEventListener("click", function (e) {
    if (!e.target.closest(".header-search")) {
      resultsEl.hidden = true;
    }
  });

  // Ondersteunt ?q=... in de URL (bijv. vanuit de SearchAction in de
  // structured data, of een gedeelde link) door de zoekbalk meteen te vullen
  // en te doorzoeken.
  try {
    var qParam = new URLSearchParams(window.location.search).get("q");
    if (qParam) {
      input.value = qParam;
      search(qParam);
      input.focus();
    }
  } catch (e) { /* URLSearchParams niet beschikbaar: geen probleem, gewoon negeren */ }
})();

/* ---------- mobiele navigatie: menuknop + huidige pagina markeren ---------- */
(function () {
  var nav = document.getElementById("site-nav");
  if (!nav) return;
  var here = location.pathname.split("/").pop() || "index.html";
  Array.prototype.forEach.call(nav.querySelectorAll("a"), function (a) {
    if (a.host !== location.host) return;
    var href = a.pathname.split("/").pop() || "index.html";
    if (href === here) a.setAttribute("aria-current", "page");
  });
  var btn = document.querySelector(".nav-toggle");
  if (!btn) return;
  var label = btn.querySelector(".nav-toggle-label");
  function setOpen(open) {
    nav.classList.toggle("is-open", open);
    btn.setAttribute("aria-expanded", open ? "true" : "false");
    if (label) label.textContent = open ? "Sluiten" : "Menu";
  }
  btn.addEventListener("click", function () { setOpen(!nav.classList.contains("is-open")); });
  nav.addEventListener("click", function (e) { if (e.target.closest("a")) setOpen(false); });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && nav.classList.contains("is-open")) { setOpen(false); btn.focus(); }
  });
})();

/* ---------- deelknoppen (LinkedIn, Facebook, WhatsApp, e-mail) boven de footer ---------- */
(function () {
  var robots = document.querySelector('meta[name="robots"]');
  if (robots && /noindex/.test(robots.content)) return; // niet op de 404-pagina
  var anchor = document.querySelector(".slogan-banner") || document.querySelector(".site-footer-rich");
  if (!anchor || document.querySelector(".share-bar")) return;
  var canonical = document.querySelector('link[rel="canonical"]');
  var url = encodeURIComponent(canonical ? canonical.href : location.href.split("#")[0]);
  var rawTitle = document.title;
  var title = encodeURIComponent(rawTitle);
  var icons = {
    linkedin: '<path d="M4.98 3.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5zM3 9.75h4V21H3V9.75zm6.5 0h3.8v1.6h.06c.53-1 1.83-1.9 3.76-1.9 4.02 0 4.88 2.5 4.88 5.9V21h-4v-5.1c0-1.3-.03-2.9-1.8-2.9s-2.1 1.4-2.1 2.8V21h-4V9.75z"/>',
    facebook: '<path d="M13.5 21v-7.5h2.6l.4-3h-3V8.6c0-.9.3-1.5 1.6-1.5h1.5V4.4c-.3 0-1.2-.1-2.3-.1-2.3 0-3.8 1.4-3.8 3.9v2.3H8v3h2.5V21h3z"/>',
    whatsapp: '<path d="M12 3a9 9 0 0 0-7.7 13.6L3 21l4.5-1.2A9 9 0 1 0 12 3zm0 1.7a7.3 7.3 0 1 1-3.8 13.5l-.3-.2-2.5.7.7-2.4-.2-.3A7.3 7.3 0 0 1 12 4.700zm-3 3.500c-.2 0-.5.1-.7.300-.3.300-.9.900-.9 2.100s.9 2.500 1 2.600c.1.200 1.800 2.800 4.400 3.800 2.200.900 2.600.700 3.100.700.500-.100 1.500-.600 1.700-1.200.200-.600.200-1.100.100-1.200l-.4-.300-1.600-.800c-.200-.100-.400-.100-.600.100l-.7.900c-.100.200-.300.200-.500.100-.700-.300-1.500-.800-2.200-1.600-.500-.500-.900-1.200-1-1.400-.100-.200 0-.400.100-.500l.4-.500.2-.400v-.400l-.7-1.800c-.200-.400-.400-.500-.700-.500z"/>',
    mail: '<path d="M3 5.500h18a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1v-11a1 1 0 0 1 1-1zm1.200 2 7.800 5.600 7.800-5.600H4.200zM20 9.100l-8 5.700-8-5.700v7.400h16V9.100z"/>'
  };
  var items = [
    ["linkedin", "LinkedIn", "https://www.linkedin.com/sharing/share-offsite/?url=" + url],
    ["facebook", "Facebook", "https://www.facebook.com/sharer/sharer.php?u=" + url],
    ["whatsapp", "WhatsApp", "https://wa.me/?text=" + title + "%20" + url],
    ["mail", "E-mail", "mailto:?subject=" + title + "&body=" + title + "%0A%0A" + url]
  ];
  var bar = document.createElement("aside");
  bar.className = "share-bar no-print";
  bar.setAttribute("aria-label", "Deel deze pagina");
  bar.innerHTML = '<span class="share-label">Deel deze pagina</span>' + items.map(function (it) {
    var ext = it[0] === "mail" ? "" : ' target="_blank" rel="noopener"';
    return '<a class="share-btn share-' + it[0] + '" href="' + it[2] + '"' + ext + ' aria-label="Deel via ' + it[1] + '">' +
      '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="currentColor">' + icons[it[0]] + "</svg>" +
      "<span>" + it[1] + "</span></a>";
  }).join("");
  anchor.parentNode.insertBefore(bar, anchor);
})();

/* ---------- ?vind=... : spring naar een citaat in het boek en markeer het (link vanuit Aanpassingen) ---------- */
(function () {
  var q;
  try { q = new URLSearchParams(window.location.search).get("vind"); } catch (e) { return; }
  var main = document.querySelector("main.content");
  if (!q || !main) return;
  function norm(t) { return (t || "").replace(/­/g, "").replace(/[‘’“”"'•]/g, "").replace(/\s+/g, " ").trim().toLowerCase(); }
  function txt(el) {
    if (el.tagName !== "TR") return norm(el.textContent);
    return norm(Array.prototype.map.call(el.children, function (c) { return c.textContent; }).join(" "));
  }
  var full = norm(q).replace(/[;,.:]+$/, "");
  var els = main.querySelectorAll("p, li, tr, h2, h3, h4, figcaption, summary");
  function find(k) {
    for (var i = 0; i < els.length; i++) {
      if (txt(els[i]).indexOf(k) >= 0) {
        // kleinste element dat de tekst bevat (bijv. een lijstpunt binnen een alinea)
        var inner = els[i].querySelectorAll("li, tr");
        for (var j = 0; j < inner.length; j++) if (txt(inner[j]).indexOf(k) >= 0) return inner[j];
        return els[i];
      }
    }
    return null;
  }
  var el = find(full.slice(0, 90)) || find(full.slice(0, 45)) || find(full.slice(0, 25));
  if (!el) return;
  var d = el.closest("details");
  if (d) d.open = true;
  el.classList.add("vind-hit");
  // Afbeeldingen en tabellen die later laden verschuiven de tekst: blijf het citaat in beeld houden
  // tot de lezer zelf scrolt, en maximaal 6 seconden.
  var stop = false, t0 = Date.now();
  ["wheel", "touchstart", "keydown", "mousedown"].forEach(function (ev) {
    window.addEventListener(ev, function () { stop = true; }, { once: true, passive: true });
  });
  function go() { if (!stop && Date.now() - t0 < 6000) el.scrollIntoView({ block: "center" }); }
  go();
  if (window.ResizeObserver) {
    var ro = new ResizeObserver(go);
    ro.observe(main);
    setTimeout(function () { ro.disconnect(); }, 6000);
  }
  window.addEventListener("load", function () { setTimeout(go, 50); });
  [400, 1000, 2000, 3500].forEach(function (ms) { setTimeout(go, ms); });
})();
