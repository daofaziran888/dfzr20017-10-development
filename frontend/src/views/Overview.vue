<template>
  <section class="page">
    <header class="page-head">
      <div>
        <h2>运营概览</h2>
        <p class="page-desc">汇总各业务模块的关键指标，先看总量再看异常。</p>
      </div>
    </header>
    <p v-if="state === 'error'" role="alert">概览暂时无法读取。 <button class="btn" @click="reload">重试</button></p>
    <p v-else-if="state === 'loading'" role="status">正在读取概览…</p>
    <div v-if="state === 'ready'" class="stat-row">
      <article v-for="card in cards" :key="card.label" class="stat-card">
        <span class="stat-label">{{ card.label }}</span>
        <strong class="stat-value">{{ card.value }}</strong>
      </article>
    </div>
    <div v-if="state === 'ready'" class="table-scroll"><table class="data-table">
      <thead>
        <tr><th>业务模块</th><th>记录总数</th><th>待处理</th><th>异常量</th></tr>
      </thead>
      <tbody>
        <tr v-for="row in moduleRows" :key="row.name">
          <td>{{ moduleLabel(row.name) }}</td>
          <td>{{ row.created }}</td>
          <td>{{ row.pending }}</td>
          <td>{{ row.abnormal }}</td>
        </tr>
      </tbody>
    </table></div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { fetchJson } from '@/api/client'

type Overview = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

const MODULE_LABELS: Record<string, string> = {
  heritage_item: '非遗项目',
  inheritor: '传承人名录',
  skill_record: '技艺实录',
  workshop: '传习所',
  training: '授徒记录',
  exhibition: '展演活动',
  survey: '田野调查',
  endangerment: '濒危评估',
  funding: '专项经费',
  audit: '专家评审',
  documentation: '文献档案',
  restoration: '修复保护',
  product_dev: '文创开发',
  festival: '民俗节庆',
  digital_archive: '数字档案',
  cooperation: '合作交流',
  rights: '知识产权',
  annual_report: '年度报告',
  trial_venue: '试选场所档案',
  trial_offering: '课程开班条目',
  venue_trial: '场所试选记录',
  makeup_application: '补办课位申请',
  checkin_roster: '报到名单',
}

function moduleLabel(name: string): string {
  return MODULE_LABELS[name] ?? name
}

const cards = ref<Overview['cards']>([])
const moduleRows = ref<Overview['modules']>([])

const state = ref<'loading' | 'ready' | 'error'>('loading')
async function reload() {
  state.value = 'loading'
  try {
    const payload = await fetchJson<Overview>('/api/overview')
    cards.value = payload.cards
    moduleRows.value = payload.modules
    state.value = 'ready'
  } catch {
    state.value = 'error'
  }
}
onMounted(reload)
</script>
