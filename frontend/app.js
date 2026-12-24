/* ========= CONFIG ========= */
const API = location.pathname.startsWith("/site/")
  ? location.origin
  : (location.port === "8000" ? "" : "http://127.0.0.1:8000");
const BASE = API + "/api/v1";

/* ========= HELPERS ========= */
const $ = (s, r = document) => r.querySelector(s);
const app = $("#app");
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const initials = (t) => esc((t || "?").trim().charAt(0).toUpperCase());

const store = {
  get access() { return localStorage.getItem("access_token"); },
  get refresh() { return localStorage.getItem("refresh_token"); },
  set(a, r) { localStorage.setItem("access_token", a); localStorage.setItem("refresh_token", r); },
  clear() { localStorage.removeItem("access_token"); localStorage.removeItem("refresh_token"); },
};

function toast(msg, isErr = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast" + (isErr ? " err" : "");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.add("hidden"), 3200);
}

function errMsg(data) {
  if (!data) return "Something went wrong";
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail)) return data.detail.map((d) => d.msg).join(", ");
  return "Request failed";
}

async function api(path, { method = "GET", body, auth = false, retry = true } = {}) {
  const headers = {};
  if (body) headers["Content-Type"] = "application/json";
  if (auth && store.access) headers.Authorization = "Bearer " + store.access;

  let res;
  try {
    res = await fetch(BASE + path, { method, headers, body: body ? JSON.stringify(body) : undefined });
  } catch {
    throw new Error("Cannot reach the backend. Confirm the API server is running.");
  }

  if (res.status === 401 && auth && retry && store.refresh) {
    const r = await fetch(`${BASE}/auth/refresh?refresh_token=${encodeURIComponent(store.refresh)}`, { method: "POST" });
    if (r.ok) {
      const d = await r.json();
      store.set(d.access_token, d.refresh_token || store.refresh);
      return api(path, { method, body, auth, retry: false });
    }
    store.clear();
    renderNav();
    location.hash = "#/login";
    throw new Error("Session expired. Please sign in again.");
  }

  const data = await res.json().catch(() => null);
  if (!res.ok) throw new Error(errMsg(data));
  return data;
}

/* ========= NAV ========= */
function renderNav() {
  const el = $("#authLinks");
  el.innerHTML = store.access
    ? `<a class="btn ghost small" href="#/dashboard">Dashboard</a><button class="btn small" id="logoutBtn">Logout</button>`
    : `<a class="btn ghost small" href="#/login">Login</a><a class="btn small" href="#/signup">Join Now</a>`;
  const lb = $("#logoutBtn");
  if (lb) lb.onclick = async () => {
    try { await api(`/auth/logout?refresh_token=${encodeURIComponent(store.refresh || "")}`, { method: "POST" }); } catch {}
    store.clear(); renderNav(); toast("Logged out"); location.hash = "#/";
  };
}

/* ========= MODAL ========= */
function openModal(html) { $("#modalBody").innerHTML = html; $("#modal").classList.remove("hidden"); }
function closeModal() { $("#modal").classList.add("hidden"); }
$("#modalClose").onclick = closeModal;
$("#modal").onclick = (e) => { if (e.target.id === "modal") closeModal(); };

