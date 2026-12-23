"""Generate issue logs, quality scorecards and Power BI dimensions from synthetic CSVs."""
from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROW_FIELDS = ("source", "month", "record_id", "product_code", "status", "amount")
SCOPE_FIELDS = ("source", "month")
ISSUE_FIELDS = ("source", "month", "input_line", "record_id", "rule_id", "detail")
METRIC_FIELDS = ("source", "month", "rule_id", "applicable_rows", "failed_rows", "passed_rows", "quality_rate")
SUMMARY_FIELDS = ("source", "month", "rows_total", "rows_with_issues", "rows_without_issues", "row_quality_rate")
RULES = {
    "required_fields": "Nonblank record ID, product code, status and amount",
    "unique_id": "Record ID unique within source and month (all duplicate occurrences fail)",
    "status_domain": "Status is completed, pending or cancelled",
    "valid_amount": "Finite nonnegative decimal amount",
    "status_amount": "Completed amount > 0; cancelled amount = 0",
}
VALID_STATUS = {"completed", "pending", "cancelled"}


def read_csv(path, expected):
    with open(path, newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if tuple(reader.fieldnames or ()) != expected:
            raise ValueError(f"{path}: unexpected CSV header")
        for line, row in enumerate(reader, 2):
            if None in row or any(v is None for v in row.values()):
                raise ValueError(f"{path}:{line}: inconsistent column count")
            yield line, {k: v.strip() for k, v in row.items()}


def scope_key(row):
    source, month = row["source"], row["month"]
    if not source:
        raise ValueError("blank source")
    try:
        if date.fromisoformat(month + "-01").isoformat()[:7] != month:
            raise ValueError
    except ValueError as exc:
        raise ValueError("month must be YYYY-MM") from exc
    return source, month


def load_scope(path):
    scope = set()
    for line, row in read_csv(path, SCOPE_FIELDS):
        key = scope_key(row)
        if key in scope:
            raise ValueError(f"{path}:{line}: duplicate scope")
        scope.add(key)
    if not scope:
        raise ValueError("empty source/month scope")
    return scope


def parse_amount(value):
    if not value:
        return None
    try:
        amount = Decimal(value)
        return amount if amount.is_finite() and amount >= 0 else None
    except InvalidOperation:
        return None


def ratio(numerator, denominator):
    return round(numerator / denominator, 6) if denominator else None


def evaluate(scope, rows):
    """Return one issue per failed applicable rule and one summary per declared source/month."""
    counts = Counter()
    groups = defaultdict(list)
    for line, row in rows:
        key = scope_key(row)
        if key not in scope:
            raise ValueError(f"line {line}: source/month outside scope: {key}")
        groups[key].append((line, row))
        if row["record_id"]:
            counts[(*key, row["record_id"])] += 1

    issues, metrics, summary = [], [], []
    for source, month in sorted(scope):
        key = source, month
        group = groups[key]
        applicable, failures = Counter(), Counter()
        bad_rows = set()
        for line, row in group:
            rid = row["record_id"]
            status = row["status"]
            amount = parse_amount(row["amount"])

            def record(rule, passed, detail):
                applicable[rule] += 1
                if not passed:
                    failures[rule] += 1
                    bad_rows.add(line)
                    issues.append(dict(source=source, month=month, input_line=line,
                                       record_id=rid, rule_id=rule, detail=detail))

            missing = [field for field in ROW_FIELDS[2:] if not row[field]]
            record("required_fields", not missing, "missing: " + ", ".join(missing))
            # Missing values are covered by completeness and not counted again in dependent rules.
            if rid:
                record("unique_id", counts[(*key, rid)] == 1, "duplicate record ID in source/month")
            if status:
                record("status_domain", status in VALID_STATUS, "unsupported status")
            if row["amount"]:
                record("valid_amount", amount is not None, "invalid or negative amount")
            if status in {"completed", "cancelled"} and amount is not None:
                passed = (amount > 0 if status == "completed" else amount == 0)
                record("status_amount", passed, "status and amount inconsistent")
        for rule in RULES:
            n, f = applicable[rule], failures[rule]
            metrics.append(dict(source=source, month=month, rule_id=rule, applicable_rows=n,
                                failed_rows=f, passed_rows=n-f, quality_rate=ratio(n-f, n)))
        total, bad = len(group), len(bad_rows)
        summary.append(dict(source=source, month=month, rows_total=total, rows_with_issues=bad,
                            rows_without_issues=total-bad, row_quality_rate=ratio(total-bad, total)))
    return issues, metrics, summary


def reconcile(issues, metrics, summary):
    """Cross-check scorecard counts against the issue log; never silently publish disagreement."""
    issue_keys = [(i["source"], i["month"], i["input_line"], i["rule_id"]) for i in issues]
    if len(set(issue_keys)) != len(issue_keys):
        raise ValueError("duplicate issue grain")
    failures = Counter((s, m, r) for s, m, _, r in issue_keys)
    groups = {(r["source"], r["month"]): r["rows_total"] for r in summary}
    metric_keys = [(m["source"], m["month"], m["rule_id"]) for m in metrics]
    expected_metric_keys = {(*group, rule) for group in groups for rule in RULES}
    if len(groups) != len(summary) or len(set(metric_keys)) != len(metric_keys) or set(metric_keys) != expected_metric_keys:
        raise ValueError("inconsistent scorecard grains")
    for metric in metrics:
        key = (metric["source"], metric["month"], metric["rule_id"])
        n, f, p = (metric[k] for k in ("applicable_rows", "failed_rows", "passed_rows"))
        if min(n, f, p) < 0 or n > groups[key[:2]] or n != f + p or f != failures.pop(key, 0) or ratio(p, n) != metric["quality_rate"]:
            raise ValueError(f"inconsistent rule metric {key}")
    if failures:
        raise ValueError("orphan issues")
    for row in summary:
        key = row["source"], row["month"]
        actual_bad = len({line for s, m, line, _ in issue_keys if (s, m) == key})
        n, bad, good = (row[k] for k in ("rows_total", "rows_with_issues", "rows_without_issues"))
        if min(n, bad, good) < 0 or n != bad + good or bad != actual_bad or ratio(good, n) != row["row_quality_rate"]:
            raise ValueError(f"inconsistent summary {key}")


def write_csv(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run(scope_path, input_path, output_dir):
    scope = load_scope(scope_path)
    issues, metrics, summary = evaluate(scope, list(read_csv(input_path, ROW_FIELDS)))
    reconcile(issues, metrics, summary)
    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(output_dir / "issues.csv", ISSUE_FIELDS, issues)
    write_csv(output_dir / "rule_metrics.csv", METRIC_FIELDS, metrics)
    write_csv(output_dir / "source_month_summary.csv", SUMMARY_FIELDS, summary)
    write_csv(output_dir / "sources.csv", ("source",), ({"source": s} for s in sorted({s for s, _ in scope})))
    write_csv(output_dir / "months.csv", ("month",), ({"month": m} for m in sorted({m for _, m in scope})))
    write_csv(output_dir / "rules.csv", ("rule_id", "description"), ({"rule_id": r, "description": d} for r, d in RULES.items()))
    return issues, metrics, summary


def main():
    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", type=Path, default=root / "data/scope.csv")
    parser.add_argument("--input", type=Path, default=root / "data/records.csv")
    parser.add_argument("--output", type=Path, default=root / "output")
    args = parser.parse_args()
    try:
        issues, metrics, summary = run(args.scope, args.input, args.output)
        print(f"Processed {sum(r['rows_total'] for r in summary)} records across {len(summary)} source/month groups; {len(issues)} issues, {sum(r['rows_with_issues'] for r in summary)} affected rows, {len(metrics)} rule metrics.")
    except (ValueError, OSError) as exc:
        parser.exit(2, f"data error: {exc}\n")


if __name__ == "__main__":
    main()
