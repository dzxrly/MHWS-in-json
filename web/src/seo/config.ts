import type { Locale } from "../i18n";

export const SITE_ORIGIN = __SITE_ORIGIN__;

export function ogImagePath(locale: Locale) {
  return locale === "zh-hans" ? "/og-image.png" : `/og-image-${locale}.png`;
}
