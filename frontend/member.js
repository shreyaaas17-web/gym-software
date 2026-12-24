/* Member features: dashboard extras, plan checkout, inbox. (Fitness page lives in fitness.js.) */
const needLogin = () => { if (store.access) return false; location.hash = "#/login"; return true; };
const when = (d) => (d ? new Date(d).toLocaleDateString() : "—");
const getAuth = (p) => api(p, { auth: true });
const post = (p, body) => api(p, { method: "POST", auth: true, body });
function loadRazorpayCheckout() {
  if (window.Razorpay) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.onload = resolve;
    script.onerror = () => reject(new Error("Razorpay Checkout could not be loaded."));
    document.head.appendChild(script);
  });
}
async function startRazorpayCheckout(checkout, verifyPath = "/payments/verify/") {
  await loadRazorpayCheckout();
  const instance = new window.Razorpay({
    key: checkout.key_id,
    amount: checkout.amount,
    currency: checkout.currency,
    name: "IMPULSO",
    description: "Membership subscription",
    order_id: checkout.order_id,
    timeout: 1800,
    handler: async (response) => {
      try {
        const result = await post(verifyPath + encodeURIComponent(checkout.reference), response);
        if (result.status === "succeeded" || result.status === "confirmed") {
          toast("Payment confirmed by the server");
          location.hash = "#/dashboard";
          dashboard();
        } else if (result.manual_refund_required) {
          toast("Payment was captured, but no ticket is available. Refund review is required.", true);
          location.hash = "#/events";
        } else {
          toast("Payment is not confirmed yet. Check again shortly.", true);
        }
      } catch (error) {
        toast(error.message, true);
      }
    },
    modal: { ondismiss: () => toast("Checkout closed. You can resume payment from your dashboard.") },
  });
  instance.open();
}
const onboardingLabels = {
  phone: "Your phone number",
  emergency_contact_name: "Emergency contact name",
  emergency_contact_phone: "Emergency contact phone",
  terms: "Terms acceptance",
};

/* ---------- Plan checkout (Members tab "Get started" buttons) ---------- */
document.addEventListener("click", async (e) => {
  const a = e.target.closest("a[data-tier]");
  if (!a || !store.access || a.dataset.type !== "user") return;
  e.preventDefault();
  try {
    const profile = await getAuth("/member/profile");
    if (!profile.onboarding.complete) {
      toast("Complete member onboarding before buying a membership.", true);
      location.hash = "#/onboarding";
      return;
    }
    const r = await post(`/payments/initialize?tier_id=${encodeURIComponent(a.dataset.tier)}`);
    if (r.provider === "razorpay") await startRazorpayCheckout(r);
    else if (r.authorization_url) { window.open(r.authorization_url, "_blank", "noopener"); toast("Finish paying in the new tab, then tap Verify payment here."); }
    else toast(r.status === "already_active" ? "You already have this plan." : r.note || "Payment started.");
    location.hash = "#/dashboard";
  } catch (er) { toast(er.message, true); }
});

