# 后端测试目录约定

- 测试使用临时 SQLite 文件库（不要 mock 数据库约束/事务/并发）；多线程并发测试必须使用独立连接。
- 每个模块新增的测试文件建议命名：
  - 模块一（账号与课程）：`test_auth_flow.py`、`test_teacher_application.py`、`test_course_invite.py`、`test_members_permissions.py`，覆盖 TC-01～TC-05、TC-10/11/12 中认证与课程部分。
  - 模块二（资料与检索）：`test_material_upload.py`、`test_parser_search.py`、`test_worker_concurrency.py`、`test_search_query.py`，覆盖 TC-06～TC-08、TC-11、TC-13。
  - 模块三（统计与交付）：`test_stats_formula.py`、`test_privacy_matrix.py`、`test_performance_baseline.py`，覆盖 TC-09、TC-10、TC-15。
- 预期结果必须与《分阶段实现与测试计划》TC 表一致；测试失败先判责，不得删断言求“全绿”。
- 运行：`pytest`；当前仅有 `/health` 冒烟测试，其余由各模块按上述文件补齐。
