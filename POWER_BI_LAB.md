# Power BI scorecard practice (45–60 minutes)

This is a **manual learning plan**, not a verified Power BI report. The generated CSV files were verified locally; Power Query and DAX below must be executed in Power BI Desktop or equivalent supported environment by the learner.

## 1. Import and shape (10 minutes)

Run `python quality.py`. In Power BI Desktop select **Get Data > Text/CSV**, load each of the six output CSVs. In Power Query, rename tables Issues, RuleMetrics, SourceMonthSummary, Sources, Months, Rules and set source/rule IDs to text. Convert month YYYY-MM to an actual month-start date in each applicable table using custom M column:

```powerquery
Date.FromText([month] & "-01", [Format="yyyy-MM-dd", Culture="en-US"])
```

Set row and issue counts to whole number; quality rates to decimal, blank input to null (not zero); date column to Date. Confirm the three dimensions' keys are unique and nonblank.

## 2. Star schema (10 minutes)

Create one-to-many, single-direction relationships from Sources[source] to each fact's source. Months[month_start] similarly filters each fact. Rules[rule_id] filters RuleMetrics and Issues only. Keep the three facts separate; joining issue and summary tables directly would multiply rows. Mark month as month-level, not a continuous daily date table.

Facts: SourceMonthSummary drives record-level KPIs, RuleMetrics drives rule-level KPIs, Issues drives detail analysis. Do not use the Rule slicer to imply it filters the record-level KPI; the record-level summary intentionally counts any failed rule.

## 3. Measures (10 minutes)

Create these DAX measures:

```dax
Input Rows = SUM(SourceMonthSummary[rows_total])
Affected Rows = SUM(SourceMonthSummary[rows_with_issues])
Clean Rows = SUM(SourceMonthSummary[rows_without_issues])
Row Quality = DIVIDE([Clean Rows], [Input Rows])
Applicable Rows = SUM(RuleMetrics[applicable_rows])
Rule Failures = SUM(RuleMetrics[failed_rows])
Rule Passes = SUM(RuleMetrics[passed_rows])
Rule Quality = DIVIDE([Rule Passes], [Applicable Rows])
Issue Count = COUNTROWS(Issues)
```

Format the last two quality ratio measures as percentages. DIVIDE returns blank if a zero denominator. Rule Quality across all rules is a ratio of passed checks to applicable checks, not a ratio of clean records to input records. Keep labels distinct.

## 4. Visual layout (10 minutes)

- Row 1: cards for Input Rows, Affected Rows, Row Quality, Issue Count.
- Row 2: matrix with source and month plus Input Rows and Row Quality; highlight blank groups as "no data" using a separate status label. Do not replace blank with 100%.
- Row 3: bar chart of Rule Failures by Rules[rule_id], and a matrix of applicable rows and rule quality with source/month slicers.
- Detail page: the issue log table (line, record ID, rule ID, detail). Use source/month/rule filters. Keep source and month selections consistent.

## 5. Verify and explain (10–15 minutes)

Check all sources/months: 10 inputs, 6 affected, 40% row quality, 9 issues. Alpha January: 4 inputs, 25% quality; its status_amount rule has 3 evaluations and 2 failures. Select Beta February: 0 rows and blank quality. Ensure the source-month matrix does not average 25%, 50%, 50% into 41.67%; the correct weighted result is 40%.

Copy records.csv and change Alpha A03 product_code and amount from missing/zero to PART-C/25. Rerun against the copy and refresh Power BI. Two issues disappear, the affected row count falls by one, and overall clean rows rise from 4 to 5 (50%). Explain why an issue count and affected row count cannot be substituted.

## Interview questions

- Why are the facts separate? Multiple issue records may belong to one input row; direct joins cause duplication and incorrect denominators.
- Why ratio of sums? Sources vary in row counts; averaging their percentages weights small and large groups equally.
- How to handle no applicable rows? Report undefined/blank, not false certainty.
- How to extend? Agree on rule ownership, add rule version, ingest source timestamps, monitor freshness and completeness, track remediation and re-run.
- Authorship? This was an AI-assisted educational prototype. Explain your own verified practice and changes, not independent/production experience you have not demonstrated.

Official Microsoft learning: https://learn.microsoft.com/en-us/power-bi/guidance/star-schema ; https://learn.microsoft.com/en-us/powerquery-m/date-fromtext ; https://learn.microsoft.com/en-us/dax/divide-function-dax ; https://learn.microsoft.com/en-us/power-bi/fundamentals/desktop-getting-started .
