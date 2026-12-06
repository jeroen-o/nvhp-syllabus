(function () {
  "use strict";

  var el = document.getElementById("mc-banner");
  if (!el) return;

  var ROTATE_MS = 5000;

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function pathPrefix() {
    // werkt zowel voor de root (index.html e.d.) als voor /404.html, dat
    // absolute paden (/masterclasses.html) gebruikt
    return document.body.dataset.root === "1" ? "/" : "";
  }

  fetch(pathPrefix() + "scripts/masterclasses_data.json")
    .then(function (r) { return r.json(); })
    .then(function (payload) {
      var items = payload.items || payload;
      var now = new Date();
      var upcoming = [];

      items.forEach(function (m) {
        (m.instances || []).forEach(function (inst) {
          if (inst.beschikbaar === false) return;
          var d = new Date(inst.start_iso);
          if (isNaN(d) || d < now) return;
          upcoming.push({
            titel: m.titel,
            url: m.url,
            datum: inst.datum,
            tijd: inst.tijd,
            locatie: inst.locatie,
            start: d,
          });
        });
      });

      if (!upcoming.length) {
        el.hidden = true;
        return;
      }

      upcoming.sort(function (a, b) { return a.start - b.start; });

      // per masterclass maar 1x tonen (de eerstvolgende datum), voor variatie
      var seen = {};
      var slides = [];
      upcoming.forEach(function (u) {
        if (seen[u.titel]) return;
        seen[u.titel] = true;
        slides.push(u);
      });
      slides = slides.slice(0, 8);

      el.innerHTML =
        '<div class="mc-banner-inner">' +
        '<span class="mc-banner-label">Binnenkort</span>' +
        '<div class="mc-banner-track">' +
        slides.map(function (s, i) {
          return (
            '<a class="mc-banner-slide' + (i === 0 ? " is-active" : "") + '" href="' + s.url + '" target="_blank" rel="noopener">' +
            '<strong>' + escapeHtml(s.titel) + '</strong>' +
            '<span>' + escapeHtml(s.datum) + ' · ' + escapeHtml(s.locatie) + '</span>' +
            '</a>'
          );
        }).join("") +
        '</div>' +
        '<a class="mc-banner-all" href="' + pathPrefix() + 'masterclasses.html">Alle Masterclasses →</a>' +
        '</div>';

      el.hidden = false;

      if (slides.length > 1) {
        var slideEls = el.querySelectorAll(".mc-banner-slide");
        var idx = 0;
        setInterval(function () {
          slideEls[idx].classList.remove("is-active");
          idx = (idx + 1) % slideEls.length;
          slideEls[idx].classList.add("is-active");
        }, ROTATE_MS);
      }
    })
    .catch(function () {
      el.hidden = true;
    });
})();
