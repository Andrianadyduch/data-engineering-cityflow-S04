import argparse
import json
from pathlib import Path
from collections import Counter

from pipeline.validation import (
    load_export,
    classify_project,
    check_order_amounts,
    check_freshness,
    check_publication,
    parse_timestamp,
    QualityBlocked,
)

from pipeline.database import (
    start_run,
    save_run,
    mark_failed,
)

RULES = {
    "Q01": ("BLOCK", "EXPORT_INCOMPLETE"),
    "Q02": ("REJECT", "INVALID_IDENTIFIER"),
    "Q03": ("REJECT", "INVALID_VALUE"),
    "Q04": ("REJECT", "INVALID_DOMAIN"),
    "Q05": ("DUPLICATE", "EXACT_DUPLICATE"),
    "Q06": ("REJECT", "CONFLICTING_KEY"),
    "Q07": ("REJECT", "PARENT_REJECTED"),
    "Q08": ("REJECT", "INVALID_EVENT"),
    "Q09": ("WARN", "AMOUNT_MISMATCH"),
    "Q10": ("WARN", "STALE_DATA"),
}

def build_rule_results(results, amount_warnings, freshness):
    rules = []

    decisions = [
        row
        for rows in results.values()
        for row in rows
    ]

    for rule_id, (severity, reason_code) in RULES.items():

        details = {}

        if rule_id == "Q01":
            failed_count = 0

        elif rule_id == "Q09":
            failed_count = len(amount_warnings)
            details = {"warnings": amount_warnings}

        elif rule_id == "Q10":
            failed_count = int(freshness["status"] == "WARN")
            details = freshness

        else:
            failed_count = sum(
                any(
                    reason.split(":")[0] == reason_code
                    for reason in row["reason_codes"]
                )
                for row in decisions
            )

        rules.append({
            "rule_id": rule_id,
            "severity": severity,
            "failed_count": failed_count,
            "details": details,
        })

    return rules

def build_summary(results):
    summary = {}

    for entity, decisions in results.items():
        counts = Counter(
            row["decision"] for row in decisions
        )

        total = len(decisions)

        summary[entity] = {
            "input": total,
            "accepted": counts["accepted"],
            "rejected": counts["rejected"],
            "duplicate": counts["duplicate"],
            "balance": total == (
                counts["accepted"]
                + counts["rejected"]
                + counts["duplicate"]
            ),
        }

    return summary

def write_report(run_id, status, summary, rules, error=None):
    directory = Path("runtime/reports")
    directory.mkdir(parents=True, exist_ok=True)

    path = directory / f"{run_id}.json"

    report = {
        "run_id": str(run_id),
        "status": status,
        "summary": summary,
        "rules": rules,
        "error": error,
    }

    path.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )

    return path

def run_quality(args):

    if parse_timestamp(args.reference_time) is None:
        print("Invalid reference_time")
        return 1

    manifest_path = Path(args.input) / "manifest.json"

    try:
        manifest = json.loads(
            manifest_path.read_text(encoding="utf-8")
        )

        if not isinstance(manifest, dict):
            manifest = {}

    except (OSError, ValueError):
        manifest = {}

    run_id = start_run(
        args.student,
        args.reference_time,
        manifest,
    )

    print("Run ID:", run_id)

    results = {}
    summary = {}
    rules = []
    phase = "export"

    try:
        data, manifest = load_export(
            args.input,
            args.student,
        )

        phase = "validation"

        results = classify_project(data)

        summary = build_summary(results)

        amount_warnings = check_order_amounts(
            results["orders"]
        )

        freshness = check_freshness(
            results["delivery_events"],
            args.reference_time,
        )

        rules = build_rule_results(
            results,
            amount_warnings,
            freshness,
        )

  
        check_publication(results)
        if not all(
            row["balance"] for row in summary.values()
        ):
            raise RuntimeError("BALANCE_ERROR")

        status = (
            "WARN"
            if amount_warnings or freshness["status"] == "WARN"
            else "PASS"
        )

        phase = "database"

        save_run(
            run_id,
            results,
            rules,
            status,
            fail_before_commit=args.fail_before_commit,
        )

    except QualityBlocked as error:

        status = "BLOCKED"

        if phase == "export":
            rules = [{
                "rule_id": "Q01",
                "severity": "BLOCK",
                "failed_count": 1,
                "details": {"error": str(error)},
            }]

        try:
            save_run(
                run_id,
                results,
                rules,
                status,
                error_code=str(error),
            )

        except Exception:
            status = "FAILED"

        report_path = write_report(
            run_id,
            status,
            summary,
            rules,
            str(error),
        )

        print("Status:", status)
        print("Reason:", error)
        print("Report:", report_path)

        return 1

    except Exception as error:

        status = "FAILED"

        if phase != "database":
            mark_failed(
                run_id,
                "PIPELINE_ERROR",
            )

        report_path = write_report(
            run_id,
            status,
            summary,
            rules,
            type(error).__name__,
        )

        print("Status:", status)
        print("Error type:", type(error).__name__)
        print("Report:", report_path)

        return 1

    report_path = write_report(
        run_id,
        status,
        summary,
        rules,
    )

    print("\nDATA QUALITY RESULTS")

    for entity, counts in summary.items():

        print("\nEntity:", entity)

        for name, value in counts.items():
            print(f"  {name}: {value}")

    print("\nRULE RESULTS")

    for rule in rules:
        print(
            rule["rule_id"],
            rule["severity"],
            "failed_count:",
            rule["failed_count"],
        )

    print("\nStatus:", status)
    print("Report:", report_path)

    return 0

def main():

    parser = argparse.ArgumentParser(
        description="CityFlow Data Quality Pipeline"
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
    )

    quality = subparsers.add_parser("quality")

    quality.add_argument(
        "--student",
        required=True,
    )

    quality.add_argument(
        "--input",
        required=True,
    )

    quality.add_argument(
        "--reference-time",
        required=True,
    )

    quality.add_argument(
        "--fail-before-commit",
        action="store_true",
    )

    warehouse = subparsers.add_parser("warehouse")
    warehouse.add_argument("--student", required=True)
    warehouse.add_argument("--changes", default=None)

    args = parser.parse_args()

    if args.command == "warehouse":
        from pipeline.warehouse import run_warehouse
        return run_warehouse(args)


    if args.command == "quality":
        return run_quality(args)

if __name__ == "__main__":
    raise SystemExit(main())