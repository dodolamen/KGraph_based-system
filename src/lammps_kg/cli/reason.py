"""CLI: Rule Reasoning & Script Generation"""
import argparse, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))


def main():
    parser = argparse.ArgumentParser(description="LAMMPS KG — Rule reasoning and script generation")
    parser.add_argument("--material", default="Al", help="Target material")
    parser.add_argument("--ensemble", default="NVT", help="Ensemble (NVT/NPT/NVE)")
    parser.add_argument("--objective", default="Equilibration", help="Simulation objective")
    parser.add_argument("--out", default="in.auto.lammps", help="Output script path")

    args = parser.parse_args()

    from lammps_kg.services.reasoning import ReasoningService

    svc = ReasoningService()
    result = svc.recommend(args.material, args.ensemble, args.objective)

    print(f"Material: {result.material}")
    print(f"Ensemble: {result.ensemble}")
    print(f"Steps: {len(result.steps)}")
    for i, step in enumerate(result.steps, 1):
        print(f"  {i}. {step.title} ({len(step.commands)} commands)")

    with open(args.out, "w", encoding="utf-8") as f:
        f.write(result.script_template)
    print(f"\nScript saved to: {args.out}")


if __name__ == "__main__":
    main()
