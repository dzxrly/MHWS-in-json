import type { SiteDefinition } from "../../site_types";
import { MISSION_INDEX_PATH, type MissionListCatalog } from "./catalog";

export default {
  id: "missions",
  path: "/missions/",
  icon: "target",
  routes: [
    {
      path: "",
      name: "missions",
      component: () => import("./MissionsPage.vue"),
      beforeEnter: (to) => {
        const { quest, ...query } = to.query;
        if (typeof quest === "string" && quest) {
          return { name: "mission", params: { locale: to.params.locale, questId: quest }, query, hash: to.hash, replace: true };
        }
      },
    },
    {
      path: ":questId",
      name: "mission",
      component: () => import("./MissionPage.vue"),
      props: true,
      meta: {
        staticParams: (readJson) => readJson<MissionListCatalog>(MISSION_INDEX_PATH).quests.map(
          ({ id }) => ({ questId: id }),
        ),
      },
    },
  ],
} satisfies SiteDefinition;
