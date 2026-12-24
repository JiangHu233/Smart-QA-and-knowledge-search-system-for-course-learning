"""M2 本地演示数据 seed（开发辅助脚本，不属于 app 包，也不修改 M3 的 seed_demo）。

作用：绕过尚未实现的 M1 登录/建课接口，直接在本地库造：
- 用户 teacher1（教师）/ student1（学生）+ 课程 + 成员关系
- 5 份合成样例资料（txt/md/pdf/docx），经真实上传/解析/索引链路入库
最后打印两个角色的现成 JWT（与 backend/.env 的 JWT_SECRET 一致），
粘贴到浏览器 sessionStorage 即可以该身份使用前端页面。

幂等：重复执行不会重复建用户/课程/同名资料。全部为合成数据。
用法：在 backend/ 目录下执行  python scripts/dev_seed_m2.py
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.common.database import SessionLocal  # noqa: E402
from app.common.security import create_access_token  # noqa: E402
from app.models.entities import (  # noqa: E402
    Course,
    CourseMember,
    Material,
    User,
)
from app.services.material import MaterialService  # noqa: E402
from app.services.parsing import ParsingService  # noqa: E402

COURSE_CODE = "SE101"


def _get_or_create_user(db, username: str, role: str) -> User:
    user = db.execute(select(User).where(User.username == username)).scalar_one_or_none()
    if user is None:
        user = User(
            username=username,
            email=f"{username}@demo.local",
            password_hash="demo-not-loginable",  # 登录接口属 M1；演示用 token 直接注入
            role=role,
            status="active",
        )
        db.add(user)
        db.commit()
        print(f"  已创建用户 {username}（{role}）")
    return user


def _get_or_create_course(db, teacher: User) -> Course:
    course = db.execute(
        select(Course).where(Course.owner_id == teacher.id, Course.code == COURSE_CODE)
    ).scalar_one_or_none()
    if course is None:
        course = Course(
            name="软件工程导论（演示课程）",
            code=COURSE_CODE,
            description="模块二演示用合成课程，资料与日志均为合成数据",
            owner_id=teacher.id,
        )
        db.add(course)
        db.commit()
        print(f"  已创建课程 id={course.id} {course.name}")
    for user, role in ((teacher, "instructor"),):
        member = db.execute(
            select(CourseMember).where(
                CourseMember.course_id == course.id, CourseMember.user_id == user.id
            )
        ).scalar_one_or_none()
        if member is None:
            db.add(
                CourseMember(
                    course_id=course.id, user_id=user.id, course_role=role, status="active"
                )
            )
            db.commit()
    return course


def _make_docx() -> bytes:
    import docx as docx_lib

    document = docx_lib.Document()
    document.add_paragraph("课程目标：掌握需求分析、设计与测试的基本方法")
    document.add_paragraph("每周两次授课，含实验课与课程项目答辩")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "考核项"
    table.cell(0, 1).text = "占比"
    table.cell(1, 0).text = "课程项目与答辩"
    table.cell(1, 1).text = "60%"
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _make_pdf() -> bytes:
    import fitz

    doc = fitz.open()
    try:
        page = doc.new_page()
        y = 72.0
        for line in (
            "Software Engineering Lecture Notes",
            "Full-text search uses an inverted index over course materials.",
            "Retrieval ranking combines term frequency with field boosts.",
        ):
            try:
                page.insert_text((72, y), line, fontname="china-s", fontsize=12)
            except Exception:  # noqa: BLE001 - 无 CJK 字库时回退拉丁字体
                page.insert_text(
                    (72, y), line.encode("ascii", "ignore").decode(), fontname="helv", fontsize=12
                )
            y += 18
        return doc.tobytes()
    finally:
        doc.close()


SAMPLES: list[tuple[str, str, bytes]] = [
    (
        "机器学习入门",
        "机器学习是人工智能的核心分支。监督学习需要标注数据，通过梯度下降优化损失函数。"
        "神经网络由多层神经元组成，深度学习在图像与文本任务中表现突出。",
        "txt",
    ),
    (
        "机器学习实战笔记",
        "# 实战流程\n\n- 数据预处理与特征工程\n- 模型选择与交叉验证\n- 检索系统中的排序学习\n\n"
        "关键词：机器学习、检索、排序",
        "md",
    ),
    ("软件工程讲义（全文检索）", "", "pdf"),  # 内容由 _make_pdf 生成
    ("课程大纲与考核方式", "", "docx"),  # 内容由 _make_docx 生成
    (
        "数据结构概述",
        "数据结构是计算机存储与组织数据的方式。常见结构包括数组、链表、栈、队列、树与图。"
        "二叉搜索树支持对数时间的查找，哈希表提供近似常数的检索性能。",
        "txt",
    )
]


def _sample_bytes(name: str) -> bytes:
    if name == "软件工程讲义（全文检索）":
        return _make_pdf()
    if name == "课程大纲与考核方式":
        return _make_docx()
    content = next(content for title, content, _ in SAMPLES if title == name)
    return content.encode("utf-8") if isinstance(content, str) else content


def main() -> None:
    db = SessionLocal()
    try:
        print("[seed] 准备演示用户与课程（合成数据）…")
        teacher = _get_or_create_user(db, "teacher1", "teacher")
        student = _get_or_create_user(db, "student1", "student")
        course = _get_or_create_course(db, teacher)
        student_member = db.execute(
            select(CourseMember).where(
                CourseMember.course_id == course.id, CourseMember.user_id == student.id
            )
        ).scalar_one_or_none()
        if student_member is None:
            db.add(
                CourseMember(
                    course_id=course.id, user_id=student.id, course_role="student", status="active"
                )
            )
            db.commit()
    finally:
        db.close()

    print("[seed] 经真实上传/解析/索引链路写入样例资料…")
    db = SessionLocal()
    processed = 0
    try:
        service = MaterialService(db)
        for title, _, ext in SAMPLES:
            exists = db.execute(
                select(Material.id).where(
                    Material.course_id == course.id, Material.title == title
                )
            ).scalar_one_or_none()
            if exists is not None:
                print(f"  跳过（已存在）：{title}")
                continue
            material = service.upload(
                teacher,
                course.id,
                title,
                "模块二演示合成样例",
                f"{title}.{ext}",
                io.BytesIO(_sample_bytes(title)),
            )
            print(f"  已上传 id={material.id} {title}.{ext}")
    finally:
        db.close()

    print("[seed] 驱动解析 Worker 清空待处理队列…")
    while True:
        db = SessionLocal()
        try:
            if not ParsingService(db).process_next_pending():
                break
        finally:
            db.close()
        processed += 1
    print(f"  本轮解析 {processed} 条；当前全部 available 可检索")

    teacher_token, _ = create_access_token(teacher.id, teacher.role)
    student_token, _ = create_access_token(student.id, student.role)

    base = "http://localhost:5173"
    print()
    print("=" * 66)
    print("演示数据就绪（全部为合成数据）。启动前端后按下面步骤注入登录态：")
    print("1. 打开 http://localhost:5173 并按 F12，在 Console 粘贴：")
    print(f'   sessionStorage.setItem("course_qa_access_token","{teacher_token}")')
    print("   （教师身份；学生身份把 teacher1 对应 token 换成下面这行）")
    print(f'   sessionStorage.setItem("course_qa_access_token","{student_token}")')
    print("2. 刷新页面，直接访问：")
    print(f"   资料列表  {base}/courses/{course.id}/materials")
    print(f"   上传资料  {base}/courses/{course.id}/materials/upload")
    print(f"   课程检索  {base}/courses/{course.id}/search   试试搜：机器学习 / 检索 / 数据结构")
    print(f"   检索历史  {base}/me/search-history")
    print("=" * 66)


if __name__ == "__main__":
    main()
