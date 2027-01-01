/* Cosmograph analize grafa poveznica (ADR 0121): klik čvora
   ističe veze i susjede, panel susjeda, tražilica, filtri
   (.hr/vanjski, najmanja jačina veze), izvoz PNG/CSV/JSON.
   Podaci se dohvaćaju relativnom putanjom (ADR 0120). */
(function () {
  "use strict";
  var cfg = window.PRAPROD_COSMOGRAPH || {};
  var L = cfg.labels || {};
  var $ = function (id) { return document.getElementById(id); };
  var stanje = $("stanje"), panel = $("panel-sadrzaj");
  var cosmograph = null, podaci = null;
  var cvorById = new Map(), izlazne = new Map(), ulazne = new Map();
  var odabran = null, filtrirani = null, prikazano = 50;

  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;",
               '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function broj(n) { return Number(n).toLocaleString(cfg.lang || "hr"); }

  function susjedi(id) {
    var skup = new Set([id]);
    (izlazne.get(id) || []).forEach(function (b) { skup.add(b.cilj); });
    (ulazne.get(id) || []).forEach(function (b) { skup.add(b.izvor); });
    return skup;
  }

  function popisVeza(bridovi, smjer) {
    var sortirani = bridovi.slice().sort(function (a, b) {
      return b.tezina - a.tezina; });
    var html = sortirani.slice(0, prikazano).map(function (b) {
      var drugi = smjer === "izlaz" ? b.cilj : b.izvor;
      var c = cvorById.get(drugi);
      return '<li><button type="button" class="susjed" data-id="' +
        drugi + '"><span class="naziv">' + esc(c.naziv) +
        '</span><span class="tezina">' + broj(b.tezina) +
        "</span></button></li>";
    }).join("");
    if (sortirani.length > prikazano) {
      html += '<li><button type="button" id="jos" class="jos">' +
        esc(L.prikazi_jos) + " (" +
        broj(sortirani.length - prikazano) + ")</button></li>";
    }
    return "<ul class=\"susjedi\">" + html + "</ul>";
  }

  function panelTop() {
    var top = podaci.cvorovi.slice().sort(function (a, b) {
      return b.tezina - a.tezina; }).slice(0, 20);
    panel.innerHTML = "<p class=\"uputa\">" + esc(L.klik_uputa) +
      "</p><h2>" + esc(L.najjaci) + "</h2><ul class=\"susjedi\">" +
      top.map(function (c) {
        return '<li><button type="button" class="susjed" data-id="' +
          c.id + '"><span class="naziv">' + esc(c.naziv) +
          '</span><span class="tezina">' + broj(c.tezina) +
          "</span></button></li>";
      }).join("") + "</ul>";
    veziSusjede();
  }

  function panelCvor(id) {
    var c = cvorById.get(id);
    var izl = izlazne.get(id) || [], ula = ulazne.get(id) || [];
    var zbroj = function (xs) {
      return xs.reduce(function (s, b) { return s + b.tezina; }, 0); };
    panel.innerHTML =
      '<h2 class="cvor-naziv">' + esc(c.naziv) + "</h2>" +
      '<p class="meta">' +
      esc(c.vrsta === "hr" ? L.vrsta_hr : L.vrsta_vanjski) + " · " +
      broj(c.tezina) + " " + esc(L.poveznica_ukupno) + "</p>" +
      "<h3>" + esc(L.izlazne) + " (" + broj(izl.length) + " " +
      esc(L.susjeda) + ", " + broj(zbroj(izl)) + ")</h3>" +
      popisVeza(izl, "izlaz") +
      "<h3>" + esc(L.ulazne) + " (" + broj(ula.length) + " " +
      esc(L.susjeda) + ", " + broj(zbroj(ula)) + ")</h3>" +
      popisVeza(ula, "ulaz");
    veziSusjede();
    var jos = $("jos");
    if (jos) jos.addEventListener("click", function () {
      prikazano += 100; panelCvor(id); });
  }

  function veziSusjede() {
    panel.querySelectorAll(".susjed").forEach(function (g) {
      g.addEventListener("click", function () {
        odaberi(Number(g.dataset.id), true); });
    });
  }

  function odaberi(id, zumiraj) {
    odabran = id; prikazano = 50;
    if (cosmograph) {
      try { cosmograph.selectPoint(id); } catch (e) { /* stariji API */ }
      if (zumiraj) {
        try { cosmograph.zoomToPoint(id); } catch (e) { /* bez zuma */ }
      }
    }
    panelCvor(id);
    azurirajStanje();
  }

  function ponistiOdabir() {
    odabran = null;
    if (cosmograph) {
      try { cosmograph.resetSelection(); } catch (e) { /* ignoriraj */ }
    }
    if (filtrirani) primijeniFiltar(false); else panelTop();
    azurirajStanje();
  }

  function azurirajStanje() {
    if (!podaci) return;
    var tekst = broj(podaci.cvorovi.length) + " / " +
      broj(podaci.bridovi.length);
    if (filtrirani) {
      tekst += " · " + L.filtar_aktivan.replace(
        "{n}", broj(filtrirani.size));
    }
    if (odabran !== null) {
      tekst += " · " + cvorById.get(odabran).naziv;
    }
    stanje.textContent = tekst;
  }

  function primijeniFiltar(azuriraj) {
    var samoHr = $("filtar-hr").checked;
    var vanjski = $("filtar-vanjski").checked;
    var min = Math.max(1, Number($("filtar-jacina").value) || 1);
    if (samoHr && vanjski && min <= 1) {
      filtrirani = null;
      if (cosmograph && odabran === null) {
        try { cosmograph.resetSelection(); } catch (e) { /* ok */ }
      }
    } else {
      filtrirani = new Set();
      podaci.cvorovi.forEach(function (c) {
        if (c.vrsta === "hr" && !samoHr) return;
        if (c.vrsta !== "hr" && !vanjski) return;
        if (min > 1) {
          var jake = (izlazne.get(c.id) || []).concat(
            ulazne.get(c.id) || []).some(function (b) {
              return b.tezina >= min; });
          if (!jake) return;
        }
        filtrirani.add(c.id);
      });
      if (cosmograph && odabran === null) {
        try {
          cosmograph.selectPoints(Array.from(filtrirani));
        } catch (e) { /* ok */ }
      }
    }
    if (azuriraj !== false) azurirajStanje();
  }

  function trazi(tekst) {
    var q = tekst.trim().toLowerCase();
    var kutija = $("rezultati");
    if (!q || !podaci) { kutija.innerHTML = ""; return []; }
    var pogoci = podaci.cvorovi.filter(function (c) {
      return c.naziv.toLowerCase().indexOf(q) !== -1;
    }).sort(function (a, b) { return b.tezina - a.tezina; });
    kutija.innerHTML = pogoci.length
      ? pogoci.slice(0, 12).map(function (c) {
          return '<button type="button" class="rezultat" data-id="' +
            c.id + '">' + esc(c.naziv) + "</button>";
        }).join("")
      : '<p class="meta">' + esc(L.nema_rezultata) + "</p>";
    kutija.querySelectorAll(".rezultat").forEach(function (g) {
      g.addEventListener("click", function () {
        kutija.innerHTML = "";
        odaberi(Number(g.dataset.id), true);
      });
    });
    return pogoci;
  }

  function opsegIzvoza() {
    var skup = null;
    if (odabran !== null) skup = susjedi(odabran);
    else if (filtrirani) skup = filtrirani;
    var bridovi = podaci.bridovi.filter(function (b) {
      return !skup || (skup.has(b.izvor) && skup.has(b.cilj)); });
    var cvorovi = podaci.cvorovi.filter(function (c) {
      return !skup || skup.has(c.id); });
    return { cvorovi: cvorovi, bridovi: bridovi };
  }

  function preuzmi(naziv, sadrzaj, tip) {
    var a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([sadrzaj], { type: tip }));
    a.download = naziv;
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 5000);
  }

  function csvPolje(s) {
    return '"' + String(s).replace(/"/g, '""') + '"';
  }

  function izvozCsv() {
    var o = opsegIzvoza();
    var redovi = ["izvor;cilj;jacina"];
    o.bridovi.forEach(function (b) {
      redovi.push(csvPolje(cvorById.get(b.izvor).naziv) + ";" +
        csvPolje(cvorById.get(b.cilj).naziv) + ";" + b.tezina);
    });
    preuzmi("praprod-graf-" + cfg.vrsta + ".csv",
            "﻿" + redovi.join("\n"), "text/csv;charset=utf-8");
  }

  function izvozJson() {
    var o = opsegIzvoza();
    preuzmi("praprod-graf-" + cfg.vrsta + ".json", JSON.stringify({
      pobiranje: podaci.pobiranje, vrsta: cfg.vrsta,
      cvorovi: o.cvorovi, bridovi: o.bridovi }, null, 1),
      "application/json");
  }

  function izvozPng() {
    var gotovo = function (url) {
      var a = document.createElement("a");
      a.href = url;
      a.download = "praprod-graf-" + cfg.vrsta + ".png";
      a.click();
    };
    if (cosmograph && cosmograph.captureScreenshot) {
      Promise.resolve(cosmograph.captureScreenshot()).then(
        function (r) {
          if (typeof r === "string") gotovo(r);
          else if (r && r.toDataURL) gotovo(r.toDataURL("image/png"));
        }).catch(function () { /* platno u nastavku */ });
      return;
    }
    var platno = document.querySelector("#graf canvas");
    if (platno) gotovo(platno.toDataURL("image/png"));
  }

  function veziKontrole() {
    var unos = $("trazilica");
    unos.addEventListener("input", function () { trazi(unos.value); });
    unos.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter") {
        var pogoci = trazi(unos.value);
        if (pogoci.length) {
          $("rezultati").innerHTML = "";
          odaberi(pogoci[0].id, true);
        }
      }
    });
    $("gumb-filtar").addEventListener("click", function () {
      primijeniFiltar(true); });
    $("gumb-ponisti").addEventListener("click", function () {
      $("filtar-hr").checked = true;
      $("filtar-vanjski").checked = true;
      $("filtar-jacina").value = 1;
      unos.value = ""; $("rezultati").innerHTML = "";
      filtrirani = null; ponistiOdabir();
    });
    $("gumb-cijeli").addEventListener("click", function () {
      ponistiOdabir();
      if (cosmograph) {
        try { cosmograph.fitView(); } catch (e) { /* ok */ }
      }
    });
    $("oznake").addEventListener("change", function (ev) {
      if (cosmograph) {
        try {
          cosmograph.setConfig({ showLabels: ev.target.checked,
                                 showDynamicLabels: ev.target.checked });
        } catch (e) { /* ok */ }
      }
    });
    $("izvoz-png").addEventListener("click", izvozPng);
    $("izvoz-csv").addEventListener("click", izvozCsv);
    $("izvoz-json").addEventListener("click", izvozJson);
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape") ponistiOdabir();
      if (ev.key === "/" &&
          document.activeElement.tagName !== "INPUT") {
        ev.preventDefault(); unos.focus();
      }
    });
  }

  fetch("cosmograph.json?vrsta=" + cfg.vrsta)
    .then(function (r) {
      var tip = r.headers.get("content-type") || "";
      if (!r.ok || tip.indexOf("application/json") === -1) {
        throw new Error(L.greska);
      }
      return r.json();
    })
    .then(async function (d) {
      podaci = d;
      d.cvorovi.forEach(function (c) {
        cvorById.set(c.id, c);
        izlazne.set(c.id, []); ulazne.set(c.id, []);
      });
      d.bridovi.forEach(function (b) {
        if (izlazne.has(b.izvor)) izlazne.get(b.izvor).push(b);
        if (ulazne.has(b.cilj)) ulazne.get(b.cilj).push(b);
      });
      var config = {
        points: { pointIdBy: "id", pointLabelBy: "naziv",
          pointColorBy: "vrsta",
          pointColorByMap: { hr: "#cc2229", vanjski: "#666666" },
          pointSizeBy: "tezina" },
        links: { linkSourceBy: "izvor", linkTargetsBy: ["cilj"],
          linkWidthBy: "tezina" },
      };
      var result = await prepareCosmographData(
        config, d.cvorovi, d.bridovi);
      if (!result) throw new Error(L.greska);
      cosmograph = new Cosmograph($("graf"), {
        points: result.points, links: result.links,
        ...result.cosmographConfig,
        showLabels: true, showDynamicLabels: true,
        showHoveredPointLabel: true,
        selectPointOnClick: true, selectPointOnLabelClick: true,
        selectLinkOnClick: true,
        focusPointOnClick: true, focusPointOnLabelClick: true,
        resetSelectionOnEmptyCanvasClick: true,
        pointGreyoutOpacity: 0.08, linkGreyoutOpacity: 0.03,
        onPointClick: function (indeks) { odaberi(indeks, false); },
        onLabelClick: function (indeks) { odaberi(indeks, false); },
        onLinkClick: function (indeks) {
          var b = d.bridovi[indeks];
          if (!b) return;
          panel.innerHTML = "<h2>" + esc(L.veza) + "</h2>" +
            '<p class="cvor-naziv">' +
            esc(cvorById.get(b.izvor).naziv) + " → " +
            esc(cvorById.get(b.cilj).naziv) + "</p>" +
            '<p class="meta">' + esc(L.jacina) + ": " +
            broj(b.tezina) + "</p>";
          veziSusjede();
        },
        onBackgroundClick: function () { ponistiOdabir(); },
      });
      veziKontrole();
      panelTop();
      azurirajStanje();
    })
    .catch(function (err) { stanje.textContent = String(err); });
})();
