import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'
import VenueTrialView from '@/views/VenueTrialView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    // 场所试选是专项页面，必须放在 /:moduleKey 动态兜底路由之前
    { path: '/venue-trial', name: 'venue-trial', component: VenueTrialView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
