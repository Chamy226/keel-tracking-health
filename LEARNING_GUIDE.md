# Keel learning guide

This is a study guide for explaining Keel in an interview. It follows the code that is actually in the repository. Read it next to the files. When a design choice has a limit, the limit is stated. A hiring manager will trust you more if you can name the limit yourself.

Keel is a tracking-health auditor. You give it an event dictionary and a batch of raw analytics events. It returns a health score, a list of breaks, an executive summary, and an HTML report.

The local product is four files you should be able to narrate:

| File | Role |
| --- | --- |
| `data/dictionary.yaml` | The contract. Required properties, expected types, and the checkout funnel. |
| `data/events.jsonl` | The planted demo batch. Ten events, five quality bugs. |
| `src/scorer.py` | The pipeline. Pandas loads the batch. DuckDB scores it. |
| `src/ai_summary.py` | Turns the finding list into a two-paragraph summary, or a fixed fallback. |
| `app.py` | The Streamlit product shell: upload, demo, dashboard, download. |
| `databricks_job.py` | The same four quality checks written in PySpark. It does not yet run the funnel. |
| `tests/test_scorer.py` | Proves the demo score stays 50, and proves the funnel on a separate fixture. |

A break costs 10 points. The score is `max(0, 100 - 10 × number of findings)`.

---

## 0. The two input files, before any code

### `data/dictionary.yaml`

The dictionary has two ideas.

`events` is the schema contract. Each event lists the properties that must be present and the type each one must have.

- `add_to_cart` requires `user_id` as a string.
- `checkout_started` requires `user_id` as a string.
- `purchase` requires `amount` as a number and `currency` as a string.
- `signup` requires `user_id` as a string and `email` as a string.

`funnel` is a sequence, not a schema. The checkout flow is `add_to_cart`, then `checkout_started`, then `purchase`. Step numbers in the code start at 1, so those three steps are indexes 1, 2, and 3.

Anything not listed under `events` is an unknown event. The demo uses `page_view` for that on purpose.

### `data/events.jsonl`

JSONL means one JSON object per line. There is no surrounding array. That is why the loader uses `lines=True`.

Read the ten lines as a story:

| Line | Event | What is wrong |
| --- | --- | --- |
| 1 | `purchase` amount `19.99`, currency `USD` | Clean. |
| 2 | `purchase` currency `THB`, no amount | Missing property `amount`. |
| 3 | `purchase` amount `"50"` (a string), currency `USD` | Type mismatch. The dictionary wants a number. |
| 4 | `signup` user `user_1`, email `redacted` | Clean. `redacted` has no `@`, so it is not PII. |
| 5 | `signup` user `user_2`, no email | Missing property `email`. |
| 6 | `page_view` path `/pricing` | Unknown event. |
| 7 | `signup` email `ada@example.com` | PII. The string contains `@`. |
| 8 | `purchase` amount `100`, currency `EUR` | Clean. |
| 9 | `signup` user `user_4`, email `redacted` | Clean. |
| 10 | `purchase` amount `8`, currency `USD` | Clean. |

That is exactly five findings. `100 - 10 × 5 = 50`.

Notice what is *not* in those purchase rows: no `user_id`. The funnel query ignores events with no user. That is why adding funnel logic did not change the demo score. The funnel is proven by a different file in the tests.

---

## 1. The data pipeline (`src/scorer.py`)

Open the file and walk it from top to bottom. The SQL is defined before the functions that run it. That is normal in Python: names exist by the time `score()` is called.

### 1.1 Imports and constants (lines 1–16)

```python
POINTS_PER_BREAK = 10
ROOT = Path(__file__).resolve().parents[1]
```

- `json` re-serializes the properties object so DuckDB can inspect the original token types.
- `duckdb` runs the quality SQL and the funnel SQL.
- `pandas` is the bridge. It loads the files and holds the frames DuckDB queries.
- `yaml` reads the dictionary.
- `jinja2` fills `src/report_template.html` and writes `report.html`.
- `generate_summary` is called only after the findings exist. The score does not depend on the model.
- `ROOT` is the repository root, one directory above `src/`.
- `POINTS_PER_BREAK` is a product rule, not a statistical weight. Every break is equal. Say that out loud in an interview. It is simple on purpose so a PM and an engineer share one number.

### 1.2 How Pandas loads the JSONL file (`load_events`, lines 179–190)

```python
def load_events(events_path: Path) -> pd.DataFrame:
    raw = pd.read_json(events_path, lines=True)
    properties = raw["properties"].map(
        lambda value: json.dumps(_json_ready(value) if isinstance(value, dict) else {})
    )
    return pd.DataFrame(
        {
            "event_id": range(1, len(raw) + 1),
            "event_name": raw["event"].astype(str),
            "properties_json": properties,
        }
    )
```

Walk it in the order the interpreter does.

1. `pd.read_json(events_path, lines=True)` reads JSONL. Each line becomes one row. The columns are `event` and `properties`. `properties` is a Python dict, because Pandas parsed the JSON object.

2. That parse is dangerous for types if you then forget the original text. Pandas and Spark both like to decide that a column is numeric. The string `"50"` and the number `50` would become the same value, and the type-mismatch bug would disappear. Keel refuses that shortcut.

3. `_json_ready` (lines 166–176) walks the dict and converts numpy scalars back to plain Python numbers and strings. `json.dumps` cannot reliably dump numpy types. After that, `json.dumps` writes the properties back to a JSON *string*. A number stays a JSON number. A quoted `"50"` stays a JSON string. That string is the column `properties_json`.

4. The returned frame has three columns only:
   - `event_id`: `1` through `n`, in file order. This is the line number the report quotes. It is not an id from the source system.
   - `event_name`: the `event` field, forced to string.
   - `properties_json`: the JSON text of the properties object. Empty or non-dict properties become `{}`.

