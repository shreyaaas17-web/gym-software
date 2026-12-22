/* Gym flow: unique gym photos, live Christmas/New Year 2027 offers,
   join-a-gym checkout with offer pre-fill, plan -> gyms price search,
   My gyms, owner plans/members/registration status, admin approvals.
   Loaded after dashboards.js. Uses helpers from app.js / member.js. */
(() => {
  const money = (n) => "₹" + Number(n || 0).toLocaleString("en-IN");
  const chip = (t, hot) => `<span class="chip ${hot ? "hot" : ""}">${esc(t)}</span>`;
  const run = async (fn, done) => { try { await fn(); done && done(); } catch (e) { toast(e.message, true); } };
  const del = (p) => api(p, { method: "DELETE", auth: true });
  const patch = (p, body) => api(p, { method: "PATCH", auth: true, body });
  const put = (p, body) => api(p, { method: "PUT", auth: true, body });
  const CACHE = { plans: {}, gyms: {}, offers: window.__IMPULSO_OFFERS_BY_GYM || {} };
  const PROFILE_LABELS = {
    name: "Gym name",
    address: "Address",
    contact: "Phone or email",
    description: "Description",
    capacity: "Capacity",
    equipment: "Equipment",
    facilities: "Facilities",
  };

  /* ---------------- 25 completely unique gym photos ---------------- */
  const GYM_PHOTO_MAP = {
    "bapat camp fitness point": "img/gyms/bapat-camp-fitness-point.jpg",
    "dasara chowk muscle hub": "img/gyms/dasara-chowk-muscle-hub.jpg",
    "gokul shirgaon iron house": "img/gyms/gokul-shirgaon-iron-house.jpg",
    "iron temple fitness": "img/gyms/iron-temple-fitness.jpg",
    "kadamwadi fitness arena": "img/gyms/kadamwadi-fitness-arena.jpg",
    "kalamba road fitness pro": "img/gyms/kalamba-road-fitness-pro.jpg",
    "kasba bawda flex gym": "img/gyms/kasba-bawda-flex-gym.jpg",
    "kawala naka fitness club": "img/gyms/kawala-naka-fitness-club.jpg",
    "laxmipuri fitness hub": "img/gyms/laxmipuri-fitness-hub.jpg",
    "mahadwar muscle factory": "img/gyms/mahadwar-muscle-factory.jpg",
    "mangalwar peth fitness lab": "img/gyms/mangalwar-peth-fitness-lab.jpg",
    "nagala park fit studio": "img/gyms/nagala-park-fit-studio.jpg",
    "new shahupuri cardio club": "img/gyms/new-shahupuri-cardio-club.jpg",
    "pachgaon health club": "img/gyms/pachgaon-health-club.jpg",
    "phulewadi flex zone": "img/gyms/phulewadi-flex-zone.jpg",
    "rankala active zone": "img/gyms/rankala-active-zone.jpg",
    "ruikar colony wellness gym": "img/gyms/ruikar-colony-wellness-gym.jpg",
    "sambhajinagar strength club": "img/gyms/sambhajinagar-strength-club.jpg",
    "sane guruji active gym": "img/gyms/sane-guruji-active-gym.jpg",
    "shahupuri power house": "img/gyms/shahupuri-power-house.jpg",
    "shivaji peth body works": "img/gyms/shivaji-peth-body-works.jpg",
    "shiye fit life": "img/gyms/shiye-fit-life.jpg",
    "station road gold gym": "img/gyms/station-road-gold-gym.jpg",
    "tarabai park fitness club": "img/gyms/tarabai-park-fitness-club.jpg",
    "uchgaon power gym": "img/gyms/uchgaon-power-gym.jpg",
  };
  const ALL_GYM_SLUGS = Object.values(GYM_PHOTO_MAP);
  const SECONDARY_POOL = [
    "img/feature-1.jpg", "img/feature-2.jpg", "img/feature-3.jpg", "img/feature-4.jpg",
    "img/header-1.jpg", "img/header-2.jpg", "img/carousel-1.jpg", "img/services-img.jpg",
  ];
  const hashOf = (s) => { let h = 7; for (const c of String(s || "")) h = (h * 31 + c.charCodeAt(0)) >>> 0; return h; };
  const primaryPhotoFor = (g) => {
    const key = String(g?.name || g?.gym_name || "").trim().toLowerCase();
    if (GYM_PHOTO_MAP[key]) return GYM_PHOTO_MAP[key];
    return ALL_GYM_SLUGS[hashOf(g?.gym_id || key) % ALL_GYM_SLUGS.length];
  };
  const gymPhotos = (g, n = 4) => {
    const hero = primaryPhotoFor(g);
    if (n <= 1) return [hero];
    const h = hashOf(g?.gym_id || g?.name);
    const extras = Array.from({ length: n - 1 }, (_, i) => SECONDARY_POOL[(h + i * 3) % SECONDARY_POOL.length]);
    return [hero, ...extras];
  };
  window.gymPhotos = gymPhotos;

  /* ---------------- offers cache helper ---------------- */
  const offersForGym = (gymId) => {
    const map = window.__IMPULSO_OFFERS_BY_GYM || CACHE.offers || {};
    return map[gymId] || [];
  };
  async function ensureOffersCache() {
    if (window.__IMPULSO_OFFERS_BY_GYM && Object.keys(window.__IMPULSO_OFFERS_BY_GYM).length) {
      return window.__IMPULSO_OFFERS_BY_GYM;
    }
    try {
      const data = await api("/gymflow/offers?limit=100");
      const map = {};
      (data.offers || []).forEach((o) => { (map[o.gym_id] ||= []).push(o); });
      window.__IMPULSO_OFFERS_BY_GYM = map;
      CACHE.offers = map;
      return map;
    } catch {
      return {};
    }
  }

  /* ---------------- shared offer card renderer ---------------- */
  function renderOfferCard(o) {
    const isXmas = o.season === "christmas";
    const seasonLabel = isXmas ? "Christmas offer" : (o.season === "new_year" ? "New Year 2027 offer" : "Special offer");
    const photo = primaryPhotoFor({ gym_id: o.gym_id, name: o.gym_name });
    return `
      <article class="offer-card season-${esc(o.season)} reveal-3d">
        <div class="offer-card-pic">
          <img src="${photo}" alt="${esc(o.gym_name)}" loading="lazy">
          <span class="offer-season-tag ${esc(o.season)}">${seasonLabel}</span>
          <span class="offer-badge-big">${esc(o.badge)}</span>
        </div>
        <div class="offer-card-body">
          <h3>${esc(o.campaign_name)}</h3>
          <div class="offer-gym-meta"><i class="fas fa-map-marker-alt me-1"></i>${esc(o.gym_name)}${o.cheapest_monthly ? ` &middot; from ${money(o.cheapest_monthly)}/mo` : ""}</div>
          <p>${esc(o.campaign_description || "Exclusive seasonal deal — valid for a limited window.")}</p>
          <div class="offer-code-row">
            <code>${esc(o.code)}</code>
            <button type="button" class="offer-copy-btn" data-copy-code="${esc(o.code)}"><i class="fas fa-copy me-1"></i>Copy</button>
          </div>
          <div class="offer-card-actions">
            <button type="button" class="btn small" data-claim-gym="${esc(o.gym_id)}" data-claim-code="${esc(o.code)}">Claim at Gym</button>
          </div>
        </div>
      </article>`;
  }
  window.renderOfferCard = renderOfferCard;

  /* ---------------- gym cards (list + featured use gymCard) ---------------- */
  gymCard = function (g) {
    CACHE.gyms[g.gym_id] = g;
    const offers = offersForGym(g.gym_id);
    const best = offers[0];
    const eq = (g.equipment || []).slice(0, 3);
    const offerPill = best
      ? `<span class="gym-pic-offer">${best.season === "christmas" ? "🎄" : "🎆"} ${esc(best.badge)} &middot; ${esc(best.code)}</span>`
      : "";
    return `
    <div class="card gym-card reveal-3d" data-gym="${esc(g.gym_id)}" style="cursor:pointer">
      <div class="gym-pic">
        <img src="${gymPhotos(g, 1)[0]}" alt="${esc(g.name)}" loading="lazy">
        <span class="chip hot">${esc(g.subscription_tier)}</span>
        ${g.cheapest ? `<span class="gym-pic-price">from ${money(g.cheapest)}/mo</span>` : ""}
        ${offerPill}
      </div>
      <h3>${esc(g.name)}</h3>
      <p style="margin-bottom:4px">📍 ${esc(g.address)}</p>
      ${g.description ? `<p style="font-size:13px;margin-bottom:6px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden">${esc(g.description)}</p>` : ""}
      <div class="meta">
        ${g.capacity ? `<span class="chip">👥 ${esc(g.capacity)}</span>` : ""}
        <span class="chip rating">★ ${Number(g.average_rating || 0).toFixed(1)} (${esc(g.total_ratings)})</span>
        ${offers.length ? `<span class="chip ok">${offers.length} holiday deal${offers.length > 1 ? "s" : ""}</span>` : ""}
      </div>
      ${eq.length ? `<div class="gym-eq-row">${eq.map((x) => `<span class="gym-eq-tag">${esc(x)}</span>`).join("")}</div>` : ""}
      <div class="gym-card-foot">
        <span style="font-size:12px;color:#00f0ff;font-weight:700;text-transform:uppercase;letter-spacing:0.5px">View plans &amp; offers</span>
        <span style="color:#ffd166"><i class="fas fa-arrow-right"></i></span>
      </div>
    </div>`;
  };

  /* ---------------- join checkout ---------------- */
  function startJoin(gymId, planId, prefillCode = "") {
    if (!store.access) { toast("Please log in to join a gym", true); closeModal(); location.hash = "#/login"; return; }
    const gym = CACHE.gyms[gymId] || { name: "this gym" };
    const p = CACHE.plans[planId];
    if (!p) return;
    const savedCode = prefillCode || (window.__IMPULSO_SELECTED_OFFER && window.__IMPULSO_SELECTED_OFFER.gymId === gymId ? window.__IMPULSO_SELECTED_OFFER.code : "");
    openModal(`
      <h2>Join ${esc(gym.name)}</h2>
      <div class="gf-summary">
        <div><span>Plan</span><b>${esc(p.name)}</b></div>
        <div><span>Duration</span><b>${esc(p.duration_days)} days</b></div>
      </div>
      <p class="fitness-muted">Total ${money(p.total_price)}. Test mode: no real money is taken.</p>
      ${savedCode ? `<p class="ok" style="font-size:13px">🎉 Offer code <b>${esc(savedCode)}</b> applied below!</p>` : ""}
      <label for="gfOfferCode">Offer code (optional)</label>
      <input id="gfOfferCode" type="text" maxlength="32" autocomplete="off" placeholder="Enter offer code (e.g. XMASIRON25)" value="${esc(savedCode)}">
      <label for="gfReferralCode">Referral code (optional)</label>
      <input id="gfReferralCode" type="text" maxlength="16" autocomplete="off" placeholder="Enter referral code">
      <label style="display:flex;align-items:center;gap:8px;margin:12px 0">
        <input id="gfUseCredit" type="checkbox" style="width:auto">
        Use referral credit <span id="gfCreditAvailable" class="fitness-muted"></span>
      </label>
      <button class="btn" type="button" id="gfPay">Pay with Razorpay</button>`);
    const offerInput = $("#gfOfferCode"), referralInput = $("#gfReferralCode"), creditInput = $("#gfUseCredit");
    const syncBenefits = () => {
      if (offerInput.value.trim() || referralInput.value.trim()) creditInput.checked = false;
      offerInput.disabled = creditInput.checked;
      referralInput.disabled = creditInput.checked;
      creditInput.disabled = !!(offerInput.value.trim() || referralInput.value.trim());
    };
    offerInput.addEventListener("input", syncBenefits);
    referralInput.addEventListener("input", syncBenefits);
    creditInput.addEventListener("change", syncBenefits);
    if (store.access) {
      getAuth(`/gymflow/my-referral-credit?gym_id=${encodeURIComponent(gymId)}`)
        .then((credit) => {
          $("#gfCreditAvailable").textContent = credit.available_paise > 0
            ? `(${money(credit.available_paise / 100)} available)`
            : "(none available)";
          creditInput.disabled = credit.available_paise <= 0 || !!offerInput.value.trim();
        })
        .catch(() => { $("#gfCreditAvailable").textContent = ""; });
    } else {
      creditInput.disabled = true;
    }
    syncBenefits();
    $("#gfPay").onclick = async () => {
      const button = $("#gfPay");
      button.disabled = true;
      try {
        const profile = await getAuth("/member/profile");
        if (!profile.onboarding.complete) {
          toast("Complete member onboarding before buying a membership.", true);
          closeModal();
          location.hash = "#/onboarding";
          return;
        }
        const offerCode = offerInput.value.trim();
        const referralCode = referralInput.value.trim();
        const checkout = await post("/gymflow/join", {
          plan_id: planId,
          ...(offerCode ? { offer_code: offerCode } : {}),
          ...(referralCode ? { referral_code: referralCode } : {}),
          ...(creditInput.checked ? { use_credit: true } : {}),
        });
        closeModal();
        await startRazorpayCheckout(checkout, "/gymflow/join/verify/");
      } catch (error) {
        toast(error.message, true);
        button.disabled = false;
      }
    };
  }

  /* Global delegated clicks for copy code, claim offer, join, view */
  document.addEventListener("click", (e) => {
    const cp = e.target.closest("[data-copy-code]");
    if (cp) {
      e.preventDefault();
      e.stopPropagation();
      if (window.IMPULSO3D) window.IMPULSO3D.copyCode(cp.dataset.copyCode, cp);
      return;
    }
    const cl = e.target.closest("[data-claim-gym]");
    if (cl) {
      e.preventDefault();
      e.stopPropagation();
      window.__IMPULSO_SELECTED_OFFER = { gymId: cl.dataset.claimGym, code: cl.dataset.claimCode };
      if (window.IMPULSO3D) {
        const r = cl.getBoundingClientRect();
        window.IMPULSO3D.confettiBurst(r.left + r.width / 2, r.top + r.height / 2);
      }
      gymDetail(cl.dataset.claimGym, cl.dataset.claimCode);
      return;
    }
    const j = e.target.closest("[data-join]");
    if (j) { e.preventDefault(); e.stopPropagation(); startJoin(j.dataset.jg, j.dataset.join, j.dataset.code || ""); return; }
    const v = e.target.closest("[data-view]");
    if (v) { e.preventDefault(); e.stopPropagation(); gymDetail(v.dataset.view); }
  }, true);

  const planRow = (gymId, p, joined) => {
    CACHE.plans[p.plan_id] = p;
    return `<div class="gf-plan">
      <div><b>${esc(p.name)}</b> <small>${money(p.price_monthly)}/month · ${esc(p.duration_days)} days · total ${money(p.total_price)}</small>
        <ul>${(p.features || []).map((f) => `<li>${esc(f)}</li>`).join("")}</ul></div>
      <button class="btn small" data-jg="${esc(gymId)}" data-join="${esc(p.plan_id)}" ${joined ? "disabled" : ""}>${joined ? "Joined" : "Join"}</button></div>`;
  };

  /* ---------------- gym detail modal (unique photos, offers, plans, join, enquiry) ---------------- */
  gymDetail = async function (id, prefillCode = "") {
    openModal(`<div class="loader">Loading gym details…</div>`);
    try {
      const [g, plans, offers, mine] = await Promise.all([
        api("/gyms/" + id),
        api(`/gymflow/gyms/${id}/plans`).catch(() => []),
        api(`/gymflow/gyms/${id}/offers`).catch(() => []),
        store.access ? getAuth("/gymflow/my-memberships").catch(() => []) : Promise.resolve([]),
      ]);
      CACHE.gyms[id] = g;
      if (offers.length) {
        window.__IMPULSO_OFFERS_BY_GYM = window.__IMPULSO_OFFERS_BY_GYM || {};
        window.__IMPULSO_OFFERS_BY_GYM[id] = offers;
      }
      const activeCode = prefillCode || (window.__IMPULSO_SELECTED_OFFER && window.__IMPULSO_SELECTED_OFFER.gymId === id ? window.__IMPULSO_SELECTED_OFFER.code : "");
      const current = mine.find((m) => m.gym_id === id && m.status === "active");
      const photos = gymPhotos(g, 4);
      const hours = Object.entries(g.opening_hours || {}).map(([d, h]) => `<div><span>${esc(d)}</span><b>${esc(h)}</b></div>`).join("");
      const offersHtml = offers.length
        ? `<h3>Active offers</h3>
           <div class="gf-offer-list">${offers.map((o) => `
             <div class="gf-offer-item ${esc(o.season)}">
               <div>
                 <b>${o.season === "christmas" ? "🎄" : "🎆"} ${esc(o.campaign_name)} &mdash; <span style="color:#ffd166">${esc(o.badge)}</span></b>
                 <small>${esc(o.campaign_description || "")} &middot; Code: <code>${esc(o.code)}</code></small>
               </div>
               <div style="display:flex;gap:8px">
                 <button type="button" class="offer-copy-btn" data-copy-code="${esc(o.code)}">Copy</button>
                 <button type="button" class="btn small" data-apply-offer="${esc(o.code)}" style="${activeCode === o.code ? "background:#39ff14;color:#050a1e" : ""}">${activeCode === o.code ? "Selected ✓" : "Use Code"}</button>
               </div>
             </div>`).join("")}</div>`
        : "";
      openModal(`
        <div class="gf-gallery"><img id="gfMain" src="${photos[0]}" alt="${esc(g.name)}">
          <div class="gf-thumbs">${photos.map((p, i) => `<img src="${p}" alt="" data-ph="${p}" class="${i ? "" : "on"}">`).join("")}</div></div>
        <h2>${esc(g.name)}</h2>
        <p class="sub" style="margin-bottom:12px">📍 ${esc(g.address)}</p>
        <div class="meta"><span class="chip hot">${esc(g.subscription_tier)}</span>
          <span class="chip rating">★ ${Number(g.average_rating || 0).toFixed(1)} (${esc(g.total_ratings)})</span>
          ${g.capacity ? `<span class="chip">👥 Capacity ${esc(g.capacity)}</span>` : ""}</div>
        <p style="margin:10px 0 18px">${esc(g.description || "No description yet.")}</p>
        ${offersHtml}
        ${g.equipment?.length ? `<h3>Equipment</h3><div class="meta">${g.equipment.map((x) => `<span class="chip">${esc(x)}</span>`).join("")}</div>` : ""}
        ${g.facilities?.length ? `<h3>Facilities</h3><div class="meta">${g.facilities.map((x) => `<span class="chip">${esc(x)}</span>`).join("")}</div>` : ""}
        ${hours ? `<h3>Opening hours</h3><div class="kv">${hours}</div>` : ""}
        <h3 style="margin-top:22px">Membership plans</h3>
        ${current ? `<p class="gf-note ok">✓ You are a member until ${when(current.ends_at)} (${esc(current.plan_name)}).</p>` : ""}
        ${activeCode ? `<p class="ok" style="font-size:13px">Selected holiday code: <b>${esc(activeCode)}</b> — click Join on any plan to apply it!</p>` : ""}
        ${plans.length ? plans.map((p) => planRow(id, p, !!current)).join("") : `<p class="fitness-muted">This gym has no plans yet.</p>`}
        <div style="margin-top:22px;display:flex;gap:10px;flex-wrap:wrap">
          ${g.contact_phone ? `<a class="btn ghost small" href="tel:${esc(g.contact_phone)}">📞 Call</a>` : ""}
          ${g.contact_email ? `<a class="btn ghost small" href="mailto:${esc(g.contact_email)}">✉️ Email</a>` : ""}
          <button class="btn ghost small" id="favBtn">♥ Favorite</button>
        </div>
        <details class="gym-enquiry"><summary>Ask this gym a question</summary>
          <form id="gymEnquiryForm">
            <label>Name<input name="full_name" minlength="2" maxlength="120" required></label>
            <div class="gym-enquiry-contact"><label>Email<input name="email" type="email" maxlength="254"></label>
              <label>Phone<input name="phone" type="tel" maxlength="32"></label></div>
            <label>Message (optional)<textarea name="message" maxlength="2000" rows="3"></textarea></label>
            <button class="btn small" type="submit">Send enquiry</button>
            <p class="gym-enquiry-status" role="status"></p>
          </form></details>`);
      document.querySelectorAll("#modalBody [data-ph]").forEach((t) => (t.onclick = () => {
        $("#gfMain").src = t.dataset.ph;
        document.querySelectorAll("#modalBody [data-ph]").forEach((x) => x.classList.toggle("on", x === t));
      }));
      document.querySelectorAll("#modalBody [data-apply-offer]").forEach((btn) => {
        btn.onclick = () => {
          const code = btn.dataset.applyOffer;
          window.__IMPULSO_SELECTED_OFFER = { gymId: id, code };
          document.querySelectorAll("#modalBody [data-apply-offer]").forEach((x) => {
            const on = x === btn;
            x.textContent = on ? "Selected ✓" : "Use Code";
            x.style.background = on ? "#39ff14" : "";
            x.style.color = on ? "#050a1e" : "";
          });
          toast(`Offer ${code} ready! Click Join on a plan below.`);
        };
      });
      $("#gymEnquiryForm").onsubmit = async (ev) => {
        ev.preventDefault();
        const f = ev.currentTarget.elements, st = ev.currentTarget.querySelector(".gym-enquiry-status");
        if (!f.email.value.trim() && !f.phone.value.trim()) { st.textContent = "Add an email or a phone number so the gym can reply."; return; }
        try {
          await api(`/gyms/${id}/leads`, { method: "POST", body: { full_name: f.full_name.value.trim(), email: f.email.value.trim() || null, phone: f.phone.value.trim() || null, message: f.message.value.trim() || null } });
          ev.currentTarget.reset(); st.textContent = "Enquiry sent. The gym can now contact you."; toast("Enquiry sent");
        } catch (er) { st.textContent = er.message; toast(er.message, true); }
      };
      $("#favBtn").onclick = async () => {
        if (!store.access) { closeModal(); toast("Please login first", true); location.hash = "#/login"; return; }
        try { const r = await post(`/gyms/${id}/favorite`); toast(r.favorited ? "Added to favorites ♥" : "Removed from favorites"); }
        catch (er) { toast(er.message, true); }
      };
    } catch (e) { openModal(`<div class="empty">${esc(e.message)}</div>`); }
  };

  /* ---------------- dedicated Holiday Offers Hub (#/offers) ---------------- */
  async function offersPage() {
    app.innerHTML = `
      <section class="section">
        <span class="fx-sec-tag">🎄 Christmas 2026 &amp; 🎆 New Year 2027</span>
        <h2>Holiday Drops &amp; Promo Codes</h2>
        <p class="sub">Every Kolhapur gym dropped its own festive deal — 50 unique promo codes. Copy any code for instant confetti or click Claim at Gym to pre-fill checkout.</p>
        <div class="filters" style="justify-content:space-between">
          <input id="offQ" placeholder="Search by gym name, campaign, or code (e.g. XMAS, NY27, Yoga)…" style="flex:2;min-width:220px">
          <div class="ny-cd-wrap" style="padding:0 8px">
            <span>2027 countdown</span>
            <div data-ny-countdown></div>
          </div>
        </div>
        <div class="quick-chips" id="offerChips">
          <button type="button" class="quick-chip on" data-os="all">All Drops</button>
          <button type="button" class="quick-chip" data-os="christmas">🎄 Christmas 2026</button>
          <button type="button" class="quick-chip" data-os="new_year">🎆 New Year 2027</button>
          <button type="button" class="quick-chip" data-os="percentage">% Off Deals</button>
          <button type="button" class="quick-chip" data-os="fixed">Flat ₹ Off</button>
        </div>
        <div class="offer-grid" id="offerGrid"><div class="loader">Loading festive offers…</div></div>
      </section>`;

    if (window.IMPULSO3D && typeof window.IMPULSO3D.startCountdown === "function") {
      window.IMPULSO3D.startCountdown();
    }
    let all = [], filter = "all";
    const draw = () => {
      const q = ($("#offQ").value || "").trim().toLowerCase();
      const shown = all.filter((o) => {
        if (filter === "christmas" && o.season !== "christmas") return false;
        if (filter === "new_year" && o.season !== "new_year") return false;
        if (filter === "percentage" && o.discount_type !== "percentage") return false;
        if (filter === "fixed" && o.discount_type !== "fixed") return false;
        if (q) {
          const hay = `${o.gym_name} ${o.campaign_name} ${o.campaign_description || ""} ${o.code} ${o.badge}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });
      $("#offerGrid").innerHTML = shown.length
        ? shown.map(renderOfferCard).join("")
        : `<div class="empty">No offers match your filter.</div>`;
      if (window.IMPULSO3D && typeof window.IMPULSO3D.observeReveals === "function") {
        window.IMPULSO3D.observeReveals();
      }
    };
    document.querySelectorAll("#offerChips [data-os]").forEach((btn) => {
      btn.onclick = () => {
        filter = btn.dataset.os;
        document.querySelectorAll("#offerChips [data-os]").forEach((x) => x.classList.toggle("on", x === btn));
        draw();
      };
    });
    $("#offQ").addEventListener("input", draw);
    try {
      const data = await api("/gymflow/offers?limit=100");
      all = data.offers || [];
      const map = {};
      all.forEach((o) => (map[o.gym_id] ||= []).push(o));
      window.__IMPULSO_OFFERS_BY_GYM = map;
      draw();
    } catch (e) {
      $("#offerGrid").innerHTML = `<div class="empty">${esc(e.message)}</div>`;
    }
  }

  /* ---------------- plans page: pick a price -> gyms at that price ---------------- */
  const gymResultCard = (g) => {
    CACHE.gyms[g.gym_id] = g;
    const best = offersForGym(g.gym_id)[0];
    return `<div class="card gym-card reveal-3d">
      <div class="gym-pic" data-view="${esc(g.gym_id)}" style="cursor:pointer">
        <img src="${gymPhotos(g, 1)[0]}" alt="${esc(g.name)}" loading="lazy">
        <span class="chip hot">${esc(g.subscription_tier)}</span>
        <span class="gym-pic-price">from ${money(g.cheapest)}/mo</span>
        ${best ? `<span class="gym-pic-offer">${best.season === "christmas" ? "🎄" : "🎆"} ${esc(best.badge)}</span>` : ""}
      </div>
      <h3>${esc(g.name)}</h3><p>📍 ${esc(g.address)}</p>
      <div class="meta"><span class="chip rating">★ ${Number(g.average_rating || 0).toFixed(1)} (${esc(g.total_ratings)})</span></div>
      ${g.plans.map((p) => planRow(g.gym_id, p, false)).join("")}
      <button class="btn ghost small" data-view="${esc(g.gym_id)}" style="margin-top:12px">View gym &amp; offers</button></div>`;
  };

  async function findGyms(max, label) {
    const box = $("#gfResults");
    box.innerHTML = `<h3 class="dx-title">${esc(label)}</h3><div class="grid">${skeletons(3)}</div>`;
    box.scrollIntoView({ behavior: "smooth", block: "start" });
    try {
      await ensureOffersCache();
      const d = await api("/gymflow/plans/search?max_price=" + encodeURIComponent(max));
      box.innerHTML = `<h3 class="dx-title">${esc(label)} <span class="chip">${d.total} gym${d.total === 1 ? "" : "s"}</span></h3>` +
        (d.gyms.length ? `<div class="grid">${d.gyms.map(gymResultCard).join("")}</div>`
          : `<div class="empty">No gym has a plan at or below ${money(max)} per month yet. Try a higher budget.</div>`);
      if (window.IMPULSO3D && typeof window.IMPULSO3D.observeReveals === "function") {
        window.IMPULSO3D.observeReveals();
      }
    } catch (e) { box.innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
  }

  async function plansPage() {
    app.innerHTML = `
    <section class="section">
      <h2>Choose your membership</h2>
      <p class="sub">Pick a monthly budget and explore every Kolhapur gym's custom-named plans — plus stack Christmas &amp; New Year 2027 promo codes at checkout!</p>
      <div class="fitness-banner" style="border-left-color:#ffd166;background:rgba(255,209,102,0.1);display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px">
        <span><b>🎄 Holiday Drop Active:</b> Save up to <b>30% OFF</b> or flat <b>₹900 OFF</b> on custom gym plans with unique seasonal codes.</span>
        <a href="#/offers" class="btn small">Browse 50 Codes</a>
      </div>
      <div class="toggle" id="tType"><button data-t="user" class="on">Members</button><button data-t="gym">Gym owners</button></div>
      <div class="grid" id="planGrid">${skeletons(3)}</div>
      <div class="filters" id="gfBudget" style="margin-top:28px">
        <input id="gfMax" type="number" min="100" step="50" placeholder="Or type your monthly budget in ₹, e.g. 900">
        <button class="btn small" id="gfFind">Find gyms</button></div>
      <div id="gfResults"></div>
    </section>`;
    let all = [], type = "user";
    const draw = () => {
      const list = all.filter((p) => p.tier_type === type).sort((a, b) => a.display_order - b.display_order);
      const mid = Math.floor(list.length / 2);
      $("#gfBudget").style.display = type === "user" ? "" : "none";
      $("#planGrid").innerHTML = list.length ? list.map((p, i) => `
        <div class="card plan ${i === mid && list.length > 1 ? "featured" : ""}">
          <h3>${esc(p.tier_name)}</h3>
          <div class="price">${money(p.price_monthly)}<small> / month</small></div>
          <ul>${(p.features || []).map((f) => `<li>${esc(f)}</li>`).join("")}</ul>
          ${type === "user"
            ? `<button class="btn block ${i === mid ? "" : "ghost"}" data-price="${esc(p.price_monthly)}" data-label="Gyms with plans up to ${money(p.price_monthly)} / month (${esc(p.tier_name)})">See gyms at ${money(p.price_monthly)}</button>`
            : `<a class="btn block ${i === mid ? "" : "ghost"}" href="#/signup">Register your gym</a>`}
        </div>`).join("") : `<div class="empty">No plans available yet.</div>`;
      if (type !== "user") $("#gfResults").innerHTML = "";
    };
    document.querySelectorAll("#tType button").forEach((b) => (b.onclick = () => {
      document.querySelectorAll("#tType button").forEach((x) => x.classList.remove("on")); b.classList.add("on"); type = b.dataset.t; draw();
    }));
    $("#planGrid").onclick = (e) => { const b = e.target.closest("[data-price]"); if (b) findGyms(b.dataset.price, b.dataset.label); };
    $("#gfFind").onclick = () => { const v = Number($("#gfMax").value); if (!v || v < 100) return toast("Enter a budget of at least ₹100", true); findGyms(v, `Gyms with plans up to ${money(v)} / month`); };
    $("#gfMax").addEventListener("keydown", (e) => e.key === "Enter" && $("#gfFind").click());
    try { all = await api("/subscription-plans/?active_only=true"); draw(); }
    catch (e) { $("#planGrid").innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
  }

  /* ---------------- My gyms ---------------- */
  async function renderMine(box) {
    box.innerHTML = skeletons(2);
    let rows;
    try { rows = await getAuth("/gymflow/my-memberships"); } catch (e) { box.innerHTML = `<div class="empty">${esc(e.message)}</div>`; return; }
    box.innerHTML = rows.length ? `<div class="grid">${rows.map((m) => `
      <div class="card gym-card">
        <div class="gym-pic" data-view="${esc(m.gym_id)}" style="cursor:pointer"><img src="${gymPhotos({ gym_id: m.gym_id, name: m.gym_name }, 1)[0]}" alt="" loading="lazy">
          <span class="chip ${m.status === "active" ? "hot" : ""}">${esc(m.status)}</span></div>
        <h3>${esc(m.gym_name || "Gym")}</h3>
        <div class="kv"><div>Plan <b>${esc(m.plan_name)}</b></div><div>Paid <b>${money(m.amount_paid)}</b></div>
          <div>${m.status === "active" ? "Ends" : "Ended"} <b>${when(m.ends_at)}</b></div>${m.status === "active" ? `<div>Days left <b>${esc(m.days_left)}</b></div>` : ""}</div>
        <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:14px">
          <button class="btn small" data-view="${esc(m.gym_id)}">View gym</button>
          <button class="btn ghost small" data-renew="${esc(m.membership_id)}">Renew</button>
          ${m.status === "active" ? `<button class="btn ghost small" data-cancel="${esc(m.membership_id)}">Cancel (no refund)</button>` : ""}
        </div></div>`).join("")}</div>`
      : `<div class="empty">You haven't joined a gym yet.<br><a class="btn small" href="#/gyms">Browse gyms</a> <a class="btn ghost small" href="#/offers">Holiday offers</a></div>`;
    box.querySelectorAll("[data-cancel]").forEach((b) => (b.onclick = () => confirm("Cancel now? No refund will be issued.") && run(() => post(`/gymflow/memberships/${b.dataset.cancel}/cancel`), () => { toast("Membership cancelled. No refund was issued."); renderMine(box); })));
    box.querySelectorAll("[data-renew]").forEach((b) => (b.onclick = async () => {
      b.disabled = true;
      try {
        const checkout = await post(`/gymflow/memberships/${b.dataset.renew}/renew`, {});
        await startRazorpayCheckout(checkout, "/gymflow/join/verify/");
      } catch (error) {
        toast(error.message, true);
        b.disabled = false;
      }
    }));
  }
  function myGymsPage() {
    if (needLogin()) return;
    app.innerHTML = `<section class="section"><h2>My gyms</h2><p class="sub">Every gym you have joined and its membership status.</p>
      <p id="gfReferral" class="fitness-muted">Your referral code is loading…</p><div id="gfMine"></div></section>`;
    getAuth("/gymflow/my-referral-code")
      .then((data) => { $("#gfReferral").textContent = `Share your referral code: ${data.referral_code}`; })
      .catch((error) => { $("#gfReferral").textContent = error.message; });
    renderMine($("#gfMine"));
  }
  window.gfMember = (box) => { if (box) renderMine(box); };

  /* ---------------- owner: registration status, plans, members ---------------- */
  const statusBadge = (g, a) => {
    if (g.status === "active") return `<span class="gf-badge ok">✓ Approved &amp; live</span>`;
    if (g.status === "draft") return `<span class="gf-badge wait">⏳ Waiting for admin approval</span>`;
    if (g.status === "closed") return `<span class="gf-badge bad">✕ Rejected${a?.reason ? ": " + esc(a.reason) : ""}</span>`;
    return `<span class="gf-badge bad">${esc(g.status)}</span>`;
  };

  window.gfOwner = async (gyms, completeness = []) => {
    const box = $("#gfOwner");
    if (!box) return;
    let appr = {};
    try { appr = await getAuth("/gymflow/owner/approvals"); } catch {}
    const profileByGym = new Map(completeness.map((profile) => [profile.gym_id, profile]));
    const live = gyms.filter((g) => g.status === "active");
    box.innerHTML = `
      <h3 class="dx-title">Gym registrations</h3>
      <div class="gf-reg">${gyms.length ? gyms.map((g) => `
        <div class="card gf-regcard"><div><h3>${esc(g.name)}</h3><p>📍 ${esc(g.address)}</p>${statusBadge(g, appr[g.gym_id])}
          ${profileByGym.has(g.gym_id) ? (() => {
            const profile = profileByGym.get(g.gym_id);
            return `<div style="margin-top:12px"><div class="meta"><span class="chip${profile.complete ? " ok" : ""}">Profile ${esc(profile.percentage)}% complete</span></div>
              ${profile.missing.length ? `<p class="fitness-muted">Add: ${profile.missing.map((field) => esc(PROFILE_LABELS[field] || field)).join(", ")}</p>` : `<p class="ok">Your gym profile is complete.</p>`}
              <progress value="${esc(profile.percentage)}" max="100" aria-label="${esc(g.name)} profile completeness"></progress></div>`;
          })() : `<p role="status" class="fitness-muted">Profile completeness is unavailable.</p>`}</div>
          <div class="gf-regbtns"><button class="btn ghost small" data-edit="${esc(g.gym_id)}">Edit details</button>
            ${g.status === "closed" ? `<button class="btn small" data-resub="${esc(g.gym_id)}">Resubmit for approval</button>` : ""}</div></div>`).join("")
        : `<div class="empty">No gyms yet. Register your first gym with the form below. An admin will review and approve it.</div>`}</div>
      <h3 class="dx-title">Plans &amp; members</h3>
      <div id="gfPM">${live.length ? `<div class="filters"><select id="gfPick">${live.map((g) => `<option value="${esc(g.gym_id)}">${esc(g.name)}</option>`).join("")}</select></div><div id="gfPMBody"></div>`
        : `<div class="empty">Plans and members appear here once an admin approves one of your gyms.</div>`}</div>`;

    box.querySelectorAll("[data-resub]").forEach((b) => (b.onclick = () => run(() => post(`/gymflow/owner/gyms/${b.dataset.resub}/resubmit`), () => { toast("Sent for approval again"); routes["/dashboard"](); })));
    box.querySelectorAll("[data-edit]").forEach((b) => (b.onclick = () => editGym(gyms.find((x) => x.gym_id === b.dataset.edit))));
    if (live.length) { $("#gfPick").onchange = () => loadPM($("#gfPick").value); loadPM(live[0].gym_id); }
  };

  function editGym(g) {
    const j = (a) => esc((a || []).join(", "));
    openModal(`<h2>Edit ${esc(g.name)}</h2>
      <form id="gfEdit" class="gf-form">
        <label>Name<input name="name" value="${esc(g.name)}" required></label>
        <label>Address<input name="address" value="${esc(g.address)}" required></label>
        <label>Description<input name="description" value="${esc(g.description || "")}"></label>
        <label>Phone<input name="contact_phone" value="${esc(g.contact_phone || "")}"></label>
        <label>Email<input name="contact_email" type="email" value="${esc(g.contact_email || "")}"></label>
        <label>Capacity<input name="capacity" type="number" min="1" value="${esc(g.capacity ?? "")}"></label>
        <label>Equipment (comma separated)<input name="equipment" value="${j(g.equipment)}"></label>
        <label>Facilities (comma separated)<input name="facilities" value="${j(g.facilities)}"></label>
        <button class="btn" type="submit">Save changes</button></form>`);
    $("#gfEdit").onsubmit = (e) => {
      e.preventDefault();
      const f = e.target.elements, n = (k) => f[k].value.trim() || null, l = (k) => f[k].value.split(",").map((x) => x.trim()).filter(Boolean);
      run(() => patch(`/gyms/${g.gym_id}`, { name: n("name"), address: n("address"), description: n("description"), latitude: g.latitude ?? null, longitude: g.longitude ?? null,
        contact_phone: n("contact_phone"), contact_email: n("contact_email"), capacity: f.capacity.value ? +f.capacity.value : null,
        equipment: l("equipment"), facilities: l("facilities"), opening_hours: g.opening_hours || {} }), () => { closeModal(); toast("Saved"); routes["/dashboard"](); });
    };
  }

  async function loadPM(gymId) {
    const body = $("#gfPMBody");
    body.innerHTML = skeletons(1);
    try {
      const [plans, mem, referral, operations, staffResult, payoutRequests] = await Promise.all([
        api(`/gymflow/gyms/${gymId}/plans`),
        getAuth(`/gymflow/owner/gyms/${gymId}/members`),
        getAuth(`/gymflow/owner/gyms/${gymId}/referral-program`),
        getAuth(`/gymflow/owner/gyms/${gymId}/operations-report?days=30`),
        getAuth(`/gyms/${gymId}/staff`),
        getAuth(`/owner/gyms/${gymId}/payout-requests`),
      ]);
      const report = await getAuth(`/gymflow/owner/gyms/${gymId}/campaign-report`);
      body.innerHTML = `
        <div class="dx-stats">
          <div class="dx-stat"><span>Active members</span><b>${esc(mem.active)}</b></div>
          <div class="dx-stat"><span>Total joined</span><b>${esc(mem.total)}</b></div>
          <div class="dx-stat"><span>Revenue (demo)</span><b>${money(mem.revenue)}</b></div></div>
        <div class="dx-stats">
          <div class="dx-stat"><span>Confirmed check-ins</span><b>${esc(operations.checkins_total)}</b></div>
          <div class="dx-stat"><span>Last 30 days</span><b>${esc(operations.checkins_period)}</b></div>
          <div class="dx-stat"><span>Cancelled memberships</span><b>${esc(operations.cancelled_memberships)}</b></div></div>
        <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(320px,1fr))">
          <div class="card"><h3>Your plans</h3>
            ${plans.length ? plans.map((p) => `<div class="gf-plan"><div><b>${esc(p.name)}</b> <small>${money(p.price_monthly)}/month · ${esc(p.duration_days)} days</small>
              <ul>${(p.features || []).map((f) => `<li>${esc(f)}</li>`).join("")}</ul></div><button class="btn ghost small" data-rmplan="${esc(p.plan_id)}">Remove</button></div>`).join("") : `<p>No plans yet. Add one below.</p>`}
            <form id="gfAddPlan" class="gf-form" style="margin-top:14px">
              <input name="name" placeholder="Plan name, e.g. Student Pass" required minlength="2">
              <div style="display:flex;gap:10px"><input name="price" type="number" min="1" step="1" placeholder="Price per month (₹)" required>
                <select name="days"><option value="30">30 days</option><option value="90">90 days</option><option value="180">180 days</option><option value="365">365 days</option></select></div>
              <input name="features" placeholder="Features, comma separated">
              <button class="btn small" type="submit">Add plan</button></form></div>
          <div class="card"><h3>Members</h3>
            ${mem.members.length ? `<div class="gf-table">${mem.members.map((m) => `<div><span><b>${esc(m.member_name)}</b><br><small>${esc(m.member_email)}</small></span>
              <span>${esc(m.plan_name)}<br><small>until ${when(m.ends_at)}</small></span>${chip(m.status, m.status === "active")}</div>`).join("")}</div>` : `<p>No members yet. They appear here when someone joins.</p>`}</div>
          <div class="card"><h3>Referral program</h3>
            <form id="gfReferralProgram" class="gf-form">
              <label><input name="is_active" type="checkbox" style="width:auto" ${referral.is_active ? "checked" : ""}> Enable referrals</label>
              <label>Invitee discount
                <select name="discount_type">
                  <option value="" ${!referral.invitee_discount_type ? "selected" : ""}>No discount</option>
                  <option value="percentage" ${referral.invitee_discount_type === "percentage" ? "selected" : ""}>Percentage</option>
                  <option value="fixed" ${referral.invitee_discount_type === "fixed" ? "selected" : ""}>Fixed amount</option>
                </select>
              </label>
              <input name="percentage" type="number" min="0.01" max="100" step="0.01" placeholder="Discount percent"
                value="${referral.invitee_discount_type === "percentage" ? esc(referral.invitee_discount_value / 100) : ""}">
              <input name="fixed" type="number" min="0.01" step="0.01" placeholder="Fixed discount (₹)"
                value="${referral.invitee_discount_type === "fixed" ? esc(referral.invitee_discount_value / 100) : ""}">
              <input name="credit" type="number" min="0" step="0.01" placeholder="Referrer credit (₹)"
                value="${esc(referral.referrer_credit_paise / 100)}">
              <label>Referral credit expiry (days)
                <input name="credit_expiry_days" type="number" min="1" max="90" value="${esc(referral.credit_expiry_days || 90)}" required>
              </label>
              <button class="btn small" type="submit">Save referral rules</button>
              <p class="fitness-muted">Only one benefit can be applied per checkout. Referrer credit is earned after the invitee’s first captured membership payment and expires within 90 days.</p>
            </form></div>
          <div class="card"><h3>Campaign performance</h3>
            <p>Referrals: <b>${esc(report.referrals.qualified_referrals)}</b> qualified of ${esc(report.referrals.attributions)} attributed</p>
            <p>Referral discounts: <b>${money(report.referrals.invitee_discount_paise / 100)}</b> · refunds: <b>${money(report.referrals.refunds_paise / 100)}</b></p>
            ${report.campaigns.length ? `<div class="gf-table">${report.campaigns.map((c) => `<div>
              <span><b>${esc(c.campaign_name)}</b><br><small>${esc(c.offers)} offers · ${esc(c.redeemed_offers)} redeemed</small></span>
              <span>${esc(c.captured_payments)} captured<br><small>Net ${money(c.net_collected_paise / 100)}</small></span>
              </div>`).join("")}</div>` : `<p>No campaign results yet.</p>`}
          </div>
          <div class="card"><h3>Gym staff</h3>
            <p class="fitness-muted">Active staff can check in event tickets for this gym only.</p>
            ${staffResult.staff.length ? `<div class="gf-table">${staffResult.staff.map((s) => `<div>
              <span><b>${esc(s.role)}</b><br><small>${esc(s.user_id)}</small></span>
              <span>${esc(s.status)}${s.assigned_classes ? `<br><small>${esc(s.assigned_classes)}</small>` : ""}</span>
              <button class="btn ghost small" data-rmstaff="${esc(s.staff_id)}">Remove</button>
            </div>`).join("")}</div>` : `<p>No staff assigned.</p>`}
            <form id="gfAddStaff" class="gf-form" style="margin-top:14px">
              <input name="user_id" placeholder="Staff account user ID" required>
              <input name="role" placeholder="Role" maxlength="80" required>
              <input name="assigned_classes" placeholder="Assigned classes (optional)">
              <button class="btn small" type="submit">Assign staff</button>
            </form>
          </div>
          <div class="card"><h3>Payout requests</h3>
            <p class="fitness-muted">Requests use this gym’s configured payout currency. Admin approval records a decision only; no money is transferred.</p>
            <form id="gfPayoutRequest" class="gf-form">
              <input name="amount" type="number" min="0.01" step="0.01" placeholder="Amount" required>
              <input name="note" maxlength="500" placeholder="Note (optional)">
              <button class="btn small" type="submit">Submit payout request</button>
            </form>
            ${payoutRequests.length ? `<div class="gf-table" style="margin-top:12px">${payoutRequests.map((r) => `<div>
              <span><b>${esc(r.currency)} ${esc(r.amount)}</b><br><small>${esc(r.note || "No note")}</small></span>
              <span>${chip(r.status, r.status === "approved")}<br><small>${when(r.created_at)}</small></span>
              ${r.decision_note ? `<small>${esc(r.decision_note)}</small>` : ""}
            </div>`).join("")}</div>` : `<p>No payout requests yet.</p>`}
          </div>
        </div>`;
      body.querySelectorAll("[data-rmplan]").forEach((b) => (b.onclick = () => confirm("Remove this plan?") && run(() => del(`/gymflow/owner/plans/${b.dataset.rmplan}`), () => loadPM(gymId))));
      $("#gfAddPlan").onsubmit = (e) => {
        e.preventDefault();
        const f = e.target.elements;
        run(() => post("/gymflow/owner/plans", { gym_id: gymId, name: f.name.value.trim(), price_monthly: +f.price.value, duration_days: +f.days.value,
          features: f.features.value.split(",").map((x) => x.trim()).filter(Boolean) }), () => { toast("Plan added"); loadPM(gymId); });
      };
      $("#gfReferralProgram").onsubmit = (e) => {
        e.preventDefault();
        const f = e.target.elements, type = f.discount_type.value;
        const body = {
          is_active: f.is_active.checked,
          invitee_discount_type: type || null,
          ...(type === "percentage" ? { percentage_basis_points: Math.round(Number(f.percentage.value) * 100) } : {}),
          ...(type === "fixed" ? { amount_paise: Math.round(Number(f.fixed.value) * 100) } : {}),
          referrer_credit_paise: Math.round(Number(f.credit.value || 0) * 100),
          credit_expiry_days: Number(f.credit_expiry_days.value),
        };
        run(() => put(`/gymflow/owner/gyms/${gymId}/referral-program`, body), () => {
          toast("Referral rules saved"); loadPM(gymId);
        });
      };
      $("#gfAddStaff").onsubmit = (e) => {
        e.preventDefault();
        const f = e.target.elements;
        run(() => post(`/gyms/${gymId}/staff`, {
          user_id: f.user_id.value.trim(),
          role: f.role.value.trim(),
          assigned_classes: f.assigned_classes.value.trim() || null,
        }), () => { toast("Staff assigned"); loadPM(gymId); });
      };
      body.querySelectorAll("[data-rmstaff]").forEach((button) => {
        button.onclick = () => confirm("Remove this staff member’s gym access?") && run(
          () => del(`/gyms/${gymId}/staff/${button.dataset.rmstaff}`),
          () => { toast("Staff access removed"); loadPM(gymId); },
        );
      });
      $("#gfPayoutRequest").onsubmit = (e) => {
        e.preventDefault();
        const f = e.target.elements;
        run(() => post(`/owner/gyms/${gymId}/payout-requests`, {
          amount: f.amount.value,
          note: f.note.value.trim() || null,
        }), () => { toast("Payout request recorded"); loadPM(gymId); });
      };
    } catch (e) { body.innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
  }

  /* ---------------- admin: stats, gym approvals, memberships ---------------- */
  window.gfAdminStats = async (el) => {
    if (!el) return;
    try {
      const s = await getAuth("/gymflow/admin/stats");
      el.innerHTML = `<div class="dx-stats">
        <div class="dx-stat"><span>Users</span><b>${esc(s.users)}</b></div>
        <div class="dx-stat"><span>Live gyms</span><b>${esc(s.gyms_active)}</b></div>
        <div class="dx-stat ${s.gyms_pending ? "hot" : ""}"><span>Awaiting approval</span><b>${esc(s.gyms_pending)}</b></div>
        <div class="dx-stat"><span>Active memberships</span><b>${esc(s.memberships_active)}</b></div>
        <div class="dx-stat"><span>Revenue (demo)</span><b>${money(s.revenue)}</b></div></div>`;
    } catch { el.innerHTML = ""; }
  };

  window.gfAdminApprovals = (el) => {
    el.innerHTML = `<div class="filters" style="margin-bottom:24px"><select id="gfView"><option value="pending">Waiting for approval</option><option value="approved">Approved</option><option value="rejected">Rejected</option></select></div><div id="gfAL"></div>`;
    const load = async () => {
      const l = $("#gfAL"); l.innerHTML = skeletons(2);
      try {
        const rows = await getAuth("/gymflow/admin/gyms?view=" + $("#gfView").value);
        l.innerHTML = rows.length ? rows.map((g) => `
          <div class="card gf-admincard">
            <div class="gym-pic sm"><img src="${gymPhotos(g, 1)[0]}" alt=""></div>
            <div style="flex:1;min-width:240px"><h3>${esc(g.name)} ${chip(g.status === "draft" ? "pending" : g.status, g.status === "draft")}</h3>
              <p>📍 ${esc(g.address)}${g.capacity ? " · 👥 " + esc(g.capacity) : ""}</p>
              <p>Owner: <b>${esc(g.owner_name || "—")}</b> · ${esc(g.owner_email || "")}${g.contact_phone ? " · " + esc(g.contact_phone) : ""}</p>
              <p>${esc(g.description || "No description")}</p>
              <div class="meta">${(g.equipment || []).slice(0, 6).map((x) => `<span class="chip">${esc(x)}</span>`).join("")}</div>
              ${g.last_reason ? `<p class="bad">Rejection reason: ${esc(g.last_reason)}</p>` : ""}
              <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:12px">
                ${g.status !== "active" ? `<button class="btn small" data-ok="${esc(g.gym_id)}">Approve</button>` : ""}
                ${g.status !== "closed" ? `<button class="btn ghost small" data-no="${esc(g.gym_id)}">Reject</button>` : ""}</div></div></div>`).join("")
          : `<div class="empty">Nothing here.</div>`;
        const after = () => { load(); window.gfAdminStats($("#aStats")); };
        l.querySelectorAll("[data-ok]").forEach((b) => (b.onclick = () => confirm("Approve this gym? It becomes visible to every member.") && run(() => post(`/gymflow/admin/gyms/${b.dataset.ok}/approve`, {}), () => { toast("Gym approved"); after(); })));
        l.querySelectorAll("[data-no]").forEach((b) => (b.onclick = () => {
          openModal(`<h2>Reject gym</h2><form id="gfRej" class="gf-form"><label>Reason (the owner will see this)<textarea name="r" rows="3" minlength="3" required></textarea></label><button class="btn" type="submit">Reject gym</button></form>`);
          $("#gfRej").onsubmit = (e) => { e.preventDefault(); run(() => post(`/gymflow/admin/gyms/${b.dataset.no}/reject`, { reason: e.target.elements.r.value.trim() }), () => { closeModal(); toast("Gym rejected"); after(); }); };
        }));
      } catch (e) { l.innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
    };
    $("#gfView").onchange = load;
    load();
  };

  window.gfAdminMemberships = async (el) => {
    try {
      const rows = await getAuth("/gymflow/admin/memberships?limit=150");
      el.innerHTML = rows.length ? `<div class="card"><div class="gf-table wide">${rows.map((m) => `<div>
        <span><b>${esc(m.member_name)}</b><br><small>${esc(m.member_email)}</small></span><span>${esc(m.gym_name || "—")}<br><small>${esc(m.plan_name)}</small></span>
        <span>${money(m.amount_paid)}<br><small>${when(m.created_at)}</small></span>${chip(m.status, m.status === "active")}</div>`).join("")}</div></div>`
        : `<div class="empty">No memberships yet.</div>`;
    } catch (e) { el.innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
  };

  window.gfAdminCampaignReports = async (el) => {
    try {
      const report = await getAuth("/gymflow/admin/campaign-reports");
      el.innerHTML = `<div class="dx-stats">
        <div class="dx-stat"><span>Referrals attributed</span><b>${esc(report.referrals.attributions)}</b></div>
        <div class="dx-stat"><span>Qualified referrals</span><b>${esc(report.referrals.qualified_referrals)}</b></div>
        <div class="dx-stat"><span>Credit balance (paise)</span><b>${esc(report.referrals.credit_balance_paise)}</b></div>
        <div class="dx-stat"><span>Referral refunds</span><b>${money(report.referrals.refunds_paise / 100)}</b></div></div>
        ${report.campaigns.length ? `<div class="card"><div class="gf-table wide">${report.campaigns.map((c) => `<div>
          <span><b>${esc(c.gym_name || "Gym")}</b><br><small>${esc(c.campaign_name)}</small></span>
          <span>${esc(c.offers)} offers · ${esc(c.redeemed_offers)} redeemed</span>
          <span>${esc(c.captured_payments)} captured<br><small>Net ${money(c.net_collected_paise / 100)}</small></span>
          </div>`).join("")}</div></div>` : `<div class="empty">No campaign results yet.</div>`}`;
    } catch (error) {
      el.innerHTML = `<div class="empty">${esc(error.message)}</div>`;
    }
  };

  /* ---------------- routes ---------------- */
  routes["/plans"] = plansPage;
  routes["/my-gyms"] = myGymsPage;
  routes["/offers"] = offersPage;
  router();
})();
