/* Map view with "gyms near me". Leaflet + OpenStreetMap, no API key. */
const KOLHAPUR = [16.705, 74.2433];
let gymMap = null;

const distanceKm = (a, b) => {
  const rad = Math.PI / 180;
  const h = Math.sin((b[0] - a[0]) * rad / 2) ** 2 +
    Math.cos(a[0] * rad) * Math.cos(b[0] * rad) * Math.sin((b[1] - a[1]) * rad / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(h));
};

const hasCoords = (g) => g.latitude != null && g.longitude != null;

function locate() {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) return reject(new Error("This browser cannot share a location."));
    navigator.geolocation.getCurrentPosition(
      (p) => resolve([p.coords.latitude, p.coords.longitude]),
      (e) => reject(new Error(e.code === 1
        ? "Location is blocked. Allow it in your browser's site settings, then try again."
        : "Could not find your location. Try again.")),
      { enableHighAccuracy: true, timeout: 10000 }
    );
  });
}

async function mapPage() {
  app.innerHTML = `
  <section class="section">
    <h2>Gyms near you</h2><p class="sub">Browse Kolhapur on the map, or share your location to sort by distance.</p>
    <div class="map-bar">
      <button class="btn" id="nearBtn">Near me</button>
      <select id="radius" aria-label="Search radius">
        <option value="2">Within 2 km</option><option value="5" selected>Within 5 km</option>
        <option value="10">Within 10 km</option><option value="25">Within 25 km</option>
      </select>
      <button class="btn ghost" id="allBtn">Show all</button>
      <span id="mapStatus" role="status"></span>
    </div>
    <div class="map-layout">
      <div id="map"></div>
      <div id="mapList"></div>
    </div>
  </section>`;

  const list = $("#mapList"), status = $("#mapStatus");
  let me = null, layer = null, request = 0;

  if (gymMap) { gymMap.remove(); gymMap = null; }
  if (window.L) {
    gymMap = L.map("map").setView(KOLHAPUR, 13);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(gymMap);
    layer = L.layerGroup().addTo(gymMap);
  } else {
    $("#map").innerHTML = `<div class="empty">The map could not load. Check your internet connection.</div>`;
  }

  async function show() {
    const mine = ++request; // ignore replies that arrive after a newer request
    list.innerHTML = skeletons(3);
    status.textContent = "";
    const radius = $("#radius").value;
    try {
      const p = new URLSearchParams({ limit: 100 });
      if (me) { p.set("lat", me[0]); p.set("lng", me[1]); p.set("radius_km", radius); }
      const d = await api("/gyms/?" + p);
      if (mine !== request || !list.isConnected) return;

      const found = d.gyms.map((g) => ({ ...g, km: me && hasCoords(g) ? distanceKm(me, [g.latitude, g.longitude]) : null }));
      if (me) found.sort((a, b) => a.km - b.km);
      status.textContent = me ? `${found.length} gyms within ${radius} km` : `${found.length} gyms`;

      list.innerHTML = found.length ? found.map((g) => {
        const photo = window.gymPhotos ? window.gymPhotos(g, 1)[0] : "img/feature-1.jpg";
        const bestOffer = (window.__IMPULSO_OFFERS_BY_GYM || {})[g.gym_id]?.[0];
        return `
        <article class="card map-item" style="display:flex;gap:14px;align-items:center">
          <img src="${photo}" alt="${esc(g.name)}" style="width:92px;height:92px;object-fit:cover;flex:0 0 92px;border:1px solid rgba(0,240,255,0.3)" loading="lazy">
          <div style="min-width:0;flex:1">
            <h3 style="margin-bottom:4px;font-size:22px">${esc(g.name)}</h3>
            <p style="margin-bottom:6px;font-size:13px">${esc(g.address)}</p>
            <div class="meta" style="margin:6px 0 10px">
              ${g.km != null ? `<span class="chip hot">${g.km.toFixed(1)} km away</span>` : ""}
              <span class="chip rating">★ ${Number(g.average_rating || 0).toFixed(1)} (${esc(g.total_ratings)})</span>
              ${bestOffer ? `<span class="chip ok">${bestOffer.season === "christmas" ? "🎄" : "🎆"} ${esc(bestOffer.badge)}</span>` : ""}
            </div>
            <button class="btn small" data-view="${esc(g.gym_id)}">View gym</button>
            ${hasCoords(g) ? `<a class="btn ghost small" target="_blank" rel="noopener" href="https://www.google.com/maps/dir/?api=1&destination=${Number(g.latitude)},${Number(g.longitude)}">Directions</a>` : ""}
          </div>
        </article>`;
      }).join("")
        : `<div class="empty">No gyms within ${radius} km. Pick a larger radius or choose "Show all".</div>`;
      list.querySelectorAll("[data-view]").forEach((b) => (b.onclick = () => gymDetail(b.dataset.view)));

      if (!gymMap) return;
      layer.clearLayers();
      const points = [];
      found.filter(hasCoords).forEach((g) => {
        const popup = document.createElement("button");
        popup.className = "btn small";
        popup.textContent = g.name;
        popup.onclick = () => gymDetail(g.gym_id);
        L.marker([g.latitude, g.longitude], { title: g.name }).bindPopup(popup).addTo(layer);
        points.push([g.latitude, g.longitude]);
      });
      if (me) {
        L.circleMarker(me, { radius: 9, color: "#fff", weight: 3, fillColor: "#1a73e8", fillOpacity: 1 }).bindPopup("You are here").addTo(layer);
        points.push(me);
      }
      if (points.length) gymMap.fitBounds(points, { padding: [40, 40], maxZoom: 15 });
    } catch (e) {
      if (mine !== request || !list.isConnected) return;
      list.innerHTML = `<div class="empty">${esc(e.message)}<br><button class="btn small" id="mapRetry">Try again</button></div>`;
      $("#mapRetry").onclick = show;
    }
  }

  $("#nearBtn").onclick = async (e) => {
    const btn = e.target;
    btn.disabled = true;
    status.textContent = "Finding your location…";
    try { me = await locate(); if (list.isConnected) await show(); }
    catch (err) { status.textContent = err.message; }
    btn.disabled = false;
  };
  $("#radius").onchange = () => me && show();
  $("#allBtn").onclick = () => { me = null; show(); };
  show();
}

routes["/map"] = mapPage;
router();