If the properties value is missing or not a dict, the loader stores `{}`. Later, every required property looks missing. That is the conservative reading: no properties means the contract failed.

### 1.3 How the dictionary and the funnel become tables

`load_dictionary` (lines 141–153) reads the YAML and explodes it to one row per required property:

| event_name | property_name | expected_type |
| --- | --- | --- |
| add_to_cart | user_id | string |
| checkout_started | user_id | string |
| purchase | amount | number |
| purchase | currency | string |
| signup | user_id | string |
| signup | email | string |

The SQL joins on `event_name` and `property_name`. A wide YAML document would be awkward to join. A tall table is the silver contract.

`load_funnel` (lines 156–163) reads `funnel.steps` and numbers them from 1:

| step_index | event_name |
| --- | --- |
| 1 | add_to_cart |
| 2 | checkout_started |
| 3 | purchase |

If the YAML has no `funnel` key, `document.get("funnel") or {}` yields an empty step list. The frame is still created with the two columns, so the later view does not crash. An empty funnel simply produces no funnel findings.

### 1.4 Registering DuckDB and the Bronze view (`score`, lines 227–238)

```python
connection = duckdb.connect()
connection.register("bronze_df", bronze)
connection.register("dictionary_df", dictionary)
connection.execute("CREATE VIEW bronze_events AS SELECT * FROM bronze_df")
connection.execute("CREATE VIEW dictionary AS SELECT * FROM dictionary_df")
funnel = load_funnel(dictionary_path)
connection.register("funnel_steps_df", funnel)
connection.execute("CREATE VIEW funnel_steps AS SELECT * FROM funnel_steps_df")
```

This is the Bronze layer, and it is in memory only.

- `duckdb.connect()` with no path opens a private database that disappears when the function returns. Nothing is written to a `.duckdb` file. Each audit is a fresh session.
- `connection.register("bronze_df", bronze)` exposes the Pandas frame to SQL under the name `bronze_df`. DuckDB does not copy the file again. It queries the frame.
- `CREATE VIEW bronze_events AS SELECT * FROM bronze_df` is the name the SQL authors against. In medallion language, `bronze_events` is Bronze: one row per raw event, properties still JSON text, no types enforced yet.
- `dictionary` and `funnel_steps` are reference views, not event data. They are the contract the Silver checks join to.

There is no separate Silver *table* in the DuckDB path. Silver is the `props` CTE inside the findings query: the moment each JSON property is exploded and given an `actual_type`. Gold is the finding list plus the score.

### 1.5 The quality SQL (`FINDINGS_SQL`, lines 18–95)

The query is one `WITH` statement and four branches combined with `UNION ALL`. `UNION ALL` keeps duplicates if two different rules both fire. A missing property is not also a type mismatch, because the branches filter differently. A string that fails its type and also contains `@` could theoretically match two branches. In the demo, each planted bug hits exactly one.

#### `props`: explode the JSON

```sql
FROM bronze_events b, json_each(CAST(b.properties_json AS JSON)) AS je
```

`json_each` turns one properties object into many rows, one per key. For line 3, `{"amount": "50", "currency": "USD"}` becomes two rows: `amount` and `currency`.

Columns:

- `event_id`, `event_name` come from the bronze row.
- `property_name` is `je.key`.
- `property_value` is `json_extract_string(je.value, '$')`. That is the value as text, used later for the `@` check.
- `actual_type` is a `CASE` on `json_type(je.value)`.

The type map is the whole point of keeping JSON text:

| DuckDB `json_type` | Keel type |
| --- | --- |
| `BIGINT`, `UBIGINT`, `HUGEINT`, `DOUBLE`, `FLOAT`, `INTEGER`, `DECIMAL` | `number` |
| `VARCHAR` | `string` |
| `BOOLEAN` | `boolean` |
| null | `null` |
| anything else | `other` |

So line 1's `19.99` is `number`. Line 3's `"50"` is `string`. Both rows are purchases. The dictionary says `amount` must be `number`. Only line 3 fails.

`boolean` and `other` exist so an unexpected JSON kind is not silently called a string or a number.

#### `unknown_events`

```sql
WHERE b.event_name NOT IN (SELECT DISTINCT event_name FROM dictionary)
```

If the event name is not in the dictionary at all, emit one row:

- `break_type = 'unknown_event'`
- `property_name` is SQL `NULL`, because there is no single property to blame
- `detail = 'event is not in the dictionary'`

`page_view` hits this. It is not checked for purchase fields or signup fields. That would be a false missing-property storm. Unknown means "we have no contract," not "it failed someone else's contract."

#### `missing_properties`

```sql
FROM bronze_events b
JOIN dictionary d ON b.event_name = d.event_name
LEFT JOIN props p
    ON p.event_id = b.event_id
   AND p.property_name = d.property_name
   AND p.actual_type != 'null'
WHERE p.property_name IS NULL
```

Read this as an anti-join.

1. Start from bronze events that *are* in the dictionary (`JOIN dictionary`). `page_view` drops out here. It was already counted as unknown.
2. For each required property on that event, look for a real value in `props`.
3. The left join only matches when the key exists and the type is not null. A JSON `null` does not count as present.
4. `WHERE p.property_name IS NULL` keeps the required properties that found no match.

Line 2 is a purchase with currency but no amount. The dictionary row `(purchase, amount, number)` finds no prop, so it is a missing property. Currency is present and is a string, so currency produces no row.

Line 5 is a signup with `user_id` but no `email`. Same pattern.

A key that is present with the wrong type does **not** land here, because the left join succeeds. It lands in the next branch instead. One bug, one finding.

#### `type_mismatches`

