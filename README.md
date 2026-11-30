# Keel

Keel scores an analytics batch against an event dictionary. The local app reads a YAML dictionary and a JSONL file, then writes an HTML health report. A break costs 10 points. The planted demo scores 50.

## Live Demo

https://keel-tracking-health-vlj2ksuusvntzcsvust84p.streamlit.app

Built with Streamlit, DuckDB, and Python. Deployable to Databricks.

```bash
cd /Users/mac/Desktop/keel
.venv/bin/pytest
.venv/bin/streamlit run app.py
```

## Databricks Deployment

The local DuckDB pipeline in `src/scorer.py` maps 1:1 to [`databricks_job.py`](databricks_job.py).

- Bronze: the `bronze_events` view is `spark.read.json()` on the same JSONL file.
- Silver: `from_json()` uses a schema built from `dictionary.yaml`. Unknown events are filtered out of the conformed table. They are not forced into the purchase or signup properties.
- Gold: counts of missing properties, type mismatches, and PII. PII is `rlike(".*@.*")` on string fields, the same `@` check as the local regex. Unknown events removed in Silver are still counted, so the score stays `100 - 10` points per break.

`spark.read.json()` coerces `"50"` and `50` into one column type. The job keeps the raw line and reads the original JSON token for the type check, which is what `json_type()` does in DuckDB.

Deploy the script as a scheduled task in a Declarative Automation Bundle (DAB). The bundle YAML lives with the job, and `databricks bundle deploy` pushes it to a workspace. A quartz cron on that job is the schedule. This repository does not run that deploy and does not store a host or a token. Databricks Free Edition can run the job as a portfolio proof. It is not the server for the Streamlit app.
