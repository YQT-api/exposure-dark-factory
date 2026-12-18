# Stage 4A baseline copy — APPROVED

Reviewed Builder commit `8369c04f6f99132486839c8e0e42d8fc65263de5` against the SPEC-4 opening baseline gate, before any extension.

1. **Verbatim copy — PASS.** `git diff --exit-code --no-ext-diff ec2f9b3:stage-3 8369c04:stage-4 -- . ':(exclude)SPEC-4.md'` exited 0 with no output. All 117 source paths match in path, mode, and blob content.
2. **Spec copy — PASS.** `git show 8369c04:stage-4/SPEC-4.md | cmp - SPEC-4.md` and `cmp SPEC-4.md stage-4/SPEC-4.md` both exited 0.
3. **Scope and freeze — PASS.** The commit's parent is `ec2f9b3`. `git diff-tree --no-commit-id --name-status -r 8369c04` lists exactly 118 additions, all under `stage-4/`. `git diff --exit-code ec2f9b3 8369c04 -- stage-1 stage-2 stage-3` exited 0 with no output. Pre-existing worktree changes outside Stage 4 were left untouched.
4. **No extension before review — PASS.** The committed tree contains only the baseline and spec. `git status --porcelain=v1 --untracked-files=all -- stage-4` was empty before this note.

Approval covers the copy gate only. No service tests were run for this copy-only review. Planner may dispatch the next substage.
