package state

import (
	"context"
	"encoding/json"
	"testing"
	"time"
)

func TestLeftoverRenameTargetOccupancyRejectsCreateAndRename(t *testing.T) {
	ctx := context.Background()

	sNever, never, tokenNever := n3ScopedOwnedFixture(t)
	neverIntent, _ := json.Marshal(ScopedCreateIntent{Schema: 2, Project: never.Project, Bridge: "incusbr-1001", Name: "never-fresh-occupancy", CPU: 1, MemoryMiB: 256, DiskGiB: 2, Options: json.RawMessage("{}")})
	if _, err := sNever.AdmitScoped(ctx, Admission{Layer: never.Project, ActorID: tokenNever, TokenID: tokenNever, Key: "never-renamed-create-occupancy-01", RequestID: "never-create-occupancy", Action: "box_create", ResourceKey: "box:never-fresh-occupancy", SafeIntent: neverIntent}); err != nil {
		t.Fatal("never-renamed create of unused name lost", err)
	}
	sNeverRename, neverRename, tokenNeverRename := n3ScopedOwnedFixture(t)
	otherNever, err := sNeverRename.OwnedBox(ctx, neverRename.Project, "11111111-1111-4111-8111-000000000002")
	if err != nil {
		t.Fatal(err)
	}
	if _, err = sNeverRename.AdmitScoped(ctx, Admission{Layer: otherNever.Project, ActorID: tokenNeverRename, TokenID: tokenNeverRename, Key: "never-renamed-rename-occupancy-01", RequestID: "never-rename-occupancy", Action: "box_rename", ResourceKey: "box:" + otherNever.Name, ResourceKeys: []string{"box:never-rename-fresh"}, BoxUUID: otherNever.UUID, Incarnation: otherNever.Incarnation, SafeIntent: []byte(`{"box_id":"` + otherNever.UUID + `","name":"never-rename-fresh"}`)}); err != nil {
		t.Fatal("never-renamed rename of unused name lost", err)
	}

	sCreate, leftover, token := leftoverOwnedAdmissionFixture(t, "o1")
	createIntent, _ := json.Marshal(ScopedCreateIntent{Schema: 2, Project: leftover.Project, Bridge: "incusbr-1001", Name: "n3-history-1-renamed", CPU: 1, MemoryMiB: 256, DiskGiB: 2, Options: json.RawMessage("{}")})
	if _, err = sCreate.AdmitScoped(ctx, Admission{Layer: leftover.Project, ActorID: token, TokenID: token, Key: "leftover-create-rename-target-01", RequestID: "leftover-create-rename-target", Action: "box_create", ResourceKey: "box:n3-history-1-renamed", SafeIntent: createIntent}); err == nil {
		t.Fatal("box_create accepted leftover rename-target name after a later rename")
	}
	sRename, leftoverRename, tokenRename := leftoverOwnedAdmissionFixture(t, "o2")
	other, err := sRename.OwnedBox(ctx, leftoverRename.Project, "11111111-1111-4111-8111-000000000002")
	if err != nil {
		t.Fatal(err)
	}
	if _, err = sRename.AdmitScoped(ctx, Admission{Layer: leftoverRename.Project, ActorID: tokenRename, TokenID: tokenRename, Key: "leftover-rename-rename-target-01", RequestID: "leftover-rename-rename-target", Action: "box_rename", ResourceKey: "box:" + other.Name, ResourceKeys: []string{"box:n3-history-1-renamed"}, BoxUUID: other.UUID, Incarnation: other.Incarnation, SafeIntent: []byte(`{"box_id":"` + other.UUID + `","name":"n3-history-1-renamed"}`)}); err == nil {
		t.Fatal("box_rename accepted leftover rename-target name after a later rename")
	}

	sDone, completed, tokenDone := n3ScopedOwnedFixture(t)
	completed, err = sDone.OwnedBox(ctx, completed.Project, "11111111-1111-4111-8111-000000000003")
	if err != nil {
		t.Fatal(err)
	}
	old := completed.Name
	if err = sDone.RenameOwnedBox(ctx, completed, "n3-history-3-renamed"); err != nil {
		t.Fatal(err)
	}
	intent, _ := json.Marshal(map[string]string{"box_id": completed.UUID, "name": "n3-history-3-renamed"})
	if _, err = sDone.db.Exec(`INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,native_operation_id,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'SUCCEEDED',5,6)`,
		"ccccccccccccccccccccccccccccccoc", "ddddddddddddddddddddddddddddddoc", "rename-completed-occupancy", completed.Project, tokenDone, tokenDone, "rename-completed-occupancy-key", "box_rename", "digest", intent, "box:"+old, completed.UUID, completed.Incarnation, "native-rename-occupancy"); err != nil {
		t.Fatal(err)
	}
	doneIntent, _ := json.Marshal(ScopedCreateIntent{Schema: 2, Project: completed.Project, Bridge: "incusbr-1001", Name: "n3-history-3-renamed", CPU: 1, MemoryMiB: 256, DiskGiB: 2, Options: json.RawMessage("{}")})
	if _, err = sDone.AdmitScoped(ctx, Admission{Layer: completed.Project, ActorID: tokenDone, TokenID: tokenDone, Key: "completed-create-current-occupancy-01", RequestID: "completed-create-current", Action: "box_create", ResourceKey: "box:n3-history-3-renamed", SafeIntent: doneIntent}); err == nil {
		t.Fatal("completed rename create of current name lost occupancy")
	}
	oldIntent, _ := json.Marshal(ScopedCreateIntent{Schema: 2, Project: completed.Project, Bridge: "incusbr-1001", Name: old, CPU: 1, MemoryMiB: 256, DiskGiB: 2, Options: json.RawMessage("{}")})
	if _, err = sDone.AdmitScoped(ctx, Admission{Layer: completed.Project, ActorID: tokenDone, TokenID: tokenDone, Key: "completed-create-old-occupancy-01", RequestID: "completed-create-old", Action: "box_create", ResourceKey: "box:" + old, SafeIntent: oldIntent}); err != nil {
		t.Fatal("completed rename create of historical create-time name lost", err, old)
	}

	sDoneRename, completedRename, tokenDoneRename := n3ScopedOwnedFixture(t)
	completedRename, err = sDoneRename.OwnedBox(ctx, completedRename.Project, "11111111-1111-4111-8111-000000000003")
	if err != nil {
		t.Fatal(err)
	}
	oldRename := completedRename.Name
	if err = sDoneRename.RenameOwnedBox(ctx, completedRename, "n3-history-3-renamed"); err != nil {
		t.Fatal(err)
	}
	intent, _ = json.Marshal(map[string]string{"box_id": completedRename.UUID, "name": "n3-history-3-renamed"})
	if _, err = sDoneRename.db.Exec(`INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,native_operation_id,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'SUCCEEDED',5,6)`,
		"ccccccccccccccccccccccccccccccor", "ddddddddddddddddddddddddddddddor", "rename-completed-rename-occupancy", completedRename.Project, tokenDoneRename, tokenDoneRename, "rename-completed-rename-occupancy-key", "box_rename", "digest", intent, "box:"+oldRename, completedRename.UUID, completedRename.Incarnation, "native-rename-occupancy-2"); err != nil {
		t.Fatal(err)
	}
	otherDone, err := sDoneRename.OwnedBox(ctx, completedRename.Project, "11111111-1111-4111-8111-000000000002")
	if err != nil {
		t.Fatal(err)
	}
	if _, err = sDoneRename.AdmitScoped(ctx, Admission{Layer: otherDone.Project, ActorID: tokenDoneRename, TokenID: tokenDoneRename, Key: "completed-rename-old-occupancy-01", RequestID: "completed-rename-old", Action: "box_rename", ResourceKey: "box:" + otherDone.Name, ResourceKeys: []string{"box:" + oldRename}, BoxUUID: otherDone.UUID, Incarnation: otherDone.Incarnation, SafeIntent: []byte(`{"box_id":"` + otherDone.UUID + `","name":"` + oldRename + `"}`)}); err != nil {
		t.Fatal("completed rename sibling rename to historical create-time name lost", err, oldRename)
	}
}

func TestLeftoverRenameTargetOccupiedReturnsOnStoreHandle(t *testing.T) {
	ctx := context.Background()
	s, leftover, _ := leftoverOwnedAdmissionFixture(t, "h8")
	hangCtx, cancel := context.WithTimeout(ctx, 2*time.Second)
	defer cancel()
	occupied, err := leftoverRenameTargetOccupied(hangCtx, s.db, leftover.Project, "n3-history-1-renamed")
	if err != nil || !occupied {
		t.Fatal("leftoverRenameTargetOccupied hung or missed leftover rename-target occupancy on MaxOpenConns=1 store handle", occupied, err)
	}
}
