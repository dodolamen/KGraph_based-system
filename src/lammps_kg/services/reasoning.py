# ============================================================
# Reasoning Service — rule-based script generation logic
# ============================================================
from typing import List, Optional

from ..common.types import Step, Recommendation
from ..common.logging import get_logger
from ..data.neo4j_repo import Neo4jRepository
from ..data.file_repo import FileRepository

logger = get_logger("services.reasoning")


class ReasoningService:
    """Core reasoning and script generation service.

    Orchestrates: material lookup -> potential matching -> rule chain ->
    step template assembly -> LAMMPS script generation.
    """

    def __init__(
        self,
        neo4j_repo: Optional[Neo4jRepository] = None,
        file_repo: Optional[FileRepository] = None,
    ):
        self._neo4j = neo4j_repo or Neo4jRepository()
        self._file = file_repo or FileRepository()

    def recommend(
        self,
        material: str,
        ensemble: str,
        objective: str = "Equilibration",
    ) -> Recommendation:
        """Generate a full recommendation for a given material/ensemble/objective.

        Args:
            material: Target material (e.g., 'Al', 'Cu', 'Si')
            ensemble: Statistical ensemble (e.g., 'NVT', 'NPT', 'NVE')
            objective: Simulation objective description

        Returns:
            Recommendation with steps and script template
        """
        logger.info(f"Generating recommendation: material={material}, ensemble={ensemble}, objective={objective}")

        steps: List[Step] = []

        # Step 1: Initialization
        steps.append(Step(
            module="初始化与建模",
            title="System Setup",
            commands=["units metal", "dimension 3", "boundary p p p"],
            parameters={},
            rationale="Set physical units and simulation box"
        ))

        # Step 2: Material-specific
        material_lower = material.lower()
        potentials = self._get_potentials(material_lower)
        if potentials:
            pot_commands = [f"pair_style {p}" for p in potentials[:2]]
            steps.append(Step(
                module="力场设置",
                title=f"Potential for {material}",
                commands=pot_commands,
                parameters={"material": material},
                rationale=f"Recommended interatomic potential for {material}"
            ))

        # Step 3: Ensemble setup
        ensemble_lower = ensemble.lower()
        ensemble_commands = self._get_ensemble_commands(ensemble_lower)
        steps.append(Step(
            module="模拟过程控制",
            title=f"{ensemble.upper()} Ensemble",
            commands=ensemble_commands,
            parameters={"ensemble": ensemble},
            rationale=f"Thermostat/barostat settings for {ensemble.upper()} ensemble"
        ))

        # Step 4: Run & output
        steps.append(Step(
            module="分析与输出",
            title="Run & Analysis",
            commands=[
                "thermo 100",
                "thermo_style custom step temp press pe ke etotal",
                "dump mydump all custom 1000 dump.lammpstrj id type x y z",
                "run 50000",
            ],
            parameters={},
            rationale="Output thermodynamics and trajectory"
        ))

        # Generate script from steps
        script = self._generate_script(steps, material, ensemble)

        return Recommendation(
            material=material,
            simulation_objective=objective,
            ensemble=ensemble,
            steps=steps,
            script_template=script,
        )

    def _get_potentials(self, material: str) -> List[str]:
        """Look up potentials for a material."""
        # Try Neo4j first
        try:
            results = self._neo4j.get_potentials_by_material(material)
            if results:
                return [r.get("text", "") for r in results if r.get("text")]
        except Exception:
            pass

        # Fallback to rules.json
        rules = self._file.load_rules()
        for rule in rules:
            if isinstance(rule, dict) and rule.get("material", "").lower() == material:
                pots = rule.get("potentials", [])
                return pots if isinstance(pots, list) else [pots]

        # Hard-coded fallback
        fallbacks = {
            "al": ["eam", "eam/alloy"],
            "cu": ["eam", "eam/alloy"],
            "fe": ["eam", "eam/fs"],
            "ni": ["eam", "eam/alloy"],
            "si": ["stillinger-weber", "sw", "tersoff"],
            "ar": ["lj", "lennard-jones"],
            "water": ["tip3p", "spc"],
        }
        return fallbacks.get(material, ["eam"])

    def _get_ensemble_commands(self, ensemble: str) -> List[str]:
        """Generate ensemble-specific commands."""
        templates = {
            "nvt": ["fix mynvt all nvt temp 300.0 300.0 100.0"],
            "npt": ["fix mynpt all npt temp 300.0 300.0 100.0 iso 1.0 1.0 1000.0"],
            "nve": ["fix mynve all nve"],
            "nph": ["fix mynph all nph iso 1.0 1.0 1000.0"],
        }
        return templates.get(ensemble.lower(), [f"fix my{ensemble} all {ensemble}"])

    def _generate_script(self, steps: List[Step], material: str, ensemble: str) -> str:
        """Assemble steps into a complete LAMMPS input script."""
        lines = [
            f"# LAMMPS input script — auto-generated by LAMMPS KG",
            f"# Material: {material}  |  Ensemble: {ensemble}",
            f"",
        ]
        for step in steps:
            lines.append(f"# ── {step.title} ──")
            if step.rationale:
                lines.append(f"# {step.rationale}")
            lines.extend(step.commands)
            lines.append("")
        return "\n".join(lines)