```sql
FROM props p
JOIN dictionary d
    ON p.event_name = d.event_name
   AND p.property_name = d.property_name
WHERE p.actual_type != 'null'
  AND p.actual_type != d.expected_type
```

This only looks at properties that exist. The join to the dictionary means extra keys that are not in the contract are ignored. A purchase may carry `coupon` and Keel will not call that a break. The product audits the contract, not every key the client felt like sending.

`actual_type != 'null'` keeps nulls in the missing-property branch instead of also calling them type mismatches.

Line 3: `amount` is `string`, expected `number`. Detail becomes `expected number but got string`.

#### `pii_hits`

```sql
WHERE p.actual_type = 'string'
  AND p.property_value IS NOT NULL
  AND regexp_matches(p.property_value, '@')
```

Any string property on any event, including keys that are not in the dictionary, is scanned for `@`. The rule is deliberately small. It is a stand-in for "this looks like an email," not a full PII classifier. Phone numbers, names, and national IDs are not detected.

Line 4 and line 9 use `redacted`. No `@`, no finding. Line 7 uses `ada@example.com`. One PII finding on `signup.email`.

The raw address is not copied into `detail`. The detail is `string field matches /@/`. The human sentence built later also avoids printing the address. That matters when the finding list is sent to a model.

#### The union

```sql
SELECT * FROM unknown_events
UNION ALL
SELECT * FROM missing_properties
UNION ALL
SELECT * FROM type_mismatches
UNION ALL
SELECT * FROM pii_hits
ORDER BY event_id, break_type, property_name
```

Every branch has the same five columns: `event_id`, `event_name`, `break_type`, `property_name`, `detail`. `UNION ALL` requires that. The sort makes the report stable from run to run.

### 1.6 The funnel SQL and `LAG` (`FUNNEL_SQL`, lines 97–138)

The funnel answers a different question from the schema checks. Schema asks "was this event well formed?" Funnel asks "did this user skip a step?"

Three CTEs, then a filter.

#### `step_events`

```sql
SELECT
    b.event_id,
    b.event_name,
    f.step_index,
    json_extract_string(b.properties_json, '$.user_id') AS user_id
FROM bronze_events b
JOIN funnel_steps f ON b.event_name = f.event_name
WHERE json_extract_string(b.properties_json, '$.user_id') IS NOT NULL
  AND length(trim(json_extract_string(b.properties_json, '$.user_id'))) > 0
```

Only events whose name is a funnel step are kept. A `page_view` cannot break the funnel. Events with a null or blank `user_id` are dropped. The demo purchases have no `user_id`, so they never enter this query. That is the mechanical reason the demo score stays 50.

`json_extract_string(..., '$.user_id')` reads one key out of the JSON text. It does not require `user_id` to be a required property of `purchase`. The funnel needs an identity even when the schema check for that event is about `amount` and `currency`.

#### `first_hit`

```sql
SELECT user_id, step_index, event_name, MIN(event_id) AS event_id
FROM step_events
GROUP BY user_id, step_index, event_name
```

A user may fire `add_to_cart` twice. The funnel cares whether the step happened, not how many times. `MIN(event_id)` keeps the earliest line so the report can point at a real row.

#### `with_previous` and `LAG`

```sql
LAG(step_index) OVER (
    PARTITION BY user_id
    ORDER BY step_index
) AS previous_step_seen
```

`LAG` is "the previous row's value in this window."

- `PARTITION BY user_id` restarts the sequence for each person. User A's steps are never compared with user B's.
- `ORDER BY step_index` orders the steps the user actually fired, by their position in the funnel, not by the time they arrived. If the file has purchase before add-to-cart, the window still lines the steps up as 1, then 2, then 3. The check is "which steps exist for this user," not "were they in timestamp order." Say that clearly. It is a presence check along the defined sequence.

For the first step a user reached, `LAG` is `NULL`, because there is no previous row.

#### The break rule

```sql
FROM with_previous w
JOIN funnel_steps prev ON prev.step_index = w.step_index - 1
WHERE w.step_index > 1
  AND (w.previous_step_seen IS NULL OR w.previous_step_seen <> w.step_index - 1)
```

Translation:

- Ignore step 1. You cannot skip a step before the start.
- Look up the name of the step that *should* have come immediately before this one (`step_index - 1`).
- If the previous step this user actually has is null, or is not exactly that previous index, this row is a funnel break.
- `property_name` in the finding is the skipped step's event name, not a JSON key. The report sentence is "funnel break, `add_to_cart` never fired for this user."
- `break_type` is the exact string `Funnel Break`. The UI badge map depends on that spelling.

Work the test fixture. It is the example to draw on a whiteboard.

| User | Events they fired | What `LAG` sees | Finding |
| --- | --- | --- | --- |
| `skip_cart` | only `checkout_started` (step 2) | previous is `NULL` | Funnel break. Skipped `add_to_cart`. |
| `skip_checkout` | only `purchase` (step 3) | previous is `NULL` | Funnel break. Skipped `checkout_started`. |
| `complete` | steps 1, 2, and 3 | step 2 sees 1, step 3 sees 2 | No break. |

`skip_checkout` does **not** also get an `add_to_cart` finding. The rule flags the missing *immediate* previous step of a step that did fire. One skipped hop, one finding. A purchase that skipped both cart and checkout is one break, attributed to the missing checkout, because that is the step directly before purchase. You should be able to defend that. It avoids double-charging one broken journey.

Those two breaks are the whole fixture. Schema checks pass because the purchase has a numeric amount and a currency, and the other events have `user_id`. `100 - 20 = 80`. That is `test_funnel_breaks_when_a_user_skips_a_step`.

### 1.7 From SQL rows to findings, then the score (lines 239–267)

