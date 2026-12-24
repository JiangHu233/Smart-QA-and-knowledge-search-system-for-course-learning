# 模板 H：M1 账号、课程与权限域 审查与测试记录

```text
任务/提交标识：S1 / TASK-02～TASK-05；基线提交 97cd814（dev-ssd 分支上实现）
实现者/审查者：开发 A（M1） / 组长（待另一成员按模板 H 交叉 diff 复核签字）
需求和契约是否满足：是。FR-01～FR-09、BR-01～BR-05、API-01～API-09、TC-01～TC-05、
  M1 相关 TC-10/11/12 全部有真实运行记录；证据见本目录
  evidence/S1/M1_pytest_output.txt（29 passed）、M1_TC_mapping.md。
权限、事务、并发、幂等是否检查：是。
  - 权限以后端为准：除 /auth/register、/auth/login、/health 外均经 get_current_user；
    课程资源经 require_course_roles；管理员 allow_admin 仅用于课程详情/成员管理。
  - 教师审核（pending→approved/rejected）、建课写 owner 成员、邀请码加入写成员并计数、
    成员增删改，均在同一事务内显式 commit/rollback。
  - 并发：TC-11 用真实多连接/多线程验证——同一邀请码 10 线程同一用户无重复成员且
    used_count=1；10 线程不同用户 used_count=10；两名管理员并发审核仅 1 人成功、角色只改一次。
  - 幂等：已 active 成员重复加入返回 already_member=true 且不重复计数；重复停用邀请码
    幂等返回当前状态；移除已退出成员为 no-op。
  - 唯一约束兜底：users(username/email)、courses(owner_id,code)、course_members(course_id,user_id)、
    invite_codes(code)、teacher_applications 部分唯一索引（pending）均为最后防线。
测试命令/环境/结果位置：
  后端：cd backend && pytest -v  → 29 passed（Python 3.14，临时 SQLite 文件库 + alembic upgrade head）
    结果：evidence/S1/M1_pytest_output.txt
  前端：cd frontend && npm run type-check && npm run build  → 通过
    结果：evidence/S1/M1_frontend_typecheck.txt、evidence/S1/M1_frontend_build.txt
未执行及阻塞：
  - S1 前端浏览器端人工走查（PV/SC 演示链）需由非 AI 角色在真实环境手工执行并签字；
    本次仅完成后端接口测试与前端编译/类型检查，未替代人工 PV 走查。
  - 组件库打包 chunk >500kB 为既有骨架（Element Plus 全量引入）告警，非 M1 引入，待 M3 交付优化。
发现问题和处理：
  - 管理员自禁用/最后一名 active 管理员保护：确认口径为禁止禁用自己、禁止禁用或降级
    最后一个 active admin（错误码 CANNOT_DISABLE_SELF / LAST_ADMIN_PROTECTED），已在实现与 TC 中固定。
  - 邀请码对外状态为计算值（active/disabled/expired），不直接暴露 DB 的 active 字段，已在实现与 TC 固定。
文档是否同步：本次实现未改动共享内核（common/**、models/**、main.py、router.py、schemas/common.py、
  migrations/**、conftest.py、tests/test_health.py）与接口契约（schemas/auth.py、schemas/course.py、
  frontend/src/types/api.ts 字段未变），故无需变更申请。如组长复核认定需回填 TV/ADR 结果，
  请在最终段统一登记。
结论：后端实现与 M1 相关 TC 通过（待非 AI 角色交叉 diff 复核与 PV 走查后最终签署）；前端类型检查/构建通过。
```

## 变更范围（本次提交涉及文件）

后端（M1 归属）：

- `backend/app/repos/auth.py`、`backend/app/repos/courses.py`
- `backend/app/services/auth.py`、`backend/app/services/course.py`
- `backend/tests/m1_support.py`（新增测试支撑）
- `backend/tests/test_auth_flow.py`、`test_teacher_application.py`、`test_course_invite.py`、`test_members_permissions.py`

前端（M1 归属）：

- `frontend/src/views/auth/{LoginView,RegisterView,TeacherApplyView}.vue`
- `frontend/src/views/admin/{UserManagementView,TeacherApplicationsView}.vue`
- `frontend/src/views/courses/{CourseListView,CourseDetailView,InviteCodesView,MembersView}.vue`

只读/未改动（共享冻结）：`app/common/**`、`app/models/**`、`app/main.py`、`app/api/router.py`、
`app/schemas/**`、`app/api/{auth,admin,courses}.py`（路由骨架按既有契约调用 Service）、`migrations/**`、
`tests/conftest.py`、`tests/test_health.py`、`frontend/src/{api,router,layouts,stores,types}` 等。

## 已删除的占位

`services/auth.py`、`services/course.py`、`repos/auth.py`、`repos/courses.py` 中的
`not_implemented(...)` 占位与 `TODO(M1)` 注释全部替换为真实实现（已用 grep 校验无残留）。
