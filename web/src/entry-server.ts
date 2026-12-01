import { createSSRApp } from "vue";
import { createMemoryHistory } from "vue-router";
import { renderToString } from "vue/server-renderer";
import App from "./App.vue";
import { SSR_DATA_KEY, type JsonLoader, type SsrDataContext } from "./composables/data";
import { pageHeader } from "./composables/page_header";
import { SEO_CONTEXT_KEY, hasStandaloneIndex, resolveSiteEntryPath, routeSeoMeta, type SeoContext } from "./composables/seo";
import { createAppRouter } from "./router";
import type { RedirectRule } from "./seo/types";
import { sites } from "./sites";
import { DEFAULT_LOCALE, LOCALES, dataPath, localPath, localeIds } from "./i18n";

export { alternateUrls, buildAbsoluteUrl, buildHeadTags } from "./composables/seo";

export function collectStaticSite(readJson: JsonLoader) {
  const router = createAppRouter(createMemoryHistory());
  const paths = new Set(["/"]);
  const redirects: RedirectRule[] = [{ from: "/index.html", to: "/" }];
  for (const locale of localeIds) {
    paths.add(localPath(locale, "/"));
    redirects.push({ from: localPath(locale, "/index.html"), to: localPath(locale, "/") });
    for (const site of sites) {
      const section = localPath(locale, site.path);
      paths.add(section);
      redirects.push({ from: `${section}index.html`, to: section });
      if (locale === DEFAULT_LOCALE) {
        redirects.push(
          { from: site.path, to: section },
          { from: site.path.replace(/\/$/, ""), to: section },
          { from: `${site.path}index.html`, to: section },
        );
      }
      for (const route of site.routes) {
        if (!route.meta?.staticParams) continue;
        if (!route.name) throw new Error(`静态路由缺少名称：${site.path}${route.path}`);
        for (const params of route.meta.staticParams((path) => readJson(dataPath(locale, path)))) {
          const path: string = router.resolve({ name: route.name, params: { ...params, locale } }).path;
          if (router.resolve(path).name !== route.name || paths.has(path)) {
            throw new Error(`静态路由无效或重复：${path}`);
          }
          paths.add(path);
          if (route.meta.legacyHtml) redirects.push({ from: `${path}.html`, to: path });
          if (locale === DEFAULT_LOCALE) {
            const legacy = path.slice(locale.length + 1);
            redirects.push({ from: legacy, to: path });
            if (route.meta.legacyHtml) redirects.push({ from: `${legacy}.html`, to: path });
          }
        }
      }
      if (!hasStandaloneIndex(site)) {
        const entryPath = resolveSiteEntryPath(router, site, readJson, locale);
        if (entryPath === section || !paths.has(entryPath)) {
          throw new Error(`栏目默认入口缺少静态详情页：${site.path}（${entryPath}）`);
        }
      }
    }
  }
  return { paths, redirects, notFoundPaths: ["/404", ...localeIds.map((locale) => localPath(locale, "/404"))] };
}

export async function renderRoute(url: string, readJson: JsonLoader) {
  Object.assign(pageHeader, { title: "", condensed: false, tools: false });
  const app = createSSRApp(App);
  const router = createAppRouter(createMemoryHistory());
  const seoContext: SeoContext = {};
  const ssrData: SsrDataContext = { readJson, preloaded: {} };
  const errors: unknown[] = [];
  app.config.errorHandler = (error) => errors.push(error);

  app.provide(SEO_CONTEXT_KEY, seoContext);
  app.provide(SSR_DATA_KEY, ssrData);
  app.use(router);

  await router.push(url);
  await router.isReady();

  const html = await renderToString(app);
  // Vue handles errors from onServerPrefetch and can still return HTML.
  if (errors.length) throw errors[0];
  const seoMeta = seoContext.readMeta?.() ?? routeSeoMeta(router, router.currentRoute.value);
  return {
    html,
    seoMeta,
    languageTag: LOCALES[seoMeta.locale].tag,
    preloaded: ssrData.preloaded,
  };
}
