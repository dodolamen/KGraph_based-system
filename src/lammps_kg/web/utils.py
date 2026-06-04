# Shared utilities for web views — extracted from original streamlit_app.py
import os, json, re, glob
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st
# session 安全状态访问/设置，防止在非 Streamlit 环境中出错
def ss_get(key, default=None):
    try:
        return st.session_state.get(key, default)
    except Exception:
        return default

def ss_set(key, value):
    try:
        st.session_state[key] = value
    except Exception as e:
        pass

def safe_lower(x):
    return str(x or "").lower()

def auto_fill_parameters(script, context=None):
    defaults = {"temperature": "300", "pressure": "1.0", "timestep": "0.001", "run_steps": "10000"}
    if context:
        defaults.update(context)
    return re.sub(r"<(.*?)>", lambda m: defaults.get(m.group(1), "1.0"), script)

def filter_df(df, column, keyword, case=False):
    if not keyword.strip() or column not in df.columns:
        return df
    return df[df[column].astype(str).str.contains(keyword.strip(), case=case, na=False)]
# 下载按钮：将 DataFrame 转为 CSV 并提供下载链接
def df_download_button(df, filename, label="Download CSV"):
    if df is None or df.empty:
        return
    try:
        st.download_button(label, df.to_csv(index=False).encode("utf-8"), file_name=filename, mime="text/csv")
    except Exception as e:
        st.warning(f"Download failed: {e}")

def get_material_list(driver=None):
    names = []
    if driver:
        try:
            with driver.session() as sess:
                for r in sess.run("MATCH (m:Material) RETURN m.name AS name"):
                    if r.get("name"):
                        names.append(r["name"])
        except Exception:
            pass
    try:
        if os.path.isfile("materials_seed.json"):
            with open("materials_seed.json", "r", encoding="utf-8") as f:
                seed = json.load(f)
            names.extend(m.get("name") for m in (seed.get("materials") or []) if m.get("name"))
    except Exception:
        pass
    uniq = sorted(set(names))
    return uniq if uniq else ["Al"]

