"""Repo mode: review a codebase, dispatch fixer agents, review their work, report to the owner.

Pipeline (see `pipeline.run`):

    repo/
      |
      v
    [1] context        tracked text files, line-numbered, under a char budget
      |
      v
    [2] reviewer       prioritized findings (P0-P3) with file:line evidence
      |
      v
    [3] evidence check deterministic: every quote must exist at its cited lines
      |
      v
    [4] fixer agents   one per finding, in parallel, each in its own git worktree
      |
      v
    [5] review agents  independent lenses (correctness, scope) + deterministic test gate
      |                 request_changes -> fixer retries with the feedback
      v
    [6] owner report   REPORT.md + report.json + one .patch per fix
"""
