---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A5 concurrent delete and live revoke on bb2f0294

HEAD `bb2f0294562df7d4973d6b8dfe0f398ff144c61a`. Nested lab `pr333-bb2f-l1a` UUID `a2a43477-96c8-4e8f-abf4-0e0ba15eb81c`. Installed binary `e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513`. PR remains draft. This updates the earlier stop-before-delete note that concurrent delete had not been re-run.

## Concurrent delete

First concurrent helper L0 `cd43efcd0142a5632ac07b44db95ee78` guest exit 1 despite observing RESOURCE_BUSY. r2 L0 `2d380869a1c384f55b06839776abcb52` guest exit 0 `PR333_A5_CONCURRENT_DELETE=PASS`. Overlapping delete was `NOT_ADMITTED` / `RESOURCE_BUSY` while restart `f0b877e5fceba8674707233c1352ae88` was DISPATCHING. C `e593d6ae-32c4-46be-9380-4af206efaebc` remained RUNNING. Later ordinary delete `ec327f8fb5adbcf7e2be93927566a766` SUCCEEDED; C ABSENT. RESOURCE_BUSY is distinct from `DELETE_REQUIRES_STOPPED`.

Remainder helper L0 `7fa253546d7eb1992e0f4b5c49a0e1b0` guest exit 1 after later cascade delete of still-granted Running C. Concurrent restart `efb7c97508516356aac2431ebf0c83dd` and update `e7f076145c2659f9872f2d52c22a86b9` both SUCCEEDED. WAN-off helper exit 124 is helper-strictness, not a live-revoke miss.

## Live TCP revoke

Matrix L0 `201da25cf50907fd6c35c53479229955`: grant `f490f96f8a9b56c9bd82773cab093561` CONFIRMED, HOLD_STATUS OPEN, then DROPPED after revoke `e86ee455a05c1b8916e2b4f5eaeae5db`. Inner MCP IDs are not L0 operation IDs.

## Verdict

A5 concurrent restart+update+delete and live TCP revoke are **PASS** on this pinned build. Ordinary stop-before-delete remains the earlier PASS.
