<script lang="ts">
  import Counter from "../components/Counter.svelte";
  import Icon, { type IconName } from "../components/Icon.svelte";
  import Kbd from "../components/Kbd.svelte";
  import * as act from "../lib/actions";
  import { fox } from "../lib/assets";
  import { filterCounts } from "../lib/filters";
  import { flatten, folderTree, rootCount } from "../lib/folders";
  import { t } from "../lib/i18n.svelte";
  import { play } from "../lib/sound";
  import {
    app,
    previewTheme,
    saveSettings,
    saveTheme,
    setFilter,
    setFolder,
    type Page,
  } from "../lib/store.svelte";
  import { toast } from "../lib/toast.svelte";

  let { onpalette }: { onpalette: () => void } = $props();

  const running = $derived(app.rows.filter((r) => r.running).length);
  const filters = $derived(filterCounts(app.rows));
  const pages: { id: Page; icon: IconName; label: string }[] = $derived([
    { id: "profiles", icon: "users", label: t("nav_profiles") },
    { id: "log", icon: "log", label: t("activity_log") },
    { id: "agents", icon: "bot", label: t("nav_agents") },
  ]);

  async function switchTheme(): Promise<void> {
    if (!app.settings) return;
    const next = app.theme === "dark" ? "light" : "dark";
    previewTheme(next);
    play("toggle");
    const error = await saveTheme(next);
    if (error) {
      previewTheme(app.settings?.theme ?? "system");
      toast(error, "error");
    }
  }

  function filterLabel(id: string): string {
    if (id.startsWith("tag:")) return `#${id.slice(4)}`;
    if (id.startsWith("status:")) return t(`status_${id.slice(7)}`);
    return t(`filter_${id}`);
  }

  const atRoot = $derived(rootCount(app.rows));
  const tree = $derived(folderTree(app.rows, app.options?.folders ?? []));
  const closed = $derived(new Set(app.settings?.folders_closed ?? []));
  const nodes = $derived(flatten(tree).filter((n) => !insideClosed(n.path, closed)));
  let over = $state<string | null>(null);

  function insideClosed(path: string, shut: Set<string>): boolean {
    const parts = path.split("/");
    for (let i = 1; i < parts.length; i++) if (shut.has(parts.slice(0, i).join("/"))) return true;
    return false;
  }

  function pick(folder: string | null) {
    setFolder(folder);
    app.page = "profiles";
  }

  async function twist(path: string) {
    const next = new Set(closed);
    next.has(path) ? next.delete(path) : next.add(path);
    await saveSettings({ folders_closed: [...next] });
  }

  function dragover(e: DragEvent, folder: string) {
    if (!e.dataTransfer?.types.includes("application/x-cloutfox-profiles")) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "move";
    over = folder;
  }

  function drop(e: DragEvent, folder: string) {
    e.preventDefault();
    over = null;
    const raw = e.dataTransfer?.getData("application/x-cloutfox-profiles");
    if (!raw) return;
    try {
      const names = JSON.parse(raw) as string[];
      if (Array.isArray(names) && names.length) void act.moveProfilesTo(names, folder);
    } catch {
      // Someone dragged text, not profiles.
    }
  }

  function go(page: Page) {
    if (app.page === page) return;
    app.page = page;
    play("toggle");
  }
</script>

