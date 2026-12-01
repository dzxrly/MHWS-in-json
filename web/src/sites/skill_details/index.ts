import type { RouteLocation, RouteLocationRaw } from "vue-router";
import { DEFAULT_LOCALE } from "../../i18n";
import type { SiteDefinition } from "../../site_types";
import type { Skill } from "./types";

export function legacySkillLocation(to: Pick<RouteLocation, "name" | "params" | "hash" | "query">): RouteLocationRaw | undefined {
  if (to.name !== "legacy_skill_details" && (to.name !== "skill_details" || to.params.skillId)) return;
  const skillId = /^#(HunterSkill_\d+)$/.exec(to.hash)?.[1];
  if (skillId) return {
    name: "skill_details",
    params: { locale: to.params.locale || DEFAULT_LOCALE, skillId },
    query: to.query,
    hash: "",
  };
}

export default {
  id: "skill_details",
  path: "/skill_details/",
  icon: "skill",
  routes: [
    {
      path: ":skillId?",
      name: "skill_details",
      component: () => import("./SkillsPage.vue"),
      props: true,
      meta: {
        staticParams: (readJson) => readJson<{ skills: Skill[] }>("skill_details/skills.json").skills.map(
          ({ id }) => ({ skillId: id }),
        ),
        defaultParams: (readJson) => {
          const { skills } = readJson<{ skills: Skill[] }>("skill_details/skills.json");
          const first = skills.find((skill) => skill.effects.length > 0) ?? skills[0];
          return first ? { skillId: first.id } : undefined;
        },
      },
    },
    // The former single-file page addressed skills by hash.
    {
      path: "index.html",
      name: "legacy_skill_details",
      redirect: (to) => legacySkillLocation(to) ?? {
        name: "skill_details", params: { locale: to.params.locale }, hash: "",
      },
    },
  ],
} satisfies SiteDefinition;
