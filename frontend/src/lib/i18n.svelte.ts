// Strings come from src/core/strings/ (one module per language); the page
// gets the active table at boot and after a language switch.

type LanguageOption = { value: string; label: string };

const state = $state({
  table: {} as Record<string, string>,
  language: "en",
  languages: [] as LanguageOption[],
});

export function setLanguages(list: LanguageOption[]): void {
  state.languages = list;
}

export function languages(): LanguageOption[] {
  return state.languages;
}

export function setStrings(language: string, table: Record<string, string>): void {
  state.language = language;
  state.table = table;
  document.documentElement.lang = language;
}

export function language(): string {
  return state.language;
}

/** Python str.format placeholders: "{name}" and "{count}". */
export function format(text: string, vars: Record<string, unknown> = {}): string {
  return text.replace(/\{(\w+)\}/g, (whole, key: string) =>
    key in vars ? String(vars[key]) : whole,
  );
}

export function t(key: string, vars?: Record<string, unknown>): string {
  return format(state.table[key] ?? key, vars);
}
