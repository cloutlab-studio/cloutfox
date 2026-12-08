<script lang="ts">
  import Field from "../../components/Field.svelte";
  import Select from "../../components/Select.svelte";
  import Switch from "../../components/Switch.svelte";
  import { t } from "../../lib/i18n.svelte";
  import { app, saveSettings } from "../../lib/store.svelte";
  import Section from "./Section.svelte";

  let { index }: { index: number } = $props();
  const s = $derived(app.settings!);
</script>

<Section title={t("settings_launch")} icon="shield" {index}>
  <Switch checked={s.geo_guard} label={t("geo_guard")} onchange={(v) => saveSettings({ geo_guard: v })} />
  <p class="hint">{t("geo_guard_hint")}</p>
  <Switch checked={s.search_page} label={t("search_page")} onchange={(v) => saveSettings({ search_page: v })} />
  <p class="hint">{t("search_page_hint")}</p>
  <Field label={t("search_page_engine")} hint={t("search_page_engine_hint")}>
    <Select
      value={s.search_engine}
      options={[
        { value: "duckduckgo", label: t("search_page_duckduckgo") },
        { value: "google", label: t("search_page_google") },
      ]}
      disabled={!s.search_page}
      onchange={(v) => saveSettings({ search_engine: v as "duckduckgo" | "google" })}
    />
  </Field>
</Section>
