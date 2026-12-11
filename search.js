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
    var href = (a.getAttribute("href") || "").split("/").pop();
    if (href && href === here) a.setAttribute("aria-current", "page");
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
