<script lang="ts">
  import Icon from "../../components/Icon.svelte";
  import { t } from "../../lib/i18n.svelte";
  import { app } from "../../lib/store.svelte";

  const mb = (bytes: number) => Math.round(bytes / 1048576);
</script>

{#each app.downloads as d (d.engine)}
  <div class="bar" role="status">
    <Icon name="import" size={16} />
    <div class="body">
      <div class="line">
        <span class="text">{t(d.engine === "chrome" ? "download_chrome" : "download_camoufox")}</span>
        <span class="size mono">
          {#if d.percent >= 0}
            {d.percent}% · {t("download_size", { done: mb(d.done), total: mb(d.total) })}
          {:else}
            {t("download_size_unknown", { done: mb(d.done) })}
          {/if}
        </span>
      </div>
      <div
        class="track"
        role="progressbar"
        aria-valuemin="0"
        aria-valuemax="100"
        aria-valuenow={d.percent >= 0 ? d.percent : undefined}
      >
        <div class="fill" class:unknown={d.percent < 0} style:width="{Math.max(d.percent, 0)}%"></div>
      </div>
      <span class="hint">{t("download_hint")}</span>
    </div>
  </div>
{/each}

<style>
  .bar {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    margin: 0 32px 4px;
    padding: 10px 12px;
    border: 2px solid var(--t-line);
    background: var(--t-surface);
    color: var(--t-fg);
    box-shadow: var(--t-hard-sm);
    animation: rise 0.35s var(--t-ease);
  }
  .body {
    flex: 1;
    display: grid;
    gap: 6px;
  }
  .line {
    display: flex;
    justify-content: space-between;
    gap: 12px;
  }
  .text {
    font: 600 13px var(--font-mono);
  }
  .size {
    font-size: 12px;
    font-variant-numeric: tabular-nums;
  }
  .track {
    height: 10px;
    border: 2px solid var(--t-line);
    background: var(--t-bg-2);
    overflow: hidden;
  }
  .fill {
    height: 100%;
    background: var(--t-fg);
    transition: width 0.4s var(--t-ease);
  }
  .fill.unknown {
    width: 30% !important;
    animation: sweep 1.4s linear infinite;
  }
  .hint {
    font-size: 12px;
    color: var(--t-muted);
  }
  @keyframes sweep {
    from {
      transform: translateX(-100%);
    }
    to {
      transform: translateX(340%);
    }
  }
  :global([data-motion="reduced"]) .fill {
    transition: none;
  }
  :global([data-motion="reduced"]) .fill.unknown {
    animation: none;
  }
</style>
