#!/usr/bin/env python3
"""TC-15 / NFR-01：性能基准脚本（针对已部署运行的环境，输出 JSON 报告用于归档）。

用法：
    python tests/benchmark_tc15.py --base-url http://127.0.0.1:8080/api \
        --username demo_teacher --password "$DEMO_PASSWORD" \
        --scale users=200,courses=20,materials=300,chunks=20000,logs=50000 \
        --report ../evidence/S4/TC-15_benchmark_$(date +%Y%m%d).json

判定口径（看板由 M3 负责，其余指标需 M1/M2 接口可用）：
    检索 P95 ≤ 1 秒；资料列表/详情 P95 ≤ 0.5 秒；看板 P95 ≤ 2 秒；上传接口保存后 ≤ 2 秒返回；
    5 并发检索（可配合 20 个在线账号）P95 ≤ 1 秒。任一项不达标时退出码为 1，如实记录，不放宽指标。

【ADAPT】M1/M2 接口的路径与参数名以需求规格 API-02/06/10/15 为准，集中在 ENDPOINTS 中修改：
    登录、课程列表、课程检索、资料列表/详情/上传。看板 4 个接口由 M3 定义，无需调整。
测试数据必须是合成数据（可用 seed_demo --with-sample-logs 与 M2 的合成资料集）。
"""
import argparse
import json
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

import httpx

THRESHOLDS_MS = {"search": 1000, "material_list": 500, "material_detail": 500, "stats": 2000, "upload_save": 2000, "concurrent_search": 1000}
ENDPOINTS = {
    "login": "/auth/login",
    "courses": "/courses",
    "search": "/courses/{course_id}/search?q={query}",
    "material_list": "/courses/{course_id}/materials",
    "material_detail": "/materials/{material_id}",
    "material_upload": "/courses/{course_id}/materials",
    "stats": (
        "/courses/{course_id}/stats/materials",
        "/courses/{course_id}/stats/searches",
        "/courses/{course_id}/stats/activity",
        "/courses/{course_id}/stats/search-logs",
    ),
}
QUERIES = ["线性代数", "神经网络 课程大纲", "梯度下降 作业", "不存在的合成检索词", "讲义"]


