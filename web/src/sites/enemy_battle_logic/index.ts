import type { SiteDefinition } from "../../site_types";
import type { MonsterIndex } from "./types";

const EM_ID = "EM\\d{4}_\\d{2}_\\d+";
const DUMMY_ID = "DUMMY_\\d{3}";

export default {
  id: "enemy_battle_logic",
  path: "/enemy_battle_logic/",
  icon: "tree",
  routes: [
    { path: "", name: "monsters", component: () => import("./MonsterIndexPage.vue") },
    // Pages of the former single-file site.
    { path: "index.html", redirect: (to) => ({ name: "monsters", params: { locale: to.params.locale } }) },
    {
      path: `:file(${EM_ID}\\.html|${DUMMY_ID}\\.html)`,
      redirect: (to) => ({
        name: "monster",
        params: { locale: to.params.locale, enemyId: String(to.params.file).replace(/\.html$/, "") },
      }),
    },
    {
      path: `:enemyId(${EM_ID}|${DUMMY_ID})`,
      name: "monster",
      component: () => import("./MonsterPage.vue"),
      props: true,
      meta: {
        workspace: true,
        staticParams: (readJson) => readJson<MonsterIndex>("enemy_battle_logic/index.json").monsters.map(
          ({ enemyId }) => ({ enemyId }),
        ),
        legacyHtml: true,
      },
    },
  ],
} satisfies SiteDefinition;