/* ========= PAGES ========= */
function home() {
  const quote = typeof window.dailyQuote === "function" ? window.dailyQuote() : "";
  const feat = (href, img, tag, title, text) => `
      <a class="fx-feature" href="${href}">
        <div class="pic"><img src="img/${img}" alt="" loading="lazy"></div>
        <div class="body"><small>${tag}</small><h3>${title}</h3><p>${text}</p></div>
      </a>`;
  app.innerHTML = `
  <section class="imp-hero">
    <div class="imp-hero-media" id="impHeroStage">
      <img src="assets3d/hero-barbell.jpg" alt="Olympic barbell on a lifting platform in an early-morning concrete strength gym" class="imp-hero-poster" loading="eager" />
    </div>
    <div class="imp-hero-scrim" aria-hidden="true"></div>
    <div class="imp-hero-content">
      <div class="imp-hero-eyebrow">IMPULSO · Kolhapur</div>
      <h1>Train with structure. Build real strength.</h1>
      <p class="imp-hero-sub">Find gyms by equipment and location, compare real membership plans, track check-ins, and work with IMPULSO, your AI coach.</p>
      <div class="imp-hero-actions">
        <a class="btn" href="#/gyms">Explore gyms</a>
        <a class="btn ghost" href="#/plans">Compare plans</a>
      </div>
      <div class="fx-proof" style="margin-bottom:18px;color:#b8bec5"><b id="sGyms" style="color:#edece8">--</b> <span>active gyms in the network</span></div>
      <p class="imp-hero-quote" data-daily-quote>${esc(quote)}</p>
    </div>
  </section>

  <section class="fx-about">
    <div class="fx-wrap">
      <div>
        <span class="fx-label">About IMPULSO</span>
        <h2>Good gym experiences start before the first workout.</h2>
        <p>Find the right space, understand your options and keep your progress connected to the people who support you.</p>
        <div class="fx-points">
          <div><i class="fas fa-search-location"></i><span>Search Kolhapur gyms by name, location, equipment and facilities.</span></div>
          <div><i class="fas fa-map-marked-alt"></i><span>Explore gym locations on the map and find a convenient place to train.</span></div>
          <div><i class="fas fa-id-card"></i><span>Review membership options before choosing your next step.</span></div>
        </div>
        <a class="btn" href="#/plans">Compare plans</a>
      </div>
      <div><img src="img/about-2.png" alt=""></div>
    </div>
  </section>

  <section class="fx-goal">
    <div class="fx-wrap">
      <span class="fx-label">Fitness goal</span>
      <h2>Complete your possibilities, achieve your fitness goals.</h2>
      <div class="fx-goal-grid">
        <div class="fx-goal-item">
          <div class="ico"><img src="img/icon-1.png" alt=""></div>
          <div><h3>Keep your momentum</h3><p>Build workout routines and use the fitness companion to support your goals.</p></div>
        </div>
        <div class="fx-goal-item">
          <div class="ico"><img src="img/icon-6.png" alt=""></div>
          <div><h3>Cardio and strength</h3><p>Beginner, intermediate and advanced plans for every member.</p></div>
        </div>
      </div>
    </div>
  </section>

  <section class="fx-features">
    <div class="fx-wrap">
      <div class="fx-head">
        <span class="fx-label">Why choose us?</span>
        <h2>One connected fitness community</h2>
        <p>For members, gym owners and platform admins, all in one place.</p>
      </div>
      <div class="fx-feature-grid">
        ${feat("#/gyms", "feature-1.jpg", "01 / DISCOVER", "Find your next gym", "Search Kolhapur gyms by name, location, equipment and facilities.")}
        ${feat("#/map", "feature-2.jpg", "02 / EXPLORE", "See what's nearby", "Explore gym locations on the map and find a convenient place to train.")}
        ${feat("#/plans", "feature-3.jpg", "03 / MEMBERSHIPS", "Compare plans", "Review available membership options before choosing your next step.")}
        ${feat("#/fitness", "feature-4.jpg", "04 / FITNESS", "Keep your momentum", "Build workout routines and use the fitness companion to support your goals.")}
        ${feat("#/login", "feature-1.jpg", "05 / GYM TEAMS", "Manage your gym", "Owners can manage their listing, membership plans, check-ins and announcements.")}
        ${feat("#/login", "feature-2.jpg", "06 / PLATFORM", "Keep listings trusted", "Platform admins can review verification applications, gyms and user accounts.")}
      </div>
    </div>
  </section>

  <section class="fx-cta">
    <div class="fx-wrap">
      <h2>Ready to move with purpose?</h2>
      <a class="btn" href="#/signup">Join now</a>
    </div>
  </section>`;
  api("/gyms/?limit=1")
    .then((d) => {
      const count = $("#sGyms");
      if (count) count.textContent = Number(d.total || 0).toLocaleString();
    })
    .catch(() => {});
}

