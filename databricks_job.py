"""PySpark medallion job. Same four checks and the same score as src/scorer.py.

Bronze lands the raw file with spark.read.json(). Silver conforms each line with
from_json() and a schema built from the YAML dictionary, then drops unknown
events. Gold counts missing properties, type mismatches, @ in string fields,
and the unknown events that Silver removed. The score is 100 minus 10 points
per break, floored at 0.

This file is the Databricks shape of the local DuckDB pipeline. It does not
connect to a workspace and it stores no tokens.

Deploy it with a Declarative Automation Bundle (DAB), formerly an Asset Bundle.
A bundle is a databricks.yml next to this file. The CLI validates and deploys
that YAML as a job. A daily schedule is a quartz expression on the job, not a
server running on a laptop. Sketch, not executed from this repo:

    resources:
      jobs:
        keel_tracking_health:
          name: keel-tracking-health
          schedule:
            quartz_cron_expression: "0 0 6 * * ?"
            timezone_id: Asia/Bangkok
          tasks:
            - task_key: score_batch
              spark_python_task:
                python_file: ../databricks_job.py
                parameters:
                  - --dictionary
                  - /Volumes/keel/tracking/landing/dictionary.yaml
                  - --events
                  - /Volumes/keel/tracking/landing/events.jsonl

    targets:
      dev:
        mode: development
        default: true

On a laptop the commands are `databricks bundle validate` and, only with a
workspace you intend to use, `databricks bundle deploy --target dev`. Free
Edition can run the scheduled job for a portfolio proof. It is not the app server.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import yaml
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import DoubleType, StringType, StructField, StructType

ROOT = Path(__file__).resolve().parent
POINTS_PER_BREAK = 10


def load_dictionary(dictionary_path: str) -> dict:
    document = yaml.safe_load(Path(dictionary_path).read_text())
    if "events" not in document:
        raise ValueError("dictionary.yaml must contain an events map")
    return document


def schema_from_dictionary(dictionary: dict) -> StructType:
    """Union of required properties. number -> double, string -> string."""
    fields: dict[str, object] = {}
    for spec in dictionary["events"].values():
        for name, expected in spec["required"].items():
            spark_type = DoubleType() if expected == "number" else StringType()
            # A property declared as both types cannot be a double, or the string
            # form would be dropped. Keep the wider type.
            if name in fields and type(fields[name]) is not type(spark_type):
                spark_type = StringType()
            fields[name] = spark_type
    properties = StructType(
        [StructField(name, fields[name], True) for name in sorted(fields)]
    )
    return StructType(
        [
            StructField("event", StringType(), True),
            StructField("properties", properties, True),
        ]
    )


def _with_line_number(frame: DataFrame) -> DataFrame:
    """File order for one batch. coalesce(1) keeps a single JSONL partition together."""
    single = frame.coalesce(1)
    indexed = single.rdd.zipWithIndex().map(lambda pair: (*pair[0], pair[1] + 1))
    return indexed.toDF(frame.columns + ["event_id"])


def _json_kind(property_name: str):
    """Original JSON kind. spark.read.json() would coerce amount "50" and hide the break."""
    key = rf'"{property_name}"\s*:'
    as_null = rf'"{property_name}"\s*:\s*null'
    as_string = rf'"{property_name}"\s*:\s*"'
    as_number = rf'"{property_name}"\s*:\s*-?\d+(\.\d+)?([eE][+-]?\d+)?'
    raw = F.col("raw_json")
    return (
        F.when(raw.rlike(as_null), F.lit("null"))
        .when(raw.rlike(as_string), F.lit("string"))
        .when(raw.rlike(as_number), F.lit("number"))
        .when(~raw.rlike(key), F.lit("missing"))
        .otherwise(F.lit("other"))
    )


def run(spark: SparkSession, dictionary_path: str, events_path: str) -> tuple[DataFrame, int]:
    dictionary = load_dictionary(dictionary_path)
    known_events = list(dictionary["events"].keys())
    schema = schema_from_dictionary(dictionary)

    # Bronze: raw landing with the JSON reader. It infers one type per field, so
    # a later row cannot tell amount 19.99 from amount "50". The raw line keeps
    # that token for the type check. Both reads must see the same row count.
    bronze = spark.read.json(events_path)
    bronze.createOrReplaceTempView("bronze")
    raw_lines = _with_line_number(
        spark.read.text(events_path).select(F.col("value").alias("raw_json"))
    )
    if bronze.count() != raw_lines.count():
        raise ValueError("JSON reader row count does not match the raw file")

    # Silver: conform to the dictionary schema and keep known events only.
    conformed = raw_lines.withColumn("parsed", F.from_json("raw_json", schema))
    silver = conformed.where(F.col("parsed.event").isin(known_events)).select(
        "event_id",
        "raw_json",
        F.col("parsed.event").alias("event_name"),
        F.col("parsed.properties").alias("properties"),
    )
    silver.createOrReplaceTempView("silver")

    finding_frames: list[DataFrame] = []
    unknown = conformed.where(~F.col("parsed.event").isin(known_events)).select(
        "event_id",
        F.col("parsed.event").alias("event_name"),
        F.lit("unknown_event").alias("break_type"),
        F.lit(None).cast("string").alias("property_name"),
    )
    finding_frames.append(unknown)

    for event_name, spec in dictionary["events"].items():
        subset = silver.where(F.col("event_name") == event_name)
        for property_name, expected in spec["required"].items():
            kind = _json_kind(property_name)
            labeled = subset.withColumn("actual_type", kind)
            missing = labeled.where(F.col("actual_type").isin("missing", "null")).select(
                "event_id",
                "event_name",
                F.lit("missing_property").alias("break_type"),
                F.lit(property_name).alias("property_name"),
            )
            mismatched = labeled.where(
                ~F.col("actual_type").isin("missing", "null", expected)
            ).select(
                "event_id",
                "event_name",
                F.lit("type_mismatch").alias("break_type"),
                F.lit(property_name).alias("property_name"),
            )
            finding_frames.extend([missing, mismatched])
            if expected == "string":
                pii = labeled.where(
                    (F.col("actual_type") == "string")
                    & F.col(f"properties.{property_name}").rlike(".*@.*")
                ).select(
                    "event_id",
                    "event_name",
                    F.lit("pii").alias("break_type"),
                    F.lit(property_name).alias("property_name"),
                )
                finding_frames.append(pii)

    findings = finding_frames[0]
    for frame in finding_frames[1:]:
        findings = findings.unionByName(frame)
    findings.createOrReplaceTempView("findings")

    # Gold: one row per event type, plus the same score as the local scorer.
    gold = spark.sql(
        """
        SELECT
            event_name,
            SUM(CASE WHEN break_type = 'missing_property' THEN 1 ELSE 0 END) AS missing_properties,
            SUM(CASE WHEN break_type = 'type_mismatch' THEN 1 ELSE 0 END) AS type_mismatches,
            SUM(CASE WHEN break_type = 'pii' THEN 1 ELSE 0 END) AS pii_detections,
            SUM(CASE WHEN break_type = 'unknown_event' THEN 1 ELSE 0 END) AS unknown_events
        FROM findings
        GROUP BY event_name
        ORDER BY event_name
        """
    )
    health_score = max(0, 100 - POINTS_PER_BREAK * findings.count())
    return gold, health_score


def main() -> None:
    parser = argparse.ArgumentParser(description="Score a tracking batch on Spark.")
    parser.add_argument("--dictionary", default=str(ROOT / "data" / "dictionary.yaml"))
    parser.add_argument("--events", default=str(ROOT / "data" / "events.jsonl"))
    args = parser.parse_args()

    spark = SparkSession.builder.appName("keel-tracking-health").getOrCreate()
    gold, health_score = run(spark, args.dictionary, args.events)
    gold.show(truncate=False)
    print(f"health_score={health_score}")


if __name__ == "__main__":
    main()
