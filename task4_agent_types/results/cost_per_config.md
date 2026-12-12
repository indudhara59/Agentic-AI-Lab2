| config | models | runs | tasks | success_rate | cache_hit_rate | term1_call_cost | billed_cost_gateway | term2_infra_cost | term3_retry_cost_in_term1 | term4_human_cost | call_cost_per_successful_task | total_cost_per_successful_task | mean_latency_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| luna_act_only/bench_full_replay_none_act_only | openai.gpt-6-luna | 2 | 20 | 1.0 | 0.806 | 0.03097 | 0.03063 | 0.011325 | 0 | 200.0 | 0.001548 | 10.0021 | 13.6 |
| luna_react_thought/bench_full_replay_none_react_thought | openai.gpt-6-luna | 2 | 20 | 1.0 | 0.8246 | 0.030571 | 0.03056 | 0.012186 | 0 | 200.0 | 0.001529 | 10.0021 | 14.6 |
| mini_act_only/bench_full_replay_none_act_only | openai.gpt-4o-mini | 2 | 20 | 0.6 | 0.8612 | 0.089451 | 0.089451 | 0.021863 | 0.053459 | 280.0 | 0.007454 | 23.3426 | 26.2 |
| mini_plan_execute/bench_full_replay_none_plan_execute | openai.gpt-4o-mini | 2 | 20 | 0.55 | 0.8184 | 0.206905 | 0.206905 | 0.0356 | 0.160961 | 290.0 | 0.01881 | 26.3857 | 42.7 |
| mini_plan_reflexion/bench_full_replay_none_plan_reflexion | openai.gpt-4o-mini | 2 | 20 | 0.65 | 0.7111 | 0.075721 | 0.075721 | 0.017682 | 0.038621 | 270.0 | 0.005825 | 20.7764 | 21.2 |
| mini_react_thought/bench_full_replay_none_react_thought | openai.gpt-4o-mini | 2 | 20 | 0.5 | 0.9021 | 0.144842 | 0.144842 | 0.029633 | 0.115547 | 300.0 | 0.014484 | 30.0174 | 35.6 |
| mini_reflexion/bench_full_replay_none_reflexion | openai.gpt-4o-mini | 2 | 20 | 0.5 | 0.8057 | 0.125692 | 0.125692 | 0.037501 | 0.104181 | 300.0 | 0.012569 | 30.0163 | 45.0 |
