from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    app_name: str = "870 生物化学刷题平台 API"
    llm_mode: Literal["mock", "llm"] = "mock"
    llm_api_key: SecretStr | None = None
    llm_base_url: AnyHttpUrl | None = None
    llm_model: str | None = None
    llm_timeout_seconds: float = Field(default=90, gt=0, le=300)
    embedding_api_key: SecretStr | None = None
    embedding_base_url: str | None = None
    embedding_model: str | None = None
    chroma_persist_dir: Path = BACKEND_DIR / "chroma_db"
    reference_persist_dir: Path = BACKEND_DIR / "chroma_references"

    @model_validator(mode="after")
    def validate_llm_settings(self) -> "Settings":
        if self.llm_mode == "mock":
            return self

        url = self.llm_base_url
        if url is None or not (self.llm_model or "").strip():
            raise ValueError("LLM_MODE=llm 时须配置 LLM_BASE_URL 和 LLM_MODEL。")
        if url.username or url.password or url.query or url.fragment:
            raise ValueError("LLM_BASE_URL 应为 API 基础地址，支持将密钥填入 LLM_API_KEY。")
        if url.scheme == "http" and url.host not in {"localhost", "127.0.0.1", "[::1]"}:
            raise ValueError("非本机的 LLM_BASE_URL 须使用 HTTPS。")
        return self

    @property
    def chroma_path(self) -> Path:
        return (BACKEND_DIR / self.chroma_persist_dir).resolve()

    @property
    def reference_path(self) -> Path:
        return (BACKEND_DIR / self.reference_persist_dir).resolve()