def p95(samples: list[float]) -> float:
    ordered = sorted(samples)
    rank = max(1, -(-95 * len(ordered) // 100))
    return ordered[rank - 1]


def summarize(name: str, samples: list[float], errors: int) -> dict:
    limit = THRESHOLDS_MS[name]
    value_ms = round(p95(samples) * 1000, 1)
    return {
        "name": name,
        "samples": len(samples),
        "errors": errors,
        "p50_ms": round(statistics.median(samples) * 1000, 1),
        "p95_ms": value_ms,
        "limit_ms": limit,
        "pass": errors == 0 and value_ms <= limit,
    }


def measure(requests: list[Callable[[], httpx.Response]], rounds: int) -> tuple[list[float], int]:
    samples: list[float] = []
    errors = 0
    for request in requests:
        for _ in range(rounds):
            started = time.perf_counter()
            response = request()
            samples.append(time.perf_counter() - started)
            if response.status_code != 200:
                errors += 1
    return samples, errors


def run_concurrent(request: Callable[[], httpx.Response], total: int, concurrency: int) -> tuple[list[float], int]:
    samples: list[float] = []
    errors = 0
    lock = threading.Lock()

    def worker() -> None:
        nonlocal errors
        local: list[float] = []
        local_errors = 0
        for _ in range(total // concurrency):
            started = time.perf_counter()
            response = request()
            local.append(time.perf_counter() - started)
            if response.status_code != 200:
                local_errors += 1
        with lock:
            samples.extend(local)
            errors += local_errors

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        list(pool.map(lambda _index: worker(), range(concurrency)))
    return samples, errors


def parse_scale(raw: str | None) -> dict[str, int]:
    scale: dict[str, int] = {}
    for part in (raw or "").split(","):
        key, _, value = part.partition("=")
        scale[key.strip()] = int(value)
    return scale


def main() -> int:
    parser = argparse.ArgumentParser(description="TC-15 性能基准")
    parser.add_argument("--base-url", required=True, help="例如 http://127.0.0.1:8080/api")
    parser.add_argument("--username", help="登录账号（教师或助教）")
    parser.add_argument("--password", help="登录密码")
    parser.add_argument("--token", help="已有访问令牌时直接使用，跳过登录")
    parser.add_argument("--course-id", type=int, help="课程 ID；不填则取登录账号课程列表的第一门")
    parser.add_argument("--online-usernames", help="并发检索使用的多个账号，逗号分隔（密码同 --password），用于 20 在线场景")
    parser.add_argument("--concurrency", type=int, default=5)
    parser.add_argument("--concurrent-requests", type=int, default=100)
    parser.add_argument("--rounds", type=int, default=20, help="每个接口的采样次数")
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument("--upload-file", help="用于上传耗时测试的合成资料文件路径；不填则跳过该项")
    parser.add_argument("--scale", help="合成数据集规模，如 users=200,courses=20,materials=300,chunks=20000,logs=50000")
    parser.add_argument("--only-stats", action="store_true", help="只测看板 4 个接口（M1/M2 尚未就绪时使用）")
    parser.add_argument("--report", help="JSON 报告输出路径")
    args = parser.parse_args()

    base = args.base_url.rstrip("/")
    client = httpx.Client(base_url=base, timeout=30.0)

    def login(username: str, password: str) -> str:
        response = client.post(ENDPOINTS["login"], json={"username": username, "password": password})
        response.raise_for_status()
        body = response.json()
        return body.get("access_token") or body.get("token")

    token = args.token
    if not token:
        if not args.username or not args.password:
            parser.error("需要 --username 与 --password，或直接提供 --token")
        token = login(args.username, args.password)
    headers = {"Authorization": f"Bearer {token}"}

    course_id = args.course_id
    if course_id is None:
        if args.only_stats:
            parser.error("--only-stats 时需要 --course-id")
        response = client.get(ENDPOINTS["courses"], headers=headers)
        response.raise_for_status()
        body = response.json()
        courses = body.get("items", body) if isinstance(body, dict) else body
        course_id = int(courses[0]["id"])

    def get(path: str, **kwargs) -> Callable[[], httpx.Response]:
        return lambda: client.get(path, headers=headers, **kwargs)

    results: dict[str, dict] = {}
    stats_paths = [path.format(course_id=course_id) for path in ENDPOINTS["stats"]]

    # 预热（不计入统计）
    for path in stats_paths:
        for _ in range(args.warmup):
            client.get(path, headers=headers)
    samples, errors = measure([get(path) for path in stats_paths], args.rounds)
    results["stats"] = summarize("stats", samples, errors)

    if not args.only_stats:
        search = get(ENDPOINTS["search"].format(course_id=course_id, query=QUERIES[0]))
        for _ in range(args.warmup):
            search()
        samples, errors = measure([get(ENDPOINTS["search"].format(course_id=course_id, query=query)) for query in QUERIES], max(1, args.rounds // len(QUERIES)))
        results["search"] = summarize("search", samples, errors)

        material_list = get(ENDPOINTS["material_list"].format(course_id=course_id))
        response = material_list()
        items = response.json().get("items", []) if response.status_code == 200 else []
        samples, errors = measure([material_list], args.rounds)
        results["material_list"] = summarize("material_list", samples, errors)
        if items:
            material_detail = get(ENDPOINTS["material_detail"].format(material_id=items[0]["id"]))
            material_detail()
            samples, errors = measure([material_detail], args.rounds)
            results["material_detail"] = summarize("material_detail", samples, errors)

        if args.upload_file:
            upload_path = ENDPOINTS["material_upload"].format(course_id=course_id)
            name = Path(args.upload_file).name
            def upload() -> httpx.Response:
                with open(args.upload_file, "rb") as handle:  # 每次重新打开文件，避免并发读取同一个句柄
                    return client.post(upload_path, headers=headers, files={"file": (name, handle, "application/octet-stream")})

            samples, errors = measure([upload], min(args.rounds, 5))  # 上传会新增资料，采样次数限制为 5
            results["upload_save"] = summarize("upload_save", samples, errors)

        tokens = [headers]
        if args.online_usernames:
            tokens += [{"Authorization": f"Bearer {login(name.strip(), args.password)}"} for name in args.online_usernames.split(",") if name.strip()]
        counters = [0]

        def next_request() -> httpx.Response:
            index = counters[0]
            counters[0] += 1
            return client.get(ENDPOINTS["search"].format(course_id=course_id, query=QUERIES[index % len(QUERIES)]), headers=tokens[index % len(tokens)])

        samples, errors = run_concurrent(next_request, args.concurrent_requests, args.concurrency)
        results["concurrent_search"] = summarize("concurrent_search", samples, errors)

    report = {
        "test": "TC-15",
        "dataset": "synthetic",
        "scale": parse_scale(args.scale),
        "base_url": base,
        "course_id": course_id,
        "concurrency": {"online_accounts": 1 + len([n for n in args.online_usernames.split(",") if n.strip()]) if args.online_usernames else 1, "threads": args.concurrency, "requests": args.concurrent_requests},
        "results": results,
    }
    print(f"{'指标':<20}{'样本':>6}{'错误':>6}{'P50(ms)':>12}{'P95(ms)':>12}{'上限(ms)':>12}  结论")
    for item in results.values():
        print(f"{item['name']:<20}{item['samples']:>6}{item['errors']:>6}{item['p50_ms']:>12}{item['p95_ms']:>12}{item['limit_ms']:>12}  {'通过' if item['pass'] else '未达标'}")
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"报告已写入 {args.report}")
    failed = [item["name"] for item in results.values() if not item["pass"]]
    if failed:
        print(f"未达标项：{failed}。按指南 4.2 第 8 步记录实际值、瓶颈与处理，不得放宽指标。", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
