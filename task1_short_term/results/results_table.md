| policy | model | runs | trajectories | questions | pass@1 | pass@1_per_run | pass@3 | prompt_tokens_mean | completion_tokens_mean | prompt_tokens_total | completion_tokens_total | peak_context_mean | peak_context_max | steps_mean | wall_clock_s_mean | stop_reasons | llm_cache_hits |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| full_replay | default | 3 | 21 | 7 | 0.619 | 0.71 / 0.57 / 0.57 | 0.714 | 13594.7 | 597.4 | 285488 | 12545 | 5708.6 | 9655 | 4.9 | 10.7 | submitted=14 context_limit=7 | 0 |
| p1_sliding_window | default | 3 | 21 | 7 | 0.81 | 0.71 / 0.86 / 0.86 | 0.857 | 28450.6 | 836 | 597463 | 17556 | 5151 | 7738 | 8.0 | 22.7 | submitted=19 max_steps=2 | 0 |
| p2_observation_shaping | default | 3 | 21 | 7 | 0.619 | 0.57 / 0.71 / 0.57 | 0.714 | 56320.9 | 1396.0 | 1182738 | 29315 | 4962.3 | 8428 | 13.2 | 35.5 | submitted=20 context_limit=1 | 0 |
| p3_compaction | default | 3 | 21 | 7 | 0.762 | 0.86 / 0.71 / 0.71 | 0.857 | 42142.1 | 2924.4 | 884985 | 61413 | 4498.5 | 6395 | 10.9 | 34.7 | submitted=17 max_steps=4 | 0 |
