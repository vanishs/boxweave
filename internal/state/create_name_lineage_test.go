package state

import (
	"context"
	"encoding/json"
	"path/filepath"
	"strings"
	"testing"
)

func TestCreateNameLineageAfterRename(t *testing.T) {
	ctx := context.Background()
	s, a, create, _, target := n3OwnedCreateForRepair(t)
	ok, name, err := createNameLineageOK(ctx, s.db, a.Layer, target.UUID, target.Incarnation, "alpha")
	if err != nil || !ok || name != "alpha" {
		t.Fatal(ok, name, err)
	}
	box, err := s.OwnedBox(ctx, a.Layer, target.UUID)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.RenameOwnedBox(ctx, box, "beta"); err != nil {
		t.Fatal(err)
	}
	ok, _, err = createNameLineageOK(ctx, s.db, a.Layer, target.UUID, target.Incarnation, "beta")
	if err != nil || ok {
		t.Fatal("rename without a successful rename original accepted", ok, err)
	}
	intent, _ := json.Marshal(map[string]string{"box_id": target.UUID, "name": "beta"})
	if _, err = s.db.Exec(`INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,native_operation_id,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'SUCCEEDED',3,4)`,
		"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", "rename-beta", a.Layer, a.ActorID, a.TokenID, "rename-beta-key", "box_rename", "digest", intent, "box:alpha", target.UUID, target.Incarnation, "native-rename"); err != nil {
		t.Fatal(err)
	}
	ok, name, err = createNameLineageOK(ctx, s.db, a.Layer, target.UUID, target.Incarnation, "beta")
	if err != nil || !ok || name != "alpha" {
		t.Fatal(ok, name, err)
	}
	pin, status, err := readLifecycleRecoveryPin(ctx, s.db, RecoveryTarget{Layer: a.Layer, UUID: target.UUID, Incarnation: target.Incarnation, Resource: "box:beta"})
	if err != nil || status != "PINNED" || pin.IPv4 == "" {
		t.Fatal(pin, status, err)
	}
	if _, status, err = readLifecycleRecoveryPin(ctx, s.db, RecoveryTarget{Layer: a.Layer, UUID: target.UUID, Incarnation: target.Incarnation, Resource: "box:gamma"}); err != nil || status != "CONFLICT" {
		t.Fatal("unrelated name accepted as current pin resource", status, err)
	}
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = validateDeleteAdmission(ctx, tx, Admission{Layer: a.Layer, BoxUUID: target.UUID, Incarnation: target.Incarnation, ResourceKey: "box:beta"}); err != nil {
		tx.Rollback()
		t.Fatal("delete admission still requires the historical create name", err)
	}
	tx.Rollback()
	ledger, err := s.ReadNativeNetworkLedger(ctx, a.Layer)
	if err != nil || len(ledger.Boxes) != 1 || !ledger.Boxes[0].CreateLineageCurrent() || ledger.Boxes[0].HistoricalCreateName() != "alpha" || ledger.Boxes[0].Name != "beta" {
		t.Fatal(ledger, err)
	}
	if got := n3NetworkIssuesForBox(t, s, a, target.UUID); len(got) != 0 {
		t.Fatal("renamed Box reported as lineage mismatch", got)
	}
	if _, err = s.db.Exec("UPDATE operations SET resource_key='box:tampered' WHERE id=?", create.ID); err != nil {
		t.Fatal(err)
	}
	got := n3NetworkIssuesForBox(t, s, a, target.UUID)
	if len(got) != 1 || got[0].Reason != "NETWORK_CREATE_LINEAGE_MISMATCH" {
		t.Fatal("tampered create resource hidden", got)
	}
}

