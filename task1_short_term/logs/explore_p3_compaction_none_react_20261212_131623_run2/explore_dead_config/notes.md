## [auto] Summary of compacted steps (compaction 2, steps 2-2)
STATE: `project.toml` defines these `[lumen]` keys:
`pipeline.batch_size`, `pipeline.fail_fast`, `pipeline.default_stages`, `io.csv_delimiter`, `io.encoding`, `io.null_marker`, `lint.forbid_print`, `lint.require_docstrings`, `lint.max_line_length`, `validation.strict`, `validation.max_errors`, `legacy.coerce_enabled`, `reporting.format`, `reporting.destination`, `telemetry.endpoint`.

`src/lumen/core/config.py` loads the `[lumen]` section and provides dotted-key access through `Config.get()`. A broad Python search showed reads of `pipeline.default_stages`, `pipeline.fail_fast`, and `pipeline.batch_size` in `src/lumen/core/pipeline.py`. Search results were truncated, so the unused keys have not been determined.

NEXT STEPS:
1. Search all files under `src/`, `tools/`, and `tests/` for each remaining dotted key, including dynamic or indirect config reads.
2. Return only the keys with no code reads, as a list of strings.

LEARNINGS: `project.toml` contains nested tables, so compare dotted key names rather than table names. The broad `search_code` query (`lumen|config|\[lumen\]`, `*.py`, `max_results: 100`) truncates output and is insufficient to establish that a key is unused.
