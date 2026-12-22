/* IMPULSO lazy-loaded GLB viewer — zero procedural primitive substitutes.
   Checks WebGL support, device memory, reduced motion, and 3D toggle.
   Pixel ratio capped at 1.5. Pauses automatically when tab is hidden. */
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { RGBELoader } from "three/examples/jsm/loaders/RGBELoader.js";

function canUseWebGL() {
  try {
    const canvas = document.createElement("canvas");
    return Boolean(canvas.getContext("webgl2") || canvas.getContext("webgl"));
  } catch {
    return false;
  }
}

function isLowPowerDevice() {
  const mem = navigator.deviceMemory;
  const cores = navigator.hardwareConcurrency;
  if (typeof mem === "number" && mem <= 2) return true;
  if (typeof cores === "number" && cores <= 2) return true;
  return false;
}

function prefersReducedMotion() {
  return Boolean(
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

export async function mountGlbStage(container, { modelUrl, onFallback }) {
  if (!container || !modelUrl) return null;
  if (!canUseWebGL() || isLowPowerDevice() || prefersReducedMotion()) {
    onFallback?.("static");
    return null;
  }

  // Verify the GLB exists before initializing WebGL (keeps poster if placeholder-only).
  try {
    const head = await fetch(modelUrl, { method: "HEAD" });
    if (!head.ok) {
      onFallback?.("missing");
      return null;
    }
  } catch {
    onFallback?.("missing");
    return null;
  }

  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.setSize(container.clientWidth || 640, container.clientHeight || 400);
  container.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(
    36,
    (container.clientWidth || 640) / Math.max(1, container.clientHeight || 400),
    0.1,
    100
  );
  camera.position.set(0, 1.2, 3.6);

  const keyLight = new THREE.DirectionalLight(0xf6f3ee, 2.2);
  keyLight.position.set(3, 5, 4);
  scene.add(keyLight);

  const fillLight = new THREE.HemisphereLight(0xb8bec5, 0x151618, 0.9);
  scene.add(fillLight);

  const loader = new GLTFLoader();
  let paused = document.hidden;
  let rafId = 0;

  try {
    const gltf = await loader.loadAsync(modelUrl);
    scene.add(gltf.scene);
  } catch {
    renderer.dispose();
    renderer.domElement.remove();
    onFallback?.("error");
    return null;
  }

  const onResize = () => {
    const w = container.clientWidth || 640;
    const h = Math.max(1, container.clientHeight || 400);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
  };

  const onVisibility = () => {
    paused = document.hidden;
  };

  window.addEventListener("resize", onResize);
  document.addEventListener("visibilitychange", onVisibility);

  const tick = () => {
    rafId = window.requestAnimationFrame(tick);
    if (paused) return;
    renderer.render(scene, camera);
  };
  tick();

  return () => {
    window.cancelAnimationFrame(rafId);
    window.removeEventListener("resize", onResize);
    document.removeEventListener("visibilitychange", onVisibility);
    renderer.dispose();
    renderer.domElement.remove();
  };
}

export async function mountGymPanorama(container, { panoramaUrl, onFallback }) {
  if (!container || !panoramaUrl) return null;
  if (!canUseWebGL() || isLowPowerDevice() || prefersReducedMotion()) {
    onFallback?.("static");
    return null;
  }

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, powerPreference: "low-power" });
  } catch {
    onFallback?.("webgl");
    return null;
  }

  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.9;
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(70, 1, 0.1, 10);
  camera.position.set(0, 0, 0.01);
  const loader = new RGBELoader();
  let panorama;

  try {
    panorama = await loader.loadAsync(panoramaUrl);
    panorama.mapping = THREE.EquirectangularReflectionMapping;
    scene.background = panorama;
  } catch {
    renderer.dispose();
    onFallback?.("panorama-error");
    return null;
  }

  const canvas = renderer.domElement;
  canvas.className = "imp-hero-canvas";
  canvas.tabIndex = 0;
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", "Interactive 360-degree view of a CrossFit gym");
  container.appendChild(canvas);

  const controls = new OrbitControls(camera, canvas);
  controls.enableZoom = false;
  controls.enablePan = false;
  controls.enableDamping = false;
  controls.target.set(0, 0, -1);

  const resize = () => {
    const width = container.clientWidth || 640;
    const height = Math.max(1, container.clientHeight || 400);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height);
    render();
  };
  const render = () => {
    if (!document.hidden) renderer.render(scene, camera);
  };
  const onVisibilityChange = () => {
    controls.enabled = !document.hidden;
    render();
  };

  controls.addEventListener("change", render);
  window.addEventListener("resize", resize);
  document.addEventListener("visibilitychange", onVisibilityChange);
  resize();

  return () => {
    controls.removeEventListener("change", render);
    controls.dispose();
    window.removeEventListener("resize", resize);
    document.removeEventListener("visibilitychange", onVisibilityChange);
    panorama.dispose();
    renderer.dispose();
    canvas.remove();
  };
}

window.IMPULSO_GLB_STAGE = { mountGlbStage, mountGymPanorama };
