import { createOrb, OrbState } from "./orb";
import { createSocket } from "./ws";
import { VoiceInput, AudioPlayer } from "./voice";
import { createSettingsPanel } from "./settings";

type AppState = "idle" | "listening" | "thinking" | "speaking";

// ── Init ──
const canvas = document.getElementById("orb-canvas") as HTMLCanvasElement;
const statusEl = document.getElementById("status-text")!;
const errorEl = document.getElementById("error-text")!;

const orb = createOrb(canvas);
const socket = createSocket();
const audioPlayer = new AudioPlayer();
const voiceInput = new VoiceInput();
const settings = createSettingsPanel();

let currentState: AppState = "idle";
let isMuted = false;
let firstConnect = false;

// Connect audio analyser to orb
orb.setAnalyser(audioPlayer.getAnalyser());

// ── State Machine ──
function transition(to: AppState) {
  if (to === currentState) return;
  currentState = to;
  orb.setState(to as OrbState);

  switch (to) {
    case "idle":
      statusEl.textContent = "";
      setTimeout(() => { if (currentState === "idle" && !isMuted) voiceInput.resume(); }, 800);
      break;
    case "listening":
      statusEl.textContent = "listening";
      if (!isMuted) voiceInput.resume();
      break;
    case "thinking":
      statusEl.textContent = "thinking";
      voiceInput.pause();
      break;
    case "speaking":
      statusEl.textContent = "";
      voiceInput.pause();
      break;
  }
}

// ── Voice Input ──
voiceInput.onTranscript((text) => {
  audioPlayer.stop();
  socket.send({ type: "transcript", text, isFinal: true });
  transition("thinking");
});

voiceInput.onError((err) => {
  showError(err);
});

// ── Audio Player ──
audioPlayer.onFinished(() => transition("idle"));

// ── WebSocket Messages ──
socket.onMessage((msg) => {
  const type = msg.type as string;

  if (type === "audio") {
    if (msg.data) {
      transition("speaking");
      audioPlayer.enqueue(msg.data as string);
      if (msg.text) showToast(msg.text as string, 5000);
    } else {
      transition("idle");
    }
  }

  else if (type === "status") {
    const state = msg.state as string;
    if (state === "thinking" || state === "working") {
      transition("thinking");
      if (state === "working") statusEl.textContent = "working...";
    } else if (state === "idle") {
      transition("idle");
    }
  }

  else if (type === "text") {
    showToast(msg.text as string, 6000);
    transition("idle");
  }

  else if (type === "task_complete") {
    showToast(`✓ ${msg.name} done`, 4000);
  }

  else if (type === "action_queued") {
    showToast(`→ ${msg.action}`, 3000);
  }

  else if (type === "tts_fallback") {
    showToast(msg.message as string, 4000);
  }
});

socket.onConnectionChange((connected) => {
  if (connected) {
    if (firstConnect) showToast("✓ reconnected", 2000);
    firstConnect = true;
    transition("listening");
    voiceInput.start();
  } else if (firstConnect) {
    showToast("reconnecting to JARVIS…", 0);
    voiceInput.stop();
    transition("idle");
  }
});

// ── UI ──
const btnMute = document.getElementById("btn-mute")!;
const btnMenu = document.getElementById("btn-menu")!;
const menuDropdown = document.getElementById("menu-dropdown")!;

btnMute.addEventListener("click", () => {
  isMuted = !isMuted;
  btnMute.classList.toggle("muted", isMuted);
  if (isMuted) { voiceInput.pause(); }
  else { voiceInput.resume(); }
});

btnMenu.addEventListener("click", (e) => {
  e.stopPropagation();
  menuDropdown.style.display = menuDropdown.style.display === "none" ? "block" : "none";
});

document.addEventListener("click", () => { menuDropdown.style.display = "none"; });

document.getElementById("btn-settings")!.addEventListener("click", () => {
  settings.toggle();
  menuDropdown.style.display = "none";
});

document.getElementById("btn-restart")!.addEventListener("click", async () => {
  menuDropdown.style.display = "none";
  showToast("Restarting server...", 3000);
  await fetch("/api/restart", { method: "POST" });
  setTimeout(() => location.reload(), 4000);
});

document.getElementById("btn-fix-self")!.addEventListener("click", () => {
  menuDropdown.style.display = "none";
  socket.send({ type: "fix_self" });
});

// ── Helpers ──
let toastTimer: number | null = null;
const toastEl = (() => {
  const el = document.createElement("div");
  el.className = "toast";
  document.body.appendChild(el);
  return el;
})();

function showToast(text: string, duration: number) {
  toastEl.textContent = text;
  toastEl.classList.add("visible");
  if (toastTimer) clearTimeout(toastTimer);
  if (duration > 0) {
    toastTimer = window.setTimeout(() => toastEl.classList.remove("visible"), duration);
  }
}

function showError(text: string) {
  errorEl.textContent = text;
  errorEl.classList.add("visible");
  setTimeout(() => errorEl.classList.remove("visible"), 5000);
}

// ── Startup ──
setTimeout(() => {
  audioPlayer.ensureUnlocked();
  if (!isMuted) voiceInput.start();
  transition("listening");
}, 1000);

setTimeout(() => settings.checkFirstTime(), 2000);
