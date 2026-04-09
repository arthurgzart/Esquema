import * as THREE from "three";

export type OrbState = "idle" | "listening" | "thinking" | "speaking";

interface StateTargets {
  radius: number; speed: number; brightness: number;
  size: number; lines: number; electrons: number;
}

const TARGETS: Record<OrbState, StateTargets> = {
  idle: { radius: 28, speed: 0.2, brightness: 0.5, size: 0.35, lines: 0.15, electrons: 0 },
  listening: { radius: 22, speed: 0.3, brightness: 0.65, size: 0.4, lines: 0.4, electrons: 0 },
  thinking: { radius: 16, speed: 0.5, brightness: 0.7, size: 0.3, lines: 1.0, electrons: 0.015 },
  speaking: { radius: 18, speed: 0.2, brightness: 0.7, size: 0.4, lines: 0.8, electrons: 0 },
};

const COLORS: Record<string, THREE.Color> = {
  default: new THREE.Color(0x4ca8e8),
  thinking: new THREE.Color(0x6ec4ff),
  speaking: new THREE.Color(0x5ab8f0),
};

const PARTICLE_COUNT = 2000;
const MAX_LINES = 8000;
const MAX_ELECTRONS = 200;

export interface Orb {
  setState(s: OrbState): void;
  setAnalyser(a: AnalyserNode): void;
  destroy(): void;
}

