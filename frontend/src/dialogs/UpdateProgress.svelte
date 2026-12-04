<script lang="ts">
  import { onDestroy, onMount } from "svelte";
  import Button from "../components/Button.svelte";
  import Modal from "../components/Modal.svelte";
  import { py, type UpdateState } from "../lib/bridge";
  import { t } from "../lib/i18n.svelte";
  import { play } from "../lib/sound";

  let {
    version,
    url = "",
    close,
  }: { version: string; url?: string; close: (v?: boolean) => void } = $props();

  let progress = $state<UpdateState>({
    stage: "idle",
    version: "",
    percent: 0,
    done: 0,
    total: 0,
    message: "",
    error: "",
  });
  let failure = $state<string | null>(null);
  let timer: ReturnType<typeof setInterval> | undefined;

  const error = $derived(
    failure ?? (progress.stage === "error" ? progress.error || t("update_progress_failed") : ""),
  );
  const percent = $derived(Math.max(0, Math.min(100, progress.percent || 0)));
  const indeterminate = $derived(
    !error && ["idle", "checking", "installing", "restarting"].includes(progress.stage),
  );
  const label = $derived.by(() => {
    switch (progress.stage) {
      case "checking":
        return t("update_progress_checking");
      case "downloading":
        return t("update_progress_downloading", { version });
      case "verifying":
        return t("update_progress_verifying");
      case "installing":
        return t("update_progress_installing");
      case "restarting":
        return t("update_progress_restarting");
      case "error":
        return t("update_progress_failed");
      default:
        return t("update_progress_idle");
    }
  });

  function size(bytes: number): string {
    if (!bytes) return "0 MB";
    const mb = bytes / (1024 * 1024);
    return mb >= 1024 ? `${(mb / 1024).toFixed(1)} GB` : `${Math.round(mb)} MB`;
  }

  async function poll() {
    try {
      progress = await py().update_state();
    } catch {
      // The app is closing; the window goes away before the next answer.
    }
  }

  async function install() {
    failure = null;
    await poll();
    try {
      const result = await py().update_install();
      if (result.error) {
        failure = result.error;
        play("error");
      }
    } catch (e) {
      failure = String(e);
      play("error");
    }
    await poll();
  }

  onMount(() => {
    void install();
    timer = setInterval(poll, 250);
  });

  onDestroy(() => clearInterval(timer));
</script>

<Modal
  title={error ? t("update_progress_failed") : t("update_progress_title")}
  subtitle={version ? t("update_progress_version", { version }) : undefined}
  width={560}
  tone={error ? "alert" : "plain"}
  onclose={error ? () => close() : undefined}
>
  <div class="state">
    <span class="label">{label}</span>
    {#if progress.stage === "downloading" && progress.total > 0}
      <span class="count mono">{size(progress.done)} / {size(progress.total)}</span>
      <span class="pct mono">{percent}%</span>
    {:else if !indeterminate && percent > 0}
      <span class="pct mono">{percent}%</span>
    {/if}
  </div>
  <div class="track" class:unknown={indeterminate} class:error={Boolean(error)}>
    <div class="fill" style:width="{indeterminate ? 34 : percent}%"></div>
  </div>
  {#if error}
    <p class="error-text">{error}</p>
    <p class="hint">{t("update_progress_wait")}</p>
  {:else}
    <p class="hint">{t("update_progress_hint")}</p>
    <p class="hint dim">{t("update_progress_wait")}</p>
  {/if}
  {#snippet actions()}
    {#if error}
      <Button variant="ghost" onclick={() => close()}>{t("update_progress_close")}</Button>
      {#if url}
        <Button variant="outline" icon="export" onclick={() => py().open_external(url)}>
          {t("update_open")}
        </Button>
      {/if}
      <Button variant="accent" icon="refresh" onclick={() => void install()}>
        {t("update_progress_retry")}
      </Button>
    {/if}
  {/snippet}
</Modal>

<style>
  .state {
    display: flex;
    align-items: baseline;
    gap: 16px;
  }
  .label {
    flex: 1;
    font: 600 14px var(--font-mono);
  }
  .count {
    font-size: 12.5px;
    color: var(--dim);
  }
  .pct {
    font-size: 17px;
    font-weight: 700;
  }
  .track {
    height: 22px;
    border: 2px solid var(--t-line);
    background: var(--t-bg-2);
    overflow: hidden;
  }
  .fill {
    height: 100%;
    background: var(--t-accent);
    border-right: 2px solid var(--t-line);
    transition: width 0.25s linear;
  }
  .track.unknown .fill {
    animation: slide 1.15s linear infinite;
    animation-play-state: var(--loops);
  }
  .track.error .fill {
    background: var(--error);
    border-right-color: var(--error);
  }
  .hint {
    margin: 0;
    font-size: 13px;
    line-height: 1.5;
    color: var(--t-muted);
  }
  .hint.dim {
    color: var(--dim);
  }
  .error-text {
    margin: 0;
    font-size: 13px;
    line-height: 1.5;
    color: var(--error);
    overflow-wrap: anywhere;
  }
  @keyframes slide {
    from {
      transform: translateX(-110%);
    }
    to {
      transform: translateX(320%);
    }
  }
</style>
