/* =====================================================
   IMPULSO FX  ·  Move with purpose
   Opening splash · 6 collectible 3D gym essentials
   3D dock navbar · card tilt · smooth scroll · reveals
   custom cursor · magnetic 3D buttons · scroll progress
   Every effect degrades gracefully if a CDN script fails.
   ===================================================== */
(() => {
  "use strict";
  window.__fx = true;

  const $ = (s, r = document) => r.querySelector(s);
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const fine = matchMedia("(hover: hover) and (pointer: fine)").matches;
  const small = innerWidth < 760 || (navigator.hardwareConcurrency || 8) <= 4;
  const cssVar = (n, fb) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || fb;

  const hasGSAP = typeof gsap !== "undefined";
  const hasST = hasGSAP && typeof ScrollTrigger !== "undefined";
  if (hasST) gsap.registerPlugin(ScrollTrigger);

  const isHome = () => { const p = location.hash.slice(1); return p === "" || p === "/"; };
  const syncHome = () => document.body.classList.toggle("is-home", isHome());
  syncHome();

  /* ---------- The six essentials ---------- */
  const ITEMS = [
    { name: "Dumbbell",     desc: "Where every journey starts. Two weights, one rhythm — build strength one deliberate rep at a time." },
    { name: "Kettlebell",   desc: "Power in motion. Swing, press and carry — a single weight that trains the whole body." },
    { name: "Iron Plate",   desc: "Progress you can measure. Add a little each week and watch your limits move." },
    { name: "Pulse",        desc: "The heartbeat of every session. Train smarter by listening to your body." },
    { name: "Stopwatch",    desc: "Time well spent. Short, focused sessions beat long, distracted ones." },
    { name: "Champion Medal", desc: "The reward for showing up. Consistency is the only shortcut that works." },
  ];
  const stage = { index: 0, kick: 0, ready: false, doneShown: false };
  const collected = new Set();

  /* ---------- Smooth scroll (Lenis) ---------- */
  let lenis = null;
  if (typeof Lenis !== "undefined" && !reduce) {
    lenis = new Lenis({ duration: 1.15, smoothWheel: true });
    if (hasST) {
      lenis.on("scroll", ScrollTrigger.update);
      gsap.ticker.add((t) => lenis.raf(t * 1000));
      gsap.ticker.lagSmoothing(0);
    } else {
      const raf = (t) => { lenis.raf(t); requestAnimationFrame(raf); };
      requestAnimationFrame(raf);
    }
  }
  const lock = () => { if (lenis) lenis.stop(); };
  const unlock = () => { if (lenis) lenis.start(); };

  /* ---------- Scroll progress + compact dock ---------- */
  const bar = $("#progress");
  const dock = $(".nav");
  const onScroll = () => {
    if (bar) {
      const h = document.documentElement.scrollHeight - innerHeight;
      bar.style.transform = `scaleX(${h > 0 ? Math.min(scrollY / h, 1) : 0})`;
    }
    if (dock) dock.classList.toggle("scrolled", scrollY > 40);
  };
  addEventListener("scroll", onScroll, { passive: true });

  /* ---------- Popups ---------- */
  const showOverlay = (id) => { const el = $("#" + id); if (el) { el.classList.remove("hidden"); lock(); } };
  const hideOverlay = (id) => { const el = $("#" + id); if (el) { el.classList.add("hidden"); unlock(); } };

  /* ---------- Discover panel logic ---------- */
  function renderStage(animate) {
    const num = $("#stNum"); if (!num) return;
    const it = ITEMS[stage.index];
    num.textContent = String(stage.index + 1).padStart(2, "0");
    $("#stName").textContent = it.name;
    const d = $("#stDesc"); if (d) d.textContent = it.desc;
    $("#stCount").textContent = collected.size;
    document.querySelectorAll("#stDots i").forEach((d, i) => {
      d.classList.toggle("on", i === stage.index);
      d.classList.toggle("seen", collected.has(i) && i !== stage.index);
    });
    if (animate && hasGSAP && !reduce) {
      gsap.fromTo("#stNum,#stName,#stDesc", { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: 0.55, stagger: 0.07, ease: "power3.out" });
    }
  }

  function setStage(i) {
    const n = ITEMS.length;
    const next = ((i % n) + n) % n;
    if (next === stage.index) return;
    stage.kick = Math.PI * 0.85;
    stage.index = next;
    if (stage.ready) collected.add(next);
    renderStage(true);
    if (stage.ready && collected.size === n && !stage.doneShown) {
      stage.doneShown = true;
      setTimeout(() => showOverlay("done"), 900);
    }
  }

  function bindStage(root) {
    const el = root.querySelector("#stage");
    if (!el || el.dataset.fx) return;
    el.dataset.fx = "1";
    $("#stDots", el).innerHTML = ITEMS.map((_, i) => `<i data-i="${i}"></i>`).join("");
    $("#stDots", el).onclick = (e) => { const i = e.target.dataset.i; if (i != null) setStage(+i); };
    $("#stPrev", el).onclick = () => setStage(stage.index - 1);
    $("#stNext", el).onclick = () => setStage(stage.index + 1);
    renderStage(false);
  }

  addEventListener("keydown", (e) => {
    if (e.key === "Escape") { hideOverlay("howto"); hideOverlay("done"); return; }
    if (!isHome() || document.body.classList.contains("intro-on")) return;
    if (/INPUT|SELECT|TEXTAREA/.test((document.activeElement || {}).tagName || "")) return;
    if (e.key === "ArrowRight") setStage(stage.index + 1);
    if (e.key === "ArrowLeft") setStage(stage.index - 1);
  });

  $("#howtoGo") && ($("#howtoGo").onclick = () => hideOverlay("howto"));
  $("#doneClose") && ($("#doneClose").onclick = () => hideOverlay("done"));
  $("#doneJoin") && ($("#doneJoin").addEventListener("click", () => hideOverlay("done")));

  /* ---------- Opening splash ---------- */
  function afterIntro() {
    stage.ready = true;
    collected.add(stage.index);
    renderStage(true);
    if (isHome()) showOverlay("howto");
  }

  function initIntro() {
    const intro = $("#intro");
    if (!intro) { stage.ready = true; collected.add(stage.index); return; }

    let seen = false;
    try { seen = sessionStorage.getItem("impulso_intro") === "1"; } catch (e) {}
    if (seen) {
      intro.remove();
      document.body.classList.remove("intro-on");
      stage.ready = true; collected.add(stage.index);
      return;
    }

    lock();
    const pct = $("#introPct"), barEl = $("#introBar"), btn = $("#introEnter");

    if (hasGSAP && !reduce) {
      gsap.from(".w-presents, .w-box, .w-pix, .w-sub, .intro-bottom, .w-foot", { opacity: 0, y: 40, duration: 0.9, ease: "power4.out", stagger: 0.14, delay: 0.2 });
    }

    /* loading counter: waits for the page + fonts, min ~2.2s so the logo can breathe */
    const t0 = performance.now(), MIN = 2200;
    let ready = false;
    const loaded = new Promise((r) => (document.readyState === "complete" ? r() : addEventListener("load", r, { once: true })));
    const fonts = document.fonts && document.fonts.ready ? document.fonts.ready : Promise.resolve();
    Promise.all([loaded, fonts]).then(() => (ready = true));
    setTimeout(() => (ready = true), 6000);

    (function step() {
      const p = Math.min((performance.now() - t0) / MIN, 1);
      const v = Math.round((ready ? p : Math.min(p, 0.9)) * 100);
      pct.textContent = v; barEl.style.width = v + "%";
      if (v >= 100) { btn.classList.add("ready"); btn.disabled = false; return; }
      requestAnimationFrame(step);
    })();

    let entered = false;
    const enter = () => {
      if (entered || btn.disabled) return;
      entered = true;
      try { sessionStorage.setItem("impulso_intro", "1"); } catch (e) {}
      const finish = () => {
        intro.remove();
        document.body.classList.remove("intro-on");
        unlock();
        afterIntro();
      };
      if (hasGSAP && !reduce) {
        gsap.timeline({ onComplete: finish })
          .to(".w-presents, .w-box, .w-pix, .w-sub, .intro-bottom, .w-foot", { opacity: 0, y: -40, duration: 0.5, stagger: 0.05, ease: "power3.in" })
          .to(intro, { yPercent: -100, duration: 0.95, ease: "power4.inOut" }, "-=0.1");
      } else finish();
    };
    btn.onclick = enter;
    addEventListener("keydown", (e) => { if (e.key === "Enter") enter(); });
  }

  /* ---------- 3D dock navbar: leans toward the cursor ---------- */
  function initDock() {
    if (!dock || !fine || reduce) return;
    const rest = () => { dock.style.setProperty("--rx", "0deg"); dock.style.setProperty("--ry", "0deg"); };
    addEventListener("pointermove", (e) => {
      const r = dock.getBoundingClientRect();
      const near = e.clientY > r.top - 30 && e.clientY < r.bottom + 50;
      if (!near) return rest();
      const nx = (e.clientX - (r.left + r.width / 2)) / (r.width / 2);
      const ny = (e.clientY - (r.top + r.height / 2)) / (r.height / 2);
      dock.style.setProperty("--ry", (nx * 3).toFixed(2) + "deg");
      dock.style.setProperty("--rx", (-ny * 4).toFixed(2) + "deg");
    }, { passive: true });
    document.addEventListener("mouseleave", rest);
  }

  /* ---------- 3D scene (Three.js) ---------- */
  function init3D() {
    const canvas = $("#bg3d");
    if (!canvas) return;
    if (typeof THREE === "undefined") { canvas.remove(); return; }

    let renderer;
    try { renderer = new THREE.WebGLRenderer({ canvas, antialias: !small, alpha: true }); }
    catch (e) { canvas.remove(); return; }
    renderer.setPixelRatio(Math.min(devicePixelRatio || 1, small ? 1.25 : 2));

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
    camera.position.set(0, 0, 9);

    const ember = new THREE.Color(cssVar("--ember", "#ff6a3d"));
    const copper = new THREE.Color(cssVar("--copper", "#e8935a"));
    const steelC = new THREE.Color(cssVar("--steel", "#b8c2d4"));
    const white = new THREE.Color("#ffffff");

    /* lights: warm key, cool rim, soft white top */
    scene.add(new THREE.AmbientLight(0x8a92a4, 0.65));
    const l1 = new THREE.PointLight(0xffa66b, 2.3, 40); l1.position.set(-5, 3, 6);
    const l2 = new THREE.PointLight(0x7aa0ff, 1.7, 40); l2.position.set(5, -3, 5);
    const l3 = new THREE.PointLight(0xffffff, 1.3, 40); l3.position.set(0, 6, 8);
    scene.add(l1, l2, l3);

    /* materials */
    const metal = new THREE.MeshStandardMaterial({ color: 0x1b1e26, metalness: 0.85, roughness: 0.32 });
    const steel = new THREE.MeshStandardMaterial({ color: 0xaab4c6, metalness: 0.95, roughness: 0.24 });
    const accent = new THREE.MeshStandardMaterial({ color: ember, emissive: ember, emissiveIntensity: 0.22, metalness: 0.6, roughness: 0.38 });
    const gold = new THREE.MeshStandardMaterial({ color: 0xc58a4a, metalness: 0.92, roughness: 0.26 });
    const face = new THREE.MeshStandardMaterial({ color: 0x2a2f3b, metalness: 0.4, roughness: 0.5 });
    const edgeMat = () => new THREE.LineBasicMaterial({ color: steelC, transparent: true, opacity: 0.4 });
    const addEdges = (g, mesh, angle = 30) => {
      const e = new THREE.LineSegments(new THREE.EdgesGeometry(mesh.geometry, angle), edgeMat());
      e.position.copy(mesh.position); e.rotation.copy(mesh.rotation); e.scale.copy(mesh.scale);
      g.add(e);
    };

    /* ===== 01 Dumbbell ===== */
    function buildDumbbell() {
      const g = new THREE.Group();
      const bar = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.11, 4.8, 32), steel);
      bar.rotation.z = Math.PI / 2; g.add(bar);
      const grip = new THREE.Mesh(new THREE.CylinderGeometry(0.17, 0.17, 1.6, 32), metal);
      grip.rotation.z = Math.PI / 2; g.add(grip);
      [[1.5, 1.0, 0.34, metal], [1.84, 0.82, 0.3, accent], [2.1, 0.62, 0.22, metal]].forEach(([x, r, t, mat]) => {
        [-1, 1].forEach((s) => {
          const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, t, 56), mat);
          m.rotation.z = Math.PI / 2; m.position.x = s * x; g.add(m); addEdges(g, m);
        });
      });
      return g;
    }

    /* ===== 02 Kettlebell ===== */
    function buildKettlebell() {
      const g = new THREE.Group();
      const body = new THREE.Mesh(new THREE.SphereGeometry(1.15, 48, 36), metal);
      body.scale.set(1, 0.92, 1); body.position.y = -0.35; g.add(body);
      const base = new THREE.Mesh(new THREE.CylinderGeometry(0.62, 0.72, 0.2, 40), metal);
      base.position.y = -1.38; g.add(base);
      const handle = new THREE.Mesh(new THREE.TorusGeometry(0.62, 0.15, 20, 48, Math.PI), steel);
      handle.position.y = 0.5; g.add(handle);
      const band = new THREE.Mesh(new THREE.TorusGeometry(1.14, 0.03, 12, 90), accent);
      band.rotation.x = Math.PI / 2; band.position.y = -0.35; g.add(band);
      return g;
    }

    /* ===== 03 Iron plate ===== */
    function buildPlate() {
      const g = new THREE.Group();
      const shape = new THREE.Shape(); shape.absarc(0, 0, 1.5, 0, Math.PI * 2, false);
      const hole = new THREE.Path(); hole.absarc(0, 0, 0.25, 0, Math.PI * 2, true); shape.holes.push(hole);
      const geo = new THREE.ExtrudeGeometry(shape, { depth: 0.32, bevelEnabled: true, bevelSize: 0.04, bevelThickness: 0.04, bevelSegments: 2, curveSegments: 64 });
      geo.translate(0, 0, -0.16);
      const plate = new THREE.Mesh(geo, metal); g.add(plate);
      g.add(new THREE.LineSegments(new THREE.EdgesGeometry(geo, 35), edgeMat()));
      [[1.2, steel], [0.9, accent], [0.6, steel]].forEach(([r, mat]) => {
        [0.22, -0.22].forEach((z) => {
          const ring = new THREE.Mesh(new THREE.TorusGeometry(r, 0.025, 12, 100), mat);
          ring.position.z = z; g.add(ring);
        });
      });
      return g;
    }

    /* ===== 04 Pulse (heart) ===== */
    function buildHeart() {
      const g = new THREE.Group();
      const s = new THREE.Shape();
      s.moveTo(0, -1.2);
      s.bezierCurveTo(-0.3, -0.9, -1.4, -0.2, -1.4, 0.5);
      s.bezierCurveTo(-1.4, 1.2, -0.5, 1.5, 0, 0.8);
      s.bezierCurveTo(0.5, 1.5, 1.4, 1.2, 1.4, 0.5);
      s.bezierCurveTo(1.4, -0.2, 0.3, -0.9, 0, -1.2);
      const geo = new THREE.ExtrudeGeometry(s, { depth: 0.5, bevelEnabled: true, bevelThickness: 0.15, bevelSize: 0.15, bevelSegments: 6, curveSegments: 40 });
      geo.center();
      const mat = new THREE.MeshStandardMaterial({ color: ember, emissive: ember, emissiveIntensity: 0.3, metalness: 0.35, roughness: 0.33 });
      const heart = new THREE.Mesh(geo, mat); g.add(heart);
      g.userData.heart = heart;
      return g;
    }

    /* ===== 05 Stopwatch ===== */
    function buildStopwatch() {
      const g = new THREE.Group();
      const body = new THREE.Mesh(new THREE.CylinderGeometry(1.25, 1.25, 0.5, 64), metal);
      body.rotation.x = Math.PI / 2; g.add(body);
      const bezel = new THREE.Mesh(new THREE.TorusGeometry(1.25, 0.09, 16, 90), steel);
      bezel.position.z = 0.25; g.add(bezel);
      const dial = new THREE.Mesh(new THREE.CylinderGeometry(1.12, 1.12, 0.02, 64), face);
      dial.rotation.x = Math.PI / 2; dial.position.z = 0.26; g.add(dial);
      for (let i = 0; i < 12; i++) {
        const a = (i / 12) * Math.PI * 2;
        const major = i % 3 === 0;
        const tick = new THREE.Mesh(new THREE.BoxGeometry(0.05, major ? 0.24 : 0.12, 0.03), i === 0 ? accent : steel);
        tick.position.set(Math.sin(a) * 0.9, Math.cos(a) * 0.9, 0.285);
        tick.rotation.z = -a; g.add(tick);
      }
      const pivot = new THREE.Group(); pivot.position.z = 0.32;
      const hand = new THREE.Mesh(new THREE.BoxGeometry(0.045, 0.82, 0.03), accent); hand.position.y = 0.36; pivot.add(hand);
      const cap = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.09, 0.05, 24), steel); cap.rotation.x = Math.PI / 2; pivot.add(cap);
      g.add(pivot); g.userData.hand = pivot;
      const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.08, 0.3, 20), steel); stem.position.y = 1.35; g.add(stem);
      const crown = new THREE.Mesh(new THREE.CylinderGeometry(0.17, 0.17, 0.22, 28), steel); crown.position.y = 1.58; g.add(crown);
      return g;
    }

    /* ===== 06 Champion medal ===== */
    function buildMedal() {
      const g = new THREE.Group();
      const disc = new THREE.Mesh(new THREE.CylinderGeometry(1.3, 1.3, 0.2, 64), gold);
      disc.rotation.x = Math.PI / 2; g.add(disc);
      [0.1, -0.1].forEach((z) => {
        const rim = new THREE.Mesh(new THREE.TorusGeometry(1.3, 0.07, 16, 100), gold); rim.position.z = z; g.add(rim);
        const inner = new THREE.Mesh(new THREE.TorusGeometry(0.98, 0.03, 12, 90), steel); inner.position.z = z * 1.15; g.add(inner);
      });
      const st = new THREE.Shape();
      for (let i = 0; i < 10; i++) {
        const a = Math.PI / 2 + (i * Math.PI) / 5;
        const r = i % 2 === 0 ? 0.72 : 0.3;
        const x = Math.cos(a) * r, y = Math.sin(a) * r;
        i === 0 ? st.moveTo(x, y) : st.lineTo(x, y);
      }
      st.closePath();
      const starGeo = new THREE.ExtrudeGeometry(st, { depth: 0.06, bevelEnabled: true, bevelSize: 0.02, bevelThickness: 0.02, bevelSegments: 2 });
      const star = new THREE.Mesh(starGeo, accent); star.position.z = 0.1; g.add(star);
      [-1, 1].forEach((s) => {
        const rib = new THREE.Mesh(new THREE.BoxGeometry(0.5, 1.5, 0.06), accent);
        rib.position.set(s * 0.3, 1.95, -0.05); rib.rotation.z = -s * 0.3; g.add(rib);
      });
      return g;
    }

    /* slot holds whichever essential is active; halo = thin orbit rings */
    const slot = new THREE.Group();
    scene.add(slot);
    const defs = [
      [buildDumbbell(), 1.0, "spin"], [buildKettlebell(), 1.3, "spin"], [buildPlate(), 1.25, "sway"],
      [buildHeart(), 1.45, "sway"], [buildStopwatch(), 1.3, "sway"], [buildMedal(), 1.2, "sway"],
    ];
    const items = defs.map(([g, base, mode]) => { g.visible = false; slot.add(g); return { g, base, mode, mul: 0 }; });

    const halo = new THREE.Group();
    const ringA = new THREE.Mesh(new THREE.TorusGeometry(3.3, 0.01, 16, 180), new THREE.MeshBasicMaterial({ color: steelC, transparent: true, opacity: 0.35 }));
    ringA.rotation.x = 1.25;
    const ringB = new THREE.Mesh(new THREE.TorusGeometry(2.9, 0.01, 16, 180), new THREE.MeshBasicMaterial({ color: copper, transparent: true, opacity: 0.4 }));
    ringB.rotation.set(0.4, 0.8, 0);
    halo.add(ringA, ringB);
    scene.add(halo);

    /* ---- fine dust particles (subtle) ---- */
    const N = small ? 260 : 650;
    const pos = new Float32Array(N * 3);
    const col = new Float32Array(N * 3);
    for (let i = 0; i < N; i++) {
      pos[i * 3] = (Math.random() - 0.5) * 30;
      pos[i * 3 + 1] = (Math.random() - 0.5) * 20;
      pos[i * 3 + 2] = (Math.random() - 0.5) * 18 - 2;
      const r = Math.random();
      const c = r < 0.7 ? steelC : r < 0.9 ? white : ember;
      col[i * 3] = c.r; col[i * 3 + 1] = c.g; col[i * 3 + 2] = c.b;
    }
    const pg = new THREE.BufferGeometry();
    pg.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    pg.setAttribute("color", new THREE.BufferAttribute(col, 3));
    const stars = new THREE.Points(pg, new THREE.PointsMaterial({
      size: 0.04, vertexColors: true, transparent: true, opacity: 0.55,
      blending: THREE.AdditiveBlending, depthWrite: false,
    }));
    scene.add(stars);

    /* ---- faint wireframe forms for depth ---- */
    const geos = [
      new THREE.IcosahedronGeometry(0.55, 0), new THREE.OctahedronGeometry(0.6, 0),
      new THREE.TetrahedronGeometry(0.65, 0), new THREE.TorusGeometry(0.42, 0.1, 12, 28),
    ];
    const shapes = [];
    const nShapes = small ? 4 : 8;
    for (let i = 0; i < nShapes; i++) {
      const m = new THREE.Mesh(geos[i % 4], new THREE.MeshBasicMaterial({
        color: i % 3 === 0 ? copper : steelC, wireframe: true, transparent: true, opacity: 0.16,
      }));
      m.position.set((Math.random() - 0.5) * 22, (Math.random() - 0.5) * 12, -2 - Math.random() * 7);
      m.userData = { rx: (Math.random() - 0.5) * 0.008, ry: (Math.random() - 0.5) * 0.008, by: m.position.y, ph: Math.random() * 6.28 };
      shapes.push(m); scene.add(m);
    }

    /* ---- state ---- */
    const intro = { v: hasGSAP && !reduce ? 0 : 1 };
    /* the object appears as the opening splash leaves */
    const startIntro = () => { if (hasGSAP && !reduce) gsap.to(intro, { v: 1, duration: 2, ease: "back.out(1.4)", delay: 0.2 }); };
    if ($("#intro")) { const w = setInterval(() => { if (!$("#intro")) { clearInterval(w); startIntro(); } }, 120); }
    else startIntro();

    const mouse = { x: 0, y: 0, tx: 0, ty: 0 };
    addEventListener("pointermove", (e) => {
      mouse.tx = (e.clientX / innerWidth) * 2 - 1;
      mouse.ty = (e.clientY / innerHeight) * 2 - 1;
    }, { passive: true });

    const target = { x: 0, y: 0, s: 1 };
    const view = { x: 0, y: 0, s: 1 };
    const computeTarget = () => {
      const wide = camera.aspect > 1.15;
      if (isHome()) {
        target.x = wide ? 3.2 : 0; target.y = wide ? 0.55 : 2.6; target.s = wide ? 0.95 : 0.6;
      } else {
        target.x = wide ? 5.6 : 3; target.y = wide ? -2.7 : -3.3; target.s = wide ? 0.5 : 0.35;
      }
    };

    function draw(t, snap) {
      computeTarget();
      if (snap) { view.x = target.x; view.y = target.y; view.s = target.s; }
      mouse.x += (mouse.tx - mouse.x) * 0.05;
      mouse.y += (mouse.ty - mouse.y) * 0.05;
      view.x += (target.x - view.x) * 0.045;
      view.y += (target.y - view.y) * 0.045;
      view.s += (target.s - view.s) * 0.045;

      const bob = Math.sin(t * 0.9) * 0.16;
      slot.position.set(view.x, view.y + bob, 0);
      slot.rotation.y = stage.kick;
      stage.kick += (0 - stage.kick) * 0.07;
      halo.position.copy(slot.position);
      halo.scale.setScalar(Math.max(view.s * intro.v, 0.0001));
      ringA.rotation.z = t * 0.3;
      ringB.rotation.z = -t * 0.24;

      items.forEach((it, i) => {
        it.mul += ((i === stage.index ? 1 : 0) - it.mul) * 0.09;
        const sc = it.base * it.mul * view.s * intro.v;
        it.g.visible = sc > 0.01;
        it.g.scale.setScalar(Math.max(sc, 0.0001));
        if (it.mode === "spin") {
          it.g.rotation.set(mouse.y * 0.35 + scrollY * 0.0006 + 0.15, t * 0.24 + mouse.x * 0.6, -0.35 + Math.sin(t * 0.5) * 0.07);
        } else {
          it.g.rotation.set(mouse.y * 0.3, Math.sin(t * 0.5) * 0.55 + mouse.x * 0.5, Math.sin(t * 0.4) * 0.05);
        }
      });

      /* little life in the heart + stopwatch */
      const heart = items[3].g.userData.heart;
      if (heart) { const beat = Math.pow(Math.max(0, Math.sin(t * 4.2)), 6) * 0.1; heart.scale.setScalar(1 + beat); }
      const hand = items[4].g.userData.hand;
      if (hand) hand.rotation.z = -t * 0.8;

      stars.rotation.y = t * 0.012 + scrollY * 0.0003;
      stars.rotation.x = mouse.y * 0.05;
      shapes.forEach((m) => {
        m.rotation.x += m.userData.rx; m.rotation.y += m.userData.ry;
        m.position.y = m.userData.by + Math.sin(t * 0.6 + m.userData.ph) * 0.3;
      });

      camera.position.x += (mouse.x * 0.6 - camera.position.x) * 0.04;
      camera.position.y += (-mouse.y * 0.4 - camera.position.y) * 0.04;
      camera.lookAt(0, 0, 0);
      renderer.render(scene, camera);
    }

    const resize = () => {
      renderer.setSize(innerWidth, innerHeight, false);
      camera.aspect = innerWidth / innerHeight;
      camera.updateProjectionMatrix();
      if (reduce) draw(0, true);
    };
    addEventListener("resize", resize);
    resize();

    if (reduce) {
      addEventListener("hashchange", () => draw(0, true));
      addEventListener("keydown", () => setTimeout(() => draw(0, true), 50));
    } else {
      const clock = new THREE.Clock();
      const tick = () => { draw(clock.getElapsedTime()); requestAnimationFrame(tick); };
      draw(0, true);
      tick();
    }
  }

  /* ---------- Custom cursor + magnetic buttons ---------- */
  function initCursor() {
    if (!fine || reduce) return;
    const dot = $("#cDot"), ring = $("#cRing");
    if (!dot || !ring) return;
    document.body.classList.add("has-cursor");
    let x = -100, y = -100, rx = -100, ry = -100;

    addEventListener("pointermove", (e) => {
      x = e.clientX; y = e.clientY;
      dot.style.transform = `translate3d(${x}px,${y}px,0)`;
    }, { passive: true });

    (function loop() {
      rx += (x - rx) * 0.18; ry += (y - ry) * 0.18;
      ring.style.transform = `translate3d(${rx}px,${ry}px,0)`;
      requestAnimationFrame(loop);
    })();

    document.addEventListener("pointerover", (e) => {
      const hot = e.target.closest && e.target.closest("a,button,.card,input,select,textarea,[data-gym],.dots i");
      ring.classList.toggle("hot", !!hot);
    });

    let magnet = null;
    const reset = (b) => { b.style.setProperty("--mx", "0px"); b.style.setProperty("--my", "0px"); };
    document.addEventListener("pointermove", (e) => {
      const b = e.target.closest && e.target.closest(".btn");
      if (magnet && magnet !== b) { reset(magnet); magnet = null; }
      if (b && !b.disabled) {
        const r = b.getBoundingClientRect();
        b.style.setProperty("--mx", (e.clientX - (r.left + r.width / 2)) * 0.18 + "px");
        b.style.setProperty("--my", (e.clientY - (r.top + r.height / 2)) * 0.25 + "px");
        magnet = b;
      }
    }, { passive: true });
  }

  /* ---------- Per-render enhancements ---------- */
  function tilt(root) {
    if (typeof VanillaTilt === "undefined" || !fine || reduce) return;
    const els = [...root.querySelectorAll(".grid .card:not(.tilted), .dash .profile:not(.tilted)")];
    if (els.length) {
      els.forEach((e) => e.classList.add("tilted"));
      VanillaTilt.init(els, { max: 9, speed: 600, scale: 1.03, perspective: 900, glare: true, "max-glare": 0.18 });
    }
    const auth = [...root.querySelectorAll(".auth-card:not(.tilted)")];
    if (auth.length) {
      auth.forEach((e) => e.classList.add("tilted"));
      VanillaTilt.init(auth, { max: 4, speed: 800, scale: 1, perspective: 1200, glare: false });
    }
  }

  function reveal(root) {
    if (!hasGSAP || reduce) return;
    let added = false;

    root.querySelectorAll(".section > h2, .section > .sub, .section > .toggle, .filters, .auth-card").forEach((el) => {
      if (el.dataset.fx) return;
      el.dataset.fx = "1"; added = true;
      gsap.set(el, { opacity: 0, y: 40 });
      const go = () => gsap.to(el, { opacity: 1, y: 0, duration: 0.9, ease: "power3.out", clearProps: "opacity,transform" });
      hasST ? ScrollTrigger.create({ trigger: el, start: "top 92%", once: true, onEnter: go }) : go();
    });

    const cards = [...root.querySelectorAll(".grid .card, .dash .card")].filter((c) => !c.dataset.fx);
    if (cards.length) {
      added = true;
      cards.forEach((c) => (c.dataset.fx = "1"));
      gsap.set(cards, { opacity: 0 });
      const enter = (batch) => gsap.fromTo(batch,
        { opacity: 0, y: 70, rotateX: -14, transformPerspective: 900 },
        { opacity: 1, y: 0, rotateX: 0, duration: 0.9, stagger: 0.09, ease: "power3.out", clearProps: "opacity,transform" });
      if (hasST) {
        ScrollTrigger.batch(cards, { start: "top 92%", once: true, onEnter: enter });
        setTimeout(() => cards.forEach((c) => {
          if (c.isConnected && getComputedStyle(c).opacity === "0" && c.getBoundingClientRect().top < innerHeight) {
            gsap.to(c, { opacity: 1, y: 0, rotateX: 0, duration: 0.5, clearProps: "opacity,transform" });
          }
        }), 2500);
      } else gsap.to(cards, { opacity: 1, duration: 0.6 });
    }

    if (added && hasST) { clearTimeout(reveal._t); reveal._t = setTimeout(() => ScrollTrigger.refresh(), 150); }
  }

  function counters(root) {
    ["sGyms", "sDiet"].forEach((id) => {
      const el = root.querySelector("#" + id);
      if (!el || el.dataset.fx) return;
      const n = parseInt(el.textContent, 10);
      if (isNaN(n)) return;
      el.dataset.fx = "1";
      if (!hasGSAP || reduce || n === 0) return;
      const o = { v: 0 };
      gsap.to(o, { v: n, duration: 1.6, ease: "power2.out", onUpdate: () => (el.textContent = Math.round(o.v)) });
    });
  }

  function heroParallax(root) {
    if (!hasST || reduce) return;
    const hi = root.querySelector(".hero-inner");
    if (!hi || hi.dataset.fx) return;
    hi.dataset.fx = "1";
    gsap.to(hi, { y: -90, opacity: 0.15, ease: "none",
      scrollTrigger: { trigger: ".hero", start: "top top", end: "bottom top", scrub: true } });
  }

  function enhance() {
    const root = $("#app");
    if (!root) return;
    if (hasST) ScrollTrigger.getAll().forEach((t) => { if (t.trigger && !document.body.contains(t.trigger)) t.kill(); });
    bindStage(root); tilt(root); reveal(root); counters(root); heroParallax(root);
  }

  /* ---------- Boot ---------- */
  addEventListener("hashchange", () => {
    syncHome();
    if (lenis) lenis.scrollTo(0, { immediate: true, force: true });
    if (hasST) setTimeout(() => ScrollTrigger.refresh(), 250);
    onScroll();
  });

  new MutationObserver(enhance).observe($("#app"), { childList: true, subtree: true });
  enhance();
  initIntro();
  renderStage(false);
  initDock();
  initCursor();
  init3D();
  onScroll();
})();
