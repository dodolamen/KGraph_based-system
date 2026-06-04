# pyright: reportAttributeAccessIssue=false
import argparse
import os
import json
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from neo4j import GraphDatabase, basic_auth

load_dotenv()

# 拆分步骤定义：包含模块、标题、命令列表、参数字典和推理理由
@dataclass
class Step:
    """面向展示/脚本生成的步骤。"""
    module: str
    title: str
    commands: List[str] = field(default_factory=list)
    parameters: Dict[str, str] = field(default_factory=dict)
    rationale: str = ""

# 最终Recommendation（推荐结果）包含材料、模拟目标、控制参数、步骤列表、脚本模板和证据支持（如相关规则和参数详情）
@dataclass
class Recommendation:
    material: str
    simulation_objective: str
    ensemble: str
    steps: List[Step]
    script_template: str
    evidence: Dict[str, Any] = field(default_factory=dict)


class Neo4jKG:
    """Neo4j 读取层（只读）。"""
    def __init__(self, uri: str, user: str, password: str):
        self._driver = GraphDatabase.driver(uri, auth=basic_auth(user, password))

    def close(self) -> None:
        self._driver.close()

    # 规范化输入（去除多余空格，统一大小写等）以提高查询匹配率
    @staticmethod
    def _norm_name(x: str) -> str:
        return (x or "").strip()

    def _single_list_query(self, query: str, **params) -> List[str]:
        with self._driver.session() as session:
            records = session.run(query, **params)
            out = []
            for r in records:
                v = r.get("name")
                if isinstance(v, str) and v.strip():
                    out.append(v.strip())
            return out
    # 查询材料相关的势函数和参数（Neo4j primary source），为后续推理提供基础数据支持
    def get_material_potentials(self, material: str) -> List[str]:
        m = self._norm_name(material)
        query = """
        MATCH (m:Material {name: $material})-[r]->(p:Potential)
        WHERE toUpper(type(r)) IN ["USED_WITH", "USEDWITH"]
        RETURN DISTINCT p.name AS name
        ORDER BY name
        """
        return self._single_list_query(query, material=m)

    def get_material_required_params(self, material: str) -> List[str]:
        m = self._norm_name(material)
        query = """
        MATCH (m:Material {name: $material})-[r]->(p:Parameter)
        WHERE type(r) IN ["REQUIRES", "requires"]
        RETURN DISTINCT p.name AS name
        ORDER BY name
        """
        return self._single_list_query(query, material=m)

    def get_rules_for_ensemble(self, ensemble: str) -> List[Dict[str, Any]]:
        ens = (ensemble or "").strip().upper()
        query = """
        MATCH (r:Rule)
        WHERE toUpper(coalesce(r.if_ensemble, "")) = $ens
        RETURN r.name AS name, r.priority AS priority, r.description AS description
        ORDER BY coalesce(r.priority, 0) DESC, r.name ASC
        """
        with self._driver.session() as session:
            records = session.run(query, ens=ens)
            out = []
            for rec in records:
                out.append(
                    {
                        "name": rec.get("name"),
                        "priority": rec.get("priority") or 0,
                        "description": rec.get("description") or "",
                    }
                )
            return out
    # 查询规则对应的步骤模板（Neo4j primary source），构建步骤列表，为生成脚本提供结构化指导
    def get_steps_for_rule(self, rule_name: str) -> List[Dict[str, Any]]:
        rn = self._norm_name(rule_name)
        query = """
        MATCH (r:Rule {name: $rule})-[rel]->(s:StepTemplate)
        WHERE type(rel) IN ["EMITS_STEP", "emits_step", "Emits_Step"]
        RETURN
          s.name AS step_id,
          s.step_name AS step_name,
          s.step_module AS step_module,
          coalesce(s.step_order, rel.order, 0) AS step_order,
          s.commands_json AS commands_json,
          s.placeholders_json AS placeholders_json
        ORDER BY step_order ASC, step_id ASC
        """
        with self._driver.session() as session:
            records = session.run(query, rule=rn)
            out = []
            for rec in records:
                out.append(
                    {
                        "step_id": rec.get("step_id"),
                        "step_name": rec.get("step_name") or "",
                        "step_module": rec.get("step_module") or "",
                        "step_order": rec.get("step_order") or 0,
                        "commands_json": rec.get("commands_json") or "[]",
                        "placeholders_json": rec.get("placeholders_json") or "{}",
                    }
                )
            return out


    # 查询：势函数 / 参数详情（Neo4j primary source），为推荐结果提供详细证据支持
    def get_potential_details(self, material: str) -> Dict[str, Any]:
        """Get all properties from Potential nodes connected to material."""
        m = self._norm_name(material)
        query = """
        MATCH (m:Material {name: $material})-[r]->(p:Potential)
        WHERE toUpper(type(r)) IN ["USED_WITH", "USEDWITH"]
        RETURN properties(p) AS props
        LIMIT 1
        """
        with self._driver.session() as session:
            rec = session.run(query, material=m).single()
            if rec and rec.get("props"):
                return dict(rec["props"])
            return {}

    def get_parameter_details(self, material: str) -> Dict[str, Any]:
        """Get parameter key-value pairs from Parameter nodes connected to material."""
        m = self._norm_name(material)
        query = """
        MATCH (m:Material {name: $material})-[r]->(p:Parameter)
        WHERE type(r) IN ["REQUIRES", "requires"]
        RETURN p.name AS name, r.value AS value
        """
        with self._driver.session() as session:
            result = {}
            for rec in session.run(query, material=m):
                name = (rec.get("name") or "").strip()
                value = (rec.get("value") or "").strip()
                if name and value:
                    result[name] = value
                elif name and " " in name:
                    # Legacy format: "key value" combined in name
                    parts = name.split(" ", 1)
                    if len(parts) == 2 and parts[0] and parts[1]:
                        result[parts[0]] = parts[1]
            return result

