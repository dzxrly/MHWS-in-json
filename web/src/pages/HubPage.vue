<script setup lang="ts">
import { onMounted, onServerPrefetch, shallowRef } from "vue";
import { useRouter } from "vue-router";
import Icon from "../components/Icon.vue";
import SiteCard from "../components/SiteCard.vue";
import { getPreloadedSlice, loadSiteInfo, setPreloadedSlice, useSsrDataContext, type SiteInfo } from "../composables/data";
import { resolveSiteEntryPath, useSeoMeta } from "../composables/seo";
import { LOCALES, localPath, messages, useLocale } from "../i18n";
import { SITE_ORIGIN } from "../seo/config";
import { sites } from "../sites";

const RELEASES = "https://github.com/dzxrly/MHWS-in-json/releases/latest";
const ASCENDANCE_SITE_ORIGIN = "https://mhwa-info.eggtargaryen.com";
const ssr = useSsrDataContext();
const router = useRouter();
const locale = useLocale();
const text = messages(locale);
const copy = text.common;
const { siteTitle: title, siteDescription: description } = text.seo;
const home = localPath(locale, "/");
const ascendanceHref = `${ASCENDANCE_SITE_ORIGIN}${home}`;
const entriesKey = `hub:entries:${locale}`;
const siteEntries = shallowRef(getPreloadedSlice<Record<string, string>>(entriesKey, ssr) ?? {});
const siteInfo = shallowRef(getPreloadedSlice<SiteInfo>("site.json", ssr));
const cards = sites.map((site) => ({ ...site, title: text[site.id].title, description: text[site.id].description }));

onServerPrefetch(() => {
  if (!ssr) return;
  const entries = Object.fromEntries(
    sites.map((site) => [site.id, resolveSiteEntryPath(router, site, ssr.readJson, locale)]),
  );
  siteEntries.value = entries;
  setPreloadedSlice(entriesKey, entries, ssr);
  siteInfo.value = ssr.readJson<SiteInfo>("site.json");
  setPreloadedSlice("site.json", siteInfo.value, ssr);
});

onMounted(async () => {
  if (!siteInfo.value) siteInfo.value = await loadSiteInfo();
});

useSeoMeta({
  title,
  description,
  canonicalPath: home,
  jsonLd: [
    {
      "@context": "https://schema.org",
      "@type": "WebSite",
      name: title,
      url: `${SITE_ORIGIN}${home}`,
      description,
      inLanguage: LOCALES[locale].tag,
    },
  ],
});
</script>

<template>
  <div class="page hub">
    <SiteCard
      class="ascendance-banner"
      :href="ascendanceHref"
      target="_blank"
      rel="noopener noreferrer"
    >
      <span class="banner-icon" aria-hidden="true"><Icon name="info" /></span>
      <span class="banner-text">
        <span class="banner-prompt">{{ copy.ascendanceBanner.prompt }}</span>{{ " " }}<span class="banner-action">{{ copy.ascendanceBanner.action }}</span>
      </span>
      <span class="card-arrow" aria-hidden="true"><Icon name="external" /></span>
    </SiteCard>
    <ul class="site-grid">
      <li v-for="site in cards" :key="site.id">
        <SiteCard class="site-card" :href="siteEntries[site.id] ?? localPath(locale, site.path)">
          <span class="site-icon"><Icon :name="site.icon" /></span>
          <span class="site-text">
            <h2 class="card-title">{{ site.title }}</h2>
            <p>{{ site.description }}</p>
          </span>
          <span class="card-arrow" aria-hidden="true"><Icon name="arrow" /></span>
        </SiteCard>
      </li>
      <li>
        <SiteCard class="site-card" :href="RELEASES" target="_blank" rel="noopener noreferrer">
          <span class="site-icon"><Icon name="archive" /></span>
          <span class="site-text">
            <h2 class="card-title">{{ copy.download }}</h2>
            <p>{{ copy.downloadDescription }}</p>
          </span>
          <span class="card-arrow" aria-hidden="true"><Icon name="external" /></span>
        </SiteCard>
      </li>
    </ul>
    <p v-if="siteInfo?.preview" class="preview-note">{{ copy.preview }}</p>
  </div>
</template>

<style scoped>
.ascendance-banner {
  margin-bottom: 16px;
  flex-direction: row;
  align-items: center;
  gap: 14px;
  padding: 14px 20px;
  border-radius: var(--shape-l-plus);
  background: color-mix(in srgb, var(--primary-container) 48%, var(--surface-low));
  border-color: color-mix(in srgb, var(--primary) 22%, transparent);
  color: var(--on-primary-container);
  -webkit-user-select: none;
  user-select: none;
}
.ascendance-banner:focus-visible {
  background: color-mix(in srgb, var(--primary-container) 66%, var(--surface-low));
  border-color: color-mix(in srgb, var(--primary) 34%, transparent);
  border-radius: var(--radius);
}
.ascendance-banner:active {
  border-radius: var(--shape-m);
}
.banner-icon {
  width: 36px;
  height: 36px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--shape-m);
  background: var(--primary);
  color: var(--on-primary);
  transition:
    border-radius var(--dur-spring) var(--spring),
    transform var(--dur-spring) var(--spring);
}
.banner-icon .icon {
  width: 20px;
  height: 20px;
}
.banner-text {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px 10px;
}
.banner-prompt {
  font-size: 0.9375rem;
  font-weight: 700;
  line-height: 1.5;
  color: var(--on-primary-container);
}
.banner-action {
  font-size: 0.875rem;
  font-weight: 600;
  line-height: 1.5;
  color: var(--primary);
  overflow-wrap: anywhere;
}
.ascendance-banner .card-arrow {
  background: var(--surface-low);
  color: var(--primary);
}
@media (hover: hover) and (pointer: fine) {
  .ascendance-banner:hover {
    background: color-mix(in srgb, var(--primary-container) 66%, var(--surface-low));
    border-color: color-mix(in srgb, var(--primary) 34%, transparent);
    border-radius: var(--radius);
  }
  .ascendance-banner:hover .banner-icon {
    border-radius: 50%;
    transform: rotate(-8deg);
  }
  .ascendance-banner:hover .banner-action {
    text-decoration: underline;
    text-underline-offset: 3px;
  }
}
.site-grid {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 16px;
}
.site-card {
  height: 100%;
  flex-direction: row;
  align-items: center;
  gap: 16px;
  padding: 18px 20px;
  -webkit-user-select: none;
  user-select: none;
}
.site-icon {
  width: 48px;
  height: 48px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--shape-l);
  background: var(--primary-container);
  color: var(--on-primary-container);
  transition:
    border-radius var(--dur-spring) var(--spring),
    transform var(--dur-spring) var(--spring);
}
/* The icon's container morphs from a rounded square into a circle. */
@media (hover: hover) {
  .site-card:hover .site-icon {
    border-radius: 50%;
    transform: rotate(-8deg);
  }
}
.site-text {
  flex: 1;
  min-width: 0;
}
.site-card p {
  margin-top: 2px;
  color: var(--on-surface-variant);
  font-size: 0.875rem;
  line-height: 1.75;
}
.preview-note {
  margin-top: 24px;
  padding: 14px 22px;
  background: var(--error-container);
  color: var(--on-error-container);
  border-radius: 20px;
}
@media (max-width: 479px) {
  .ascendance-banner {
    margin-bottom: 12px;
    gap: 12px;
    padding: 12px 16px;
  }
  .site-grid {
    grid-template-columns: 1fr;
    gap: 12px;
  }
}
</style>
