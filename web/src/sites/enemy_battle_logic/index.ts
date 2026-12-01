import type { SiteDefinition } from "../../site_types";
import type { MonsterIndex } from "./types";

const ENEMY_ID = "EM\\d{4}_\\d{2}_\\d+";

export default {
  id: "enemy_battle_logic",
  path: "/enemy_battle_logic/",
  icon: "tree",
  routes: [
    { path: "", name: "monsters", component: () => import("./MonsterIndexPage.vue") },
    // Pages of the former single-file site.
    { path: "index.html", redirect: (to) => ({ name: "monsters", params: { locale: to.params.locale } }) },
    {
      path: `:file(${ENEMY_ID}\\.html)`,
      redirect: (to) => ({
        name: "monster",
        params: { locale: to.params.locale, enemyId: String(to.params.file).replace(/\.html$/, "") },
      }),
    },
    {
      path: `:enemyId(${ENEMY_ID})`,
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
