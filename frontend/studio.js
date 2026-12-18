/* IMPULSO x Fitness template: home page. Loaded before app.js (the router calls studioHome()).
   Helpers from app.js ($, app, api, esc, initials, gymDetail) are used at run time only.
   jQuery is referenced as window.jQuery because app.js defines its own $ helper. */

const heroSlide = (bg, title, size) => `
  <div class="header-carousel-item hero-section">
    <div class="${bg}"></div>
    <div class="carousel-caption">
      <div class="container">
        <div class="row g-4 align-items-center">
          <div class="col-lg-7 animated fadeInLeft">
            <div class="text-sm-center text-md-start">
              <h4 class="text-primary text-uppercase fw-bold mb-4">Welcome to IMPULSO, Kolhapur</h4>
              <h1 class="${size} text-white mb-4">${title}</h1>
              <p class="mb-5 fs-5">Find a place to train, compare memberships and keep your progress connected to the people who support you.</p>
              <div class="d-flex justify-content-center justify-content-md-start flex-shrink-0 mb-4">
                <a class="btn btn-dark py-3 px-4 px-md-5 me-2" href="#/map"><i class="fas fa-map-marked-alt me-2"></i> <span>Explore on Map</span></a>
                <a class="btn btn-primary py-3 px-4 px-md-5 ms-2" href="#/gyms"><span>Find Gyms</span></a>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>`;

function studioHome() {
  const features = [
    { img: "feature-1.jpg", h: "Find your next gym", p: "Search Kolhapur gyms by name, location, equipment and facilities.", href: "#/gyms" },
    { img: "feature-2.jpg", h: "See what's nearby", p: "Explore gym locations on the map and find a convenient place to train.", href: "#/map" },
    { img: "feature-3.jpg", h: "Compare memberships", p: "Review available membership options before choosing your next step.", href: "#/plans" },
    { img: "feature-4.jpg", h: "Keep your momentum", p: "Build workout routines and use the fitness companion to support your goals.", href: "#/fitness" },
  ];

  app.innerHTML = `
  <div class="header-carousel owl-carousel overflow-hidden bg-dark">
    ${heroSlide("hero-bg-half-1", "The best gym center is now in your city", "display-1")}
    ${heroSlide("hero-bg-half-2", "Stay healthy by exercising at the best gym center", "display-2")}
  </div>

  <div class="container-fluid about pt-5">
    <div class="container pt-5">
      <div class="row g-5">
        <div class="col-xl-6">
          <div class="about-content h-100">
            <h4 class="text-primary">About IMPULSO</h4>
            <h1 class="display-4 text-white mb-4">Good gym experiences start before the first workout.</h1>
            <p class="mb-4">Find the right space, understand your options and keep your progress connected to the people who support you.</p>
            <div class="row g-4 align-items-center">
              <div class="col-sm-6"><a href="#/plans" class="btn btn-primary py-3 px-5"><span>Compare Plans</span></a></div>
              <div class="col-sm-6">
                <div class="d-flex flex-shrink-0 ps-4">
                  <a href="#/signup" class="btn btn-light btn-lg-square position-relative"><i class="fa fa-user-plus fa-2x"></i></a>
                  <div class="d-flex flex-column ms-3">
                    <span>Own a gym?</span>
                    <a href="#/signup"><span class="text-white">List it on IMPULSO</span></a>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
        <div class="col-xl-6">
          <div class="about-img h-100">
            <div class="about-img-inner d-flex h-100">
              <img src="img/about-2.png" class="img-fluid w-100" style="object-fit: cover;" alt="" />
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <div class="container-fluid feature bg-light py-5">
    <div class="container py-5">
      <div class="text-center mx-auto pb-5" style="max-width: 800px;">
        <h4 class="text-primary">Why choose us?</h4>
        <h1 class="display-4 mb-4">One connected fitness community</h1>
        <p class="mb-0">For members, gym owners and platform admins, all in one place.</p>
      </div>
      <div class="feature-carousel owl-carousel">
        ${features.map((f) => `
        <div class="feature-item">
          <div class="feature-img"><img src="img/${f.img}" class="img-fluid w-100" alt="" /></div>
          <div class="feature-content p-4">
            <h4 class="mb-3">${esc(f.h)}</h4>
            <p class="mb-4">${esc(f.p)}</p>
            <a href="${f.href}" class="btn btn-primary py-2 px-4"><span>Read More</span></a>
          </div>
        </div>`).join("")}
      </div>
    </div>
  </div>

  <div class="container-fluid courses overflow-hidden py-5">
    <div class="container py-5">
      <div class="text-center mx-auto pb-5" style="max-width: 800px;">
        <h4 class="text-primary">Our Gyms</h4>
        <h1 class="display-4 text-white mb-4">Featured gyms in Kolhapur</h1>
      </div>
      <div class="row g-4" id="featuredGyms"><div class="loader">Loading gyms…</div></div>
    </div>
  </div>

  <div class="container-fluid bg-primary py-5">
    <div class="container text-center py-4">
      <h1 class="display-5 text-white mb-4">Ready to move with purpose?</h1>
      <a href="#/signup" class="btn btn-dark py-3 px-5"><span>Join now</span></a>
    </div>
  </div>`;

  // Owl carousels (template options), initialised after the markup exists
  if (window.jQuery && jQuery.fn.owlCarousel) {
    jQuery(".header-carousel").owlCarousel({
      animateOut: "fadeOut", items: 1, margin: 0, stagePadding: 0, autoplay: true,
      smartSpeed: 1000, dots: false, loop: true, nav: true,
      navText: ['<i class="bi bi-arrow-left"></i>', '<i class="bi bi-arrow-right"></i>'],
    });
    jQuery(".feature-carousel").owlCarousel({
      autoplay: true, smartSpeed: 1000, dots: false, loop: true, margin: 25, nav: true,
      navText: ['<i class="fas fa-chevron-left"></i>', '<i class="fas fa-chevron-right"></i>'],
      responsiveClass: true,
      responsive: { 0: { items: 1 }, 576: { items: 1 }, 768: { items: 2 }, 992: { items: 3 }, 1200: { items: 4 } },
    });
  }

  api("/gyms/?limit=3")
    .then((d) => {
      const grid = $("#featuredGyms");
      if (!grid) return;
      grid.innerHTML = d.gyms.length ? d.gyms.map((g) => `
        <div class="col-lg-4 col-md-6">
          <div class="card h-100" data-gym="${esc(g.gym_id)}" style="cursor:pointer">
            <div class="gym-thumb">${initials(g.name)}</div>
            <h3>${esc(g.name)}</h3>
            <p>📍 ${esc(g.address)}</p>
            <div class="meta">
              <span class="chip hot">${esc(g.subscription_tier)}</span>
              <span class="chip rating">★ ${Number(g.average_rating || 0).toFixed(1)} (${esc(g.total_ratings)})</span>
            </div>
          </div>
        </div>`).join("") : `<div class="empty">No gyms listed yet.</div>`;
      grid.querySelectorAll("[data-gym]").forEach((c) => (c.onclick = () => gymDetail(c.dataset.gym)));
    })
    .catch(() => {
      const grid = $("#featuredGyms");
      if (grid) grid.innerHTML = `<div class="empty">Gyms are unavailable right now.</div>`;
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
