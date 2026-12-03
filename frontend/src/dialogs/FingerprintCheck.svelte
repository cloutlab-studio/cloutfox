<script lang="ts">
  import { onMount } from "svelte";
  import Button from "../components/Button.svelte";
  import Icon from "../components/Icon.svelte";
  import Modal from "../components/Modal.svelte";
  import { py, type FingerprintCheck } from "../lib/bridge";
  import { t } from "../lib/i18n.svelte";
  import { play } from "../lib/sound";
  import { report } from "../lib/toast.svelte";

  let { name, close }: { name: string; close: () => void } = $props();
  let result = $state<FingerprintCheck | null>(null);
  let error = $state<string | null>(null);
  let busy = $state(false);

  async function check() {
    busy = true;
    error = null;
    const answer = await py().fingerprint_check(name);
    busy = false;
    if (answer.error) {
      error = answer.error;
      play("error");
      return;
    }
    result = answer as FingerprintCheck;
    play(result.status === "fail" ? "error" : "done");
  }

  async function testPage(page: string) {
    report(await py().fingerprint_test_page(name, page));
  }

  onMount(check);
</script>

<Modal title={t("fpcheck_title")} subtitle={name} width={680} onclose={close}>
  {#if busy && !result}
    <p class="wait mono">{t("fpcheck_checking")}</p>
  {:else if error}
    <p class="err">{error}</p>
  {/if}
  {#if result}
    <p class="overall {result.status}">
      <Icon name={result.status === "ok" ? "check" : result.status === "warn" ? "eye" : "shield"} size={20} />
      <span>{t(`fpcheck_overall_${result.status}`)}</span>
    </p>
    <ul class="items" class:dim={busy}>
      {#each result.items as item, i (i)}
        <li class={item.status} style:animation-delay="{Math.min(i, 14) * 25}ms">
          <span class="tag mono">{t(`fpcheck_status_${item.status}`)}</span>
          <span class="what">{item.title}</span>
          <span class="detail mono selectable">{item.detail}</span>
        </li>
      {/each}
    </ul>
    <div class="pages">
      <p>{t("fpcheck_pages_hint")}</p>
      <div class="buttons">
        <Button size="sm" icon="globe" onclick={() => testPage("creepjs")}>CreepJS</Button>
        <Button size="sm" icon="globe" onclick={() => testPage("browserleaks")}>BrowserLeaks</Button>
      </div>
    </div>
  {/if}
  {#snippet actions()}
    <Button variant="ghost" onclick={close}>{t("close_btn")}</Button>
    <Button variant="accent" icon="refresh" {busy} onclick={check}>{t("fpcheck_again")}</Button>
  {/snippet}
</Modal>

<style>
  .wait {
    margin: 0;
    font-size: 13px;
  }
  .err {
    margin: 0;
    color: var(--error);
    font-weight: 600;
  }
  .overall {
    display: flex;
    align-items: center;
    gap: 10px;
    margin: 0;
    padding: 10px 12px;
    border: 2px solid var(--t-line);
    font-weight: 700;
  }
  .overall.ok {
    background: var(--t-surface);
    color: var(--success);
  }
  .overall.warn {
    background: var(--warn-tint);
    color: var(--warn-text);
  }
  .overall.fail {
    background: var(--error);
    color: var(--t-surface);
  }
  .items {
    margin: 0;
    padding: 0;
    list-style: none;
    border: 2px solid var(--t-line);
    background: var(--t-surface);
    max-height: 360px;
    overflow: auto;
    transition: opacity var(--t-dur-fast);
  }
  .items.dim {
    opacity: 0.5;
  }
  li {
    display: grid;
    grid-template-columns: 74px 150px minmax(0, 1fr);
    gap: 12px;
    align-items: baseline;
    padding: 7px 12px;
    border-bottom: 1px solid var(--rule-soft);
    animation: rise 0.3s var(--t-ease-out) backwards;
  }
  li:last-child {
    border-bottom: 0;
  }
  .tag {
    justify-self: start;
    padding: 1px 6px;
    font-size: 11px;
    font-weight: 700;
    border: 2px solid currentColor;
  }
  .ok .tag {
    color: var(--success);
  }
  .warn .tag {
    color: var(--warn-text);
    background: var(--warn-tint);
  }
  .fail .tag {
    color: var(--t-surface);
    background: var(--error);
    border-color: var(--error);
  }
  .what {
    font-weight: 600;
    font-size: 13px;
  }
  .detail {
    font-size: 12px;
    color: var(--t-muted);
    overflow-wrap: anywhere;
  }
  .fail .detail {
    color: var(--error-deep);
  }
  .pages {
    display: grid;
    gap: 8px;
  }
  .pages p {
    margin: 0;
    font-size: 12px;
    color: var(--t-muted);
  }
  .buttons {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }
</style>
