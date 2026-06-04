# ============================================================
# Unified Configuration Management
# ============================================================
# Loads from: .env > config.toml > hard-coded defaults
# All modules import settings from this single source of truth.

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

try:
    import tomllib
except ImportError:
    try:
        import tomli as tomllib
    except ImportError:
        tomllib = None

from dotenv import load_dotenv

# Determine project root (where config.toml lives)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent

# Load .env first so os.getenv works
load_dotenv(PROJECT_ROOT / ".env")


# ── Default values ──────────────────────────────────────────
_DEFAULTS = {
    "llm": {
        "provider": "deepseek",
        "model": "deepseek-chat",
        "base_url": "https://api.deepseek.com",
        "api_key_env": "sk-5e7d8637156747d8bd5f66f70c0ce8e2",
        "max_tokens": 4000,
        "temperature": 0.0,
        "max_retries": 3,
        "retry_delay": 2.0,
    },
    "chunking": {
        "chunk_size": 8000,
        "overlap_size": 1000,
        "strategy": "smart",
    },
    "parallel": {
        "max_workers": 8,
    },
    "cache": {
        "enabled": True,
        "backend": "file",
        "cache_dir": "./chunk_cache_v2",
        "expire_seconds": 0,
    },
    "neo4j": {
        "uri": "bolt://localhost:7687",
        "user": "neo4j",
        "password": "xks520.00",
    },
    "output": {
        "output_dir": "./final_results_v2",
        "format": "json",
        "merge_results": True,
    },
    "logging": {
        "level": "INFO",
        "format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        "file": "",
    },
}


@dataclass
class Settings:
    """Application settings singleton."""
    # LLM
    llm_provider: str = "deepseek"
    llm_model: str = "deepseek-chat"
    llm_base_url: str = "https://api.deepseek.com"
    llm_api_key: str = "sk-5e7d8637156747d8bd5f66f70c0ce8e2"
    llm_max_tokens: int = 4000
    llm_temperature: float = 0.0
    llm_max_retries: int = 3

    # Chunking
    chunk_size: int = 8000
    overlap_size: int = 1000
    chunk_strategy: str = "smart"

    # Parallel
    max_workers: int = 8

    # Cache
    cache_enabled: bool = True
    cache_dir: str = "./chunk_cache_v2"

    # Neo4j
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "xks520.00"

    # Output
    output_dir: str = "./final_results_v2"

    # Logging
    log_level: str = "INFO"
    log_format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    log_file: str = ""

    # Paths (resolved at init)
    project_root: Path = field(default_factory=lambda: PROJECT_ROOT)
    final_results_path: Path = field(default_factory=lambda: PROJECT_ROOT / "final_results")
    triples_path: Path = field(default_factory=lambda: PROJECT_ROOT / "triples.json")


# ── Singleton instance ──────────────────────────────────────
_settings: Optional[Settings] = None


def _load_toml() -> dict:
    """Load config.toml if available."""
    toml_path = PROJECT_ROOT / "config.toml"
    if not toml_path.exists() or tomllib is None:
        return {}
    with open(toml_path, "rb") as f:
        return tomllib.load(f)


def get_settings() -> Settings:
    """Get (or create) the global settings instance."""
    global _settings
    if _settings is not None:
        return _settings

    toml_data = _load_toml()

    # ── LLM section ──
    llm_cfg = toml_data.get("llm", {})
    api_key_env = llm_cfg.get("api_key_env", _DEFAULTS["llm"]["api_key_env"])
    api_key = os.getenv(api_key_env, os.getenv("OPENAI_API_KEY", ""))

    # ── Neo4j section ──
    neo4j_cfg = toml_data.get("neo4j", {})

    # ── Chunking section ──
    chunk_cfg = toml_data.get("chunking", {})

    # ── Output section ──
    out_cfg = toml_data.get("output", {})

    # ── Cache section ──
    cache_cfg = toml_data.get("cache", {})

    # ── Parallel section ──
    par_cfg = toml_data.get("parallel", {})

    # ── Logging section ──
    log_cfg = toml_data.get("logging", {})

    _settings = Settings(
        llm_provider=llm_cfg.get("provider", _DEFAULTS["llm"]["provider"]),
        llm_model=llm_cfg.get("model", _DEFAULTS["llm"]["model"]),
        llm_base_url=llm_cfg.get("base_url", _DEFAULTS["llm"]["base_url"]),
        llm_api_key=api_key,
        llm_max_tokens=llm_cfg.get("max_tokens", _DEFAULTS["llm"]["max_tokens"]),
        llm_temperature=llm_cfg.get("temperature", _DEFAULTS["llm"]["temperature"]),
        llm_max_retries=llm_cfg.get("max_retries", _DEFAULTS["llm"]["max_retries"]),
        chunk_size=chunk_cfg.get("chunk_size", _DEFAULTS["chunking"]["chunk_size"]),
        overlap_size=chunk_cfg.get("overlap_size", _DEFAULTS["chunking"]["overlap_size"]),
        chunk_strategy=chunk_cfg.get("strategy", _DEFAULTS["chunking"]["strategy"]),
        max_workers=par_cfg.get("max_workers", _DEFAULTS["parallel"]["max_workers"]),
        cache_enabled=cache_cfg.get("enabled", _DEFAULTS["cache"]["enabled"]),
        cache_dir=cache_cfg.get("cache_dir", _DEFAULTS["cache"]["cache_dir"]),
        neo4j_uri=neo4j_cfg.get("uri", os.getenv("NEO4J_URI", _DEFAULTS["neo4j"]["uri"])),
        neo4j_user=neo4j_cfg.get("user", os.getenv("NEO4J_USER", _DEFAULTS["neo4j"]["user"])),
        neo4j_password=neo4j_cfg.get("password", os.getenv("NEO4J_PASSWORD", _DEFAULTS["neo4j"]["password"])),
        output_dir=out_cfg.get("output_dir", _DEFAULTS["output"]["output_dir"]),
        log_level=log_cfg.get("level", _DEFAULTS["logging"]["level"]),
        log_format=log_cfg.get("format", _DEFAULTS["logging"]["format"]),
        log_file=log_cfg.get("file", _DEFAULTS["logging"]["file"]),
    )
    return _settings


def reset_settings() -> None:
    """Reset cached settings (useful for testing)."""
    global _settings
    _settings = None