```python
findings_frame = connection.execute(FINDINGS_SQL).fetchdf()
funnel_frame = connection.execute(FUNNEL_SQL).fetchdf()
if not funnel_frame.empty:
    findings_frame = pd.concat([findings_frame, funnel_frame], ignore_index=True)
```

The two queries stay separate so an empty funnel frame does not disturb the quality findings. `fetchdf()` returns a Pandas frame. `pd.concat` stacks them. Funnel rows are appended after the quality rows.

Each row becomes a dict:

- `event_id` is cast to a plain `int` so Jinja and JSON do not see a numpy type.
- `property_name` goes through `_blank_to_none`. DuckDB often returns an empty or `NaN` value for the SQL `NULL` on unknown events. The tests expect Python `None` for that field. `_blank_to_none` converts `None` and Pandas `NaN` to `None`, and leaves real names alone.
- `describe()` writes the one-sentence `summary` a human reads. Unknown, missing, type mismatch, funnel, and PII each have their own sentence. The PII sentence does not include the raw value.

Then:

```python
health_score = max(0, 100 - POINTS_PER_BREAK * len(findings))
```

Count the findings. Multiply by 10. Subtract from 100. If that would go negative, the score is 0. Eleven breaks is 0, not -10. The product never shows a negative health score.

`indicator` on the result dict is coarse: `"green"` only when the score is exactly 100, otherwise `"red"`. The Streamlit gauge is finer. Do not confuse the two in an interview.

- Result `indicator`: green at 100, red otherwise. The Jinja report uses this idea in places, and the test asserts `indicator == "red"` for the demo.
- Dashboard gauge in `app.py`: red below 70, amber from 70 through 80, green above 80. The demo score of 50 is Critical. A funnel-only score of 80 is Watch, because 80 is not greater than 80.

`executive_summary` is filled by calling `generate_summary(findings)` here, before the function returns. If the model is unavailable, this field is the fallback sentence. The score is already computed.

If the caller passed a `report_path`, `_write_report` renders `src/report_template.html` with Jinja and writes that file. Autoescape is on, so a `'` in a summary becomes an HTML entity in the file. The test unescapes before comparing sentences. The Streamlit dashboard does not use this template. It builds a second HTML document. Both show the same score and the same findings. The download button serves the Jinja file, not the iframe document.

`main()` at the bottom of the file is the command-line entry. `python -m src.scorer` scores the demo files and prints the score and the five sentences. The web app does not go through `main()`. It imports `score`.

---

## 2. The AI integration (`src/ai_summary.py`)

The whole module is one function. That is a feature. The audit cannot be blocked by a large client, and a PM can explain every branch.

### 2.1 What is loaded (lines 1–12)

- `os.getenv` reads `OPENAI_API_KEY` from the process environment.
- `load_dotenv` reads a `.env` file at the repository root. By default, `load_dotenv` does **not** override a variable that is already set in the environment.
- `FALLBACK` is the exact string `Upgrade to Pro to unlock AI-driven insights.`
- `openai` is the official Python SDK. The call later uses `openai.chat.completions.create`. There is no custom HTTP client.

### 2.2 The fallback, in the order the code checks it

```python
def generate_summary(findings: list) -> str:
    load_dotenv(ROOT / ".env")
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key or api_key == "my_key_here":
        return FALLBACK
```

Return the fallback immediately when:

1. The variable is missing or empty.
2. The variable is still the placeholder `my_key_here`. That placeholder is documentation, not a credential. Treating it as "no key" means a half-finished setup does not call the API and fail in front of a user.

The function returns before constructing the prompt. No network call.

### 2.3 The prompt, and why it is shaped this way (line 21)

The prompt is one sentence block, then `.format(findings=findings)` substitutes the finding list where the text says `{findings}`.

The instruction has four deliberate parts. This is the prompt engineering. You can recite it.

1. **Role.** "You are a Senior Data Product Manager at a top-tier tech company." The model is told who is speaking, not merely asked for a summary. That pushes the voice toward impact and priority instead of a restatement of the JSON.
2. **Evidence.** "The following data quality issues were found: {findings}." The model does not invent a batch. It has to talk about the list Keel already computed. The list is the Python objects: event id, event name, break type, property name, detail, and the human summary. It does not include the raw property value, so the email address itself is not pasted into the prompt. The summary only says the field looks like personal data.
3. **Structure.** Two paragraphs, with jobs. Paragraph 1 is business impact: bad metrics, broken funnels, security risk. Paragraph 2 is a prioritized engineering plan: what to fix first. A PM reading the card should be able to forward paragraph 2 to an engineer.
4. **Tone.** "Professional, direct, and urgent." No cheerleading, no "great question," no hedge-filled essay.

The message is sent as a **system** message, not a user message:

```python
messages=[{"role": "system", "content": prompt}]
```

There is no separate user turn. The system message both sets the role and carries the findings. That is enough for `gpt-4o-mini` to answer.

### 2.4 The API call and the remaining fallbacks (lines 22–34)

```python
response = openai.chat.completions.create(
    model="gpt-4o-mini",
    messages=[{"role": "system", "content": prompt}],
    timeout=20,
)
```

- Model is `gpt-4o-mini`: small, cheap, fast enough for a summary card. The audit itself is still SQL. The model never decides the score.
- `timeout=20` stops a hung request from freezing the Streamlit rerun forever. Twenty seconds is still long for a UI. Say that if asked. A production version would move this off the request path.
- `except Exception` is broad on purpose. A missing package configuration, a 401, a timeout, a network drop, and a malformed response all take the same path: return `FALLBACK`. The page still renders the score and the table. The product choice is "a failed summary is a sales sentence, not a stack trace."
- If the call succeeds but `message.content` is missing or blank, the function also returns `FALLBACK`. An empty card would look broken.
- Otherwise it returns `text.strip()`, so leading or trailing whitespace from the model does not show up in the card.

