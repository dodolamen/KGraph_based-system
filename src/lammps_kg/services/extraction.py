"""
Extraction Service — full entity/relation extraction pipeline.

Migrated from: Batch_entity_extraction.py
Handles: chunking, LLM extraction, Pydantic validation, post-processing, triple export.
"""
import json, re, hashlib, threading, time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed

from pydantic import BaseModel, Field
import tqdm

from ..common.constants import (
    MODULE_NAMES, ENTITY_CLASSES, NOISE_BLACKLIST, ALLOWED_RELATIONS
)
from ..common.logging import get_logger
from ..config.settings import get_settings
from ..services.llm_client import LLMClient
from ..data.file_repo import FileRepository

logger = get_logger("services.extraction")

# ── Pydantic schema for structured LLM output ──

class EntitySchema(BaseModel):
    entity_class: str = Field(description="One of: " + ", ".join(ENTITY_CLASSES))
    text: str
    description: str = ""
    aliases: List[str] = Field(default_factory=list)

class RelationSchema(BaseModel):
    relation_type: str = Field(description="One of: " + ", ".join(ALLOWED_RELATIONS))
    source_entity: str
    target_entity: str
    description: str = ""

class ExtractionOutput(BaseModel):
    entities: List[EntitySchema] = Field(default_factory=list)
    relations: List[RelationSchema] = Field(default_factory=list)


# ── Prompt templates ──

PROMPT_TEMPLATE = """You are a LAMMPS molecular dynamics expert. Extract entities and relations from the following documentation text.

Entity types: {entity_types}
Relation types: {relation_types}
Module context: {module_name}

For each entity found, provide:
- entity_class: one of the types above
- text: exact entity text from the document
- description: brief explanation

For each relation, provide:
- relation_type: one of the types above
- source_entity: first entity text
- target_entity: second entity text
- description: how they relate

TEXT:
{chunk_text}

Respond with valid JSON matching this schema:
{{"entities": [...], "relations": [...]}}"""


