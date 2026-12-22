/* All-features explorer: builds one form per API endpoint from /openapi.json */
async function features() {
  app.innerHTML = `<section class="section"><h2>All features</h2>
    <p class="sub">Open a function, fill in the fields and run it. Sign in first for protected ones.</p>
    <input id="fq" placeholder="Filter (e.g. gym, admin, message)" style="width:100%;padding:10px;margin-bottom:16px">
    <div id="fl">Loading…</div></section>`;
  let spec;
  try { spec = await (await fetch(API + "/openapi.json")).json(); }
  catch { $("#fl").textContent = "Cannot reach the backend."; return; }

  const resolve = (s) => (s && s.$ref ? spec.components.schemas[s.$ref.split("/").pop()] : s) || {};
  const sample = (s, depth = 0) => {
    s = resolve(s);
    if (s.anyOf) s = resolve(s.anyOf.find((x) => x.type !== "null"));
    if (s.enum) return s.enum[0];
    if (s.properties && depth < 3) return Object.fromEntries(Object.entries(s.properties).map(([k, v]) => [k, sample(v, depth + 1)]));
    return { integer: 0, number: 0, boolean: false, array: [], object: {} }[s.type] ?? "";
  };

  const groups = {};
  for (const [path, methods] of Object.entries(spec.paths)) {
    if (path.startsWith("/ws/")) continue;
    for (const [method, op] of Object.entries(methods)) (groups[op.tags?.[0] || "Other"] ||= []).push({ path, method: method.toUpperCase(), op });
  }

  const box = "width:100%;padding:8px;margin:4px 0";
  $("#fl").innerHTML = Object.entries(groups).map(([tag, list]) => `<div class="fgroup"><h3 style="margin:22px 0 8px">${esc(tag)}</h3>${list.map(({ path, method, op }) => {
    const content = op.requestBody?.content || {};
    const form = content["multipart/form-data"] || content["application/x-www-form-urlencoded"];
    const params = (op.parameters || []).filter((p) => p.in === "path" || p.in === "query").map((p) =>
      `<input data-in="${p.in}" name="${esc(p.name)}" placeholder="${esc(p.name)}${p.required ? " *" : ""}" style="${box}">`).join("");
    const fields = form ? Object.entries(resolve(form.schema).properties || {}).map(([k, v]) => {
      const file = JSON.stringify(v).match(/binary|contentMediaType/);
      return `<label>${esc(k)} <input data-in="form" name="${esc(k)}" type="${file ? "file" : "text"}" style="${box}"></label>`;
    }).join("") : "";
    const json = content["application/json"] ? `<textarea rows="6" style="${box};font-family:monospace">${esc(JSON.stringify(sample(content["application/json"].schema), null, 2))}</textarea>` : "";
    return `<details class="card" style="margin-bottom:8px" data-path="${esc(path)}" data-method="${method}" data-enc="${content["multipart/form-data"] ? "multipart" : "urlencoded"}">
      <summary><b>${method}</b> ${esc(op.summary || path)} <small>${esc(path)}</small></summary>
      ${params}${fields}${json}<button class="btn small">Run</button>
      <pre style="white-space:pre-wrap;overflow:auto;max-height:300px"></pre></details>`;
  }).join("")}</div>`).join("");

  $("#fq").oninput = (e) => {
    const q = e.target.value.toLowerCase();
    document.querySelectorAll("#fl details").forEach((d) => (d.style.display = d.querySelector("summary").textContent.toLowerCase().includes(q) ? "" : "none"));
  };

  document.querySelectorAll("#fl details button").forEach((btn) => (btn.onclick = async () => {
    const d = btn.closest("details"), out = d.querySelector("pre"), method = d.dataset.method;
    if (method !== "GET" && !(await window.impulsoConfirm(method + " can change real data. Continue?", {
      title: "Confirm API request",
      confirmLabel: "Continue",
      danger: true,
    }))) return;
    let path = d.dataset.path;
    const query = new URLSearchParams(), headers = {};
    let body, form;
    d.querySelectorAll("[data-in]").forEach((i) => {
      const value = i.type === "file" ? i.files[0] : i.value.trim();
      if (!value) return;
      if (i.dataset.in === "path") path = path.replace(`{${i.name}}`, encodeURIComponent(value));
      else if (i.dataset.in === "query") query.set(i.name, value);
      else (form ||= d.dataset.enc === "multipart" ? new FormData() : new URLSearchParams()).append(i.name, value);
    });
    const text = d.querySelector("textarea");
    if (text) { headers["Content-Type"] = "application/json"; body = text.value; }
    if (form) body = form;
    out.textContent = "Running…";
    try {
      if (store.access) await api("/auth/me", { auth: true }).catch(() => {}); // refreshes an expired token
      if (store.access) headers.Authorization = "Bearer " + store.access;
      const res = await fetch(API + path + (query.size ? "?" + query : ""), { method, headers, body });
      const raw = await res.text();
      let shown = raw;
      try { shown = JSON.stringify(JSON.parse(raw), null, 2); } catch {}
      out.textContent = res.status + " " + res.statusText + "\n" + shown;
    } catch (e) { out.textContent = e.message; }
  }));
}

routes["/features"] = features;
router();
