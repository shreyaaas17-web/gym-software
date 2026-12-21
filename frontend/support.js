/* Member support request form and request history. */
(() => {
  async function support() {
    app.innerHTML = `<section class="section"><h2>Support</h2>
      <p class="sub">Send a private request to the IMPULSO support team and track its status.</p>
      <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(300px,1fr));align-items:start">
        <form id="supportForm" class="card" style="display:grid;gap:12px">
          <h3>New request</h3>
          <label>Topic<input name="subject" minlength="5" maxlength="160" required></label>
          <label>Category<select name="category" required>
            <option value="account">Account</option><option value="membership">Membership</option>
            <option value="payment">Payment</option><option value="gym">Gym</option>
            <option value="event">Event</option><option value="technical">Technical issue</option>
            <option value="other">Other</option></select></label>
          <label>How can we help?<textarea name="message" rows="6" minlength="10" maxlength="4000" required></textarea></label>
          <button class="btn small" type="submit">Submit request</button>
        </form>
        <div><h3>Your requests</h3><div id="supportRequests"></div></div>
      </div></section>`;

    const list = $("#supportRequests");
    const load = async () => {
      list.innerHTML = skeletons(1);
      try {
        const requests = await getAuth("/support/requests?limit=50");
        list.innerHTML = requests.length ? requests.map((item) => `
          <article class="card" style="margin-bottom:14px">
            <div class="meta"><span class="chip">${esc(item.category)}</span><span class="chip ${item.status === "open" ? "hot" : ""}">${esc(item.status.replace("_", " "))}</span></div>
            <h3>${esc(item.subject)}</h3><p>${esc(item.message)}</p>
            ${item.admin_response ? `<p><b>Support reply</b><br>${esc(item.admin_response)}</p>` : ""}
            <small>Submitted ${when(item.created_at)}</small>
          </article>`).join("") : `<div class="empty">You have not submitted any support requests.</div>`;
      } catch (error) {
        list.innerHTML = `<div class="empty">${esc(error.message)}</div>`;
      }
    };

    $("#supportForm").onsubmit = async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const fields = form.elements;
      const button = form.querySelector('button[type="submit"]');
      button.disabled = true;
      try {
        await post("/support/requests", {
          subject: fields.subject.value.trim(),
          category: fields.category.value,
          message: fields.message.value.trim(),
        });
        form.reset();
        toast("Support request submitted");
        await load();
      } catch (error) {
        toast(error.message, true);
      } finally {
        button.disabled = false;
      }
    };

    await load();
  }

  routes["/support"] = support;
})();