`score()` always calls this function. With no key, every local demo still gets the fallback sentence. Tests do not require a key, and they do not assert the prose. They assert the five findings and the score.

---

## Remediation Logic

Keel can suggest a code fix for each break. The score still comes from SQL. The snippet is an extra field on the same finding, and it is optional in the sense that a missing API key does not change the score or the five planted bugs.

### The empty field, then the fill

In `src/scorer.py`, every finding dict is built with `fix_snippet` set to `""` before it is appended. That keeps the key present even if snippet generation is skipped. After the health score and the executive summary are computed, a second loop replaces that empty string:

```python
for finding in findings:
    finding["fix_snippet"] = generate_fix_snippet(finding)
```

The summary is generated first, while `fix_snippet` is still empty, so the senior-PM prompt is not stuffed with the Pro placeholder. The HTML report is written after the loop, so the downloaded report contains the snippets.

### `generate_fix_snippet`

`src/ai_summary.py` exposes `has_api_key()`. It loads `.env` and returns true only when `OPENAI_API_KEY` is set and is not the placeholder `my_key_here`. Both the summary and the fix snippet use that check.

`generate_fix_snippet(finding)` asks `gpt-4o-mini` for 3–5 lines of JavaScript or Python that fix that one bug, and nothing else. The prompt includes the event name, break type, property, detail, and human summary. It also shows the house style for a purchase amount that arrived as a string:

```javascript
analytics.track('purchase', { amount: Number(amount), currency: currency });
```

The braces in that example are doubled in the Python format string so `.format()` does not treat them as placeholders.

If there is no usable key, the function never calls the network. It returns exactly:

```text
// Upgrade to Pro to generate the exact code fix.
```

The same string is returned when the API throws or the model replies with blank text. A markdown fence, if the model adds one anyway, is stripped so the report shows code rather than backticks.

The finding passed to the model still does not include the raw property value. A PII row says the field looks like personal data. It does not paste `ada@example.com` into the prompt.

### Where the snippet is shown

`src/report_template.html` adds a **Fix** column. Each row has a `<details>` block labeled "Show fix" and a `<pre><code>` of `finding.fix_snippet`. Jinja autoescape is on, so the snippet is text, not HTML the browser runs.

`app.py` does not put the snippet inside the iframe table. When `has_api_key()` is false, `render_dashboard` adds a banner under the download button: "Want AI-generated code fixes to resolve these issues instantly? Upgrade to Keel Pro for $29/month." The **Upgrade** button is a Streamlit button, not an iframe control, because only Streamlit can call `st.toast("Payment integration coming soon!")`. There is no payment provider in this build. The banner is the teaser.

With no key, `pytest` still sees exactly five quality findings and a score of 50. The new field is extra data. It is not part of the tuple the tests compare.

## 3. The web interface (`app.py`)

Streamlit reruns the whole file from top to bottom on every interaction. There is no separate backend route. Session state is how a value survives the next rerun. If you remember only one thing about the UI, remember that.

### 3.1 Bootstrapping (lines 1–37)

- `ROOT` is the directory that contains `app.py`. If that directory is not on `sys.path`, it is inserted, so `from src.scorer import score` works when you launch `streamlit run app.py`.
- `DEMO_DICTIONARY` and `DEMO_EVENTS` point at the sample files. `REPORT_PATH` is `report.html` in the project root. The download button reads that path.
- `BADGES` maps the scorer's `break_type` strings onto a label and a CSS class. `Funnel Break` must match the SQL string exactly, including the capital letters and the space.
- `st.set_page_config` runs first, before other Streamlit calls. The layout is wide, and the sidebar starts expanded.
- `duckdb` and `pandas` are imported in `app.py` but the page does not query them. The scoring imports live in `src/scorer.py`. `yaml` and `json` *are* used here, for upload validation.

### 3.2 The stylesheet and the sidebar (lines 39–130)

`st.markdown(..., unsafe_allow_html=True)` injects one `<style>` block. There are no blank lines inside that HTML. Streamlit's markdown parser ends an HTML block at a blank line, and the CSS would otherwise leak onto the page as text. That is why the stylesheet looks like one long line group.

What the CSS is for, in product language:

- Page background `#0B0F19`, card slate `#1E293B`, border `#334155`, off-white text, muted gray secondary text.
- Sidebar `#0A192F` with white text.
- Buttons use a purple gradient. File-uploader browse buttons are forced onto that same gradient so they do not stay Streamlit's default white.
- The hamburger, deploy button, footer, and toolbar are hidden.
- Gauge, badge, and table classes exist both here and again inside the iframe. The iframe does not inherit the parent page's CSS, so the dashboard document carries its own copy.

The sidebar is a real `with st.sidebar` block: brand mark, **About Keel**, and the three how-to steps. The steps are written as `1\\. ` so Markdown does not swallow the numbers into a list and drop the text.

### 3.3 Session state (lines 132–134)

```python
if "report_generated" not in st.session_state:
    st.session_state.report_generated = False
```

First visit: no report yet. Later visits in the same browser session keep whatever the last click stored.

Other keys are set only when an audit starts:

- `audit_source`: `"demo"` or `"upload"`.
- `dictionary_bytes` and `events_bytes`: the raw bytes of an upload, so the dashboard can be redrawn after the file widgets are gone.

### 3.4 How Streamlit handles file uploads (lines 315–351)

This block runs only when `report_generated` is false.

```python
dictionary_column, events_column = st.columns(2)
with dictionary_column:
    dictionary_file = st.file_uploader(..., type=["yaml", "yml"])
with events_column:
    events_file = st.file_uploader(..., type=["jsonl"])
```

