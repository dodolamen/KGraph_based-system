"""
Data Augmentation Service.

Migrated from: augment_materials.py + augment_potentials.py + augment_rules.py
Handles: material seed injection, potential mapping, rule template generation.
"""
import json, os, time
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from ..common.constants import MODULE_NAMES, ENTITY_CLASSES, ALLOWED_RELATIONS
from ..common.logging import get_logger
from ..config.settings import get_settings
from ..data.file_repo import FileRepository

logger = get_logger("services.augmentation")

# ── Built-in material-potential fallback map ──
MATERIAL_POTENTIAL_MAP = {
    "Al": {
        "potentials": [
            {"name": "EAM", "source": "Zope_TD_2003_Al__MO_664470114311_000", "description": "EAM potential for Al"},
            {"name": "MEAM", "source": "Lee_BJ_2007_Al__MO_408662856829_000", "description": "MEAM potential for Al"}
        ],
        "default_units": "metal", "default_atom_style": "atomic", "lattice_constant": 4.05, "crystal_structure": "fcc"
    },
    "Cu": {
        "potentials": [{"name": "EAM", "source": "Mishin_Y_2001_Cu__MO_346334655118_000", "description": "EAM potential for Cu"}],
        "default_units": "metal", "default_atom_style": "atomic", "lattice_constant": 3.61, "crystal_structure": "fcc"
    },
    "Si": {
        "potentials": [
            {"name": "Stillinger-Weber", "source": "Stillinger_Weber_1985_Si__MO_405512056662_000", "description": "SW potential for Si"},
            {"name": "Tersoff", "source": "Tersoff_1988_Si__MO_245095684881_000", "description": "Tersoff potential for Si"}
        ],
        "default_units": "metal", "default_atom_style": "atomic", "lattice_constant": 5.43, "crystal_structure": "diamond"
    },
    "Fe": {
        "potentials": [{"name": "EAM", "source": "Mendelev_MI_2003_Fe__MO_546673549085_000", "description": "EAM potential for Fe"}],
        "default_units": "metal", "default_atom_style": "atomic", "lattice_constant": 2.87, "crystal_structure": "bcc"
    },
    "Ni": {
        "potentials": [{"name": "EAM", "source": "Mishin_Y_1999_Ni__MO_169933734893_000", "description": "EAM potential for Ni"}],
        "default_units": "metal", "default_atom_style": "atomic", "lattice_constant": 3.52, "crystal_structure": "fcc"
    },
    "Ar": {
        "potentials": [{"name": "Lennard-Jones", "source": "LJ_Ar", "description": "LJ potential for Ar", "parameters": {"epsilon": 0.238, "sigma": 3.405}}],
        "default_units": "real", "default_atom_style": "atomic", "lattice_constant": 5.26, "crystal_structure": "fcc"
    },
    "Water": {
        "potentials": [{"name": "TIP3P", "source": "TIP3P_water", "description": "TIP3P water model"}],
        "default_units": "real", "default_atom_style": "full", "lattice_constant": None, "crystal_structure": "liquid"
    },
    "TiO2": {
        "potentials": [{"name": "Matsui-Akaogi", "source": "Matsui_Akaogi_1991", "description": "Matsui-Akaogi potential for TiO2"}],
        "default_units": "metal", "default_atom_style": "atomic", "lattice_constant": 4.59, "crystal_structure": "rutile"
    },
}


