# ============================================================
# Evaluation Service — quality assessment for extraction
# ============================================================
import csv
import json
import random
from collections import Counter, defaultdict
from typing import Any, Dict, List, Tuple

from ..common.constants import (
    SCHEMA_COMMANDS, SCHEMA_POTENTIALS, SCHEMA_MATERIALS, SCHEMA_ENSEMBLES,
    MODULE_NAMES
)
from ..common.logging import get_logger
from ..data.file_repo import FileRepository

logger = get_logger("services.evaluation")


class EvaluationService:
    """Entity and relation extraction quality evaluation.

    Computes precision, recall, F1 for entities and relations
    against a schema-based ground truth.
    """

    def __init__(self, file_repo: FileRepository = None):
        self._file = file_repo or FileRepository()
        self._all_schema = (
            SCHEMA_COMMANDS | SCHEMA_POTENTIALS | SCHEMA_MATERIALS | SCHEMA_ENSEMBLES
        )

    def generate_entity_sample(
        self,
        sample_size: int = 300,
        seed: int = 42,
    ) -> List[Dict[str, str]]:
        """Generate a CSV sample for manual entity annotation."""
        data = self._file.load_extraction_results()
        random.seed(seed)

        entities = []
        for module_name, items in data.items():
            for item in items:
                if item.get("class") != "Relationship":
                    entities.append({
                        "module": module_name,
                        "class": item.get("class", ""),
                        "text": item.get("text", ""),
                        "description": (item.get("attributes", {}) or {}).get("description", ""),
                    })

        sample = random.sample(entities, min(sample_size, len(entities)))
        logger.info(f"Generated entity sample: {len(sample)} items")
        return sample

    def compute_entity_metrics(
        self,
        labels: List[Dict[str, str]],
    ) -> Dict[str, Any]:
        """Compute precision/recall/F1 from labeled data.

        Args:
            labels: List of dicts with 'text', 'predicted_class', 'true_class' fields.
                    'true_class' being empty means the entity is incorrect (FP).
        """
        tp = fp = fn = 0
        correct_class = 0
        total_labeled = 0

        for row in labels:
            total_labeled += 1
            pred = (row.get("predicted_class") or "").strip().lower()
            true = (row.get("true_class") or "").strip().lower()

            if not true:
                fp += 1
            else:
                tp += 1
                if pred == true:
                    correct_class += 1

        # FN estimation: entities in schema ground truth not in predictions
        extracted_texts = {r.get("text", "").strip().lower() for r in labels}
        schema_missed = self._all_schema - extracted_texts
        fn = len(schema_missed)

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0
        class_accuracy = correct_class / total_labeled if total_labeled > 0 else 0

        return {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "classification_accuracy": round(class_accuracy, 4),
            "true_positives": tp,
            "false_positives": fp,
            "false_negatives": fn,
            "total_labeled": total_labeled,
        }
