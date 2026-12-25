package state

import (
	"context"
	"encoding/json"
	"testing"
	"time"
)

func leftoverOwnedAdmissionFixture(t *testing.T, suffix string) (*Store, OwnedBox, string) {
	t.Helper()
	s, source, token := n3ScopedOwnedFixture(t)
	intent, _ := json.Marshal(map[string]string{"box_id": source.UUID, "name": "n3-history-1-renamed"})
	if _, err := s.db.Exec(`INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,native_operation_id,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'SUCCEEDED',3,4)`,
		"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"+suffix, "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"+suffix, "rename-leftover-admission-"+suffix, source.Project, token, token, "rename-leftover-admission-key-"+suffix, "box_rename", "digest", intent, "box:"+source.Name, source.UUID, source.Incarnation, "native-rename"); err != nil {
		t.Fatal(err)
	}
	owned, err := s.OwnedBox(context.Background(), source.Project, source.UUID)
	if err != nil {
		t.Fatal(err)
	}
	return s, owned, token
}

func leftoverCloneAdmission(t *testing.T, s *Store, token string, source OwnedBox, name, key string) error {
	t.Helper()
	in := ScopedCreateIntent{Schema: 2, Project: source.Project, Bridge: "incusbr-1001", Name: name, CPU: 1, MemoryMiB: 256, DiskGiB: 2, Options: json.RawMessage("{}"), CloneSourceID: source.UUID, CloneSourceName: source.Name}
	raw, err := json.Marshal(in)
	if err != nil {
		t.Fatal(err)
	}
	_, err = s.AdmitScoped(context.Background(), Admission{Layer: source.Project, ActorID: token, TokenID: token, Key: key, RequestID: name, Action: "box_create", ResourceKey: "box:" + name, ResourceKeys: []string{"box:" + source.Name}, SafeIntent: raw})
	return err
}

