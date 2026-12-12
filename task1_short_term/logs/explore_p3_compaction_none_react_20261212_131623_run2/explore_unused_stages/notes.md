## [auto] Summary of compacted steps (compaction 7, steps 26-28)
STATE:
- Task: identify registered stage names (`@register(...)`) that are never used by any test under `tests/`—not imported, instantiated, or looked up with `get_stage`. Final response must be a list of strings.
- Implementations are under `src/lumen/transforms/`; tests are under `tests/`.
- `search_code` found registrations including `clip_max_amount`, `clip_max_price`, `clip_alt_score`, `clip_max_weight`, `clip_min_amount`, `clip_min_count`, `clip_min_price`, `clip_min_score`, `clip_min_value`, `default_fill_amount`, `default_alt_count`, `default_alt_value`, `default_fill_weight`, `drop_field_amount`, `drop_field_price`, `drop_field_value`, and `drop_field_weight`. The full registration output was truncated.
- Names can differ from filenames/classes: `clip_max_score.py` registers `clip_alt_score`; `default_fill_count.py` registers `default_alt_count`; `default_fill_value.py` registers `default_alt_value`.
- Candidates with no test matches in focused searches so far: `clip_min_amount`, `default_alt_count`, `default_fill_weight`, `filter_eq_score`, `filter_eq_weight`, `filter_gt_score`, `scale_price`, `to_text_count`, `scale_alt_weight`. These still need comprehensive verification.
- A test search confirmed use of `clip_max_amount`, `clip_max_price`, `clip_alt_score`, and `clip_max_weight`.

NEXT STEPS:
1. Get every registered name from all `src/lumen/transforms/*.py` files; prior `@register` search (`max_results: 100`) was truncated.
2. Search all Python files under `tests/` for each registered name; check imports, instantiation, and `get_stage` calls, including cases where the test refers to a class/file rather than registration name.
3. Return only unused registry names as a list of strings.

LEARNINGS:
- `search_code` and `list_files` results can truncate. Use focused searches or inspect files individually.
- The `tests/**/*.py` glob may miss files; verify the complete test inventory.
- `tests/integration/test_pipeline_end_to_end.py` imports `lumen.transforms` for registration setup; this alone is not individual-stage use.
