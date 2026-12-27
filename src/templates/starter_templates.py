"""Starter workbench templates."""

from src.contracts import StepSpec, TemplateSpec, TipSpec


STARTER_TEMPLATES = [
    TemplateSpec(
        id="E5",
        title="Quality Gate",
        persona="engineer",
        family="tracking-health",
        summary="Run Keel's reusable quality gate before analytics changes ship.",
        reusable_from_keel=True,
        steps=[
            StepSpec(
                id="quality_gate",
                title="Run Quality Gate",
                description="Audit event payloads against the YAML dictionary.",
                operation_key="quality_gate",
                input_type="yaml_upload",
                tip=TipSpec("Keep the gate strict when downstream metrics depend on the events."),
            ),
        ],
    ),
    TemplateSpec(
        id="C1",
        title="Data Profile & Clean",
        persona="analyst",
        family="data-preparation",
        summary="Profile a dataset, then apply lightweight duplicate and null cleanup.",
        steps=[
            StepSpec(
                id="profile_data",
                title="Profile Data",
                description="Measure missing values, duplicate rows, and column types.",
                operation_key="profile_data",
                input_type="file_upload",
                tip=TipSpec("Start with a profile, because cleaning before diagnosis can hide issues."),
            ),
            StepSpec(
                id="normalize_columns",
                title="Normalize Columns",
                description="Trim names and convert column names to snake_case.",
                operation_key="normalize_columns",
                input_type="none",
                tip=TipSpec("Normalize names before joins or exports."),
            ),
            StepSpec(
                id="drop_duplicates",
                title="Drop Duplicate Rows",
                description="Remove exact duplicate rows.",
                operation_key="drop_duplicates",
                input_type="none",
                tip=TipSpec("Confirm duplicate semantics before dropping records."),
            ),
            StepSpec(
                id="fill_or_drop_nulls",
                title="Handle Null Values",
                description="Fill or drop null values in the selected columns.",
                operation_key="fill_or_drop_nulls",
                input_type="column_select",
                tip=TipSpec("Few careful checks are safer than broad destructive cleanup."),
                optional=True,
            ),
        ],
    ),
    TemplateSpec(
        id="S3",
        title="Scrub & Prep",
        persona="scientist",
        family="data-preparation",
        summary="Apply lightweight hygiene steps before exploratory analysis.",
        steps=[
            StepSpec(
                id="normalize_columns",
                title="Normalize Columns",
                description="Trim names and convert column names to snake_case.",
                operation_key="normalize_columns",
                input_type="none",
                tip=TipSpec("Stable names make downstream feature code easier to maintain."),
            ),
            StepSpec(
                id="fill_or_drop_nulls",
                title="Handle Null Values",
                description="Fill or drop null values before model-ready preprocessing.",
                operation_key="fill_or_drop_nulls",
                input_type="column_select",
                tip=TipSpec("Choose null treatment based on the feature distribution."),
                optional=True,
            ),
            StepSpec(
                id="drop_duplicates",
                title="Drop Duplicate Rows",
                description="Remove exact duplicate rows.",
                operation_key="drop_duplicates",
                input_type="none",
                tip=TipSpec("Inspect duplicates before removing them from training data."),
            ),
        ],
    ),
]
