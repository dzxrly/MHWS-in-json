import { useRoute } from "vue-router";
import enUs from "./index/en_us.ts";
import jaJp from "./index/ja_jp.ts";
import zhHans from "./index/zh_hans.ts";
import zhHant from "./index/zh_hant.ts";

// Display order follows the game's RefLanguage entries.
export const LOCALES = {
  ja: { tag: "ja", og: "ja_JP" },
  en: { tag: "en", og: "en_US" },
  "zh-hant": { tag: "zh-Hant", og: "zh_TW" },
  "zh-hans": { tag: "zh-Hans", og: "zh_CN" },
} as const;
export type Locale = keyof typeof LOCALES;
export const localeIds = Object.keys(LOCALES) as Locale[];
export const DEFAULT_LOCALE: Locale = "zh-hans";
const preferenceKey = "mhws.locale";

export type MessageCatalog = typeof zhHans;
export type SiteId = Exclude<keyof MessageCatalog, "common" | "seo">;
const catalogs: Record<Locale, MessageCatalog> = {
  "zh-hans": zhHans,
  en: enUs,
  ja: jaJp,
  "zh-hant": zhHant,
};

export function messages(locale: Locale): MessageCatalog {
  return catalogs[locale];
}

type MessageValue = string | number;
type MessageValues = Readonly<Record<string, MessageValue>> | MessageValue[];
type Namespace = keyof MessageCatalog;
type MessageKey<N extends Namespace> = {
  [K in keyof MessageCatalog[N]]: MessageCatalog[N][K] extends string ? K : never;
}[keyof MessageCatalog[N]];

export function interpolate(message: string, values: MessageValues): string {
  return message.replace(/\{(\w+)\}/g, (match, field: string) => {
    if (!Object.hasOwn(values, field)) return match;
    return String(Array.isArray(values) ? values[Number(field)] : values[field]);
  });
}

export function translator<N extends Namespace>(locale: Locale, namespace: N) {
  const catalog = messages(locale)[namespace];
  return (key: MessageKey<N>, values?: MessageValues): string => {
    const message = catalog[key] as string;
    return values ? interpolate(message, values) : message;
  };
}

export type Translator<N extends Namespace> = ReturnType<typeof translator<N>>;
export type MonsterMessage = MessageKey<"enemy_battle_logic">;
export function monsterTranslator(locale: Locale) {
  const translate = translator(locale, "enemy_battle_logic");
  return (key: MonsterMessage, ...values: MessageValue[]) => translate(key, values);
}
export type MonsterTranslator = ReturnType<typeof monsterTranslator>;

export function documentTitle(locale: Locale, ...parts: string[]): string {
  const { siteTitle, titleSeparator } = messages(locale).seo;
  return [...parts, siteTitle].join(titleSeparator);
}

function isLocale(value: unknown): value is Locale {
  return typeof value === "string" && Object.hasOwn(LOCALES, value);
}

export function pathLocale(path: string): Locale | undefined {
  const slug = path.split(/[/?#]/, 2)[1];
  return isLocale(slug) ? slug : undefined;
}

export function useLocale(): Locale {
  return pathLocale(useRoute().path) ?? DEFAULT_LOCALE;
}

export function localPath(locale: Locale, path: string): string {
  const old = pathLocale(path);
  const suffix = old ? path.slice(old.length + 1) : path;
  return "/" + locale + (suffix.startsWith("/") ? suffix : "/" + suffix);
}

export function dataPath(locale: Locale, relative: string): string {
  return locale + "/" + relative;
}

export function rememberLocale(locale: Locale) {
  try { localStorage.setItem(preferenceKey, locale); } catch { /* Private storage may be disabled. */ }
}

export function preferredLocale(languages: readonly string[]): Locale {
  try {
    const saved = localStorage.getItem(preferenceKey);
    if (isLocale(saved)) return saved;
  } catch { /* Browser preferences still apply. */ }
  for (const tag of languages) {
    let language: Intl.Locale;
    try { language = new Intl.Locale(tag); } catch { continue; }
    if (language.language === "en" || language.language === "ja") return language.language;
    if (language.language === "zh") {
      if (language.script === "Hant") return "zh-hant";
      if (language.script === "Hans") return "zh-hans";
      return ["TW", "HK", "MO"].includes(language.region ?? "") ? "zh-hant" : "zh-hans";
    }
  }
  return DEFAULT_LOCALE;
}
