<script setup lang="ts">
import { computed, ref } from "vue";
import { MonsterIcon, SiteChip, SiteControlGroup } from "../../components";
import { LOCALES, useLocale, translator } from "../../i18n";
import MissionCombat from "./MissionCombat.vue";
import MissionHitzones from "./MissionHitzones.vue";
import { useMissionHitzones } from "./hitzones";
import type { Mission, MissionReward } from "./catalog";
import { number, targetName } from "./format";

const props = defineProps<{ quest: Mission }>();
const locale = useLocale();
const t = translator(locale, "missions");
const itemList = new Intl.ListFormat(LOCALES[locale].tag, { type: "unit" });
const targetIndex = ref(0);
const target = computed(() => props.quest.targets[targetIndex.value]);
const subBossIndex = ref(0);
const subBoss = computed(() => props.quest.subBosses?.[subBossIndex.value]);
const { data: hitzones, error: hitzoneError } = useMissionHitzones(props.quest, locale);
const targetSummaries = computed(() =>
  props.quest.targets.map((item) => {
    const solo = item.combat?.parties.find((p) => p.players === 1)?.health.map((h) => h.hp) ?? [];
    const minHp = Math.min(...solo);
    const maxHp = Math.max(...solo);
    const hpText = solo.length ? t("soloHealth", {
      hp: minHp === maxHp ? number(minHp) : `${number(minHp)}–${number(maxHp)}`,
    }) : "";
    return {
      label: targetName(item, t),
      detail: [item.objective, hpText].filter(Boolean).join(" · "),
    };
  }),
);
const rewardGroups = computed(() => {
  const groups = new Map<string, MissionReward[]>();
  for (const reward of props.quest.rewards) {
    const items = groups.get(reward.group);
    if (items) items.push(reward);
    else groups.set(reward.group, [reward]);
  }
  return groups;
});
</script>

