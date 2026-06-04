# ============================================================
# CLI: Quality Evaluation
# ============================================================
import argparse
import sys
import os


def main():
    """Entry point for lammps-evaluate command."""
    parser = argparse.ArgumentParser(
        description="LAMMPS KG — Entity/relation extraction quality evaluation"
    )
    subparsers = parser.add_subparsers(dest="action", required=True)

    subparsers.add_parser("sample", help="Generate entity evaluation sample CSV")
    subparsers.add_parser("rel_sample", help="Generate relation evaluation sample CSV")
    subparsers.add_parser("report", help="Generate entity evaluation report")
    subparsers.add_parser("rel_report", help="Generate relation evaluation report")
    subparsers.add_parser("kg", help="KG-level evaluation (8 metrics)")
    subparsers.add_parser("stats", help="Print KG statistics")

    args = parser.parse_args()

    # Delegate to existing scripts
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

    if args.action in ("sample", "rel_sample", "report", "rel_report"):
        from evaluate_entities import main as eval_main
        eval_main()
    elif args.action == "kg":
        from validate_experiments import main as validate_main
        validate_main()
    elif args.action == "stats":
        from stats_kg import main as stats_main
        stats_main()


if __name__ == "__main__":
    main()