/* ---- GYMS ---- */
const gymState = { q: "", skip: 0, limit: 12, equipment: "", facility: "", tag: "all" };

function gymCard(g) {
  return `
  <div class="card gym-card" data-gym="${esc(g.gym_id)}" style="cursor:pointer">
    <div class="gym-thumb">${initials(g.name)}</div>
    <h3>${esc(g.name)}</h3>
    <p>${esc(g.address)}</p>
    <div class="meta">
      <span class="chip hot">${esc(g.subscription_tier)}</span>
      ${g.capacity ? `<span class="chip">Capacity ${esc(g.capacity)}</span>` : ""}
      <span class="chip rating">Rating ${Number(g.average_rating || 0).toFixed(1)} (${esc(g.total_ratings)})</span>
    </div>
  </div>`;
}

async function gyms() {
  app.innerHTML = `
  <section class="section">
    <h2>Find your gym</h2><p class="sub">Browse Kolhapur gyms, filter by equipment or training style, and view current plans and offers.</p>
    <div class="filters">
      <input id="gq" placeholder="Search by name or area…" value="${esc(gymState.q)}" />
      <input id="geq" placeholder="Equipment (e.g. Kettlebells, Turf)" value="${esc(gymState.equipment)}" />
      <input id="gfa" placeholder="Facility (e.g. Steam, Yoga)" value="${esc(gymState.facility)}" />
      <button class="btn" id="gsearch">Search</button>
    </div>
    <div class="quick-chips" id="gymQuickChips">
      ${[
        ["all", "All gyms"],
        ["premium", "Premium"],
        ["standard", "Standard"],
        ["basic", "Budget"],
        ["offers", "Active offers"],
        ["strength", "Strength"],
        ["cardio", "Cardio and HIIT"],
        ["wellness", "Yoga and recovery"],
      ].map(([k, label]) => `<button type="button" class="quick-chip${gymState.tag === k ? " on" : ""}" data-gtag="${k}">${label}</button>`).join("")}
    </div>
    <div class="grid" id="gymGrid"><div class="loader">Loading gyms…</div></div>
    <div class="pager" id="gymPager"></div>
  </section>`;
  const run = () => {
    gymState.q = $("#gq").value.trim();
    gymState.equipment = $("#geq").value.trim();
    gymState.facility = $("#gfa").value.trim();
    gymState.skip = 0;
    loadGyms();
  };
  $("#gsearch").onclick = run;
  ["gq", "geq", "gfa"].forEach((id) => $("#" + id).addEventListener("keydown", (e) => e.key === "Enter" && run()));
  document.querySelectorAll("#gymQuickChips [data-gtag]").forEach((btn) => {
    btn.onclick = () => {
      gymState.tag = btn.dataset.gtag;
      gymState.skip = 0;
      document.querySelectorAll("#gymQuickChips [data-gtag]").forEach((x) => x.classList.toggle("on", x === btn));
      loadGyms();
    };
  });
  loadGyms();
}

