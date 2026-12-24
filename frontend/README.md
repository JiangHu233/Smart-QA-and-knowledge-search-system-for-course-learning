# 前端骨架（Vue 3 + TypeScript + Vite + Pinia + Vue Router + Element Plus + ECharts + Axios）

对应架构基线 v1.1 与三份模块实现指南：[模块一：账号课程与权限](../模块一_账号课程与权限实现指南.md)、[模块二：资料解析与检索](../模块二_资料解析与检索实现指南.md)、[模块三：统计看板与交付](../模块三_统计看板与交付实现指南.md)。当前包含：

- 路由守卫与角色菜单骨架（`src/router/index.ts`、`src/layouts/AppLayout.vue`）；
- JWT 会话存储与 Axios 拦截器（`src/utils/token.ts`、`src/api/http.ts`、`src/stores/auth.ts`）；
- 按模块划分的 API 客户端（`src/api/auth.ts`、`admin.ts`、`courses.ts`、`materials.ts`、`search.ts`、`stats.ts`）；
- 与后端对齐的 TS 类型（`src/types/api.ts`）；
- 各业务页面占位（`src/views/**`，注释标明 `TODO(M1/M2/M3)` 与对应 FR/API/TC）。

## 本地启动

```bash
cd frontend
npm install
copy .env.example .env   # Windows PowerShell 用 Copy-Item；macOS/Linux 用 cp
npm run dev              # http://localhost:5173，/api 代理到 http://localhost:8000
npm run type-check
npm run build
```

## 页面与模块归属

| 模块 | 页面 |
| --- | --- |
| M1 账号与课程 | `views/auth/*`、`views/admin/*`、`views/courses/*`（含邀请码、成员） |
| M2 资料与检索 | `views/materials/*`、`views/search/*` |
| M3 统计与交付 | `views/stats/*`（看板、学生检索明细） |

注意：前端菜单与路由只做展示控制，**权限以后端为准**；所有 `<mark>` 高亮片段由后端转义后返回，前端必须用 `v-html` 仅渲染该字段并保留后端转义结果，不得自行拼接用户输入。