<nav class="rail">
  <div class="brand">
    <img src={fox} alt="" class="logo" />
    <div>
      <div class="display name">CloutFox</div>
      <div class="mono tag">{t("app_subtitle")}</div>
    </div>
  </div>

  <div class="stats">
    <div class="stat">
      <span class="num display"><Counter value={app.rows.length} /></span>
      <span class="label">{t("stat_profiles")}</span>
    </div>
    <div class="stat" class:live={running > 0}>
      <span class="num display"><Counter value={running} /></span>
      <span class="label">{t("stat_running")}</span>
    </div>
  </div>

  <button type="button" class="primary" data-press onclick={act.create}>
    <Icon name="plus" size={18} />
    <span>{t("new_profile")}</span>
    <Kbd keys="N" />
  </button>
  <div class="quick">
    <button type="button" data-press title={t("bulk_create_btn")} onclick={act.bulkCreate}><Icon name="layers" size={16} /><span>{t("bulk_short")}</span></button>
    <button type="button" data-press title={t("import")} onclick={act.importProfiles}><Icon name="import" size={16} /><span>{t("import")}</span></button>
    <button type="button" data-press title={t("export")} onclick={() => act.exportProfiles()}><Icon name="export" size={16} /><span>{t("export")}</span></button>
  </div>

  <ul class="pages">
    {#each pages as p (p.id)}
      <li>
        <button type="button" class:on={app.page === p.id} data-press onclick={() => go(p.id)}>
          <Icon name={p.icon} size={17} />
          <span>{p.label}</span>
          {#if p.id === "agents" && app.help.length}<i class="ping"></i>{/if}
        </button>
      </li>
    {/each}
  </ul>

  <div class="middle">
  <div class="folders">
    <div class="headrow">
      <span class="label head">{t("folders_title")}</span>
      <button
        type="button"
        class="add"
        title={t("folder_add")}
        data-press
        onclick={() => act.folderAdd(app.folder ?? "")}
      >
        <Icon name="plus" size={12} />
      </button>
    </div>
    <ul>
      <li>
        <button type="button" class="rootrow" class:on={app.folder === null} data-press onclick={() => pick(null)}>
          <Icon name="layers" size={14} />
          <span class="fname">{t("filter_all")}</span>
          <span class="fcount mono">{app.rows.length}</span>
        </button>
      </li>
      <li
        class:over={over === ""}
        ondrop={(e) => drop(e, "")}
        ondragover={(e) => dragover(e, "")}
        ondragleave={() => (over = null)}
      >
        <button type="button" class="rootrow" class:on={app.folder === ""} data-press onclick={() => pick("")}>
          <Icon name="file" size={14} />
          <span class="fname">{t("folder_root")}</span>
          <span class="fcount mono">{atRoot}</span>
        </button>
      </li>
      {#each nodes as node (node.path)}
        <li
          class:over={over === node.path}
          ondrop={(e) => drop(e, node.path)}
          ondragover={(e) => dragover(e, node.path)}
          ondragleave={() => (over = null)}
        >
          <div class="frow" class:on={app.folder === node.path} style:--depth={node.depth}>
            {#if node.children.length}
              <button type="button" class="chev" title={t("folders_title")} onclick={() => twist(node.path)}>
                <Icon name={closed.has(node.path) ? "chevron" : "down"} size={11} />
              </button>
            {:else}
              <span class="dot"></span>
            {/if}
            <button type="button" class="main" data-press onclick={() => pick(node.path)}>
              <Icon name="folder" size={14} />
              <span class="fname">{node.name}</span>
              <span class="fcount mono">{node.count}</span>
            </button>
            <span class="acts">
              <button type="button" title={t("folder_rename")} onclick={() => act.folderRename(node.path)}>
                <Icon name="edit" size={12} />
              </button>
              <button type="button" title={t("folder_delete")} onclick={() => void act.folderRemove(node.path)}>
                <Icon name="trash" size={12} />
              </button>
            </span>
          </div>
        </li>
      {/each}
    </ul>
  </div>

  <div class="filters">
    <div class="headrow"><span class="label head">{t("filter_title")}</span></div>
    <ul>
      {#each filters as f (f.id)}
        <li>
          <button
            type="button"
            class:on={app.filter === f.id}
            data-press
            onclick={() => {
              setFilter(f.id);
              app.page = "profiles";
            }}
          >
            <span class="fname">{filterLabel(f.id)}</span>
            <span class="fcount mono">{f.count}</span>
          </button>
        </li>
      {/each}
    </ul>
  </div>

  </div>

  <div class="foot">
    <div class="row">
      <button
        type="button"
        class="square sound"
        class:off={!app.settings?.sound}
        title={app.settings?.sound ? t("sound_off") : t("sound_on")}
        data-press
        onclick={async () => {
          await saveSettings({ sound: !app.settings?.sound });
          play("toggle");
        }}
      >
        <Icon name={app.settings?.sound ? "volume" : "mute"} size={17} />
      </button>
      <button
        type="button"
        class="square command"
        title={t("palette_open")}
        aria-label={t("palette_open")}
        data-press
        onclick={onpalette}
      >
        <Icon name="command" size={16} />
      </button>
    </div>
    <div class="footbottom">
      <button
        type="button"
        class="settings"
        class:on={app.page === "settings"}
        data-press
        onclick={() => go("settings")}
      >
        <Icon name="cog" size={16} />
        <span>{t("settings")}</span>
      </button>
      <button
        type="button"
        class="square theme"
        data-theme-control
        title={app.theme === "dark" ? t("theme_to_light") : t("theme_to_dark")}
        aria-label={app.theme === "dark" ? t("theme_to_light") : t("theme_to_dark")}
        data-press
        onclick={switchTheme}
      >
        {#key app.theme}
          <span class="theme-icon">
            <Icon name={app.theme === "dark" ? "moon" : "sun"} size={17} />
          </span>
        {/key}
      </button>
      <span class="ver mono">v{app.version}</span>
    </div>
  </div>
</nav>

<style>
  .rail button:focus-visible {
    outline-color: var(--t-accent);
  }
  .rail {
    width: 256px;
    height: 100%;
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding: 18px 16px 12px;
    background: var(--rail);
    color: var(--rail-ink);
    border-right: var(--t-border-w) solid var(--t-line);
    overflow: hidden;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 12px;
  }
  .logo {
    width: 46px;
    height: 46px;
    transition: transform 0.6s var(--t-ease);
  }
  .brand:hover .logo {
    transform: rotate(-12deg) scale(1.1);
  }
  .name {
    font-size: 24px;
  }
  .tag {
    margin-top: 3px;
    font-size: 10.5px;
    color: var(--rail-muted);
    text-transform: uppercase;
    letter-spacing: 0.06em;
  }
  .stats {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    border: 2px solid var(--rail-line);
  }
  @media (max-height: 760px) {
    .stats {
      display: none;
    }
  }
  .stat {
    display: grid;
    gap: 4px;
    padding: 10px 12px;
  }
  .stat + .stat {
    border-left: 2px solid var(--rail-line);
  }
  .num {
    font-size: 34px;
  }
  .stat .label {
    color: var(--rail-muted);
    font-size: 10px;
  }
  .stat.live {
    background: var(--live);
  }
  .stat.live .num,
  .stat.live .label {
    color: var(--on-live);
  }
  .stat.live .label {
    opacity: 0.92;
  }
  .primary {
    display: flex;
    align-items: center;
    gap: 10px;
    height: 46px;
    padding: 0 12px;
    border: 2px solid var(--t-accent);
    background: var(--t-accent);
    color: var(--t-on-accent);
    box-shadow: 5px 5px 0 var(--t-accent-2);
    font: 600 12.5px var(--font-mono);
    text-transform: uppercase;
    letter-spacing: 0.06em;
    transition:
      transform var(--t-dur) var(--t-ease),
      box-shadow var(--t-dur) var(--t-ease);
  }
  .primary span {
    flex: 1;
    text-align: left;
  }
  .primary:hover {
    transform: translate(-2px, -2px) rotate(-1deg);
    box-shadow: 7px 7px 0 var(--t-accent-2);
  }
  .primary:active {
    transform: translate(5px, 5px);
    box-shadow: none;
  }
  .quick {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 6px;
    margin-top: -6px;
  }
  .quick button {
    display: grid;
    justify-items: center;
    gap: 4px;
    padding: 8px 2px 7px;
    border: 2px solid var(--rail-line);
    background: var(--rail-deep);
    color: var(--rail-ink);
    font: 600 9.5px var(--font-mono);
    text-transform: uppercase;
    letter-spacing: 0.04em;
    transition:
      border-color 0.12s linear,
      transform var(--t-dur) var(--t-ease);
  }
  .quick button span {
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .quick button:hover {
    border-color: var(--t-accent);
    color: var(--t-accent);
    transform: translateY(-2px);
  }
  .pages,
  .filters ul {
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .pages {
    display: grid;
    gap: 2px;
  }
  .pages button {
    position: relative;
    width: 100%;
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 8px 10px;
    border: 0;
    background: none;
    color: var(--rail-ink);
    font: 600 12px var(--font-mono);
    text-transform: uppercase;
    letter-spacing: 0.06em;
    text-align: left;
    transition:
      background-color 0.12s linear,
      padding var(--t-dur) var(--t-ease);
  }
  .pages button:hover {
    padding-left: 16px;
    color: var(--t-accent);
  }
  .pages button.on {
    background: var(--t-accent);
    color: var(--t-on-accent);
    padding-left: 16px;
  }
  .ping {
    position: absolute;
    right: 10px;
    width: 10px;
    height: 10px;
    background: var(--t-accent-2);
    animation: blink 0.8s steps(1) infinite;
    animation-play-state: var(--loops);
  }
  .middle {
    flex: 1;
    min-height: 0;
    display: flex;
    flex-direction: column;
    gap: 12px;
    margin-right: -8px;
    padding-right: 8px;
    overflow-y: auto;
  }
  .folders {
    flex: 0 1 auto;
    min-height: 96px;
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding-top: 12px;
    border-top: 2px solid var(--rail-line);
  }
  .headrow {
    display: flex;
    align-items: center;
    justify-content: space-between;
    min-height: 24px;
    padding: 0 8px;
  }
  .add {
    display: grid;
    place-items: center;
    width: 24px;
    height: 24px;
    border: 1.5px solid var(--rail-line);
    background: var(--rail-deep);
    color: var(--rail-muted);
  }
  .add:hover {
    border-color: var(--t-accent);
    color: var(--t-accent);
  }
  .folders ul,
  .filters ul {
    min-height: 0;
    margin: 0 -8px 0 0;
    padding: 0 8px 0 0;
    overflow-y: auto;
  }
  .folders ul {
    list-style: none;
  }
  .folders li.over {
    outline: 2px dashed var(--t-accent);
    outline-offset: -2px;
  }
  .rootrow,
  .frow {
    display: flex;
    align-items: center;
    gap: 8px;
    width: 100%;
    padding: 6px 8px;
    border: 0;
    background: none;
    color: var(--rail-ink);
    font-size: 13px;
    text-align: left;
  }
  .frow {
    padding-left: calc(8px + var(--depth) * 14px);
  }
  .main {
    display: flex;
    flex: 1;
    align-items: center;
    gap: 8px;
    min-width: 0;
    padding: 0;
    border: 0;
    background: none;
    color: inherit;
    font: inherit;
    text-align: left;
  }
  .main:hover .fname {
    text-decoration: underline;
    text-decoration-thickness: 2px;
    text-underline-offset: 3px;
    text-decoration-color: var(--t-accent-2);
  }
  .chev {
    display: grid;
    place-items: center;
    width: 16px;
    height: 16px;
    padding: 0;
    border: 0;
    background: none;
    color: var(--rail-muted);
  }
  .chev:hover {
    color: var(--t-accent);
  }
  .dot {
    width: 16px;
  }
  .acts {
    display: none;
    gap: 2px;
  }
  .frow:hover .acts {
    display: flex;
  }
  .acts button {
    display: grid;
    place-items: center;
    width: 18px;
    height: 18px;
    padding: 0;
    border: 0;
    background: none;
    color: var(--rail-muted);
  }
  .acts button:hover {
    color: var(--t-accent);
  }
  .folders .on {
    background: var(--rail-deep);
    box-shadow: inset 4px 0 0 var(--t-accent);
  }
  .filters {
    flex: 1 1 auto;
    min-height: 120px;
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding-top: 12px;
    border-top: 2px solid var(--rail-line);
  }
  .head {
    color: var(--rail-muted);
    font-size: 10px;
  }
  .middle::-webkit-scrollbar-track,
  .folders ul::-webkit-scrollbar-track,
  .filters ul::-webkit-scrollbar-track {
    background: var(--rail);
    border-left: 0;
  }
  .middle::-webkit-scrollbar-thumb,
  .folders ul::-webkit-scrollbar-thumb,
  .filters ul::-webkit-scrollbar-thumb {
    background: var(--rail-line);
    border-color: var(--rail);
  }
  .filters button {
    width: 100%;
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 6px 8px;
    border: 0;
    background: none;
    color: var(--rail-ink);
    font-size: 13px;
    text-align: left;
  }
  .filters button:hover .fname {
    text-decoration: underline;
    text-decoration-thickness: 2px;
    text-underline-offset: 3px;
    text-decoration-color: var(--t-accent-2);
  }
  .fname {
    flex: 1;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .fcount {
    min-width: 28px;
    padding: 1px 5px;
    border: 1.5px solid var(--rail-line);
    font-size: 11px;
    text-align: center;
    color: var(--rail-muted);
  }
  .filters button.on {
    background: var(--rail-deep);
    box-shadow: inset 4px 0 0 var(--t-accent);
  }
  .filters button.on .fcount {
    background: var(--t-accent);
    border-color: var(--t-accent);
    color: var(--t-on-accent);
  }
  .foot {
    display: grid;
    gap: 8px;
    padding-top: 10px;
    border-top: 2px solid var(--rail-line);
  }
  .row {
    display: grid;
    grid-template-columns: 38px 38px;
    gap: 6px;
  }
  .row .square {
    height: 38px;
  }
  .square {
    width: 38px;
    display: grid;
    place-items: center;
    border: 2px solid var(--rail-line);
    background: var(--rail-deep);
    color: var(--t-accent);
  }
  .command {
    color: var(--rail-muted);
  }
  .sound.off {
    color: var(--rail-muted);
  }
  .square:hover {
    border-color: var(--t-accent);
  }
  .command:hover {
    color: var(--t-accent);
  }
  .theme-icon {
    display: grid;
    place-items: center;
    animation: theme-icon 0.34s var(--t-ease);
    transition: transform var(--t-dur) var(--t-ease);
  }
  .theme:hover .theme-icon {
    transform: rotate(18deg);
  }
  .footbottom {
    display: grid;
    grid-template-columns: 1fr 38px auto;
    align-items: center;
    gap: 8px;
  }
  .footbottom .theme {
    height: 40px;
  }
  .settings {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 8px 10px;
    border: 2px solid var(--rail-line);
    background: none;
    color: var(--rail-ink);
    font: 600 12px var(--font-mono);
    text-transform: uppercase;
    letter-spacing: 0.06em;
    text-align: left;
    transition:
      transform var(--t-dur) var(--t-ease),
      border-color var(--t-dur-fast) linear,
      background-color var(--t-dur-fast) linear,
      color var(--t-dur-fast) linear;
  }
  .settings span {
    flex: 1;
  }
  .settings:hover {
    border-color: var(--t-accent);
    color: var(--t-accent);
    transform: translateX(2px);
  }
  .settings.on {
    border-color: var(--t-accent);
    background: var(--t-accent);
    color: var(--t-on-accent);
  }
  .ver {
    font-size: 10px;
    color: var(--rail-muted);
    opacity: 0.62;
  }
  @keyframes theme-icon {
    from {
      opacity: 0;
      transform: rotate(-70deg) scale(0.55);
    }
  }
</style>
