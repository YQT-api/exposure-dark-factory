# S1C approved

I reviewed the HTTP handlers, exposure and read helpers, affected tests and RUN.md against SPEC.md. I ran `cd stage-1 && PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD" python3 -m unittest discover -v`. All 29 tests passed in 18.280s, including the previous 20. `git diff --check` exited 0 with no output.

1. **Pass.** Scan and publication both opened exposures. Numeric boundaries, overlapping ranges and affected version changes kept one lifetime. Fixed versions and removal closed it. Reopening on day 7 reset fix-by to 14.
2. **Pass.** All eight severity boundaries passed. Exploitation preserved deadlines. Day 8 equaled the high severity deadline and day 9 made it overdue. Refusal and replay preserved accepted time.
3. **Pass.** Changes validated both optional fields and required a key. Auth, path, body, key reuse and stale-time precedence passed. Reload preserved history, scans and deadlines.
4. **Pass.** Exact advisory and deployment reads covered unscanned defaults, sorted packages, ownership and unknown IDs. Reads left memory and disk unchanged.
5. **Pass.** Team and deployment filters, tuple ordering, exclusive and absent cursors, limits and invalid queries passed. The default page returned 100 of 101 with only A100 on the final page.
6. **Pass.** Four open exposures yielded risk 903, then 6573 after exploitation and 31773 after the deadline. Criticality changes and closures reduced risk to 13617, 4539 and zero.
7. **Pass.** Four injected replacement failures preserved state and disk. After SIGKILL exit -9, restart reproduced four reads and eight mutation responses byte for byte, including the stale refusal. Replay left disk unchanged.

I also used the ExposureTests HTTP fixture to flag exploitation on day zero before scanning. Closing and reopening on day 8 moved risk from 4500 to zero and back to 4500. The owning team's encoded cursor returned opened_day 8, fix_by 15, exploited true and overdue false. Docker and full-scale verification remain outside this review.