async function loadGyms() {
  const grid = $("#gymGrid");
  grid.innerHTML = skeletons(Math.min(gymState.limit, 6));
  const useClientFilter = gymState.tag && gymState.tag !== "all";
  const p = new URLSearchParams({ skip: useClientFilter ? 0 : gymState.skip, limit: useClientFilter ? 100 : gymState.limit });
  let path;
  if (gymState.q) { p.set("q", gymState.q); path = "/gyms/search?" + p; }
  else {
    if (gymState.equipment) p.set("equipment", gymState.equipment);
    if (gymState.facility) p.set("facility", gymState.facility);
    path = "/gyms/?" + p;
  }
  try {
    const [d, offerData] = await Promise.all([
      api(path),
      window.__IMPULSO_OFFERS_BY_GYM
        ? Promise.resolve(null)
        : api("/gymflow/offers?limit=100").catch(() => null),
    ]);
    if (offerData && offerData.offers) {
      const map = {};
      offerData.offers.forEach((o) => (map[o.gym_id] ||= []).push(o));
      window.__IMPULSO_OFFERS_BY_GYM = map;
    }
    let list = d.gyms || [];
    if (useClientFilter) {
      const tag = gymState.tag;
      const offerMap = window.__IMPULSO_OFFERS_BY_GYM || {};
      list = list.filter((g) => {
        const hay = `${g.name} ${g.description || ""} ${(g.equipment || []).join(" ")} ${(g.facilities || []).join(" ")}`.toLowerCase();
        if (tag === "premium" || tag === "standard" || tag === "basic") return String(g.subscription_tier).toLowerCase() === tag;
        if (tag === "offers") return (offerMap[g.gym_id] || []).length > 0;
        if (tag === "strength") return /power|iron|muscle|strength|barbell|rack|deadlift|body/.test(hay);
        if (tag === "cardio") return /cardio|hiit|spin|run|treadmill|rower|boxing|wod/.test(hay);
        if (tag === "wellness") return /yoga|wellness|pilates|zumba|stretch|mobility|eco|family/.test(hay);
        return true;
      });
    }
    const total = useClientFilter ? list.length : d.total;
    const shown = useClientFilter ? list.slice(gymState.skip, gymState.skip + gymState.limit) : list;
    grid.innerHTML = shown.length ? shown.map(gymCard).join("") : `<div class="empty">No gyms match your filters.<br><button class="btn small" id="clearFilters">Clear filters</button></div>`;
    const clear = $("#clearFilters");
    if (clear) clear.onclick = () => { Object.assign(gymState, { q: "", equipment: "", facility: "", tag: "all", skip: 0 }); gyms(); };
    grid.querySelectorAll("[data-gym]").forEach((c) => (c.onclick = () => gymDetail(c.dataset.gym)));
    const pages = Math.ceil(total / gymState.limit) || 1;
    const cur = Math.floor(gymState.skip / gymState.limit) + 1;
    $("#gymPager").innerHTML = total > gymState.limit
      ? `<button class="btn ghost small" id="prev" ${cur === 1 ? "disabled" : ""}>← Prev</button><span>Page ${cur} / ${pages}</span><button class="btn ghost small" id="next" ${cur >= pages ? "disabled" : ""}>Next →</button>`
      : "";
    const prev = $("#prev"), next = $("#next");
    if (prev) prev.onclick = () => { gymState.skip -= gymState.limit; loadGyms(); };
    if (next) next.onclick = () => { gymState.skip += gymState.limit; loadGyms(); };
  } catch (e) {
    grid.innerHTML = `<div class="empty">${esc(e.message)}<br><button class="btn small" id="retry">Try again</button></div>`;
    $("#retry").onclick = loadGyms;
  }
}

