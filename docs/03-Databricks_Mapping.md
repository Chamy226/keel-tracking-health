# Keel on Databricks

The local scorer is already a medallion pipeline. Databricks does not replace it. The same SQL runs on a larger batch later.

## Bronze

`bronze_events` is the raw JSON batch: one row per event, properties still stored as JSON text.

On Databricks this is a Delta table of landed event files. Nothing is renamed or typed yet. The laptop file `data/events.jsonl` is the sample of that table.

## Silver

The `props` CTE explodes `properties_json` with `json_each` and maps `json_type()` to `number` or `string`. It then checks each value against `dictionary.yaml`.

On Databricks this is the conformed event table: known events only, required properties present, types matched, and string fields scanned for `@`. Unknown events stay in the finding list. They do not get forced into the purchase or signup schema.

## Gold

The union of the four finding queries, plus the health score `100 - 10 * finding_count`, is the gold result. The HTML report is the local view of that result.

On Databricks this is one row per batch, or per day, with the score and the break list.

## How it gets deployed later

Declarative Automation Bundles (DABs, formerly Databricks Asset Bundles) are the deploy path. A bundle would describe this SQL as a Lakeflow job and ship the same files that `src/scorer.py` runs locally. Databricks Free Edition is where that bundle would run for a portfolio proof. It is serverless and job-capped, so it is not the app server for paying tenants.

This repository does not run `databricks bundle deploy` and does not store workspace credentials.