def parse_lammps_dump_safe(dump_file, max_atoms=3000):
    atoms = []
    try:
        with open(dump_file, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
        last_start = 0
        for i, line in enumerate(lines):
            if line.startswith("ITEM: ATOMS"):
                last_start = i + 1
        if last_start == 0:
            return atoms
        frame_atoms = []
        for line in lines[last_start:]:
            line = line.strip()
            if not line or line.startswith("ITEM:"):
                break
            parts = line.split()
            if len(parts) >= 5:
                try:
                    frame_atoms.append((parts[1], float(parts[2]), float(parts[3]), float(parts[4])))
                except (ValueError, IndexError):
                    continue
        total = len(frame_atoms)
        step = max(1, total // max_atoms) if total > max_atoms else 1
        for idx in range(0, total, step):
            if len(atoms) >= max_atoms:
                break
            at, x, y, z = frame_atoms[idx]
            atoms.append(f"{at} {x:.3f} {y:.3f} {z:.3f}")
        atoms._total_original = total
        atoms._is_sampled = total > max_atoms
    except Exception:
        pass
    return atoms

def render_lammps_dump_ultimate(dump_file, width=600, height=400, max_atoms=3000, material=None):
    if not os.path.exists(dump_file):
        st.error(f"File not found: {dump_file}")
        return
    atoms = parse_lammps_dump_safe(dump_file, max_atoms=max_atoms)
    total = getattr(atoms, "_total_original", len(atoms))
    sampled = getattr(atoms, "_is_sampled", False)
    if not atoms:
        st.warning("No atoms found")
        return
    xyz = f"{len(atoms)}\nDump\n" + "\n".join(atoms)
    if sampled:
        st.info(f"Atoms: {total} -> sampled {len(atoms)} (max {max_atoms})")
    else:
        st.caption(f"{len(atoms)} atoms")
    try:
        import py3Dmol

        MATERIAL_COLORS = {
            "Al": "#42a5f5", "Cu": "#ef6c00", "Fe": "#9e9e9e",
            "Ni": "#66bb6a", "Au": "#ffd54f", "Ag": "#b0bec5",
            "Pt": "#e0e0e0", "W": "#78909c", "Mo": "#8d6e63",
            "Co": "#5c6bc0", "Ti": "#b0bec5", "Cr": "#78909c",
            "Zn": "#90a4ae", "Mg": "#66bb6a", "Pb": "#546e7a",
            "Ta": "#8d6e63", "V": "#78909c", "Ar": "#26c6da",
            "Si": "#8d6e63", "C": "#424242",
        }
        color = MATERIAL_COLORS.get(material, "#42a5f5") if material else None

        view = py3Dmol.view(width=width, height=height)
        view.addModel(xyz, "xyz")

        if color:
            view.setStyle({"sphere": {"radius": 0.45, "color": color, "opacity": 0.9},
                           "stick": {"radius": 0.15, "color": color, "opacity": 0.5}})
        else:
            if len(atoms) > 1000:
                view.setStyle({"sphere": {"radius": 0.3, "scale": 0.8}})
            elif len(atoms) > 200:
                view.setStyle({"sphere": {"radius": 0.4}, "stick": {"radius": 0.15}})
            else:
                view.setStyle({"sphere": {"radius": 0.5}, "stick": {"radius": 0.2}})

        view.setBackgroundColor("#0d1117")
        view.zoomTo()
        st.components.v1.html(view._make_html(), height=height + 20)
    except ImportError:
        st.info("py3Dmol not installed: pip install py3Dmol")
    except Exception as e:
        st.error(f"Render failed: {e}")

def build_reasoning_graph(result, material="", ensemble="", objective=""):
    """Build a detailed reasoning graph from a Recommendation result.

    Returns a networkx DiGraph with nodes colored by type:
    - Purple: user inputs (material, ensemble, objective)
    - Orange: rule steps
    - Green: LAMMPS commands
    - Blue: parameters
    """
    import networkx as nx
    import re

    G = nx.DiGraph()

    # ── Input nodes (larger, prominent) ──
    if material:
        G.add_node("input_material", label=f"📦 {material}", group="input",
                   color="#7c3aed", size=38, shape="dot",
                   title=f"Target Material: {material}")
    if ensemble:
        G.add_node("input_ensemble", label=f"⚙️ {ensemble}", group="input",
                   color="#7c3aed", size=34, shape="dot",
                   title=f"Ensemble: {ensemble}")
    if objective:
        G.add_node("input_obj", label=f"🎯 {objective}", group="input",
                   color="#7c3aed", size=30, shape="dot",
                   title=f"Objective: {objective}")

    # ── Step nodes with expanded detail ──
    steps = getattr(result, "steps", [])
    for si, step in enumerate(steps):
        step_id = f"step_{si}"
        step_title = getattr(step, "title", f"Step {si+1}")
        module = getattr(step, "module", "")
        module_label = f" [{module}]" if module else ""

        G.add_node(step_id, label=f"📋 {step_title}{module_label}",
                   group="step", color="#f59e0b", size=32, shape="star",
                   title=f"Step {si+1}: {step_title}")

        # Connect sequential steps
        if si > 0:
            G.add_edge(f"step_{si-1}", step_id, title="→", width=3, color={"color": "#94a3b8"})
        elif material:
            G.add_edge("input_material", step_id, title="triggers", width=3, color={"color": "#7c3aed"})

        if ensemble and si == 2:
            G.add_edge("input_ensemble", step_id, title="determines", width=2, color={"color": "#7c3aed"}, dashes=True)

        # Extract commands as child nodes
        cmds = getattr(step, "commands", [])
        for ci, cmd in enumerate(cmds):
            cmd_id = f"cmd_{si}_{ci}"
            label = cmd[:60] + "..." if len(cmd) > 60 else cmd
            G.add_node(cmd_id, label=label, group="command",
                       color="#10b981", size=18, shape="box",
                       title=f"Command: {cmd}", font={"size": 14})
            G.add_edge(step_id, cmd_id, title="produces", width=2, color={"color": "#10b981"})

        # Add rationale as sub-node
        rationale = getattr(step, "rationale", "")
        if rationale:
            rid = f"rationale_{si}"
            G.add_node(rid, label=f"💡 {rationale[:70]}",
                       group="rationale", color="#64748b", size=12, shape="text",
                       title=rationale, font={"size": 11})
            G.add_edge(step_id, rid, title="reason", width=1, color={"color": "#94a3b8"}, dashes=True)

    return G