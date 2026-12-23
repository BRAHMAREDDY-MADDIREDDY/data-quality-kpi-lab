# Data Quality KPI Lab

[![Python tests](https://github.com/BRAHMAREDDY-MADDIREDDY/data-quality-kpi-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/BRAHMAREDDY-MADDIREDDY/data-quality-kpi-lab/actions/workflows/ci.yml)

A reproducible, AI-assisted educational prototype for a fictional manufacturing organization's data-quality and business intelligence scorecard. It transforms monthly source records into a row-level issue log, weighted quality metrics, and CSV dimensions ready for import into a BI tool.

**Provenance and scope:** This prototype was implemented with AI assistance for Brahma Reddy Maddireddy's learning portfolio. All source labels, product codes, records and financial-like amounts are fabricated for demonstration, not customer or employer records. It is not affiliated with Mersen or any other company. No Power BI Desktop or PBIX artifact has been executed or produced in this Linux environment.

## Run locally

Python 3.11+, standard library only.

```bash
python quality.py
python quality.py --output sample_output
python -m unittest discover -s tests -v
```

The optional `--scope` and `--input` parameters accept replacement CSVs with the schema below. Invalid scope/structure is rejected with a nonzero exit; quality defects in well-formed rows are logged rather than preventing reporting.

## Data flow and metrics

- `data/scope.csv`: one expected source/month group, including those with no input.
- `data/records.csv`: source, month, record ID, product code, status, amount. Keys are source/month/record ID; malformed headers, extra columns, invalid source/month and out-of-scope records fail explicitly.
- Five row-level rules:

| Rule | Denominator (applicable rows) | Failure |
|---|---|---|
| required_fields | All input rows | At least one blank ID, product, status, amount |
| unique_id | Nonblank record ID | All occurrences of a repeated ID within a source/month |
| status_domain | Nonblank status | Not completed, pending or cancelled |
| valid_amount | Nonblank amount | Not a finite nonnegative decimal |
| status_amount | Completed/cancelled status and valid amount | Completed amount not positive, or cancelled amount nonzero |

Missing values count against completeness; prerequisite failures are excluded from dependent rule denominators. A pending status has no amount-consistency business rule. The rule coverage is explicit rather than counted as an automatic pass.

- `issues.csv`: one failed applicable rule per input line/source/month, with rule code and reason. A row can have multiple issues.
- `rule_metrics.csv`: source/month/rule grain, passed + failed = applicable; **quality rate = passed / applicable**, blank if denominator is zero.
- `source_month_summary.csv`: source/month grain, affected rows counted once; **row quality rate = rows without any issue / rows total**, blank if there are no input rows. A declared empty group is not automatically 100% quality.
- `sources.csv`, `months.csv`, `rules.csv`: BI dimensions.

Before writing files, reconcile issue counts to rule failures, verify scorecard grain and calculate quality rates consistently. For roll-ups, calculate ratio of aggregate numerators and denominators, not an average of source percentages. Do not mix per-rule failures with unique affected rows.

## Verified sample

The default fixture yields 10 records, 9 issues, 6 distinct affected rows, 20 rule metrics across 4 groups. Overall row quality = 4/10 = 40%.

| Source | Month | Records | Rows with issues | Quality |
|---|---|---:|---:|---:|
| alpha | 2026-01 | 4 | 3 | 25% |
| alpha | 2026-02 | 2 | 1 | 50% |
| beta | 2026-01 | 4 | 2 | 50% |
| beta | 2026-02 | 0 | 0 | Undefined |

Alpha January status/amount has 3 applicable rows, 2 fail, quality 33.3333%. Alpha February has no applicable status/amount rows: leave blank. Check the generated, committed [sample CSVs](sample_output/).

13 local tests passed under Python 3.12.16; CLI output matches repeated deterministic generation byte-for-byte. GitHub Actions passed on Python 3.11 and 3.12: [verified CI run](https://github.com/BRAHMAREDDY-MADDIREDDY/data-quality-kpi-lab/actions/runs/51394954150).

## Real-world limitations

Only synthetic records and illustrative rules; valid statuses, allowable amount ranges and key granularity are business assumptions for this fixture. There is no live refresh, database, Power BI publication, production SLA, remediation, row-level security or business-impact weighting. A production solution requires owner-approved quality rules, audit IDs, source timestamps, ingestion lineage, distinct source/month coverage checks, data access policies and independently verified dashboard calculations.

Continue with [POWER_BI_LAB.md](POWER_BI_LAB.md).
