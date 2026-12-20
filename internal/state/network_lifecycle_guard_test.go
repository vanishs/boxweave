package state

import (
	"context"
	"errors"
	"fmt"
	"testing"
	"time"
)

func TestS4B2NativeNetworkDependenciesBlockAllRecyclingLifecycle(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, tok, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	const project = "user-1001"
	grantSQL := "INSERT INTO peer_grants(project,source_uuid,source_incarnation,target_uuid,target_incarnation,desired,status) VALUES (?,?,?,?,?,1,'UNKNOWN')"
	if _, err := s.db.ExecContext(ctx, grantSQL, project, "uuid-a", "uuid-a", "uuid-b", "uuid-b"); err != nil {
		t.Fatal(err)
	}
	for _, action := range []string{"box_delete", "box_update", "box_stop", "box_start"} {
		for _, who := range []string{"uuid-a", "uuid-b"} {
			a := Admission{
				Layer: project, ActorID: tok.ID, TokenID: tok.ID,
				Key:       fmt.Sprintf("s4b2-guard-%s-%s-1116", action, who),
				RequestID: "lifecycle-no-native", Action: action, SafeIntent: []byte("{}"),
				ResourceKey: "box:" + who, BoxUUID: who, Incarnation: who,
			}
			if _, err := s.Admit(ctx, a); !errors.Is(err, ErrResourceLocked) {
				t.Fatalf("unsafe %s of %s with UNKNOWN peer admitted: %v", action, who, err)
			}
		}
	}
	// One unrelated Box must continue independently.
	other := Admission{
		Layer: project, ActorID: tok.ID, TokenID: tok.ID,
		Key: "s4b2-independent-native-lifecycle-1116", RequestID: "independent",
		Action: "box_stop", SafeIntent: []byte("{}"),
		ResourceKey: "box:uuid-c", BoxUUID: "uuid-c", Incarnation: "uuid-c",
	}
	if _, err := s.Admit(ctx, other); err != nil {
		t.Fatalf("foreign independent Box was locked: %v", err)
	}
	if _, err := s.db.ExecContext(ctx, "UPDATE peer_grants SET status='REVOKED' WHERE project=?", project); err != nil {
		t.Fatal(err)
	}
	if _, err := s.db.ExecContext(ctx,
		"INSERT INTO forward_claims(forward_id,project,box_uuid,incarnation,native_device,listen_type,listen_address,listen_port,listen_path,connect_type,connect_port,connect_address,connect_path,state) VALUES(?,?,?,?,?,'tcp','127.0.0.1',8089,'','tcp',8080,'127.0.0.1','','UNKNOWN')",
		"fwd-1", project, "uuid-b", "uuid-b", "proxy-1"); err != nil {
		t.Fatal(err)
	}
	b := Admission{Layer: project, ActorID: tok.ID, TokenID: tok.ID,
		Key: "s4b2-unknown-native-forward-1116", RequestID: "forward",
		Action: "box_delete", SafeIntent: []byte("{}"), ResourceKey: "box:uuid-b",
		BoxUUID: "uuid-b", Incarnation: "uuid-b",
	}
	if _, err := s.Admit(ctx, b); !errors.Is(err, ErrResourceLocked) {
		t.Fatalf("UNKNOWN forward failed to fence Box deletion: %v", err)
	}
	if _, err := s.db.ExecContext(ctx, "UPDATE forward_claims SET state='REVOKED' WHERE forward_id='fwd-1'"); err != nil {
		t.Fatal(err)
	}
	if _, err := s.db.ExecContext(ctx,
		"INSERT INTO network_address_fences(bridge,family,address,project,box_uuid,incarnation,state,observed_at) VALUES(?,?,?, ?,?,?,'QUARANTINED',?)",
		"bw-bridge", "ipv4", "10.81.0.3", project, "uuid-b", "uuid-b", time.Now().UnixNano()); err != nil {
		t.Fatal(err)
	}
	if _, err := s.Admit(ctx, b); !errors.Is(err, ErrResourceLocked) {
		t.Fatalf("QUARANTINED lease failed to fence Box deletion: %v", err)
	}
	// This SQL mutation represents independent reviewed/native proof in a
	// *test fixture*, NOT an exposed product release path.
	if _, err := s.db.ExecContext(ctx,
		"UPDATE network_address_fences SET state='RELEASED' WHERE bridge='bw-bridge'"); err != nil {
		t.Fatal(err)
	}
	if _, err := s.Admit(ctx, b); err != nil {
		t.Fatalf("fully cleared dependencies permanently blocked delete: %v", err)
	}
}