`st.file_uploader` does not upload to a server you operate. The browser sends the file to the Streamlit process, and the widget returns an `UploadedFile` or `None`. `type=` restricts the picker. The two widgets sit side by side because each is created inside a column.

Under them, a bordered container holds **Run Demo with Planted Bugs**.

The branch order is the product rule:

1. If the demo button was clicked on this run, `run_demo` is true. Set `audit_source` to `"demo"`, set `report_generated` to true, and `st.rerun()`. The rerun is required. Streamlit has already drawn the uploaders during this pass. Setting the flag alone would leave the form and the dashboard on the same screen. The rerun starts the script over, the flag is now true, and only the results branch runs.
2. Else, if both files are present, validate them, and only then set the flag.

Validation, before any score:

- `_dictionary_is_valid` runs `yaml.safe_load`. A parse error shows `Invalid YAML format. Please check your dictionary file.` and returns false. The flag stays false. The user remains on the form.
- `_events_are_valid` reads the text and `json.loads` each non-empty line. A bad line shows `Invalid JSON format in events file. Please check line N.` A file with no JSON objects shows `No events found in the uploaded file.` Either way, no audit starts.

On success the bytes are copied into session state with `getvalue()`. The temp files `data/_upload_dictionary.yaml` and `data/_upload_events.jsonl` are deleted in a `finally` block. They are a scratch pad for validation, not the system of record. Session state is the system of record, because the next screen does not render the uploaders, and Streamlit would otherwise forget the files.

Demo wins if both the button and the files are set on the same run. The `if run_demo` comes first.

### 3.5 The results screen (lines 352–367)

When `report_generated` is true the uploaders and the demo button are not created at all.

- Upload source: write the saved bytes back to the scratch paths, call `_show_report`, delete the scratch files again.
- Any other source, including demo: `_show_report(DEMO_DICTIONARY, DEMO_EVENTS)`.

`_show_report` calls `score(...)`, which recomputes the findings, rewrites `report.html`, and calls the summary function. Then it calls `render_dashboard` with the three fields the UI needs: score, summary, findings.

**Start New Audit** is a normal button under the dashboard. On click it sets `report_generated` back to false and reruns. The next pass takes the form branch. Uploaded bytes may still sit in session state, but nothing reads them until a new valid upload stores fresh bytes.

### 3.6 How `render_dashboard` turns Python into the HTML UI (lines 157–272)

The function does not ask DuckDB anything. It only formats data it was given.

**Escape first.** `html.escape` on the summary, and later on event names, badge labels, and detail sentences. A finding that contained `<script>` would show as text, not run. The summary can come from a model. Treat it as untrusted text.

**Gauge state.** `_gauge_state`:

| Score | Color | Pill |
| --- | --- | --- |
| below 70 | `#EF4444` red | Critical |
| 70 through 80 | `#F59E0B` amber | Watch |
| above 80 | `#10B981` green | Healthy |

The demo is 50, so Critical and red. A perfect batch is Healthy. This threshold is independent of `result["indicator"]` in the scorer.

**Pills.** The function counts only three break types for the chips under the summary: PII, type mismatch, missing property. Unknown events and funnel breaks still appear in the table. They are just not in those three chips. The demo chips read `1 PII Leak`, `1 Type Mismatch`, `2 Missing Properties`.

**Three HTML fragments.**

- Summary card: purple gradient `linear-gradient(135deg, #1E1B4B 0%, #0B0F19 100%)`, an inline SVG sparkle, the escaped summary, the three pills.
- Score card: a ring and the number. The ring is not an image. It is a `conic-gradient` painted in the score color for `score` percent of the circle, then slate for the rest. A radial mask knocks out the center so it looks like a stroke instead of a pie. The number sits in a label on top of that hole.
- Table: one `<tr>` per finding. Columns are event, badge, and the human summary (falling back to `detail`). Badge class comes from `BADGES`. An empty finding list renders one row: "No breaks in this batch."

**One document, then an iframe.** Those fragments are inserted into a full HTML document. The document repeats the dashboard CSS because an iframe does not see the parent stylesheet. Placeholders `__TOP__` and `__TABLE__` are replaced *after* the template string is built. Doing the insert with an f-string would break if a finding contained a `{`.

`st.iframe(html_content, height=800)` embeds that document. It is used instead of `st.markdown` so the SVG and the full markup are not sanitized away. Height is fixed at 800 pixels.

**Download.** After the iframe, the function reads `report.html` from disk and passes those bytes to `st.download_button`. The file name is `keel_audit_report.html` and the MIME type is `text/html`. That file is the Jinja report `score()` just wrote, which includes the same score and the same finding sentences. It is not a copy of the iframe HTML. If someone asks "are the on-screen dashboard and the download the same markup?", the honest answer is no. They are two views of one result.

The function returns the iframe HTML string as well. The page does not use the return value. The side effect is the render.

---

## 4. The enterprise translation (`databricks_job.py`)

Say this sentence first, then the mapping.

The local MVP uses DuckDB so a laptop can score a batch with no cluster and no credentials. `databricks_job.py` is the PySpark version of the four quality checks and the same score formula. It is ready to run where a `SparkSession` exists. This repository does not deploy it, and the file stores no host and no token. The funnel `LAG` query is **not** in the Spark job. If you claim a perfect 1:1 including the funnel, a manager who opens the file will see that you have not.

### 4.1 What "1:1" actually means

