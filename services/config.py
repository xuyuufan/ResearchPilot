import os
from pathlib import Path

from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field

from models.schemas import ApiHealthStatus, RunMode


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    llm_api_key: str | None = Field(default=None, repr=False)
    llm_provider: str = "deepseek"
    llm_base_url: str = "https://api.deepseek.com"
    llm_model: str = "deepseek-flash"
    openalex_api_key: str | None = Field(default=None, repr=False)
    openalex_email: str | None = None
    semantic_scholar_api_key: str | None = Field(default=None, repr=False)
    github_token: str | None = Field(default=None, repr=False)
    default_mode: RunMode = RunMode.CACHED_DEMO
    allow_uploaded_text_to_llm: bool = False


def load_config() -> AppConfig:
    env_file = dotenv_values(Path(__file__).resolve().parents[1] / ".env")

    def value(*names: str) -> str | None:
        for source in (os.environ, env_file):
            for name in names:
                raw = source.get(name)
                if isinstance(raw, str) and raw.strip():
                    return raw.strip()
        return None

    defaults = AppConfig()
    llm_key = value("LLM_API_KEY", "DEEPSEEK_API_KEY")
    mode = value("RP_DEFAULT_MODE")
    default_mode = RunMode.CACHED_DEMO
    if llm_key and mode != RunMode.CACHED_DEMO.value:
        default_mode = RunMode.LIVE
    return AppConfig(
        llm_api_key=llm_key,
        llm_provider=(value("LLM_PROVIDER") or defaults.llm_provider).lower(),
        llm_base_url=value("LLM_BASE_URL") or defaults.llm_base_url,
        llm_model=value("LLM_MODEL") or defaults.llm_model,
        openalex_api_key=value("OPENALEX_API_KEY"),
        openalex_email=value("OPENALEX_EMAIL"),
        semantic_scholar_api_key=value("SEMANTIC_SCHOLAR_API_KEY"),
        github_token=value("GITHUB_TOKEN"),
        default_mode=default_mode,
    )


def get_api_health(config: AppConfig) -> ApiHealthStatus:
    return ApiHealthStatus(
        llm_configured=bool(config.llm_api_key and config.llm_api_key.strip()),
        llm_provider=config.llm_provider,
        llm_model=config.llm_model,
        openalex_has_key=bool(config.openalex_api_key),
        semantic_scholar_has_key=bool(config.semantic_scholar_api_key),
        github_token_configured=bool(config.github_token),
    )