class AugmentationService:
    """Material, potential, and rule data augmentation service."""

    def __init__(self, file_repo: Optional[FileRepository] = None):
        self._file = file_repo or FileRepository()
        self._settings = get_settings()

    # ── Entity builders ──

    @staticmethod
    def _make_entity(cls: str, text: str, module: str, description: str = "", aliases: List[str] = None) -> Dict:
        return {
            "class": cls,
            "text": text,
            "attributes": {
                "belongs_to_module": module,
                "relation_type": None,
                "source_entity": None,
                "target_entity": None,
                "description": description or None,
                "aliases": aliases or None,
            },
        }

    @staticmethod
    def _make_relation(rel_type: str, source: str, target: str, module: str, description: str = "") -> Dict:
        return {
            "class": "Relationship",
            "text": f"{source} {rel_type} {target}",
            "attributes": {
                "belongs_to_module": module,
                "relation_type": rel_type,
                "source_entity": source,
                "target_entity": target,
                "description": description or None,
                "aliases": None,
            },
        }

    # ── Material augmentation ──

    def augment_materials(self, materials_seed: List[Dict] = None) -> List[Dict]:
        """Inject material entities and their potential/unit relations from seed data."""
        if materials_seed is None:
            materials_seed = self._file.load_materials_seed()

        items = []
        seen_materials = set()

        for entry in materials_seed:
            name = entry.get("name", "")
            if not name or name.lower() in seen_materials:
                continue
            seen_materials.add(name.lower())

            # Material entity
            items.append(self._make_entity("Material", name, "初始化与建模",
                                           f"{name} material for LAMMPS simulation"))

            # Default atom_style
            atom_style = entry.get("default_atom_style", "atomic")
            if atom_style:
                items.append(self._make_entity("Parameter", atom_style, "初始化与建模", f"Default atom_style for {name}"))
                items.append(self._make_relation("requires", name, atom_style, "初始化与建模"))

            # Potentials
            pots = entry.get("potentials", [])
            for pot in pots:
                pot_name = pot.get("name", "")
                if pot_name:
                    items.append(self._make_entity("Potential", pot_name, "力场设置",
                                                   pot.get("description", "")))
                    items.append(self._make_relation("requires", name, pot_name, "力场设置"))

        logger.info(f"Augmented {len(seen_materials)} materials with {len(items)} entities/relations")
        return items

    # 调用 OpenKIM 官方势函数 API（全球最权威 LAMMPS 势函数库）
    def fetch_potentials_from_openkim(self, material: str) -> Optional[Dict]:
        """Try to fetch potentials from OpenKIM API. Falls back to local map."""
        try:
            url = f"https://query.openkim.org/api/materials/{material.lower()}"
            resp = requests.get(url, timeout=10)
            if resp.status_code == 200:
                return resp.json()
        except Exception as e:
            logger.debug(f"OpenKIM API failed for {material}: {e}")

        return MATERIAL_POTENTIAL_MAP.get(material)

    def augment_potentials(self) -> List[Dict]:
        """Augment with material-potential mappings (OpenKIM + fallback)."""
        items = []

        for mat_name, mat_data in MATERIAL_POTENTIAL_MAP.items():
            items.append(self._make_entity("Material", mat_name, "力场设置",
                                           f"{mat_data.get('crystal_structure','')} structure, a={mat_data.get('lattice_constant','N/A')}"))

            for pot in mat_data.get("potentials", []):
                pot_name = pot.get("name", "")
                if pot_name:
                    items.append(self._make_entity("Potential", pot_name, "力场设置",
                                                   pot.get("description", "")))
                    items.append(self._make_relation("requires", mat_name, pot_name, "力场设置"))

        logger.info(f"Potential augmentation: {len(items)} items")
        return items

    # ── Rule augmentation ──

    def augment_rules(self, rules_seed: List[Dict] = None) -> List[Dict]:
        """Augment with rule templates from seed data."""
        if rules_seed is None:
            rules_seed = self._file.load_rules_seed()

        items = []
        for rule in rules_seed:
            rule_name = rule.get("name", "")
            if rule_name:
                items.append(self._make_entity("Rule", rule_name, "模拟过程控制",
                                               rule.get("description", "")))

                steps = rule.get("steps", [])
                for step in steps:
                    step_name = step.get("name", "")
                    if step_name:
                        items.append(self._make_entity("StepTemplate", step_name, "模拟过程控制",
                                                       step.get("description", "")))
                        items.append(self._make_relation("has_step", rule_name, step_name, "模拟过程控制"))

        logger.info(f"Rule augmentation: {len(items)} items")
        return items

    # 全流程增强：材料注入 + 势函数映射 + 规则模板生成，并合并到现有抽取结果中
    def augment_all(self) -> Dict[str, List[Dict]]:
        """Run full augmentation pipeline and merge into extraction results."""
        existing = self._file.load_extraction_results()
        augmented = []
        augmented.extend(self.augment_materials())
        augmented.extend(self.augment_potentials())
        augmented.extend(self.augment_rules())

        # Merge into existing module structure
        for item in augmented:
            module = (item.get("attributes", {}) or {}).get("belongs_to_module", "初始化与建模")
            if module not in existing:
                existing[module] = []
            # Avoid duplicates
            text = item.get("text", "")
            exists = any(e.get("text") == text for e in existing.get(module, []))
            if not exists:
                existing[module].append(item)

        return existing

    def save_augmented(self) -> Path:
        """Run augmentation and save to augmented output file."""
        data = self.augment_all()
        return self._file.save_json("final_results/lammps_final_all_augmented.json", data)
