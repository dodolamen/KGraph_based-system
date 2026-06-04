# pyright: reportAttributeAccessIssue=false
import os
import sys
import json
import re
import textwrap
import hashlib
import logging
import time
import threading
from pathlib import Path
from typing import Any, Optional, List, Dict, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import wraps

import requests
from tqdm import tqdm
from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError

# ===================== 日志配置 =====================
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# ===================== langextract 集成 =====================
try:
    import langextract as lx
    from langextract import factory
    from langextract.extraction import extract
    LANGEXTRACT_AVAILABLE = True
except ImportError:
    LANGEXTRACT_AVAILABLE = False
    lx = None
    factory = None
    extract = None

# ===================== 全局配置 =====================
load_dotenv()
API_KEY = os.getenv("DEEPSEEK_API_KEY")
MODEL_ID = "deepseek-chat"
BASE_URL = "https://api.deepseek.com"
MAX_TOKENS = 4000
CHUNK_SIZE = 8000
OVERLAP_SIZE = 1000
CACHE_DIR = "./chunk_cache"
OUTPUT_DIR = "./final_results"
CHECKPOINT_FILE = "./extraction_checkpoint.json"

# ===================== 速率限制器 =====================
def rate_limited(max_per_minute: int = 30):
    """API 调用速率限制装饰器，默认每分钟30次"""
    min_interval = 60.0 / max_per_minute
    last_called = [0.0]
    lock = threading.Lock()
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            with lock:
                elapsed = time.time() - last_called[0]
                if elapsed < min_interval:
                    time.sleep(min_interval - elapsed)
                last_called[0] = time.time()
            return func(*args, **kwargs)
        return wrapper
    return decorator

# ===================== 线程本地 HTTP 会话 =====================
_THREAD_LOCAL = threading.local()
# 每个线程一个独立 session
def get_session():
    if not hasattr(_THREAD_LOCAL, "session"):
        _THREAD_LOCAL.session = requests.Session()
    return _THREAD_LOCAL.session

# ===================== 模块配置=====================
# 每个模块包含：
# 关键词：用来识别段落归属
# 排除词：防止模块污染
# 允许的关系：控制 LLM 输出哪些关系
MODULE_CONFIG = {
    "module1_初始化与建模": {
        "name": "初始化与建模",
        "keywords": [
            "read_data", "read_restart", "atom_style", "boundary", "create_atoms", "create_box",
            "topology", "bonds", "angles", "dihedrals", "impropers", "mass", "lattice", "region",
            "group", "set", "special_bonds", "delete_bonds", "replicate", "displace_atoms",
            "velocity create", "velocity set", "neighbor", "neigh_modify", "box", "units",
        ],
        "exclude_keywords": ["pair_style", "fix nvt", "fix npt", "fix nve", "dump", "compute msd", "thermo_style"],
        "allowed_relations": ["belongs_to_module", "requires", "has_parameter", "part_of", "has_step"]
    },
    "module2_力场设置": {
        "name": "力场设置",
        "keywords": [
            "pair_style", "bond_style", "angle_style", "dihedral_style", "improper_style",
            "pair_coeff", "bond_coeff", "angle_coeff", "dihedral_coeff", "improper_coeff",
            "kspace_style", "potential", "Stillinger-Weber", "Lennard-Jones", "Tersoff", "ZBL",
            "EAM", "MEAM", "AIREBO", "REBO", "MANYBODY", "MOLECULE", "KSPACE", "electron",
            "hybrid", "mix", "cutoff", "epsilon", "Buckingham", "TIP3P", "TIP4P", "OPLS",
        ],
        "exclude_keywords": ["create_atoms", "read_data", "fix nvt", "dump image", "compute msd"],
        "allowed_relations": ["belongs_to_module", "requires", "has_parameter", "used_with", "related_to"]
    },
    "module3_模拟过程控制": {
        "name": "模拟过程控制",
        "keywords": [
            "fix", "nvt", "npt", "nve", "nph", "nve/limit", "timestep", "velocity", "langevin",
            "thermostat", "barostat", "ensemble", "minimize", "run", "thermo", "thermo_style",
            "fix_modify", "dump_modify", "reset_timestep", "restart", "compute temp",
            "compute pressure", "fix press/berendsen", "fix temp/rescale", "fix deform",
        ],
        "exclude_keywords": ["pair_style", "bond_style", "read_data", "dump image", "write_data"],
        "allowed_relations": ["belongs_to_module", "controls", "requires", "has_parameter", "used_with", "has_step"]
    },
    "module4_分析与输出": {
        "name": "分析与输出",
        "keywords": [
            "dump", "compute", "thermo", "write_data", "write_dump", "print", "variable",
            "plot", "ave/time", "correlate", "msd", "vacf", "compute msd", "compute vacf",
            "compute rdf", "compute stress", "log", "post-process", "ave/chunk", "histogram",
            "dump image", "dump movie", "fix ave/time", "thermo_style",
        ],
        "exclude_keywords": ["create_atoms", "pair_style", "fix nvt", "fix npt", "minimize"],
        "allowed_relations": ["belongs_to_module", "has_parameter", "used_with", "part_of", "leads_to", "requires"]
    }
}

