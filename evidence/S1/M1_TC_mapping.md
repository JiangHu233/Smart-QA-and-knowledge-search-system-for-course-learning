# M1 需求—测试对照与运行证据

运行命令：`cd backend && pytest -v`（29 passed，见 `M1_pytest_output.txt`）
环境：Python 3.14 / FastAPI TestClient / 临时 SQLite 文件库（alembic upgrade head，含表达式索引与 FTS5）

| 需求/规则 | 接口 | 测试用例（文件::函数） | 关键断言 |
| --- | --- | --- | --- |
| FR-01、BR-01（TC-01） | API-01 | test_auth_flow::test_register_defaults_student_active_and_hash | 默认 student/active；password_hash 非明文且为 argon2 |
| FR-01 | API-01 | test_auth_flow::test_register_duplicate_username_and_email | 重复用户名/邮箱 409（USERNAME_EXISTS/EMAIL_EXISTS），大小写不敏感 |
| FR-01 | API-01 | test_auth_flow::test_register_weak_password_rejected | 仅字母/仅数字 422 WEAK_PASSWORD |
| FR-02、BR-01（TC-03） | API-02 | test_auth_flow::test_login_by_username_and_email_uniform_failure | 用户名/邮箱均可登录；失败统一 401 AUTH_INVALID_CREDENTIALS |
| FR-02、BR-01（TC-03） | API-02 | test_auth_flow::test_token_required_and_disabled_user_rejected | 缺/伪造 token 401；禁用用户已签发令牌立即 401 |
| FR-04（TC-03） | API-05 | test_auth_flow::test_admin_user_management_flow | 创建/搜索/改角色；非管理员 403；审计日志 user.create/user.update |
| FR-04 | API-05 | test_auth_flow::test_admin_last_admin_and_self_disable_protection | 禁止禁用自己、禁止移除最后一个管理员（409） |
| FR-03、BR-02（TC-02） | API-03/04 | test_teacher_application::test_teacher_application_approve_flow | 提交→重复 409→通过改角色→重复审核 409→审计 |
| FR-03、BR-02（TC-02） | API-03/04 | test_teacher_application::test_teacher_application_reject_and_reapply | 拒绝不改角色；被拒后可重新申请 |
| FR-03 | API-03 | test_teacher_application::test_teacher_application_role_guard | 非 student 提交 403 |
| FR-03 | API-04 | test_teacher_application::test_teacher_application_admin_only_and_review_missing | 非管理员 403；不存在申请 404 |
| FR-05、BR-03（TC-04） | API-06 | test_course_invite::test_create_course_owner_member_and_permissions | owner instructor active；学生建课 403；同 owner code 唯一 409 |
| FR-06（TC-04） | API-06 | test_course_invite::test_list_my_courses_only_joined | 只返回已加入课程 |
| FR-07/08（TC-04） | API-07/08 | test_course_invite::test_invite_code_generation_and_join_student | 7 天有效、used_count=0→1；学生加入；成员列表可见 |
| FR-07/08（TC-04/05） | API-07/08 | test_course_invite::test_invite_code_assistant_role_and_mismatch | 助教码仅助教账号；学生用助教码 409 INVITE_ROLE_MISMATCH |
| FR-08（TC-05） | API-08 | test_course_invite::test_join_idempotent_and_no_used_count_double | 已 active 幂等、不重复计数 |
| FR-07/08（TC-05） | API-07/08 | test_course_invite::test_invite_expired_and_disabled | 过期 409 INVITE_EXPIRED；停用 409 INVITE_DISABLED；停用幂等 |
| FR-08（TC-05） | API-08/07 | test_course_invite::test_invite_invalid_and_cross_course | 不存在码 403；跨课程停用 404 |
| FR-07（TC-05） | API-07 | test_course_invite::test_invite_reset_creates_new_code | 同事务停用旧码+生成同角色新码 |
| FR-07（TC-05、UQ-05） | API-07/08 | test_course_invite::test_invite_no_usage_limit | 不设次数上限，多个学生均可加入 |
| FR-09、BR-05（TC-10） | API-06/09 | test_members_permissions::test_non_member_cannot_access_course_or_members | 非成员看课程/成员/邀请码 403 |
| FR-09（TC-10） | API-09 | test_members_permissions::test_student_cannot_view_members_or_invites | 学生可看详情，不可看成员/邀请码管理 |
| FR-09（TC-10/12） | API-09 | test_members_permissions::test_member_add_remove_and_leave_flow | 助教需平台助教角色；移除/退出；instructor 不可移除/退出 |
| FR-09、UQ-11（TC-10） | API-08/09 | test_members_permissions::test_reapprove_left_student_via_member_management | 退出后凭码 403 REJOIN_NEEDS_APPROVAL；教师重新批准恢复 active |
| NFR-03/BR-05（TC-11） | API-08 | test_members_permissions::test_concurrent_join_same_user_no_duplicate | 10 线程同一用户：无重复成员、used_count=1 |
| NFR-03（TC-11） | API-08 | test_members_permissions::test_concurrent_join_distinct_users_consistent_count | 10 线程不同用户：10 成员、used_count=10 |
| NFR-03（TC-11） | API-04 | test_members_permissions::test_concurrent_teacher_review_only_one_success | 两管理员并发审核：仅 1 成功、角色只改一次、审计 1 条 |
| NFR-03（TC-12） | API-01/02 | test_members_permissions::test_password_not_leaked_in_responses | 响应不含密码/argon2/password_hash；错误可读 |
| NFR-09 | API-21 | tests/test_health.py::test_health_contract | /health database/fts5/worker 检查 |

## 说明

- 所有并发用例使用独立 `SessionLocal()` 连接（真实 SQLite WAL + busy_timeout），未 mock 数据库约束。
- 每个用例前 `tests/m1_support.py::fresh_db` 保证 schema 存在（首次 `alembic upgrade head`）并清空业务表，
  不依赖开发者本地 `data/`。
- 管理员特殊口径（EQ-04）在 M1 仅涉及课程详情/成员管理放行（`allow_admin=True`）；资料/检索/下载未对
  非成员管理员放行（属 M2，不在本模块改动范围）。