<template>
  <div class="mission-details">
    <dl class="quest-facts">
      <div><dt>{{ t("stage") }}</dt><dd>{{ quest.stage || "—" }}</dd></div>
      <div><dt>{{ t("requirements") }}</dt><dd>{{ quest.hr == null ? "—" : t("rankRequired", { rank: quest.hr }) }}<template v-if="quest.mr > 0"> · MR {{ quest.mr }}</template></dd></div>
      <div><dt>{{ t("maxPlayers") }}</dt><dd>{{ quest.maxPlayers === 1 ? t("onePlayer") : t("players", { count: quest.maxPlayers }) }}</dd></div>
      <div><dt>{{ t("timeLimit") }}</dt><dd>{{ t("minutes", { count: number(quest.timeLimit) }) }}</dd></div>
      <div><dt>{{ t("faintLimit") }}</dt><dd>{{ t("faints", { count: quest.faints }) }}</dd></div>
      <div><dt>{{ t("money") }}</dt><dd>{{ number(quest.money) }} z</dd></div>
    </dl>
    <section class="detail-content" aria-labelledby="mission-targets-heading">
      <h2 id="mission-targets-heading">{{ t("targetData") }}</h2>
      <div v-if="quest.targets.length > 1" class="detail-targets" role="group" :aria-label="t('pickTarget')">
        <SiteChip v-for="(item, index) in quest.targets" :key="index"
          :pressed="targetIndex === index" @click="targetIndex = index">
          <MonsterIcon :target="item" />
          <span><small>{{ t("targetNumber", { i: index + 1 }) }}</small><b>{{ targetName(item, t) }}</b></span>
        </SiteChip>
      </div>
      <ul v-if="quest.targets.length > 1" class="target-overview" :aria-label="t('allTargetStats')">
        <li v-for="(item, index) in targetSummaries" :key="index">
          <strong>{{ item.label }}</strong>
          <span v-if="item.detail"> · {{ item.detail }}</span>
        </li>
      </ul>
      <template v-if="target">
        <div class="target-title">
          <MonsterIcon v-if="quest.targets.length === 1" :target="target" />
          <div>
            <h3>{{ targetName(target, t) }}</h3>
            <p v-if="target.objective || target.spawn">{{ [target.objective, target.spawn].filter(Boolean).join(" · ") }}</p>
          </div>
        </div>
        <MissionCombat v-if="target.combat" :combat="target.combat" />
        <MissionHitzones v-if="target.hitzoneId" :key="targetIndex"
          :hitzone-id="target.hitzoneId" :data="hitzones" :error="hitzoneError" />
      </template>
      <p v-else class="detail-note">{{ quest.type }}</p>
    </section>
    <details v-if="subBoss" class="detail-content mission-sub-bosses">
      <summary>{{ t("subBosses") }}</summary>
      <SiteControlGroup class="detail-targets" role="group" :aria-label="t('subBosses')">
        <SiteChip v-for="(item, index) in quest.subBosses" :key="index"
          :pressed="subBossIndex === index" @click="subBossIndex = index">
          <MonsterIcon :target="item" />
          <b>{{ targetName(item, t) }}</b>
        </SiteChip>
      </SiteControlGroup>
      <MissionHitzones :key="subBossIndex"
        :hitzone-id="subBoss.hitzoneId" :data="hitzones" :error="hitzoneError" />
    </details>
    <section class="detail-content" aria-labelledby="mission-rewards-heading">
      <h2 id="mission-rewards-heading">{{ t("rewards") }}</h2>
      <dl v-if="quest.hrPoints > 0 || quest.points > 0" class="quest-points">
        <div v-if="quest.hrPoints > 0"><dt>{{ t("hrPoints") }}</dt><dd>{{ number(quest.hrPoints) }}</dd></div>
        <div v-if="quest.points > 0"><dt>{{ t("surveyPoints") }}</dt><dd>{{ number(quest.points) }}</dd></div>
      </dl>
      <section v-for="[group, rewards] in rewardGroups" :key="group" class="reward-group">
        <h3>{{ group }}</h3>
        <div class="mission-table-scroll">
          <table class="data-table mission-table">
            <thead><tr><th scope="col">{{ t("item") }}</th><th scope="col">{{ t("quantity") }}</th><th scope="col">{{ t("probability") }}</th></tr></thead>
            <tbody><tr v-for="(reward, i) in rewards" :key="i">
              <th scope="row">{{ reward.name }}</th><td>×{{ number(reward.quantity) }}</td><td>{{ reward.probability == null ? "—" : number(reward.probability) + "%" }}</td>
            </tr></tbody>
          </table>
        </div>
      </section>
      <section v-if="quest.rankRewards?.length" class="reward-group">
        <h3>{{ t("rankRewards") }}</h3>
        <div class="mission-table-scroll">
          <table class="data-table mission-table rank-rewards">
            <thead><tr><th scope="col">{{ t("rank") }}</th><th scope="col">{{ t("money") }}</th><th scope="col">{{ t("surveyPoints") }}</th><th scope="col">{{ t("hrPoints") }}</th><th scope="col">{{ t("item") }}</th></tr></thead>
            <tbody><tr v-for="entry in quest.rankRewards" :key="entry.rank">
              <th scope="row">{{ entry.rank }}</th><td>{{ number(entry.money) }} z</td><td>{{ number(entry.points) }}</td><td>{{ number(entry.hrPoints) }}</td>
              <td>{{ itemList.format(entry.items.map(item => item.name + ' ×' + number(item.quantity))) || '—' }}</td>
            </tr></tbody>
          </table>
        </div>
      </section>
      <p v-if="!quest.rewards.length && !quest.rankRewards?.length" class="detail-note">{{ t("noItemRewards") }}</p>
      <details v-if="quest.rewardSlots?.length" class="reward-slots">
        <summary>{{ t("commonSlots") }}</summary>
        <ul class="hp-grades" :aria-label="t('commonSlotsOdds')">
          <li v-for="slot in quest.rewardSlots" :key="slot.count">
            <b>{{ t("slots", { count: slot.count }) }}</b><span>{{ number(slot.probability) }}%</span>
          </li>
        </ul>
      </details>
    </section>
    <section class="detail-content quest-description" aria-labelledby="mission-description-heading">
      <h2 id="mission-description-heading">{{ t("description") }}</h2>
      <dl>
        <div><dt>{{ t("questId") }}</dt><dd class="mono">{{ quest.id }}</dd></div>
        <div><dt>{{ t("questType") }}</dt><dd>{{ quest.category }} · {{ quest.type }}</dd></div>
        <div v-if="quest.prerequisite"><dt>{{ t("prerequisite") }}</dt><dd>{{ quest.prerequisite }}</dd></div>
        <div v-if="quest.client"><dt>{{ t("client") }}</dt><dd>{{ quest.client }}</dd></div>
        <div v-if="quest.description"><dt>{{ t("request") }}</dt><dd>{{ quest.description }}</dd></div>
      </dl>
    </section>
  </div>
</template>
