import type { RouteParamsRaw, RouteRecordRaw } from "vue-router";
import type { SiteId } from "./i18n";

export interface SiteDefinition {
  id: SiteId;
  path: string;
  icon: string;
  routes: RouteRecordRaw[];
}

declare module "vue-router" {
  interface RouteMeta {
    site?: SiteDefinition;
    workspace?: boolean;
    indexable?: boolean;
    staticParams?: (readJson: <T>(path: string) => T) => RouteParamsRaw[];
    defaultParams?: (readJson: <T>(path: string) => T) => RouteParamsRaw | undefined;
    legacyHtml?: boolean;
  }
}