async function gymDetail(id) {
  openModal(`<div class="loader">Loading…</div>`);
  try {
    const g = await api("/gyms/" + id);
    const hours = Object.entries(g.opening_hours || {}).map(([d, h]) => `<div><span>${esc(d)}</span><b>${esc(h)}</b></div>`).join("");
    openModal(`
      <h2>${esc(g.name)}</h2>
      <p class="sub" style="margin-bottom:12px">${esc(g.address)}</p>
      <div class="meta">
        <span class="chip hot">${esc(g.subscription_tier)}</span>
        <span class="chip rating">Rating ${Number(g.average_rating || 0).toFixed(1)} (${esc(g.total_ratings)})</span>
        ${g.capacity ? `<span class="chip">Capacity ${esc(g.capacity)}</span>` : ""}
      </div>
      <p style="color:var(--muted);margin:10px 0 18px">${esc(g.description || "No description yet.")}</p>
      ${g.equipment?.length ? `<h3>Equipment</h3><div class="meta">${g.equipment.map((e) => `<span class="chip">${esc(e)}</span>`).join("")}</div>` : ""}
      ${g.facilities?.length ? `<h3>Facilities</h3><div class="meta">${g.facilities.map((e) => `<span class="chip">${esc(e)}</span>`).join("")}</div>` : ""}
      ${hours ? `<h3>Opening hours</h3><div class="kv">${hours}</div>` : ""}
      <div style="margin-top:22px;display:flex;gap:10px;flex-wrap:wrap">
        ${g.contact_phone ? `<a class="btn ghost small" href="tel:${esc(g.contact_phone)}">Call</a>` : ""}
        ${g.contact_email ? `<a class="btn ghost small" href="mailto:${esc(g.contact_email)}">Email</a>` : ""}
        <button class="btn small" id="favBtn">Favorite</button>
      </div>`);
    $("#modalBody").insertAdjacentHTML("beforeend", `
      <details class="gym-enquiry">
        <summary>Ask this gym a question</summary>
        <form id="gymEnquiryForm">
          <label>Name<input name="full_name" autocomplete="name" minlength="2" maxlength="120" required></label>
          <div class="gym-enquiry-contact">
            <label>Email<input name="email" type="email" autocomplete="email" maxlength="254"></label>
            <label>Phone<input name="phone" type="tel" autocomplete="tel" maxlength="32"></label>
          </div>
          <label>Message (optional)<textarea name="message" maxlength="2000" rows="3"></textarea></label>
          <p class="fitness-muted">Provide an email address or phone number so the gym can reply.</p>
          <button class="btn small" type="submit">Send enquiry</button>
          <p class="gym-enquiry-status" role="status" aria-live="polite"></p>
        </form>
      </details>`);
    $("#gymEnquiryForm").onsubmit = async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const fields = form.elements;
      const button = form.querySelector('button[type="submit"]');
      const status = form.querySelector(".gym-enquiry-status");
      button.disabled = true;
      status.textContent = "";
      try {
        await api(`/gyms/${id}/leads`, {
          method: "POST",
          body: {
            full_name: fields.full_name.value.trim(),
            email: fields.email.value.trim() || null,
            phone: fields.phone.value.trim() || null,
            message: fields.message.value.trim() || null,
          },
        });
        form.reset();
        status.textContent = "Enquiry sent. The gym can now contact you.";
        toast("Enquiry sent");
      } catch (e) {
        status.textContent = e.message;
        toast(e.message, true);
      } finally {
        button.disabled = false;
      }
    };
    $("#favBtn").onclick = async () => {
      if (!store.access) { closeModal(); toast("Please login first", true); location.hash = "#/login"; return; }
      try { const r = await api(`/gyms/${id}/favorite`, { method: "POST", auth: true }); toast(r.favorited ? "Added to favorites" : "Removed from favorites"); }
      catch (e) { toast(e.message, true); }
    };
  } catch (e) { openModal(`<div class="empty">${esc(e.message)}</div>`); }
}