func TestReplayAfterRenameKeepsOriginalReceipt(t *testing.T) {
	ctx := context.Background()
	s, a, _, _, target := n3OwnedCreateForRepair(t)
	box, err := s.OwnedBox(ctx, a.Layer, target.UUID)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.RenameOwnedBox(ctx, box, "beta"); err != nil {
		t.Fatal(err)
	}
	intent, _ := json.Marshal(map[string]string{"box_id": target.UUID, "name": "beta"})
	if _, err = s.db.Exec(`INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,native_operation_id,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'SUCCEEDED',3,4)`,
		"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", "rename-beta", a.Layer, a.ActorID, a.TokenID, "rename-beta-key", "box_rename", "digest", intent, "box:alpha", target.UUID, target.Incarnation, "native-rename"); err != nil {
		t.Fatal(err)
	}
	stopIntent := []byte(`{"box_id":"` + target.UUID + `"}`)
	stop, err := s.AdmitScoped(ctx, Admission{Layer: a.Layer, ActorID: a.ActorID, TokenID: a.TokenID, Key: "rename-replay-stop-key-01", RequestID: "stop", Action: "box_stop", ResourceKey: "box:beta", ResourceKeys: []string{"box:" + target.UUID}, BoxUUID: target.UUID, Incarnation: target.Incarnation, SafeIntent: stopIntent})
	if err != nil {
		t.Fatal(err)
	}
	renamed, err := s.OwnedBox(ctx, a.Layer, target.UUID)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.RenameOwnedBox(ctx, renamed, "gamma"); err != nil {
		t.Fatal(err)
	}
	replayed, err := s.Replay(ctx, Admission{Layer: a.Layer, ActorID: a.ActorID, TokenID: a.TokenID, Key: "rename-replay-stop-key-01", Action: "box_stop", ResourceKey: "box:gamma", ResourceKeys: []string{"box:" + target.UUID}, BoxUUID: target.UUID, Incarnation: target.Incarnation, SafeIntent: stopIntent})
	if err != nil || !replayed.Duplicate || replayed.ID != stop.ID {
		t.Fatal("exact original replay after rename failed", replayed, err)
	}
	again, err := s.AdmitScoped(ctx, Admission{Layer: a.Layer, ActorID: a.ActorID, TokenID: a.TokenID, Key: "rename-replay-stop-key-01", RequestID: "stop-retry", Action: "box_stop", ResourceKey: "box:gamma", ResourceKeys: []string{"box:" + target.UUID}, BoxUUID: target.UUID, Incarnation: target.Incarnation, SafeIntent: stopIntent})
	if err != nil || !again.Duplicate || again.ID != stop.ID {
		t.Fatal("exact original admission after rename failed", again, err)
	}
	if _, err = s.Replay(ctx, Admission{Layer: a.Layer, ActorID: a.ActorID, TokenID: a.TokenID, Key: "rename-replay-stop-key-01", Action: "box_stop", ResourceKey: "box:gamma", ResourceKeys: []string{"box:" + target.UUID}, BoxUUID: target.UUID, Incarnation: target.Incarnation, SafeIntent: []byte(`{"box_id":"ffffffffffffffffffffffffffffffff"}`)}); err == nil {
		t.Fatal("different intent replayed original")
	}
}

func TestCreateNameLineageIncludesHistoricalCloneName(t *testing.T) {
	ctx := context.Background()
	s, a, _, _, target := n3OwnedCreateForRepair(t)
	box, err := s.OwnedBox(ctx, a.Layer, target.UUID)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.RenameOwnedBox(ctx, box, "beta"); err != nil {
		t.Fatal(err)
	}
	intent, _ := json.Marshal(map[string]string{"box_id": target.UUID, "name": "beta"})
	if _, err = s.db.Exec(`INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,native_operation_id,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'SUCCEEDED',3,4)`,
		"cccccccccccccccccccccccccccccccc", "dddddddddddddddddddddddddddddddd", "rename-beta-2", a.Layer, a.ActorID, a.TokenID, "rename-beta-key-2", "box_rename", "digest", intent, "box:alpha", target.UUID, target.Incarnation, "native-rename"); err != nil {
		t.Fatal(err)
	}
	renamed, err := s.OwnedBox(ctx, a.Layer, target.UUID)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.RenameOwnedBox(ctx, renamed, "gamma"); err != nil {
		t.Fatal(err)
	}
	intent, _ = json.Marshal(map[string]string{"box_id": target.UUID, "name": "gamma"})
	if _, err = s.db.Exec(`INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,native_operation_id,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'SUCCEEDED',5,6)`,
		"eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee", "ffffffffffffffffffffffffffffffff", "rename-gamma", a.Layer, a.ActorID, a.TokenID, "rename-gamma-key", "box_rename", "digest", intent, "box:beta", target.UUID, target.Incarnation, "native-rename-2"); err != nil {
		t.Fatal(err)
	}
	for _, name := range []string{"alpha", "beta", "gamma"} {
		ok, err := s.CreateNameLineageIncludes(ctx, a.Layer, target.UUID, target.Incarnation, "gamma", name)
		if err != nil || !ok {
			t.Fatal(name, ok, err)
		}
	}
	ok, err := s.CreateNameLineageIncludes(ctx, a.Layer, target.UUID, target.Incarnation, "gamma", "delta")
	if err != nil || ok {
		t.Fatal("unrelated historical name accepted", ok, err)
	}
	action, raw, found, err := s.OriginalActorIntent(ctx, a.Layer, a.ActorID, a.Key)
	if err != nil || !found || action != "box_create" || len(raw) == 0 {
		t.Fatal(action, found, err)
	}
}

