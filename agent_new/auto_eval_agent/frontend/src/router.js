import { createRouter, createWebHistory } from 'vue-router'
import Home from './views/Home.vue'
import Evaluation from './views/Evaluation.vue'

const routes = [
  {
    path: '/',
    name: 'Home',
    component: Home,
  },
  {
    path: '/evaluation',
    name: 'Evaluation',
    component: Evaluation,
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

export default router
