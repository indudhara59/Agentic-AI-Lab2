| config | models | runs | tasks | success_rate | cache_hit_rate | term1_call_cost | billed_cost_gateway | term2_infra_cost | term3_retry_cost_in_term1 | term4_human_cost | call_cost_per_successful_task | total_cost_per_successful_task | mean_latency_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bench_cascade/bench_full_replay_none_cascade | openai.gpt-4o-mini,openai.gpt-6-luna | 2 | 20 | 0.65 | 0.8701 | 0.1025 | 0.102431 | 0.025656 | 0.078845 | 270.0 | 0.007885 | 20.7791 | 30.8 |
| bench_luna/bench_full_replay_none_react | openai.gpt-6-luna | 2 | 20 | 1.0 | 0.7916 | 0.029643 | 0.029304 | 0.013433 | 0 | 200.0 | 0.001482 | 10.0022 | 16.1 |
| bench_luna_stable/bench_p2_stable_prefix_none_react | openai.gpt-6-luna | 2 | 20 | 1.0 | 0.7477 | 0.030967 | 0.030628 | 0.012169 | 0 | 200.0 | 0.001548 | 10.0022 | 14.6 |
| bench_mini/bench_full_replay_none_react | openai.gpt-4o-mini | 2 | 20 | 0.55 | 0.8262 | 0.069291 | 0.069291 | 0.024285 | 0.042624 | 290.0 | 0.006299 | 26.3721 | 29.1 |
| explore_p2_reshape/explore_p2_observation_shaping_none_react | openai.gpt-6-luna | 2 | 14 | 0.571 | 0.1525 | 0.104674 | 0.104329 | 0.01708 | 0.09394 | 200.0 | 0.013084 | 25.0152 | 29.3 |
| explore_p2_stable/explore_p2_stable_prefix_none_react | openai.gpt-6-luna | 2 | 14 | 0.643 | 0.4127 | 0.071426 | 0.0711 | 0.012085 | 0.064719 | 190.0 | 0.007936 | 21.1204 | 20.7 |
| retry_fresh/bench_full_replay_none_retry_fresh | openai.gpt-4o-mini | 1 | 10 | 0.6 | 0.8589 | 0.126925 | 0.124172 | 0.02312 | 0.109411 | 140.0 | 0.021154 | 23.3583 | 55.5 |
| retry_same_context/bench_full_replay_none_retry_same_context | openai.gpt-4o-mini | 1 | 10 | 0.8 | 0.908 | 0.082264 | 0.082264 | 0.011249 | 0.047305 | 120.0 | 0.010283 | 15.0117 | 27.0 |
