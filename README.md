# Keel

Score product-analytics events against an event dictionary before a dashboard trusts them.

![Keel overview](docs/overview.svg)

## Problem

A broken event looks normal until a funnel or a privacy review depends on it.

## Method

Load a dictionary and an event batch into DuckDB, record breaks, and compute a health score.

## Result

The local app shows the score, the findings, and a downloadable report.

| Metric | Value |
| --- | --- |
| Score range | 0 to 100 |
| Cost per finding | 10 points |
| Live demo | https://keel-tracking-health-vlj2ksuusvntzcsvust84p.streamlit.app |

Stack: Python, DuckDB, Streamlit, Docker.

```bash
pip install -r requirements.txt
streamlit run app.py
```

License: MIT.

---

Keel is a tracking-health auditor. It checks product-analytics events against a versioned event dictionary and scores the batch before those events are trusted in a dashboard.

## What is Keel?

A broken event looks like a normal row until a funnel, a revenue metric, or a privacy review depends on it. Keel reads two files:

- `dictionary.yaml` declares the events you expect, the required properties, their types, and an optional funnel.
- `events.jsonl` is one JSON object per line, with an `event` name and a `properties` object.

Each audit runs inside DuckDB as a medallion pipeline. Valid rows and malformed rows both land in bronze. Silver types the properties that exploded cleanly. Gold records the breaks. The health score is `LEAST(100, GREATEST(0, 100 - 10 × finding count))`, so it stays between 0 and 100 and each break costs 10 points.

The Streamlit app shows that score, the event count, the critical-finding count, and the findings table. It also writes a downloadable HTML report. An optional OpenAI summary is generated only from `event_name`, `break_type`, and `property_name`. Property values are not sent to the model. Sensitive property names such as `email`, `phone`, `name`, and `user_id` are rewritten to `identifier` before the prompt is built.

Gold can contain these break types:

| Break | When it is raised |
| --- | --- |
| `missing_property` | A required key is absent on a known event. |
| `type_mismatch` | A value is present, but its JSON type does not match the dictionary. A dictionary type of `timestamp` must cast with `TRY_CAST`. |
| `unknown_event` | The event name is not in the dictionary. Its keys are not also scored as unexpected properties. |
| `unexpected_property` | A known event carries a property the dictionary does not declare. |
| `pii` | A string contains an email-shaped `@` value, or a `phone` property contains a phone-shaped value. |
| `malformed_payload` | A line is not a JSON object with a string `event` and a properties object. |
| `Funnel Break` | A user reaches a funnel step without the immediately previous step. The detail is `reached {event} without {previous step}` and does not include the user id. |

The demo dictionary describes `add_to_cart`, `checkout_started`, `purchase`, and `signup`, plus a Checkout Flow funnel of those first three events.

Databricks is a portfolio mapping of the same pipeline in PySpark (`databricks_job.py`). This repository does not deploy a Databricks job and does not store a workspace host or token. The Spark job does not include the funnel or unexpected-property checks. The Streamlit app is the local product. A hosted prototype is at https://keel-tracking-health-vlj2ksuusvntzcsvust84p.streamlit.app. That deployment is updated only when this repository is pushed.

## Medallion architecture

```mermaid
flowchart TB
  events["events.jsonl"] --> bronze["bronze_events"]
  dictionary["dictionary.yaml"] --> dictTable["dictionary"]
  dictionary --> funnel["funnel_steps"]
  bronze -->|"valid objects, properties exploded"| silver["silver_properties"]
  bronze -->|"event_name is null"| gold["gold_findings"]
  dictTable --> silver
  silver --> gold
  dictTable --> gold
  funnel --> gold
  gold --> score["health_score"]
  score --> dashboard["Streamlit dashboard and HTML report"]
```

`bronze_events` stores `tenant_id`, `event_id`, `ingested_at`, `occurred_at`, `event_name`, and `properties_json`. Properties stay text so a number `50` and a string `"50"` remain different types. A malformed line is stored with `event_name` null and the parse reason in `properties_json`. Silver explodes only rows whose event name is present and whose payload is a JSON object. Gold unions the break types above. The connection is closed at the end of `score()`.

When `KEEL_DUCKDB_PATH` is set, the scorer also writes a separate read model at that path. That file contains the dictionary, one `break_type` column from gold, and the health score. It does not contain property values, raw lines, or summaries. The MCP server and the Compose volume use this file.

## Repository layout

```text
app.py                 Streamlit dashboard
src/scorer.py          DuckDB medallion audit
src/ai_summary.py      Allowlisted summary and fix prompts
src/report_template.html
mcp_server/main.py     Read-only MCP tools
n8n/                   Importable workflow JSON
data/                  Local fixtures and runtime files, gitignored
databricks_job.py      PySpark portfolio job, not deployed
tests/test_scorer.py
Dockerfile
docker-compose.yml
```

## Run the Streamlit app locally

Python 3.12 is the version used in this project.

1. Open a terminal in the repository root.