# 模块名映射字典（替代硬编码索引）
MODULE_NAME_MAP = {k: v["name"] for k, v in MODULE_CONFIG.items()}

def normalize_module(module_name: str, command_name: str) -> str:
    """根据命令名映射到正确的模块名（减少 LLM 依赖）"""
    cmd = command_name.lower()
    if any(k in cmd for k in ["lattice", "region", "create_box", "create_atoms", "read_data", "mass"]):
        return MODULE_NAME_MAP["module1_初始化与建模"]
    if any(k in cmd for k in ["pair_style", "pair_coeff", "bond_style", "angle_style", "kspace_style"]):
        return MODULE_NAME_MAP["module2_力场设置"]
    if any(k in cmd for k in ["dump", "compute", "fix ave", "variable"]):
        return MODULE_NAME_MAP["module4_分析与输出"]
    if cmd.startswith("fix") or cmd in ["run", "timestep", "velocity", "thermo", "reset_timestep"]:
        return MODULE_NAME_MAP["module3_模拟过程控制"]
    return module_name if module_name else MODULE_NAME_MAP["module1_初始化与建模"]

# ===================== 目录初始化 =====================
Path(CACHE_DIR).mkdir(exist_ok=True)
Path(OUTPUT_DIR).mkdir(exist_ok=True)

# ===================== 种子三元组 ，内置固定知识=====================
def build_seed_triples() -> List[dict]:
    out: List[dict] = []
    seed_path = Path("materials_seed.json")
    if seed_path.exists():
        try:
            with open(seed_path, "r", encoding="utf-8") as f:
                seed = json.load(f)
            materials = seed.get("materials") or []
            rules = seed.get("rules") or []
            for m in materials:
                name = (m.get("name") or "").strip()
                if name:
                    out.append({"subject": name, "predicate": "is_material", "object": "Material"})
            for r in rules:
                mat = (r.get("material") or "").strip()
                units = (r.get("units") or "").strip()
                atom_style = (r.get("atom_style") or "").strip()
                pots = r.get("potentials") or []
                if mat:
                    if units:
                        out.append({"subject": mat, "predicate": "requires", "object": f"units {units}"})
                    if atom_style:
                        out.append({"subject": mat, "predicate": "requires", "object": f"atom_style {atom_style}"})
                    for p in pots:
                        if isinstance(p, str) and p.strip():
                            out.append({"subject": mat, "predicate": "used_with", "object": p.strip()})
        except Exception as e:
            logger.warning(f"读取 materials_seed.json 失败: {e}")

    # 关键命令三元组
    DEMO_TRIPLES = [
        ("fix nvt", "has_parameter", "temp"),
        ("fix nvt", "has_parameter", "damp"),
        ("fix nvt", "requires", "thermo"),
        ("fix npt", "has_parameter", "temp"),
        ("fix npt", "has_parameter", "press"),
        ("fix npt", "requires", "thermo"),
        ("fix nve", "requires", "thermo"),
        ("run", "requires", "thermo"),
        ("run", "has_parameter", "NSTEPS"),
        ("minimize", "has_step", "run"),
        ("minimize", "has_parameter", "etol"),
        ("pair_style", "requires", "units"),
        ("pair_style", "requires", "atom_style"),
        ("pair_coeff", "requires", "pair_style"),
        ("read_data", "belongs_to_module", "初始化与建模"),
        ("create_atoms", "belongs_to_module", "初始化与建模"),
        ("create_box", "belongs_to_module", "初始化与建模"),
        ("thermo", "belongs_to_module", "模拟过程控制"),
        ("thermo_style", "requires", "thermo"),
        ("dump", "has_parameter", "file"),
        ("dump", "has_parameter", "every"),
        ("compute", "used_with", "fix"),
        ("velocity", "belongs_to_module", "模拟过程控制"),
        ("timestep", "requires", "units"),
        ("Al", "used_with", "EAM"),
        ("Cu", "used_with", "EAM"),
        ("Si", "used_with", "Stillinger-Weber"),
        ("Ar", "used_with", "Lennard-Jones"),
        ("Water", "used_with", "TIP3P"),
        ("units metal", "has_parameter", "metal"),
        ("atom_style atomic", "has_parameter", "atomic"),
    ]
    for s, p, o in DEMO_TRIPLES:
        out.append({"subject": s, "predicate": p, "object": o})
    return out