/* ---------- Dashboard extras (fills #extra on the existing dashboard) ---------- */
const baseDashboard = routes["/dashboard"];
routes["/dashboard"] = async function () {
  await baseDashboard();
  const box = $("#extra");
  if (!box) return;
  let me;
  try { me = await getAuth("/auth/me"); } catch { return; }
  if (me.role !== "gym_user") return;
  box.innerHTML = skeletons(1);
  const safe = (p) => getAuth(p).catch(() => null);
  const [sum, sub, chk, upd, aiChats, aiPlans, aiProfile, onboardingResult, invoicesResult] = await Promise.all([
    safe("/member/summary"),
    safe("/member/subscription"),
    safe("/member/checkins?limit=8"),
    safe("/member/updates?limit=5"),
    safe("/fitness/conversations?limit=100"),
    safe("/fitness/plans?limit=50"),
    safe("/fitness/profile"),
    getAuth("/member/profile").then((data) => ({ data })).catch((error) => ({ error: error.message })),
    getAuth("/payments/invoices?limit=5").then((data) => ({ data })).catch((error) => ({ error: error.message })),
  ]);
  const chatsFor = (id) => (aiChats || []).filter((c) => (c.assistant || "general") === id).length;
  const plansOf = (type) => (aiPlans || []).filter((p) => p.plan_type === type).length;
  const count = (n, one, many) => `${n} ${n === 1 ? one : many}`;
  const aiOn = Boolean(aiProfile?.ai_data_sharing_consent);
  const aiTiles = [
    ["lobby", "Lobby", "fas fa-compass", count(chatsFor("general") + chatsFor("lobby"), "chat", "chats")],
    ["kitchen", "Kitchen", "fas fa-utensils", `${count(chatsFor("diet") + chatsFor("kitchen"), "chat", "chats")} · ${count(plansOf("diet"), "plan", "plans")}`],
    ["squat_rack", "Squat rack", "fas fa-dumbbell", `${count(chatsFor("fitness") + chatsFor("squat_rack"), "chat", "chats")} · ${count(plansOf("workout"), "plan", "plans")}`],
    ["reception", "Reception", "fas fa-concierge-bell", count(chatsFor("enquiries") + chatsFor("reception"), "chat", "chats")],
  ];
  const aiCard = `<div class="card">
    <h3 class="dx-title">IMPULSO · AI coach <span class="chip${aiOn ? " ok" : ""}">${aiOn ? "Data sharing on" : "Data sharing off"}</span></h3>
    <p>One AI coach across four room modes: Lobby, Kitchen, Squat rack, and Reception.</p>
    <p class="imp-quote-line" data-daily-quote>${esc(typeof window.dailyQuote === "function" ? window.dailyQuote() : "")}</p>
    <div class="ai-tiles">${aiTiles.map(([id, name, icon, detail]) => `<button type="button" class="ai-tile" data-ai="${id}"><i class="${icon}" aria-hidden="true"></i><b>${esc(name)}</b><span>${esc(detail)}</span></button>`).join("")}</div>
  </div>`;
  const profileCard = onboardingResult.error
    ? `<div class="card"><h3 class="dx-title">Member onboarding</h3><p role="status">Profile status is unavailable: ${esc(onboardingResult.error)}</p><a class="btn ghost small" href="#/onboarding">Open profile</a></div>`
    : onboardingResult.data.onboarding.complete
      ? `<div class="card"><h3 class="dx-title">Member profile <span class="chip ok">Complete</span></h3><p>Your contact and emergency details are saved.</p><a class="btn ghost small" href="#/onboarding">Review profile</a></div>`
      : `<div class="card"><h3 class="dx-title">Complete your member profile</h3>
          <p>Finish these steps before your profile is complete:</p>
          <ul>${onboardingResult.data.onboarding.missing.map((field) => `<li>${esc(onboardingLabels[field] || field)}</li>`).join("")}</ul>
          <a class="btn small" href="#/onboarding">Continue onboarding</a></div>`;
  const invoiceCard = invoicesResult.error
    ? `<div class="card"><h3 class="dx-title">Invoices</h3><p role="status">Invoice history is unavailable: ${esc(invoicesResult.error)}</p></div>`
    : `<div class="card"><h3 class="dx-title">Invoices</h3>
        ${invoicesResult.data.length
          ? `<div class="kv">${invoicesResult.data.map((invoice) => `<div>${esc(invoice.invoice_number)} <b>${esc(invoice.currency)} ${Number(invoice.amount).toFixed(2)} · ${when(invoice.issued_at)}</b></div>`).join("")}</div>
             <a class="btn ghost small" href="#/invoices">View all invoices</a>`
          : `<p>No invoices yet. A receipt is created after a payment is verified.</p>`}
      </div>`;
  if (!box.isConnected) return;

  const pending = (sub?.payments || []).find((p) => p.status === "pending");
  const subHtml = !sub?.has_subscription
    ? `<p>No membership yet.</p><a class="btn small" href="#/plans">Choose a plan</a>`
    : `<div class="kv">
        <div>Plan <b>${esc(sub.plan_name)}</b></div>
        <div>Status <b class="${sub.status === "active" ? "ok" : ""}">${esc(sub.status)}</b></div>
        ${sub.status === "active" ? `<div>Ends <b>${when(sub.current_period_end)}</b></div><div>Days left <b>${esc(sub.days_left)}</b></div>` : ""}
      </div>
      ${sub.status === "pending" ? `<div style="margin-top:14px;display:flex;gap:10px;flex-wrap:wrap">
        ${sub.provider === "razorpay" && sub.tier_id ? `<button class="btn small" id="resumePay" data-tier="${esc(sub.tier_id)}">Complete payment</button>` : ""}
        ${sub.pending_payment_url ? `<a class="btn small" target="_blank" rel="noopener" href="${esc(sub.pending_payment_url)}">Complete payment</a>` : ""}
        ${pending && pending.provider === "paystack" ? `<button class="btn ghost small" id="verifyPay" data-ref="${esc(pending.payment_id)}">Verify payment</button>` : ""}</div>` : ""}`;

  box.innerHTML = `
    <div class="dx-stats">
      <div class="dx-stat"><span>Total check-ins</span><b>${esc(sum?.checkins_total ?? 0)}</b></div>
      <div class="dx-stat"><span>Last 30 days</span><b>${esc(sum?.checkins_30d ?? 0)}</b></div>
      <div class="dx-stat"><span>Current streak</span><b>${esc(sum?.streak_days ?? 0)} days</b></div>
      <div class="dx-stat"><span>Favourite gyms</span><b>${esc(sum?.favorites ?? 0)}</b></div>
    </div>
    <div class="card"><h3 class="dx-title">Membership</h3>${subHtml}</div>
    ${profileCard}
    ${invoiceCard}
    ${aiCard}
    <div class="card"><h3 class="dx-title">My gyms</h3><div id="gfMember"></div></div>
    <div class="card"><h3 class="dx-title">Recent check-ins</h3>
    ${chk?.length ? `<div class="kv">${chk.map((c) => `<div>${esc(c.gym_name || "Gym")} <b>${when(c.created_at)} · ${esc(c.status)}</b></div>`).join("")}</div>` : `<p style="color:var(--muted)">No check-ins yet.</p>`}
    </div><div class="card"><h3 class="dx-title">Updates from your favourite gyms</h3>
    ${upd?.length ? upd.map((u) => `<p style="margin-bottom:10px"><b>${esc(u.title)}</b> <span class="chip">${esc(u.gym_name)}</span><br><span style="color:var(--muted)">${esc(u.content)}</span></p>`).join("") : `<p style="color:var(--muted)">Favourite a gym to see its announcements here.</p>`}
    </div><div class="dx-actions">
      <a class="btn small" href="#/fitness">Open AI studio</a><a class="btn ghost small" href="#/inbox">Inbox</a>
    </div>`;

  window.gfMember && window.gfMember($("#gfMember"));
  box.querySelectorAll("[data-ai]").forEach((tile) => (tile.onclick = () => { window.impulsoAssistant = tile.dataset.ai; location.hash = "#/fitness"; }));
  const vb = $("#verifyPay");
  if (vb) vb.onclick = async () => {
    vb.disabled = true;
    try {
      const result = await post("/payments/verify/" + encodeURIComponent(vb.dataset.ref));
      if (result.status === "succeeded") {
        toast("Payment confirmed by the server");
      } else {
        toast("Payment is not confirmed yet. Check again shortly.", true);
      }
      dashboard();
    }
    catch (er) { toast(er.message, true); vb.disabled = false; }
  };
  const resume = $("#resumePay");
  if (resume) resume.onclick = async () => {
    resume.disabled = true;
    try {
      const checkout = await post(`/payments/initialize?tier_id=${encodeURIComponent(resume.dataset.tier)}`);
      if (checkout.provider === "razorpay") await startRazorpayCheckout(checkout);
      else if (checkout.status === "already_active") toast("You already have this plan.");
      else toast(checkout.note || "Payment could not be resumed.", true);
    } catch (error) {
      toast(error.message, true);
    } finally {
      resume.disabled = false;
    }
  };
};

