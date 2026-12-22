/* Member event discovery and basic gym-owner event operations. */
(() => {
  const money = (value) => Number(value || 0) === 0
    ? "Free"
    : `₹${Number(value).toLocaleString("en-IN")}`;

  async function eventsPage() {
    app.innerHTML = `
      <section class="section">
        <h2>Gym events</h2>
        <p class="sub">Browse upcoming events and reserve a limited-capacity ticket.</p>
        <div id="eventList" class="grid"><div class="loader">Loading events…</div></div>
        <div id="eventOwnerTools"></div>
      </section>`;

    let registrations = [];
    if (store.access) {
      try { registrations = await getAuth("/events/mine"); } catch (error) {
        toast(error.message, true);
      }
    }

    const renderEvents = async () => {
      const list = $("#eventList");
      try {
        const events = await api("/events");
        const registrationByEvent = new Map(registrations.map((item) => [item.event_id, item]));
        list.innerHTML = events.length ? events.map((event) => {
          const registration = registrationByEvent.get(event.event_id);
          const action = registration?.status === "confirmed"
            ? `<span class="chip hot">Registered · ticket ID ${esc(registration.registration_id)}</span>`
            : registration?.manual_refund_required
              ? `<span class="chip">Payment captured; refund requires manual review.</span>`
            : registration?.checkout
              ? `<button class="btn small" data-resume="${esc(registration.registration_id)}">Continue payment</button>`
              : `<button class="btn small" data-register="${esc(event.event_id)}">Register</button>`;
          return `<article class="card">
            <h3>${esc(event.title)}</h3>
            <p class="fitness-muted">${esc(event.gym_name)} · ${new Date(event.starts_at).toLocaleString()}</p>
            <p>${esc(event.description || "")}</p>
            <p>${esc(event.tickets_remaining)} ticket${event.tickets_remaining === 1 ? "" : "s"} left · ${money(event.ticket_price)}</p>
            ${action}
          </article>`;
        }).join("") : `<div class="empty">No upcoming events are published yet.</div>`;

        list.querySelectorAll("[data-register]").forEach((button) => {
          button.onclick = async () => {
            if (!store.access) {
              location.hash = "#/login";
              return;
            }
            button.disabled = true;
            try {
              const registration = await post(
                `/events/${encodeURIComponent(button.dataset.register)}/registrations`,
                {},
              );
              if (registration.checkout) {
                await startRazorpayCheckout(registration.checkout, "/events/registrations/");
              } else {
                toast("You’re registered for this event.");
                registrations.push(registration);
                await renderEvents();
              }
            } catch (error) {
              toast(error.message, true);
              button.disabled = false;
            }
          };
        });
        list.querySelectorAll("[data-resume]").forEach((button) => {
          button.onclick = async () => {
            const registration = registrations.find(
              (item) => item.registration_id === button.dataset.resume
            );
            if (registration?.checkout) {
              try {
                await startRazorpayCheckout(registration.checkout, "/events/registrations/");
              } catch (error) {
                toast(error.message, true);
              }
            }
          };
        });
      } catch (error) {
        list.innerHTML = `<div class="empty">${esc(error.message)}</div>`;
      }
    };

    const renderOwnerTools = async () => {
      const box = $("#eventOwnerTools");
      if (!store.access) return;
      let staffMarkup = "";
      try {
        const staffGyms = await getAuth("/events/staff/gyms");
        if (staffGyms.length) {
          staffMarkup = `
            <h3 class="dx-title" style="margin-top:32px">Staff ticket check-in</h3>
            <form id="staffEventCheckin" class="card" style="display:grid;gap:12px;max-width:680px">
              <label>Assigned gym<select name="gym_id" required>${staffGyms.map((gym) => `<option value="${esc(gym.gym_id)}">${esc(gym.name)}</option>`).join("")}</select></label>
              <label>Ticket registration ID<input name="registration_id" required autocomplete="off"></label>
              <button class="btn" type="submit">Check in ticket</button>
              <p class="fitness-muted">Staff access is limited to checking in tickets at assigned gyms.</p>
            </form>`;
        }
      } catch (error) {
        box.innerHTML = `<div class="empty">${esc(error.message)}</div>`;
        return;
      }
      let gyms = [];
      try { gyms = await getAuth("/owner/gyms"); } catch {}
      if (!gyms.length) {
        box.innerHTML = staffMarkup;
        bindStaffCheckin(box);
        return;
      }
      box.innerHTML = `
        ${staffMarkup}
        <h3 class="dx-title" style="margin-top:32px">Manage gym events</h3>
        <form id="eventCreateForm" class="card" style="display:grid;gap:12px;max-width:680px">
          <label>Gym<select name="gym_id" required>${gyms.map((gym) => `<option value="${esc(gym.gym_id)}">${esc(gym.name)}</option>`).join("")}</select></label>
          <label>Title<input name="title" minlength="2" maxlength="160" required></label>
          <label>Description<textarea name="description" maxlength="3000"></textarea></label>
          <label>Starts at<input name="starts_at" type="datetime-local" required></label>
          <label>Ticket capacity<input name="ticket_capacity" type="number" min="1" max="100000" required></label>
          <label>Ticket price (INR; 0 for free)<input name="ticket_price" type="number" min="0" step="0.01" value="0" required></label>
          <button class="btn" type="submit">Publish event</button>
        </form>
        <div id="ownerEventList" class="grid" style="margin-top:18px"></div>`;
      const form = $("#eventCreateForm");
      form.onsubmit = async (event) => {
        event.preventDefault();
        const fields = new FormData(form);
        const gymId = String(fields.get("gym_id"));
        try {
          await post(`/events/owner/gyms/${encodeURIComponent(gymId)}`, {
            title: String(fields.get("title")).trim(),
            description: String(fields.get("description")).trim() || null,
            starts_at: new Date(String(fields.get("starts_at"))).toISOString(),
            ticket_capacity: Number(fields.get("ticket_capacity")),
            ticket_price: Number(fields.get("ticket_price")),
          });
          form.reset();
          toast("Event published.");
          await loadOwnerEvents(gyms);
          await renderEvents();
        } catch (error) {
          toast(error.message, true);
        }
      };
      await loadOwnerEvents(gyms);
      bindStaffCheckin(box);
    };

    function bindStaffCheckin(box) {
      const form = box.querySelector("#staffEventCheckin");
      if (!form) return;
      form.onsubmit = async (event) => {
        event.preventDefault();
        const fields = new FormData(form);
        const gymId = String(fields.get("gym_id"));
        const registrationId = String(fields.get("registration_id")).trim();
        try {
          await post(
            `/events/staff/gyms/${encodeURIComponent(gymId)}/registrations/${encodeURIComponent(registrationId)}/check-in`,
            {},
          );
          form.reset();
          toast("Ticket checked in.");
        } catch (error) {
          toast(error.message, true);
        }
      };
    }

    async function loadOwnerEvents(gyms) {
      const target = $("#ownerEventList");
      if (!target) return;
      const rows = (await Promise.all(gyms.map(async (gym) => {
        try {
          return (await getAuth(`/events/owner/gyms/${encodeURIComponent(gym.gym_id)}`))
            .map((event) => ({ ...event, gym_name: gym.name }));
        } catch {
          return [];
        }
      }))).flat();
      const registrationsByEvent = await Promise.all(rows.map(async (event) => {
        try {
          return [event.event_id, await getAuth(`/events/owner/events/${encodeURIComponent(event.event_id)}/registrations`)];
        } catch {
          return [event.event_id, []];
        }
      }));
      const byEvent = new Map(registrationsByEvent);
      target.innerHTML = rows.length ? rows.map((event) => `
        <article class="card">
          <h4>${esc(event.title)} · ${esc(event.gym_name)}</h4>
          <p>${esc(event.tickets_claimed)}/${esc(event.ticket_capacity)} claimed · ${money(event.ticket_price)}</p>
          ${(byEvent.get(event.event_id) || []).map((registration) => `
            <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;margin-top:8px">
              <span>${esc(registration.member_name)} · ${esc(registration.status)}</span>
              ${registration.status === "confirmed" && !registration.checked_in_at
                ? `<button class="btn ghost small" data-event-checkin="${esc(registration.registration_id)}">Check in</button>`
                : registration.checked_in_at ? `<span class="chip">Checked in</span>` : ""}
            </div>`).join("")}
        </article>`).join("") : `<div class="empty">No events created yet.</div>`;
      target.querySelectorAll("[data-event-checkin]").forEach((button) => {
        button.onclick = async () => {
          try {
            await post(`/events/owner/registrations/${encodeURIComponent(button.dataset.eventCheckin)}/check-in`, {});
            toast("Ticket checked in.");
            await loadOwnerEvents(gyms);
          } catch (error) {
            toast(error.message, true);
          }
        };
      });
    }

    await renderEvents();
    await renderOwnerTools();
  }

  routes["/events"] = eventsPage;
})();
