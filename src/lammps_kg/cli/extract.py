"""CLI: Entity Extraction"""
import argparse, sys, os

# Ensure package is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))


def main():
    parser = argparse.ArgumentParser(description="LAMMPS KG — Entity extraction from documentation")
    parser.add_argument("--modules-dir", default="./filtered_files", help="Directory with split module .txt files")
    parser.add_argument("--output-dir", default="./final_results", help="Output directory")
    parser.add_argument("--triples-only", action="store_true", help="Only regenerate triples.json, skip LLM extraction")
    parser.add_argument("--workers", type=int, default=None, help="Parallel workers (default: from config)")

    args = parser.parse_args()

    from lammps_kg.services.extraction import ExtractionService
    from lammps_kg.data.file_repo import FileRepository
    from pathlib import Path

    svc = ExtractionService()

    if args.triples_only:
        print("Regenerating triples from existing extraction results...")
        triples = svc.export_triples()
        print(f"Done: {len(triples)} triples exported to triples.json")
    else:
        modules_dir = Path(args.modules_dir)
        if not modules_dir.exists():
            print(f"ERROR: {args.modules_dir} not found. Run preprocessing first.")
            sys.exit(1)
        print(f"Starting extraction from: {modules_dir}")
        results = svc.extract_all()
        total = sum(len(v) for v in results.values())
        print(f"Done: {total} items across {len(results)} modules")


if __name__ == "__main__":
    main()
