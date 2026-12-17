import type { SiteDefinition } from "../../site_types";

export default {
  id: "equipment_builder",
  path: "/equipment_builder/",
  icon: "equipment",
  routes: [
    {
      path: "",
      name: "equipment_builder",
      component: () => import("./EquipmentPage.vue"),
    },
  ],
} satisfies SiteDefinition;
