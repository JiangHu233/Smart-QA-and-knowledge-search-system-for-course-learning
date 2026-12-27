from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """集中配置（环境变量优先，见 .env.example 与架构基线 2.3）。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "course-qa-system"
    app_env: str = "development"
    api_prefix: str = "/api/v1"

    data_dir: Path = Path("./data")
    database_url: str = ""

    jwt_secret: str = ""
    access_token_expire_minutes: int = Field(default=1440, ge=1)

    max_query_length: int = Field(default=200, ge=1)
    worker_enabled: bool = True
    worker_poll_interval_seconds: float = Field(default=2.0, gt=0)
    parse_timeout_seconds: int = Field(default=60, ge=1)

    default_stats_days: int = Field(default=30, ge=1)
    max_stats_days: int = Field(default=90, ge=1)
    app_timezone: str = "Asia/Shanghai"

    search_page_size_default: int = Field(default=20, ge=1)
    search_page_size_max: int = Field(default=100, ge=1)

    # 智能问答（重开 ADR-09）：OpenAI 兼容 /chat/completions，默认关闭
    llm_enabled: bool = False
    llm_api_base: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: int = Field(default=30, ge=1)
    llm_max_context_chunks: int = Field(default=6, ge=1)
    llm_max_context_chars: int = Field(default=4000, ge=1)
    llm_temperature: float = 0.2
    # 多轮问答：发送给 LLM 的最近历史消息条数（0 表示单轮）
    llm_max_history_messages: int = Field(default=6, ge=0)

    # 问答语义召回（ADR-11）：本地 fastembed + bge-small-zh；默认关闭，模型需首次下载
    qa_semantic_enabled: bool = False
    qa_semantic_min_score: float = Field(default=0.30, ge=0.0, le=1.0)
    qa_semantic_top_k: int = Field(default=12, ge=1)
    embedding_model_name: str = "BAAI/bge-small-zh-v1.5"
    embedding_cache_dir: str = ""  # 留空时用 <DATA_DIR>/embedding_cache

    cors_origins: str = "http://localhost:5173"

    @property
    def sqlalchemy_url(self) -> str:
        if self.database_url.strip():
            return self.database_url.strip()
        db_path = (self.data_dir / "app.db").resolve().as_posix()
        return f"sqlite:///{db_path}"

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def materials_dir(self) -> Path:
        return self.data_dir / "materials"

    @property
    def embedder_cache_dir(self) -> Path:
        if self.embedding_cache_dir.strip():
            return Path(self.embedding_cache_dir.strip())
        return self.data_dir / "embedding_cache"

    @property
    def llm_is_configured(self) -> bool:
        """智能问答启用且关键配置齐全；否则请求时返回明确错误（不静默降级）。"""
        return bool(
            self.llm_enabled
            and self.llm_api_base.strip()
            and self.llm_api_key.strip()
            and self.llm_model.strip()
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


def validate_runtime_settings(settings: Settings) -> None:
    """启动前校验。JWT_SECRET 缺失时拒绝启动，避免使用默认密钥。"""
    if not settings.jwt_secret.strip():
        raise RuntimeError(
            "JWT_SECRET 未配置：请在环境变量或 .env 中注入随机密钥后再启动。"
        )
    if settings.default_stats_days > settings.max_stats_days:
        raise RuntimeError("DEFAULT_STATS_DAYS 不能大于 MAX_STATS_DAYS。")
    if settings.search_page_size_default > settings.search_page_size_max:
        raise RuntimeError("SEARCH_PAGE_SIZE_DEFAULT 不能大于 SEARCH_PAGE_SIZE_MAX。")