| Concern | DuckDB in `src/scorer.py` | Spark in `databricks_job.py` |
| --- | --- | --- |
| Bronze | Pandas frame registered as view `bronze_events`. Properties stay JSON text. | `spark.read.json(events_path)` plus a second read of the raw text lines. |
| Silver | `props` CTE. `json_each` plus `json_type()`. | `from_json` with a schema built from the YAML. Known events only. |
| Unknown events | `NOT IN (SELECT event_name FROM dictionary)`. | `parsed.event` not in the known-event list. Still counted. |
| Missing property | Left join fails, or the JSON type is null. | Raw-line kind is `missing` or `null`. |
| Type mismatch | `json_type` mapped to `number` or `string`, compared with `expected_type`. | Regex on the raw line classifies the original token, compared with `expected_type`. |
| PII | Any string property matching `@`. | Required string properties of known events, `rlike(".*@.*")`. |
| Funnel | `LAG` by user over funnel steps. | Not implemented. |
| Gold | One row per finding, plus `max(0, 100 - 10 × count)`. | One row per event name with counts of each break type, plus the same score formula. |
| Score | `max(0, 100 - POINTS_PER_BREAK * len(findings))` | `max(0, 100 - POINTS_PER_BREAK * findings.count())` |

Same product rule. Different physical plan. Gold is a summary table in Spark and a finding ledger in DuckDB. Both can produce the score. Only DuckDB currently feeds the row-level dashboard.

### 4.2 Bronze in Spark (lines 110–124)

```python
bronze = spark.read.json(events_path)
bronze.createOrReplaceTempView("bronze")
raw_lines = _with_line_number(
    spark.read.text(events_path).select(F.col("value").alias("raw_json"))
)
if bronze.count() != raw_lines.count():
    raise ValueError("JSON reader row count does not match the raw file")
```

`spark.read.json` is the landing read. It infers a type for each field from the file. That inference is exactly the bug Keel exists to catch: a later row cannot tell amount `19.99` from amount `"50"` once both have been coerced into one column. So Bronze keeps two views of the same file.

- `bronze`: the JSON reader, useful as a landed table, unsafe for the type check.
- `raw_lines`: `spark.read.text`, one row per physical line, column `raw_json`. The original characters survive.

`_with_line_number` does `coalesce(1)` so the small batch is one partition, then `zipWithIndex()` to assign `event_id` from 1 in file order. That matches the Pandas `range(1, n + 1)` as closely as a Spark job can, for a single file. The row-count check refuses to continue if the two reads disagree. A silent mismatch would attach the wrong raw line to the wrong event.

`createOrReplaceTempView("bronze")` is the Spark cousin of DuckDB's `CREATE VIEW bronze_events`. It lasts for the session, not as a Delta table. A production job would write Bronze to Delta. The portfolio job stops at temp views so it can run as a single script.

### 4.3 Silver in Spark (lines 65–134)

`schema_from_dictionary` unions every required property across events into one `StructType`.

- `number` becomes `DoubleType`.
- `string` becomes `StringType`.
- If the same property name were declared as both, the code keeps `StringType`, the wider type, so a string form is not dropped by the parser.

The schema is `{ event: string, properties: { ... } }`.

```python
conformed = raw_lines.withColumn("parsed", F.from_json("raw_json", schema))
silver = conformed.where(F.col("parsed.event").isin(known_events)).select(...)
silver.createOrReplaceTempView("silver")
```

`from_json` conforms each raw line to that struct. Silver then drops unknown events. They are not given fake purchase or signup columns. They are counted in a separate unknown-event frame before the drop, so they still affect the score. That matches the DuckDB rule "unknown is its own finding, not a pile of missing properties."

### 4.4 Why the type check uses a regex (lines 94–107)

```python
def _json_kind(property_name: str):
    as_null = rf'"{property_name}"\s*:\s*null'
    as_string = rf'"{property_name}"\s*:\s*"'
    as_number = rf'"{property_name}"\s*:\s*-?\d+(\.\d+)?([eE][+-]?\d+)?'
```

This is the Spark substitute for `json_type()`. It looks at `raw_json`, not at the coerced column.

- `"amount": null` is `null`, treated as missing.
- `"amount": "` means the value is a JSON string. `"50"` is a type mismatch.
- `"amount": 19.99` matches the number pattern.
- No `"amount"` key at all is `missing`.
- Anything else is `other`, which fails a number or string expectation and becomes a type mismatch.

The loops below walk each known event and each required property, and append small frames for missing, mismatch, and, for string fields, PII via `rlike(".*@.*")`. Those frames are `unionByName`'d into `findings`. That union is the Spark version of the DuckDB `UNION ALL`.

PII scope is narrower than DuckDB. Spark only scans required string properties of known events. DuckDB scans every string it exploded. For the planted demo the outcome is the same, because the only `@` is `signup.email`, which is a required string. Do not claim the scans are identical on arbitrary extra keys.

### 4.5 Gold in Spark (lines 182–197)

```sql
SELECT
    event_name,
    SUM(CASE WHEN break_type = 'missing_property' THEN 1 ELSE 0 END) AS missing_properties,
    SUM(CASE WHEN break_type = 'type_mismatch' THEN 1 ELSE 0 END) AS type_mismatches,
    SUM(CASE WHEN break_type = 'pii' THEN 1 ELSE 0 END) AS pii_detections,
    SUM(CASE WHEN break_type = 'unknown_event' THEN 1 ELSE 0 END) AS unknown_events
FROM findings
GROUP BY event_name
ORDER BY event_name
```

Gold is one row per event name, with counts. That is the table you would land in Delta and chart over time. The score is not a column of that query. It is computed in Python from `findings.count()`, with the same floor at 0.

`main()` builds a local `SparkSession` named `keel-tracking-health`, parses `--dictionary` and `--events`, prints the gold frame, and prints the score. It needs a JVM. The laptop tests do not run this file. `pytest` covers the DuckDB path only. Say that before someone assumes CI runs Spark.

