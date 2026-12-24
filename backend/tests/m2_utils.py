"""模块二测试共享工具：临时文件库迁移、应用客户端、合成样例与种子数据。

说明：tests/conftest.py 是共享冻结文件，本文件为 M2 专用辅助模块，
各测试文件通过这里的 fixture/工厂自建课程、用户与资料数据（不依赖 M1 服务实现）。
"""

from __future__ import annotations

import os
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.common.database import build_engine
from app.common.security import create_access_token
from app.models.entities import Course, CourseMember, Material, User
from app.services.parsing import ParsingService
from app.storage.local import LocalStorage

BASE_DIR = Path(__file__).resolve().parents[1]
# conftest 在导入 app 前已设置 DATA_DIR（进程级临时目录），资料文件统一落盘于此
DATA_DIR = Path(os.environ["DATA_DIR"])


# ---------------------------------------------------------------------------
# 合成样例文件（TC-06/TC-13：不使用真实数据）
# ---------------------------------------------------------------------------
def make_txt_bytes(content: str = "机器学习是人工智能的核心领域。\n监督学习需要标注数据。") -> bytes:
    return content.encode("utf-8")


def make_md_bytes(content: str = "# 机器学习笔记\n\n- 神经网络基础\n- 梯度下降") -> bytes:
    return content.encode("utf-8")


def make_pdf_bytes(lines: list[str] | None = None) -> bytes:
    """用 PyMuPDF 生成含文本层的真实 PDF（标题行 + 正文行）。"""
    import fitz

    lines = lines or ["Machine Learning Basics", "Neural networks learn from data."]
    doc = fitz.open()
    try:
        page = doc.new_page()
        y = 72.0
        for line in lines:
            try:
                page.insert_text((72, y), line, fontname="china-s", fontsize=12)
            except Exception:  # noqa: BLE001 - 无 CJK 基础字库时回退拉丁字体
                page.insert_text((72, y), line.encode("ascii", "ignore").decode(), fontname="helv", fontsize=12)
            y += 18
        return doc.tobytes()
    finally:
        doc.close()


def make_scan_pdf_bytes() -> bytes:
    """扫描件样例：只有图形没有文本层（TC-06 → NO_TEXT_LAYER）。"""
    import fitz

    doc = fitz.open()
    try:
        page = doc.new_page()
        page.draw_rect(fitz.Rect(72, 72, 300, 200), color=(0, 0, 0), fill=(0.8, 0.8, 0.8))
        return doc.tobytes()
    finally:
        doc.close()


def make_corrupt_pdf_bytes() -> bytes:
    """声明为 PDF 但内容损坏的样例（TC-06 → PDF_PARSE_FAILED）。"""
    return b"%PDF-1.7\nthis is not a real pdf body \x00\x01 broken."


def make_docx_bytes(
    paragraphs: list[str] | None = None,
    table_rows: list[list[str]] | None = None,
) -> bytes:
    """用 python-docx 生成真实 DOCX（段落 + 可选表格）。"""
    import io

    import docx as docx_lib

    paragraphs = paragraphs or ["软件工程导论", "课程目标与考核方式"]
    document = docx_lib.Document()
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    if table_rows:
        table = document.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for r, row in enumerate(table_rows):
            for c, cell in enumerate(row):
                table.cell(r, c).text = cell
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# 临时文件库 + Alembic 迁移 + 应用客户端
# ---------------------------------------------------------------------------
@dataclass
class TestApp:
    engine: Engine
    Session: sessionmaker
    client: TestClient
    data_dir: Path = DATA_DIR

    @property
    def storage(self) -> LocalStorage:
        return LocalStorage(DATA_DIR)

    def auth(self, user: User) -> dict[str, str]:
        token, _ = create_access_token(user.id, user.role)
        return {"Authorization": f"Bearer {token}"}

    def material_path(self, course_id: int, stored_filename: str) -> Path:
        return self.storage.path_for(course_id, stored_filename)


def create_test_app(tmp_path: Path, monkeypatch) -> TestApp:
    """每个测试独立的 SQLite 文件库：先跑真实 Alembic 迁移，再覆盖 get_db。"""
    # 每个测试的库都是全新 DB（course_id 从 1 开始），共享 DATA_DIR 中的
    # 历史资料文件会造成跨用例污染：先清空资料目录
    shutil.rmtree(DATA_DIR / "materials", ignore_errors=True)

    db_path = tmp_path / "m2-test.db"
    url = f"sqlite:///{db_path.as_posix()}"
    engine = build_engine(url)

    # 先以真实配置构建应用单例（create_app 在进程内只执行一次），再打迁移桩
    from app.main import app  # noqa: F401 - 触发 create_app()

    # migrations/env.py 在每次迁移执行时 `from app.common.config import get_settings`；
    # 测试中把该符号替换为指向临时库的桩配置（不动共享冻结文件）
    from app.common import config as app_config

    class _StubSettings:
        sqlalchemy_url = url

    monkeypatch.setattr(app_config, "get_settings", lambda: _StubSettings())
    alembic_cfg = Config(str(BASE_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BASE_DIR / "migrations"))
    command.upgrade(alembic_cfg, "head")

    session_factory = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    from app.common.deps import get_db
    from app.main import app

    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    return TestApp(engine=engine, Session=session_factory, client=client)


