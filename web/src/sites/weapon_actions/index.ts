import type { SiteDefinition } from "../../site_types";

export default {
  id: "weapon_actions",
  path: "/weapon_actions/",
  icon: "sword",
  routes: [
    {
      path: ":weaponId?",
      name: "weapon_actions",
      component: () => import("./WeaponActionsPage.vue"),
      props: true,
      meta: {
        staticParams: (readJson) => readJson<{ id: string }[]>("weapon_actions/actions.json").map(
          ({ id }) => ({ weaponId: id }),
        ),
        defaultParams: (readJson) => {
          const [first] = readJson<{ id: string }[]>("weapon_actions/actions.json");
          return first ? { weaponId: first.id } : undefined;
        },
      },
    },
  ],
} satisfies SiteDefinition;
