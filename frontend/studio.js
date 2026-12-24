function studioHome() {
  app.innerHTML = `
    <section class="imp-hero" aria-labelledby="homeTitle">
      <div class="imp-hero-media" id="impHeroStage">
        <img src="assets3d/hero-barbell.jpg?v=20261222-r3d4"
          alt="Athlete performing an overhead barbell press in a gym"
          class="imp-hero-poster" fetchpriority="high">
        <span class="sr-only">A 3D view of an IMPULSO strength gym.</span>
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

  initLazyHomeHero3D();

  const gyms = api("/gyms/?limit=6");
  const offers = api("/gymflow/offers?limit=6");
  Promise.allSettled([gyms, offers]).then(([gymResult, offerResult]) => {
    const grid = $("#featuredGyms");
    if (gymResult.status === "fulfilled") {
      const entries = gymResult.value.gyms || [];
      if (grid) {
        grid.innerHTML = entries.length
          ? entries.map((gym) => gymCard(gym)).join("")
          : `<div class="empty">No gyms are listed yet.</div>`;
        grid.querySelectorAll("[data-gym]").forEach((card) => {
          card.onclick = () => gymDetail(card.dataset.gym);
        });
      }
    } else if (grid) {
      grid.innerHTML = `<div class="empty">${esc(gymResult.reason.message)}</div>`;
    }

    const offerGrid = $("#homeOffers");
    if (offerResult.status === "fulfilled") {
      const entries = offerResult.value.offers || [];
      if (offerGrid) {
        offerGrid.innerHTML = entries.length && window.renderOfferCard
          ? entries.map((offer) => window.renderOfferCard(offer)).join("")
          : `<div class="empty">No active offers are available.</div>`;
        const offersByGym = {};
        entries.forEach((offer) => (offersByGym[offer.gym_id] ||= []).push(offer));
        window.__IMPULSO_OFFERS_BY_GYM = offersByGym;
      }
    } else if (offerGrid) {
      offerGrid.innerHTML = `<div class="empty">${esc(offerResult.reason.message)}</div>`;
    }
  });
}

function initLazyHomeHero3D() {
  const stage = document.querySelector("#impHeroStage");
  const poster = stage?.querySelector(".imp-hero-poster");
  if (!stage || !poster) return;

  let disposed = false;
  let idleId = null;
  let disposeStage = null;
  let started = false;

  const reducedMotion = window.matchMedia
    && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const canUseWebGL = () => {
    try {
      const canvas = document.createElement("canvas");
      return Boolean(canvas.getContext("webgl2") || canvas.getContext("webgl"));
    } catch {
      return false;
    }
  };

  const cleanup = () => {
    if (disposed) return;
    disposed = true;
    if (idleId !== null) {
      if (window.cancelIdleCallback) window.cancelIdleCallback(idleId);
      idleId = null;
    }
    observer?.disconnect();
    disposeStage?.();
  };

  const observer = new MutationObserver(() => {
    if (!stage.isConnected) cleanup();
  });
  observer.observe(document.body, { childList: true, subtree: true });

  if (reducedMotion || !canUseWebGL()) return;

  const loadScene = async () => {
    if (disposed || started) return;
    started = true;

    try {
      const bundleUrl = new URL(
        "dist3d/impulso3d.bundle.js?v=20261224-ui4",
        document.baseURI,
      ).href;
      await import(bundleUrl);

      if (disposed) return;

      const mountGymPanorama = window.IMPULSO_GLB_STAGE?.mountGymPanorama;
      if (typeof mountGymPanorama !== "function") return;

      const cleanupScene = await mountGymPanorama(stage, {
        panoramaUrl: new URL(
          "assets3d/crossfit_gym_1k.hdr?v=20261224-ui4",
          document.baseURI,
        ).href,
        onFallback: () => {},
      });

      if (disposed || !cleanupScene) return;

      disposeStage = cleanupScene;
      const canvas = stage.querySelector("canvas");
      if (canvas) {
        canvas.tabIndex = -1;
        canvas.setAttribute("role", "img");
        canvas.setAttribute("aria-label", "3D view of an IMPULSO strength gym");
      }
      stage.classList.add("is-3d-active");
      poster.hidden = true;
    } catch {
      if (!disposed) {
        stage.classList.remove("is-3d-active");
        poster.hidden = false;
      }
    }
  };

  const scheduleLoad = () => {
    if (disposed || started) return;
    const run = () => {
      idleId = null;
      void loadScene();
    };
    if (window.requestIdleCallback) {
      idleId = window.requestIdleCallback(run, { timeout: 1500 });
    } else {
      idleId = window.setTimeout(run, 1500);
    }
  };

  if ("IntersectionObserver" in window) {
    const viewportObserver = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        viewportObserver.disconnect();
        scheduleLoad();
      }
    }, { rootMargin: "100px" });
    viewportObserver.observe(stage);
  } else {
    scheduleLoad();
  }
}
