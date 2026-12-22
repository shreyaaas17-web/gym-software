/* IMPULSO x Fitness template: 3D Gen-Z home page. Loaded before app.js. */

function studioHome() {
  const features = [
    { img: "gyms/iron-temple-fitness.jpg", tag: "01 / DISCOVER", h: "25 Distinct Gyms", p: "Every single gym has its own vibe, photography, equipment stack, and custom plans.", href: "#/gyms" },
    { img: "gyms/new-shahupuri-cardio-club.jpg", tag: "02 / HOLIDAY DROPS", h: "Xmas & NY27 Offers", p: "Claim exclusive promo codes up to 30% off or flat ₹900 off right inside checkout.", href: "#/offers" },
    { img: "gyms/kawala-naka-fitness-club.jpg", tag: "03 / LIVE MAP", h: "See What's Nearby", p: "Explore Kolhapur gyms on an interactive map and sort instantly by distance.", href: "#/map" },
    { img: "gyms/nagala-park-fit-studio.jpg", tag: "04 / MEMBERSHIPS", h: "Budget-Smart Plans", p: "Enter your monthly budget and unlock every gym that matches your exact spend.", href: "#/plans" },
    { img: "gyms/mangalwar-peth-fitness-lab.jpg", tag: "05 / AI STUDIO", h: "4 AI Coaches", p: "Training plans, meal ideas, form breakdowns, and gym enquiries in one studio.", href: "#/fitness" },
    { img: "gyms/sambhajinagar-strength-club.jpg", tag: "06 / COMMUNITY", h: "Live Gym Events", p: "Grab limited-capacity passes to workshops, PR nights, and weekend fitness squads.", href: "#/events" },
  ];

  const marqueeItems = [
    ["fas fa-snowflake", "Christmas 2026 Drops Live"],
    ["fas fa-fire", "Up to 30% Off Selected Gyms"],
    ["fas fa-bolt", "New Year 2027 Resolution Passes"],
    ["fas fa-dumbbell", "25 Unique Kolhapur Gyms"],
    ["fas fa-cube", "Interactive 3D Discovery"],
    ["fas fa-magic", "AI Workout & Diet Studio"],
    ["fas fa-map-marked-alt", "Near-Me Live Map"],
    ["fas fa-tags", "50 Exclusive Promo Codes"],
  ];
  const marqueeHtml = marqueeItems.concat(marqueeItems).map(([icon, text]) => `<span><i class="${icon}"></i>${text}</span>`).join("");

  app.innerHTML = `
  <!-- 3D Cyber-Athletic Hero -->
  <section class="fx3d-hero">
    <div class="fx3d-hero-bg-photo" aria-hidden="true"></div>
    <div class="container">
      <div class="fx3d-hero-grid">
        <div>
          <div class="fx3d-kicker"><span class="fx3d-dot"></span> Kolhapur's #1 Fitness Grid &middot; Season 2026&rarr;2027</div>
          <h1>Train <span class="fx-grad-text">Different.</span><br/>Level Up In 3D.</h1>
          <p class="fx3d-hero-sub">25 unique Kolhapur gyms — each with its own photo, gear stack, custom plans, and exclusive <b>Christmas &amp; New Year 2027</b> drops waiting to be unlocked.</p>
          <div class="fx3d-hero-actions">
            <a class="btn-cyber" href="#/offers"><i class="fas fa-gift"></i> Unlock Holiday Offers</a>
            <a class="btn-cyber-ghost" href="#/gyms"><i class="fas fa-dumbbell"></i> Explore 25 Gyms</a>
          </div>
          <div class="fx3d-hero-stats">
            <div class="fx3d-stat-pill tilt-3d"><b id="sGyms">25</b><span>Unique Gyms</span></div>
            <div class="fx3d-stat-pill tilt-3d"><b id="sOffers">50</b><span>Xmas / NY27 Deals</span></div>
            <div class="fx3d-stat-pill tilt-3d"><b id="sPlans">75</b><span>Custom Plans</span></div>
          </div>
        </div>
        <div class="fx3d-stage">
          <canvas id="hero3dCanvas" aria-label="Interactive 3D rotating barbell sculpture"></canvas>
          <div class="fx3d-float-badge b1"><b>UP TO 30% OFF</b><span>🎄 Christmas Drop Active</span></div>
          <div class="fx3d-float-badge b2"><b>NY27 PASSES</b><span>Flat ₹900 Off Select Clubs</span></div>
          <div class="fx3d-float-badge b3"><b>4.5★+ RATED</b><span>Verified Local Gyms</span></div>
        </div>
      </div>
    </div>
  </section>

  <!-- Kinetic Marquee -->
  <div class="fx-marquee" aria-hidden="true">
    <div class="fx-marquee-track">${marqueeHtml}</div>
  </div>

  <!-- Live Christmas & New Year 2027 Offers Showcase -->
  <section class="fx-offers-band">
    <div class="container">
      <div class="fx-sec-head reveal-3d">
        <span class="fx-sec-tag">🎄 Christmas 2026 &amp; 🎆 New Year 2027</span>
        <h2>Fresh Holiday Drops</h2>
        <p>Every gym dropped its own festive promo code. Copy any code for instant confetti, or open the gym to claim it right at checkout.</p>
      </div>
      <div class="offer-grid" id="homeOffers"><div class="loader">Loading live holiday offers…</div></div>
      <div class="text-center mt-5">
        <a href="#/offers" class="btn-cyber"><i class="fas fa-tags"></i> See All 50 Holiday Offers</a>
      </div>
    </div>
  </section>

  <!-- Featured Gyms (Unique Photography + Distinct Features) -->
  <section class="courses py-5" style="padding:84px 0 !important;border-top:1px solid rgba(255,255,255,0.08)">
    <div class="container">
      <div class="fx-sec-head reveal-3d">
        <span class="fx-sec-tag">Curated Spaces</span>
        <h2>Featured Kolhapur Gyms</h2>
        <p>Zero copy-paste gyms. From crimson powerlifting temples to sunrise lakeside studios and neon spin raves.</p>
      </div>
      <div class="grid" id="featuredGyms"><div class="loader">Loading featured gyms…</div></div>
      <div class="text-center mt-5">
        <a href="#/gyms" class="btn-cyber-ghost"><i class="fas fa-compass"></i> Browse All Gyms</a>
      </div>
    </div>
  </section>

  <!-- Fitness Template About Section (Preserved Heritage Design) -->
  <div class="container-fluid about pt-5">
    <div class="container pt-5">
      <div class="row g-5 align-items-center">
        <div class="col-xl-6 reveal-3d">
          <div class="about-content h-100">
            <h4 class="text-primary">About IMPULSO</h4>
            <h1 class="display-4 text-white mb-4">Good gym experiences start before the first workout.</h1>
            <p class="mb-4">Compare real equipment, real vibes, transparent monthly prices, and live festive discounts — then stay locked in with our AI workout &amp; nutrition studio.</p>
            <div class="row g-4 align-items-center">
              <div class="col-sm-6"><a href="#/plans" class="btn btn-primary py-3 px-5"><span>Compare Plans</span></a></div>
              <div class="col-sm-6">
                <div class="d-flex flex-shrink-0 ps-4">
                  <a href="#/signup" class="btn btn-light btn-lg-square position-relative"><i class="fa fa-user-plus fa-2x"></i></a>
                  <div class="d-flex flex-column ms-3">
                    <span>Own a gym?</span>
                    <a href="#/signup"><span class="text-white fw-bold">List it on IMPULSO</span></a>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
        <div class="col-xl-6 reveal-3d">
          <div class="about-img h-100">
            <div class="about-img-inner d-flex h-100">
              <img src="img/about-2.png" class="img-fluid w-100" style="object-fit: cover;" alt="Athlete training at IMPULSO" />
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <!-- 3D Feature Deck -->
  <section class="fx3d-features-band">
    <div class="container">
      <div class="fx-sec-head reveal-3d">
        <span class="fx-sec-tag">Why IMPULSO?</span>
        <h2>Built For The Next Era</h2>
        <p>Every tool a member, owner, or coach needs — styled with bold 3D motion and live data.</p>
      </div>
      <div class="fx3d-feat-grid">
        ${features.map((f) => `
          <a href="${f.href}" class="fx3d-feat-card reveal-3d">
            <div class="fx3d-feat-img"><img src="img/${f.img}" alt="${esc(f.h)}" loading="lazy" /></div>
            <div class="fx3d-feat-body">
              <small>${f.tag}</small>
              <h3>${esc(f.h)}</h3>
              <p>${esc(f.p)}</p>
              <span style="color:#ffd166;font-size:13px;font-weight:700;text-transform:uppercase;letter-spacing:0.6px">Open <i class="fas fa-arrow-right ms-1"></i></span>
            </div>
          </a>`).join("")}
      </div>
    </div>
  </section>

  <!-- CTA Band -->
  <section class="fx3d-cta">
    <div class="container reveal-3d">
      <h2>2027 Is Loading.<br/>Claim Your Spot Today.</h2>
      <p>Join in seconds, lock in a Christmas or New Year 2027 gym offer, and start tracking check-ins &amp; AI routines.</p>
      <div class="d-flex justify-content-center gap-3 flex-wrap">
        <a href="#/signup" class="btn btn-dark py-3 px-5"><span>Join Now</span></a>
        <a href="#/offers" class="btn btn-light py-3 px-5"><span>Claim Holiday Code</span></a>
      </div>
    </div>
  </section>`;

  // Launch interactive 3D hero sculpture
  const heroCanvas = document.getElementById("hero3dCanvas");
  const fx3d = window.IMPULSO3D;
  if (fx3d && typeof fx3d.initHeroCanvas === "function") fx3d.initHeroCanvas(heroCanvas);
  if (fx3d && typeof fx3d.observeReveals === "function") fx3d.observeReveals();
  if (fx3d && typeof fx3d.startCountdown === "function") fx3d.startCountdown();

  // Load live counts + offers + featured gyms
  Promise.all([
    api("/gyms/?limit=25").catch(() => ({ gyms: [], total: 0 })),
    api("/gymflow/offers?limit=100").catch(() => ({ offers: [], total: 0 })),
  ]).then(([gymData, offerData]) => {
    const sGyms = $("#sGyms"), sOffers = $("#sOffers"), sPlans = $("#sPlans");
    if (sGyms && gymData.total) sGyms.textContent = Number(gymData.total).toLocaleString();
    if (sOffers && offerData.total) sOffers.textContent = Number(offerData.total).toLocaleString();
    if (sPlans && gymData.total) sPlans.textContent = Number(gymData.total * 3).toLocaleString();

    const offersByGym = {};
    (offerData.offers || []).forEach((o) => {
      (offersByGym[o.gym_id] ||= []).push(o);
    });
    window.__IMPULSO_OFFERS_BY_GYM = offersByGym;

    // Render 6 diverse featured offers (mix of Christmas & New Year 2027 from 6 different gyms)
    const offersEl = $("#homeOffers");
    if (offersEl) {
      const seen = new Set();
      const picks = [];
      for (const season of ["christmas", "new_year", "christmas", "new_year", "christmas", "new_year"]) {
        const match = (offerData.offers || []).find((o) => o.season === season && !seen.has(o.gym_id));
        if (match) { seen.add(match.gym_id); picks.push(match); }
      }
      const list = picks.length ? picks : (offerData.offers || []).slice(0, 6);
      offersEl.innerHTML = list.length && window.renderOfferCard
        ? list.map((o) => window.renderOfferCard(o)).join("")
        : `<div class="empty">Holiday drops are launching shortly!</div>`;
    }

    // Render 6 visually diverse featured gyms
    const grid = $("#featuredGyms");
    if (grid) {
      const all = gymData.gyms || [];
      const spotlightNames = [
        "Iron Temple Fitness",
        "New Shahupuri Cardio Club",
        "Nagala Park Fit Studio",
        "Rankala Active Zone",
        "Sambhajinagar Strength Club",
        "Kasba Bawda Flex Gym",
      ];
      const byName = new Map(all.map((g) => [g.name, g]));
      let featured = spotlightNames.map((n) => byName.get(n)).filter(Boolean);
      if (featured.length < 6) featured = all.slice(0, 6);

      grid.innerHTML = featured.length
        ? featured.map((g) => gymCard(g)).join("")
        : `<div class="empty">No gyms listed yet.</div>`;
      grid.querySelectorAll("[data-gym]").forEach((c) => (c.onclick = () => gymDetail(c.dataset.gym)));
    }
    if (fx3d && typeof fx3d.observeReveals === "function") fx3d.observeReveals();
  });
}

/* Header search: opens the gyms list filtered by the typed keyword */
document.addEventListener("submit", (e) => {
  if (e.target.id !== "searchForm") return;
  e.preventDefault();
  gymState.q = e.target.q.value.trim();
  gymState.skip = 0;
  bootstrap.Modal.getOrCreateInstance(document.getElementById("searchModal")).hide();
  if (location.hash === "#/gyms") gyms(); else location.hash = "#/gyms";
});
