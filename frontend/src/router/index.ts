import { createRouter, createWebHistory } from 'vue-router'
import type { PlatformRole } from '@/types/api'
import { useAuthStore } from '@/stores/auth'
import { tokenStorage } from '@/utils/token'

const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/auth/LoginView.vue'),
  },
  {
    path: '/register',
    name: 'register',
    component: () => import('@/views/auth/RegisterView.vue'),
  },
  {
    path: '/',
    component: () => import('@/layouts/AppLayout.vue'),
    meta: { requiresAuth: true },
    children: [
      { path: '', redirect: '/courses' },
      {
        path: 'courses',
        name: 'courses',
        component: () => import('@/views/courses/CourseListView.vue'),
      },
      {
        path: 'courses/:id',
        name: 'course-detail',
        component: () => import('@/views/courses/CourseDetailView.vue'),
      },
      {
        path: 'courses/:id/materials',
        name: 'materials',
        component: () => import('@/views/materials/MaterialListView.vue'),
      },
      {
        path: 'courses/:id/materials/upload',
        name: 'material-upload',
        component: () => import('@/views/materials/MaterialUploadView.vue'),
      },
      {
        path: 'materials/:id',
        name: 'material-detail',
        component: () => import('@/views/materials/MaterialDetailView.vue'),
      },
      {
        path: 'courses/:id/search',
        name: 'course-search',
        component: () => import('@/views/search/CourseSearchView.vue'),
      },
      {
        path: 'me/search-history',
        name: 'my-search-history',
        component: () => import('@/views/search/MySearchHistoryView.vue'),
      },
      {
        path: 'teacher-apply',
        name: 'teacher-apply',
        component: () => import('@/views/auth/TeacherApplyView.vue'),
        meta: { roles: ['student'] },
      },
      {
        path: 'admin/users',
        name: 'admin-users',
        component: () => import('@/views/admin/UserManagementView.vue'),
        meta: { roles: ['admin'] },
      },
      {
        path: 'admin/teacher-applications',
        name: 'admin-teacher-applications',
        component: () => import('@/views/admin/TeacherApplicationsView.vue'),
        meta: { roles: ['admin'] },
      },
      {
        path: 'courses/:id/invite-codes',
        name: 'invite-codes',
        component: () => import('@/views/courses/InviteCodesView.vue'),
      },
      {
        path: 'courses/:id/members',
        name: 'members',
        component: () => import('@/views/courses/MembersView.vue'),
      },
      {
        path: 'courses/:courseId/dashboard',
        name: 'dashboard',
        component: () => import('@/views/stats/DashboardView.vue'),
      },
      {
        path: 'courses/:courseId/search-logs',
        name: 'search-logs',
        component: () => import('@/views/stats/SearchLogsView.vue'),
      },
    ],
  },
  {
    path: '/403',
    name: 'forbidden',
    component: () => import('@/views/common/ForbiddenView.vue'),
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('@/views/common/NotFoundView.vue'),
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach(async (to) => {
  const requiresAuth = to.matched.some((record) => record.meta.requiresAuth)
  if (!requiresAuth) return true

  if (!tokenStorage.get()) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }

  const auth = useAuthStore()
  if (!auth.user) {
    const user = await auth.fetchMe()
    if (!user) {
      return { name: 'login', query: { redirect: to.fullPath } }
    }
  }

  const requiredRoles = to.meta.roles as PlatformRole[] | undefined
  if (requiredRoles && auth.user && !requiredRoles.includes(auth.user.role)) {
    return { name: 'forbidden' }
  }
  return true
})

export default router