# ===================== Pydantic 校验 =====================
# 强制 LLM 输出必须符合格式要求，减少后续处理复杂度
class AttributeSchema(BaseModel):
    belongs_to_module: str
    relation_type: Optional[str] = None
    source_entity: Optional[str] = None
    target_entity: Optional[str] = None
    description: Optional[str] = None
    aliases: Optional[List[str]] = None

class ExtractionSchema(BaseModel):
    class_: str = Field(alias="class", pattern=r"^(Material|LAMMPS_Command|Parameter|Ensemble|Potential|Package|Module|Relationship|SimulationObjective)$")
    text: str = Field(min_length=1)
    attributes: AttributeSchema

    class Config:
        allow_population_by_field_name = True
# 校验提取是否符合要求，关系类型是否在允许范围内
def validate_extraction(data: dict, allowed_relations: List[str]) -> Tuple[Optional[dict], Optional[str]]:
    try:
        if isinstance(data.get("attributes"), dict) and "aliases" in data["attributes"]:
            a = data["attributes"]["aliases"]
            if isinstance(a, str) and a.strip():
                data["attributes"]["aliases"] = [a.strip()]
            elif isinstance(a, list):
                data["attributes"]["aliases"] = [x.strip() for x in a if isinstance(x, str) and x.strip()]
            else:
                data["attributes"]["aliases"] = None
        validated = ExtractionSchema(**data).dict(by_alias=True)
        if validated["class"] == "Relationship":
            rel_type = validated["attributes"].get("relation_type")
            if rel_type and rel_type not in allowed_relations:
                return None, f"无效关系类型：{rel_type}"
        return validated, None
    except Exception as e:
        return None, str(e)

# 安全 JSON 解析（兼容 LLM 不规范输出）
def safe_parse_json(raw_text: str) -> List[dict]:
    text = raw_text.strip()
    # 移除代码块标记
    if text.startswith("```"):
        parts = text.split("```")
        if len(parts) >= 3:
            inner = parts[1]
            if inner.lstrip().lower().startswith("json"):
                inner = inner.lstrip()[4:]
            text = inner.strip()
    # 尝试直接解析
    try:
        data = json.loads(text)
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            for v in data.values():
                if isinstance(v, list):
                    return v
    except json.JSONDecodeError as e:
        # 利用 pos 截断尝试
        if e.pos and e.pos < len(text):
            try:
                return json.loads(text[:e.pos])
            except:
                pass
    # 兜底：按行解析对象
    lines = text.split("\n")
    items = []
    for line in lines:
        line = line.strip().rstrip(",")
        if line.startswith("{") and line.endswith("}"):
            try:
                items.append(json.loads(line))
            except:
                continue
    return items

# 统一实体文本规范化，减少同义词带来的稀疏问题
class EntityNormalizer:
    ALIAS_MAP = {"al": "aluminum", "aluminium": "aluminum", "si": "silicon", "fe": "iron"}

    @staticmethod
    def normalize_text(text: str) -> str:
        if not text:
            return ""
        text = text.lower()
        text = re.sub(r'\s+', ' ', text).strip()
        text = text.replace("→", "->").replace("-", "_")
        text = re.sub(r'[^\w\s]', '', text)
        return text

    @classmethod
    def canonicalize(cls, text: str) -> str:
        norm = cls.normalize_text(text)
        return cls.ALIAS_MAP.get(norm, norm)

    @staticmethod
    def get_entity_key(extraction: dict) -> tuple:
        norm = EntityNormalizer.canonicalize(extraction["text"])
        return (extraction["class"], norm)

    @staticmethod
    def get_relation_key(extraction: dict) -> Optional[tuple]:
        if extraction["class"] != "Relationship":
            return None
        attrs = extraction["attributes"]
        src = EntityNormalizer.canonicalize(attrs.get("source_entity", ""))
        rel = EntityNormalizer.normalize_text(attrs.get("relation_type", ""))
        tgt = EntityNormalizer.canonicalize(attrs.get("target_entity", ""))
        return (src, rel, tgt)

#  白名单和黑名单：预定义一些常见材料名称和参数，减少 LLM 错误抽取的噪声实体
MATERIAL_WHITELIST = {
    "al", "aluminum", "aluminium", "cu", "copper", "fe", "iron", "si", "silicon",
    "ar", "argon", "water", "sio2", "silica", "graphene", "pe", "polyethylene",
    "tio2", "titania", "ni", "nickel", "ti", "titanium", "mg", "magnesium",
    "ni-al", "nial", "c", "carbon", "diamond", "graphite", "au", "gold",
    "ag", "silver", "pt", "platinum", "w", "tungsten", "mo", "molybdenum",
    "zro2", "zirconia", "bn", "boron nitride", "mos2", "sic", "al2o3", "alumina",
}
# 黑名单：包含这些词的实体很可能是无效的材料名称，或者是描述性的词汇而非实体
MATERIAL_BLACKLIST = {
    "mdr model", "drude particles", "core charges", "model", "particles",
    "non-polarizable atoms", "polarizable", "structure", "crystal", "lattice",
    "bpm", "rheo", "dpd", "peridynamics", "sph", "dem", "granular",
    "neighbor list", "neighbor", "electron", "electrons", "nucleus", "nuclei",
    "system", "box", "region", "group", "atom type", "bond type",
}

