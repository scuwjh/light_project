import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/',
    name: 'Home',
    redirect: '/workflow'
  },
  {
    path: '/workflow',
    name: 'WorkflowOverview',
    component: () => import('@/views/WorkflowOverview.vue')
  },
  {
    path: '/tasks',
    name: 'TaskManagement',
    component: () => import('@/views/TaskManagement.vue')
  },
  {
    path: '/annotation',
    name: 'ManualAnnotation',
    component: () => import('@/views/ManualAnnotation.vue')
  },
  {
    path: '/annotation/:ctx_id/:resp_id',
    name: 'AnnotationDetail',
    component: () => import('@/views/AnnotationDetail.vue'),
    props: true
  },
  {
    path: '/review',
    name: 'AutoReview',
    component: () => import('@/views/AutoReview.vue')
  },
  {
    path: '/review/:eval_id',
    name: 'ReviewDetail',
    component: () => import('@/views/ReviewDetail.vue'),
    props: true
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

export default router
