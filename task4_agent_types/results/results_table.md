| config | runs | success_rate | success_per_run | tokens_per_task | steps_per_task | wall_clock_s_per_task | call_cost_per_successful_task | total_cost_per_successful_task | stops |
|---|---|---|---|---|---|---|---|---|---|
| luna_act_only | 2 | 1 | 1.00 / 1.00 | 34685 | 7.5 | 13.6 | 0.001548 | 10.0021 | submitted=20 |
| luna_react_thought | 2 | 1 | 1.00 / 1.00 | 32405 | 7.3 | 14.6 | 0.001529 | 10.0021 | submitted=20 |
| mini_act_only | 2 | 0.6 | 0.60 / 0.60 | 48749 | 12.9 | 26.2 | 0.007454 | 23.3426 | max_steps=3 submitted=17 |
| mini_plan_execute | 2 | 0.55 | 0.60 / 0.50 | 101952 | 13.6 | 42.7 | 0.01881 | 26.3857 | max_steps=3 submitted=16 token_budget=1 |
| mini_plan_reflexion | 2 | 0.65 | 0.60 / 0.70 | 32108 | 8.7 | 21.2 | 0.005825 | 20.7764 | submitted=20 |
| mini_react_thought | 2 | 0.5 | 0.50 / 0.50 | 78670 | 12.7 | 35.6 | 0.014484 | 30.0174 | max_steps=3 submitted=17 |
| mini_reflexion | 2 | 0.5 | 0.50 / 0.50 | 58992 | 15.8 | 45.0 | 0.012569 | 30.0163 | max_steps=5 submitted=15 |