# 全局参数白名单：这些参数通常不特定于某个命令，而是全局设置，允许在多个命令中出现
GLOBAL_PARAMETER_WHITELIST = {
    "timestep", "dt", "temperature", "temp", "pressure", "press", "damp",
    "ensemble", "units", "units metal", "units real", "units lj", "units si",
    "units cgs", "units electron", "units micro", "units nano",
    "atom_style atomic", "atom_style charge", "atom_style full", "atom_style molecular",
    "dimension", "boundary",
}
# 实体文本过滤：去除过短、过于通用或纯符号的文本，减少噪声实体
def is_valid_material_name(text: str) -> bool:
    lower = text.lower().strip()

    if lower in MATERIAL_WHITELIST:
        return True

    if lower in MATERIAL_BLACKLIST:
        return False
    for bad in ["model", "particle", "charge", "lattice", "structure", "neighbor"]:
        if bad in lower:
            return False
    structure_words = ["hcp", "fcc", "bcc", "hexagonal", "cubic"]
    has_structure = any(w in lower for w in structure_words)
    has_multi_element = bool(re.search(r"\b(?:[A-Z][a-z]?)(?:-[A-Z][a-z]?)+", text))
    if has_structure and not has_multi_element:
        return False
    if len(lower) < 2 or re.match(r"^[\d\s\-\.]+$", lower):
        return False
    return True
# 参数文本过滤：仅当文本明显表示一个参数时才抽取，避免将普通名词误标为参数
def is_granular_parameter(text: str) -> bool:
    
    lower = text.lower().strip()
    return lower in GLOBAL_PARAMETER_WHITELIST

NOISE_ENTITY_TEXTS = {"misc", "none", "n/a", "na", "tbd", "...", "etc", "unknown", "—", "-", "*", "?"}
MIN_ENTITY_TEXT_LEN = 2

def is_valid_entity_text(extraction: dict) -> bool:
    if extraction.get("class") == "Relationship":
        return True
    text = (extraction.get("text") or "").strip()
    if len(text) < MIN_ENTITY_TEXT_LEN:
        return False
    if text.lower() in NOISE_ENTITY_TEXTS:
        return False
    if re.match(r"^[\d\s\-\.\,\;\:\+\-\*\/\(\)]+$", text):
        return False
    return True
KNOWN_ENTITY_NAMES = {
    "read_data", "create_atoms", "create_box", "atom_style", "units", "pair_style", "pair_coeff",
    "fix nvt", "fix npt", "fix nve", "run", "thermo", "minimize", "dump", "compute", "velocity",
    "timestep", "Al", "Cu", "Fe", "Si", "Ar", "Water", "EAM", "MEAM", "Lennard-Jones",
    "Stillinger-Weber", "Tersoff", "初始化与建模", "力场设置", "模拟过程控制", "分析与输出",
    "temp", "damp", "press", "NSTEPS", "metal", "atomic", "full",
}

