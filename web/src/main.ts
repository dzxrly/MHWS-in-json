import { createApp, createSSRApp } from "vue";
import App from "./App.vue";
import { localPath, preferredLocale } from "./i18n";
import { createAppRouter } from "./router";
import { legacySkillLocation } from "./sites/skill_details";
import "./styles/tokens.css";
import "./styles/background.css";
import "./styles/layout.css";

const root = document.getElementById("app");
const servedNotFound = root?.hasAttribute("data-not-found") === true;
const router = createAppRouter(undefined, servedNotFound);
const target = router.resolve(router.options.history.location);
const legacySkill = legacySkillLocation(target);
if (target.path === "/" || target.path === "/index.html") {
  const locale = preferredLocale(navigator.languages.length ? navigator.languages : [navigator.language]);
  window.location.replace(localPath(locale, "/" + location.search + location.hash));
} else if (legacySkill) {
  window.location.replace(router.resolve(legacySkill).href);
} else {
  // Static HTML contains the unfiltered page. A saved query can change the
  // initial cards and links; render those from the same embedded data.
  const hydrate = root?.dataset.ssr === "1" && !location.search;
  const app = hydrate ? createSSRApp(App) : createApp(App);
  app.use(router);
  void router.isReady().then(() => {
    if (root?.dataset.ssr === "1" && router.currentRoute.value.redirectedFrom) {
      window.location.replace(router.currentRoute.value.fullPath);
    } else {
      app.mount("#app");
    }
  });
}
