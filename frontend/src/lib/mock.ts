// Development only (`npm run dev` in a plain browser): a fake bridge with fake
// profiles, so the panel can be designed without Python. Addresses come from
// the documentation ranges; nothing here is real.

import type { Api, Row, Settings } from "./bridge";

const ru: Record<string, string> = {};

function row(name: string, extra: Partial<Row> = {}): Row {
  return {
    name,
    os: "windows",
    engine: "camoufox",
    proxy: "",
    scheme: "",
    wireguard: null,
    timezone: null,
    locale: null,
    tags: [],
    notes: "",
    status: "",
    folder: "",
    temporary: false,
    rotate: false,
    last: { at: null, ip: null, country: null },
    running: false,
    loading: false,
    failed: false,
    since: "",
    warmup: null,
    device: "1920x1080 · 8 CPU",
    encrypted: false,
    sealed: false,
    locked: false,
    ...extra,
  };
}

export function mockApi(): Api {
  const rows: Row[] = [
    row("shop-facebook-01", {
      proxy: "192.0.2.10:8080",
      scheme: "http",
      tags: ["fb", "us"],
      status: "active",
      running: true,
      since: "14:05",
      last: { at: "2026-10-29T14:05:00+03:00", ip: "192.0.2.10", country: "US" },
    }),
    row("shop-facebook-02", { proxy: "192.0.2.11:8080", scheme: "socks5", tags: ["fb"], status: "warming", running: true, warmup: { done: 3, total: 10 } }),
    row("tiktok-eu-01", { engine: "chrome", os: "macos", wireguard: "198.51.100.7:51820", timezone: "Europe/Berlin", locale: "de-DE", status: "new" }),
    row("ads-client-a", { proxy: "203.0.113.5:3128", scheme: "http", notes: "Client A, main account", encrypted: true, failed: true }),
    row("shopee-vn-07", { os: "linux", status: "banned", tags: ["shopee"], last: { at: "2026-10-28T09:12:00+03:00", ip: "203.0.113.9", country: "VN" } }),
    row("google-ads-03", { proxy: "198.51.100.20:1080", scheme: "socks5", loading: true, tags: ["google"], rotate: true }),
  ];
  for (let i = 1; i <= 14; i++) rows.push(row(`batch-${String(i).padStart(2, "0")}`, { tags: ["batch"], proxy: `192.0.2.${40 + i}:8000`, scheme: "http" }));
  const settings: Settings = {
    geo_guard: false,
    search_page: true,
    search_engine: "duckduckgo",
    backup_dir: "",
    backup_hours: 0,
    backup_keep: 7,
    last_backup: "",
    folders_closed: [],
    auto_update_check: true,
    update_asked: true,
    last_update_check: "",
    update_skipped: "",
    warmup_sites: ["google.com", "wikipedia.org", "bbc.com"],
    warmup_count: 10,
    language: "en",
    sound: true,
    sound_volume: 60,
    motion: "system",
    theme: "system",
    cursor: true,
  };
  const ok = async () => ({});
  const api: Partial<Api> = {
    boot: async () => {
      const strings = await fetch("/mock-strings.json").then((r) => (r.ok ? r.json() : ru)).catch(() => ru);
      const system_theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
      return { locked: location.hash === "#lock", language: "en", languages: [{ value: "en", label: "English" }, { value: "ru", label: "Русский" }], strings, settings, system_theme, version: "dev", platform: "linux", panel_restarts: 0 };
    },
    unlock: async (pw) => (pw === "pass" ? {} : { error: "Wrong password" }),
    unlock_recovery: async () => ({ error: "The recovery key does not match" }),
    start: ok,
    snapshot: async () => ({
      profiles: rows,
      help: location.hash === "#help" ? [{ id: "h1", profile: "shop-facebook-01", reason: "Solve the captcha on the login page, please." }] : [],
      master: false,
      update: null,
      installed: null,
      downloads: location.hash === "#download" ? [{ engine: "camoufox", done: 612368384, total: 1294875941, percent: 47 }] : [],
    }),
    log_history: async () => [
      { id: 1, at: "14:05:01", text: "Запускаю shop-facebook-01..." },
      { id: 2, at: "14:05:07", text: "Browser started" },
      { id: 3, at: "14:06:12", text: "[ads-client-a] LAUNCH_FAILED: proxy refused" },
    ],
    options: async () => ({
      statuses: ["", "new", "warming", "active", "paused", "banned"],
      folders: ["ads", "ads/fb"],
      extensions: [{ id: "ublock", name: "uBlock Origin", version: "1.60", engine: "camoufox" }],
      max_bulk: 500,
      warmup_counts: [3, 5, 10, 15, 20, 30],
      backup_hours: [0, 6, 12, 24, 72, 168],
      backup_keep: [3, 7, 14, 30],
    }),
    launch: async (name) => {
      const r = rows.find((x) => x.name === name)!;
      r.loading = !r.running;
      setTimeout(() => {
        r.loading = false;
        r.running = !r.running;
        r.since = "15:00";
        window.__cf?.push({ type: "changed" });
      }, 1200);
      return {};
    },
    settings: async () => settings,
    settings_update: async (changes) => Object.assign(settings, changes),
    set_language: async (code) => ({ language: code, strings: ru }),
    profile_detail: async (name) => ({
      name,
      proxy: "",
      os: "windows",
      engine: "camoufox",
      timezone: "",
      locale: "",
      tags: "",
      notes: "",
      status: "",
      start_urls: "",
      proxy_rotate_url: "",
      extensions: [],
      wireguard: null,
      running: false,
    }),
    mcp_info: async () => ({
      url: "http://127.0.0.1:8000/mcp",
      has_token: false,
      configs: [
        {
          id: "claude-code",
          name: "Claude Code",
          group: "main",
          where: "terminal",
          language: "bash",
          code: "claude mcp add --scope user --transport http cloutfox http://127.0.0.1:8000/mcp",
          connect: { available: true, kind: "command", target: "claude" },
        },
        {
          id: "codex",
          name: "Codex",
          group: "main",
          where: "~/.codex/config.toml",
          language: "toml",
          code: '[mcp_servers.cloutfox]\nurl = "http://127.0.0.1:8000/mcp"',
          note: "mcp_note_codex",
          connect: { available: true, kind: "file", target: "~/.codex/config.toml" },
        },
        {
          id: "gemini",
          name: "Gemini CLI",
          group: "main",
          where: "~/.gemini/settings.json",
          language: "json",
          code: '{"mcpServers":{"cloutfox":{"httpUrl":"http://127.0.0.1:8000/mcp"}}}',
          connect: { available: true, kind: "file", target: "~/.gemini/settings.json" },
        },
        {
          id: "opencode",
          name: "OpenCode",
          group: "main",
          where: "~/.config/opencode/opencode.json",
          language: "json",
          code: '{"mcp":{"servers":{"cloutfox":{"type":"remote"}}}}',
          note: "mcp_note_opencode",
          connect: { available: true, kind: "command", target: "opencode" },
        },
        {
          id: "cursor",
          name: "Cursor",
          group: "other",
          where: "~/.cursor/mcp.json",
          language: "json",
          code: '{"mcpServers":{"cloutfox":{"url":"http://127.0.0.1:8000/mcp"}}}',
          connect: { available: true, kind: "file", target: "~/.cursor/mcp.json" },
        },
        {
          id: "zed",
          name: "Zed",
          group: "other",
          where: "~/.config/zed/settings.json",
          language: "json",
          code: '{"context_servers":{"cloutfox":{"url":"http://127.0.0.1:8000/mcp"}}}',
          note: "mcp_note_zed",
          connect: { available: false, kind: "manual", target: "" },
        },
      ],
    }),
    mcp_health: async () => ({ ok: true }),
    mcp_connect: async (id: string) => ({ ok: true, name: id }),
    panel_ready: async () => ({}),
    folder_create: async () => ({}),
    folder_rename: async () => ({}),
    folder_delete: async () => ({}),
    profiles_move: async () => ({}),
    diagnostics_export: async () => ({ message: "dev: the file is not written" }),
    open_data_folder: async () => ({}),
    open_downloads: async () => ({}),
    update_check: async () => ({ available: false, current: "dev", latest: "dev", url: "", skipped: false, message: "dev: no updates" }),
    update_state: async () => ({
      stage: "idle",
      version: "",
      percent: 0,
      done: 0,
      total: 0,
      message: "",
      error: "",
    }),
    update_install: async () => ({ message: "dev: no download" }),
    update_dismiss: async () => ({}),
    restart_app: async () => ({ message: "dev: no restart" }),
    security_info: async () => ({ master: false, duress: false }),
    activity: async () => [],
    cookies_info: async () => ({ fingerprint: "Windows, 1920x1080, 8" }),
    fingerprint_check: async () => ({
      status: "warn",
      items: [
        { check: "webdriver", title: "Automation flag", status: "ok", detail: "" },
        { check: "user_agent", title: "User agent", status: "ok", detail: "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:135.0) Gecko/20100101 Firefox/135.0" },
        { check: "fonts", title: "System fonts", status: "ok", detail: "Segoe UI, Consolas" },
        { check: "webgl", title: "WebGL graphics", status: "ok", detail: "ANGLE (Intel, Intel(R) UHD Graphics 620 Direct3D11 vs_5_0 ps_5_0)" },
        { check: "timezone", title: "Timezone", status: "ok", detail: "Europe/Berlin" },
        { check: "language", title: "Language", status: "warn", detail: "en-US with an exit in DE" },
        { check: "exit_ip", title: "Exit IP", status: "ok", detail: "203.0.113.10 · DE" },
      ],
    }),
    fingerprint_test_page: async () => ({ message: "Opened" }),
    import_file_pick: async () => ({
      file: "adspower-export.xlsx",
      total: 3,
      count: 3,
      cookies: 2,
      used: [
        { field: "Name", column: "name" },
        { field: "Proxy", column: "proxy" },
        { field: "Cookies", column: "cookie" },
        { field: "Folder", column: "group" },
      ],
      ignored: ["ua", "username", "password"],
      problems: ["Row 3, shop-03: proxy type 'ssh' is not supported; created without a proxy"],
      sample: [
        { name: "shop-01", proxy: "socks5://203.0.113.10:1080", folder: "Shops", tags: "us", cookies: true },
        { name: "shop-02", proxy: "http://203.0.113.11:8080", folder: "Shops", tags: "", cookies: true },
        { name: "shop-03", proxy: "", folder: "", tags: "", cookies: false },
      ],
    }),
    encryption_info: async () => ({ encrypted: false, key_by: [], needs_password: false, master: false, ram: true, running: false }),
    warmup_info: async () => ({ count: 10, shared: 3 }),
  };
  return new Proxy(api as Api, {
    get(target, prop: string) {
      // Not a thenable: resolving a promise with it would wait for a `then` forever.
      if (prop === "then") return undefined;
      return (target as unknown as Record<string, unknown>)[prop] ?? (async () => ({}));
    },
  });
}