# ---------------------------------------------------------------------------
# 种子数据
# ---------------------------------------------------------------------------
def seed_user(
    session_factory,
    *,
    username: str,
    role: str = "student",
    email: str | None = None,
) -> User:
    db = session_factory()
    try:
        user = User(
            username=username,
            email=email or f"{username}@example.com",
            password_hash="test-not-used",
            role=role,
            status="active",
        )
        db.add(user)
        db.commit()
        return user
    finally:
        db.close()


def seed_course(session_factory, *, owner_id: int, name: str = "软件工程", code: str = "SE101") -> Course:
    db = session_factory()
    try:
        from app.common.time import utcnow

        course = Course(name=name, code=code, owner_id=owner_id, created_at=utcnow(), updated_at=utcnow())
        db.add(course)
        db.commit()
        return course
    finally:
        db.close()


def seed_member(session_factory, *, course_id: int, user_id: int, course_role: str) -> CourseMember:
    db = session_factory()
    try:
        from app.common.time import utcnow

        member = CourseMember(
            course_id=course_id,
            user_id=user_id,
            course_role=course_role,
            status="active",
            joined_at=utcnow(),
        )
        db.add(member)
        db.commit()
        return member
    finally:
        db.close()


def seed_material(
    session_factory,
    *,
    course_id: int,
    title: str,
    file_ext: str = "txt",
    status: str = "processing",
    uploaded_by: int | None = None,
    stored_filename: str | None = None,
    content: bytes | None = None,
) -> Material:
    """直接插入资料行（跳过上传校验），可选写入真实文件。"""
    db = session_factory()
    try:
        from app.common.time import utcnow

        now = utcnow()
        material = Material(
            course_id=course_id,
            title=title,
            description=None,
            original_filename=f"{title}.{file_ext}",
            stored_filename=stored_filename or f"{uuid.uuid4().hex}.{file_ext}",
            file_ext=file_ext,
            size_bytes=len(content) if content is not None else 128,
            uploaded_by=uploaded_by or 1,
            status=status,
            created_at=now,
            updated_at=now,
        )
        db.add(material)
        db.commit()
        if content is not None:
            path = LocalStorage(DATA_DIR).path_for(course_id, material.stored_filename)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        return material
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Worker / 检索辅助断言
# ---------------------------------------------------------------------------
def run_worker(session_factory, max_items: int = 50) -> int:
    """用独立 Session 驱动解析循环（等价 worker.tasks.process_next_pending）。"""
    processed = 0
    while processed < max_items:
        db = session_factory()
        try:
            if not ParsingService(db).process_next_pending():
                break
        finally:
            db.close()
        processed += 1
    return processed


def fts_row_count(engine: Engine, material_id: int) -> int:
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT COUNT(*) FROM material_fts WHERE material_id = :mid"),
            {"mid": material_id},
        ).scalar()
        return int(row or 0)


def segment_count(session_factory, material_id: int) -> int:
    db = session_factory()
    try:
        from sqlalchemy import func, select

        from app.models.entities import MaterialSegment

        return int(
            db.execute(
                select(func.count())
                .select_from(MaterialSegment)
                .where(MaterialSegment.material_id == material_id)
            ).scalar()
            or 0
        )
    finally:
        db.close()


def stored_filename_of(session_factory, material_id: int) -> str:
    """从数据库读取 stored_filename（API 契约不外泄内部文件名）。"""
    db = session_factory()
    try:
        row = db.get(Material, material_id)
        assert row is not None, f"material {material_id} 不存在"
        return row.stored_filename
    finally:
        db.close()


def access_log_count(session_factory, *, material_id: int, user_id: int | None = None) -> int:
    db = session_factory()
    try:
        from sqlalchemy import func, select

        from app.models.entities import MaterialAccessLog

        stmt = select(func.count()).select_from(MaterialAccessLog)
        if user_id is not None:
            stmt = stmt.where(MaterialAccessLog.user_id == user_id)
        else:
            stmt = stmt.where(MaterialAccessLog.material_id == material_id)
        return int(db.execute(stmt).scalar() or 0)
    finally:
        db.close()


def search_log_count(session_factory, *, user_id: int | None = None) -> int:
    db = session_factory()
    try:
        from sqlalchemy import func, select

        from app.models.entities import SearchLog

        stmt = select(func.count()).select_from(SearchLog)
        if user_id is not None:
            stmt = stmt.where(SearchLog.user_id == user_id)
        return int(db.execute(stmt).scalar() or 0)
    finally:
        db.close()


def course_fixture(app_env: TestApp, *, include_assistant: bool = True) -> SimpleNamespace:
    """teacher(+assistant)/student/outsider + 课程与成员（BR-05 测试底座）。"""
    teacher = seed_user(app_env.Session, username="teacher1", role="teacher")
    student = seed_user(app_env.Session, username="student1", role="student")
    outsider = seed_user(app_env.Session, username="outsider1", role="student")
    course = seed_course(app_env.Session, owner_id=teacher.id)
    seed_member(app_env.Session, course_id=course.id, user_id=teacher.id, course_role="instructor")
    assistant = None
    if include_assistant:
        assistant = seed_user(app_env.Session, username="assistant1", role="assistant")
        seed_member(app_env.Session, course_id=course.id, user_id=assistant.id, course_role="assistant")
    seed_member(app_env.Session, course_id=course.id, user_id=student.id, course_role="student")
    return SimpleNamespace(
        env=app_env,
        course=course,
        teacher=teacher,
        assistant=assistant,
        student=student,
        outsider=outsider,
    )
