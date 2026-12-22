function studioHome() {
  app.innerHTML = `
    <section class="imp-hero" aria-labelledby="homeTitle">
      <div class="imp-hero-media" id="impHeroStage" data-model="assets3d/hero-barbell.glb">
        <img src="assets3d/hero-barbell.jpg"
          alt="Barbell and lifting platform in a strength gym"
          class="imp-hero-poster" fetchpriority="high">
      </div>
      <div class="imp-hero-scrim" aria-hidden="true"></div>
      <div class="imp-hero-content">
        <p class="imp-hero-eyebrow">IMPULSO · Kolhapur</p>
        <h1 id="homeTitle">Find your place to train.</h1>
        <p class="imp-hero-sub">Compare local gyms, membership plans and training tools with clear information before you choose.</p>
        <div class="imp-hero-actions">
          <a class="btn" href="#/gyms">Find a gym</a>
          <a class="btn ghost" href="#/plans">Compare plans</a>
        </div>
        <p class="imp-hero-quote" data-daily-quote></p>
      </div>
    </section>

    <section class="section imp-home-section" aria-labelledby="offersTitle">
      <div class="container">
        <header class="imp-section-head">
          <p class="imp-hero-eyebrow">Current offers</p>
          <h2 id="offersTitle">Offers from local gyms</h2>
          <p class="sub">Review available terms and prices before checkout.</p>
        </header>
        <div class="offer-grid" id="homeOffers"><div class="loader">Loading offers…</div></div>
        <p class="text-center mt-4"><a class="btn ghost" href="#/offers">View all offers</a></p>
      </div>
    </section>

    <section class="section imp-home-section" aria-labelledby="gymsTitle">
      <div class="container">
        <header class="imp-section-head">
          <p class="imp-hero-eyebrow">Explore</p>
          <h2 id="gymsTitle">Gyms near you</h2>
          <p class="sub">Browse real gym profiles, facilities and membership options.</p>
        </header>
        <div class="grid" id="featuredGyms"><div class="loader">Loading gyms…</div></div>
        <p class="text-center mt-4"><a class="btn ghost" href="#/gyms">Browse gyms</a></p>
      </div>
    </section>

    <section class="section imp-home-section" aria-labelledby="toolsTitle">
      <div class="container">
        <header class="imp-section-head">
          <p class="imp-hero-eyebrow">IMPULSO</p>
          <h2 id="toolsTitle">Tools for your training routine</h2>
        </header>
        <div class="imp-home-links">
          <a class="card" href="#/map"><h3>Gym map</h3><p>Browse locations and directions.</p></a>
          <a class="card" href="#/events"><h3>Gym events</h3><p>Find events and ticket availability.</p></a>
          <a class="card" href="#/fitness"><h3>AI coach</h3><p>Plan workouts and review your history.</p></a>
        </div>
      </div>
    </section>`;

  const gyms = api("/gyms/?limit=6");
  const offers = api("/gymflow/offers?limit=6");
  Promise.allSettled([gyms, offers]).then(([gymResult, offerResult]) => {
    const grid = $("#featuredGyms");
    if (gymResult.status === "fulfilled") {
      const entries = gymResult.value.gyms || [];
      grid.innerHTML = entries.length
        ? entries.map((gym) => gymCard(gym)).join("")
        : `<div class="empty">No gyms are listed yet.</div>`;
      grid.querySelectorAll("[data-gym]").forEach((card) => {
        card.onclick = () => gymDetail(card.dataset.gym);
      });
    } else {
      grid.innerHTML = `<div class="empty">${esc(gymResult.reason.message)}</div>`;
    }

    const offerGrid = $("#homeOffers");
    if (offerResult.status === "fulfilled") {
      const entries = offerResult.value.offers || [];
      offerGrid.innerHTML = entries.length && window.renderOfferCard
        ? entries.map((offer) => window.renderOfferCard(offer)).join("")
        : `<div class="empty">No active offers are available.</div>`;
      const offersByGym = {};
      entries.forEach((offer) => (offersByGym[offer.gym_id] ||= []).push(offer));
      window.__IMPULSO_OFFERS_BY_GYM = offersByGym;
    } else {
      offerGrid.innerHTML = `<div class="empty">${esc(offerResult.reason.message)}</div>`;
    }
  });
}