The module docstring sketches a Declarative Automation Bundle: a job named `keel-tracking-health`, a quartz cron `0 0 6 * * ?` in `Asia/Bangkok`, and a `spark_python_task` pointing at this file with dictionary and events paths on a Unity Catalog volume. That YAML is documentation inside the docstring. It is not a `databricks.yml` in the repo, and nothing here calls `databricks bundle deploy`.

---

## 5. Interview Q&A prep

These five questions are the ones worth practicing out loud. The answers match the code, including the uncomfortable parts.

### Question 1. Why did you store properties as a JSON string instead of letting the reader infer columns? Is that not slower and harder to query?

**Answer.** The bug we most need to catch is a type lie. In the demo, one purchase sends `amount: 19.99` and another sends `amount: "50"`. Pandas `read_json` and Spark `read.json` will happily coerce a column toward a single type, and then both values look numeric. The finding disappears, and the warehouse quietly accepts bad data.

So Bronze keeps the properties as JSON text. In DuckDB, `json_each` plus `json_type()` classifies the original token as `number` or `string`. In Spark, `spark.read.json` still lands the file, but the type check reads the raw line with a regex, because the inferred column cannot be trusted. The extra cost is a parse per property. For a tracking-health sample that cost is the product. A conformed Silver table is allowed to use real column types only after this check has passed.

### Question 2. You added a checkout funnel. Why is the demo still a score of 50, and how does `LAG` decide a break?

**Answer.** The demo purchases do not have a `user_id`. The funnel query drops any event whose `user_id` is null or blank, so those rows never become funnel findings. The five original bugs stay the five original bugs. I did not want a new feature to silently change a fixture the tests lock. The funnel has its own test file: one user skips the cart, one skips checkout, one completes all three steps. That fixture scores 80, with exactly two funnel breaks.

`LAG(step_index) OVER (PARTITION BY user_id ORDER BY step_index)` is the previous funnel step this same user actually fired. A break is a fired step after step 1 whose previous seen step is missing or is not exactly `step_index - 1`. The finding names the skipped step. A user who jumps from nothing straight to purchase gets one break, for the missing checkout, not two. The check is about which steps exist, ordered by the funnel definition. It does not sort by event time.

### Question 3. You say the PySpark job maps 1:1 to the DuckDB SQL. I opened both files. Where is that not true?

**Answer.** The four quality checks and the score formula map. Unknown event, missing property, type mismatch, and `@` in a string each cost 10 points, floored at 0, in both places. Silver in both places refuses to force an unknown event into another event's schema.

It is not a line-for-line port.

- The funnel `LAG` query exists only in DuckDB. Spark will not catch a skipped checkout.
- DuckDB gold is a row per finding. Spark gold is a count per event name. Same score, different table shape.
- DuckDB scans every string property for `@`. Spark scans required string fields of known events. The demo result matches. An `@` buried in an extra key would not.
- Spark proves types with a regex on the raw line. DuckDB uses `json_type()`. Same intent, different failure modes on exotic JSON.

I would rather describe that gap than call the files identical. The next Spark change is to port `FUNNEL_SQL` into a window on `user_id`.

### Question 4. A score of `100 - 10 × findings` treats a missing currency and a PII leak as equal. How do you defend that to a director?

**Answer.** I would not defend it as a risk model. I would defend it as a contract. Every break is one violated expectation in the dictionary or the funnel, and the number is easy to recompute by hand. The demo is five breaks and a score of 50. An interviewer, a PM, and an engineer can all check that without a weighting meeting.

Severity already exists beside the score. The dashboard colors PII red, type mismatches orange, and missing properties purple, and the summary prompt asks the model to prioritize. The score is the headline. The finding type is the triage. If a customer wanted weights, the change is `POINTS_PER_BREAK` becoming a map from `break_type` to points, in both the DuckDB function and the Spark `findings.count()` line, plus a test that locks the new arithmetic. I would not hide weights inside the SQL until the product owner had signed the scale.

### Question 5. The executive summary calls GPT. What does the user see when the key is missing, the key is a placeholder, or OpenAI times out? And are you sending PII to the model?

**Answer.** They see the score and the table either way. `generate_summary` returns `Upgrade to Pro to unlock AI-driven insights.` when the key is absent, when the key is still `my_key_here`, when the call throws any exception, and when the model returns a blank message. The timeout is 20 seconds. The score was computed before this function's result is needed, and a failure cannot change it.

On PII: the detector looks for `@`, but the finding payload sent to the model does not include the raw property value. The PII detail is `string field matches /@/`, and the human summary says the field looks like personal data. The model sees event name, property name, and that classification. I would still not call that a privacy review. A production version would strip the summary call off the request path, send break types and counts rather than row text, and keep a redaction step in front of the client. The current code chooses "the demo still runs with no key" over "the demo requires an account."

---

## 6. A 90-second script you can say out loud

Keel checks an analytics batch against a dictionary before anyone trusts the dashboard. Pandas loads the JSONL, but I keep properties as JSON text so a string `"50"` does not get coerced into a number. DuckDB registers that frame as Bronze. One SQL statement explodes the JSON and flags unknown events, missing keys, type mismatches, and `@` in strings. A second statement uses `LAG` by `user_id` to catch a checkout step that skipped the step before it. Each finding costs 10 points, floored at zero. The planted file scores 50, and a separate fixture proves the funnel scores 80.

The summary is `gpt-4o-mini` with a senior-PM prompt: impact first, then a fix order. No key, a placeholder key, or any API error returns one fallback sentence. The score never waits on the model to be correct.

Streamlit only collects files and draws the result. After an audit it hides the uploaders, shows the dashboard in an iframe, and offers the Jinja report as a download. The PySpark job repeats the four quality checks for a cluster, using the raw line so Spark's JSON reader cannot hide a type bug. The funnel window is still DuckDB-only, and I can say exactly where I would port it.