class ExtractionService:
    """Core entity and relation extraction service."""

    def __init__(
        self,
        llm_client: Optional[LLMClient] = None,
        file_repo: Optional[FileRepository] = None,
    ):
        self._llm = llm_client or LLMClient()
        self._file = file_repo or FileRepository()
        self._settings = get_settings()
        self._lock = threading.Lock()

    # ── Chunking ──

    def chunk_text(self, text: str, chunk_size: int = None, overlap: int = None) -> List[str]:
        """Smart sentence-aware chunking."""
        chunk_size = chunk_size or self._settings.chunk_size
        overlap = overlap or self._settings.overlap_size

        sentences = re.split(r"(?<=[.!?])\s+", text)
        chunks = []
        current = ""
        for sent in sentences:
            if len(current) + len(sent) > chunk_size and current:
                chunks.append(current.strip())
                # Overlap: keep last portion
                current = current[-overlap:] + sent if overlap else sent
            else:
                current += " " + sent if current else sent
        if current.strip():
            chunks.append(current.strip())
        return chunks

    # ── Single chunk extraction ──

    def extract_chunk(self, chunk_text: str, module_name: str) -> Optional[Dict]:
        """Extract entities and relations from a single text chunk."""
        # Check cache
        chunk_hash = self._file.compute_chunk_hash(chunk_text + module_name)
        cache_dir = self._file.get_chunk_cache_dir()
        cache_file = cache_dir / f"{chunk_hash}.json"

        if self._settings.cache_enabled and cache_file.exists():
            try:
                with open(cache_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass

        # Build prompt
        prompt = PROMPT_TEMPLATE.format(
            entity_types=", ".join(ENTITY_CLASSES),
            relation_types=", ".join(ALLOWED_RELATIONS),
            module_name=module_name,
            chunk_text=chunk_text[:self._settings.chunk_size],
        )

        try:
            response = self._llm.chat([{"role": "user", "content": prompt}])
            # Parse JSON from response
            json_match = re.search(r"\{.*\}", response, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                # Validate with Pydantic
                validated = ExtractionOutput(**data)
                result = {
                    "entities": [{"class": e.entity_class, "text": e.text, "description": e.description} for e in validated.entities],
                    "relations": [{
                        "class": "Relationship",
                        "text": f"{r.source_entity} {r.relation_type} {r.target_entity}",
                        "attributes": {
                            "relation_type": r.relation_type,
                            "source_entity": r.source_entity,
                            "target_entity": r.target_entity,
                            "description": r.description,
                        }
                    } for r in validated.relations],
                }

                # Cache result
                if self._settings.cache_enabled:
                    cache_dir.mkdir(parents=True, exist_ok=True)
                    with open(cache_file, "w", encoding="utf-8") as f:
                        json.dump(result, f, ensure_ascii=False)

                return result
        except Exception as e:
            logger.warning(f"Chunk extraction failed: {e}")

        return None

    # ── Module-level extraction ──

    def extract_module(self, module_name: str, text: str, max_workers: int = None) -> List[Dict]:
        """Extract all entities/relations from a module text."""
        max_workers = max_workers or self._settings.max_workers
        chunks = self.chunk_text(text)
        logger.info(f"  {module_name}: {len(chunks)} chunks, {max_workers} workers")

        all_items = []
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(self.extract_chunk, chunk, module_name): i for i, chunk in enumerate(chunks)}
            for future in tqdm.tqdm(as_completed(futures), total=len(futures), desc=module_name[:20]):
                result = future.result()
                if result:
                    all_items.extend(result.get("entities", []))
                    all_items.extend(result.get("relations", []))

        # Post-processing
        all_items = self.normalize_entities(all_items)
        return all_items

    # ── Full pipeline ──

    def extract_all(self, module_files: Dict[str, Path] = None) -> Dict[str, List[Dict]]:
        """Run full extraction pipeline on all modules.

        Args:
            module_files: {module_name: file_path}. If None, loads from filtered_files/.

        Returns:
            {module_name: [entity/relation dicts]}
        """
        if module_files is None:
            filtered_dir = Path(self._settings.project_root) / "filtered_files"
            module_files = {}
            for mod_name in MODULE_NAMES:
                path = filtered_dir / f"{mod_name}.txt"
                if path.exists():
                    module_files[mod_name] = path

        if not module_files:
            logger.warning("No module files found. Run preprocessing first.")
            return {}

        results = {}
        for mod_name, file_path in module_files.items():
            logger.info(f"Extracting: {mod_name}")
            try:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                    text = f.read()
                items = self.extract_module(mod_name, text)
                results[mod_name] = items
                logger.info(f"  -> {len(items)} items extracted")
            except Exception as e:
                logger.error(f"Module {mod_name} failed: {e}")
                results[mod_name] = []

        # Save results
        self._file.save_extraction_results(results)

        # Export triples
        self.export_triples(results)

        return results

    # ── Triple export ──

    def export_triples(self, results: Dict[str, List[Dict]] = None) -> List[Dict[str, str]]:
        """Export relations as (subject, predicate, object) triples."""
        if results is None:
            results = self._file.load_extraction_results()

        triples = []
        seen = set()

        # From extracted relations
        for module_name, items in results.items():
            for item in items:
                if item.get("class") != "Relationship":
                    continue
                attrs = item.get("attributes", {}) or {}
                s = (attrs.get("source_entity") or "").strip()
                p = (attrs.get("relation_type") or "").strip()
                o = (attrs.get("target_entity") or "").strip()
                if s and p and o:
                    key = f"{s.lower()}::{p.lower()}::{o.lower()}"
                    if key not in seen:
                        seen.add(key)
                        triples.append({"subject": s, "predicate": p, "object": o})

        # Merge with seed triples from materials_seed.json
        seed_data = self._file.load_materials_seed()
        for entry in seed_data:
            name = entry.get("name", "")
            for pot in entry.get("potentials", []):
                pot_name = pot.get("name", "")
                if name and pot_name:
                    key = f"{name.lower()}::requires::{pot_name.lower()}"
                    if key not in seen:
                        seen.add(key)
                        triples.append({"subject": name, "predicate": "requires", "object": pot_name})

        self._file.save_triples(triples)
        logger.info(f"Exported {len(triples)} triples")
        return triples

    # ── Post-processing ──

    def normalize_entity_text(self, text: str) -> str:
        text = re.sub(r"\s+", " ", str(text).strip())
        return text.strip(".,;:!?\"'`")

    def is_noise(self, text: str) -> bool:
        t = text.strip().lower()
        if len(t) < 2:
            return True
        if t in [n.lower() for n in NOISE_BLACKLIST]:
            return True
        if re.match(r"^[\d.,;:!?\-+*/=<>\[\](){}|\\@#$%^&\s]+$", t):
            return True
        return False

    def normalize_entities(self, entities: List[Dict]) -> List[Dict]:
        seen = set()
        result = []
        for e in entities:
            if e.get("class") == "Relationship":
                result.append(e)
                continue
            text = self.normalize_entity_text(e.get("text", ""))
            if self.is_noise(text):
                continue
            key = (e.get("class", ""), text.lower())
            if key in seen:
                continue
            seen.add(key)
            e["text"] = text
            result.append(e)
        return result

    def merge_module_results(self, all_results: Dict[str, List[Dict]]) -> Dict[str, List[Dict]]:
        merged: Dict[str, Dict[str, Dict]] = {m: {} for m in MODULE_NAMES}
        rel_seen = set()
        for module_name, items in all_results.items():
            if module_name not in merged:
                merged[module_name] = {}
            for item in items:
                cls = item.get("class", "")
                if cls == "Relationship":
                    attrs = item.get("attributes", {}) or {}
                    key = (
                        (attrs.get("source_entity") or "").lower(),
                        (attrs.get("relation_type") or "").lower(),
                        (attrs.get("target_entity") or "").lower(),
                    )
                    if key not in rel_seen:
                        rel_seen.add(key)
                        merged[module_name][f"rel_{hash(key)}"] = item
                else:
                    text = self.normalize_entity_text(item.get("text", ""))
                    if not text:
                        continue
                    sig = f"{cls}::{text.lower()}"
                    if sig not in merged[module_name]:
                        merged[module_name][sig] = item
        return {m: list(entries.values()) for m, entries in merged.items()}