# 分块缓存机制：同一文本+模块的提取结果只计算一次，避免重复调用 LLM
class ChunkCache:
    @staticmethod
    def get_cache_key(file_content: str, chunk_idx: int, extra: str = "") -> str:
        base = f"{file_content}||{extra}"
        file_hash = hashlib.md5(base.encode()).hexdigest()[:8]
        return f"{file_hash}_chunk{chunk_idx}.json"

    @staticmethod
    def load_chunk(chunk_key: str) -> Optional[List[dict]]:
        cache_path = Path(CACHE_DIR) / chunk_key
        if cache_path.exists():
            try:
                with open(cache_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except:
                pass
        return None

    @staticmethod
    def save_chunk(chunk_key: str, extractions: List[dict]) -> None:
        cache_path = Path(CACHE_DIR) / chunk_key
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(extractions, f, ensure_ascii=False, indent=2)

# 智能分块：优先按段落切分，超长段落再按句子切分，保证语义完整性，减少无效切分带来的上下文丢失
def lammps_smart_split(text: str, chunk_size: int = CHUNK_SIZE, overlap_size: int = OVERLAP_SIZE) -> List[str]:
    """按段落优先，超长段落按句子切分，保证语义完整性"""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks = []
    current = ""
    for para in paragraphs:
        if len(current) + len(para) + 2 <= chunk_size:
            current += para + "\n\n"
        else:
            if current:
                chunks.append(current.strip())
            if len(para) > chunk_size:
                sentences = re.split(r"(?<=[.!?])\s+", para)
                sub = ""
                for sent in sentences:
                    if len(sub) + len(sent) + 1 <= chunk_size:
                        sub += sent + " "
                    else:
                        chunks.append(sub.strip())
                        sub = sent + " "
                current = sub + "\n\n" if sub else ""
            else:
                current = para + "\n\n"
    if current.strip():
        chunks.append(current.strip())
    return chunks

#提示词模板：引导 LLM 关注模块相关内容，输出规范化实体和关系，减少无关信息干扰
PROMPT_TEMPLATE = textwrap.dedent("""\
### 任务
你是LAMMPS分子动力学专家。从以下文档文本中提取实体和关系，重点关注{module_name}模块相关内容。仅输出JSON，不要额外解释。

### 实体类型定义
- **LAMMPS_Command**: LAMMPS可执行命令，如 read_data、fix nvt、dump、run、velocity等，不包括参数名
- **Parameter**: 可量化的数值型或枚举型参数
  - 数值型参数：如timestep、dt
  - 温度/压力参数：temperature(temp)、pressure(press)、damp
  - 系综类型参数：ensemble type
  - 单位类参数：units (metal/real/lj等)
  - 其他可量化参数：如"1-2 weight"、"cutoff radius"、"bond cutoff"、"weighting factor"、"NSTEPS"等，description字段需说明其含义
- **Potential**: 原子间势函数/力场类型，如 EAM、Lennard-Jones、Stillinger-Weber、Tersoff、MEAM、AIREBO、TIP3P、Buckingham等
- **Material**: 具体材料名称/化学式，如 Al、Cu、Si、Ar、Water、SiO2、TiO2、Graphene、PE、Ni-Al等，不包括泛指的"材料"
- **Ensemble**: 统计系综，如NVT、NPT、NVE、NPH 等
- **Package**: LAMMPS扩展包名称，如 USER-REAXC、KSPACE、MOLECULE、MANYBODY等
- **Module**: LAMMPS功能模块分类
- **SimulationObjective**: 模拟目标类型，如 equilibration、deformation、thermal conductivity等

### 抽取规则
1. 仅抽取文档中**明确提及**的实体，不要推测
2. 仅抽取与{module_name}模块相关的实体，排除{exclude_keywords}
3. belongs_to_module 统一设为 "{module_name}"
4. 每个实体的 text 字段保留原始文本，aliases 列出同义表达
5. **Parameter类型**需特别谨慎：仅在参数以具体数值或可选值出现时抽取，避免将普通名词误标为**参数**
6. **Material 类型**需严格判断：仅抽取具体材料名称或化学式，不抽取泛指的"model"、"particles"、"charges"等

### 关系规则
1. 关系类型限定为{allowed_relations}
2. **关系方向**必须符合语义逻辑：
   - used_with、controls：命令与作用对象之间
   - requires、has_step：前置依赖或步骤关系
   - belongs_to_module：实体与模块之间
   - has_parameter：**仅当参数与命令直接关联时使用，尽量不超过2个**
   - related_to、leads_to、part_of：其他关联
3. 确保 source_entity 和 target_entity 的值在实体列表中真实存在
4. 不抽取实体间缺乏明确依据的关系

### Few-Shot 示例

**示例1：命令+模块归属**
输入文本：
"The read_data command reads a data file containing atom coordinates and topology."
输出：
[
    {"class": "LAMMPS_Command", "text": "read_data", "attributes": {"belongs_to_module": "{module_name}", "description": "读取包含原子坐标和拓扑信息的数据文件"}},
    {"class": "Relationship", "text": "read_data belongs_to_module {module_name}", "attributes": {"relation_type": "belongs_to_module", "source_entity": "read_data", "target_entity": "{module_name}", "belongs_to_module": "{module_name}"}}
]

**示例2：材料+势函数+系综+命令联动**
输入文本：
"For aluminum simulations using EAM potential with fix nvt for NVT ensemble."
输出：
[
    {"class": "Material", "text": "Al", "attributes": {"belongs_to_module": "{module_name}", "aliases": ["aluminum"]}},
    {"class": "Potential", "text": "EAM", "attributes": {"belongs_to_module": "{module_name}"}},
    {"class": "LAMMPS_Command", "text": "fix nvt", "attributes": {"belongs_to_module": "{module_name}"}},
    {"class": "Ensemble", "text": "NVT", "attributes": {"belongs_to_module": "{module_name}"}},
    {"class": "Relationship", "text": "Al used_with EAM", "attributes": {"relation_type": "used_with", "source_entity": "Al", "target_entity": "EAM", "belongs_to_module": "{module_name}"}},
    {"class": "Relationship", "text": "fix nvt controls NVT", "attributes": {"relation_type": "controls", "source_entity": "fix nvt", "target_entity": "NVT", "belongs_to_module": "{module_name}"}}
]

**示例3：参数不应被误标为实体**
输入文本：
"The weighting factor for 1-4 interactions should be set to 0.0. The cutoff radius is 10 Angstroms."
输出：
[]

**示例4：泛指模型不应被标为材料**
输入文本：
"The MDR model provides a framework for mesoscale dynamics."
输出：
[]

**示例5：参数通过has_parameter关联**
输入文本：
"The timestep should be 0.001 in metal units. The temperature is controlled at 300K by fix nvt."
输出：
[
    {"class": "Parameter", "text": "timestep", "attributes": {"belongs_to_module": "{module_name}"}},
    {"class": "Parameter", "text": "temperature", "attributes": {"belongs_to_module": "{module_name}", "aliases": ["temp"]}},
    {"class": "LAMMPS_Command", "text": "fix nvt", "attributes": {"belongs_to_module": "{module_name}"}},
    {"class": "Relationship", "text": "fix nvt has_parameter temperature", "attributes": {"relation_type": "has_parameter", "source_entity": "fix nvt", "target_entity": "temperature", "belongs_to_module": "{module_name}"}}
]

### JSON格式要求
1. 仅返回JSON数组，不要其他文字
2. 无实体/关系时返回空数组 []
3. 每个元素必须包含class字段，实体和关系可混合排列，Relation对应Parameter的has_parameter关系必须包含
""")

def build_prompt(module_key: str) -> str:
    config = MODULE_CONFIG[module_key]
    return PROMPT_TEMPLATE.format(
        module_name=config["name"],
        exclude_keywords=", ".join(config["exclude_keywords"][:3]),
        allowed_relations=", ".join(config["allowed_relations"])
    )
# ===================== API 调用（带速率限制） =====================
@rate_limited(max_per_minute=30)
def call_deepseek_api(prompt: str, chunk: str) -> Optional[str]:
    if not API_KEY:
        logger.error("未配置 DEEPSEEK_API_KEY")
        return None
    url = BASE_URL.rstrip("/") + "/v1/chat/completions"
    full_prompt = f"{prompt}\n\n### 待提取文本\n{chunk}"
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": MODEL_ID,
        "messages": [
            {"role": "system", "content": "你是LAMMPS文档实体提取专家，严格按照要求输出JSON数组"},
            {"role": "user", "content": full_prompt},
        ],
        "temperature": 0.0,
        "max_tokens": MAX_TOKENS,
    }
    try:
        session = get_session()
        resp = session.post(url, headers=headers, json=payload, timeout=60)
        if resp.status_code != 200:
            logger.warning(f"API HTTP {resp.status_code}: {resp.text[:120]}")
            return None
        data = resp.json()
        choices = data.get("choices") or []
        if choices:
            return choices[0].get("message", {}).get("content")
    except Exception as e:
        logger.warning(f"API调用失败：{str(e)[:120]}")
    return None