/* ---- PLANS ---- */
async function plans() {
  app.innerHTML = `
  <section class="section">
    <h2>Choose your membership</h2><p class="sub">Transparent pricing. Upgrade whenever you’re ready.</p>
    <div class="toggle" id="tType"><button data-t="user" class="on">Members</button><button data-t="gym">Gym owners</button></div>
    <div class="toggle" id="tBill" style="margin-left:10px"><button data-b="m" class="on">Monthly</button><button data-b="y">Yearly</button></div>
    <div class="grid" id="planGrid"><div class="loader">Loading plans…</div></div>
  </section>`;
  let all = [], type = "user", bill = "m";
  const draw = () => {
    const list = all.filter((p) => p.tier_type === type).sort((a, b) => a.display_order - b.display_order);
    const mid = Math.floor(list.length / 2);
    $("#planGrid").innerHTML = list.length ? list.map((p, i) => {
      const price = bill === "y" && p.price_yearly != null ? p.price_yearly : p.price_monthly;
      return `<div class="card plan ${i === mid && list.length > 1 ? "featured" : ""}">
        <h3>${esc(p.tier_name)}</h3>
        <div class="price">${Number(price).toLocaleString()}<small> / ${bill === "y" ? "year" : "month"}</small></div>
        <ul>${(p.features || []).map((f) => `<li>${esc(f)}</li>`).join("")}</ul>
        <a class="btn block ${i === mid ? "" : "ghost"}" href="#/signup" data-tier="${esc(p.tier_id)}" data-type="${esc(p.tier_type)}">Get started</a>
      </div>`;
    }).join("") : `<div class="empty">No plans available yet.</div>`;
  };
  document.querySelectorAll("#tType button").forEach((b) => (b.onclick = () => {
    document.querySelectorAll("#tType button").forEach((x) => x.classList.remove("on")); b.classList.add("on"); type = b.dataset.t; draw();
  }));
  document.querySelectorAll("#tBill button").forEach((b) => (b.onclick = () => {
    document.querySelectorAll("#tBill button").forEach((x) => x.classList.remove("on")); b.classList.add("on"); bill = b.dataset.b; draw();
  }));
  try { all = (await api("/subscription-plans/?active_only=true")); draw(); }
  catch (e) { $("#planGrid").innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
}

/* ---- AUTH ---- */
function login() {
  app.innerHTML = `
  <div class="auth-wrap"><div class="auth-card">
    <h2>Welcome back</h2><p class="sub" style="margin:8px 0 0">Sign in to your account.</p>
    <form id="lf">
      <div><label>Email</label><input type="email" id="le" required /></div>
      <div><label>Password</label><input type="password" id="lp" required /></div>
      <button class="btn block" type="submit">Sign in</button>
    </form>
    <div class="alt">New here? <a href="#/signup">Create an account</a></div>
    <p class="imp-quote-line" data-daily-quote>${esc(typeof window.dailyQuote === "function" ? window.dailyQuote() : "")}</p>
  </div></div>`;
  $("#lf").onsubmit = async (e) => {
    e.preventDefault();
    const btn = e.target.querySelector("button"); btn.disabled = true;
    try {
      const d = await api("/auth/signin", { method: "POST", body: { email: $("#le").value.trim(), password: $("#lp").value } });
      store.set(d.access_token, d.refresh_token);
      renderNav(); toast("Signed in"); location.hash = "#/dashboard";
    } catch (er) {
      if (er.message === "Email not verified") { sessionStorage.setItem("verify_email", $("#le").value.trim()); location.hash = "#/verify"; }
      toast(er.message, true); btn.disabled = false;
    }
  };
}

function signup() {
  app.innerHTML = `
  <div class="auth-wrap"><div class="auth-card">
    <h2>Join IMPULSO</h2><p class="sub" style="margin:4px 0 0">Create your account in seconds.</p>
    <form id="sf">
      <div><label>Full name</label><input id="sn" required /></div>
      <div><label>Email</label><input type="email" id="se" required /></div>
      <div><label>Phone (optional)</label><input id="sp" /></div>
      <div><label>Password (min 8 chars)</label><input type="password" id="spw" minlength="8" required /></div>
      <div><label>I am a…</label>
        <select id="sr"><option value="gym_user">Gym member</option><option value="gym_owner">Gym owner</option></select></div>
      <button class="btn block" type="submit">Create account</button>
    </form>
    <div class="alt">Already a member? <a href="#/login">Sign in</a></div>
  </div></div>`;
  $("#sf").onsubmit = async (e) => {
    e.preventDefault();
    const btn = e.target.querySelector("button"); btn.disabled = true;
    try {
      const email = $("#se").value.trim();
      await api("/auth/signup", { method: "POST", body: { full_name: $("#sn").value.trim(), email, phone_number: $("#sp").value.trim() || null, password: $("#spw").value, role: $("#sr").value } });
      sessionStorage.setItem("verify_email", email);
      toast("Account created. You can now sign in."); location.hash = "#/login";
    } catch (er) { toast(er.message, true); btn.disabled = false; }
  };
}

/* ---- VERIFY EMAIL ---- */
function verify() {
  app.innerHTML = `
  <div class="auth-wrap"><div class="auth-card">
    <h2>Verify your email</h2><p class="sub" style="margin:8px 0 0">Enter the 6-digit code we sent you.</p>
    <form id="vf">
      <div><label>Email</label><input type="email" id="ve" value="${esc(sessionStorage.getItem("verify_email") || "")}" required /></div>
      <div><label>Code</label><input id="vc" inputmode="numeric" maxlength="6" required /></div>
      <button class="btn block" type="submit">Verify</button>
    </form>
    <div class="alt">No code? <a href="#" id="resend">Resend it</a></div>
  </div></div>`;
  $("#vf").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await api("/auth/verify-email", { method: "POST", body: { email: $("#ve").value.trim(), code: $("#vc").value.trim() } });
      toast("Email verified. You can sign in now."); location.hash = "#/login";
    } catch (er) { toast(er.message, true); }
  };
  $("#resend").onclick = async (e) => {
    e.preventDefault();
    try {
      const d = await api("/auth/resend-verification", { method: "POST", body: { email: $("#ve").value.trim() } });
      toast(d.message);
    } catch (er) { toast(er.message, true); }
  };
}

