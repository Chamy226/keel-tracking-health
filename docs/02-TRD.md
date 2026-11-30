# Keel TRD

## Stack

Python, Pandas, DuckDB, Jinja2, pytest. DuckDB is the local stand-in for Spark SQL. There is no web server and no authentication.

## Column contract

Each line of `events.jsonl` is one object with `event` and `properties`.

`pd.read_json` loads the file. The frame registered in DuckDB keeps properties as text so `json_type()` can still tell a number from a string:

| Column | Meaning |
| --- | --- |
| `event_id` | File line, starting at 1 |
| `event_name` | Value of `event` |
| `properties_json` | `json.dumps` of `properties` |

That frame is registered as the view `bronze_events`.

## Checks

One SQL union produces the findings.

- Unknown events: `event_name` is not in the dictionary.
- Missing properties: a required key is absent or JSON null. Known events only. `page_view` is not checked for `purchase` or `signup` fields.
- Type mismatches: `json_type()` mapped so numeric JSON types count as `number` and `VARCHAR` counts as `string`.
- PII: string values where `regexp_matches(property_value, '@')`.

## Score

`max(0, 100 - 10 * finding_count)`. Five findings score 50. One planted bug must produce one finding. A string `amount` of `"50"` is only a type mismatch. An email containing `@` is only PII.

## Secrets

This repo has no Databricks host, token, or warehouse id. A connection is a later step, described in `03-Databricks_Mapping.md`.
