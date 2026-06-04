# ============================================================
# File Repository — single point for all JSON file I/O
# ============================================================
import json
import os
import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional
import logging

from ..config.settings import get_settings

logger = logging.getLogger(__name__)


class FileRepository:
    """Unified file-based data access layer.

    Handles all JSON persistence for the project:
    - Extraction results (lammps_final_all.json)
    - Triples (triples.json)
    - Graph data (graph.json)
    - Rules (rules.json)
    - Materials seed (materials_seed.json)
    - Jobs (jobs.json)
    """

    def __init__(self, base_dir: Optional[Path] = None):
        self._base = base_dir or get_settings().project_root

    # ── Generic JSON I/O ───────────────────────────────────

    def load_json(self, relative_path: str, default: Any = None) -> Any:
        """Load a JSON file relative to project root."""
        path = self._base / relative_path
        if not path.exists():
            logger.debug(f"File not found: {path}, returning default")
            return default
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError) as e:
            logger.error(f"Failed to load {path}: {e}")
            return default

    def save_json(self, relative_path: str, data: Any, indent: int = 2) -> Path:
        """Save data as JSON relative to project root."""
        path = self._base / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=indent)
        logger.info(f"Saved: {path}")
        return path

    def file_exists(self, relative_path: str) -> bool:
        return (self._base / relative_path).exists()

    # 业务专用 JSON I/O 方法，封装具体文件路径和数据结构，供上层调用
    # ── Domain-specific I/O ────────────────────────────────

    def load_extraction_results(self) -> Dict[str, Any]:
        return self.load_json("final_results/lammps_final_all.json", default={})

    def save_extraction_results(self, data: Dict[str, Any]) -> Path:
        return self.save_json("final_results/lammps_final_all.json", data)

    def load_triples(self) -> List[Dict[str, str]]:
        return self.load_json("triples.json", default=[])

    def save_triples(self, triples: List[Dict[str, str]]) -> Path:
        return self.save_json("triples.json", triples)

    def load_rules(self) -> List[Dict[str, Any]]:
        return self.load_json("rules.json", default=[])

    def save_rules(self, rules: List[Dict[str, Any]]) -> Path:
        return self.save_json("rules.json", rules)

    def load_materials_seed(self) -> List[Dict[str, Any]]:
        return self.load_json("materials_seed.json", default=[])

    def load_rules_seed(self) -> List[Dict[str, Any]]:
        return self.load_json("rules_seed.json", default=[])

    def load_jobs(self) -> Dict[str, Any]:
        return self.load_json("jobs.json", default={})

    def save_jobs(self, jobs: Dict[str, Any]) -> Path:
        return self.save_json("jobs.json", jobs)

    # ── Chunk cache helpers ────────────────────────────────
    # 把LLM生成的文本块缓存到磁盘，避免重复计算，提供基于文本内容的哈希键值对存储机制
    def get_chunk_cache_dir(self) -> Path:
        settings = get_settings()
        cache_dir = settings.cache_dir
        if not os.path.isabs(cache_dir):
            cache_dir = str(self._base / cache_dir)
        return Path(cache_dir)

    def compute_chunk_hash(self, text: str) -> str:
        return hashlib.md5(text.encode("utf-8")).hexdigest()

    def get_cached_chunk(self, chunk_hash: str) -> Optional[str]:
        cache_path = self.get_chunk_cache_dir() / f"{chunk_hash}.json"
        if cache_path.exists():
            data = self.load_json(str(cache_path.relative_to(self._base)))
            return data if isinstance(data, str) else json.dumps(data)
        return None

    def set_cached_chunk(self, chunk_hash: str, response: str) -> None:
        cache_path = self.get_chunk_cache_dir() / f"{chunk_hash}.json"
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(response, f, ensure_ascii=False)
