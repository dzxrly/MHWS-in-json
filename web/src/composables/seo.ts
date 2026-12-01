import { inject, toValue, watchEffect, type InjectionKey, type MaybeRefOrGetter } from "vue";
import { useRoute, useRouter, type RouteLocationNormalized, type Router } from "vue-router";
import { ogImagePath, SITE_ORIGIN } from "../seo/config";
import { DEFAULT_LOCALE, LOCALES, dataPath, documentTitle, localeIds, localPath, messages, pathLocale, type Locale } from "../i18n";
import type { BreadcrumbItem, SeoMeta } from "../seo/types";
import type { SiteDefinition } from "../site_types";
import type { JsonLoader } from "./data";

export interface SeoContext {
  readMeta?: () => SeoMeta;
}

export const SEO_CONTEXT_KEY: InjectionKey<SeoContext> = Symbol("seo-context");

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function escapeJsonLd(data: unknown): string {
  return JSON.stringify(data).replace(/</g, "\\u003c");
}

export function buildAbsoluteUrl(path: string): string {
  return `${SITE_ORIGIN}${path}`;
}

export function alternateUrls(meta: SeoMeta): [string, string][] {
  if (meta.indexable === false) return [];
  const pairs: [string, string][] = localeIds.map((locale) => [
    LOCALES[locale].tag, buildAbsoluteUrl(localPath(locale, meta.canonicalPath)),
  ]);
  if (meta.canonicalPath === "/" || meta.canonicalPath === localPath(meta.locale, "/")) {
    pairs.push(["x-default", buildAbsoluteUrl("/")]);
  }
  return pairs;
}

function buildBreadcrumbJsonLd(items: BreadcrumbItem[]): Record<string, unknown> {
  return {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: items.map((item, index) => ({
      "@type": "ListItem",
      position: index + 1,
      name: item.name,
      item: buildAbsoluteUrl(item.path),
    })),
  };
}

function buildSeoJsonLd(meta: SeoMeta): Record<string, unknown>[] {
  const blocks: Record<string, unknown>[] = [];
  if (meta.breadcrumbs?.length) {
    blocks.push(buildBreadcrumbJsonLd(meta.breadcrumbs));
  }
  if (meta.jsonLd?.length) {
    blocks.push(...meta.jsonLd);
  }
  return blocks;
}

export function buildHeadTags(meta: SeoMeta): string {
  const canonicalUrl = buildAbsoluteUrl(meta.canonicalPath);
  const ogImageUrl = buildAbsoluteUrl(ogImagePath(meta.locale));
  const robots = meta.indexable === false ? "noindex, follow" : "index, follow";
  const ogType = meta.ogType ?? "website";
  const lines = [
    `<title>${escapeHtml(meta.title)}</title>`,
    `<meta name="description" content="${escapeHtml(meta.description)}" />`,
    `<meta name="robots" content="${robots}" />`,
    `<link rel="canonical" href="${escapeHtml(canonicalUrl)}" />`,
    ...alternateUrls(meta).map(([tag, url]) => `<link rel="alternate" hreflang="${tag}" href="${escapeHtml(url)}" />`),
    `<meta property="og:type" content="${ogType}" />`,
    `<meta property="og:site_name" content="${escapeHtml(messages(meta.locale).seo.siteTitle)}" />`,
    `<meta property="og:locale" content="${LOCALES[meta.locale].og}" />`,
    `<meta property="og:title" content="${escapeHtml(meta.title)}" />`,
    `<meta property="og:description" content="${escapeHtml(meta.description)}" />`,
    `<meta property="og:url" content="${escapeHtml(canonicalUrl)}" />`,
    `<meta property="og:image" content="${escapeHtml(ogImageUrl)}" />`,
    `<meta name="twitter:card" content="summary_large_image" />`,
    `<meta name="twitter:title" content="${escapeHtml(meta.title)}" />`,
    `<meta name="twitter:description" content="${escapeHtml(meta.description)}" />`,
    `<meta name="twitter:image" content="${escapeHtml(ogImageUrl)}" />`,
  ];
  for (const block of buildSeoJsonLd(meta)) {
    lines.push(`<script type="application/ld+json" data-seo-ld="1">${escapeJsonLd(block)}</script>`);
  }
  return lines.join("\n    ");
}

function upsertMeta(attr: "name" | "property", key: string, content: string) {
  let element = document.head.querySelector<HTMLMetaElement>(`meta[${attr}="${key}"]`);
  if (!element) {
    element = document.createElement("meta");
    element.setAttribute(attr, key);
    document.head.appendChild(element);
  }
  element.content = content;
}

function upsertCanonical(href: string) {
  let link = document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]');
  if (!link) {
    link = document.createElement("link");
    link.rel = "canonical";
    document.head.appendChild(link);
  }
  link.href = href;
}

