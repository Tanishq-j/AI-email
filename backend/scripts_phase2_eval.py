"""
Phase 2 End-to-End Evaluation Runner
====================================
Runs all 66 labeled items through the real Context Agent pipeline (graph_app)
against local db-1, prints per-category precision/recall/accuracy, confusion
matrix, misclassifications, and real examples of project creation/matching,
task extraction/updates, and schedule derivation.
"""

import os
import sys
import uuid
from collections import Counter

from app.database import get_system_connection
from app.graph import graph_app
from tests.fixtures.phase2_eval_dataset import EVAL_DATASET


def main():
    org_id = str(uuid.uuid4())
    conn = get_system_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)",
            (org_id, "Phase2 Eval Org", f"p2eval-{org_id[:8]}"),
        )
        conn.commit()
    finally:
        conn.close()

    try:
        labels = ["legitimate_actionable", "fyi_informational", "spam_noise"]
        confusion = Counter()
        misclassified = []
        examples = {"created": [], "matched": [], "task_updated": [], "scheduled": []}

        for item in EVAL_DATASET:
            state = {
                "email_data": item,
                "user_info": {},
                "classification": None,
                "category": None,
                "urgency_score": None,
                "short_summary": None,
                "context": None,
                "command_package": None,
                "organization_id": org_id,
                "supervisor_target": "context_agent",
                "supervisor_trace": [],
            }
            res = graph_app.invoke(state)["context_agent_response"]
            pred = res["classification"]
            exp = item["expected"]
            confusion[(exp, pred)] += 1
            if pred != exp:
                misclassified.append((item["id"], exp, pred, res["classification_signals"]))

            if res["project_action"] == "created" and len(examples["created"]) < 2:
                examples["created"].append((item["id"], res))
            if res["project_action"] == "matched" and len(examples["matched"]) < 3:
                examples["matched"].append((item["id"], res))
            if res["tasks_updated"] and len(examples["task_updated"]) < 3:
                examples["task_updated"].append((item["id"], res))
            if res["schedule_items_created"] and len(examples["scheduled"]) < 3:
                examples["scheduled"].append((item["id"], res))

        total = len(EVAL_DATASET)
        correct = sum(confusion[(l, l)] for l in labels)
        print(f"TOTAL_ITEMS={total} CORRECT={correct} ACCURACY={correct/total:.4f}")
        for l in labels:
            tp = confusion[(l, l)]
            fp = sum(confusion[(other, l)] for other in labels if other != l)
            fn = sum(confusion[(l, other)] for other in labels if other != l)
            prec = tp / (tp + fp) if (tp + fp) else 0.0
            rec = tp / (tp + fn) if (tp + fn) else 0.0
            print(f"CLASS={l}: TP={tp} FP={fp} FN={fn} PRECISION={prec:.4f} RECALL={rec:.4f}")
        print(f"MISCLASSIFIED_COUNT={len(misclassified)}")
        for m in misclassified:
            print("MISCLASSIFIED:", m)

        print("\n--- EXAMPLES: AUTO-CREATED PROJECTS ---")
        for eid, r in examples["created"]:
            print(eid, "->", r["project_name"], "| id=", r["project_id"], "| tasks=", r["tasks_created"])

        print("\n--- EXAMPLES: MATCHED PROJECTS ---")
        for eid, r in examples["matched"]:
            print(eid, "->", r["project_name"], "| conf=", r["mapping_confidence"], "| reason=", r["match_reason"])

        print("\n--- EXAMPLES: TASK STATUS UPDATES ---")
        for eid, r in examples["task_updated"]:
            print(eid, "-> updated=", r["tasks_updated"])

        print("\n--- EXAMPLES: SCHEDULE DERIVATION ---")
        for eid, r in examples["scheduled"]:
            print(eid, "-> schedule=", r["schedule_items_created"])
    finally:
        conn = get_system_connection()
        try:
            cur = conn.cursor()
            cur.execute("DELETE FROM projects WHERE organization_id = %s", (org_id,))
            cur.execute("DELETE FROM organizations WHERE id = %s", (org_id,))
            conn.commit()
        finally:
            conn.close()


if __name__ == "__main__":
    main()