func TestReadRecoveryTargetFollowsRenameLineage(t *testing.T) {
	ctx := context.Background()
	s, a, _, _, target := n3OwnedCreateForRepair(t)
	box, err := s.OwnedBox(ctx, a.Layer, target.UUID)
	if err != nil {
		t.Fatal(err)
	}
	stopIntent := []byte(`{"box_id":"` + target.UUID + `"}`)
	stop, err := s.AdmitScoped(ctx, Admission{Layer: a.Layer, ActorID: a.ActorID, TokenID: a.TokenID, Key: "rename-recovery-stop-key-01", RequestID: "stop", Action: "box_stop", ResourceKey: "box:alpha", ResourceKeys: []string{"box:" + target.UUID}, BoxUUID: target.UUID, Incarnation: target.Incarnation, SafeIntent: stopIntent})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Unknown(ctx, stop.ID, "ADMITTED", "TEST_UNKNOWN"); err != nil {
		if err = s.Claim(ctx, stop.ID); err != nil {
			t.Fatal(err)
		}
		if err = s.Unknown(ctx, stop.ID, "DISPATCHING", "TEST_UNKNOWN"); err != nil {
			t.Fatal(err)
		}
	}
	if err = s.RenameOwnedBox(ctx, box, "beta"); err != nil {
		t.Fatal(err)
	}
	intent, _ := json.Marshal(map[string]string{"box_id": target.UUID, "name": "beta"})
	if _, err = s.db.Exec(`INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,native_operation_id,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'SUCCEEDED',3,4)`,
		"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", "rename-beta-recovery", a.Layer, a.ActorID, a.TokenID, "rename-beta-recovery-key", "box_rename", "digest", intent, "box:alpha", target.UUID, target.Incarnation, "native-rename"); err != nil {
		t.Fatal(err)
	}
	got, err := s.ReadRecoveryTarget(ctx, a.Layer, stop.ID)
	if err != nil || got.Name != "beta" || got.Resource != "box:alpha" || !got.NameLineageOK || !RecoveryBoxResourceMatches(got) || got.LifecyclePinStatus != "PINNED" {
		t.Fatal(got, err)
	}
}

func TestDiagnosticSnapshotReadLedgerAfterRename(t *testing.T) {
	ctx := context.Background()
	s, a, _, _, target := n3OwnedCreateForRepair(t)
	box, err := s.OwnedBox(ctx, a.Layer, target.UUID)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.RenameOwnedBox(ctx, box, "beta"); err != nil {
		t.Fatal(err)
	}
	intent, _ := json.Marshal(map[string]string{"box_id": target.UUID, "name": "beta"})
	if _, err = s.db.Exec(`INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,native_operation_id,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'SUCCEEDED',3,4)`,
		"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", "rename-beta-diagnostic", a.Layer, a.ActorID, a.TokenID, "rename-beta-diagnostic-key", "box_rename", "digest", intent, "box:alpha", target.UUID, target.Incarnation, "native-rename"); err != nil {
		t.Fatal(err)
	}
	path := strings.TrimSuffix(s.ExecArchiveDir(), ".exec-archive")
	if path == "" || filepath.Base(path) != "ledger.db" {
		t.Fatal(path)
	}
	snap, err := OpenDiagnosticSnapshot(ctx, path)
	if err != nil {
		t.Fatal(err)
	}
	defer snap.Close()
	ledger, err := snap.ReadLedger(ctx, a.Layer, "SCOPED_V2", "bwbr0")
	if err != nil {
		t.Fatal("query-only diagnostic ledger could not read renamed Box issues", err)
	}
	for _, issue := range ledger.Activity.Issues {
		if issue.Reason == "NETWORK_CREATE_LINEAGE_MISMATCH" {
			t.Fatal("renamed Box reported as lineage mismatch on diagnostic snapshot", ledger.Activity.Issues)
		}
	}
}

