"""
Document Preprocessing Service.

Migrated from: file_split.py + Paragraph_Selection.py
Handles: module-based splitting, noise cleaning, paragraph filtering.
"""
import os, re
from pathlib import Path
from typing import Dict, List, Tuple
from contextlib import ExitStack

import tqdm

from ..common.constants import MODULE_NAMES, MODULE_KEYWORDS
from ..common.logging import get_logger
from ..config.settings import get_settings

logger = get_logger("services.preprocessing")
# 要删掉的垃圾内容（引用、LaTeX 公式、代码块、图表）
REDUNDANT_PATTERNS = [
    (r"\([A-Z][a-z]+(?:\s+et\s+al\.,?)?\s+\d{4}[a-z]?\)", ""),
    (r"\$\$.*?\$\$", ""),
    (r"\$[^$]+\$", ""),
    (r"```.*?```", ""),
    (r"^\s*//.*?$", ""),
    (r"^\s*#.*?$", ""),
    (r"\b(?:Figure|Fig\.|Table)\s+\d+", ""),
    (r"\s{2,}", " "),
]

# ── Module exclude keywords (prevent cross-module pollution) ──
MODULE_EXCLUDE = {
    "初始化与建模": ["pair_style", "fix nvt", "fix npt", "dump", "compute"],
    "力场设置": ["create_atoms", "read_data", "fix nvt", "dump"],
    "模拟过程控制": ["pair_style", "bond_style", "read_data", "dump image"],
    "分析与输出": ["create_atoms", "pair_style", "fix nvt", "fix npt"],
}


class PreprocessingService:
    """LAMMPS documentation preprocessing pipeline."""

    def __init__(self, input_dir: str = "./split_files", output_dir: str = "./filtered_files"):
        settings = get_settings()
        self._input_dir = Path(settings.project_root) / input_dir
        self._output_dir = Path(settings.project_root) / output_dir
        self._output_dir.mkdir(parents=True, exist_ok=True)

    # ── Module splitting ──
    # 按模块关键词打分，排除交叉污染，分配段落到模块
    def split_by_modules(self, text: str) -> Dict[str, List[str]]:
        """Split LAMMPS manual text into 4 modules by keyword matching."""
        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        modules: Dict[str, List[str]] = {m: [] for m in MODULE_NAMES}

        for para in paragraphs:
            para_lower = para.lower()
            scored = []
            for mod_name in MODULE_NAMES:
                keywords = MODULE_KEYWORDS.get(mod_name, [])
                excludes = MODULE_EXCLUDE.get(mod_name, [])
                score = sum(1 for kw in keywords if kw.lower() in para_lower)
                penalty = sum(2 for ex in excludes if ex.lower() in para_lower)
                net = score - penalty
                if net > 0:
                    scored.append((mod_name, net))
            if scored:
                scored.sort(key=lambda x: x[1], reverse=True)
                modules[scored[0][0]].append(para)

        return modules

    # ── Paragraph cleaning ──
    # 段落清洗
    def clean_paragraph(self, text: str) -> str:
        """Remove noise: citations, LaTeX, code blocks, figure refs."""
        for pattern, replacement in REDUNDANT_PATTERNS:
            text = re.sub(pattern, replacement, text, flags=re.MULTILINE | re.DOTALL)
        text = text.strip()
        # Drop very short paragraphs
        if len(text) < 15:
            return ""
        return text
    # 模块清洗：对模块内所有段落进行清洗，并去除空段落
    def clean_module(self, paragraphs: List[str]) -> List[str]:
        """Clean all paragraphs in a module, removing empties."""
        return [p for p in (self.clean_paragraph(p) for p in paragraphs) if p]

    # ── Full pipeline ──
    # 完整处理流水线：模块分割 + 清洗 + 输出
    def process(self, source_path: str) -> Dict[str, Path]:
        """Run full preprocessing pipeline on a source file.

        Returns: {module_name: output_file_path}
        """
        src = Path(source_path)
        if not src.exists():
            raise FileNotFoundError(f"Source not found: {source_path}")

        with open(src, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()

        logger.info(f"Splitting {src.name} into modules...")
        modules = self.split_by_modules(text)

        outputs = {}
        for mod_name in MODULE_NAMES:
            cleaned = self.clean_module(modules[mod_name])
            if cleaned:
                out_path = self._output_dir / f"{mod_name}.txt"
                with open(out_path, "w", encoding="utf-8") as f:
                    f.write("\n\n".join(cleaned))
                outputs[mod_name] = out_path
                logger.info(f"  {mod_name}: {len(cleaned)} paragraphs -> {out_path}")

        return outputs
    # 获取已处理文件列表
    def get_module_files(self) -> Dict[str, Path]:
        """Get existing filtered module files."""
        result = {}
        for mod_name in MODULE_NAMES:
            path = self._output_dir / f"{mod_name}.txt"
            if path.exists():
                result[mod_name] = path
        return result