func TestLeftoverAdmissionRejectsCreateNameAfterLaterRename(t *testing.T) {
	ctx := context.Background()

	sNever, never, tokenNever := n3ScopedOwnedFixture(t)
	if err := leftoverCloneAdmission(t, sNever, tokenNever, never, "never-clone-child", "never-renamed-clone-admission-01"); err != nil {
		t.Fatal("never-renamed clone admission lost", err)
	}
	sNeverSnap, neverSnap, tokenNeverSnap := n3ScopedOwnedFixture(t)
	if _, err := sNeverSnap.AdmitScoped(ctx, Admission{Layer: neverSnap.Project, ActorID: tokenNeverSnap, TokenID: tokenNeverSnap, Key: "never-renamed-snapshot-admission-01", RequestID: "never-snapshot", Action: "snapshot_create", ResourceKey: "box:" + neverSnap.Name, BoxUUID: neverSnap.UUID, Incarnation: neverSnap.Incarnation, SafeIntent: []byte(`{"box_id":"` + neverSnap.UUID + `"}`)}); err != nil {
		t.Fatal("never-renamed snapshot admission lost", err)
	}

	sClone, leftover, token := leftoverOwnedAdmissionFixture(t, "c1")
	if err := leftoverCloneAdmission(t, sClone, token, leftover, "leftover-clone-child", "leftover-clone-admission-01"); err == nil {
		t.Fatal("clone admission accepted leftover owned create-time name after a later rename")
	}
	sSnap, leftoverSnap, tokenSnap := leftoverOwnedAdmissionFixture(t, "s1")
	if _, err := sSnap.AdmitScoped(ctx, Admission{Layer: leftoverSnap.Project, ActorID: tokenSnap, TokenID: tokenSnap, Key: "leftover-snapshot-admission-01", RequestID: "leftover-snapshot", Action: "snapshot_create", ResourceKey: "box:" + leftoverSnap.Name, BoxUUID: leftoverSnap.UUID, Incarnation: leftoverSnap.Incarnation, SafeIntent: []byte(`{"box_id":"` + leftoverSnap.UUID + `"}`)}); err == nil {
		t.Fatal("snapshot admission accepted leftover owned create-time name after a later rename")
	}
	sStop, leftoverStop, tokenStop := leftoverOwnedAdmissionFixture(t, "t1")
	if _, err := sStop.AdmitScoped(ctx, Admission{Layer: leftoverStop.Project, ActorID: tokenStop, TokenID: tokenStop, Key: "leftover-stop-admission-01", RequestID: "leftover-stop", Action: "box_stop", ResourceKey: "box:" + leftoverStop.Name, ResourceKeys: []string{"box:" + leftoverStop.UUID}, BoxUUID: leftoverStop.UUID, Incarnation: leftoverStop.Incarnation, SafeIntent: []byte(`{"box_id":"` + leftoverStop.UUID + `"}`)}); err == nil {
		t.Fatal("stop admission accepted leftover owned create-time name after a later rename")
	}
	sPub, leftoverPub, tokenPub := leftoverOwnedAdmissionFixture(t, "p1")
	if _, err := sPub.AdmitScoped(ctx, Admission{Layer: leftoverPub.Project, ActorID: tokenPub, TokenID: tokenPub, Key: "leftover-publish-admission-01", RequestID: "leftover-publish", Action: "image_publish", ResourceKey: "box:" + leftoverPub.Name, BoxUUID: leftoverPub.UUID, Incarnation: leftoverPub.Incarnation, SafeIntent: []byte(`{"source_box_id":"` + leftoverPub.UUID + `"}`)}); err == nil {
		t.Fatal("image_publish admission accepted leftover owned create-time name after a later rename")
	}

	sDone, completed, tokenDone := n3ScopedOwnedFixture(t)
	completed, err := sDone.OwnedBox(ctx, completed.Project, "11111111-1111-4111-8111-000000000003")
	if err != nil {
		t.Fatal(err)
	}
	old := completed.Name
	if err = sDone.RenameOwnedBox(ctx, completed, "n3-history-3-renamed"); err != nil {
		t.Fatal(err)
	}
	intent, _ := json.Marshal(map[string]string{"box_id": completed.UUID, "name": "n3-history-3-renamed"})
	if _, err = sDone.db.Exec(`INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,native_operation_id,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'SUCCEEDED',5,6)`,
		"ccccccccccccccccccccccccccccccc3", "ddddddddddddddddddddddddddddddd3", "rename-completed-admission", completed.Project, tokenDone, tokenDone, "rename-completed-admission-key", "box_rename", "digest", intent, "box:"+old, completed.UUID, completed.Incarnation, "native-rename-3"); err != nil {
		t.Fatal(err)
	}
	completed, err = sDone.OwnedBox(ctx, completed.Project, completed.UUID)
	if err != nil {
		t.Fatal(err)
	}
	if err = leftoverCloneAdmission(t, sDone, tokenDone, completed, "renamed-clone-child", "completed-rename-clone-admission-01"); err != nil {
		t.Fatal("completed rename clone admission lost", err, completed.Name)
	}

	sLegacy := newStore(t)
	_, tok, err := sLegacy.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	const legacyUUID = "11111111-1111-4111-8111-000000000099"
	if err = sLegacy.RegisterOwnedBox(ctx, legacyUUID, "user-1001", "legacy-clone-src", legacyUUID); err != nil {
		t.Fatal(err)
	}
	legacy := OwnedBox{Project: "user-1001", UUID: legacyUUID, Incarnation: legacyUUID, Name: "legacy-clone-src", State: "OWNED"}
	if err = leftoverCloneAdmission(t, sLegacy, tok.ID, legacy, "legacy-clone-child", "legacy-clone-admission-01"); err != nil {
		t.Fatal("legacy clone without a create original lost", err)
	}

	sFix := newStore(t)
	_, tokFix, err := sFix.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	if err = sFix.RegisterOwnedBox(ctx, "fixed-box-uuid", "user-1001", "fixed-box", "fixed-box-uuid"); err != nil {
		t.Fatal(err)
	}
	if _, err = sFix.Admit(ctx, Admission{Layer: "user-1001", ActorID: tokFix.ID, TokenID: tokFix.ID, Key: "non-uuid-admit-fixture-01", RequestID: "non-uuid-admit", Action: "box_stop", ResourceKey: "box:fixed-box", BoxUUID: "fixed-box-uuid", Incarnation: "fixed-box-uuid", SafeIntent: []byte(`{"box_id":"fixed-box-uuid"}`)}); err != nil {
		t.Fatal("non-UUID Admit fixture lost", err)
	}
}
