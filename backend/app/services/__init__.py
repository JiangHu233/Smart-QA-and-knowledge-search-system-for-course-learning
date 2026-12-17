"""业务服务层：事务边界、权限对象校验与业务规则（BR）实现位置。

本层不得依赖 FastAPI Request/Response；路由只负责 HTTP 适配。
"""