export function createOrb(canvas: HTMLCanvasElement): Orb {
  // ── Renderer ──
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.setClearColor(0x050508);
  renderer.setSize(window.innerWidth, window.innerHeight);

  const scene = new THREE.Scene();

  // ── Camera — centered on origin ──
  const camera = new THREE.PerspectiveCamera(45, window.innerWidth / window.innerHeight, 1, 1000);
  camera.position.set(0, 0, 80);
  camera.lookAt(0, 0, 0);

  // ── Particles — sphere distribution centered at origin ──
  const positions = new Float32Array(PARTICLE_COUNT * 3);
  const velocities = new Float32Array(PARTICLE_COUNT * 3);
  const phases = new Float32Array(PARTICLE_COUNT);

  for (let i = 0; i < PARTICLE_COUNT; i++) {
    const theta = Math.random() * Math.PI * 2;
    const phi = Math.acos(2 * Math.random() - 1);
    const r = Math.pow(Math.random(), 0.5) * 25;
    positions[i * 3] = r * Math.sin(phi) * Math.cos(theta);
    positions[i * 3 + 1] = r * Math.sin(phi) * Math.sin(theta);
    positions[i * 3 + 2] = r * Math.cos(phi);
    velocities[i * 3] = 0;
    velocities[i * 3 + 1] = 0;
    velocities[i * 3 + 2] = 0;
    phases[i] = Math.random() * 1000;
  }

  const particleGeo = new THREE.BufferGeometry();
  particleGeo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  const particleMat = new THREE.PointsMaterial({
    color: 0x4ca8e8,
    size: 0.4,
    transparent: true,
    opacity: 0.6,
    sizeAttenuation: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const particles = new THREE.Points(particleGeo, particleMat);
  scene.add(particles);

  // ── Connection Lines ──
  const linePositions = new Float32Array(MAX_LINES * 6);
  const lineGeo = new THREE.BufferGeometry();
  lineGeo.setAttribute("position", new THREE.BufferAttribute(linePositions, 3));
  lineGeo.setDrawRange(0, 0);
  const lineMat = new THREE.LineBasicMaterial({
    color: 0x4ca8e8,
    transparent: true,
    opacity: 0,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const lines = new THREE.LineSegments(lineGeo, lineMat);
  scene.add(lines);

  // ── Electrons ──
  const electronPositions = new Float32Array(MAX_ELECTRONS * 3);
  const electronGeo = new THREE.BufferGeometry();
  electronGeo.setAttribute("position", new THREE.BufferAttribute(electronPositions, 3));
  electronGeo.setDrawRange(0, 0);
  const electronMat = new THREE.PointsMaterial({
    color: 0xffffff,
    size: 0.8,
    transparent: true,
    opacity: 0,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const electronPoints = new THREE.Points(electronGeo, electronMat);
  scene.add(electronPoints);

  // ── State ──
  let state: OrbState = "idle";
  let analyser: AnalyserNode | null = null;
  const freqData = new Uint8Array(128);
  let t = 0;
  let currentRadius = 28, currentSpeed = 0.2, currentBrightness = 0.5;
  let currentSize = 0.35, lineAmount = 0.15, electronAmount = 0;
  let transitionEnergy = 0;
  let cloudZ = 0, cloudZVel = 0;
  let currentColor = COLORS.default.clone();

  // Electron tracking
  interface Electron { startIdx: number; endIdx: number; t: number; speed: number; }
  const activeElectrons: Electron[] = [];
  let lastElectronSpawn = 0;

  // ── Animation Loop ──
  function animate() {
    requestAnimationFrame(animate);
    t++;

    // Lerp state targets
    const target = TARGETS[state];
    const lerp = 0.02;
    currentRadius += (target.radius - currentRadius) * lerp;
    currentSpeed += (target.speed - currentSpeed) * lerp;
    currentBrightness += (target.brightness - currentBrightness) * lerp;
    currentSize += (target.size - currentSize) * lerp;
    lineAmount += (target.lines - lineAmount) * lerp;
    electronAmount += (target.electrons - electronAmount) * lerp;

    // Color lerp
    const targetColor = state === "thinking" ? COLORS.thinking
      : state === "speaking" ? COLORS.speaking
        : COLORS.default;
    currentColor.lerp(targetColor, 0.015);
    particleMat.color.copy(currentColor);
    lineMat.color.copy(currentColor);

    // Audio analysis
    let bass = 0, mid = 0;
    if (analyser) {
      analyser.getByteFrequencyData(freqData);
      for (let i = 0; i < 8; i++) bass += freqData[i];
      bass /= (8 * 255);
      for (let i = 8; i < 24; i++) mid += freqData[i];
      mid /= (16 * 255);
    }

    // Transition tumble decay
    transitionEnergy *= 0.985;

    // ── Particle Physics ──
    const pos = particleGeo.attributes.position.array as Float32Array;
    for (let i = 0; i < PARTICLE_COUNT; i++) {
      const ix = i * 3, iy = ix + 1, iz = ix + 2;
      const x = pos[ix], y = pos[iy], z = pos[iz];
      const phase = phases[i];

      // Sine/cosine noise motion
      velocities[ix] += Math.sin(t * 0.05 + phase) * 0.001 * currentSpeed;
      velocities[iy] += Math.cos(t * 0.06 + phase * 1.3) * 0.001 * currentSpeed;
      velocities[iz] += Math.sin(t * 0.055 + phase * 0.7) * 0.001 * currentSpeed;

      // Position-influenced noise
      velocities[ix] += Math.sin(t * 0.02 + phase * 2.1 + y * 0.1) * 0.0008 * currentSpeed;
      velocities[iy] += Math.cos(t * 0.025 + phase * 1.7 + z * 0.1) * 0.0008 * currentSpeed;
      velocities[iz] += Math.sin(t * 0.022 + phase * 0.9 + x * 0.1) * 0.0008 * currentSpeed;

      // Central attraction — pull toward origin
      const dist = Math.sqrt(x * x + y * y + z * z) || 0.01;
      const pull = Math.max(0, dist - currentRadius) * 0.002 + 0.0003;
      velocities[ix] -= (x / dist) * pull;
      velocities[iy] -= (y / dist) * pull;
      velocities[iz] -= (z / dist) * pull;

      // Bass response: push outward
      if (bass > 0.05) {
        const pushForce = bass * 0.02;
        velocities[ix] += (x / dist) * pushForce;
        velocities[iy] += (y / dist) * pushForce;
        velocities[iz] += (z / dist) * pushForce;
      }

      // Mid response (speaking only)
      if (state === "speaking" && mid > 0.1) {
        const pulse = Math.sin(t * 8 + phase);
        velocities[ix] += (x / dist) * mid * 0.012 * pulse;
        velocities[iy] += (y / dist) * mid * 0.012 * pulse;
      }

      // Transition tumble
      if (transitionEnergy > 0.01) {
        velocities[ix] += transitionEnergy * 0.012 * Math.sin(t * 1.7 + phase);
        velocities[iy] += transitionEnergy * 0.015;
        velocities[iz] += transitionEnergy * 0.008 * Math.cos(t * 1.3 + phase);
      }

      // Drag + apply velocity
      velocities[ix] *= 0.992;
      velocities[iy] *= 0.992;
      velocities[iz] *= 0.992;
      pos[ix] += velocities[ix];
      pos[iy] += velocities[iy];
      pos[iz] += velocities[iz];
    }
    particleGeo.attributes.position.needsUpdate = true;
    particleMat.size = currentSize;
    particleMat.opacity = currentBrightness;

    // ── Depth Z Breathing ──
    let zTarget = Math.sin(t * 0.12) * 8;
    if (state === "thinking") {
      zTarget = Math.sin(t * 0.3) * 15 + Math.sin(t * 0.9) * 6;
    } else if (state === "speaking") {
      zTarget = Math.sin(t * 0.15) * 6 - bass * 10;
    }
    cloudZVel += (zTarget - cloudZ) * 0.008;
    cloudZVel *= 0.94;
    cloudZ += cloudZVel;

    // ── Connection Lines ──
    const maxDist = 8 * (1 + bass * 0.5);
    const maxDistSq = maxDist * maxDist;
    const step = Math.max(1, Math.floor(PARTICLE_COUNT / 600));
    let lineIdx = 0;
    const lp = lineGeo.attributes.position.array as Float32Array;

    for (let i = 0; i < PARTICLE_COUNT && lineIdx < MAX_LINES; i += step) {
      for (let j = i + step; j < PARTICLE_COUNT && lineIdx < MAX_LINES; j += step) {
        const dx = pos[i * 3] - pos[j * 3];
        const dy = pos[i * 3 + 1] - pos[j * 3 + 1];
        const dz = pos[i * 3 + 2] - pos[j * 3 + 2];
        if (dx * dx + dy * dy + dz * dz < maxDistSq) {
          const li = lineIdx * 6;
          lp[li] = pos[i * 3];
          lp[li + 1] = pos[i * 3 + 1];
          lp[li + 2] = pos[i * 3 + 2];
          lp[li + 3] = pos[j * 3];
          lp[li + 4] = pos[j * 3 + 1];
          lp[li + 5] = pos[j * 3 + 2];
          lineIdx++;
        }
      }
    }
    lineGeo.setDrawRange(0, lineIdx * 2);
    lineGeo.attributes.position.needsUpdate = true;
    lineMat.opacity = lineAmount * 0.12;

    // ── Electrons (thinking state) ──
    if (state === "thinking" && t - lastElectronSpawn > 60 && activeElectrons.length < 3) {
      const a = Math.floor(Math.random() * PARTICLE_COUNT);
      const b = Math.floor(Math.random() * PARTICLE_COUNT);
      activeElectrons.push({
        startIdx: a, endIdx: b,
        t: 0, speed: 0.003 + Math.random() * 0.003
      });
      lastElectronSpawn = t;
    }

    const ep = electronGeo.attributes.position.array as Float32Array;
    let eCount = 0;
    for (let i = activeElectrons.length - 1; i >= 0; i--) {
      const e = activeElectrons[i];
      e.t += e.speed;
      if (e.t >= 1) { activeElectrons.splice(i, 1); continue; }
      const si = e.startIdx * 3, ei = e.endIdx * 3;
      ep[eCount * 3] = pos[si] + (pos[ei] - pos[si]) * e.t;
      ep[eCount * 3 + 1] = pos[si + 1] + (pos[ei + 1] - pos[si + 1]) * e.t;
      ep[eCount * 3 + 2] = pos[si + 2] + (pos[ei + 2] - pos[si + 2]) * e.t;
      eCount++;
    }
    electronGeo.setDrawRange(0, eCount);
    electronGeo.attributes.position.needsUpdate = true;
    electronMat.opacity = electronAmount > 0.001 ? 0.8 : 0;

    // ── Camera — gentle orbit, always centered ──
    camera.position.x = Math.sin(t * 0.02) * 5;
    camera.position.y = Math.cos(t * 0.03) * 3;
    camera.position.z = 80;
    camera.lookAt(0, 0, cloudZ * 0.2);

    renderer.render(scene, camera);
  }

  animate();

  // ── Resize Handler ──
  const onResize = () => {
    camera.aspect = window.innerWidth / window.innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(window.innerWidth, window.innerHeight);
  };
  window.addEventListener("resize", onResize);

  return {
    setState(s: OrbState) {
      if (s !== state) {
        transitionEnergy = 1.0;
        state = s;
      }
    },
    setAnalyser(a: AnalyserNode) { analyser = a; },
    destroy() {
      window.removeEventListener("resize", onResize);
      renderer.dispose();
    },
  };
}