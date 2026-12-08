<script lang="ts">
  import { slide } from "svelte/transition";
  import Button from "../components/Button.svelte";
  import Field from "../components/Field.svelte";
  import Icon from "../components/Icon.svelte";
  import Input from "../components/Input.svelte";
  import Modal from "../components/Modal.svelte";
  import Segmented from "../components/Segmented.svelte";
  import Select from "../components/Select.svelte";
  import Textarea from "../components/Textarea.svelte";
  import { py, type ImportPreview } from "../lib/bridge";
  import { t } from "../lib/i18n.svelte";
  import { app } from "../lib/store.svelte";
  import { toast } from "../lib/toast.svelte";

  let { close }: { close: (v?: boolean) => void } = $props();

  let form = $state({
    mode: "pattern",
    pattern: "fb-{n}",
    count: "10",
    start: "1",
    proxies: "",
    proxy_mode: "order",
    tags: "",
    status: "",
    timezone: "",
    locale: "",
    text: "",
    os_type: "windows",
    engine: "camoufox",
  });
  let error = $state<string | null>(null);
  let busy = $state(false);
  let picked = $state<ImportPreview | null>(null);
  let picking = $state(false);

  // Where the export comes from: the tile only picks the instructions shown,
  // the importer itself recognizes any of these files by their columns.
  const SOURCES = [
    { id: "adspower", name: "AdsPower", mark: "AP", formats: "XLSX · TXT" },
    { id: "dolphin", name: "Dolphin Anty", mark: "DA", formats: "CSV · JSON" },
    { id: "gologin", name: "GoLogin", mark: "GL", formats: "XLSX · CSV" },
    { id: "multilogin", name: "Multilogin", mark: "ML", formats: "CSV" },
    { id: "other", name: t("import_source_other"), mark: "", formats: "CSV · XLSX · JSON" },
  ] as const;
  let source = $state<(typeof SOURCES)[number]["id"]>("adspower");

  async function pick() {
    picking = true;
    error = null;
    const result = await py().import_file_pick();
    picking = false;
    if (result.cancelled) return;
    if (result.error) return (error = result.error);
    picked = result as ImportPreview;
  }

  // A preview of the names the pattern gives.
  const preview = $derived.by(() => {
    const n = Math.min(Number(form.count) || 0, 4);
    const first = Number(form.start) || 1;
    const width = String(first + (Number(form.count) || 0) - 1).length;
    if (!form.pattern.includes("{n}") || n < 1) return "";
    const names = Array.from({ length: n }, (_, i) =>
      form.pattern.replace("{n}", String(first + i).padStart(Math.max(2, width), "0")),
    );
    return names.join(", ") + ((Number(form.count) || 0) > n ? ", ..." : "");
  });

  async function create() {
    if (form.mode === "file" && !picked) return (error = t("import_file_none"));
    busy = true;
    error = null;
    const result = await py().bulk_create(form);
    busy = false;
    if (result.error) return (error = result.error);
    toast(result.message ?? "", "ok");
    close(true);
  }
</script>

