import type { Settings } from "./bridge";

const query = window.matchMedia("(prefers-reduced-motion: reduce)");

export function reduced(choice: Settings["motion"]): boolean {
  return choice === "reduced" || (choice === "system" && query.matches);
}

/**
 * Set data-motion and data-cursor on <html>; CSS and the cursor read them.
 *
 * A cursor that is on waits in "arming": the native pointer stays visible until
 * a mouse move proves there is one, because Qt WebEngine on Windows reports
 * (pointer: fine) as coarse on machines with a touchscreen or a touchpad, and
 * reduced motion (often on in a Windows VM) must not take the pointer away.
 * Cursor.svelte switches it to "on" with that first move.
 */
export function applyMotion(choice: Settings["motion"], cursor: boolean): void {
  const root = document.documentElement;
  root.dataset.motion = reduced(choice) ? "reduced" : "full";
  if (!cursor) root.dataset.cursor = "off";
  else if (root.dataset.cursor !== "on") root.dataset.cursor = "arming";
}

/** Set data-away on <html> while the window is in the background; looping animations read it. */
export function watchFocus(): void {
  const root = document.documentElement;
  root.toggleAttribute("data-away", !document.hasFocus());
  window.addEventListener("blur", () => root.toggleAttribute("data-away", true));
  window.addEventListener("focus", () => root.toggleAttribute("data-away", false));
}

export function onSystemMotion(cb: () => void): void {
  query.addEventListener("change", cb);
}

/** Delay for the n-th item of a cascade; only the first few wait. */
export function stagger(i: number, step = 28, max = 18): string {
  return `${Math.min(i, max) * step}ms`;
}
