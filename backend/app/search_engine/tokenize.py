from __future__ import annotations

import re

import jieba

# 索引与查询共用同一分词配置（ADR-04）：jieba 搜索引擎模式 + lower + 去空白/纯标点
jieba.setLogLevel(60)  # 关闭 jieba 自身的 build 前缀日志


def tokenize(text: str) -> list[str]:
    """对文本分词：lower() -> jieba.lcut_for_search -> 去空白与纯标点 token。"""
    if not text:
        return []
    tokens: list[str] = []
    for raw in jieba.lcut_for_search(text.lower()):
        token = raw.strip()
        if not token:
            continue
        # 丢弃纯标点/符号 token（str.isalnum 对中英文/数字均返回 True）
        if not any(ch.isalnum() for ch in token):
            continue
        tokens.append(token)
    return tokens


def dedupe(tokens: list[str]) -> list[str]:
    """查询用：保序去重。"""
    seen: set[str] = set()
    result: list[str] = []
    for token in tokens:
        if token not in seen:
            seen.add(token)
            result.append(token)
    return result


def tokens_text(text: str) -> str:
    """片段索引文本：分词结果以空格拼接（FTS5 unicode61 按空格切 token）。"""
    return " ".join(tokenize(text))


def normalize_query(text: str) -> str:
    """查询字符串归一化：去首尾空白 + 合并连续空白（供检索日志/M3 分组使用）。"""
    return re.sub(r"\s+", " ", text.strip())
