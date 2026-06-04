# ============================================================
# Shared Constants — single source of truth for all modules
# ============================================================

# ── Module definitions ──────────────────────────────────────
MODULE_NAMES = [
    "初始化与建模",
    "力场设置",
    "模拟过程控制",
    "分析与输出",
]

MODULE_KEYWORDS = {
    "初始化与建模": [
        "read_data", "atom_style", "boundary", "create_atoms", "create_box",
        "topology", "bonds", "angles", "dihedrals", "impropers", "mass",
        "lattice", "region", "group", "set", "special_bonds", "delete_bonds"
    ],
    "力场设置": [
        "pair_style", "bond_style", "angle_style", "dihedral_style",
        "pair_coeff", "bond_coeff", "potential", "Stillinger-Weber",
        "Lennard-Jones", "Tersoff", "ZBL", "hybrid"
    ],
    "模拟过程控制": [
        "fix", "nvt", "npt", "nve", "timestep", "velocity", "langevin",
        "thermostat", "barostat", "ensemble", "minimize", "run", "thermo"
    ],
    "分析与输出": [
        "dump", "compute", "thermo", "write_data", "write_dump", "print",
        "variable", "plot", "ave/time", "correlate", "msd", "vacf"
    ],
}

# ── Entity classes ──────────────────────────────────────────
ENTITY_CLASSES = [
    "LAMMPS_Command",
    "Parameter",
    "Ensemble",
    "Potential",
    "Package",
    "Module",
    "SimulationObjective",
    "Material",
    "Relationship",
]

# ── Schema ground truth (for evaluation) ────────────────────
SCHEMA_COMMANDS = {
    "units","atom_style","boundary","lattice","region","dimension",
    "create_box","create_atoms","read_data","read_restart","mass",
    "replicate","delete_atoms","group","set","change_box","displace_atoms",
    "velocity","reset_timestep","pair_style","pair_coeff","pair_modify",
    "pair_write","bond_style","bond_coeff","angle_style","angle_coeff",
    "dihedral_style","dihedral_coeff","improper_style","improper_coeff",
    "kspace_style","kspace_modify","dielectric","special_bonds",
    "fix","fix nvt","fix npt","fix nve","fix nph","fix langevin",
    "fix deform","unfix","fix_modify","compute","compute temp",
    "compute pressure","thermo","thermo_style","thermo_modify",
    "run","run_style","minimize","min_style","dump","dump_modify",
    "undump","dump image","restart","write_restart","write_data",
    "rerun","variable","equal","echo","log","label","jump","next",
    "include","shell","if","print","quit","processors","newton",
    "comm_style","neighbor","neigh_modify"
}

SCHEMA_POTENTIALS = {
    "lennard-jones","lj","lj126","lj96","eam","eam/alloy","eam/fs",
    "meam","stillinger-weber","sw","tersoff","rebo","airebo","comb",
    "comb3","reaxff","buckingham","coulomb","morse","born-mayer-huggins",
    "harmonic","tip3p","spc","dreiding","opls","amber","charmm","compass"
}

SCHEMA_MATERIALS = {
    "al","cu","si","fe","ar","water","tio2","mg","ti","ni"
}

SCHEMA_ENSEMBLES = {
    "nvt","npt","nve","nph","canonical","isothermal-isobaric","microcanonical"
}

# ── Noise filter blacklist ──────────────────────────────────
NOISE_BLACKLIST = [
    "misc", "misc.", "none", "n/a", "na", "tbd", "...",
    "etc", "etc.", "unknown", "other", "others", "-", "*", "?"
]

# ── Allowed relation types ──────────────────────────────────
ALLOWED_RELATIONS = [
    "belongs_to_module", "requires", "has_parameter", "part_of",
    "used_with", "controls", "has_step", "leads_to"
]
