---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A5 stop-before-delete on bb2f0294

HEAD `bb2f0294562df7d4973d6b8dfe0f398ff144c61a`. Nested lab `pr333-bb2f-l1a` UUID `a2a43477-96c8-4e8f-abf4-0e0ba15eb81c`. Installed binary `e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513`, commit `bb2f0294…`. PR remains draft.

## Cascade vs ordinary delete

Earlier remainder deleted still-granted Running C `pr333-bb2f-a5c` UUID `6d81ecc6-92c8-4642-8d0f-f3926abbd76c` with cascade original `4cd45108d2eefdbfa826385d06c6e2eb` SUCCEEDED. Native absence `f1c34b8354ff28a09ecac6d94011b1b7` `Instance not found`. That is cascade delete, not the ordinary delete after revoke.

## Ordinary delete after revoke

Disposable D `pr333-bb2f-a5d` UUID `a61f2432-3893-41bb-b5e4-4fd8ca44048c` create `450af37db7ea3682315990cb968f4350`, wait `8c52264119a0edda74c3dc463aa5d008`. Grant `40920b8d7d7ceec8ce75b7580ac00f72`. Revoke `c32653c931a6b7ba00450cadcdc57472` left D REVOKED. Running delete original `adc9d2738dd18a7908868cf20b4c3379` FAILED `DELETE_REQUIRES_STOPPED` with `native_operation_id` null. D remained `Status: RUNNING`. RESOURCE_BUSY was not observed on this delete.

Stop `d24e7b8026d37523fab0d668977349a0` left `Status: STOPPED`. Ordinary delete `019ab7cc537d600c11f4f94e92a4919c` SUCCEEDED. Native `Instance not found`. Leftover A→B grant revoked `aa99aec3166d752f919af92b38273f64`. Final A peers: B REVOKED. Cleanup helper `e90afd62ca77d6eceb9f45c780a67cde` `PR333_BB2F_A5_STOP_DELETE=PASS`.

Live TCP/UDP revoke, internet toggle with peer retention, concurrent restart+update and concurrent delete are recorded in `internal/pr333-bb2f0294-a5-concurrent-revoke.md`.

## Verdict

A5 ordinary running delete after revoke, stop, native absence and final revoked rows: **PASS** on bb2f0294. Cascade delete of a still-granted Running Box remains a separate allowed path.