def get_langextract_model():
    if not LANGEXTRACT_AVAILABLE or not API_KEY:
        return None
    try:
        config = factory.ModelConfig(
            model_id=MODEL_ID,
            provider="OpenAILanguageModel",
            provider_kwargs={
                "api_key": API_KEY,
                "base_url": BASE_URL.rstrip("/"),
                "temperature": 0.0,
                "max_tokens": MAX_TOKENS,
            },
        )
        return factory.create_model(config)
    except Exception as e:
        logger.warning(f"langextract 模型创建失败: {e}")
        return None

def extract_with_langextract(chunk: str, module_key: str, model) -> List[dict]:
    if not LANGEXTRACT_AVAILABLE or model is None:
        return []
    config = MODULE_CONFIG[module_key]
    module_name = config["name"]
    allowed_relations = ", ".join(config["allowed_relations"])
    prompt_desc = (
        f"从 LAMMPS【{module_name}】模块文档中提取实体与关系。"
        f"实体类别：Material、LAMMPS_Command、Parameter、Ensemble、Potential、Package、Module、SimulationObjective。"
        f"关系类型仅限：{allowed_relations}。"
        f"每个实体必须有 belongs_to_module=\"{module_name}\"。"
    )
    try:
        examples = [
            lx.data.ExampleData(
                text="read_data 读入数据文件，属于初始化与建模模块。",
                extractions=[
                    lx.data.Extraction(
                        extraction_class="LAMMPS_Command",
                        extraction_text="read_data",
                        attributes={"belongs_to_module": module_name},
                    ),
                ],
            ),
        ]
        result = extract(
            text_or_documents=chunk,
            prompt_description=prompt_desc,
            examples=examples,
            model=model,
        )
        out = []
        if result and hasattr(result, "extractions"):
            for ext in result.extractions:
                out.append({
                    "class": getattr(ext, "extraction_class", ext.__class__.__name__),
                    "text": getattr(ext, "extraction_text", ""),
                    "attributes": getattr(ext, "attributes", {}) or {},
                })
        return out
    except Exception as e:
        logger.debug(f"langextract 单块提取失败: {e}")
        return []

