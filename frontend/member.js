/* Member features: dashboard extras, plan checkout, inbox. (Fitness page lives in fitness.js.) */
const needLogin = () => { if (store.access) return false; location.hash = "#/login"; return true; };
const when = (d) => (d ? new Date(d).toLocaleDateString() : "—");
const getAuth = (p) => api(p, { auth: true });
const post = (p, body) => api(p, { method: "POST", auth: true, body });

/* ---------- Plan checkout (Members tab "Get started" buttons) ---------- */
document.addEventListener("click", async (e) => {
  const a = e.target.closest("a[data-tier]");
  if (!a || !store.access || a.dataset.type !== "user") return;
  e.preventDefault();
  try {
    const r = await post(`/payments/initialize?tier_id=${encodeURIComponent(a.dataset.tier)}`);
    if (r.authorization_url) { window.open(r.authorization_url, "_blank", "noopener"); toast("Finish paying in the new tab, then tap Verify payment here."); }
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
  const [sum, sub, chk, upd, aiChats, aiPlans, aiProfile] = await Promise.all([safe("/member/summary"), safe("/member/subscription"), safe("/member/checkins?limit=8"), safe("/member/updates?limit=5"), safe("/fitness/conversations?limit=100"), safe("/fitness/plans?limit=50"), safe("/fitness/profile")]);
  const chatsFor = (id) => (aiChats || []).filter((c) => (c.assistant || "general") === id).length;
  const plansOf = (type) => (aiPlans || []).filter((p) => p.plan_type === type).length;
  const count = (n, one, many) => `${n} ${n === 1 ? one : many}`;
  const aiOn = Boolean(aiProfile?.ai_data_sharing_consent);
  const aiTiles = [
    ["general", "IMPULSO AI", "fas fa-magic", count(chatsFor("general"), "chat", "chats")],
    ["diet", "Diet planner", "fas fa-apple-alt", `${count(chatsFor("diet"), "chat", "chats")} · ${count(plansOf("diet"), "plan", "plans")}`],
    ["fitness", "Fitness planner", "fas fa-dumbbell", `${count(chatsFor("fitness"), "chat", "chats")} · ${count(plansOf("workout"), "plan", "plans")}`],
    ["enquiries", "Enquiries", "fas fa-headset", count(chatsFor("enquiries"), "chat", "chats")],
  ];
  const aiCard = `<div class="card">
    <h3 class="dx-title">AI studio <span class="chip${aiOn ? " ok" : ""}">${aiOn ? "Data sharing on" : "Data sharing off"}</span></h3>
    <p>Four assistants with separate chats: general help, diet planning, fitness planning and gym enquiries.</p>
    <div class="ai-tiles">${aiTiles.map(([id, name, icon, detail]) => `<button type="button" class="ai-tile" data-ai="${id}"><i class="${icon}" aria-hidden="true"></i><b>${esc(name)}</b><span>${esc(detail)}</span></button>`).join("")}</div>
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
        ${sub.pending_payment_url ? `<a class="btn small" target="_blank" rel="noopener" href="${esc(sub.pending_payment_url)}">Complete payment</a>` : ""}
        ${pending ? `<button class="btn ghost small" id="verifyPay" data-ref="${esc(pending.payment_id)}">Verify payment</button>` : ""}</div>` : ""}`;

  box.innerHTML = `
    <div class="dx-stats">
      <div class="dx-stat"><span>Total check-ins</span><b>${esc(sum?.checkins_total ?? 0)}</b></div>
      <div class="dx-stat"><span>Last 30 days</span><b>${esc(sum?.checkins_30d ?? 0)}</b></div>
      <div class="dx-stat"><span>Current streak</span><b>${esc(sum?.streak_days ?? 0)} days</b></div>
      <div class="dx-stat"><span>Favourite gyms</span><b>${esc(sum?.favorites ?? 0)}</b></div>
    </div>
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
    try { await post("/payments/verify/" + encodeURIComponent(vb.dataset.ref)); toast("Payment confirmed 💪"); dashboard(); }
    catch (er) { toast(er.message, true); vb.disabled = false; }
  };
};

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
router();
