/* IMPULSO — single AI coach on the member Fitness page.
   One assistant with four modes (lobby, kitchen, squat_rack, reception), changing room backdrop,
   context, and allowed tools. Uses real API data and still placeholder assets from frontend/assets3d/. */
(() => {
  const ASSISTANT_NAME = "IMPULSO";
  const ASSISTANT_LABEL = "IMPULSO · AI coach";

  const MODES = {
    lobby: {
      label: "Lobby",
      short: "Search, offers & chat",
      icon: "fas fa-compass",
      roomImage: "assets3d/room-lobby.jpg",
      intro: "One AI coach for gym search, filters, offers, memberships, and everyday questions.",
      placeholder: "Ask IMPULSO (AI coach) anything",
      prompts: [
        "Which gyms in Kolhapur match my goals?",
        "Show me what offers I can use right now",
        "Plan a 20-minute routine I can do at home",
        "Explain progressive overload in simple terms",
      ],
    },
    kitchen: {
      label: "Kitchen",
      short: "Diet & meal prep",
      icon: "fas fa-utensils",
      roomImage: "assets3d/room-kitchen.jpg",
      intro: "Meal ideas, grocery lists, and healthy swaps shaped by your allergies and preferences.",
      placeholder: "Ask IMPULSO (AI coach) about meals or swaps",
      prompts: [
        "Suggest a vegetarian high-protein lunch",
        "Make a budget meal-prep list for three days",
        "Healthy Maharashtrian breakfast ideas",
        "Easy snacks before an evening workout",
      ],
    },
    squat_rack: {
      label: "Squat rack",
      short: "Training & history",
      icon: "fas fa-dumbbell",
      roomImage: "assets3d/room-squat-rack.jpg",
      intro: "Fitness planner, exercise explainer, saved plans, and workout history.",
      placeholder: "Ask IMPULSO (AI coach) about your routine or form",
      prompts: [
        "Shorten my plan to 45 minutes a session",
        "How do I progress my squats safely?",
        "Suggest a warm-up before leg day",
        "How much rest should I take between sets?",
      ],
    },
    reception: {
      label: "Reception",
      short: "Enquiries & support",
      icon: "fas fa-concierge-bell",
      roomImage: "assets3d/room-reception.jpg",
      intro: "Gym enquiries, renewals, invoices, cancellation questions, and support.",
      placeholder: "Ask IMPULSO (AI coach) about gyms, plans or support",
      prompts: [
        "How do I check in at a gym?",
        "How do renewals and cancellations work?",
        "Where do I find my invoices?",
        "How do I contact support?",
      ],
      links: [
        ["#/gyms", "Browse gyms", "fas fa-search"],
        ["#/offers", "View offers", "fas fa-fire"],
        ["#/map", "Open the map", "fas fa-map-marked-alt"],
        ["#/plans", "View plans", "fas fa-tags"],
        ["#/support", "Support", "fas fa-life-ring"],
      ],
    },
  };

  const LEGACY_TO_MODE = {
    general: "lobby",
    diet: "kitchen",
    fitness: "squat_rack",
    enquiries: "reception",
  };
  const ASSISTANTS = MODES;

  const state = {
    profile: null,
    aiStatus: null,
    plans: [],
    workoutHistory: [],
    conversations: [],
    exercises: [],
    assistant: "lobby",
    conversationId: null,
    messages: [],
    pending: false,
    loading: false,
    avatarGender: (() => {
      try { return localStorage.getItem("impulso_avatar_gender") === "female" ? "female" : "male"; }
      catch { return "male"; }
    })(),
    speakReplies: false,
    coachState: "idle",
  };

  function avatarSrc() {
    return state.avatarGender === "female"
      ? "assets3d/impulso-avatar-female.jpg"
      : "assets3d/impulso-avatar.jpg";
  }

  function setCoachState(next) {
    state.coachState = next;
    const pill = $("#impulsoCoachState");
    if (!pill) return;
    const labels = {
      idle: "Idle",
      listening: "Listening",
      thinking: "Thinking…",
      speaking: "Speaking",
      off: "AI off / consent needed",
    };
    pill.textContent = labels[next] || "Idle";
    pill.dataset.state = next;
  }

  function speakText(text) {
    if (!state.speakReplies || !("speechSynthesis" in window)) return;
    try {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(String(text || "").replace(/[*_`#]+/g, ""));
      utter.lang = "en-IN";
      utter.onstart = () => setCoachState("speaking");
      utter.onend = () => setCoachState(consented() && state.aiStatus?.configured ? "idle" : "off");
      utter.onerror = () => setCoachState(consented() && state.aiStatus?.configured ? "idle" : "off");
      window.speechSynthesis.speak(utter);
    } catch {
      /* speech optional */
    }
  }

  const $ = (selector, root = document) => root.querySelector(selector);
  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[char]));
  const listValue = (value) => (value || []).join(", ");
  const normalizeMode = (id) => {
    if (Object.prototype.hasOwnProperty.call(MODES, id)) return id;
    return LEGACY_TO_MODE[id] || "lobby";
  };
  const isAssistant = (id) => Object.prototype.hasOwnProperty.call(MODES, id) || Object.prototype.hasOwnProperty.call(LEGACY_TO_MODE, id);
  const consented = () => Boolean(state.profile?.ai_data_sharing_consent);
  const conversationsFor = (mode) => state.conversations.filter((c) => normalizeMode(c.mode || c.assistant) === mode);

  /* Replies: escape first, then add only paragraphs, lists, bold and inline code. */
  const inline = (text) => esc(text)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`\n]+)`/g, "<code>$1</code>");

  function renderWorkoutHistory() {
    const target = $("#workoutHistoryList");
    if (!target) return;
    target.innerHTML = state.workoutHistory.length
      ? state.workoutHistory.map((item) => `
        <article class="fitness-plan">
          <b>${esc(item.title)}</b>
          <p>${esc(item.experience_level)} · ${esc(item.duration_minutes)} min · ${new Date(item.completed_at).toLocaleString()}</p>
          ${item.notes ? `<p class="fitness-muted">${esc(item.notes)}</p>` : ""}
        </article>`).join("")
      : `<p class="fitness-muted">Completed sessions you log will appear here.</p>`;
  }

  function formatReply(text) {
    const itemPattern = /^\s*(?:[-*•]|\d+[.)])\s+/;
    return String(text ?? "")
      .trim()
      .split(/\n{2,}/)
      .map((block) => {
        const lines = block.split("\n").map((line) => line.trimEnd()).filter((line) => line.trim());
        if (!lines.length) return "";
        if (lines.every((line) => itemPattern.test(line))) {
          const tag = /^\s*\d+[.)]\s/.test(lines[0]) ? "ol" : "ul";
          return `<${tag}>${lines.map((line) => `<li>${inline(line.replace(itemPattern, ""))}</li>`).join("")}</${tag}>`;
        }
        return `<p>${lines.map((line) => inline(line)).join("<br>")}</p>`;
      })
      .join("");
  }

  function showBanner() {
    if (!state.aiStatus?.configured) {
      return `<div class="fitness-banner warning" role="status">
        <strong>${ASSISTANT_NAME} (AI coach) is turned off.</strong>
        Replies stay disabled until <code>AI_API_BASE_URL</code> and <code>AI_MODEL</code> are configured.
        No external AI service has been selected or contacted.
      </div>`;
    }
    return `<div class="fitness-banner success" role="status">
      <strong>${ASSISTANT_NAME} (AI coach) is ready.</strong>
      Your profile and messages are shared only after you turn on data sharing below.
    </div>`;
  }

  function renderProfile() {
    const profile = state.profile || {};
    return `
      <form class="fitness-form" id="fitnessProfileForm">
        <div class="fitness-grid">
          <label>Fitness goal
            <select name="goal">
              ${["general", "strength", "hypertrophy", "fat_loss", "endurance"].map((item) =>
                `<option value="${item}" ${(profile.goal || "general") === item ? "selected" : ""}>${item.replace("_", " ")}</option>`
              ).join("")}
            </select>
          </label>
          <label>Experience
            <select name="experience_level">
              ${["beginner", "intermediate", "advanced"].map((item) =>
                `<option value="${item}" ${(profile.experience_level || "beginner") === item ? "selected" : ""}>${item}</option>`
              ).join("")}
            </select>
          </label>
          <label>Training days per week
            <select name="days_per_week">
              ${[2, 3, 4, 5, 6].map((item) =>
                `<option value="${item}" ${(profile.days_per_week || 3) === item ? "selected" : ""}>${item}</option>`
              ).join("")}
            </select>
          </label>
          <label>Minutes per session
            <input name="session_minutes" type="number" min="20" max="120" step="5" value="${esc(profile.session_minutes || 60)}" required />
          </label>
          <label>Training location
            <select name="location">
              <option value="gym" ${(profile.location || "gym") === "gym" ? "selected" : ""}>Gym</option>
              <option value="home" ${profile.location === "home" ? "selected" : ""}>Home</option>
            </select>
          </label>
          <label>Available equipment
            <input name="equipment" value="${esc(listValue(profile.equipment))}" placeholder="Dumbbells, resistance bands" />
          </label>
        </div>
        <label>Injury areas to avoid (optional)
          <input name="injuries" value="${esc(listValue(profile.injuries))}" placeholder="knee, shoulder, lower_back, wrist, elbow" />
        </label>
        <label>Diet preferences (optional)
          <input name="dietary_preferences" value="${esc(listValue(profile.dietary_preferences))}" placeholder="vegetarian, Maharashtrian meals" />
        </label>
        <label>Food allergies (optional)
          <input name="allergies" value="${esc(listValue(profile.allergies))}" placeholder="List allergens separated by commas" />
        </label>
        <label class="check-row">
          <input name="ai_data_sharing_consent" type="checkbox" ${profile.ai_data_sharing_consent ? "checked" : ""} />
          <span>I consent to sending the profile preferences and prompts needed for AI responses to the configured AI endpoint. I can revoke this consent by unchecking and saving.</span>
        </label>
        <p class="fitness-note">We do not ask for age, weight, or medical diagnoses in this profile. AI suggestions are general information, not medical care.</p>
        <button class="btn small" type="submit">Save fitness profile</button>
      </form>`;
  }

  function renderPlan(plan) {
    const data = plan.plan_data || {};
    if (plan.plan_type === "diet") {
      const meals = (data.meals || []).map((meal) =>
        `<li><b>${esc(meal.meal)}</b>: ${(meal.options || []).map(esc).join(" · ")}</li>`
      ).join("");
      return `<article class="fitness-plan">
        <h4>${esc(plan.title)}</h4><p>${esc(data.summary)}</p>
        <ul>${meals}</ul>
        <p class="fitness-muted"><b>Hydration:</b> ${esc(data.hydration_tip)}</p>
        <p class="fitness-muted"><b>Safety:</b> ${esc(data.safety_note)}</p>
        <button class="btn ghost small" data-delete-plan="${esc(plan.plan_id)}">Delete plan</button>
      </article>`;
    }
    const weeks = (data.weeks || []).map((week) => {
      const sessions = (week.sessions || []).map((session) => {
        const exercises = (session.exercises || []).map((exercise) => {
          const label = exercise.name || exercise.exercise || exercise.id || "Exercise";
          const prescription = [exercise.sets && `${exercise.sets} sets`, exercise.reps && `${exercise.reps} reps`, exercise.load_kg && `${exercise.load_kg} kg`].filter(Boolean).join(" · ");
          return `<li>${esc(label)}${prescription ? ` — ${esc(prescription)}` : ""}</li>`;
        }).join("");
        return `<li><b>${esc(session.day)} · ${esc(session.name)}</b><ul>${exercises}</ul></li>`;
      }).join("");
      return `<details><summary>Week ${esc(week.week)}: ${esc(week.label)}</summary><ul>${sessions}</ul></details>`;
    }).join("");
    const summary = data.summary || {};
    return `<article class="fitness-plan">
      <h4>${esc(plan.title)}</h4>
      <p>${esc(summary.experience || "beginner")} · ${esc(summary.days_per_week)} days/week · ${esc(summary.session_minutes)} min/session · ${esc(summary.split)}</p>
      <details><summary>View four-week plan</summary>${weeks}</details>
      ${(data.notes || []).length ? `<p class="fitness-muted">${data.notes.map(esc).join(" ")}</p>` : ""}
      <p class="fitness-muted">${esc(data.disclaimer)}</p>
      <button class="btn ghost small" data-delete-plan="${esc(plan.plan_id)}">Delete plan</button>
    </article>`;
  }

  function renderPlans() {
    const target = $("#fitnessPlanList");
    if (!target) return;
    target.innerHTML = state.plans.length
      ? state.plans.map((plan) => renderPlan(plan)).join("")
      : `<p class="fitness-muted">Your generated plans will appear here.</p>`;
    target.querySelectorAll("[data-delete-plan]").forEach((button) => {
      button.onclick = async () => {
        try {
          await api(`/fitness/plans/${encodeURIComponent(button.dataset.deletePlan)}`, { method: "DELETE", auth: true });
          state.plans = state.plans.filter((plan) => plan.plan_id !== button.dataset.deletePlan);
          renderPlans();
          toast("Plan deleted");
        } catch (error) {
          toast(error.message, true);
        }
      };
    });
  }

  function bubble(message) {
    if (message.role === "user") {
      return `<div class="ai-msg user"><div class="ai-bubble">${esc(message.content).replace(/\n/g, "<br>")}</div></div>`;
    }
    return `<div class="ai-msg assistant"><span class="ai-avatar" aria-hidden="true"><i class="fas fa-bolt"></i></span><div class="ai-bubble ai-prose">${formatReply(message.content)}</div></div>`;
  }

  function typingRow() {
    return `<div class="ai-msg assistant" role="status"><span class="ai-avatar" aria-hidden="true"><i class="fas fa-bolt"></i></span><div class="ai-bubble ai-typing" aria-label="${ASSISTANT_NAME} AI coach is replying"><span></span><span></span><span></span></div></div>`;
  }

  function renderThread() {
    const log = $("#aiLog");
    if (!log) return;
    const meta = MODES[state.assistant] || MODES.lobby;
    if (state.loading) {
      log.innerHTML = `<p class="ai-status">Loading ${ASSISTANT_NAME} (AI coach) conversation…</p>`;
    } else if (state.messages.length) {
      log.innerHTML = state.messages.map((message) => bubble(message)).join("") + (state.pending ? typingRow() : "");
    } else if (state.pending) {
      log.innerHTML = typingRow();
    } else {
      log.innerHTML = `
        <div class="ai-empty">
          <span class="ai-empty-icon" aria-hidden="true"><i class="${meta.icon}"></i></span>
          <h3>${ASSISTANT_NAME} · ${esc(meta.label)}</h3>
          <p>${esc(meta.intro)}</p>
          <div class="ai-prompts">
            ${meta.prompts.map((prompt) => `<button type="button" class="ai-prompt" data-prompt="${esc(prompt)}"${consented() ? "" : " disabled"}>${esc(prompt)}</button>`).join("")}
          </div>
        </div>`;
      log.querySelectorAll("[data-prompt]").forEach((button) => {
        button.onclick = () => send(button.dataset.prompt);
      });
    }
    log.scrollTop = log.scrollHeight;
    updateComposer();
  }

  function updateComposer() {
    const input = $("#aiInput");
    const sendButton = $("#aiSend");
    const gate = $("#aiGate");
    if (!input || !sendButton || !gate) return;
    const ready = consented();
    input.disabled = !ready || state.pending;
    sendButton.disabled = !ready || state.pending;
    gate.hidden = ready;
    document.querySelectorAll("[data-assistant]").forEach((tab) => {
      tab.disabled = state.pending;
    });
    const newButton = $("#aiNew");
    if (newButton) newButton.disabled = state.pending;
    const deleteButton = $("#aiDelete");
    if (deleteButton) deleteButton.disabled = state.pending || !state.conversationId;
  }

  function renderRail() {
    const list = $("#aiRailList");
    if (!list) return;
    const items = conversationsFor(state.assistant);
    list.innerHTML = items.length
      ? items.map((c) => `<button type="button" class="ai-convo${c.conversation_id === state.conversationId ? " on" : ""}" data-convo="${esc(c.conversation_id)}" title="${esc(c.title)}"${state.pending ? " disabled" : ""}>${esc(c.title)}</button>`).join("")
      : `<p class="ai-rail-empty">No chats yet. Send a message to start one.</p>`;
    list.querySelectorAll("[data-convo]").forEach((button) => {
      button.onclick = () => openConversation(button.dataset.convo);
    });
  }

  function renderStage() {
    const meta = MODES[state.assistant] || MODES.lobby;
    const icon = $("#aiStageIcon");
    if (icon) icon.className = meta.icon;
    const title = $("#aiStageTitle");
    if (title) title.textContent = `${ASSISTANT_LABEL} · ${meta.label}`;
    const sub = $("#aiStageSub");
    if (sub) sub.textContent = meta.short;
    const input = $("#aiInput");
    if (input) input.placeholder = meta.placeholder;
  }

  function renderTools() {
    const target = $("#aiTools");
    if (!target) return;
    const ready = consented();
    const exercises = state.exercises.map((exercise) =>
      `<option value="${esc(exercise.exercise_id)}">${esc(exercise.name)} · ${esc(exercise.category)}</option>`
    ).join("");
    const tools = {
      lobby: `<nav class="ai-links" aria-label="Quick links">
          <a class="ai-link" href="#/gyms"><i class="fas fa-search" aria-hidden="true"></i>Browse gyms</a>
          <a class="ai-link" href="#/offers"><i class="fas fa-fire" aria-hidden="true"></i>View offers</a>
          <a class="ai-link" href="#/plans"><i class="fas fa-tags" aria-hidden="true"></i>Plans</a>
        </nav>`,
      kitchen: `<form id="aiDietForm" class="ai-tool-form">
          <span class="ai-tool-label">Meal plan builder</span>
          <div class="ai-tool-row">
            <input id="dietPreferences" maxlength="500" placeholder="Meal timing, foods you enjoy, or budget" aria-label="Meal preferences" />
            <button class="btn small" id="generateDiet" type="submit"${ready ? "" : " disabled"}><i class="fas fa-utensils" aria-hidden="true"></i> Create meal plan</button>
          </div>
          ${ready ? "" : `<p class="fitness-note">Turn on AI data sharing in your profile to let ${ASSISTANT_NAME} (AI coach) create meal plans.</p>`}
        </form>`,
      squat_rack: `<div class="ai-tool-row">
          <label>Plan level
            <select id="workoutLevel" aria-label="Workout plan level">
              ${["beginner", "intermediate", "advanced"].map((level) =>
                `<option value="${level}" ${level === (state.profile?.experience_level || "beginner") ? "selected" : ""}>${level}</option>`
              ).join("")}
            </select>
          </label>
          <button class="btn small" id="generateWorkout" type="button" title="Built by the workout planner. No AI call is needed."><i class="fas fa-dumbbell" aria-hidden="true"></i> Generate 4-week workout</button>
          <details class="ai-details">
            <summary>Explain an exercise</summary>
            <form id="exerciseGuideForm" class="ai-tool-form">
              <select id="exerciseSelect" required aria-label="Exercise">${exercises}</select>
              <div class="ai-tool-row">
                <input id="exerciseQuestion" maxlength="400" placeholder="Optional: what should I focus on?" aria-label="Question about this exercise" />
                <button class="btn ghost small" type="submit"><i class="fas fa-search" aria-hidden="true"></i> Explain</button>
              </div>
            </form>
            <div id="exerciseGuideResult" class="ai-guide"></div>
          </details>
        </div>`,
      reception: `<nav class="ai-links" aria-label="Quick links">${MODES.reception.links.map(([href, label, icon]) =>
        `<a class="ai-link" href="${href}"><i class="${icon}" aria-hidden="true"></i>${esc(label)}</a>`
      ).join("")}</nav>`,
    };
    target.innerHTML = tools[state.assistant] || "";
    bindTools();
  }

  function bindTools() {
    const workout = $("#generateWorkout");
    if (workout) {
      workout.onclick = async () => {
        workout.disabled = true;
        try {
          const plan = await api("/fitness/workouts", {
            method: "POST",
            body: { experience_level: $("#workoutLevel")?.value || state.profile?.experience_level || "beginner" },
            auth: true,
          });
          state.plans.unshift(plan);
          renderPlans();
          toast("Workout plan created");
        } catch (error) {
          toast(error.message, true);
        } finally {
          workout.disabled = false;
        }
      };
    }

    const diet = $("#aiDietForm");
    if (diet) {
      diet.onsubmit = async (event) => {
        event.preventDefault();
        const button = $("#generateDiet");
        button.disabled = true;
        try {
          const plan = await api("/fitness/diet-plans", {
            method: "POST",
            body: { additional_preferences: $("#dietPreferences").value.trim() },
            auth: true,
          });
          state.plans.unshift(plan);
          renderPlans();
          toast("Meal suggestions created");
        } catch (error) {
          toast(error.message, true);
        } finally {
          button.disabled = !consented();
        }
      };
    }

    const guide = $("#exerciseGuideForm");
    if (guide) {
      guide.onsubmit = async (event) => {
        event.preventDefault();
        const button = guide.querySelector("button[type='submit']");
        const exerciseId = $("#exerciseSelect").value;
        if (!exerciseId) {
          toast("No active exercises are available", true);
          return;
        }
        button.disabled = true;
        try {
          const result = await api(`/fitness/exercises/${encodeURIComponent(exerciseId)}/guide`, {
            method: "POST",
            body: { context: $("#exerciseQuestion").value.trim() },
            auth: true,
          });
          $("#exerciseGuideResult").innerHTML = `
            <h4>${esc(result.name)}</h4><p>${esc(result.overview)}</p>
            <h4>How to do it</h4><ol>${result.steps.map((step) => `<li>${esc(step)}</li>`).join("")}</ol>
            <h4>Common mistakes</h4><ul>${result.common_mistakes.map((item) => `<li>${esc(item)}</li>`).join("")}</ul>
            <h4>Modifications</h4><ul>${result.modifications.map((item) => `<li>${esc(item)}</li>`).join("")}</ul>
            <p class="fitness-muted"><b>Safety:</b> ${esc(result.safety_note)}</p>`;
        } catch (error) {
          toast(error.message, true);
        } finally {
          button.disabled = false;
        }
      };
    }
  }

  function shell() {
    const mode = MODES[state.assistant] || MODES.lobby;
    return `
      <section class="section ai-studio">
        <div class="impulso-hero-bar" id="impulsoRoomBackdrop" style="background-image: linear-gradient(120deg, rgba(21, 22, 24, 0.90), rgba(21, 22, 24, 0.72)), url('${mode.roomImage}');">
          <div class="impulso-avatar-wrap">
            <img id="impulsoAvatarImg" src="${avatarSrc()}" alt="IMPULSO — AI coach avatar placeholder" class="impulso-avatar-img" loading="eager" />
            <span class="impulso-avatar-badge">AI coach</span>
          </div>
          <div class="impulso-hero-copy">
            <h2>${ASSISTANT_NAME} <span class="impulso-role-tag">AI coach</span> <span id="impulsoCoachState" class="impulso-state-pill" data-state="${consented() && state.aiStatus?.configured ? "idle" : "off"}">${consented() && state.aiStatus?.configured ? "Idle" : "AI off / consent needed"}</span></h2>
            <p class="sub" style="margin:0 0 10px;color:#b8bec5">One AI coach across four modes: Lobby, Kitchen, Squat rack, and Reception. Your profile is shared only after you consent.</p>
            <div class="impulso-coach-controls">
              <label class="imp-inline-ctl">Avatar
                <select id="impulsoAvatarSelect" aria-label="IMPULSO avatar preference">
                  <option value="male"${state.avatarGender === "male" ? " selected" : ""}>Male (Avaturn placeholder)</option>
                  <option value="female"${state.avatarGender === "female" ? " selected" : ""}>Female (Avaturn placeholder)</option>
                </select>
              </label>
              <label class="imp-inline-ctl">
                <input type="checkbox" id="impulsoSpeakToggle"${state.speakReplies ? " checked" : ""} />
                <span>Speak replies (voice off by default)</span>
              </label>
            </div>
          </div>
        </div>
        ${showBanner()}
        <div class="ai-switch" role="group" aria-label="Choose an IMPULSO mode">
          ${Object.entries(MODES).map(([id, meta]) => `
            <button type="button" class="ai-tab" data-assistant="${id}" aria-pressed="false">
              <i class="${meta.icon}" aria-hidden="true"></i>
              <span><b>${esc(meta.label)}</b><small>${esc(meta.short)}</small></span>
            </button>`).join("")}
        </div>
        <div class="ai-workspace">
          <aside class="ai-rail" aria-label="Chats">
            <button type="button" class="btn small block" id="aiNew"><i class="fas fa-plus" aria-hidden="true"></i> New chat</button>
            <div id="aiRailList" class="ai-rail-list"></div>
            <button type="button" class="ai-danger" id="aiDelete" disabled>Delete this chat</button>
          </aside>
          <div class="ai-stage">
            <div class="ai-stage-head">
              <span class="ai-stage-icon" aria-hidden="true"><i id="aiStageIcon"></i></span>
              <div><h3 id="aiStageTitle"></h3><p id="aiStageSub"></p></div>
            </div>
            <div id="aiTools" class="ai-tools"></div>
            <div id="aiLog" class="ai-log" aria-live="polite"></div>
            <div id="aiGate" class="ai-gate" hidden>
              <span>Consent required: turn on AI data sharing in your profile to chat with ${ASSISTANT_NAME} (AI coach).</span>
              <button type="button" class="btn ghost small" id="aiGoProfile">Go to profile</button>
            </div>
            <form id="aiComposer" class="ai-composer">
              <textarea id="aiInput" rows="1" maxlength="4000" aria-label="Message IMPULSO AI coach" required></textarea>
              <button class="ai-send" id="aiSend" type="submit" aria-label="Send message to IMPULSO AI coach"><i class="fas fa-paper-plane" aria-hidden="true"></i></button>
            </form>
          </div>
        </div>
        <div class="ai-lower">
          <section class="card fitness-card">
            <h3>Saved plans</h3>
            <div id="fitnessPlanList" class="fitness-plan-list"></div>
          </section>
          <section class="card fitness-card">
            <h3>Workout history</h3>
            <form id="workoutHistoryForm" class="ai-tool-form">
              <label>Workout<input name="title" maxlength="160" minlength="2" required placeholder="e.g. Full body session"></label>
              <label>Level<select name="experience_level">
                ${["beginner", "intermediate", "advanced"].map((level) =>
                  `<option value="${level}" ${level === (state.profile?.experience_level || "beginner") ? "selected" : ""}>${level}</option>`
                ).join("")}
              </select></label>
              <label>Duration (minutes)<input name="duration_minutes" type="number" min="1" max="300" required value="45"></label>
              <label>Notes<textarea name="notes" maxlength="1000" rows="2"></textarea></label>
              <button class="btn small" type="submit">Log completed workout</button>
            </form>
            <div id="workoutHistoryList" class="fitness-plan-list"></div>
          </section>
          <section class="card fitness-card" id="aiProfile">
            <h3>Fitness profile</h3>
            ${renderProfile()}
            <p id="fitnessConsentNotice" class="fitness-note"></p>
          </section>
        </div>
      </section>`;
  }

  function setAssistant(rawId) {
    const id = normalizeMode(rawId);
    if (!Object.prototype.hasOwnProperty.call(MODES, id)) return;
    state.assistant = id;
    state.pending = false;
    state.loading = false;
    state.messages = [];
    state.conversationId = conversationsFor(id)[0]?.conversation_id || null;
    document.querySelectorAll("[data-assistant]").forEach((tab) => {
      tab.setAttribute("aria-pressed", String(tab.dataset.assistant === id));
    });
    const backdrop = $("#impulsoRoomBackdrop");
    if (backdrop && MODES[id]) {
      backdrop.style.backgroundImage = `linear-gradient(120deg, rgba(12, 24, 68, 0.88), rgba(15, 18, 28, 0.78)), url('${MODES[id].roomImage}')`;
    }
    renderStage();
    renderTools();
    renderRail();
    if (state.conversationId) {
      openConversation(state.conversationId);
    } else {
      renderThread();
    }
  }

  async function openConversation(conversationId) {
    state.conversationId = conversationId;
    state.messages = [];
    state.loading = true;
    renderRail();
    renderThread();
    try {
      const conversation = await api(`/fitness/conversations/${encodeURIComponent(conversationId)}`, { auth: true });
      if (state.conversationId !== conversationId) return;
      state.messages = conversation.messages || [];
    } catch (error) {
      toast(error.message, true);
    } finally {
      if (state.conversationId === conversationId) state.loading = false;
      renderRail();
      renderThread();
    }
  }

  async function send(rawText) {
    const content = String(rawText ?? "").trim();
    if (!content || state.pending) return false;
    if (!consented()) {
      toast("Turn on AI data sharing in your profile first", true);
      return false;
    }
    const assistant = state.assistant;
    const optimistic = { role: "user", content };
    let ok = false;
    state.pending = true;
    setCoachState("thinking");
    state.messages.push(optimistic);
    renderThread();
    try {
      const result = await api("/fitness/chat", {
        method: "POST",
        body: {
          mode: assistant,
          content,
          conversation_id: state.conversationId || null,
        },
        auth: true,
      });
      if (!state.conversationId) {
        state.conversations.unshift({
          conversation_id: result.conversation_id,
          title: result.title || content.slice(0, 120),
          assistant: result.mode,
          mode: result.mode,
        });
        state.conversationId = result.conversation_id;
      } else {
        touchConversation(result.conversation_id, content);
      }
      state.messages.push(result.assistant_message);
      speakText(result.assistant_message?.content || "");
      ok = true;
    } catch (error) {
      state.messages = state.messages.filter((message) => message !== optimistic);
      toast(error.message, true);
    } finally {
      state.pending = false;
      if (state.coachState === "thinking") {
        setCoachState(consented() && state.aiStatus?.configured ? "idle" : "off");
      }
      renderRail();
      renderThread();
    }
    return ok;
  }

  function touchConversation(conversationId, firstMessage) {
    const found = state.conversations.find((c) => c.conversation_id === conversationId);
    if (!found) return;
    if (found.title === "New conversation") found.title = firstMessage.slice(0, 120);
    state.conversations = [found, ...state.conversations.filter((c) => c !== found)];
  }

  async function deleteCurrent() {
    const id = state.conversationId;
    if (!id || state.pending) return;
    const ok = typeof window.impulsoConfirm === "function"
      ? await window.impulsoConfirm("Delete this chat with IMPULSO? This cannot be undone.", { title: "Delete chat", confirmLabel: "Delete", danger: true })
      : window.confirm("Delete this chat? This cannot be undone.");
    if (!ok) return;
    try {
      await api(`/fitness/conversations/${encodeURIComponent(id)}`, { method: "DELETE", auth: true });
      state.conversations = state.conversations.filter((c) => c.conversation_id !== id);
      toast("Chat deleted");
      state.conversationId = null;
      state.messages = [];
      const next = conversationsFor(state.assistant)[0];
      if (next) {
        openConversation(next.conversation_id);
      } else {
        renderRail();
        renderThread();
      }
    } catch (error) {
      toast(error.message, true);
    }
  }

  function newChat() {
    if (state.pending) return;
    state.conversationId = null;
    state.messages = [];
    renderRail();
    renderThread();
    $("#aiInput")?.focus();
  }

  function autosize(input) {
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 160)}px`;
  }

  function bindProfileForm() {
    $("#fitnessProfileForm").onsubmit = async (event) => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      const split = (value) => String(value || "").split(",").map((item) => item.trim()).filter(Boolean);
      const payload = {
        goal: form.get("goal"),
        experience_level: form.get("experience_level"),
        days_per_week: Number(form.get("days_per_week")),
        session_minutes: Number(form.get("session_minutes")),
        location: form.get("location"),
        equipment: split(form.get("equipment")),
        injuries: split(form.get("injuries")),
        dietary_preferences: split(form.get("dietary_preferences")),
        allergies: split(form.get("allergies")),
        ai_data_sharing_consent: form.get("ai_data_sharing_consent") === "on",
      };
      try {
        state.profile = await api("/fitness/profile", { method: "PUT", body: payload, auth: true });
        toast("Fitness profile saved");
        const notice = $("#fitnessConsentNotice");
        if (notice) {
          notice.textContent = state.profile.ai_data_sharing_consent
            ? "AI data-sharing consent is enabled."
            : "AI data-sharing consent is disabled.";
        }
        renderTools();
        renderThread();
      } catch (error) {
        toast(error.message, true);
      }
    };
  }

  function bindPage() {
    document.querySelectorAll("[data-assistant]").forEach((tab) => {
      tab.onclick = () => setAssistant(tab.dataset.assistant);
    });
    const input = $("#aiInput");
    input.addEventListener("input", () => {
      autosize(input);
      if (consented() && state.aiStatus?.configured && !state.pending) {
        setCoachState(input.value.trim() ? "listening" : "idle");
      }
    });
    const avatarSel = $("#impulsoAvatarSelect");
    if (avatarSel) {
      avatarSel.onchange = () => {
        state.avatarGender = avatarSel.value === "female" ? "female" : "male";
        try { localStorage.setItem("impulso_avatar_gender", state.avatarGender); } catch { /* ignore */ }
        const img = $("#impulsoAvatarImg");
        if (img) {
          img.onerror = () => { img.src = "assets3d/impulso-avatar.jpg"; };
          img.src = avatarSrc();
        }
      };
    }
    const speakToggle = $("#impulsoSpeakToggle");
    if (speakToggle) {
      speakToggle.onchange = () => {
        state.speakReplies = Boolean(speakToggle.checked);
        if (!state.speakReplies && "speechSynthesis" in window) window.speechSynthesis.cancel();
      };
    }
    input.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        $("#aiComposer").requestSubmit();
      }
    });
    $("#aiComposer").onsubmit = (event) => {
      event.preventDefault();
      const content = input.value.trim();
      if (!content) return;
      input.value = "";
      autosize(input);
      send(content).then((ok) => {
        if (!ok && !input.value) input.value = content;
      });
    };
    $("#aiNew").onclick = newChat;
    $("#aiDelete").onclick = deleteCurrent;
    $("#aiGoProfile").onclick = () => $("#aiProfile").scrollIntoView({ behavior: "smooth", block: "start" });
    bindProfileForm();
    const historyForm = $("#workoutHistoryForm");
    historyForm.onsubmit = async (event) => {
      event.preventDefault();
      const form = new FormData(historyForm);
      const button = historyForm.querySelector("button[type='submit']");
      button.disabled = true;
      try {
        const item = await api("/fitness/workout-history", {
          method: "POST",
          body: {
            title: String(form.get("title")).trim(),
            experience_level: form.get("experience_level"),
            duration_minutes: Number(form.get("duration_minutes")),
            notes: String(form.get("notes") || "").trim() || null,
          },
          auth: true,
        });
        state.workoutHistory.unshift(item);
        renderWorkoutHistory();
        historyForm.reset();
        historyForm.elements.duration_minutes.value = "45";
        toast("Workout added to your history");
      } catch (error) {
        toast(error.message, true);
      } finally {
        button.disabled = false;
      }
    };
  }

  window.fitnessPage = async function fitnessPage() {
    if (!store.access) {
      location.hash = "#/login";
      return;
    }
    app.innerHTML = `<section class="section"><div class="loader">Loading ${ASSISTANT_NAME} (AI coach)…</div></section>`;
    try {
      const [user, profile, aiStatus, plans, conversations, exercises, workoutHistory] = await Promise.all([
        api("/auth/me", { auth: true }),
        api("/fitness/profile", { auth: true }),
        api("/fitness/ai/status", { auth: true }),
        api("/fitness/plans?limit=30", { auth: true }),
        api("/fitness/conversations?limit=100", { auth: true }),
        api("/fitness/exercises?limit=200", { auth: true }),
        api("/fitness/workout-history?limit=30", { auth: true }),
      ]);
      if (user.role !== "gym_user") {
        app.innerHTML = `<section class="section"><div class="empty">${ASSISTANT_NAME} (AI coach) on this page is for member accounts.</div></section>`;
        return;
      }
      Object.assign(state, { profile, aiStatus, plans, conversations, exercises, workoutHistory });
      const requested = window.impulsoAssistant;
      window.impulsoAssistant = null;
      app.innerHTML = shell();
      bindPage();
      renderPlans();
      renderWorkoutHistory();
      setAssistant(isAssistant(requested) ? requested : state.assistant);
    } catch (error) {
      app.innerHTML = `<section class="section"><div class="empty">${esc(error.message)}</div></section>`;
    }
  };
})();
