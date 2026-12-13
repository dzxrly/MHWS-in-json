import type { SiteDefinition } from "../../site_types";
import type { AmmoIndex } from "./types";

export default {
  id: "bowgun_ammo",
  path: "/bowgun_ammo/",
  icon: "target",
  routes: [
    {
      path: ":ammoId?",
      name: "bowgun_ammo",
      component: () => import("./BowgunAmmoPage.vue"),
      props: true,
      meta: {
        staticParams: (readJson) => readJson<AmmoIndex>("bowgun_ammo/index.json").ammo.map(
          ({ id }) => ({ ammoId: id }),
        ),
        defaultParams: (readJson) => {
          const [first] = readJson<AmmoIndex>("bowgun_ammo/index.json").ammo;
          return first ? { ammoId: first.id } : undefined;
        },
      },
    },
  ],
} satisfies SiteDefinition;
