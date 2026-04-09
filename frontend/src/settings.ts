// Settings Panel — lazy-loaded slide-in from right

export function createSettingsPanel(): {
  open(): void;
  close(): void;
  toggle(): void;
  checkFirstTime(): void;
} {
  let panel: HTMLDivElement | null = null;
  let isOpen = false;

  function ensurePanel() {
    if (panel) return panel;
    panel = document.createElement("div");
    panel.className = "settings-panel";
    panel.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:24px">
        <h2>Settings</h2>
        <button class="btn" id="settings-close">✕</button>
      </div>

      <h3 style="color:rgba(14,165,233,0.5);font-size:12px;letter-spacing:1px;margin-bottom:12px">API KEYS</h3>
      <div class="field">
        <label>Anthropic API Key</label>
        <input type="password" id="key-anthropic" placeholder="sk-ant-..." />
        <button class="btn" id="test-anthropic" style="margin-top:6px">Test</button>
        <span id="test-anthropic-result" style="margin-left:8px;font-size:11px"></span>
      </div>
      <div class="field">
        <label>ElevenLabs API Key</label>
        <input type="password" id="key-elevenlabs" placeholder="ElevenLabs key..." />
      </div>
      <div class="field">
        <label>Fish Audio Key (optional)</label>
        <input type="password" id="key-fish" placeholder="Fish Audio key..." />
      </div>
      <button class="btn" id="save-keys" style="margin-bottom:24px">Save Keys</button>

      <h3 style="color:rgba(14,165,233,0.5);font-size:12px;letter-spacing:1px;margin-bottom:12px">STATUS</h3>
      <div id="status-list" style="margin-bottom:24px;font-size:13px"></div>

      <h3 style="color:rgba(14,165,233,0.5);font-size:12px;letter-spacing:1px;margin-bottom:12px">PREFERENCES</h3>
      <div class="field">
        <label>Your Name</label>
        <input type="text" id="pref-name" placeholder="Arthur" />
      </div>
      <div class="field">
        <label>Obsidian Vault Path</label>
        <input type="text" id="pref-obsidian" placeholder="C:\\Users\\...\\ObsidianVault" />
      </div>
      <div class="field">
        <label>Projects Directory</label>
        <input type="text" id="pref-projects" placeholder="C:\\Users\\...\\Desktop" />
      </div>
      <button class="btn" id="save-prefs">Save Preferences</button>

      <div style="margin-top:24px;padding-top:16px;border-top:1px solid rgba(14,165,233,0.1)">
        <h3 style="color:rgba(14,165,233,0.5);font-size:12px;letter-spacing:1px;margin-bottom:12px">SYSTEM</h3>
        <div id="system-info" style="font-size:12px;color:rgba(14,165,233,0.4)"></div>
      </div>
    `;
    document.body.appendChild(panel);

    // Events
    panel.querySelector("#settings-close")!.addEventListener("click", () => close());

    panel.querySelector("#save-keys")!.addEventListener("click", async () => {
      const keys = [
        { name: "ANTHROPIC_API_KEY", el: "#key-anthropic" },
        { name: "ELEVENLABS_API_KEY", el: "#key-elevenlabs" },
        { name: "FISH_API_KEY", el: "#key-fish" },
      ];
      for (const k of keys) {
        const val = (panel!.querySelector(k.el) as HTMLInputElement).value.trim();
        if (val) {
          await fetch("/api/settings/keys", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ key_name: k.name, key_value: val }),
          });
        }
      }
      refreshStatus();
    });

    panel.querySelector("#test-anthropic")!.addEventListener("click", async () => {
      const result = panel!.querySelector("#test-anthropic-result")!;
      result.textContent = "Testing...";
      try {
        const r = await fetch("/api/settings/test-anthropic", { method: "POST" });
        const d = await r.json();
        result.textContent = d.success ? "✓ Connected" : `✗ ${d.error}`;
        (result as HTMLElement).style.color = d.success ? "#22c55e" : "#ef4444";
      } catch { result.textContent = "✗ Failed"; }
    });

    panel.querySelector("#save-prefs")!.addEventListener("click", async () => {
      const data: Record<string, string> = {};
      const name = (panel!.querySelector("#pref-name") as HTMLInputElement).value.trim();
      const obs = (panel!.querySelector("#pref-obsidian") as HTMLInputElement).value.trim();
      const proj = (panel!.querySelector("#pref-projects") as HTMLInputElement).value.trim();
      if (name) data.user_name = name;
      if (obs) data.obsidian_vault_path = obs;
      if (proj) data.projects_dir = proj;
      await fetch("/api/settings/preferences", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      });
    });

    return panel;
  }

  async function refreshStatus() {
    try {
      const r = await fetch("/api/settings/status");
      const d = await r.json();
      const list = panel?.querySelector("#status-list");
      if (!list) return;
      list.innerHTML = `
        <div style="margin-bottom:6px"><span class="status-dot ${d.anthropic_key ? 'green' : 'red'}"></span>Anthropic API</div>
        <div style="margin-bottom:6px"><span class="status-dot ${d.elevenlabs_key ? 'green' : 'yellow'}"></span>ElevenLabs</div>
        <div style="margin-bottom:6px"><span class="status-dot ${d.claude_cli ? 'green' : 'yellow'}"></span>Claude CLI</div>
        <div style="margin-bottom:6px"><span class="status-dot ${d.outlook_available ? 'green' : 'yellow'}"></span>Outlook</div>
        <div style="margin-bottom:6px"><span class="status-dot ${d.obsidian_available ? 'green' : 'red'}"></span>Obsidian${d.obsidian_path ? ' — ' + d.obsidian_path : ''}</div>
      `;

      // Load preferences
      const pr = await fetch("/api/settings/preferences");
      const pd = await pr.json();
      if (pd.user_name) (panel!.querySelector("#pref-name") as HTMLInputElement).value = pd.user_name;
      if (pd.obsidian_vault_path) (panel!.querySelector("#pref-obsidian") as HTMLInputElement).value = pd.obsidian_vault_path;
      if (pd.projects_dir) (panel!.querySelector("#pref-projects") as HTMLInputElement).value = pd.projects_dir;
    } catch {}
  }

  function open() {
    ensurePanel();
    panel!.classList.add("open");
    isOpen = true;
    refreshStatus();
  }

  function close() {
    panel?.classList.remove("open");
    isOpen = false;
  }

  function toggle() { isOpen ? close() : open(); }

  async function checkFirstTime() {
    try {
      const r = await fetch("/api/settings/status");
      const d = await r.json();
      if (!d.anthropic_key) open();
    } catch {}
  }

  return { open, close, toggle, checkFirstTime };
}