<Modal title={t("bulk_create_title")} subtitle={t("bulk_create_subtitle")} width={600} onclose={() => close()}>
  <Segmented
    bind:value={form.mode}
    options={[
      { value: "pattern", label: t("bulk_mode_pattern") },
      { value: "list", label: t("bulk_mode_list") },
      { value: "file", label: t("bulk_mode_file") },
    ]}
  />
  {#if form.mode === "pattern"}
    <div class="grid" transition:slide={{ duration: 260 }}>
      <div class="three">
        <Field label={t("bulk_pattern")} hint={t("bulk_pattern_hint")}>
          <Input bind:value={form.pattern} mono />
        </Field>
        <Field label={t("bulk_count")}>
          <Input bind:value={form.count} mono type="number" />
        </Field>
        <Field label={t("bulk_start")}>
          <Input bind:value={form.start} mono type="number" />
        </Field>
      </div>
      {#if preview}<p class="preview mono">→ {preview}</p>{/if}
      <Field label={t("bulk_proxies")} hint={t("bulk_proxies_hint")}>
        <Textarea bind:value={form.proxies} rows={4} mono placeholder="socks5://user:pass@203.0.113.10:1080" />
      </Field>
      <div class="two">
        <Field label={t("proxy_mode")}>
          <Select
            bind:value={form.proxy_mode}
            options={[
              { value: "order", label: t("proxy_mode_order") },
              { value: "random", label: t("proxy_mode_random") },
            ]}
          />
        </Field>
        <Field label={t("status")}>
          <Select
            bind:value={form.status}
            options={(app.options?.statuses ?? [""]).map((s) => ({ value: s, label: s ? t(`status_${s}`) : t("status_none") }))}
          />
        </Field>
      </div>
      <div class="three">
        <Field label={t("tags")}><Input bind:value={form.tags} placeholder="fb, us" /></Field>
        <Field label={t("timezone_optional")}><Input bind:value={form.timezone} mono placeholder="Europe/Berlin" /></Field>
        <Field label={t("locale_optional")}><Input bind:value={form.locale} mono placeholder="de-DE" /></Field>
      </div>
    </div>
  {:else if form.mode === "file"}
    <div class="grid" transition:slide={{ duration: 260 }}>
      <div class="sources" role="radiogroup" aria-label={t("import_source_label")}>
        {#each SOURCES as s (s.id)}
          <button
            type="button"
            class="source"
            class:on={source === s.id}
            role="radio"
            aria-checked={source === s.id}
            data-press
            onclick={() => (source = s.id)}
          >
            <span class="mark {s.id}" aria-hidden="true">
              {#if s.mark}{s.mark}{:else}<Icon name="file" size={18} />{/if}
            </span>
            <span class="sname">{s.name}</span>
            <span class="formats mono">{s.formats}</span>
          </button>
        {/each}
      </div>
      <p class="how">{t(`import_how_${source}`)}</p>
      <div class="pick">
        <Button variant={picked ? "outline" : "accent"} icon="import" busy={picking} onclick={pick}>
          {picked ? t("import_file_other") : t("import_file_pick")}
        </Button>
        {#if picked}
          <span class="summary mono">
            {t("import_file_summary", { file: picked.file, count: picked.count, cookies: picked.cookies })}
          </span>
        {/if}
      </div>
      {#if !picked}<p class="carries">{t("import_file_hint")}</p>{/if}
      {#if picked}
        {#if picked.sample.length}
          <div class="table-wrap">
            <table class="mono">
              <tbody>
                {#each picked.sample as row (row.name)}
                  <tr>
                    <td class="name">{row.name}</td>
                    <td>{row.proxy || "·"}</td>
                    <td>{row.folder}</td>
                    <td>{row.tags}</td>
                    <td class="ck">{row.cookies ? t("import_field_cookies") : ""}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
          </div>
        {/if}
        <dl class="cols">
          <dt class="label">{t("import_file_columns")}</dt>
          <dd class="mono">{picked.used.map((u) => `${u.field} ← ${u.column}`).join(" · ") || "·"}</dd>
          {#if picked.ignored.length}
            <dt class="label">{t("import_file_ignored")}</dt>
            <dd class="mono">{picked.ignored.join(", ")}</dd>
          {/if}
        </dl>
        {#if picked.problems.length}
          <div class="problems">
            <span class="label">{t("import_file_problems")}</span>
            <ul class="mono">
              {#each picked.problems as problem, i (i)}<li>{problem}</li>{/each}
            </ul>
          </div>
        {/if}
      {/if}
    </div>
  {:else}
    <div transition:slide={{ duration: 260 }}>
      <Field label={t("bulk_list")} hint={t("bulk_list_hint")}>
        <Textarea bind:value={form.text} rows={8} mono placeholder="fb-01;socks5://user:pass@203.0.113.10:1080;fb,us;note" />
      </Field>
    </div>
  {/if}
  <div class="two">
    <Field label={t("browser_engine")}>
      <Segmented
        bind:value={form.engine}
        options={[
          { value: "camoufox", label: "Camoufox" },
          { value: "chrome", label: "Chrome" },
        ]}
      />
    </Field>
    <Field label={t("operating_system")}>
      <Segmented
        bind:value={form.os_type}
        options={[
          { value: "windows", label: "Win" },
          { value: "macos", label: "Mac" },
          { value: "linux", label: "Linux" },
        ]}
      />
    </Field>
  </div>
  {#if error}<p class="err">{error}</p>{/if}
  {#snippet actions()}
    <Button variant="ghost" onclick={() => close()}>{t("cancel")}</Button>
    <Button variant="accent" icon="layers" {busy} disabled={form.mode === "file" && !picked?.count} onclick={create}>
      {t("bulk_create_btn")}
    </Button>
  {/snippet}
</Modal>

<style>
  .grid {
    display: grid;
    gap: 14px;
  }
  .two {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    gap: 14px;
  }
  .three {
    display: grid;
    grid-template-columns: minmax(0, 2fr) minmax(0, 1fr) minmax(0, 1fr);
    gap: 14px;
  }
  .preview {
    margin: -4px 0 0;
    padding: 6px 10px;
    border: 1px solid var(--rail-line);
    background: var(--rail);
    color: var(--t-accent);
    font-size: 12px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .sources {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 8px;
  }
  .source {
    display: grid;
    align-content: start;
    justify-items: start;
    gap: 4px;
    min-width: 0;
    padding: 10px 10px 8px;
    border: 2px solid var(--t-key);
    background: var(--t-surface);
    color: var(--t-fg);
    text-align: left;
    box-shadow: 0 0 0 var(--t-key);
    transition:
      transform var(--t-dur-fast) var(--t-ease-out),
      box-shadow var(--t-dur-fast) var(--t-ease-out),
      background-color var(--t-dur-fast);
  }
  .source:hover {
    transform: translate(-2px, -2px);
    box-shadow: 4px 4px 0 var(--t-key);
  }
  .source:active {
    transform: none;
    box-shadow: 0 0 0 var(--t-key);
  }
  .source.on {
    background: var(--t-accent);
    color: var(--t-on-accent);
    box-shadow: 4px 4px 0 var(--t-key);
    transform: translate(-2px, -2px);
  }
  .source:focus-visible {
    outline: 2px solid var(--t-focus);
    outline-offset: 2px;
  }
  .mark {
    display: grid;
    place-items: center;
    width: 36px;
    height: 36px;
    margin-bottom: 4px;
    border: 2px solid var(--t-line);
    font: 900 14px/1 var(--font-display);
    letter-spacing: -0.02em;
    color: var(--src-ink);
  }
  .mark.adspower {
    background: var(--src-adspower);
  }
  .mark.dolphin {
    background: var(--src-dolphin);
  }
  .mark.gologin {
    background: var(--src-gologin);
  }
  .mark.multilogin {
    background: var(--src-multilogin);
  }
  .mark.other {
    background: var(--t-surface);
    color: var(--t-fg);
  }
  .sname {
    max-width: 100%;
    min-height: 2.4em;
    font-size: 13px;
    font-weight: 700;
    line-height: 1.2;
    overflow-wrap: anywhere;
  }
  .formats {
    font-size: 10px;
    color: var(--t-muted);
  }
  .on .formats {
    color: var(--t-on-accent);
    opacity: 0.72;
  }
  .how {
    margin: 0;
    padding: 8px 12px;
    border-left: 3px solid var(--t-line);
    background: var(--t-surface);
    font-size: 13px;
    line-height: 1.45;
  }
  .carries {
    margin: 0;
    font-size: 12px;
    line-height: 1.45;
    color: var(--t-muted);
  }
  .pick {
    display: flex;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
  }
  .summary {
    font-size: 12px;
    font-weight: 600;
  }
  .table-wrap {
    border: 2px solid var(--t-line);
    background: var(--t-surface);
    max-height: 168px;
    overflow: auto;
  }
  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 12px;
  }
  td {
    padding: 5px 8px;
    border-bottom: 1px solid var(--rule-soft);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    max-width: 180px;
  }
  tr:last-child td {
    border-bottom: 0;
  }
  .name {
    font-weight: 700;
  }
  .ck {
    color: var(--success);
  }
  .cols {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    gap: 4px 12px;
    margin: 0;
    font-size: 12px;
  }
  .cols dt {
    padding-top: 1px;
  }
  .cols dd {
    margin: 0;
    overflow-wrap: anywhere;
  }
  .problems {
    display: grid;
    gap: 4px;
  }
  .label {
    font-size: 12px;
    font-weight: 700;
  }
  .problems ul {
    margin: 0;
    padding: 6px 8px 6px 22px;
    max-height: 96px;
    overflow: auto;
    font-size: 12px;
    border-left: 3px solid var(--warning);
    background: var(--warn-tint);
    color: var(--warn-text);
  }
  .err {
    margin: 0;
    color: var(--error);
    font-weight: 600;
    animation: shake 0.4s;
  }
</style>