```bash
cd "/Users/mac/Desktop/keel"
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. Keep the sample files in place. The demo button reads `data/dictionary.yaml` and `data/events.jsonl`. The `data/` directory is gitignored, so a fresh clone does not receive those files from Git. Copy them onto the machine before running the demo.

3. Start the app.

```bash
streamlit run app.py
```

4. Open http://localhost:8501.

5. Choose **Start an audit**, then either upload your own dictionary and events or choose **Run Demo with Planted Bugs**. The results page shows the health score, the number of events audited, the critical-finding count, and an interactive findings table. **Download HTML Report** saves the report. **Start New Audit** returns to an empty upload form.

Uploads are written only inside a per-session temporary directory and that directory is removed in a `finally` block. They are not written to a shared path in `data/`.

To publish the read model for the MCP server, set the path before starting Streamlit:

```bash
export KEEL_DUCKDB_PATH="/Users/mac/Desktop/keel/data/keel.duckdb"
streamlit run app.py
```

The file appears after the first audit. Leave this variable unset and the audit still runs. It just does not leave a DuckDB file behind.

For the optional executive summary, create a `.env` file in the repository root. Do not commit it.

```bash
OPENAI_API_KEY=your_key_here
```

A missing key, or the placeholder `my_key_here`, keeps the score and the findings table. The summary falls back to `AI summary unavailable.`

Run the tests with the key removed from the environment:

```bash
env -u OPENAI_API_KEY pytest -q
```

## Connect the Cursor MCP server

The server in `mcp_server/main.py` exposes two read-only tools:

- `get_health_summary` takes no arguments. It returns the health score and a count of findings grouped by `break_type`.
- `check_event_schema` takes `event_name`. It returns the expected property names and types from the dictionary.

Neither tool returns property values. An event name that contains `@` is rejected.

Cursor launches the server over stdio. Add this to `~/.cursor/mcp.json`, merging it with any servers already in that file:

```json
{
  "mcpServers": {
    "keel": {
      "command": "/Users/mac/Desktop/keel/.venv/bin/python",
      "args": ["/Users/mac/Desktop/keel/mcp_server/main.py"]
    }
  }
}
```

Restart Cursor after saving the file. If `KEEL_DUCKDB_PATH` points at a file written by an audit, the tools open that file with `read_only=True`. Otherwise they score `data/dictionary.yaml` and `data/events.jsonl` in memory.

To give the MCP process the same file the app writes, add an `env` block:

```json
{
  "mcpServers": {
    "keel": {
      "command": "/Users/mac/Desktop/keel/.venv/bin/python",
      "args": ["/Users/mac/Desktop/keel/mcp_server/main.py"],
      "env": {
        "KEEL_DUCKDB_PATH": "/Users/mac/Desktop/keel/data/keel.duckdb"
      }
    }
  }
}
```

You can also run it yourself:

```bash
.venv/bin/python mcp_server/main.py
```

That command speaks MCP on stdin and stdout. For Streamable HTTP instead:

```bash
.venv/bin/python mcp_server/main.py --transport streamable-http --host 127.0.0.1 --port 8765
```

## Docker Compose

Compose starts the Streamlit app and n8n on one network. The app writes `/var/keel/keel.duckdb`; n8n mounts that volume read-only. The DuckDB read model is available to n8n only as shared volume state, while the daily workflow currently reads `latest_audit.json`.

1. Copy the example environment file and fill in only the keys you use.

```bash
cp .env.example .env
```

2. Build and start both services.

```bash
docker compose up --build
```

3. Open the app at http://localhost:8501 and n8n at http://localhost:5678.

The workflow JSON files are mounted at `/files/workflows` inside n8n. Import these three files from the n8n UI:

- `keel-daily-health-digest.json` reads sanitized output from `/var/keel/latest_audit.json` through the read-only shared volume, sends the allowlisted findings to Groq, and posts a Telegram digest.
- `keel-critical-alert.json` listens on the webhook path `keel-audit-finished` and alerts when the score is below 50 or PII was detected.
- `keel-weekly-databricks-sync.json` calls `POST {DATABRICKS_HOST}/api/2.1/jobs/run-now`.

`N8N_BLOCK_ENV_ACCESS_IN_NODE` is set to `false` so those nodes can read `$env`. Set `N8N_ENCRYPTION_KEY` before you save credentials. n8n will generate one if you leave it empty, and saved credentials will not survive a new empty key.

The Telegram nodes still need a Telegram credential in the n8n UI. `TELEGRAM_CHAT_ID` and `TELEGRAM_BOT_TOKEN` are passed into the container for that setup.

`KEEL_AUDIT_URL` is currently unused. The Streamlit process does not serve an HTTP API. The n8n daily workflow reads `latest_audit.json` from the read-only volume instead of querying a live DuckDB database or `KEEL_AUDIT_URL`.

## Architecture

Keel is built on a strict separation of concerns to keep the core UI-free and the data locally contained:

- **`app.py` (Presentation):** A thin Streamlit shell handling widgets, session state, and view routing.
- **`src/service.py` (Orchestration):** The single entry point for audit, profile, and demo runs. It owns temp-dir lifecycles and delegates to the scorer.
- **`src/scorer.py` (Core Logic):** The DuckDB pipeline that scores events against a dictionary.
- **`src/contracts.py` (Boundaries):** Typed dataclasses (`RunOutcome`, `Finding`) that define the shape of data moving between layers.
- **`src/egress.py` (Sanitization):** A single, shared allowlist boundary ensuring PII and raw property values never leave the machine unfiltered.
- **`src/webhooks.py` (Delivery):** Non-blocking, resilient webhook triggers with content-derived idempotency keys and HMAC signatures.

The core (`src/`) is strictly UI-free. The CLI (`src/cli.py`) and the webhooks consume the service layer directly.