# 多级回退机制：Neo4j primary source -> 内置MAP默认库 -> 通用默认值，确保在KG数据不完整时仍能提供合理的推荐结果
class RuleEngine:
    """规则推理引擎（支持图谱驱动与回退硬编码，生成可直接运行的LAMMPS脚本）"""
    # 内置材料 - 势函数默认库（仅当KG无相关数据时使用，Neo4j优先）
    MATERIAL_POTENTIAL_MAP = {
        "Al": {
            "pair_style": "eam/alloy",
            "pair_coeff": "* * Al99.eam.alloy Al",
            "units": "metal",
            "atom_style": "atomic",
            "lattice": "fcc 4.05",
            "mass": 26.98,
        },
        "Cu": {
            "pair_style": "eam/alloy",
            "pair_coeff": "* * Cu_u3.eam Cu",
            "units": "metal",
            "atom_style": "atomic",
            "lattice": "fcc 3.61",
            "mass": 63.55,
        },
        "Si": {
            "pair_style": "sw",
            "pair_coeff": "* * Si.sw Si",
            "units": "metal",
            "atom_style": "atomic",
            "lattice": "diamond 5.43",
            "mass": 28.09,
        },
        "Ar": {
            "pair_style": "lj/cut 2.5",
            "pair_coeff": "* * 1.0 1.0 2.5",
            "units": "real",
            "atom_style": "atomic",
            "lattice": "fcc 5.26",
            "mass": 39.95,
        },
        "NaCl": {
            "pair_style": "born/coul/long 10.0",
            "pair_coeff": "* * /path/to/NaCl.born Na Cl",
            "kspace_style": "pppm 1e-4",
            "units": "metal",
            "atom_style": "charge",
            "atom_types": 2,
            "masses": {1: 22.989769, 2: 35.453},
            "lattice": "custom 5.64 a1 0.5 0.5 0.0 a2 0.5 0.0 0.5 a3 0.0 0.5 0.5 basis 0.0 0.0 0.0 basis 0.5 0.5 0.5",
        },
        "H2O": {
            "pair_style": "lj/cut 5.0",
            "pair_coeff": "* * 0.05 3.0",
            "units": "real",
            "atom_style": "atomic",
            "lattice": "sc 3.0",
            "mass": 18.015,
            "param_overrides": {
                "timestep": 0.01,
                "t_start": 50,
                "t_stop": 50,
                "tdamp": 100,
                "thermo_every": 10,
                "nsteps": 1000,
            },
        },
        "Fe": {
            "pair_style": "eam/alloy",
            "pair_coeff": "* * Fe_mm.eam.fs Fe",
            "units": "metal", "atom_style": "atomic",
            "lattice": "bcc 2.87", "mass": 55.845,
        },
        "Ni": {
            "pair_style": "eam/alloy",
            "pair_coeff": "* * Ni.eam.alloy Ni",
            "units": "metal", "atom_style": "atomic",
            "lattice": "fcc 3.52", "mass": 58.693,
        },
        "Au": {
            "pair_style": "eam",
            "pair_coeff": "* * Au_u3.eam",
            "units": "metal", "atom_style": "atomic",
            "lattice": "fcc 4.08", "mass": 196.97,
        },
        "Ag": {
            "pair_style": "eam",
            "pair_coeff": "* * Ag_u3.eam",
            "units": "metal", "atom_style": "atomic",
            "lattice": "fcc 4.09", "mass": 107.87,
        },
        "Pt": {
            "pair_style": "eam",
            "pair_coeff": "* * Pt_u3.eam",
            "units": "metal", "atom_style": "atomic",
            "lattice": "fcc 3.92", "mass": 195.08,
        },
        "W": {
            "pair_style": "eam/fs",
            "pair_coeff": "* * W.eam.fs W",
            "units": "metal", "atom_style": "atomic",
            "lattice": "bcc 3.16", "mass": 183.84,
        },
        "Mo": {
            "pair_style": "eam/alloy",
            "pair_coeff": "* * Mo.eam.alloy Mo",
            "units": "metal", "atom_style": "atomic",
            "lattice": "bcc 3.15", "mass": 95.95,
        },
        "Co": {
            "pair_style": "eam/alloy",
            "pair_coeff": "* * Co.eam.alloy Co",
            "units": "metal", "atom_style": "atomic",
            "lattice": "hcp 2.51 4.07", "mass": 58.933,
        },
        "Ti": {
            "pair_style": "eam/alloy",
            "pair_coeff": "* * Ti.eam.alloy Ti",
            "units": "metal", "atom_style": "atomic",
            "lattice": "hcp 2.95 4.68", "mass": 47.867,
        },
        "Cr": {
            "pair_style": "eam/alloy",
            "pair_coeff": "* * Cr.eam.alloy Cr",
            "units": "metal", "atom_style": "atomic",
            "lattice": "bcc 2.88", "mass": 51.996,
        },
        "Zn": {
            "pair_style": "eam/alloy",
            "pair_coeff": "* * Zn.eam.alloy Zn",
            "units": "metal", "atom_style": "atomic",
            "lattice": "hcp 2.66 4.95", "mass": 65.38,
        },
        "Mg": {
            "pair_style": "eam/fs",
            "pair_coeff": "* * Mg.eam.fs Mg",
            "units": "metal", "atom_style": "atomic",
            "lattice": "hcp 3.21 5.21", "mass": 24.305,
        },
        "Pb": {
            "pair_style": "eam",
            "pair_coeff": "* * Pb_u3.eam",
            "units": "metal", "atom_style": "atomic",
            "lattice": "fcc 4.95", "mass": 207.2,
        },
        "Ta": {
            "pair_style": "eam/fs",
            "pair_coeff": "* * Ta.eam.fs Ta",
            "units": "metal", "atom_style": "atomic",
            "lattice": "bcc 3.30", "mass": 180.95,
        },
        "V": {
            "pair_style": "eam/alloy",
            "pair_coeff": "* * V.eam.alloy V",
            "units": "metal", "atom_style": "atomic",
            "lattice": "bcc 3.03", "mass": 50.942,
        },
    }

    ENSEMBLE_PARAM_MAP = {
        "NVT": {
            "fix_line": "fix 1 all nvt temp ${T_START} ${T_STOP} ${TDAMP}",
            "timestep": 0.001,
            "t_start": 300,
            "t_stop": 300,
            "tdamp": 100,
            "thermo_every": 100,
            "nsteps": 10000,
            "rationale": "NVT：恒粒子数/体积/温度。需要 thermostat（fix nvt）并配合 thermo 输出与 run 步数。",
        },
        "NPT": {
            "fix_line": "fix 1 all npt temp ${T_START} ${T_STOP} ${TDAMP} iso ${P_START} ${P_STOP} ${PDAMP}",
            "timestep": 0.001,
            "t_start": 300,
            "t_stop": 300,
            "tdamp": 100,
            "p_start": 0.0,
            "p_stop": 0.0,
            "pdamp": 1000,
            "thermo_every": 100,
            "nsteps": 10000,
            "rationale": "NPT：恒粒子数/压强/温度。需要 thermostat+barostat（fix npt）。",
        },
        "NVE": {
            "fix_line": "fix 1 all nve",
            "timestep": 0.001,
            "thermo_every": 100,
            "nsteps": 10000,
            "rationale": "NVE：能量守恒积分（无控温控压）。若需要控温，可叠加 fix langevin 等。",
        },
    }


    _VELOCITY_SEED = 87287
    OUTPUT_PARAMS = {
        "log_file": "log.lammps",
        "dump_every": 100,
        "dump_file": "dump.{material}.{ensemble}.lammpstrj",
    }

    def __init__(self, kg: Neo4jKG):
        self.kg = kg

    @staticmethod
    def _norm_ensemble(x: str) -> str:
        x = (x or "").strip().upper()
        if x in {"NVT", "NPT", "NVE"}:
            return x
        if "NVT" in x:
            return "NVT"
        if "NPT" in x:
            return "NPT"
        if "NVE" in x:
            return "NVE"
        return x or "NVT"

    @staticmethod
    def _material_display(material: str) -> str:
        return (material or "").strip() or "Unknown"
    # 填充示例值（如温度、压强等），使生成的脚本可直接运行
    def _fill_example_values(self, steps: List[Step], replacers: Dict[str, str]) -> None:
        for step in steps:
            new_commands = []
            for cmd in step.commands:
                for ph, val in replacers.items():
                    cmd = cmd.replace(ph, val)
                new_commands.append(cmd)
            step.commands = new_commands
    # 根据材料信息自动生成晶格结构相关命令（如 lattice、create_box、create_atoms、mass），并插入到合适的步骤中（优先初始化模块）
    def _inject_lattice_commands(self, steps: List[Step], material: str, replacers: Dict[str, str]) -> None:
        # Build mat_info: Neo4j primary, MAP fallback, universal default
        mat_info = self._build_material_info_from_kg(material)
        if not mat_info:
            mat_info = self.MATERIAL_POTENTIAL_MAP.get(material, {})
        if not mat_info:
            # Universal fallback: generic LJ
            logging.warning(
                "Material '%s' not in Neo4j or MAP. Using generic LJ defaults for lattice.",
                material
            )
            mat_info = {
                "lattice": "fcc 4.05",
                "mass": 1.0,
                "atom_types": 1,
            }
        lattice_str = mat_info.get("lattice", "fcc 4.05")
        atom_types = mat_info.get("atom_types", 1)
        masses = mat_info.get("masses", {1: mat_info.get("mass", 1.0)})
        lattice_cmds = [
            f"lattice {lattice_str}",
            "boundary p p p",
            "region box block 0 4 0 4 0 4 units lattice",
            f"create_box {atom_types} box",
        ]
        if atom_types == 1:
            lattice_cmds.append("create_atoms 1 box")
            for typ, mass_val in sorted(masses.items()):
                lattice_cmds.append(f"mass {typ} {mass_val}")
        else:
            for typ in range(1, atom_types + 1):
                lattice_cmds.append(f"create_atoms {typ} box basis {typ} {typ}")
            for typ, mass_val in sorted(masses.items()):
                lattice_cmds.append(f"mass {typ} {mass_val}")


        # Molecular materials (have bond_style): use read_data instead of lattice
        if mat_info.get("bond_style"):
            data_file = mat_info.get("data_file", "data." + material.lower())
            lattice_cmds = [
                f"# Molecular system: using read_data from {data_file}",
                f"read_data {data_file}",
            ]
            # Add mass commands for each atom type
            for typ, mass_val in sorted(masses.items()):
                lattice_cmds.append(f"mass {typ} {mass_val}")

        init_step = None
        for step in steps:
            if step.module == "module1_初始化与建模" or "初始化" in step.module:
                init_step = step
                break
        if init_step:
            init_step.commands = [c for c in init_step.commands if "read_data" not in c]
            insert_pos = 0
            for i, cmd in enumerate(init_step.commands):
                if cmd.startswith("units") or cmd.startswith("atom_style"):
                    insert_pos = i + 1
            init_step.commands[insert_pos:insert_pos] = lattice_cmds
        else:
            new_step = Step(
                module="module1_初始化与建模",
                title="自动生成晶格结构",
                commands=["units ${UNITS}", "atom_style ${ATOM_STYLE}"] + lattice_cmds,
                parameters={},
                rationale="系统自动生成晶格，无需外部数据文件",
            )
            steps.insert(0, new_step)
    # 自动添加 neighbor 设置和初始速度（若缺失），确保生成的脚本具有基本的运行条件，避免因缺少关键命令而无法执行
    def _inject_neighbor_and_velocity(self, steps: List[Step], replacers: Dict[str, str]) -> None:
        """添加 neighbor 设置和初始速度（若缺失）"""
        all_cmds = [cmd for step in steps for cmd in step.commands]

        if not any("neighbor" in cmd for cmd in all_cmds):
            force_step = None
            for step in steps:
                if "力场" in step.module or "pair_style" in " ".join(step.commands):
                    force_step = step
                    break
            if force_step:
                force_step.commands.extend(["neighbor 2.0 bin", "neigh_modify every 1 delay 0 check yes"])

        if not any("velocity" in cmd for cmd in all_cmds):
            control_step = None
            for step in steps:
                if "模拟过程控制" in step.module or "fix" in " ".join(step.commands):
                    control_step = step
                    break
            if control_step:
                t_start = replacers.get("${T_START}", "300")
                velocity_cmd = f"velocity all create {t_start} {RuleEngine._VELOCITY_SEED} dist gaussian"
                for i, cmd in enumerate(control_step.commands):
                    if cmd.startswith("run"):
                        control_step.commands.insert(i, velocity_cmd)
                        break
                else:
                    control_step.commands.append(velocity_cmd)
    # 渲染最终的脚本模板，添加注释和模块划分，使其不仅可直接运行，还具有较好的可读性和结构化，方便用户理解每部分的作用
    def _render_script_template(self, steps: List[Step]) -> str:
        lines = ["# === Auto-generated LAMMPS input (fully runnable) ==="]
        lines.append("# Generated by reasoning_engine with fill_examples=True.")
        lines.append("")
        for s in steps:
            lines.append(f"# --- {s.module} | {s.title} ---")
            if s.rationale:
                lines.append(f"# Rationale: {s.rationale}")
            for c in s.commands:
                lines.append(c)
            lines.append("")
        return "\n".join(lines).strip() + "\n"


    def _build_material_info_from_kg(self, material: str) -> Dict[str, Any]:
        """Build material_info dict from Neo4j Potential + Parameter properties."""
        info: Dict[str, Any] = {}

        # 1. From Potential nodes
        pot = self.kg.get_potential_details(material)
        for key in ["pair_style", "pair_coeff", "kspace_style",
                     "bond_style", "bond_coeff", "angle_style", "angle_coeff"]:
            if key in pot and pot[key]:
                info[key] = pot[key]
        # units from potential (for compatibility)
        if "units" in pot and pot["units"]:
            info["units"] = pot["units"]

        # 2. From Parameter nodes
        params = self.kg.get_parameter_details(material)
        for key in ["units", "atom_style", "lattice", "mass",
                     "atom_types", "data_file"]:
            if key in params and params[key]:
                val = params[key]
                # Try numeric conversion for mass/atom_types
                if key in ("mass", "atom_types"):
                    try:
                        info[key] = float(val) if "." in str(val) else int(val)
                    except (ValueError, TypeError):
                        info[key] = val
                else:
                    info[key] = val

        # Parse param_overrides as JSON if present
        if "param_overrides" in params and params["param_overrides"]:
            try:
                info["param_overrides"] = json.loads(params["param_overrides"])
            except Exception:
                pass

        return info

    def recommend(
        self,
        material: str,
        simulation_objective: str,
        ensemble: str,
        fill_examples: bool = False,
    ) -> Recommendation:
        # 1. 规范化输入并查询KG获取基础数据（势函数、参数、规则等），为后续推理提供全面的信息支持
        mat = self._material_display(material)
        obj = (simulation_objective or "").strip() or "Equilibration"
        ens = self._norm_ensemble(ensemble)
        # 2. 获取材料相关的势函数和参数（Neo4j primary source），并结合内置MAP默认库进行多级回退，构建完整的材料信息字典，为生成脚本提供详细的参数支持
        potentials = self.kg.get_material_potentials(mat)
        required_params = self.kg.get_material_required_params(mat)

        units = "metal"
        atom_style = "atomic"
        for p in required_params:
            low = p.lower().strip()
            if low.startswith("units "):
                units = p.split(" ", 1)[1].strip()
            if low.startswith("atom_style "):
                atom_style = p.split(" ", 1)[1].strip()

        # 3.构建材料信息（多层合并）
        kg_info = self._build_material_info_from_kg(mat)
        map_info = self.MATERIAL_POTENTIAL_MAP.get(mat, {})
        # Merge: MAP provides defaults, Neo4j overrides
        material_info = {**map_info, **kg_info}
        if material_info:
            units = material_info.get("units", units)
            atom_style = material_info.get("atom_style", atom_style)
            pair_style = material_info.get("pair_style", "")
            pair_coeff = material_info.get("pair_coeff", "")
        else:
            # 通用回退：如果KG和MAP都没有，使用通用LJ默认值，并记录日志警告，提示用户可能需要补充KG数据以获得更准确的推荐
            logging.warning(
                "Material '%s' not in Neo4j or MATERIAL_POTENTIAL_MAP. Using generic LJ defaults.", mat
            )
            material_info = {
                "pair_style": "eam",
                "pair_coeff": "* * " + mat + ".eam",
                "units": "metal",
                "atom_style": "atomic",
                "lattice": "fcc 4.05",
                "mass": 1.0,
                "atom_types": 1,
            }
            units = material_info["units"]
            atom_style = material_info["atom_style"]
            pair_style = material_info["pair_style"]
            pair_coeff = material_info["pair_coeff"]

        potential = potentials[0] if potentials else "Lennard-Jones"
        # 获取系综参数并应用材料覆盖
        ens_params = dict(self.ENSEMBLE_PARAM_MAP.get(ens, self.ENSEMBLE_PARAM_MAP["NVT"]))
        # Apply material-specific parameter overrides (e.g. water gentler defaults)
        for k, v in material_info.get("param_overrides", {}).items():
            ens_params[k] = v

        # 构建占位词替换字典
        replacers = {
            "${UNITS}": units,
            "${ATOM_STYLE}": atom_style,
            "${TIMESTEP}": str(ens_params.get("timestep", "0.001")),
            "${T_START}": str(ens_params.get("t_start", "300")),
            "${T_STOP}": str(ens_params.get("t_stop", "300")),
            "${TDAMP}": str(ens_params.get("tdamp", "100")),
            "${NSTEPS}": str(ens_params.get("nsteps", "10000")),
            "${THERMO_EVERY}": str(ens_params.get("thermo_every", "100")),
            "${LOG_FILE}": self.OUTPUT_PARAMS["log_file"],
            "${DUMP_EVERY}": str(self.OUTPUT_PARAMS["dump_every"]),
            "${DUMP_FILE}": self.OUTPUT_PARAMS["dump_file"].format(material=mat, ensemble=ens),
            "${PAIR_STYLE}": pair_style if pair_style else "# pair_style not set",
            "${PAIR_COEFF}": pair_coeff if pair_coeff else "# pair_coeff not set",
            "${KSPACE_STYLE}": material_info.get("kspace_style", "# kspace_style not set"),
            "${BOND_STYLE}": material_info.get("bond_style", "# bond_style not set"),
            "${BOND_COEFF}": material_info.get("bond_coeff", "# bond_coeff not set"),
            "${ANGLE_STYLE}": material_info.get("angle_style", "# angle_style not set"),
            "${ANGLE_COEFF}": material_info.get("angle_coeff", "# angle_coeff not set"),
        }

        if ens == "NPT":
            replacers["${P_START}"] = str(ens_params.get("p_start", "0.0"))
            replacers["${P_STOP}"] = str(ens_params.get("p_stop", "0.0"))
            replacers["${PDAMP}"] = str(ens_params.get("pdamp", "1000"))

        replacers["${VELOCITY_SEED}"] = str(RuleEngine._VELOCITY_SEED)
        # 从知识图谱规则出发构建步骤列表（Neo4j primary source），并记录触发的规则，为推荐结果提供结构化的步骤指导和证据支持
        steps: List[Step] = []
        fired_rules: List[str] = []

        kg_rules = self.kg.get_rules_for_ensemble(ens)
        used_graph_steps = False
        if kg_rules:
            rule = kg_rules[0]
            fired_rules.append(rule.get("name") or "")
            step_defs = self.kg.get_steps_for_rule(rule.get("name") or "")
            if step_defs:
                used_graph_steps = True
                for sd in step_defs:
                    try:
                        commands = json.loads(sd.get("commands_json") or "[]")
                    except Exception:
                        logging.warning("Failed to parse commands_json for step %s", sd.get("step_id"))
                        commands = []
                    try:
                        placeholders = json.loads(sd.get("placeholders_json") or "{}")
                    except Exception:
                        logging.warning("Failed to parse placeholders_json for step %s", sd.get("step_id"))
                        placeholders = {}

                    steps.append(
                        Step(
                            module=sd.get("step_module") or "module3_模拟过程控制",
                            title=sd.get("step_name") or sd.get("step_id") or "Step",
                            commands=[c for c in commands if isinstance(c, str)],
                            parameters={k: v for k, v in placeholders.items()} if isinstance(placeholders, dict) else {},
                            rationale=f"Fired rule: {rule.get('name')} ({ens})",
                        )
                    )
            # Replace hardcoded pair_style/pair_coeff in graph steps with material-correct values
            for step in steps:
                new_cmds = []
                for cmd in step.commands:
                    if cmd.strip().startswith("pair_style "):
                        new_cmds.append(f"pair_style {pair_style}")
                    elif cmd.strip().startswith("pair_coeff "):
                        new_cmds.append(f"pair_coeff {pair_coeff}")
                    else:
                        new_cmds.append(cmd)
                step.commands = new_cmds
        # 7. 知识图谱无步骤时使用内置默认步骤
        if not used_graph_steps:
            steps = [
                Step(
                    module="module1_初始化与建模",
                    title="初始化与建模",
                    commands=[
                        "units ${UNITS}",
                        "atom_style ${ATOM_STYLE}",
                    ],
                    parameters={},
                    rationale="设置单位制与原子风格，自动生成晶格结构",
                ),
                Step(
                    module="module2_力场设置",
                    title="选择势函数与系数",
                    commands=[
                        f"# Recommended potential family for {mat}: {potential}",
                        "pair_style ${PAIR_STYLE}",
                        "pair_coeff ${PAIR_COEFF}",
                        *(["kspace_style ${KSPACE_STYLE}"] if material_info.get("kspace_style") else []),
                        *(["bond_style ${BOND_STYLE}"] if material_info.get("bond_style") else []),
                        *(["bond_coeff ${BOND_COEFF}"] if material_info.get("bond_coeff") else []),
                        *(["angle_style ${ANGLE_STYLE}"] if material_info.get("angle_style") else []),
                        *(["angle_coeff ${ANGLE_COEFF}"] if material_info.get("angle_coeff") else []),
                    ],
                    parameters={},
                    rationale="材料→势函数规则匹配",
                ),
                Step(
                    module="module4_分析与输出",
                    title="输出与后处理",
                    commands=[
                        "log ${LOG_FILE}",
                        "dump 1 all custom ${DUMP_EVERY} ${DUMP_FILE} id type x y z",
                        "dump_modify 1 sort id",
                    ],
                    parameters={},
                    rationale="输出轨迹文件用于可视化",
                ),
                Step(
                    module="module3_模拟过程控制",
                    title=f"系综选择与控温控压（{ens}）",
                    commands=[
                        "timestep ${TIMESTEP}",
                        ens_params["fix_line"],
                        "thermo ${THERMO_EVERY}",
                        "thermo_style custom step temp press pe ke etotal",
                        "velocity all create 300 ${VELOCITY_SEED} dist gaussian",
                        "run ${NSTEPS}",
                    ],
                    parameters={},
                    rationale=ens_params["rationale"],
                ),
            ]
        # 8. 填充示例值并自动注入必要命令
        if fill_examples:
            self._fill_example_values(steps, replacers)
            self._inject_lattice_commands(steps, mat, replacers)
            self._inject_neighbor_and_velocity(steps, replacers)

        script = self._render_script_template(steps)

        evidence = {
            "material_potentials": potentials,
            "material_required_params": required_params,
            "fired_rules": fired_rules,
            "used_material_map": mat in self.MATERIAL_POTENTIAL_MAP,
        }

        return Recommendation(
            material=mat,
            simulation_objective=obj,
            ensemble=ens,
            steps=steps,
            script_template=script,
            evidence=evidence,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="LAMMPS KG rule-based reasoning engine (Neo4j-backed).")
    parser.add_argument("--material", default="Al", help="Material name, e.g., Al, Cu, Si, Ar, NaCl")
    parser.add_argument("--objective", default="Equilibration", help="Simulation objective")
    parser.add_argument("--ensemble", default="NVT", help="Ensemble: NVT/NPT/NVE")
    parser.add_argument("--out", default="", help="Optional: write script template to this file path")
    parser.add_argument("--neo4j-uri", default=os.getenv("NEO4J_URI", "bolt://localhost:7687"))
    parser.add_argument("--neo4j-user", default=os.getenv("NEO4J_USER", "neo4j"))
    parser.add_argument("--neo4j-password", default=os.getenv("NEO4J_PASSWORD", ""))
    parser.add_argument(
        "--fill-examples",
        action="store_true",
        help="用示例值替换占位符，生成可直接尝试的脚本（建议仅用于演示）",
    )
    args = parser.parse_args()

    if not args.neo4j_password:
        raise RuntimeError("未配置 NEO4J_PASSWORD（环境变量或 --neo4j-password）。")

    kg = Neo4jKG(args.neo4j_uri, args.neo4j_user, args.neo4j_password)
    try:
        engine = RuleEngine(kg)
        rec = engine.recommend(
            args.material,
            args.objective,
            args.ensemble,
            fill_examples=args.fill_examples,
        )

        print("=== Recommendation ===")
        print(f"Material: {rec.material}")
        print(f"Objective: {rec.simulation_objective}")
        print(f"Ensemble: {rec.ensemble}")
        print("")

        print("=== Evidence (from KG) ===")
        print(f"Potentials: {rec.evidence.get('material_potentials')}")
        print(f"Required params: {rec.evidence.get('material_required_params')}")
        print("")

        print("=== Steps ===")
        for i, s in enumerate(rec.steps, 1):
            print(f"{i}. [{s.module}] {s.title}")
            for c in s.commands:
                print(f"   - {c}")
        print("")

        print("=== Script Template ===")
        print(rec.script_template)

        if args.out:
            out_path = args.out
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(rec.script_template)
            print(f"[OK] Script written to: {out_path}")
    finally:
        kg.close()


if __name__ == "__main__":
    main()
