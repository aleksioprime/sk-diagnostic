import { createRouter, createWebHistory } from 'vue-router'
import { setUnauthorizedHandler } from 'sk-ui'
import { pageTitle } from '@/brand'
import AppLayout from '@/layouts/AppLayout.vue'
import { useAuthStore } from '@/stores/auth'

export const routes = [
  { path: '/login', name: 'login', component: () => import('@/views/auth/LoginView.vue'), meta: { public: true } },
  {
    path: '/auth/magic',
    name: 'magic-link',
    component: () => import('@/views/auth/MagicLinkView.vue'),
    meta: { public: true },
  },
  {
    path: '/take/personal/:id(\\d+)',
    name: 'personal-attempt',
    component: () => import('@/views/my/AttemptPassView.vue'),
    props: (route) => ({ id: route.params.id, personal: true }),
    meta: { public: true },
  },
  {
    path: '/take/:token',
    name: 'guest-attempt',
    component: () => import('@/views/my/AttemptPassView.vue'),
    props: true,
    meta: { public: true },
  },
  {
    path: '/my/:id',
    name: 'attempt-pass',
    component: () => import('@/views/my/AttemptPassView.vue'),
    props: true,
  },
  {
    path: '/admin/tests/:id/preview',
    name: 'admin-test-preview',
    component: () => import('@/views/admin/TestPreviewView.vue'),
    props: true,
    meta: { admin: true },
  },
  {
    path: '/',
    component: AppLayout,
    children: [
      { path: '', name: 'home', component: { render: () => null } },
      { path: 'my', name: 'my', component: () => import('@/views/my/MyAttemptsView.vue') },
      {
        path: 'assignments',
        name: 'assignments',
        component: () => import('@/views/assignments/AssignmentListView.vue'),
        meta: { psychologist: true },
      },
      {
        path: 'assignments/:id',
        name: 'assignment',
        component: () => import('@/views/assignments/AssignmentView.vue'),
        props: true,
        meta: { psychologist: true },
      },
      {
        path: 'attempts/:id',
        name: 'attempt',
        component: () => import('@/views/attempts/AttemptResultView.vue'),
        props: true,
        meta: { psychologist: true },
      },
      { path: 'profile', name: 'profile', component: () => import('@/views/profile/ProfileView.vue') },
      {
        path: 'admin/tests',
        name: 'admin-tests',
        component: () => import('@/views/admin/TestsView.vue'),
        meta: { admin: true },
      },
      {
        path: 'admin/tests/:id/questions',
        name: 'admin-test-questions',
        component: () => import('@/views/admin/TestContentView.vue'),
        meta: { admin: true },
      },
      {
        path: 'admin/tests/:id/check',
        name: 'admin-test-check',
        component: () => import('@/views/admin/TestCheckView.vue'),
        meta: { admin: true },
      },
      {
        path: 'admin/tests/:id',
        name: 'admin-test',
        component: () => import('@/views/admin/TestEditorView.vue'),
        meta: { admin: true },
      },
      {
        path: 'admin/people',
        name: 'admin-people',
        component: () => import('@/views/admin/PeopleView.vue'),
        meta: { admin: true },
      },
      {
        path: 'admin/psychologists',
        name: 'admin-psychologists',
        component: () => import('@/views/admin/PsychologistsView.vue'),
        meta: { admin: true },
      },
    ],
  },
  { path: '/:pathMatch(.*)*', redirect: { name: 'home' } },
]

export const router = createRouter({
  history: createWebHistory(),
  routes,
})

/** Проверка доступа к маршруту. Вынесена отдельно, чтобы её можно было протестировать. */
export function resolveAccess(to, auth) {
  if (to.meta.public) return true
  if (!auth.isAuthenticated) return { name: 'login', query: { next: to.fullPath } }
  if (to.name === 'home') return { name: auth.isPsychologist ? 'assignments' : 'my' }
  if (to.meta.psychologist && !auth.isPsychologist) return { name: 'my' }
  if (to.meta.admin && !auth.isAdmin) return { name: 'home' }
  return true
}

router.afterEach((to) => {
  // Прохождение методики ставит заголовок вкладки само
  if (!['attempt-pass', 'guest-attempt', 'personal-attempt', 'admin-test-preview'].includes(to.name)) document.title = pageTitle(to.meta.title)
})

router.beforeEach(async (to) => {
  if (to.name === 'guest-attempt' || to.name === 'personal-attempt') return true
  const auth = useAuthStore()
  await auth.load()
  return resolveAccess(to, auth)
})

setUnauthorizedHandler(() => {
  const auth = useAuthStore()
  auth.setUser(null)
  const current = router.currentRoute.value
  // До завершения первой навигации маршрута ещё нет: доступ решит beforeEach
  if (!current.matched.length || current.meta.public) return
  router.push({ name: 'login', query: { next: current.fullPath } })
})