# 单块处理（核心执行单元）
def process_single_chunk(
    chunk: str, prompt: str, allowed_relations: List[str],
    file_content: str, chunk_idx: int, module_key: Optional[str] = None,
    use_langextract: bool = False, lx_model: Optional[Any] = None,
) -> List[dict]:
    cache_extra = "|".join(sorted(allowed_relations)) + ("_lx" if use_langextract else "")
    cache_key = ChunkCache.get_cache_key(file_content, chunk_idx, cache_extra)
    cached = ChunkCache.load_chunk(cache_key)
    if cached is not None:
        return cached

    items = []
    if use_langextract and lx_model and module_key:
        items = extract_with_langextract(chunk, module_key, lx_model)
    else:
        for _ in range(3):
            raw = call_deepseek_api(prompt, chunk)
            if raw:
                items = safe_parse_json(raw)
                if items:
                    break

    valid = []
    for item in items:
        v, _ = validate_extraction(item, allowed_relations)
        if v:
            valid.append(v)
    ChunkCache.save_chunk(cache_key, valid)
    return valid

# 合并别名：同一实体的不同表达合并为一个主实体，关系指向主实体，减少冗余和稀疏问题
def merge_aliases_globally(extractions: List[dict]) -> List[dict]:
    alias_to_main: Dict[str, str] = {}
    entities = [e for e in extractions if e["class"] != "Relationship"]
    for e in entities:
        main = e["text"]
        norm_main = EntityNormalizer.canonicalize(main)
        alias_to_main[norm_main] = main
        aliases = e.get("attributes", {}).get("aliases") or []
        for alias in aliases:
            alias_to_main[EntityNormalizer.canonicalize(alias)] = main

    merged = []
    seen_main = set()
    for e in extractions:
        if e["class"] != "Relationship":
            norm = EntityNormalizer.canonicalize(e["text"])
            main = alias_to_main.get(norm, e["text"])
            if main in seen_main:
                continue
            seen_main.add(main)
            e["text"] = main
        merged.append(e)

    for e in merged:
        if e["class"] == "Relationship":
            attrs = e["attributes"]
            src = attrs.get("source_entity", "")
            tgt = attrs.get("target_entity", "")
            attrs["source_entity"] = alias_to_main.get(EntityNormalizer.canonicalize(src), src)
            attrs["target_entity"] = alias_to_main.get(EntityNormalizer.canonicalize(tgt), tgt)
    return merged

