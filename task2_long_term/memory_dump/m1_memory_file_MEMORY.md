# MEMORY.md

Rules for MEMORY.md (enforced in code, see M1MemoryFile):
- at most 12 entries and 1600 characters; the oldest agent-authored entry goes first
- one entry per key (check_command, config_location, lint_rules, test_layout, pitfall:<command>); a new value
  replaces the old one
- agent-authored entries: lines 'MEMORY: <fact>' in the agent's notes, at most 200 characters each,
  only about how to run checks/tests/lint, configuration, conventions or pitfalls

- [config_location] Configuration lives in project.toml, sections [lumen.<area>] (e.g. [lumen.pipeline]); code reads it via lumen.core.config.  (from seq1_dedupe, read project.toml)
- [check_command] Run the project's checks with `./run_checks.sh` from the repository root (tests + custom lint; it printed 'all checks passed').  (from seq1_dedupe, ran `./run_checks.sh`)
