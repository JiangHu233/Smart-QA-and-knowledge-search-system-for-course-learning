"""TC-06 / TC-08 / TC-12（上传与资料管理部分）：上传校验、流式落盘、标题唯一、
列表权限、下载与访问日志、下架/恢复/重试生命周期。

所有样例资料均为测试中合成的数据，不含真实内容。
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from app.common.errors import AppError
from app.services.material import MaterialService
from tests.m2_utils import (
    access_log_count,
    course_fixture,
    create_test_app,
    fts_row_count,
    make_corrupt_pdf_bytes,
    make_docx_bytes,
    make_md_bytes,
    make_pdf_bytes,
    make_scan_pdf_bytes,
    make_txt_bytes,
    run_worker,
    segment_count,
    stored_filename_of,
)


@pytest.fixture()
def app_env(tmp_path, monkeypatch):
    env = create_test_app(tmp_path, monkeypatch)
    with env.client:
        yield env
    from app.common.deps import get_db
    from app.main import app

    app.dependency_overrides.pop(get_db, None)


@pytest.fixture()
def ctx(app_env):
    return course_fixture(app_env)


API = "/api/v1"


def _course_dir(env, course_id: int) -> Path:
    return env.data_dir / "materials" / str(course_id)


# ---------------------------------------------------------------------------
# TC-06：四种格式上传 → processing → available
# ---------------------------------------------------------------------------
def test_upload_txt_success_enters_processing(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    response = env.client.post(
        f"{API}/courses/{course.id}/materials",
        data={"title": "课程简介", "description": "合成样例"},
        files={"upload": ("课程简介.txt", make_txt_bytes(), "text/plain")},
        headers=env.auth(teacher),
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "processing"
    assert body["file_ext"] == "txt"
    assert body["original_filename"] == "课程简介.txt"
    assert body["size_bytes"] == len(make_txt_bytes())

    stored = env.material_path(course.id, stored_filename_of(env.Session, body["id"]))
    assert stored.is_file()
    assert stored.read_bytes() == make_txt_bytes()


def test_upload_pdf_docx_md_success(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    samples = [
        ("讲义.pdf", make_pdf_bytes(["Machine Learning", "Deep Learning"]), "application/pdf"),
        ("笔记.docx", make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
        ("提纲.md", make_md_bytes(), "text/markdown"),
    ]
    for index, (filename, content, mime) in enumerate(samples):
        response = env.client.post(
            f"{API}/courses/{course.id}/materials",
            data={"title": f"资料{index}"},
            files={"upload": (filename, content, mime)},
            headers=env.auth(teacher),
        )
        assert response.status_code == 201, response.text


def test_upload_then_worker_processes_to_available_with_segments_and_index(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    upload = env.client.post(
        f"{API}/courses/{course.id}/materials",
        data={"title": "机器学习入门"},
        files={"upload": ("入门.txt", make_txt_bytes(), "text/plain")},
        headers=env.auth(teacher),
    )
    material_id = upload.json()["id"]

    assert run_worker(env.Session) == 1

    detail = env.client.get(f"{API}/materials/{material_id}", headers=env.auth(teacher))
    body = detail.json()
    assert body["status"] == "available"
    assert body["error_message"] is None
    assert body["indexed_at"] is not None
    # 标题片段 seq=0 + 正文片段 seq=1..，FTS 索引行数与片段数一致
    assert segment_count(env.Session, material_id) >= 2
    assert fts_row_count(env.engine, material_id) == segment_count(env.Session, material_id)


# ---------------------------------------------------------------------------
# TC-06/TC-12：非法输入拒绝且不建记录不保存文件
# ---------------------------------------------------------------------------
def test_upload_invalid_extension_rejected(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    response = env.client.post(
        f"{API}/courses/{course.id}/materials",
        data={"title": "程序"},
        files={"upload": ("virus.exe", b"MZ binary", "application/octet-stream")},
        headers=env.auth(teacher),
    )
    assert response.status_code == 415
    assert response.json()["code"] == "MATERIAL_TYPE_UNSUPPORTED"
    assert list(_course_dir(env, course.id).glob("*")) == []


def test_upload_disguised_pdf_rejected(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    response = env.client.post(
        f"{API}/courses/{course.id}/materials",
        data={"title": "伪装 PDF"},
        files={"upload": ("fake.pdf", b"plain text, not a pdf", "application/pdf")},
        headers=env.auth(teacher),
    )
    assert response.status_code == 415
    assert response.json()["code"] == "MATERIAL_FILE_INVALID"
    assert list(_course_dir(env, course.id).glob("*")) == []


def test_upload_disguised_docx_rejected(ctx):
    import zipfile
    from io import BytesIO

    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as bundle:
        bundle.writestr("other.txt", "zip 但没有 word/document.xml")
    response = env.client.post(
        f"{API}/courses/{course.id}/materials",
        data={"title": "伪装 DOCX"},
        files={"upload": ("fake.docx", buffer.getvalue(), "application/octet-stream")},
        headers=env.auth(teacher),
    )
    assert response.status_code == 415
    assert list(_course_dir(env, course.id).glob("*")) == []


def test_upload_empty_file_rejected(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    response = env.client.post(
        f"{API}/courses/{course.id}/materials",
        data={"title": "空文件"},
        files={"upload": ("empty.txt", b"", "text/plain")},
        headers=env.auth(teacher),
    )
    assert response.status_code == 415
    assert response.json()["code"] == "MATERIAL_FILE_EMPTY"
    assert list(_course_dir(env, course.id).glob("*")) == []


def test_upload_binary_in_txt_rejected(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    response = env.client.post(
        f"{API}/courses/{course.id}/materials",
        data={"title": "含 NUL 文本"},
        files={"upload": ("bin.txt", b"abc\x00def", "text/plain")},
        headers=env.auth(teacher),
    )
    assert response.status_code == 415
    assert response.json()["code"] == "MATERIAL_TEXT_INVALID"


def test_upload_blank_title_rejected(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    response = env.client.post(
        f"{API}/courses/{course.id}/materials",
        data={"title": "   "},
        files={"upload": ("a.txt", make_txt_bytes(), "text/plain")},
        headers=env.auth(teacher),
    )
    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_upload_student_and_non_member_forbidden(ctx):
    env, course, student, outsider = ctx.env, ctx.course, ctx.student, ctx.outsider
    for user in (student, outsider):
        response = env.client.post(
            f"{API}/courses/{course.id}/materials",
            data={"title": "不允许"},
            files={"upload": ("x.txt", make_txt_bytes(), "text/plain")},
            headers=env.auth(user),
        )
        assert response.status_code == 403


# ---------------------------------------------------------------------------
# TC-06：标题唯一（trim/lower）与并发唯一索引兜底
# ---------------------------------------------------------------------------
def test_upload_duplicate_title_conflict_trim_lower(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    first = env.client.post(
        f"{API}/courses/{course.id}/materials",
        data={"title": "  软件工程导论  "},
        files={"upload": ("a.txt", make_txt_bytes(), "text/plain")},
        headers=env.auth(teacher),
    )
    assert first.status_code == 201

    second = env.client.post(
        f"{API}/courses/{course.id}/materials",
        data={"title": "软件工程导论"},
        files={"upload": ("b.txt", make_txt_bytes(), "text/plain")},
        headers=env.auth(teacher),
    )
    assert second.status_code == 409
    assert second.json()["code"] == "MATERIAL_TITLE_EXISTS"
    # 只保留了第一次上传的文件
    assert len(list(_course_dir(env, course.id).glob("*"))) == 1


def test_upload_concurrent_duplicate_title_unique_index_cleans_file(ctx, monkeypatch):
    """绕过先查后写的预检（模拟并发窗口），唯一索引兜底并清理已落盘文件。"""
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    db = env.Session()
    try:
        service = MaterialService(db)
        monkeypatch.setattr(service.repo, "title_exists", lambda *args, **kwargs: False)
        service.upload(teacher, course.id, "并发标题", None, "a.txt", io.BytesIO(b"one"))

        losing = MaterialService(db)
        monkeypatch.setattr(losing.repo, "title_exists", lambda *args, **kwargs: False)
        with pytest.raises(AppError) as exc_info:
            losing.upload(teacher, course.id, "并发标题", None, "b.txt", io.BytesIO(b"two"))
        assert exc_info.value.code == "MATERIAL_TITLE_EXISTS"
    finally:
        db.close()

    assert len(list(_course_dir(env, course.id).glob("*"))) == 1


# ---------------------------------------------------------------------------
# TC-06：不设大小上限，分块流式写入
# ---------------------------------------------------------------------------
def test_upload_large_file_streamed_without_size_cap(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    content = (b"machine learning line\n" * 100_000)  # ~2.2MB，不设应用层上限
    response = env.client.post(
        f"{API}/courses/{course.id}/materials",
        data={"title": "大文件流式落盘"},
        files={"upload": ("big.txt", content, "text/plain")},
        headers=env.auth(teacher),
    )
    assert response.status_code == 201
    body = response.json()
    assert body["size_bytes"] == len(content)
    stored = env.material_path(course.id, stored_filename_of(env.Session, body["id"]))
    assert stored.stat().st_size == len(content)


def test_upload_sanitizes_original_filename(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    response = env.client.post(
        f"{API}/courses/{course.id}/materials",
        data={"title": "路径穿越文件名"},
        files={"upload": ("../../evil name<script>.txt", make_txt_bytes(), "text/plain")},
        headers=env.auth(teacher),
    )
    assert response.status_code == 201
    body = response.json()
    assert "/" not in body["original_filename"]
    assert ".." not in body["original_filename"]
    # stored_filename 由系统生成，与用户文件名无关（TC-12）
    assert stored_filename_of(env.Session, body["id"]).endswith(".txt")


# ---------------------------------------------------------------------------
# TC-06：解析失败 → failed 且 error_message 脱敏、无索引残留
# ---------------------------------------------------------------------------
def test_corrupt_pdf_fails_with_sanitized_message(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    upload = env.client.post(
        f"{API}/courses/{course.id}/materials",
        data={"title": "损坏 PDF"},
        files={"upload": ("broken.pdf", make_corrupt_pdf_bytes(), "application/pdf")},
        headers=env.auth(teacher),
    )
    material_id = upload.json()["id"]
    assert run_worker(env.Session) == 1

    detail = env.client.get(f"{API}/materials/{material_id}", headers=env.auth(teacher))
    body = detail.json()
    assert body["status"] == "failed"
    assert "PDF_PARSE_FAILED" in body["error_message"]
    # 脱敏：不含堆栈与内部路径
    assert "Traceback" not in body["error_message"]
    assert str(env.data_dir) not in body["error_message"]
    assert segment_count(env.Session, material_id) == 0
    assert fts_row_count(env.engine, material_id) == 0


def test_scan_pdf_fails_no_text_layer(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    upload = env.client.post(
        f"{API}/courses/{course.id}/materials",
        data={"title": "扫描件 PDF"},
        files={"upload": ("scan.pdf", make_scan_pdf_bytes(), "application/pdf")},
        headers=env.auth(teacher),
    )
    material_id = upload.json()["id"]
    run_worker(env.Session)

    detail = env.client.get(f"{API}/materials/{material_id}", headers=env.auth(teacher))
    assert detail.json()["status"] == "failed"
    assert "NO_TEXT_LAYER" in detail.json()["error_message"]


# ---------------------------------------------------------------------------
# FR-12/FR-18：列表权限、下载与访问日志
# ---------------------------------------------------------------------------
def _upload(env, course, user, title: str, content: bytes, ext: str = "txt") -> int:
    response = env.client.post(
        f"{API}/courses/{course.id}/materials",
        data={"title": title},
        files={"upload": (f"{title}.{ext}", content, "application/octet-stream")},
        headers=env.auth(user),
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_list_student_sees_only_available_and_ignores_status_filter(ctx):
    env, course, teacher, student = ctx.env, ctx.course, ctx.teacher, ctx.student
    available_id = _upload(env, course, teacher, "已发布资料", make_txt_bytes())
    _upload(env, course, teacher, "处理中资料甲", make_txt_bytes())
    _upload(env, course, teacher, "处理中资料乙", make_txt_bytes())
    run_worker(env.Session, max_items=1)  # 只处理最早上传的一条，其余保持 processing

    student_list = env.client.get(
        f"{API}/courses/{course.id}/materials",
        params={"status": "processing"},  # 学生传入 status 也被忽略
        headers=env.auth(student),
    )
    assert student_list.status_code == 200
    body = student_list.json()
    assert body["total"] == 1
    assert [item["id"] for item in body["items"]] == [available_id]
    assert body["items"][0]["status"] == "available"

    teacher_list = env.client.get(
        f"{API}/courses/{course.id}/materials",
        params={"status": "processing"},
        headers=env.auth(teacher),
    )
    assert teacher_list.json()["total"] == 2


def test_list_teacher_filters_type_and_keyword(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    _upload(env, course, teacher, "检索导论", make_txt_bytes())
    _upload(env, course, teacher, "检索实践", make_md_bytes())
    _upload(env, course, teacher, "讲义甲", make_pdf_bytes(), ext="pdf")

    by_type = env.client.get(
        f"{API}/courses/{course.id}/materials",
        params={"type": "pdf"},
        headers=env.auth(teacher),
    )
    assert by_type.json()["total"] == 1

    by_keyword = env.client.get(
        f"{API}/courses/{course.id}/materials",
        params={"q": "检索"},
        headers=env.auth(teacher),
    )
    assert by_keyword.json()["total"] == 2

    # LIKE 通配符不引发 500，也不误匹配
    wildcard = env.client.get(
        f"{API}/courses/{course.id}/materials",
        params={"q": "100%"},
        headers=env.auth(teacher),
    )
    assert wildcard.status_code == 200
    assert wildcard.json()["total"] == 0


def test_list_non_member_forbidden(ctx):
    env, course, outsider = ctx.env, ctx.course, ctx.outsider
    response = env.client.get(
        f"{API}/courses/{course.id}/materials", headers=env.auth(outsider)
    )
    assert response.status_code == 403


def test_detail_permission_and_view_access_log(ctx):
    env, course, teacher, student, outsider = ctx.env, ctx.course, ctx.teacher, ctx.student, ctx.outsider
    material_id = _upload(env, course, teacher, "详情资料", make_txt_bytes())

    # 学生访问 processing 资料 → 403（不泄露内容）
    denied = env.client.get(f"{API}/materials/{material_id}", headers=env.auth(student))
    assert denied.status_code == 403
    assert denied.json()["code"] == "MATERIAL_NOT_AVAILABLE"
    assert access_log_count(env.Session, material_id=material_id) == 0

    # 教师访问成功 → 记 view 日志
    ok = env.client.get(f"{API}/materials/{material_id}", headers=env.auth(teacher))
    assert ok.status_code == 200
    assert access_log_count(env.Session, material_id=material_id) == 1

    # 非成员 → 403，不写日志
    forbidden = env.client.get(f"{API}/materials/{material_id}", headers=env.auth(outsider))
    assert forbidden.status_code == 403
    assert access_log_count(env.Session, material_id=material_id) == 1


def test_download_success_writes_log_and_missing_file_returns_404(ctx):
    env, course, teacher, student = ctx.env, ctx.course, ctx.teacher, ctx.student
    material_id = _upload(env, course, teacher, "下载样例", b"download me content")
    run_worker(env.Session)

    response = env.client.get(
        f"{API}/materials/{material_id}/download", headers=env.auth(student)
    )
    assert response.status_code == 200
    assert response.content == b"download me content"
    assert "attachment" in response.headers["content-disposition"]
    downloads = access_log_count(env.Session, material_id=material_id)
    assert downloads == 1

    # 文件被移除 → 404 且不新增成功日志（FR-18）
    stored_name = stored_filename_of(env.Session, material_id)
    env.material_path(course.id, stored_name).unlink()
    missing = env.client.get(
        f"{API}/materials/{material_id}/download", headers=env.auth(student)
    )
    assert missing.status_code == 404
    assert access_log_count(env.Session, material_id=material_id) == downloads


def test_download_non_member_forbidden_no_log(ctx):
    env, course, teacher, outsider = ctx.env, ctx.course, ctx.teacher, ctx.outsider
    material_id = _upload(env, course, teacher, "越权下载", make_txt_bytes())
    response = env.client.get(
        f"{API}/materials/{material_id}/download", headers=env.auth(outsider)
    )
    assert response.status_code == 403
    assert access_log_count(env.Session, material_id=material_id) == 0


def test_download_tampered_stored_filename_rejected(ctx):
    """TC-12：路径穿越文件名（直接改库模拟篡改）必须被路径校验拒绝。"""
    from tests.m2_utils import seed_material

    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    material = seed_material(
        env.Session,
        course_id=course.id,
        title="篡改文件名",
        stored_filename="../../evil.txt",
        status="available",
    )
    response = env.client.get(
        f"{API}/materials/{material.id}/download", headers=env.auth(teacher)
    )
    assert response.status_code == 500
    assert response.json()["code"] == "MATERIAL_PATH_INVALID"


# ---------------------------------------------------------------------------
# TC-08：下架/恢复/重试生命周期
# ---------------------------------------------------------------------------
def test_offline_idempotent_and_restore(ctx):
    env, course, teacher, student = ctx.env, ctx.course, ctx.teacher, ctx.student
    material_id = _upload(env, course, teacher, "生命周期样例", make_txt_bytes())
    run_worker(env.Session)

    # 学生不能下架
    denied = env.client.post(
        f"{API}/materials/{material_id}/offline", headers=env.auth(student)
    )
    assert denied.status_code == 403

    first = env.client.post(f"{API}/materials/{material_id}/offline", headers=env.auth(teacher))
    assert first.status_code == 200
    assert first.json()["status"] == "offlined"

    # 重复下架幂等：仍返回 offlined 记录
    again = env.client.post(f"{API}/materials/{material_id}/offline", headers=env.auth(teacher))
    assert again.status_code == 200
    assert again.json()["status"] == "offlined"

    # 下架不改片段/索引（保留用于恢复）
    assert segment_count(env.Session, material_id) > 0
    assert fts_row_count(env.engine, material_id) == segment_count(env.Session, material_id)

    restored = env.client.post(
        f"{API}/materials/{material_id}/restore", headers=env.auth(teacher)
    )
    assert restored.status_code == 200
    assert restored.json()["status"] == "available"


def test_restore_missing_index_requeues_processing(ctx):
    from sqlalchemy import text as sql_text

    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    material_id = _upload(env, course, teacher, "索引缺失恢复", make_txt_bytes())
    run_worker(env.Session)

    # 模拟索引行丢失（FTS 行缺失）
    with env.engine.begin() as conn:
        conn.execute(sql_text("DELETE FROM material_fts WHERE material_id = :mid"), {"mid": material_id})

    env.client.post(f"{API}/materials/{material_id}/offline", headers=env.auth(teacher))
    restored = env.client.post(
        f"{API}/materials/{material_id}/restore", headers=env.auth(teacher)
    )
    assert restored.json()["status"] == "processing"
    # 重建后重新可检索
    assert run_worker(env.Session) == 1
    detail = env.client.get(f"{API}/materials/{material_id}", headers=env.auth(teacher))
    assert detail.json()["status"] == "available"
    assert fts_row_count(env.engine, material_id) == segment_count(env.Session, material_id)


def test_restore_requires_offlined_and_existing_file(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    material_id = _upload(env, course, teacher, "恢复前置校验", make_txt_bytes())
    run_worker(env.Session)

    not_offlined = env.client.post(
        f"{API}/materials/{material_id}/restore", headers=env.auth(teacher)
    )
    assert not_offlined.status_code == 409
    assert not_offlined.json()["code"] == "MATERIAL_NOT_OFFLINED"

    stored_name = stored_filename_of(env.Session, material_id)
    env.material_path(course.id, stored_name).unlink()
    env.client.post(f"{API}/materials/{material_id}/offline", headers=env.auth(teacher))
    missing = env.client.post(
        f"{API}/materials/{material_id}/restore", headers=env.auth(teacher)
    )
    assert missing.status_code == 409
    assert missing.json()["code"] == "MATERIAL_FILE_MISSING"


def test_retry_only_failed_state(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    material_id = _upload(env, course, teacher, "重试状态机", make_corrupt_pdf_bytes(), ext="pdf")
    run_worker(env.Session)

    detail = env.client.get(f"{API}/materials/{material_id}", headers=env.auth(teacher))
    assert detail.json()["status"] == "failed"

    retried = env.client.post(f"{API}/materials/{material_id}/retry", headers=env.auth(teacher))
    assert retried.status_code == 202
    assert retried.json()["status"] == "processing"
    assert retried.json()["error_message"] is None
    assert retried.json()["parse_started_at"] is None

    # processing 状态再次重试 → 409（并发重复重试同样只允许一个成功）
    conflict = env.client.post(f"{API}/materials/{material_id}/retry", headers=env.auth(teacher))
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "MATERIAL_NOT_RETRYABLE"

    # failed → 重试 → 仍损坏 → 再次 failed（可反复重试）
    run_worker(env.Session)
    detail = env.client.get(f"{API}/materials/{material_id}", headers=env.auth(teacher))
    assert detail.json()["status"] == "failed"

    student_retry = env.client.post(
        f"{API}/materials/{material_id}/retry", headers=env.auth(ctx.student)
    )
    assert student_retry.status_code == 403
