# ============================================================
# Common type definitions — shared across all layers
# ============================================================
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Entity:
    """Domain entity model."""
    entity_class: str
    text: str
    belongs_to_module: str
    description: str = ""
    aliases: List[str] = field(default_factory=list)
    attributes: Dict[str, Any] = field(default_factory=dict)

    @property
    def text_lower(self) -> str:
        return self.text.strip().lower()


@dataclass
class Relation:
    """Domain relation model."""
    relation_type: str
    source_entity: str
    target_entity: str
    belongs_to_module: str
    description: str = ""
    attributes: Dict[str, Any] = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.source_entity.lower()}::{self.relation_type}::{self.target_entity.lower()}"


@dataclass
class Step:
    """面向展示/脚本生成的步骤."""
    module: str
    title: str
    commands: List[str] = field(default_factory=list)
    parameters: Dict[str, str] = field(default_factory=dict)
    rationale: str = ""


@dataclass
class Recommendation:
    """推理推荐结果."""
    material: str
    simulation_objective: str
    ensemble: str
    steps: List[Step]
    script_template: str


@dataclass
class ExtractionResult:
    """单次提取结果."""
    module_name: str
    chunk_id: str
    entities: List[Entity] = field(default_factory=list)
    relations: List[Relation] = field(default_factory=list)
    raw_response: str = ""
