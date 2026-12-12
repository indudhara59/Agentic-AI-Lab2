## [auto] Summary of compacted steps (compaction 10, steps 27-27)
STATE:
Task: identify registry names declared with `@register(...)` that no test under `tests/` imports, instantiates, or looks up with `get_stage`.

Partial registration inventory known: `clip_max_amount`, `clip_max_price`, `clip_alt_score`, `clip_max_weight`, `clip_min_amount`, `clip_min_count`, `clip_min_price`, `clip_min_score`, `clip_min_value`, `default_fill_amount`, `default_alt_count`, `default_alt_value`, `default_fill_weight`, `drop_field_amount`, `drop_field_price`, `drop_field_value`, `drop_field_weight`. Inventory continues beyond these.

Candidates previously found with no test matches: `clip_min_amount`, `filter_eq_score`, `filter_eq_weight`, `filter_gt_score`, `offset_weight`. Verify before finalizing.

Tests are known to use many listed names, including clip names other than `clip_min_amount`; `default_fill_amount`, `default_alt_value`; all four listed drop-field names; `filter_eq_amount`, `filter_gt_amount`, `filter_gt_price`, `filter_gt_value`; `offset_count`, `offset_score`, `offset_value`; `rename_amount`, `rename_alt_count`, `rename_score`, `rename_weight`; `round_to_count`, `round_to_price`, `round_to_weight`; `tag_count`, `tag_price`, `tag_value`; and several `to_text_*` stages.

NEXT STEPS:
1. Retrieve the full `@register(...)` inventory from `src/lumen/transforms/`, using smaller searches.
2. Search `tests/**/*.py` for every exact registered name, including imports, instantiation, and `get_stage` lookups.
3. Recheck candidates and return only unused names as a list of strings.

LEARNINGS:
Broad `search_code` results truncate. Recent searches covered batches of clip/default/drop, filter, offset/rename, round/scale, and tag/to-text names, but outputs were truncated, so absence of a visible match is not proof. Use narrow queries or inspect files directly.
