/* Karta posluzitelja (ADR 0062): Leaflet 1.9.4 lokalni asseti,
   plocice OpenStreetMap. Podaci dolaze iz JSON-a u stranici
   (#karta-podaci); boja i velicina tocke prema broju posluzitelja
   na lokaciji (ADR 0060). Bez Leafleta/JS-a ostaje popis lokacija. */
(function () {
  "use strict";
  var el = document.getElementById("karta-leaflet");
  var podaciEl = document.getElementById("karta-podaci");
  if (!el || !podaciEl || typeof L === "undefined") { return; }
  var lokacije;
  try { lokacije = JSON.parse(podaciEl.textContent); }
  catch (err) { return; }
  if (!lokacije.length) { return; }

  var karta = L.map(el, { scrollWheelZoom: true });
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
  }).addTo(karta);

  var granice = [];
  lokacije.forEach(function (lok) {
    var tocka = L.circleMarker([lok.lat, lok.lon], {
      radius: lok.polumjer,
      color: "#ffffff",
      weight: 3,
      fillColor: lok.boja,
      fillOpacity: 0.88
    }).addTo(karta);
    if (lok.oznaka) {
      tocka.bindTooltip(lok.oznaka, {
        permanent: true, direction: "right", offset: [lok.polumjer, 0],
        className: "karta-oznaka-leaflet"
      });
    }
    tocka.bindPopup(lok.opis);
    granice.push([lok.lat, lok.lon]);
  });

  if (granice.length === 1) {
    karta.setView(granice[0], 8);
  } else {
    karta.fitBounds(granice, { padding: [60, 60] });
  }
})();