func TestConfirmedPeerGrantAllowsBoxUpdateAndStillBlocksDelete(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, tok, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	const project = "user-1001"
	const boxA = "11111111-1111-4111-8111-111111111111"
	const boxB = "22222222-2222-4222-8222-222222222222"
	const snapID = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
	for _, row := range [][2]string{{boxA, "grant-a"}, {boxB, "grant-b"}} {
		if _, err := s.db.ExecContext(ctx,
			"INSERT INTO owned_boxes(uuid,project,name,incarnation,state,created_at) VALUES(?,?,?,?, 'OWNED', 1)",
			row[0], project, row[1], row[0]); err != nil {
			t.Fatal(err)
		}
	}
	if _, err := s.db.ExecContext(ctx,
		"INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,native_operation_id,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'SUCCEEDED',1,2)",
		snapID, snapID, snapID, project, tok.ID, tok.ID, snapID, "snapshot_create", "digest",
		[]byte(`{"box_id":"`+boxA+`","name":"grant-snap"}`), "box:grant-a", boxA, boxA,
		"33333333-3333-4333-8333-333333333333"); err != nil {
		t.Fatal(err)
	}
	if _, err := s.db.ExecContext(ctx,
		"INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES(?,1,'VERIFYING',?)",
		snapID, "ARCHIVE_CHILD:33333333-3333-4333-8333-333333333333:2026-12-20T00:00:00Z"); err != nil {
		t.Fatal(err)
	}
	settle := func(t *testing.T, id string) {
		t.Helper()
		if _, err := s.db.ExecContext(ctx, "UPDATE operations SET state='SUCCEEDED' WHERE id=?", id); err != nil {
			t.Fatal(err)
		}
	}
	admit := func(t *testing.T, key, action, uuid string) Receipt {
		t.Helper()
		rec, err := s.Admit(ctx, Admission{
			Layer: project, ActorID: tok.ID, TokenID: tok.ID,
			Key: key, RequestID: key, Action: action, SafeIntent: []byte("{}"),
			ResourceKey: "box:" + uuid, BoxUUID: uuid, Incarnation: uuid,
		})
		if err != nil {
			t.Fatalf("%s %s: %v", action, uuid, err)
		}
		return rec
	}

	if _, err := s.db.ExecContext(ctx,
		"INSERT INTO peer_grants(project,source_uuid,source_incarnation,target_uuid,target_incarnation,desired,status) VALUES (?,?,?,?,?,1,'CONFIRMED')",
		project, boxA, boxA, boxB, boxB); err != nil {
		t.Fatal(err)
	}
	update := admit(t, "confirmed-grant-allows-update-a", "box_update", boxA)
	settle(t, update.ID)
	for _, action := range []string{"box_start", "box_restart", "box_stop"} {
		for _, uuid := range []string{boxA, boxB} {
			rec := admit(t, "confirmed-grant-allows-"+action+"-"+uuid[:8], action, uuid)
			settle(t, rec.ID)
		}
	}
	_, err = s.Admit(ctx, Admission{
		Layer: project, ActorID: tok.ID, TokenID: tok.ID,
		Key: "confirmed-grant-blocks-box_rebuild-a", RequestID: "rebuild-a",
		Action: "box_rebuild", SafeIntent: []byte(`{"box_id":"` + boxA + `"}`),
		ResourceKey: "box:grant-a", BoxUUID: boxA, Incarnation: boxA,
	})
	if !errors.Is(err, ErrDependencyReview) {
		t.Fatalf("confirmed grant failed to fence box_rebuild: %v", err)
	}
	_, err = s.Admit(ctx, Admission{
		Layer: project, ActorID: tok.ID, TokenID: tok.ID,
		Key: "confirmed-grant-blocks-snapshot_restore-a", RequestID: "restore-a",
		Action: "snapshot_restore", SafeIntent: []byte(`{"box_id":"` + boxA + `","child_id":"` + snapID + `"}`),
		ResourceKey: "box:grant-a", BoxUUID: boxA, Incarnation: boxA,
	})
	if !errors.Is(err, ErrDependencyReview) {
		t.Fatalf("confirmed grant failed to fence snapshot_restore: %v", err)
	}
	// Production MCP Delete sets CleanupDependencies and uses the existing
	// cascade. A non-cascade Delete admission still refuses a live grant.
	_, err = s.Admit(ctx, Admission{
		Layer: project, ActorID: tok.ID, TokenID: tok.ID,
		Key: "confirmed-grant-blocks-delete-a", RequestID: "delete-a",
		Action: "box_delete", SafeIntent: []byte("{}"),
		ResourceKey: "box:grant-a", BoxUUID: boxA, Incarnation: boxA,
	})
	if !errors.Is(err, ErrDependencyReview) {
		t.Fatalf("confirmed grant failed to fence non-cascade delete: %v", err)
	}

	if _, err := s.db.ExecContext(ctx, "UPDATE peer_grants SET status='REVOKED',desired=0 WHERE project=?", project); err != nil {
		t.Fatal(err)
	}
	del := admit(t, "revoked-grant-allows-delete-a", "box_delete", boxA)
	settle(t, del.ID)
	rebuild, err := s.Admit(ctx, Admission{
		Layer: project, ActorID: tok.ID, TokenID: tok.ID,
		Key: "revoked-grant-allows-rebuild-a", RequestID: "rebuild-after",
		Action: "box_rebuild", SafeIntent: []byte(`{"box_id":"` + boxA + `"}`),
		ResourceKey: "box:grant-a", BoxUUID: boxA, Incarnation: boxA,
	})
	if err != nil {
		t.Fatalf("revoked grant still blocked rebuild: %v", err)
	}
	settle(t, rebuild.ID)
	restore, err := s.Admit(ctx, Admission{
		Layer: project, ActorID: tok.ID, TokenID: tok.ID,
		Key: "revoked-grant-allows-restore-a", RequestID: "restore-after",
		Action: "snapshot_restore", SafeIntent: []byte(`{"box_id":"` + boxA + `","child_id":"` + snapID + `"}`),
		ResourceKey: "box:grant-a", BoxUUID: boxA, Incarnation: boxA,
	})
	if err != nil {
		t.Fatalf("revoked grant still blocked restore: %v", err)
	}
	settle(t, restore.ID)
}

func TestUnknownPeerGrantBlocksRestart(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, tok, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	const project = "user-1001"
	if _, err := s.db.ExecContext(ctx,
		"INSERT INTO peer_grants(project,source_uuid,source_incarnation,target_uuid,target_incarnation,desired,status) VALUES (?,?,?,?,?,1,'UNKNOWN')",
		project, "uuid-a", "uuid-a", "uuid-b", "uuid-b"); err != nil {
		t.Fatal(err)
	}
	_, err = s.Admit(ctx, Admission{
		Layer: project, ActorID: tok.ID, TokenID: tok.ID,
		Key: "unknown-grant-blocks-restart-a", RequestID: "unknown-restart-a",
		Action: "box_restart", SafeIntent: []byte("{}"),
		ResourceKey: "box:uuid-a", BoxUUID: "uuid-a", Incarnation: "uuid-a",
	})
	if !errors.Is(err, ErrDependencyReview) {
		t.Fatalf("UNKNOWN grant failed to fence restart: %v", err)
	}
}