func TestIssuesLineageRejectsStaleNameAfterLaterRename(t *testing.T) {
	ctx := context.Background()
	s, a, _, _, target := n3OwnedCreateForRepair(t)
	box, err := s.OwnedBox(ctx, a.Layer, target.UUID)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.RenameOwnedBox(ctx, box, "beta"); err != nil {
		t.Fatal(err)
	}
	intent, _ := json.Marshal(map[string]string{"box_id": target.UUID, "name": "beta"})
	if _, err = s.db.Exec(`INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,native_operation_id,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'SUCCEEDED',3,4)`,
		"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", "rename-beta-stale", a.Layer, a.ActorID, a.TokenID, "rename-beta-stale-key", "box_rename", "digest", intent, "box:alpha", target.UUID, target.Incarnation, "native-rename"); err != nil {
		t.Fatal(err)
	}
	intent, _ = json.Marshal(map[string]string{"box_id": target.UUID, "name": "gamma"})
	if _, err = s.db.Exec(`INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,native_operation_id,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'SUCCEEDED',5,6)`,
		"eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee", "ffffffffffffffffffffffffffffffff", "rename-gamma-stale", a.Layer, a.ActorID, a.TokenID, "rename-gamma-stale-key", "box_rename", "digest", intent, "box:beta", target.UUID, target.Incarnation, "native-rename-2"); err != nil {
		t.Fatal(err)
	}
	ok, _, err := createNameLineageOK(ctx, s.db, a.Layer, target.UUID, target.Incarnation, "beta")
	if err != nil || ok {
		t.Fatal("linear reader accepted a stale current name", ok, err)
	}
	creates, renames, err := loadProjectNameLineage(ctx, s.db, a.Layer)
	if err != nil {
		t.Fatal(err)
	}
	fromProject, _ := createNameLineageFromProject(creates, renames, target.UUID, target.Incarnation, "beta")
	reaches := issuesRenameChainReaches(creates[lineageKey(target.UUID, target.Incarnation)].resource, "beta", target.UUID, renames[lineageKey(target.UUID, target.Incarnation)])
	if fromProject || reaches {
		t.Fatal("issues or native lineage accepted a stale current name", fromProject, reaches)
	}
	got := n3NetworkIssuesForBox(t, s, a, target.UUID)
	found := false
	for _, issue := range got {
		if issue.Reason == "NETWORK_CREATE_LINEAGE_MISMATCH" {
			found = true
		}
	}
	if !found {
		t.Fatal("stale current name hidden from issues", got)
	}
}

