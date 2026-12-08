// The panel has two looks: cream paper by day and warm graphite by night.
// Settings choose system, light or dark; this module resolves the choice,
// paints <html data-theme> and runs the wipe that reveals the new look.

export type ThemeChoice = "system" | "light" | "dark";
export type Theme = "light" | "dark";

let system: Theme = "light";

export function setSystemTheme(theme: string | undefined): void {
  system = theme === "dark" ? "dark" : "light";
}

/** System resolves through the OS; an unknown stored value follows the OS too. */
export function resolveTheme(choice: string | undefined, systemDark = system === "dark"): Theme {
  if (choice === "dark" || choice === "light") return choice;
  return systemDark ? "dark" : "light";
}

function origin(): { x: number; y: number } {
  const active = document.activeElement;
  const near = active instanceof Element ? active.closest<HTMLElement>("[data-theme-control]") : null;
  const control = near ?? document.querySelector<HTMLElement>("[data-theme-control]");
  if (!control) return { x: innerWidth / 2, y: innerHeight / 2 };
  const box = control.getBoundingClientRect();
  return { x: box.left + box.width / 2, y: box.top + box.height / 2 };
}

function paint(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
}

/**
 * Paint a theme. A manual change wipes in from the control; reduced motion,
 * a background window or an old engine switch at once. Returns the theme that
 * is on screen so the rail icon can follow.
 */
export function applyTheme(
  choice: string | undefined,
  animate = false,
  at?: { x: number; y: number },
): Theme {
  const theme = resolveTheme(choice);
  const root = document.documentElement;
  if (root.dataset.theme === theme) return theme;
  const still = root.dataset.motion === "reduced" || document.visibilityState !== "visible";
  if (!animate || still || typeof document.startViewTransition !== "function") {
    paint(theme);
    return theme;
  }
  const point = at ?? origin();
  root.style.setProperty("--theme-x", `${point.x}px`);
  root.style.setProperty("--theme-y", `${point.y}px`);
  try {
    const transition = document.startViewTransition(() => paint(theme));
    transition.ready.catch(() => undefined);
    transition.finished.catch(() => undefined);
  } catch {
    paint(theme);
  }
  return theme;
}

/** Follow the OS while Settings choose System. */
export function watchSystemTheme(cb: () => void): void {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;
  const query = window.matchMedia("(prefers-color-scheme: dark)");
  query.addEventListener("change", (event) => {
    system = event.matches ? "dark" : "light";
    cb();
  });
}
