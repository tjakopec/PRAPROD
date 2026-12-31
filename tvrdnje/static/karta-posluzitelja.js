/* Karta posluzitelja (ADR 0062): Leaflet 1.9.4 lokalni asseti,
   plocice OpenStreetMap. Podaci dolaze iz JSON-a u stranici
   (#karta-podaci); boja i velicina tocke prema broju posluzitelja
   na lokaciji (ADR 0060). Klik na krug pokazuje domene/poddomene
   lokacije, do tri; vise od tri ima poveznicu "Vidi sve" koja
   otvara modalni panel s cijelim popisom i nazivom lokacije u
   zaglavlju (ADR 0066). Bez Leafleta/JS-a ostaje popis lokacija. */
(function () {
  "use strict";
  var el = document.getElementById("karta-leaflet");
  var podaciEl = document.getElementById("karta-podaci");
  if (!el || !podaciEl || typeof L === "undefined") { return; }
  var lokacije;
  try { lokacije = JSON.parse(podaciEl.textContent); }
  catch (err) { return; }
  if (!lokacije.length) { return; }

  var modal = document.getElementById("karta-modal");
  var modalNaziv = document.getElementById("karta-modal-naziv");
  var modalPopis = document.getElementById("karta-modal-popis");
  var modalZatvori = document.getElementById("karta-modal-zatvori");

  function zatvoriModal() {
    if (modal) { modal.hidden = true; }
  }
  function otvoriModal(lok) {
    if (!modal || !modalNaziv || !modalPopis) { return; }
    modalNaziv.textContent = lok.naziv || "";
    modalPopis.textContent = "";
    (lok.domene || []).forEach(function (domena) {
      var li = document.createElement("li");
      li.textContent = domena;
      modalPopis.appendChild(li);
    });
    modal.hidden = false;
    if (modalZatvori) { modalZatvori.focus(); }
  }
  if (modalZatvori) {
    modalZatvori.addEventListener("click", zatvoriModal);
  }
  if (modal) {
    modal.addEventListener("click", function (ev) {
      if (ev.target === modal) { zatvoriModal(); }
    });
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape" && !modal.hidden) { zatvoriModal(); }
    });
  }

  function sadrzajPopupa(lok) {
    var okvir = document.createElement("div");
    okvir.className = "karta-popup";
    var naslov = document.createElement("strong");
    naslov.textContent = lok.opis || lok.naziv || "";
    okvir.appendChild(naslov);
    var domene = lok.domene || [];
    if (domene.length) {
      var popis = document.createElement("ul");
      popis.className = "karta-popup-domene";
      domene.slice(0, 3).forEach(function (domena) {
        var li = document.createElement("li");
        li.textContent = domena;
        popis.appendChild(li);
      });
      okvir.appendChild(popis);
      if (domene.length > 3) {
        var poveznica = document.createElement("a");
        poveznica.href = "#";
        poveznica.className = "karta-vidi-sve";
        poveznica.textContent = lok.vidi_sve || "Vidi sve";
        poveznica.addEventListener("click", function (ev) {
          ev.preventDefault();
          otvoriModal(lok);
        });
        okvir.appendChild(poveznica);
      }
    }
    return okvir;
  }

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
    tocka.bindPopup(sadrzajPopupa(lok));
    granice.push([lok.lat, lok.lon]);
  });

  if (granice.length === 1) {
    karta.setView(granice[0], 8);
  } else {
    karta.fitBounds(granice, { padding: [60, 60] });
  }
})();
