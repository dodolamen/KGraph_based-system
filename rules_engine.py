"""
轻量级规则引擎（兼容原有 streamlit_app 接口）。

提供三个入口：
- infer(material, goal, driver=None)
- validate_with_kg(commands_text: str)
- recommend_with_kg(commands_text: str, max_suggest: int = 5)

当前实现：
- infer：基于 rules.json 的简单条件匹配，返回推荐的势函数/命令列表。
- validate_with_kg / recommend_with_kg：做“软”检查与提示，不依赖 Neo4j/structured_kg，
  以免因为缺少文件/连接让前端崩溃。你后续可以在这里接入真正的 KG 逻辑。
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List


RULES_PATH = os.path.join(os.path.dirname(__file__), "rules.json")


def _load_rules() -> List[Dict[str, Any]]:
    if not os.path.isfile(RULES_PATH):
        return []
    try:
        with open(RULES_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


RULES = _load_rules()


def _match_condition(cond: Dict[str, Any], ctx: Dict[str, Any]) -> bool:
    ctype = (cond.get("type") or "").lower()
    field = cond.get("field") or ""
    value = cond.get("value")
    text = str(ctx.get(field, "")).lower()

    if ctype == "always":
        return True
    if ctype == "contains" and isinstance(value, str):
        return value.lower() in text
    if ctype == "any_contains" and isinstance(value, list):
        return any(str(v).lower() in text for v in value)
    return False


def infer(material: str, goal: str = "", driver: Any | None = None) -> Dict[str, Any]:
    """
    基于 rules.json 做简单推荐。

    返回结构示例：
    {
      "material": "...",
      "goal": "...",
      "potentials": [...],
      "commands": [...],
      "notes": [...]
    }
    """
    ctx = {"material": (material or "").strip().lower(), "goal": (goal or "").strip().lower()}
    pots: List[str] = []
    cmds: List[str] = []
    notes: List[str] = []

    for rule in RULES:
        cond = rule.get("condition") or {}
        is_always = (cond.get("type") or "").lower() == "always"
        if _match_condition(cond, ctx):
            # “always” 仅在没有其他规则命中时作为兜底，避免所有材料都得到相同的 LJ 推荐
            if is_always and (pots or cmds):
                continue
            action = rule.get("action") or {}
            for p in action.get("potentials") or []:
                if p not in pots:
                    pots.append(p)
            for c in action.get("commands") or []:
                if c not in cmds:
                    cmds.append(c)
            note = action.get("note")
            if note:
                notes.append(str(note))

    return {
        "material": material,
        "goal": goal,
        "potentials": pots,
        "commands": cmds,
        "notes": notes,
        "source": "rules.json",
    }


def validate_with_kg(commands_text: str) -> Dict[str, Any]:
    """
    轻量级“依赖校验”占位实现。

    为了不让前端报错，这里只做非常简单的字符串判断：
    - 如果存在 run 但没有 thermo，则提示“建议加 thermo 监控输出”
    - 其他情况返回通过
    """
    text = (commands_text or "").lower()
    missing: List[Dict[str, str]] = []

    if "run" in text and "thermo" not in text:
        missing.append(
            {
                "command": "thermo",
                "required_by": "run",
                "message": "存在 run 但未设置 thermo，建议添加 thermo 以便监控能量/温度。",
            }
        )

    return {
        "source": "simple_string_check",
        "missing": missing,
    }


def recommend_with_kg(commands_text: str, max_suggest: int = 5) -> List[Dict[str, str]]:
    """
    轻量级“下一步推荐”占位实现。

    仅根据已有命令做一些常识性建议：
    - 没有 run → 建议加 run
    - 有 run 但没 dump → 建议加 dump
    - 有 fix nvt/npt 但没 thermo_style custom → 建议加 thermo_style custom
    """
    text = (commands_text or "").lower()
    suggestions: List[Dict[str, str]] = []

    def add(cmd: str, reason: str) -> None:
        if len(suggestions) < max_suggest:
            suggestions.append({"command": cmd, "reason": reason})

    if "run" not in text:
        add("run ${NSTEPS}", "尚未发现 run 命令，通常需要指定运行步数。")

    if "run" in text and "dump" not in text:
        add("dump 1 all custom ${DUMP_EVERY} ${DUMP_FILE} id type x y z", "存在 run 但未设置 dump，建议输出轨迹便于分析。")

    if ("fix nvt" in text or "fix npt" in text) and "thermo_style custom" not in text:
        add("thermo_style custom step temp press pe ke etotal", "使用恒温/恒压系综时，通常会自定义 thermo_style 监控更多物理量。")

    return suggestions