/* ---------- Member profile and onboarding ---------- */
function renderMemberOnboarding(data) {
  const profile = data.profile || {};
  const termsAccepted = Boolean(profile.terms_accepted_at);
  app.innerHTML = `<section class="section">
    <h2>Member onboarding</h2>
    <p class="sub">Add your contact and emergency details to complete your member profile.</p>
    <form id="memberOnboardingForm" class="card" style="display:grid;gap:14px;max-width:680px">
      <label>Phone number<input name="phone" type="tel" autocomplete="tel" maxlength="32" value="${esc(profile.phone || "")}" required></label>
      <label>Date of birth (optional)<input name="date_of_birth" type="date" value="${esc(profile.date_of_birth || "")}"></label>
      <label>Emergency contact name<input name="emergency_contact_name" autocomplete="off" minlength="2" maxlength="120" value="${esc(profile.emergency_contact_name || "")}" required></label>
      <label>Emergency contact phone<input name="emergency_contact_phone" type="tel" maxlength="32" value="${esc(profile.emergency_contact_phone || "")}" required></label>
      ${termsAccepted
        ? `<p class="ok">Terms accepted on ${esc(when(profile.terms_accepted_at))}.</p>`
        : `<label style="display:flex;align-items:flex-start;gap:10px"><input name="accept_terms" type="checkbox" required style="width:auto;margin-top:5px">I accept the IMPULSO terms and conditions.</label>`}
      <p id="memberOnboardingError" role="alert" class="bad"></p>
      <div><button class="btn" type="submit">Save profile</button> <a class="btn ghost" href="#/dashboard">Back to dashboard</a></div>
    </form>
  </section>`;

  $("#memberOnboardingForm").onsubmit = async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = form.elements;
    const button = form.querySelector('button[type="submit"]');
    const payload = {
      phone: fields.phone.value.trim(),
      date_of_birth: fields.date_of_birth.value || null,
      emergency_contact_name: fields.emergency_contact_name.value.trim(),
      emergency_contact_phone: fields.emergency_contact_phone.value.trim(),
    };
    if (!termsAccepted) payload.accept_terms = fields.accept_terms.checked;
    button.disabled = true;
    $("#memberOnboardingError").textContent = "";
    try {
      const saved = await api("/member/profile", { method: "PUT", auth: true, body: payload });
      renderMemberOnboarding(saved);
      toast(saved.onboarding.complete ? "Member profile complete" : "Profile saved");
    } catch (error) {
      $("#memberOnboardingError").textContent = error.message;
      toast(error.message, true);
      button.disabled = false;
    }
  };
}

