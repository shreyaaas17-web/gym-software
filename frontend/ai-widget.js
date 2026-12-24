/* Global IMPULSO AI coach launcher. The API remains authoritative for consent and scope. */
(() => {
  const widget = document.createElement("div");
  widget.id = "impulsoAiWidget";
  widget.innerHTML = `
    <button class="imp-ai-fab" id="impAiFab" type="button" aria-label="IMPULSO AI coach" title="IMPULSO AI coach"
      aria-controls="impAiPanel" aria-expanded="false">
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M12 2.8 14 9l6.2 2-6.2 2-2 6.2L10 13l-6.2-2L10 9l2-6.2Z"></path>
        <path d="m19 15 .9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9L19 15Z"></path>
      </svg>
    </button>
    <section class="imp-ai-panel" id="impAiPanel" role="dialog" aria-modal="false"
      aria-labelledby="impAiTitle" hidden>
      <header class="imp-ai-panel-head">
        <div>
          <h2 id="impAiTitle">IMPULSO · AI coach</h2>
          <span class="imp-ai-status" id="impAiStatus" data-state="off" role="status">AI off, consent needed</span>
        </div>
        <button class="imp-ai-close" id="impAiClose" type="button" aria-label="Close AI coach">×</button>
      </header>
      <div class="imp-ai-panel-controls">
        <label for="impAiMode">Mode</label>
        <select id="impAiMode" aria-label="AI coach mode">
          <option value="lobby">Lobby</option>
          <option value="kitchen">Kitchen</option>
          <option value="squat_rack">Squat rack</option>
          <option value="reception">Reception</option>
        </select>
        <label class="imp-ai-gym-wrap" id="impAiGymWrap" for="impAiGym" hidden>Gym
          <select id="impAiGym" aria-label="Choose an owned gym">
            <option value="">Choose a gym</option>
          </select>
        </label>
      </div>
      <p class="imp-ai-note" id="impAiNote">Sign in and enable AI data sharing to chat.</p>
      <a class="imp-ai-gate-link" id="impAiGateLink" href="#/login">Sign in</a>
      <div class="imp-ai-log" id="impAiLog" aria-live="polite" aria-relevant="additions"></div>
      <form class="imp-ai-composer" id="impAiForm">
        <textarea id="impAiInput" rows="2" maxlength="4000" aria-label="Message IMPULSO AI coach"
          placeholder="Ask IMPULSO a question" disabled required></textarea>
        <button type="submit" id="impAiSend" aria-label="Send message" disabled>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 11.5 21 3l-8.5 18-1.6-7.9L3 11.5Zm7.9 1.6L21 3"></path></svg>
        </button>
      </form>
    </section>`;
  document.body.appendChild(widget);

  const fab = widget.querySelector("#impAiFab");
  const panel = widget.querySelector("#impAiPanel");
  const closeButton = widget.querySelector("#impAiClose");
  const status = widget.querySelector("#impAiStatus");
  const note = widget.querySelector("#impAiNote");
  const gateLink = widget.querySelector("#impAiGateLink");
  const gymWrap = widget.querySelector("#impAiGymWrap");
  const gymSelect = widget.querySelector("#impAiGym");
  const modeSelect = widget.querySelector("#impAiMode");
  const log = widget.querySelector("#impAiLog");
  const form = widget.querySelector("#impAiForm");
  const input = widget.querySelector("#impAiInput");
  const sendButton = widget.querySelector("#impAiSend");
  let user = null;
  let conversationId = null;
  let ready = false;
  let pending = false;
  let prepared = false;
  let preparedToken = null;

  function setStatus(state) {
    status.dataset.state = state;
    status.textContent = state === "thinking"
      ? "Thinking…"
      : state === "idle" ? "Idle" : "AI off, consent needed";
  }

  function setNote(message, href) {
    note.textContent = message;
    gateLink.hidden = !href;
    if (href) {
      gateLink.href = href;
      gateLink.textContent = href === "#/login" ? "Sign in" : "Review fitness profile";
    }
  }

  function updateComposer() {
    const gymRequired = user?.role === "gym_owner";
    const hasGym = !gymRequired || Boolean(gymSelect.value);
    input.disabled = !ready || pending || !hasGym;
    sendButton.disabled = !ready || pending || !hasGym;
    if (gymRequired && ready && !hasGym) {
      setNote("Choose one of your gyms to start a scoped conversation.");
    }
  }

  function appendMessage(role, content) {
    if (typeof content !== "string" || !content.trim()) return;
    const item = document.createElement("article");
    item.className = `imp-ai-message ${role}`;
    const label = document.createElement("b");
    label.textContent = role === "assistant" ? "IMPULSO · AI coach" : "You";
    const body = document.createElement("p");
    body.textContent = content;
    item.append(label, body);
    log.appendChild(item);
    log.scrollTop = log.scrollHeight;
  }

  function appendError(message) {
    const item = document.createElement("p");
    item.className = "imp-ai-error";
    item.setAttribute("role", "alert");
    item.textContent = message;
    log.appendChild(item);
    log.scrollTop = log.scrollHeight;
  }

  async function prepare() {
    const token = store.access;
    if (prepared && token === preparedToken) return;
    prepared = true;
    preparedToken = token;
    ready = false;
    user = null;
    conversationId = null;
    log.replaceChildren();
    gymWrap.hidden = true;
    gymSelect.replaceChildren(new Option("Choose a gym", ""));
    setStatus("off");
    if (!store.access) {
      setNote("Sign in and enable AI data sharing to chat.", "#/login");
      updateComposer();
      return;
    }

    try {
      user = await api("/auth/me", { auth: true });
      if (user.role === "gym_user") {
        const [profile, aiStatus] = await Promise.all([
          api("/fitness/profile", { auth: true }),
          api("/fitness/ai/status", { auth: true }),
        ]);
        if (!profile?.ai_data_sharing_consent) {
          setNote("AI replies are off until you enable data sharing in your fitness profile.", "#/fitness");
          updateComposer();
          return;
        }
        if (!aiStatus.configured) {
          setNote("AI replies are unavailable because the AI service is not configured.");
          updateComposer();
          return;
        }
        ready = true;
        setStatus("idle");
        setNote("Your messages are sent only after you submit them.");
      } else if (user.role === "gym_owner") {
        const gyms = await api("/owner/gyms", { auth: true });
        gymSelect.replaceChildren(new Option("Choose a gym", ""));
        gyms.forEach((gym) => gymSelect.add(new Option(gym.name, gym.gym_id)));
        gymWrap.hidden = false;
        ready = gyms.length > 0;
        setStatus(ready ? "idle" : "off");
        setNote(ready ? "Choose one of your gyms to start a scoped conversation." : "No owned gyms are available for this conversation.");
      } else if (user.role === "admin" || user.role === "superadmin") {
        ready = true;
        setStatus("idle");
        setNote("Your messages are sent only after you submit them.");
      } else {
        setNote("IMPULSO AI coach is not enabled for this account.");
      }
    } catch (error) {
      const message = error instanceof Error ? error.message : "Unable to check AI coach availability.";
      setNote(message);
      if (user?.role === "gym_user" && /consent|fitness profile/i.test(message)) setNote(message, "#/fitness");
      else if (/sign in|session expired/i.test(message)) setNote(message, "#/login");
    }
    updateComposer();
  }

  fab.addEventListener("click", async () => {
    panel.hidden = false;
    fab.setAttribute("aria-expanded", "true");
    await prepare();
    input.focus();
  });

  function closePanel() {
    panel.hidden = true;
    fab.setAttribute("aria-expanded", "false");
    fab.focus();
  }

  closeButton.addEventListener("click", closePanel);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !panel.hidden) closePanel();
  });

  modeSelect.addEventListener("change", () => {
    conversationId = null;
    log.replaceChildren();
  });
  gymSelect.addEventListener("change", () => {
    conversationId = null;
    log.replaceChildren();
    if (user?.role === "gym_owner" && gymSelect.value) {
      ready = true;
      setStatus("idle");
      setNote("Conversation scoped to the selected gym.");
    } else if (user?.role === "gym_owner") {
      setStatus("off");
      setNote("Choose one of your gyms to start a scoped conversation.");
    }
    updateComposer();
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const content = input.value.trim();
    if (!content || !ready || pending) return;
    pending = true;
    setStatus("thinking");
    updateComposer();
    try {
      const body = {
        mode: modeSelect.value,
        content,
        conversation_id: conversationId,
      };
      if (user?.role === "gym_owner") body.gym_id = gymSelect.value;
      const result = await api("/fitness/chat", { method: "POST", auth: true, body });
      conversationId = result.conversation_id || null;
      appendMessage("user", result.user_message?.content);
      appendMessage("assistant", result.assistant_message?.content);
      if (!result.assistant_message?.content) {
        appendError("IMPULSO did not return a response. Please try again.");
      }
      input.value = "";
      setStatus("idle");
      setNote("");
    } catch (error) {
      const message = error instanceof Error ? error.message : "Unable to reach IMPULSO.";
      appendError(message);
      if (/consent|fitness profile|configured|not enabled/i.test(message)) {
        ready = false;
        setStatus("off");
        setNote(message, user?.role === "gym_user" && /consent|fitness profile/i.test(message) ? "#/fitness" : undefined);
      } else {
        setStatus("idle");
        setNote(message);
      }
    } finally {
      pending = false;
      updateComposer();
    }
  });
})();
