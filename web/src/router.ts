import { createMemoryHistory, createRouter, createWebHistory, type RouteRecordRaw, type RouterHistory } from "vue-router";
import { applySeoMeta, routeSeoMeta } from "./composables/seo";
import HubPage from "./pages/HubPage.vue";
import LanguagePage from "./pages/LanguagePage.vue";
import { DEFAULT_LOCALE, localPath, localeIds, pathLocale } from "./i18n";
import { sites } from "./sites";

const prefix = `/:locale(${localeIds.join("|")})`;
const notFoundPage = {
  component: () => import("./pages/NotFoundPage.vue"),
  meta: { indexable: false },
};
const routes: RouteRecordRaw[] = [
  { path: "/", name: "languages", component: LanguagePage },
  { path: "/index.html", redirect: "/" },
  { path: prefix + "/", name: "home", component: HubPage },
  { path: prefix + "/index.html", redirect: (to) => ({ name: "home", params: { locale: to.params.locale }, query: to.query, hash: to.hash }) },
  ...sites.flatMap((site) =>
    site.routes.map((route) => ({
      ...route,
      path: prefix + site.path + route.path,
      meta: { ...route.meta, site },
    })),
  ),
  ...sites.filter((site) => !site.routes.some((route) => route.path === "index.html"))
    .map((site): RouteRecordRaw => ({
      path: prefix + site.path + "index.html",
      redirect: (to) => ({ path: localPath(pathLocale(to.path) ?? DEFAULT_LOCALE, site.path), query: to.query, hash: to.hash }),
    })),
  ...sites.map((site): RouteRecordRaw => ({
    path: site.path + ":legacy(.*)*",
    redirect: (to) => ({ path: localPath(DEFAULT_LOCALE, to.path), query: to.query, hash: to.hash }),
  })),
  {
    path: prefix + "/:pathMatch(.*)*",
    ...notFoundPage,
  },
  {
    path: "/:pathMatch(.*)*",
    ...notFoundPage,
  },
];

export function createAppRouter(history?: RouterHistory, servedNotFound = false) {
  const instance = createRouter({
    history: history ?? (typeof window !== "undefined" ? createWebHistory(import.meta.env.BASE_URL) : createMemoryHistory()),
    routes,
    scrollBehavior: (to, from, saved) =>
      saved || (to.path === from.path ? false : { top: 0 }),
  });

  if (servedNotFound) {
    // Pages can serve the error document at a path that matches a detail
    // pattern. Keep this exact path on the error page across history entries.
    const path = instance.options.history.location.split(/[?#]/, 1)[0];
    instance.addRoute({
      ...notFoundPage,
      path: path.replace(/[:\\]/g, "\\$&"),
      sensitive: true,
      strict: true,
    });
  }

  instance.afterEach((to, from, failure) => {
    if (failure || typeof document === "undefined" || to.path === from.path) return;
    if (!from.matched.length && document.querySelector('#app[data-ssr="1"]')) return;
    applySeoMeta(routeSeoMeta(instance, to));
  });

  return instance;
}