async function memberOnboarding() {
  if (needLogin()) return;
  app.innerHTML = `<section class="section"><div class="loader">Loading profile…</div></section>`;
  try {
    const user = await getAuth("/auth/me");
    if (user.role !== "gym_user") {
      app.innerHTML = `<section class="section"><div class="empty">Member onboarding is available to gym members only. <a href="#/dashboard">Return to dashboard</a></div></section>`;
      return;
    }
    renderMemberOnboarding(await getAuth("/member/profile"));
  } catch (error) {
    app.innerHTML = `<section class="section"><div class="empty">${esc(error.message)}</div></section>`;
  }
}

async function invoiceHistory() {
  if (needLogin()) return;
  app.innerHTML = `<section class="section"><h2>Invoices</h2><p class="sub">Receipts for payments verified by IMPULSO.</p><div id="invoiceList">${skeletons(2)}</div></section>`;
  const list = $("#invoiceList");
  try {
    const invoices = await getAuth("/payments/invoices?limit=100");
    list.innerHTML = invoices.length
      ? invoices.map((invoice) => `<article class="card" style="margin-bottom:14px">
          <div class="meta"><span class="chip hot">${esc(invoice.invoice_number)}</span><span class="chip">${when(invoice.issued_at)}</span></div>
          <h3>${esc(invoice.description)}</h3>
          <div class="kv"><div>Billed to <b>${esc(invoice.billed_to_name)} · ${esc(invoice.billed_to_email)}</b></div>
            <div>Amount <b>${esc(invoice.currency)} ${Number(invoice.amount).toFixed(2)}</b></div>
            <div>Payment reference <b>${esc(invoice.payment_id)}</b></div></div>
        </article>`).join("")
      : `<div class="empty">No invoices yet. A receipt is created after a payment is verified.</div>`;
  } catch (error) {
    list.innerHTML = `<div class="empty">${esc(error.message)}</div>`;
  }
}

/* ---------- Inbox (notifications) ---------- */
async function inbox() {
  if (needLogin()) return;
  app.innerHTML = `<section class="section"><h2>Inbox</h2><p class="sub">Notifications from IMPULSO and your gyms.</p>
    <button class="btn ghost small" id="readAll" style="margin-bottom:20px">Mark all as read</button><div id="inboxList">${skeletons(2)}</div></section>`;
  const draw = async () => {
    const list = $("#inboxList");
    try {
      const d = await getAuth("/notifications/inbox");
      const items = Array.isArray(d) ? d : d.notifications || d.items || [];
      list.innerHTML = items.length ? items.map((n) => `<div class="card" style="margin-bottom:12px;${n.is_read ? "opacity:.65" : ""}">
          <h3>${esc(n.title)} ${n.is_read ? "" : `<span class="chip hot">new</span>`}</h3><p>${esc(n.message)}</p>
          <div class="meta"><span class="chip">${when(n.created_at)}</span>
          ${n.is_read ? "" : `<button class="btn ghost small" data-read="${esc(n.notification_id)}">Mark read</button>`}</div></div>`).join("")
        : `<div class="empty">You're all caught up.</div>`;
      list.querySelectorAll("[data-read]").forEach((b) => (b.onclick = async () => {
        try { await post(`/notifications/inbox/${encodeURIComponent(b.dataset.read)}/read`); draw(); } catch (er) { toast(er.message, true); }
      }));
    } catch (e) { list.innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
  };
  $("#readAll").onclick = async () => { try { await post("/notifications/inbox/read-all"); draw(); } catch (er) { toast(er.message, true); } };
  draw();
}

routes["/inbox"] = inbox;
routes["/onboarding"] = memberOnboarding;
routes["/invoices"] = invoiceHistory;
router();