/* ---- DASHBOARD ---- */
async function dashboard() {
  if (!store.access) { location.hash = "#/login"; return; }
  app.innerHTML = `<section class="section"><div class="loader">Loading…</div></section>`;
  try {
    const u = await api("/auth/me", { auth: true });
    const role = String(u.role).replace("_", " ");
    app.innerHTML = `
    <section class="section dx">
      <div class="dx-hero">
        <div class="avatar">${initials(u.full_name)}</div>
        <div><span class="fx-label">Welcome back</span><h2>Hi, ${esc(u.full_name.split(" ")[0])}</h2><span class="chip hot">${esc(role)}</span></div>
        <div class="dx-actions"><a class="btn small" href="#/gyms">Browse gyms</a><a class="btn ghost small" href="#/my-gyms">My gyms</a><a class="btn ghost small" href="#/plans">Find by price</a></div>
      </div>
      <div class="dx-cols">
        <div class="card dx-account"><h3>Account</h3>
          <div class="kv">
            <div>Email <b>${esc(u.email)}</b></div>
            <div>Phone <b>${esc(u.phone_number || "—")}</b></div>
            <div>Status <b>${esc(u.status)}</b></div>
            <div>Phone verified <b class="${u.phone_verified ? "ok" : "bad"}">${u.phone_verified ? "Yes ✓" : "No ✕"}</b></div>
            <div>Member since <b>${new Date(u.created_at).toLocaleDateString()}</b></div>
          </div>
        </div>
        <div class="dx-main" id="extra"></div>
      </div>
    </section>`;
  } catch (e) { app.innerHTML = `<section class="section"><div class="empty">${esc(e.message)}</div></section>`; }
}

/* ========= ROUTER ========= */
const routes = { "": () => studioHome(), "/": () => studioHome(), "/gyms": gyms, "/plans": plans, "/fitness": () => window.fitnessPage(), "/login": login, "/signup": signup, "/verify": verify, "/dashboard": dashboard };
let routesReady = false;

function router() {
  if (!routesReady) return;
  const path = location.hash.slice(1) || "/";
  (routes[path] || (() => studioHome()))();
  window.scrollTo(0, 0);
  closeModal();
  $("#navbarCollapse").classList.remove("open");
  document.querySelectorAll("#menu > a").forEach((a) => a.classList.toggle("active", a.getAttribute("href") === "#" + path));
}

$("#burger").onclick = () => $("#navbarCollapse").classList.toggle("open");
$("#year").textContent = new Date().getFullYear();
window.addEventListener("hashchange", router);
renderNav();
const startRouter = () => {
  routesReady = true;
  router();
};
if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", startRouter, { once: true });
} else {
  startRouter();
}