func TestIssuesLineageRejectsCreateNameAfterLaterRename(t *testing.T) {
	ctx := context.Background()
	s, a, _, _, target := n3OwnedCreateForRepair(t)
	intent, _ := json.Marshal(map[string]string{"box_id": target.UUID, "name": "beta"})
	if _, err := s.db.Exec(`INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,native_operation_id,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'SUCCEEDED',3,4)`,
		"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", "rename-beta-create-shortcut", a.Layer, a.ActorID, a.TokenID, "rename-beta-create-shortcut-key", "box_rename", "digest", intent, "box:alpha", target.UUID, target.Incarnation, "native-rename"); err != nil {
		t.Fatal(err)
	}
	ok, _, err := createNameLineageOK(ctx, s.db, a.Layer, target.UUID, target.Incarnation, "alpha")
	if err != nil || ok {
		t.Fatal("create-time name accepted after later successful rename", ok, err)
	}
	creates, renames, err := loadProjectNameLineage(ctx, s.db, a.Layer)
	if err != nil {
		t.Fatal(err)
	}
	fromProject, _ := createNameLineageFromProject(creates, renames, target.UUID, target.Incarnation, "alpha")
	reaches := issuesRenameChainReaches(creates[lineageKey(target.UUID, target.Incarnation)].resource, "alpha", target.UUID, renames[lineageKey(target.UUID, target.Incarnation)])
	if fromProject || reaches {
		t.Fatal("native or issues reader accepted create-time name after later successful rename", fromProject, reaches)
	}
	got := n3NetworkIssuesForBox(t, s, a, target.UUID)
	found := false
	for _, issue := range got {
		if issue.Reason == "NETWORK_CREATE_LINEAGE_MISMATCH" {
			found = true
		}
	}
	if !found {
		t.Fatal("create-time name hidden from issues after later successful rename", got)
	}
	ledger, err := s.ReadNativeNetworkLedger(ctx, a.Layer)
	if err != nil || len(ledger.Boxes) != 1 || ledger.Boxes[0].CreateLineageCurrent() {
		t.Fatal("native inventory accepted create-time name after later successful rename", ledger, err)
	}
}

func TestRecoveryPinRejectsLeftoverCreateNameAfterLaterRename(t *testing.T) {
	ctx := context.Background()
	s, a, _, _, target := n3OwnedCreateForRepair(t)
	intent, _ := json.Marshal(map[string]string{"box_id": target.UUID, "name": "beta"})
	if _, err := s.db.Exec(`INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,native_operation_id,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'SUCCEEDED',3,4)`,
		"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", "rename-beta-pin-leftover", a.Layer, a.ActorID, a.TokenID, "rename-beta-pin-leftover-key", "box_rename", "digest", intent, "box:alpha", target.UUID, target.Incarnation, "native-rename"); err != nil {
		t.Fatal(err)
	}
	if _, status, err := readLifecycleRecoveryPin(ctx, s.db, RecoveryTarget{Layer: a.Layer, UUID: target.UUID, Incarnation: target.Incarnation, Resource: "box:alpha"}); err != nil || status != "CONFLICT" {
		t.Fatal("recovery pin accepted leftover create-time name after later successful rename", status, err)
	}
}

func TestRecoveryPinKeepsHistoricalCreateResourceAfterCompletedRename(t *testing.T) {
	ctx := context.Background()
	s, a, _, _, target := n3OwnedCreateForRepair(t)
	box, err := s.OwnedBox(ctx, a.Layer, target.UUID)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.RenameOwnedBox(ctx, box, "beta"); err != nil {
		t.Fatal(err)
	}
	intent, _ := json.Marshal(map[string]string{"box_id": target.UUID, "name": "beta"})
	if _, err = s.db.Exec(`INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,native_operation_id,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'SUCCEEDED',3,4)`,
		"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", "rename-beta-pin-historical", a.Layer, a.ActorID, a.TokenID, "rename-beta-pin-historical-key", "box_rename", "digest", intent, "box:alpha", target.UUID, target.Incarnation, "native-rename"); err != nil {
		t.Fatal(err)
	}
	pin, status, err := readLifecycleRecoveryPin(ctx, s.db, RecoveryTarget{Layer: a.Layer, UUID: target.UUID, Incarnation: target.Incarnation, Resource: "box:beta"})
	if err != nil || status != "PINNED" || pin.IPv4 == "" {
		t.Fatal("completed rename recovery pin refused", pin, status, err)
	}
	if pin, status, err = readLifecycleRecoveryPin(ctx, s.db, RecoveryTarget{Layer: a.Layer, UUID: target.UUID, Incarnation: target.Incarnation, Resource: "box:alpha"}); err != nil || status != "PINNED" || pin.IPv4 == "" {
		t.Fatal("historical recovery pin refused after completed rename", pin, status, err)
	}
}
