/* =========================================================================
   IMPULSO 3D Engine (fx3d.js)
   Zero-dependency, CSP-safe 3D Canvas hero sculpture, gyroscope rings,
   interactive 3D tilt + holographic glare cards, New Year 2027 countdown,
   festive ambient snow/confetti layer, and promo-copy micro-bursts.
   ========================================================================= */
(() => {
  const prefersReduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const state = {
    fxOn: localStorage.getItem("impulso_fx") !== "0" && !prefersReduced,
    snowCanvas: null,
    heroRaf: null,
    snowRaf: null,
    countdownTimer: null,
    revealObs: null,
    mouse: { x: 0, y: 0, tx: 0, ty: 0 },
  };

  /* ---------------- Helpers ---------------- */
  const rotX = (p, a) => {
    const c = Math.cos(a), s = Math.sin(a);
    return [p[0], p[1] * c - p[2] * s, p[1] * s + p[2] * c];
  };
  const rotY = (p, a) => {
    const c = Math.cos(a), s = Math.sin(a);
    return [p[0] * c + p[2] * s, p[1], -p[0] * s + p[2] * c];
  };
  const rotZ = (p, a) => {
    const c = Math.cos(a), s = Math.sin(a);
    return [p[0] * c - p[1] * s, p[0] * s + p[1] * c, p[2]];
  };

  /* ---------------- Build 3D Barbell / Dumbbell Geometry ---------------- */
  function buildCylinderRing(x0, x1, radius, segs, color, stroke) {
    const faces = [];
    for (let i = 0; i < segs; i++) {
      const a0 = (i / segs) * Math.PI * 2;
      const a1 = ((i + 1) / segs) * Math.PI * 2;
      const y0 = Math.cos(a0) * radius, z0 = Math.sin(a0) * radius;
      const y1 = Math.cos(a1) * radius, z1 = Math.sin(a1) * radius;
      // side quad
      faces.push({ pts: [[x0, y0, z0], [x1, y0, z0], [x1, y1, z1], [x0, y1, z1]], color, stroke });
      // outer caps
      faces.push({ pts: [[x0, 0, 0], [x0, y1, z1], [x0, y0, z0]], color, stroke, cap: -1 });
      faces.push({ pts: [[x1, 0, 0], [x1, y0, z0], [x1, y1, z1]], color, stroke, cap: 1 });
    }
    return faces;
  }

  function buildBarbell() {
    const faces = [];
    // Chrome center bar
    faces.push(...buildCylinderRing(-1.65, 1.65, 0.13, 12, "#dbe4ff", "rgba(255,255,255,0.22)"));
    // Knurled grip collars
    faces.push(...buildCylinderRing(-0.55, 0.55, 0.16, 12, "#7f8fa6", "rgba(255,255,255,0.25)"));
    // Inner collars
    faces.push(...buildCylinderRing(-0.98, -0.84, 0.30, 14, "#00f0ff", "rgba(0,240,255,0.45)"));
    faces.push(...buildCylinderRing(0.84, 0.98, 0.30, 14, "#00f0ff", "rgba(0,240,255,0.45)"));
    // Inner heavy crimson plates
    faces.push(...buildCylinderRing(-1.26, -1.00, 0.92, 16, "#c80036", "rgba(255,100,130,0.45)"));
    faces.push(...buildCylinderRing(1.00, 1.26, 0.92, 16, "#c80036", "rgba(255,100,130,0.45)"));
    // Mid dark navy bumper plates
    faces.push(...buildCylinderRing(-1.50, -1.29, 0.72, 14, "#152357", "rgba(0,240,255,0.28)"));
    faces.push(...buildCylinderRing(1.29, 1.50, 0.72, 14, "#152357", "rgba(0,240,255,0.28)"));
    // Outer gold festive cap plates
    faces.push(...buildCylinderRing(-1.62, -1.51, 0.44, 12, "#ffd166", "rgba(255,245,200,0.5)"));
    faces.push(...buildCylinderRing(1.51, 1.62, 0.44, 12, "#ffd166", "rgba(255,245,200,0.5)"));
    return faces;
  }

  function buildOctahedron(scale) {
    const v = [
      [scale, 0, 0], [-scale, 0, 0],
      [0, scale * 1.25, 0], [0, -scale * 1.25, 0],
      [0, 0, scale], [0, 0, -scale],
    ];
    const idx = [
      [2, 0, 4], [2, 4, 1], [2, 1, 5], [2, 5, 0],
      [3, 4, 0], [3, 1, 4], [3, 5, 1], [3, 0, 5],
    ];
    return idx.map(([a, b, c]) => [v[a], v[b], v[c]]);
  }

  function shadeHex(hex, factor) {
    const h = hex.replace("#", "");
    const r = Math.min(255, Math.max(0, Math.round(parseInt(h.slice(0, 2), 16) * factor)));
    const g = Math.min(255, Math.max(0, Math.round(parseInt(h.slice(2, 4), 16) * factor)));
    const b = Math.min(255, Math.max(0, Math.round(parseInt(h.slice(4, 6), 16) * factor)));
    return `rgb(${r},${g},${b})`;
  }

  /* ---------------- Hero 3D Canvas ---------------- */
  function initHeroCanvas(canvas) {
    if (!canvas) return;
    if (state.heroRaf) cancelAnimationFrame(state.heroRaf);
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const barbell = buildBarbell();
    const octa = buildOctahedron(0.28);
    const orbiters = Array.from({ length: 6 }, (_, i) => ({
      angle: (i / 6) * Math.PI * 2,
      radius: 2.35 + (i % 2) * 0.48,
      yOff: Math.sin(i * 1.7) * 0.85,
      speed: 0.45 + (i % 3) * 0.14,
      color: ["#ff1e56", "#00f0ff", "#ffd166"][i % 3],
      size: 0.72 + (i % 3) * 0.25,
    }));
    const sparks = Array.from({ length: 54 }, () => ({
      x: (Math.random() - 0.5) * 7.5,
      y: (Math.random() - 0.5) * 5.2,
      z: (Math.random() - 0.5) * 5.0,
      r: 0.8 + Math.random() * 2.1,
      speed: 0.004 + Math.random() * 0.011,
      hue: Math.random() < 0.35 ? "#ffd166" : (Math.random() < 0.5 ? "#00f0ff" : "#ffffff"),
      twinkle: Math.random() * Math.PI * 2,
    }));

    let W = 0, H = 0, dpr = 1;
    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      W = Math.max(260, Math.round(rect.width));
      H = Math.max(260, Math.round(rect.height));
      canvas.width = W * dpr;
      canvas.height = H * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(resize) : null;
    if (ro) ro.observe(canvas);

    const project = (p, fov, dist, cx, cy) => {
      const s = fov / (dist + p[2]);
      return [cx + p[0] * s, cy - p[1] * s, p[2], s];
    };

    const drawRing = (t, r, tiltX, tiltZ, color, alpha, dashed, cx, cy, fov, dist) => {
      ctx.save();
      ctx.beginPath();
      if (dashed) ctx.setLineDash([8, 9]);
      const steps = 72;
      for (let i = 0; i <= steps; i++) {
        const a = (i / steps) * Math.PI * 2;
        let p = [Math.cos(a) * r, 0, Math.sin(a) * r];
        p = rotX(p, tiltX);
        p = rotZ(p, tiltZ);
        p = rotY(p, t * 0.28 + state.mouse.x * 0.35);
        p = rotX(p, state.mouse.y * 0.25);
        const [x, y] = project(p, fov, dist, cx, cy);
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.strokeStyle = color;
      ctx.globalAlpha = alpha;
      ctx.lineWidth = dashed ? 1.5 : 2.2;
      ctx.stroke();
      ctx.restore();
    };

    let t = 0;
    const drawFrame = () => {
      if (!canvas.isConnected) {
        if (ro) ro.disconnect();
        return;
      }
      ctx.clearRect(0, 0, W, H);
      state.mouse.x += (state.mouse.tx - state.mouse.x) * 0.06;
      state.mouse.y += (state.mouse.ty - state.mouse.y) * 0.06;

      const cx = W * 0.5;
      const cy = H * 0.5;
      const minDim = Math.min(W, H);
      const fov = minDim * 1.12;
      const dist = 6.2;

      // Ambient radial glow behind sculpture
      const grad = ctx.createRadialGradient(cx, cy, minDim * 0.04, cx, cy, minDim * 0.52);
      grad.addColorStop(0, "rgba(255, 30, 86, 0.38)");
      grad.addColorStop(0.45, "rgba(0, 240, 255, 0.14)");
      grad.addColorStop(1, "rgba(12, 24, 68, 0)");
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, W, H);

      // Orbit rings
      drawRing(t, 2.35, 0.55, 0.28, "#00f0ff", 0.58, false, cx, cy, fov, dist);
      drawRing(-t * 0.8, 2.75, -0.48, -0.35, "#ff1e56", 0.52, true, cx, cy, fov, dist);
      drawRing(t * 0.5, 3.05, 0.92, -0.18, "#ffd166", 0.34, false, cx, cy, fov, dist);

      // Spark particles
      sparks.forEach((sp) => {
        sp.y -= sp.speed;
        if (sp.y < -2.6) sp.y = 2.6;
        const p = rotY([sp.x, sp.y, sp.z], t * 0.12 + state.mouse.x * 0.2);
        const [sx, sy, , scale] = project(p, fov, dist, cx, cy);
        const alpha = 0.28 + 0.55 * (0.5 + 0.5 * Math.sin(t * 2.5 + sp.twinkle));
        ctx.save();
        ctx.globalAlpha = alpha;
        ctx.fillStyle = sp.hue;
        ctx.beginPath();
        ctx.arc(sx, sy, Math.max(0.8, sp.r * scale * 0.011), 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      });

      // Collect all 3D faces for painter's sort
      const drawList = [];
      const bob = Math.sin(t * 1.6) * 0.16;
      const rx = 0.38 + Math.sin(t * 0.7) * 0.18 + state.mouse.y * 0.35;
      const ry = t * 0.55 + state.mouse.x * 0.65;
      const rz = -0.32 + Math.cos(t * 0.6) * 0.08;
      const light = [0.45, 0.72, -0.52];
      const lLen = Math.hypot(...light);
      const lx = light[0] / lLen, ly = light[1] / lLen, lz = light[2] / lLen;

      barbell.forEach((f) => {
        const tp = f.pts.map((pt) => {
          let p = rotZ(rotY(rotX(pt, rx), ry), rz);
          return [p[0], p[1] + bob, p[2]];
        });
        const a = tp[0], b = tp[1], c = tp[2];
        const ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2];
        const vx = c[0] - a[0], vy = c[1] - a[1], vz = c[2] - a[2];
        const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
        const nLen = Math.hypot(nx, ny, nz) || 1;
        const dot = (nx * lx + ny * ly + nz * lz) / nLen;
        const shade = 0.42 + Math.max(0, dot) * 0.85;
        const zAvg = tp.reduce((s, p) => s + p[2], 0) / tp.length;
        drawList.push({
          pts: tp.map((p) => project(p, fov, dist, cx, cy)),
          z: zAvg,
          fill: shadeHex(f.color, shade),
          stroke: f.stroke,
          lw: 0.7,
        });
      });

      // Floating 3D diamond octahedrons
      orbiters.forEach((orb, idx) => {
        const ang = orb.angle + t * orb.speed;
        const ox = Math.cos(ang) * orb.radius;
        const oy = orb.yOff + Math.sin(t * 1.9 + idx) * 0.2;
        const oz = Math.sin(ang) * orb.radius * 0.8;
        octa.forEach((tri) => {
          const tp = tri.map((pt) => {
            const p = rotY(rotX([pt[0] * orb.size, pt[1] * orb.size, pt[2] * orb.size], t * 1.4 + idx), t * 1.1);
            return [p[0] + ox, p[1] + oy, p[2] + oz];
          });
          const zAvg = tp.reduce((s, p) => s + p[2], 0) / tp.length;
          const a = tp[0], b = tp[1], c = tp[2];
          const nx = (b[1] - a[1]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[1] - a[1]);
          const ny = (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2]);
          const nz = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
          const nLen = Math.hypot(nx, ny, nz) || 1;
          const shade = 0.5 + Math.max(0, (nx * lx + ny * ly + nz * lz) / nLen) * 0.9;
          drawList.push({
            pts: tp.map((p) => project(p, fov, dist, cx, cy)),
            z: zAvg,
            fill: shadeHex(orb.color, shade),
            stroke: "rgba(255,255,255,0.45)",
            lw: 0.75,
          });
        });
      });

      drawList.sort((a, b) => b.z - a.z);
      drawList.forEach((face) => {
        ctx.beginPath();
        face.pts.forEach(([x, y], i) => (i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
        ctx.closePath();
        ctx.fillStyle = face.fill;
        ctx.fill();
        if (face.stroke) {
          ctx.strokeStyle = face.stroke;
          ctx.lineWidth = face.lw;
          ctx.stroke();
        }
      });

      if (state.fxOn && !document.hidden) {
        t += 0.016;
        state.heroRaf = requestAnimationFrame(drawFrame);
      } else {
        state.heroRaf = null;
      }
    };

    drawFrame();
  }

  /* ---------------- Ambient Festive Snow & Gold Sparks Layer ---------------- */
  function initSnowLayer() {
    let canvas = document.getElementById("impulsoSnowCanvas");
    if (!canvas) {
      canvas = document.createElement("canvas");
      canvas.id = "impulsoSnowCanvas";
      canvas.setAttribute("aria-hidden", "true");
      document.body.appendChild(canvas);
    }
    state.snowCanvas = canvas;
    canvas.style.display = state.fxOn ? "block" : "none";
    if (!state.fxOn) return;

    const ctx = canvas.getContext("2d");
    let W = window.innerWidth, H = window.innerHeight;
    const resize = () => {
      W = canvas.width = window.innerWidth;
      H = canvas.height = window.innerHeight;
    };
    resize();
    window.addEventListener("resize", resize, { passive: true });

    const count = Math.min(48, Math.max(20, Math.floor(W / 32)));
    const flakes = Array.from({ length: count }, () => ({
      x: Math.random() * W,
      y: Math.random() * H,
      r: 1 + Math.random() * 2.4,
      vy: 0.35 + Math.random() * 0.85,
      vx: (Math.random() - 0.5) * 0.4,
      phase: Math.random() * Math.PI * 2,
      kind: Math.random() < 0.25 ? "gold" : (Math.random() < 0.2 ? "crimson" : "snow"),
    }));

    if (state.snowRaf) cancelAnimationFrame(state.snowRaf);
    const loop = () => {
      if (!state.fxOn) {
        ctx.clearRect(0, 0, W, H);
        state.snowRaf = null;
        return;
      }
      if (!document.hidden) {
        ctx.clearRect(0, 0, W, H);
        flakes.forEach((f) => {
          f.phase += 0.015;
          f.y += f.vy;
          f.x += f.vx + Math.sin(f.phase) * 0.28;
          if (f.y > H + 10) { f.y = -10; f.x = Math.random() * W; }
          if (f.x < -10) f.x = W + 10;
          if (f.x > W + 10) f.x = -10;
          ctx.beginPath();
          ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
          ctx.fillStyle = f.kind === "gold"
            ? "rgba(255, 209, 102, 0.52)"
            : f.kind === "crimson"
              ? "rgba(255, 45, 98, 0.36)"
              : "rgba(255, 255, 255, 0.44)";
          ctx.fill();
        });
      }
      state.snowRaf = requestAnimationFrame(loop);
    };
    loop();
  }

  /* ---------------- 3D Tilt + Holographic Glare Delegation ---------------- */
  const TILT_SELECTOR = ".tilt-3d, .gym-card, .offer-card, .plan, .fx3d-feat-card, .dx-stat, .ai-tile";

  function bindGlobalMotion() {
    if (bindGlobalMotion._done) return;
    bindGlobalMotion._done = true;

    document.addEventListener("pointermove", (e) => {
      // Hero parallax normalized coordinates
      state.mouse.tx = (e.clientX / window.innerWidth - 0.5) * 2;
      state.mouse.ty = (e.clientY / window.innerHeight - 0.5) * 2;

      if (!state.fxOn || e.pointerType === "touch") return;
      const card = e.target.closest(TILT_SELECTOR);
      if (!card) return;
      const r = card.getBoundingClientRect();
      if (!r.width || !r.height) return;
      const px = (e.clientX - r.left) / r.width;
      const py = (e.clientY - r.top) / r.height;
      const rx = (0.5 - py) * 10;
      const ry = (px - 0.5) * 12;
      card.style.setProperty("--rx", `${rx.toFixed(2)}deg`);
      card.style.setProperty("--ry", `${ry.toFixed(2)}deg`);
      card.style.setProperty("--mx", `${(px * 100).toFixed(1)}%`);
      card.style.setProperty("--my", `${(py * 100).toFixed(1)}%`);
      card.classList.add("is-tilting");
    }, { passive: true });

    document.addEventListener("pointerout", (e) => {
      const card = e.target.closest(TILT_SELECTOR);
      if (!card) return;
      if (e.relatedTarget && card.contains(e.relatedTarget)) return;
      card.classList.remove("is-tilting");
      card.style.removeProperty("--rx");
      card.style.removeProperty("--ry");
    }, { passive: true });
  }

  /* ---------------- Scroll 3D Reveal Observer ---------------- */
  function observeReveals() {
    const items = document.querySelectorAll(".reveal-3d:not(.is-in)");
    if (!items.length) return;
    if (!("IntersectionObserver" in window) || !state.fxOn) {
      items.forEach((el) => el.classList.add("is-in"));
      return;
    }
    if (!state.revealObs) {
      state.revealObs = new IntersectionObserver((entries) => {
        entries.forEach((en) => {
          if (en.isIntersecting) {
            en.target.classList.add("is-in");
            state.revealObs.unobserve(en.target);
          }
        });
      }, { threshold: 0.12 });
    }
    items.forEach((el) => state.revealObs.observe(el));
  }

  /* ---------------- New Year 2027 Live Countdown ---------------- */
  function startCountdown() {
    if (state.countdownTimer) clearInterval(state.countdownTimer);
    const update = () => {
      const nodes = document.querySelectorAll("[data-ny-countdown]");
      if (!nodes.length) return;
      const target = new Date("2027-01-01T00:00:00+05:30").getTime();
      const now = Date.now();
      const diff = Math.max(0, target - now);
      const d = Math.floor(diff / 86400000);
      const h = Math.floor((diff % 86400000) / 3600000);
      const m = Math.floor((diff % 3600000) / 60000);
      const s = Math.floor((diff % 60000) / 1000);
      const pad = (n) => String(n).padStart(2, "0");
      nodes.forEach((el) => {
        el.innerHTML = diff > 0
          ? `<span class="cd-box"><b>${pad(d)}</b><small>D</small></span><span class="cd-sep">:</span>` +
            `<span class="cd-box"><b>${pad(h)}</b><small>H</small></span><span class="cd-sep">:</span>` +
            `<span class="cd-box"><b>${pad(m)}</b><small>M</small></span><span class="cd-sep">:</span>` +
            `<span class="cd-box"><b>${pad(s)}</b><small>S</small></span>`
          : `<span class="cd-live">HAPPY 2027!</span>`;
      });
    };
    update();
    state.countdownTimer = setInterval(update, 1000);
  }

  /* ---------------- Confetti Burst on Offer Copy ---------------- */
  function confettiBurst(x, y) {
    if (!state.fxOn) return;
    const colors = ["#ff1e56", "#00f0ff", "#ffd166", "#39ff14", "#ffffff"];
    for (let i = 0; i < 18; i++) {
      const el = document.createElement("span");
      el.className = "fx-burst-dot";
      const ang = (i / 18) * Math.PI * 2 + (Math.random() - 0.5) * 0.3;
      const dist = 36 + Math.random() * 58;
      el.style.left = `${x}px`;
      el.style.top = `${y}px`;
      el.style.background = colors[i % colors.length];
      el.style.setProperty("--dx", `${(Math.cos(ang) * dist).toFixed(1)}px`);
      el.style.setProperty("--dy", `${(Math.sin(ang) * dist - 14).toFixed(1)}px`);
      document.body.appendChild(el);
      setTimeout(() => el.remove(), 750);
    }
  }

  async function copyCode(code, anchorEl) {
    const clean = String(code || "").trim();
    if (!clean) return;
    try {
      await navigator.clipboard.writeText(clean);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = clean;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand("copy"); } catch {}
      ta.remove();
    }
    if (anchorEl) {
      const r = anchorEl.getBoundingClientRect();
      confettiBurst(r.left + r.width / 2, r.top + r.height / 2);
    }
    if (typeof toast === "function") toast(`Copied code ${clean} — paste it at checkout!`);
  }

  function updateToggleUI() {
    document.querySelectorAll("[data-fx-toggle]").forEach((btn) => {
      btn.setAttribute("aria-pressed", String(state.fxOn));
      btn.innerHTML = state.fxOn
        ? `<i class="fas fa-cube"></i> <span>3D &amp; Snow: ON</span>`
        : `<i class="fas fa-cube"></i> <span>3D &amp; Snow: OFF</span>`;
    });
  }

  function toggleFX() {
    state.fxOn = !state.fxOn;
    localStorage.setItem("impulso_fx", state.fxOn ? "1" : "0");
    document.body.classList.toggle("fx-reduced", !state.fxOn);
    updateToggleUI();
    initSnowLayer();
    const heroCanvas = document.getElementById("hero3dCanvas");
    if (heroCanvas && state.fxOn) initHeroCanvas(heroCanvas);
  }

  function boot() {
    document.body.classList.toggle("fx-reduced", !state.fxOn);
    bindGlobalMotion();
    initSnowLayer();
    startCountdown();
    observeReveals();
    updateToggleUI();
  }

  window.IMPULSO3D = {
    boot,
    initHeroCanvas,
    observeReveals,
    startCountdown,
    confettiBurst,
    copyCode,
    toggleFX,
    isOn: () => state.fxOn,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