# ===================== 主提取流程 =====================
def extract_lammps_entities(use_langextract: bool = False):
    use_langextract = use_langextract and LANGEXTRACT_AVAILABLE
    lx_model = get_langextract_model() if use_langextract else None

    checkpoint = {}
    if Path(CHECKPOINT_FILE).exists():
        with open(CHECKPOINT_FILE, "r", encoding="utf-8") as f:
            checkpoint = json.load(f)

    for file_name in tqdm(os.listdir("./filtered_files"), desc="处理模块文件"):
        if not file_name.endswith(".txt"):
            continue
        module_key = next((k for k in MODULE_CONFIG if file_name.startswith(k)), None)
        if not module_key:
            continue
        if checkpoint.get(module_key):
            logger.info(f"跳过已完成模块 {module_key}")
            continue

        config = MODULE_CONFIG[module_key]
        module_name = config["name"]
        file_path = Path("./filtered_files") / file_name
        with open(file_path, "r", encoding="utf-8") as f:
            clean_content = f.read().replace("\\", "/").replace("\r", " ").strip()

        chunks = lammps_smart_split(clean_content)
        logger.info(f"【{module_name}】生成 {len(chunks)} 个分块")
        prompt = build_prompt(module_key)

        all_extractions = []
        max_workers = min(4, os.cpu_count() or 2)  # 降低并发避免限流
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(
                    process_single_chunk, chunk, prompt, config["allowed_relations"],
                    clean_content, idx, module_key, use_langextract, lx_model
                ): idx for idx, chunk in enumerate(chunks)
            }
            for future in tqdm(as_completed(futures), total=len(futures), desc=f"提取{module_name}"):
                try:
                    all_extractions.extend(future.result())
                except Exception as e:
                    logger.error(f"分块处理失败: {e}")

        # 后处理：过滤、去重、合并别名
        normalizer = EntityNormalizer()
        entity_seen = set()
        relation_seen = set()
        filtered = []
        for ext in all_extractions:
            if ext["class"] != "Relationship":
                key = normalizer.get_entity_key(ext)
                if key in entity_seen:
                    continue
                entity_seen.add(key)
            else:
                key = normalizer.get_relation_key(ext)
                if key and key in relation_seen:
                    continue
                if key:
                    relation_seen.add(key)

            attrs = ext.get("attributes", {})
            orig_module = attrs.get("belongs_to_module", module_name)
            mapped = normalize_module(orig_module, ext.get("text", ""))
            attrs["belongs_to_module"] = mapped
            if normalizer.normalize_text(mapped) != normalizer.normalize_text(module_name):
                continue

            ext_text = normalizer.normalize_text(ext["text"])
            if any(normalizer.normalize_text(ex) in ext_text for ex in config["exclude_keywords"]):
                continue
            if ext["class"] == "Material" and not is_valid_material_name(ext["text"]):
                continue
            if not is_valid_entity_text(ext):
                continue
            if ext["class"] == "Parameter" and not is_granular_parameter(ext["text"]):
                continue
            filtered.append(ext)

        # 别名全局合并
        filtered = merge_aliases_globally(filtered)

        entity_set = {normalizer.canonicalize(e["text"]) for e in filtered if e["class"] != "Relationship"}
        entity_set.update({normalizer.canonicalize(n) for n in KNOWN_ENTITY_NAMES})
        final_extractions = []
        dropped = 0

        cmd_has_param_count: Dict[str, int] = {}
        for ext in filtered:
            if ext["class"] == "Relationship":
                attrs = ext.get("attributes", {})
                if attrs.get("relation_type") == "has_parameter":
                    src = normalizer.canonicalize(attrs.get("source_entity", ""))
                    cmd_has_param_count[src] = cmd_has_param_count.get(src, 0) + 1

        for ext in filtered:
            if ext["class"] != "Relationship":
                final_extractions.append(ext)
            else:
                attrs = ext.get("attributes", {})
                src = normalizer.canonicalize(attrs.get("source_entity", ""))
                tgt = normalizer.canonicalize(attrs.get("target_entity", ""))
                rel_type = attrs.get("relation_type", "")

                # 检查实体是否存在
                if src not in entity_set or tgt not in entity_set:
                    dropped += 1
                    continue

                # has_parameter 关系的特殊处理
                if rel_type == "has_parameter" and cmd_has_param_count.get(src, 0) > 2:
                    dropped += 1
                    cmd_has_param_count[src] -= 1
                    continue

                final_extractions.append(ext)

        if dropped:
            logger.info(f"?{module_name}??? {dropped} ???/????")

        output_file = Path(OUTPUT_DIR) / f"{module_key}_final.json"
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(final_extractions, f, ensure_ascii=False, indent=2)
        checkpoint[module_key] = True
        with open(CHECKPOINT_FILE, "w", encoding="utf-8") as f:
            json.dump(checkpoint, f)

        logger.info(f"[OK] 【{module_name}】完成：实体{len(final_extractions)}，关系{sum(1 for e in final_extractions if e['class']=='Relationship')}")

    # 合并所有结果
    all_results = {}
    for f in Path(OUTPUT_DIR).glob("*_final.json"):
        with open(f, "r", encoding="utf-8") as fp:
            all_results[f.stem.replace("_final", "")] = json.load(fp)
    with open(Path(OUTPUT_DIR) / "lammps_final_all.json", "w", encoding="utf-8") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)

    # 导出三元组
    export_triples_only()
    print("\n[done] 所有模块提取完成！")

def export_triples_only():
    seed = build_seed_triples()
    extracted = []
    for f in Path(OUTPUT_DIR).glob("*_final.json"):
        with open(f, "r", encoding="utf-8") as fp:
            for item in json.load(fp):
                if item.get("class") == "Relationship":
                    attrs = item["attributes"]
                    s, p, o = attrs.get("source_entity", ""), attrs.get("relation_type", ""), attrs.get("target_entity", "")
                    if s and p and o:
                        extracted.append({"subject": s, "predicate": p, "object": o})
    seen = set()
    triples = []
    for t in seed + extracted:
        key = (t["subject"], t["predicate"], t["object"])
        if key not in seen:
            seen.add(key)
            triples.append(t)
    with open("triples.json", "w", encoding="utf-8") as f:
        json.dump(triples, f, ensure_ascii=False, indent=2)
    print(f"[triples] 三元组已导出：triples.json（种子{len(seed)} + 抽取{len(extracted)} → 去重{len(triples)}条）")

def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--triples-only", action="store_true", help="仅刷新 triples.json")
    parser.add_argument("--use-langextract", action="store_true", help="使用 langextract 抽取")
    args = parser.parse_args()

    if args.triples_only:
        Path(OUTPUT_DIR).mkdir(exist_ok=True)
        export_triples_only()
        return

    if not API_KEY:
        print("[X] 请设置 DEEPSEEK_API_KEY")
        sys.exit(1)
    extract_lammps_entities(use_langextract=args.use_langextract)

if __name__ == "__main__":
    main()
