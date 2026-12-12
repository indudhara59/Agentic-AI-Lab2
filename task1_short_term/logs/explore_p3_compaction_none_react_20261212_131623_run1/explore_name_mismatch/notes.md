## [auto] Summary of compacted steps (compaction 1, steps 1-2)
STATE: The repository is a Python project with transform modules under `src/lumen/transforms/`; importing that package registers every transform. Registration decorators use `@register("<name>")`. One mismatch is known: `clip_max_score.py` registers as `clip_alt_score`.

NEXT STEPS:
1. Inspect all `@register(...)` decorators in `src/lumen/transforms/*.py`.
2. Compare each registered name with its module name (without `.py`).
3. Return every mismatch as a list of strings in `<module>:<registered name>` format.

LEARNINGS: `search_code` found the decorators, but the search output was truncated at `max_results: 100`; rerun with a higher limit or inspect the transform files in batches to avoid missing mismatches.
