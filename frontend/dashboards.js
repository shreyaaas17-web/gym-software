/* Owner and admin dashboards. Uses helpers from app.js / member.js. */
(() => {
  const chip = (t, hot) => `<span class="chip ${hot ? "hot" : ""}">${esc(t)}</span>`;
  const ask = async (msg, min = 3) => {
    const v = await window.impulsoPrompt(msg, "", { title: "Input required", confirmLabel: "Submit" });
    return v === null ? null : v.trim().length >= min ? v.trim() : (toast("Please enter at least " + min + " characters", true), null);
  };
  const run = async (fn, done) => { try { await fn(); done && done(); } catch (e) { toast(e.message, true); } };

  function renderImpulsoPanel(container, { gymId = null, scope = "gym_owner", title = "IMPULSO · AI coach" } = {}) {
    if (!container) return;
    const hint = scope === "admin"
      ? "Ask about pending approvals, platform memberships, or operational metrics. Read-only by default — any change requires confirmation."
      : "Summarise 7-day / 30-day check-ins and the 14-day chart, draft announcements/campaigns/enquiry replies, or ask for pricing suggestions. Read-only by default.";
    container.innerHTML = `
      <div class="card" style="margin-top:18px">
        <div style="display:flex;align-items:center;gap:14px;margin-bottom:12px">
          <img src="assets3d/impulso-avatar.jpg" alt="IMPULSO — AI coach" style="width:48px;height:48px;border-radius:50%;object-fit:cover;object-position:top;border:2px solid #a8232b">
          <div>
            <h3 style="margin:0">${esc(title)} <span class="chip info">Read-only</span></h3>
            <p style="margin:2px 0 0;font-size:13px">${esc(hint)}</p>
          </div>
        </div>
        <div id="dashImpLog" style="display:grid;gap:8px;margin-bottom:12px;max-height:240px;overflow:auto"></div>
        <form id="dashImpForm" style="display:flex;gap:8px;flex-wrap:wrap">
          <input id="dashImpInput" type="text" maxlength="4000" required placeholder="Ask IMPULSO (AI coach)…" style="flex:1;min-width:220px;padding:8px 10px;border-radius:4px">
          <button class="btn small" type="submit">Ask IMPULSO</button>
        </form>
        <p style="margin:8px 0 0;font-size:12px;color:#8b8d8f">Uses only real data for your authorized scope. Any suggestion must be reviewed before changing live records.</p>
      </div>`;
    let conversationId = null;
    const log = container.querySelector("#dashImpLog");
    const form = container.querySelector("#dashImpForm");
    const input = container.querySelector("#dashImpInput");
    form.onsubmit = async (e) => {
      e.preventDefault();
      const content = input.value.trim();
      if (!content) return;
      const btn = form.querySelector("button[type='submit']");
      btn.disabled = true;
      input.value = "";
      log.innerHTML += `<div style="padding:8px 10px;border-radius:4px;background:#151618;color:#edece8"><b>You:</b> ${esc(content)}</div>`;
      try {
        const res = await post("/fitness/chat", {
          mode: "reception",
          content,
          conversation_id: conversationId,
          gym_id: gymId || null,
        });
        conversationId = res.conversation_id;
        log.innerHTML += `<div style="padding:8px 10px;border-radius:4px;background:#26292e;color:#edece8"><b>IMPULSO (AI coach):</b> ${esc(res.assistant_message?.content || "")}</div>`;
      } catch (err) {
        log.innerHTML += `<div style="padding:8px 10px;border-radius:4px;border:1px solid #a8232b;color:#f2b7bb">${esc(err.message)}</div>`;
      } finally {
        btn.disabled = false;
        log.scrollTop = log.scrollHeight;
      }
    };
  }
  window._impulsoDashAsk = askAsync;

  /* ================= OWNER ================= */
  async function owner() {
    app.innerHTML = `<section class="section"><h2>Owner dashboard</h2><p class="sub">Your gyms, activity and announcements.</p><div id="ow">${skeletons(2)}</div></section>`;
    const box = $("#ow");
    let gymsList, ver, completeness;
    try { [gymsList, ver, completeness] = await Promise.all([getAuth("/owner/gyms"), getAuth("/owner/verification"), getAuth("/owner/gyms/profile-completeness")]); }
    catch (e) { box.innerHTML = `<div class="empty">${esc(e.message)}</div>`; return; }

    const v = ver.latest;
    const banner = ver.verified ? `<p class="ok" style="margin-bottom:18px">✓ Verified owner</p>`
      : `<div class="card" style="margin-bottom:18px"><h3>Verification ${esc(v ? v.status.replace(/_/g, " ") : "not submitted")}</h3>
         <p>${v?.rejection_reason ? "Reason: " + esc(v.rejection_reason) : v?.info_request ? "Admin asked: " + esc(v.info_request) : "Your gyms can't go live until an admin approves your verification. Submit documents with POST /gyms/request-verification (All features page)."}</p></div>`;

    box.innerHTML = `<div id="gfOwner"></div>
      <div class="grid" id="myGyms">${gymsList.map((g) => `<div class="card" data-g="${esc(g.gym_id)}" style="cursor:pointer"><h3>${esc(g.name)}</h3><p>${esc(g.address)}</p>
        <div class="meta">${chip(g.status, g.status === "active")}<span class="chip rating">Rating ${Number(g.average_rating || 0).toFixed(1)} (${esc(g.total_ratings)})</span></div></div>`).join("") || `<div class="empty">No gyms yet. Add your first one below.</div>`}</div>
      <details class="card" style="margin-top:20px"><summary><b>+ Register a new gym (an admin reviews it before it goes live)</b></summary>
        <form id="newGym" style="display:grid;gap:12px;margin-top:14px">
          <input name="name" placeholder="Gym name" required><input name="address" placeholder="Address" required>
          <input name="description" placeholder="Description"><input name="contact_phone" placeholder="Phone">
          <input name="contact_email" type="email" placeholder="Contact email"><input name="capacity" type="number" min="1" placeholder="Capacity">
          <div style="display:flex;gap:10px"><input name="latitude" placeholder="Latitude (optional)"><input name="longitude" placeholder="Longitude (optional)"></div>
          <input name="equipment" placeholder="Equipment, comma separated"><input name="facilities" placeholder="Facilities, comma separated">
          <button class="btn small" type="submit">Submit gym for approval</button></form></details>
      <div id="gymPanel" style="margin-top:34px"></div>`;

    $("#newGym").onsubmit = (e) => {
      e.preventDefault();
      const f = e.target.elements, n = (k) => f[k].value.trim() || null, l = (k) => (f[k].value.split(",").map((x) => x.trim()).filter(Boolean));
      run(() => post("/gyms/", { name: n("name"), address: n("address"), description: n("description"), contact_phone: n("contact_phone"), contact_email: n("contact_email"),
        capacity: n("capacity") ? +f.capacity.value : null, latitude: n("latitude") ? +f.latitude.value : null, longitude: n("longitude") ? +f.longitude.value : null,
        equipment: l("equipment"), facilities: l("facilities"), opening_hours: {} }), () => { toast("Gym submitted. Waiting for admin approval."); owner(); });
    };
    box.querySelectorAll("[data-g]").forEach((c) => (c.onclick = () => gymPanel(c.dataset.g)));
    if (gymsList.length) gymPanel(gymsList[0].gym_id);
    window.gfOwner && window.gfOwner(gymsList, completeness);
  }

  async function gymPanel(id) {
    const p = $("#gymPanel");
    p.innerHTML = skeletons(1);
    const safe = (x) => getAuth(x).catch(() => null);
    const [o, rc, an, qr] = await Promise.all([safe(`/owner/gyms/${id}/overview`), safe(`/owner/gyms/${id}/recent-checkins?limit=10`), safe(`/owner/gyms/${id}/announcements`), safe(`/gyms/${id}/qr`)]);
    if (!o) { p.innerHTML = `<div class="empty">Could not load this gym.</div>`; return; }
    const max = Math.max(1, ...o.daily_checkins.map((d) => d.count));
    p.innerHTML = `<h2 style="font-size:1.8rem">${esc(o.name)} ${chip(o.status, o.status === "active")}</h2>
      <div class="kv" style="max-width:560px;margin:14px 0 24px">
        <div>Check-ins (7 / 30 days) <b>${esc(o.checkins_7d)} / ${esc(o.checkins_30d)}</b></div><div>Unique members (30 days) <b>${esc(o.unique_members_30d)}</b></div>
        <div>All-time check-ins <b>${esc(o.checkins_total)}</b></div><div>Favourites <b>${esc(o.favorites)}</b></div><div>Staff <b>${esc(o.staff)}</b></div></div>
      <div style="margin:18px 0"><button class="btn small" id="toggleLeads">Manage enquiries</button></div>
      <div id="ownerLeads" hidden></div>
      <h3>Last 14 days</h3>
      <div style="display:flex;align-items:flex-end;gap:6px;height:120px;margin:12px 0 26px">${o.daily_checkins.map((d) => `<div title="${esc(d.date)}: ${d.count}" style="flex:1;background:var(--ember);border-radius:3px 3px 0 0;height:${Math.max(3, (d.count / max) * 100)}%;opacity:${d.count ? 1 : .25}"></div>`).join("")}</div>
      <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(320px,1fr))">
        <div class="card"><h3>Recent check-ins</h3>${rc?.length ? `<div class="kv">${rc.map((c) => `<div>${esc(c.member_name)} <b>${when(c.created_at)} · ${esc(c.status)}</b></div>`).join("")}</div>` : `<p>No check-ins yet.</p>`}</div>
        <div class="card"><h3>Gym QR code</h3>${qr?.file_url ? `<img src="${esc(qr.file_url)}" alt="Gym QR" style="width:180px;background:#fff;padding:8px;border-radius:6px;margin:10px 0">` : `<p>No QR code yet. Members scan it to check in.</p>`}
          <button class="btn small" id="mkQr">${qr?.file_url ? "Regenerate" : "Generate"} QR</button></div>
        <div class="card"><h3>Announcements</h3>
          <form id="annForm" style="display:grid;gap:10px;margin:10px 0 16px"><input name="title" placeholder="Title" required><input name="content" placeholder="Message" required>
            <label style="display:flex;gap:8px"><input type="checkbox" name="imp" style="width:auto"> Important</label><button class="btn small" type="submit">Publish announcement</button></form>
          ${an?.length ? an.map((a) => `<p style="margin-bottom:12px"><b>${esc(a.title)}</b> ${chip(a.status, a.status === "published")}<br><span style="color:var(--muted)">${esc(a.content)}</span><br>
            ${a.status === "draft" ? `<button class="btn ghost small" data-pub="${esc(a.announcement_id)}">Publish</button> ` : ""}${a.status !== "archived" ? `<button class="btn ghost small" data-arc="${esc(a.announcement_id)}">Archive</button>` : ""}</p>`).join("") : `<p>No announcements yet.</p>`}</div>
      </div>
      <div id="ownerImpulsoPanel"></div>`;
    renderImpulsoPanel($("#ownerImpulsoPanel"), { gymId: id, scope: "gym_owner", title: "IMPULSO · AI coach (Owner)" });
    async function loadLeads() {
      const panel = $("#ownerLeads");
      panel.hidden = false;
      panel.innerHTML = skeletons(1);
      try {
        const data = await getAuth(`/owner/gyms/${id}/leads?limit=100`);
        const statuses = ["new", "contacted", "trial", "converted", "lost"];
        panel.innerHTML = `
          <section aria-label="Gym enquiries">
            <h3>Enquiries <span class="chip">${esc(data.total)}</span></h3>
            <div class="card" style="margin:14px 0">
              <h3>Add a lead</h3>
              <form id="ownerLeadForm" class="owner-lead-form">
                <input name="full_name" placeholder="Name" minlength="2" maxlength="120" required>
                <input name="email" type="email" placeholder="Email" maxlength="254">
                <input name="phone" type="tel" placeholder="Phone" maxlength="32">
                <input name="message" class="span-all" placeholder="Enquiry or notes for the team" maxlength="2000">
                <button class="btn small span-all" type="submit">Add lead</button>
              </form>
            </div>
            ${data.leads.length ? data.leads.map((lead) => `
              <article class="card owner-lead-card">
                <div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap">
                  <div><h3>${esc(lead.full_name)}</h3><p>${esc(lead.email || lead.phone || "No contact details")}</p></div>
                  <div class="meta">${chip(lead.status, lead.status === "new")} ${chip(lead.source === "public_form" ? "Website enquiry" : "Manual entry")}</div>
                </div>
                ${lead.message ? `<p>${esc(lead.message)}</p>` : ""}
                <form data-lead-id="${esc(lead.lead_id)}">
                  <select name="status" aria-label="Lead status">${statuses.map((status) => `<option value="${status}" ${status === lead.status ? "selected" : ""}>${status.replace("_", " ")}</option>`).join("")}</select>
                  <input name="notes" value="${esc(lead.notes || "")}" maxlength="2000" placeholder="Internal note (optional)" aria-label="Internal note">
                  <button class="btn ghost small" type="submit">Save</button>
                </form>
              </article>`).join("") : `<div class="empty">No enquiries yet. New website enquiries will appear here.</div>`}
          </section>`;

        $("#ownerLeadForm").onsubmit = async (event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const fields = form.elements;
          const email = fields.email.value.trim();
          const phone = fields.phone.value.trim();
          if (!email && !phone) {
            toast("Add an email address or phone number", true);
            return;
          }
          const button = form.querySelector('button[type="submit"]');
          button.disabled = true;
          try {
            await post(`/owner/gyms/${id}/leads`, {
              full_name: fields.full_name.value.trim(),
              email: email || null,
              phone: phone || null,
              message: fields.message.value.trim() || null,
            });
            toast("Lead added");
            await loadLeads();
          } catch (e) {
            toast(e.message, true);
            button.disabled = false;
          }
        };

        panel.querySelectorAll("form[data-lead-id]").forEach((form) => {
          form.onsubmit = async (event) => {
            event.preventDefault();
            const fields = form.elements;
            const button = form.querySelector('button[type="submit"]');
            button.disabled = true;
            try {
              await api(`/owner/gyms/${id}/leads/${form.dataset.leadId}`, {
                method: "PATCH",
                auth: true,
                body: {
                  status: fields.status.value,
                  notes: fields.notes.value.trim() || null,
                },
              });
              toast("Lead updated");
              await loadLeads();
            } catch (e) {
              toast(e.message, true);
              button.disabled = false;
            }
          };
        });
      } catch (e) {
        panel.innerHTML = `<div class="empty">${esc(e.message)}</div>`;
      }
    }
    $("#toggleLeads").onclick = () => {
      const panel = $("#ownerLeads");
      if (panel.hidden) loadLeads();
      else panel.hidden = true;
    };
    const again = () => gymPanel(id);
    $("#mkQr").onclick = () => run(() => post(`/gyms/${id}/qr`), again);
    $("#annForm").onsubmit = (e) => { e.preventDefault(); const f = e.target.elements;
      run(() => post(`/gyms/${id}/announcements`, { title: f.title.value.trim(), content: f.content.value.trim(), audience: "all", status: "published", is_important: f.imp.checked }), () => { toast("Published"); again(); }); };
    p.querySelectorAll("[data-pub]").forEach((b) => (b.onclick = () => run(() => post(`/gyms/${id}/announcements/${b.dataset.pub}/publish`), again)));
    p.querySelectorAll("[data-arc]").forEach((b) => (b.onclick = () => run(() => post(`/owner/gyms/${id}/announcements/${b.dataset.arc}/archive`), again)));
  }

  /* ================= ADMIN ================= */
  const tabs = { approvals: (el) => window.gfAdminApprovals(el), memberships: (el) => window.gfAdminMemberships(el), reports: (el) => window.gfAdminCampaignReports(el), payouts: adminPayoutRequests, verifications: adminVerifications, gyms: adminGyms, users: adminUsers, support: adminSupportRequests, audit: adminAuditLogs, impulso: (el) => renderImpulsoPanel(el, { scope: "admin", title: "IMPULSO · AI coach (Admin)" }) };
  async function admin() {
    app.innerHTML = `<section class="section"><h2>Admin dashboard</h2><p class="sub">Approve new gyms, watch memberships, manage users.</p><div id="aStats"></div>
      <div class="toggle" id="aTabs">${Object.keys(tabs).map((t, i) => `<button data-t="${t}" class="${i ? "" : "on"}">${t}</button>`).join("")}</div><div id="aBody"></div></section>`;
    const open = (t) => { document.querySelectorAll("#aTabs button").forEach((b) => b.classList.toggle("on", b.dataset.t === t)); $("#aBody").innerHTML = skeletons(2); tabs[t]($("#aBody")); };
    document.querySelectorAll("#aTabs button").forEach((b) => (b.onclick = () => open(b.dataset.t)));
    open("approvals");
    window.gfAdminStats && window.gfAdminStats($("#aStats"));
  }

  const filters = (el, html, load) => { el.innerHTML = `<div class="filters" style="margin-bottom:24px">${html}<button class="btn small" id="aGo">Apply</button></div><div id="aList"></div>`; $("#aGo").onclick = load; load(); };

  function adminVerifications(el) {
    const load = async () => {
      const l = $("#aList"); l.innerHTML = skeletons(2);
      try {
        const rows = await getAuth(`/admin/verifications/?limit=50&status=${$("#vs").value}`);
        l.innerHTML = rows.length ? rows.map((a) => `<div class="card" style="margin-bottom:14px"><h3>${esc(a.applicant_user?.full_name || a.applicant_id)} ${chip(a.applicant_type)} ${chip(a.status.replace(/_/g, " "), a.status === "pending")}</h3>
          <p>${esc(a.applicant_user?.email || "")} · submitted ${when(a.submitted_at)}</p>
          ${a.info_request ? `<p style="color:var(--muted)">Info requested: ${esc(a.info_request)}</p>` : ""}${a.rejection_reason ? `<p class="bad">Rejected: ${esc(a.rejection_reason)}</p>` : ""}
          <div class="meta">${(a.verification_documents || []).map((d) => `<a class="chip" target="_blank" rel="noopener" href="${esc(d.file.storage_url)}">Open ${esc(d.document_type)}</a>`).join("") || "<span class='chip'>No documents</span>"}</div>
          ${["pending", "more_info_required"].includes(a.status) ? `<div style="display:flex;gap:10px;flex-wrap:wrap"><button class="btn small" data-ap="${esc(a.application_id)}">Approve</button>
            <button class="btn ghost small" data-rj="${esc(a.application_id)}">Reject</button><button class="btn ghost small" data-mi="${esc(a.application_id)}">Request info</button></div>` : ""}</div>`).join("") : `<div class="empty">Nothing here.</div>`;
        const base = "/admin/verifications/";
        l.querySelectorAll("[data-ap]").forEach((b) => (b.onclick = async () => {
          if (await window.impulsoConfirm("Approve this application?", { title: "Approve verification" })) {
            await run(() => post(base + b.dataset.ap + "/approve", {}), load);
          }
        }));
        l.querySelectorAll("[data-rj]").forEach((b) => (b.onclick = async () => {
          const reason = await ask("Reason for rejection:");
          if (reason) await run(() => post(base + b.dataset.rj + "/reject", { rejection_reason: reason }), load);
        }));
        l.querySelectorAll("[data-mi]").forEach((b) => (b.onclick = async () => {
          const info = await ask("What extra information is needed?");
          if (info) await run(() => post(base + b.dataset.mi + "/request-more-info", { info_request: info }), load);
        }));
      } catch (e) { l.innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
    };
    filters(el, `<select id="vs"><option value="pending">Pending</option><option value="more_info_required">More info required</option><option value="approved">Approved</option><option value="rejected">Rejected</option></select>`, load);
  }

  function adminGyms(el) {
    const load = async () => {
      const l = $("#aList"); l.innerHTML = skeletons(2);
      try {
        const rows = await getAuth(`/admin/gyms/?limit=50&q=${encodeURIComponent($("#gq2").value.trim())}&status=${$("#gs").value}`);
        l.innerHTML = rows.length ? rows.map((g) => `<div class="card" style="margin-bottom:14px"><h3>${esc(g.name)} ${chip(g.status, g.status === "active")}</h3>
          <p>${esc(g.address)}<br>Owner: ${esc(g.owner?.full_name || g.owner_id)} · ${esc(g.owner?.email || "")}</p>
          <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:12px">${g.status !== "active" ? `<button class="btn small" data-do="activate" data-id="${esc(g.gym_id)}">Activate</button>` : ""}
          ${g.status === "active" ? `<button class="btn ghost small" data-do="suspend" data-id="${esc(g.gym_id)}">Suspend</button>` : ""}${g.status !== "closed" ? `<button class="btn ghost small" data-do="close" data-id="${esc(g.gym_id)}">Close</button>` : ""}</div></div>`).join("") : `<div class="empty">No gyms found.</div>`;
        l.querySelectorAll("[data-do]").forEach((b) => (b.onclick = async () => {
          const reason = await window.impulsoPrompt("Reason (optional):", "", { title: "Gym status change" });
          if (reason === null) return;
          await run(() => post(`/admin/gyms/${b.dataset.id}/${b.dataset.do}`, { reason: reason.trim() || null }), load);
        }));
      } catch (e) { l.innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
    };
    filters(el, `<input id="gq2" placeholder="Search gym name"><select id="gs"><option value="">Any status</option><option>draft</option><option>active</option><option>suspended</option><option>closed</option></select>`, load);
  }

  function adminUsers(el) {
    const load = async () => {
      const l = $("#aList"); l.innerHTML = skeletons(2);
      try {
        const rows = await getAuth(`/admin/users/?limit=50&q=${encodeURIComponent($("#uq").value.trim())}&role=${$("#ur").value}`);
        l.innerHTML = rows.length ? rows.map((u) => `<div class="card" style="margin-bottom:12px"><h3>${esc(u.full_name)} ${chip(u.role)} ${chip(u.status, u.status === "active")}</h3>
          <p>${esc(u.email)} · joined ${when(u.created_at)}${u.email_verified ? "" : " · email not verified"}</p>
          <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:10px">${u.status !== "active" ? `<button class="btn small" data-do="activate" data-id="${esc(u.user_id)}">Activate</button>` : ""}
          ${u.status !== "limited" ? `<button class="btn ghost small" data-do="limit" data-id="${esc(u.user_id)}">Limit</button>` : ""}${u.status !== "suspended" ? `<button class="btn ghost small" data-do="suspend" data-id="${esc(u.user_id)}">Suspend</button>` : ""}</div></div>`).join("") : `<div class="empty">No users found.</div>`;
        l.querySelectorAll("[data-do]").forEach((b) => (b.onclick = async () => {
          const reason = await window.impulsoPrompt("Reason (optional):", "", { title: "User status change" });
          if (reason === null) return;
          await run(() => post(`/admin/users/${b.dataset.id}/${b.dataset.do}`, { reason: reason.trim() || null }), load);
        }));
      } catch (e) { l.innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
    };
    filters(el, `<input id="uq" placeholder="Search name or email"><select id="ur"><option value="">Any role</option><option>gym_user</option><option>gym_owner</option><option>dietician</option><option>admin</option></select>`, load);
  }

  function adminPayoutRequests(el) {
    const load = async () => {
      const list = $("#aList");
      list.innerHTML = skeletons(2);
      try {
        const status = $("#prs").value;
        const query = status ? `?status=${encodeURIComponent(status)}` : "";
        const rows = await getAuth(`/admin/payout-requests${query}`);
        list.innerHTML = rows.length ? rows.map((request) => `
          <div class="card" style="margin-bottom:14px">
            <h3>${esc(request.currency)} ${esc(request.amount)} · ${chip(request.status, request.status === "approved")}</h3>
            <p>Gym ${esc(request.gym_id)} · requested ${when(request.created_at)} · account ${esc(request.requested_by)}</p>
            <p>${esc(request.note || "No owner note")}</p>
            ${request.decision_note ? `<p>Decision note: ${esc(request.decision_note)}</p>` : ""}
            ${request.status === "pending" ? `<div style="display:flex;gap:10px">
              <button class="btn small" data-payout-decision="approved" data-id="${esc(request.request_id)}">Approve record</button>
              <button class="btn ghost small" data-payout-decision="rejected" data-id="${esc(request.request_id)}">Reject</button>
            </div>` : ""}
            <p class="fitness-muted">Approval records a decision only; no payout is transferred.</p>
          </div>`).join("") : `<div class="empty">No payout requests found.</div>`;
        list.querySelectorAll("[data-payout-decision]").forEach((button) => {
          button.onclick = async () => {
            const decision = button.dataset.payoutDecision;
            const confirmation = decision === "approved"
              ? "Record approval only? This does not transfer money."
              : "Reject this payout request?";
            if (!(await window.impulsoConfirm(confirmation, { title: "Payout request decision" }))) return;
            const note = await window.impulsoPrompt("Decision note (optional):", "", { title: "Decision note" });
            if (note === null) return;
            run(() => post(`/admin/payout-requests/${button.dataset.id}/decision`, {
              decision,
              note: note.trim() || null,
            }), load);
          };
        });
      } catch (error) {
        list.innerHTML = `<div class="empty">${esc(error.message)}</div>`;
      }
    };
    filters(
      el,
      `<select id="prs"><option value="pending">Pending</option><option value="approved">Approved</option><option value="rejected">Rejected</option><option value="">All statuses</option></select>`,
      load,
    );
  }

  function adminSupportRequests(el) {
    const load = async () => {
      const list = $("#aList");
      list.innerHTML = skeletons(2);
      try {
        const status = $("#srs").value;
        const query = status ? `?status=${encodeURIComponent(status)}` : "";
        const rows = await getAuth(`/admin/support/requests${query}`);
        list.innerHTML = rows.length ? rows.map((item) => `
          <article class="card" style="margin-bottom:14px">
            <div class="meta"><span class="chip">${esc(item.category)}</span><span class="chip ${item.status === "open" ? "hot" : ""}">${esc(item.status.replace("_", " "))}</span></div>
            <h3>${esc(item.subject)}</h3><p>Requester: ${esc(item.user_id)} · submitted ${when(item.created_at)}</p>
            <p style="white-space:pre-wrap">${esc(item.message)}</p>
            ${item.admin_response ? `<p><b>Current reply</b><br>${esc(item.admin_response)}</p>` : ""}
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              ${item.status === "open" ? `<button class="btn ghost small" data-support-status="in_progress" data-id="${esc(item.request_id)}">Start review</button>` : ""}
              ${!["resolved", "closed"].includes(item.status) ? `<button class="btn small" data-support-status="resolved" data-id="${esc(item.request_id)}">Resolve</button>` : ""}
              ${item.status !== "closed" ? `<button class="btn ghost small" data-support-status="closed" data-id="${esc(item.request_id)}">Close</button>` : ""}
              ${["resolved", "closed"].includes(item.status) ? `<button class="btn ghost small" data-support-status="in_progress" data-id="${esc(item.request_id)}">Reopen</button>` : ""}
            </div>
          </article>`).join("") : `<div class="empty">No support requests found.</div>`;
        list.querySelectorAll("[data-support-status]").forEach((button) => {
          button.onclick = async () => {
            const response = await window.impulsoPrompt("Optional reply to the requester:", "", { title: "Support reply" });
            if (response === null) return;
            const body = { status: button.dataset.supportStatus };
            if (response.trim()) body.admin_response = response.trim();
            run(() => api(`/admin/support/requests/${button.dataset.id}`, {
              method: "PATCH",
              auth: true,
              body,
            }), load);
          };
        });
      } catch (error) {
        list.innerHTML = `<div class="empty">${esc(error.message)}</div>`;
      }
    };
    filters(el, `<select id="srs"><option value="open">Open</option><option value="in_progress">In progress</option><option value="resolved">Resolved</option><option value="closed">Closed</option><option value="">All statuses</option></select>`, load);
  }

  function adminAuditLogs(el) {
    const load = async () => {
      const list = $("#aList");
      list.innerHTML = skeletons(2);
      try {
        const params = new URLSearchParams({ limit: "100" });
        if ($("#alc").value) params.set("category", $("#alc").value);
        if ($("#ala").value.trim()) params.set("action", $("#ala").value.trim());
        const rows = await getAuth(`/admin/audit-logs/?${params.toString()}`);
        list.innerHTML = rows.length ? `<div class="card" style="overflow-x:auto"><table class="table">
          <thead><tr><th>Time</th><th>Category</th><th>Action</th><th>Entity</th><th>Actor</th><th>Request ID</th></tr></thead>
          <tbody>${rows.map((entry) => `<tr>
            <td>${esc(when(entry.created_at))}</td><td>${esc(entry.category)}</td><td>${esc(entry.action)}</td>
            <td>${esc(entry.entity_type)} ${entry.entity_id ? `· ${esc(entry.entity_id)}` : ""}</td>
            <td>${esc(entry.actor_role || "system")} ${entry.actor_user_id ? `· ${esc(entry.actor_user_id)}` : ""}</td>
            <td>${esc(entry.request_id || "")}</td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">No audit entries match these filters.</div>`;
      } catch (error) {
        list.innerHTML = `<div class="empty">${esc(error.message)}</div>`;
      }
    };
    filters(el, `<select id="alc"><option value="">All categories</option><option value="crud">CRUD</option><option value="money">Money</option><option value="security">Security</option></select><input id="ala" placeholder="Exact action">`, load);
  }

  /* ---------- Send each role to its own dashboard ---------- */
  const memberDashboard = routes["/dashboard"];
  routes["/dashboard"] = async function () {
    if (!store.access) return memberDashboard();
    let me;
    try { me = await getAuth("/auth/me"); } catch { return memberDashboard(); }
    if (me.role === "gym_owner") return owner();
    if (me.role === "admin" || me.role === "superadmin") return admin();
    return memberDashboard();
  };
  routes["/owner"] = owner;
  routes["/admin"] = admin;
  router();
})();
