from __future__ import annotations

import os
import tempfile

# 必须在导入 app.* 之前设置测试环境，避免读取开发者本地 .env / 真实数据目录
os.environ["APP_ENV"] = "test"
os.environ["JWT_SECRET"] = "test-only-secret-not-for-production"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="course_qa_test_")
os.environ["WORKER_ENABLED"] = "false"
os.environ.pop("DATABASE_URL", None)

import pytest


@pytest.fixture()
def client():
    """基础 TestClient；模块测试应各自准备/清理数据库与临时 DATA_DIR。"""
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client
