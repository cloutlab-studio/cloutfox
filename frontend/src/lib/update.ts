// Installing an update closes the app: ask first, the same way from the bar and from Settings.

import Confirm from "../dialogs/Confirm.svelte";
import UpdateProgress from "../dialogs/UpdateProgress.svelte";
import { py } from "./bridge";
import { t } from "./i18n.svelte";
import { open } from "./overlay.svelte";
import { report } from "./toast.svelte";

let installing = false;

export async function installUpdate(version: string, url = ""): Promise<void> {
  if (installing) return;
  const ok = await open<boolean>(Confirm, {
    title: t("update_confirm_title", { version }),
    body: t("update_confirm_body"),
    action: t("update_confirm_action"),
    danger: false,
  });
  if (!ok) return;
  installing = true;
  try {
    await open(UpdateProgress, { version, url, sticky: true });
  } finally {
    installing = false;
  }
}

export async function restartApp(): Promise<void> {
  report(await py().restart_app());
}