export function applySeoMeta(meta: SeoMeta) {
  if (typeof document === "undefined") return;
  if (document.documentElement.hasAttribute("data-preview")) meta = { ...meta, indexable: false };
  const canonicalUrl = buildAbsoluteUrl(meta.canonicalPath);
  const ogImageUrl = buildAbsoluteUrl(ogImagePath(meta.locale));
  document.documentElement.lang = LOCALES[meta.locale].tag;
  document.title = meta.title;
  upsertMeta("name", "description", meta.description);
  upsertMeta("name", "robots", meta.indexable === false ? "noindex, follow" : "index, follow");
  upsertCanonical(canonicalUrl);
  for (const previous of document.head.querySelectorAll('link[rel="alternate"][hreflang]')) previous.remove();
  for (const [tag, url] of alternateUrls(meta)) {
    const link = document.createElement("link");
    link.rel = "alternate";
    link.hreflang = tag;
    link.href = url;
    document.head.appendChild(link);
  }
  upsertMeta("property", "og:type", meta.ogType ?? "website");
  upsertMeta("property", "og:site_name", messages(meta.locale).seo.siteTitle);
  upsertMeta("property", "og:locale", LOCALES[meta.locale].og);
  upsertMeta("property", "og:title", meta.title);
  upsertMeta("property", "og:description", meta.description);
  upsertMeta("property", "og:url", canonicalUrl);
  upsertMeta("property", "og:image", ogImageUrl);
  upsertMeta("name", "twitter:card", "summary_large_image");
  upsertMeta("name", "twitter:title", meta.title);
  upsertMeta("name", "twitter:description", meta.description);
  upsertMeta("name", "twitter:image", ogImageUrl);

  for (const existing of document.head.querySelectorAll('script[data-seo-ld="1"]')) {
    existing.remove();
  }
  for (const block of buildSeoJsonLd(meta)) {
    const script = document.createElement("script");
    script.type = "application/ld+json";
    script.dataset.seoLd = "1";
    script.textContent = JSON.stringify(block);
    document.head.appendChild(script);
  }
}

export function hasStandaloneIndex(site: SiteDefinition): boolean {
  return !site.routes.some((route) => Boolean(route.meta?.defaultParams));
}

export function resolveSiteEntryPath(router: Router, site: SiteDefinition, readJson: JsonLoader, locale: Locale): string {
  const route = site.routes.find((route) => Boolean(route.meta?.defaultParams));
  if (!route) return localPath(locale, site.path);
  if (!route.name) throw new Error(`默认入口路由缺少名称：${site.path}${route.path}`);
  const params = route.meta?.defaultParams?.((path) => readJson(dataPath(locale, path)));
  return params ? router.resolve({ name: route.name, params: { ...params, locale } }).path : localPath(locale, site.path);
}

export function routeSeoMeta(router: Router, route: RouteLocationNormalized): SeoMeta {
  const locale = pathLocale(route.path) ?? DEFAULT_LOCALE;
  const site = route.meta.site;
  const text = messages(locale);
  const copy = site && text[site.id];
  const title = route.meta.indexable === false && !site ? text.common.notFound.title : copy?.title;
  const breadcrumbs: BreadcrumbItem[] = route.path === "/" ? [] : [{ name: text.common.home, path: localPath(locale, "/") }];
  if (site && copy && hasStandaloneIndex(site)) breadcrumbs.push({ name: copy.title, path: localPath(locale, site.path) });
  const path = route.name ? router.resolve({ name: route.name, params: route.params }).path : route.path;
  const section = site && localPath(locale, site.path);
  const canonicalPath = section && path.replace(/\/$/, "") === section.replace(/\/$/, "") ? section : path;
  return {
    locale,
    title: title ? documentTitle(locale, title) : documentTitle(locale),
    description: copy?.description ?? text.seo.siteDescription,
    canonicalPath,
    indexable: route.meta.indexable ?? true,
    breadcrumbs,
  };
}

export function useSeoMeta(source: MaybeRefOrGetter<Partial<SeoMeta> & { breadcrumbName?: string }>) {
  const route = useRoute();
  const router = useRouter();
  const context = inject(SEO_CONTEXT_KEY, null);
  const readMeta = () => {
    const { breadcrumbName, ...overrides } = toValue(source);
    const meta = { ...routeSeoMeta(router, route), ...overrides };
    if (breadcrumbName) {
      meta.breadcrumbs?.push({ name: breadcrumbName, path: meta.canonicalPath });
    }
    return meta;
  };
  if (context) {
    context.readMeta = readMeta;
  } else if (typeof document !== "undefined") {
    watchEffect(() => applySeoMeta(readMeta()));
  }
}
