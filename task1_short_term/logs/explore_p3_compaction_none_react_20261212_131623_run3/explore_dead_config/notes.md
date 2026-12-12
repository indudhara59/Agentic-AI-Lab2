## [auto] Summary of compacted steps (compaction 2, steps 2-2)
STATE: `project.toml` defines these `[lumen]` dotted keys: `pipeline.batch_size`, `pipeline.fail_fast`, `pipeline.default_stages`, `io.csv_delimiter`, `io.encoding`, `io.null_marker`, `lint.forbid_print`, `lint.require_docstrings`, `lint.max_line_length`, `validation.strict`, `validation.max_errors`, `legacy.coerce_enabled`, `reporting.format`, `reporting.destination`, `telemetry.endpoint`.

`src/lumen/core/config.py` loads the entire `lumen` table into `_CACHE` and exposes `Config.get(key)` for dotted-key lookup. A broad Python search for `lumen|\\[lumen\\]` returned many matches but was truncated; it did not establish which individual keys are read. No key has yet been confirmed unused or used.

NEXT STEPS:
1. Read the rest of `src/lumen/core/config.py`, especially `get_config()` and cache-loading code.
2. Search `src/`, `tools/`, and `tests/` for each dotted key, relevant leaf names, and `get_config().get(...)` or other indirect config access patterns.
3. Inspect candidate matches to distinguish actual reads from comments/tests/config declarations.
4. Return only never-read keys as a list of strings.

LEARNINGS: `project.toml` has nested `[lumen.*]` tables; keys are accessed in dotted form. `list_files` and `read_file` worked. Broad searches can be truncated, so use targeted searches and reads.
