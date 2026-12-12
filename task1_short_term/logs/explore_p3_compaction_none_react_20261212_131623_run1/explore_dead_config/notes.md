## [auto] Summary of compacted steps (compaction 2, steps 2-2)
STATE: `project.toml` defines these `[lumen]` keys: `pipeline.batch_size`, `pipeline.fail_fast`, `pipeline.default_stages`, `io.csv_delimiter`, `io.encoding`, `io.null_marker`, `lint.forbid_print`, `lint.require_docstrings`, `lint.max_line_length`, `validation.strict`, `validation.max_errors`, `legacy.coerce_enabled`, `reporting.format`, `reporting.destination`, `telemetry.endpoint`. `src/lumen/core/config.py` documents dotted access via `get_config().get("pipeline.batch_size")`; its contents were cut off after line 38. A search for `\[lumen\]|lumen\.` in Python files returned many imports and unrelated matches, with results truncated. No unread keys have been confirmed.

NEXT STEPS:
1. Inspect the remainder of `src/lumen/core/config.py` to understand config loading/access.
2. Search `src/`, `tools/`, and `tests/` for each listed key, including dotted strings, nested dictionary access, and dynamic/config-driven reads.
3. Return the keys never read as a list of dotted strings.

LEARNINGS: `project.toml` and `src/lumen/core/config.py` were successfully read. The broad `lumen.` search is noisy and truncated; targeted searches for the listed keys should be more useful.
