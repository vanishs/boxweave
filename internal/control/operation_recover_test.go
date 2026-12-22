package control

import (
	"context"
	"net/http"
	"testing"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/install"
	"github.com/vanishs/boxweave/internal/state"
)

func TestS5A2HTTPRecoveryRefusesCrossLayerAndUntrustedApproval(t *testing.T) {
	st, ts, admin, other := fixture(t)
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	token, e := st.VerifyToken(ctx, admin)
	if e != nil {
		t.Fatal(e)
	}
	seed := func(layer, key string) state.Receipt {
		t.Helper()
		r, e := st.AdmitScoped(ctx, state.Admission{Layer: layer, ActorID: token.ID, TokenID: token.ID, Key: key, Action: "operation_cancel", RequestID: "test-original", SafeIntent: []byte("{}")})
		if e != nil {
			t.Fatal(e)
		}
		if e = st.Claim(ctx, r.ID); e != nil {
			t.Fatal(e)
		}
		if e = st.Unknown(ctx, r.ID, "DISPATCHING", "TEST_ORIGINAL_UNKNOWN"); e != nil {
			t.Fatal(e)
		}
		return r
	}
	original := seed(testScopedProject, "recovery-http-owned-original")
	foreign := seed("foreign-layer", "recovery-http-foreign-original")
	connect := func(raw string) *mcp.ClientSession {
		t.Helper()
		s, e := activityMCPClient(ctx, ts.URL, &http.Client{Transport: bearerTransport{base: http.DefaultTransport, token: raw}})
		if e != nil {
			t.Fatal(e)
		}
		t.Cleanup(func() { s.Close() })
		return s
	}
	s := connect(admin)
	call := func(c *mcp.ClientSession, args map[string]any) (map[string]any, bool) {
		t.Helper()
		r, e := c.CallTool(ctx, &mcp.CallToolParams{Name: "operation_recover", Arguments: args})
		if e != nil || r == nil || r.IsError {
			return nil, false
		}
		return b4MCPData(t, r, e), true
	}
	denied := []map[string]any{
		{"operation_id": foreign.ID, "mode": "inspect"},
		{"operation_id": foreign.ID, "mode": "reconcile", "idempotency_key": "foreign-layer-recovery-key"},
		{"operation_id": original.ID, "mode": "reconcile", "idempotency_key": "agent-self-approval-key", "approved": true},
		{"operation_id": original.ID, "mode": "release", "idempotency_key": "agent-release-recovery-key"},
		{"operation_id": original.ID, "mode": "close_contained_local", "idempotency_key": "agent-close-original-key"},
		{"operation_id": original.ID, "mode": "inspect", "project": "foreign-layer"},
		{"operation_id": original.ID, "mode": "reconcile"},
	}
	for _, args := range denied {
		if _, ok := call(s, args); ok {
			t.Fatalf("unsafe accepted request %+v", args)
		}
	}
	inspect, ok := call(s, map[string]any{"operation_id": original.ID, "mode": "inspect"})
	if !ok {
		t.Fatal("inspection failed")
	}
	diagnosis := inspect["diagnosis"].(map[string]any)
	incident, ok := diagnosis["unknown_incident"].(map[string]any)
	if !ok || incident["unknown_source"] != "SYSTEM" || incident["unknown_reason"] != "TEST_ORIGINAL_UNKNOWN" || incident["synthetic"] != false {
		t.Fatalf("unexpected system provenance %+v", diagnosis)
	}
	if diagnosis["disposition"] != "BLOCKED" || diagnosis["claim_protection"] != "RETAINED" || inspect["recovery"] != nil || inspect["operation_id"] != nil {
		t.Fatalf("unexpected inspection %+v", inspect)
	}
	args := map[string]any{"operation_id": original.ID, "mode": "reconcile", "idempotency_key": "recovery-http-fresh-key-001"}
	first, ok := call(s, args)
	if !ok {
		t.Fatal("bounded refusal was not journaled")
	}
	record := first["recovery"].(map[string]any)
	op := record["operation"].(map[string]any)
	if record["disposition"] != "BLOCKED" || op["state"] != "FAILED" || op["operation_id"] == original.ID || first["operation_id"] != op["operation_id"] {
		t.Fatalf("unexpected receipt %+v", record)
	}
	again, ok := call(s, args)
	if !ok {
		t.Fatal("same key replay failed")
	}
	op2 := again["recovery"].(map[string]any)["operation"].(map[string]any)
	if op2["operation_id"] != op["operation_id"] || op2["duplicate"] != true || again["operation_id"] != op2["operation_id"] {
		t.Fatalf("lost recovery receipt %+v", again)
	}
	s2 := connect(other)
	independently, ok := call(s2, args)
	if !ok {
		t.Fatal("same-Layer independent actor may inspect/recover")
	}
	op3 := independently["recovery"].(map[string]any)["operation"].(map[string]any)
	if op3["operation_id"] == op["operation_id"] {
		t.Fatal("borrowed another actor's key")
	}
	g, e := st.Get(ctx, original.ID)
	if e != nil || g.State != "UNKNOWN" || g.ErrorClass != "TEST_ORIGINAL_UNKNOWN" {
		t.Fatalf("original changed %+v %v", g, e)
	}
	unlocked, ok := call(s, map[string]any{"operation_id": original.ID, "mode": "unlock", "idempotency_key": "unlock-http-original-key-001"})
	if !ok {
		t.Fatal("unlock failed")
	}
	if unlocked["diagnosis"].(map[string]any)["claim_protection"] != "REVIEWED_RELEASED" {
		t.Fatalf("unlock protection %+v", unlocked)
	}
	g, e = st.Get(ctx, original.ID)
	if e != nil || g.State != "UNKNOWN" {
		t.Fatalf("unlock settled original %+v %v", g, e)
	}
	after, ok := call(s, map[string]any{"operation_id": original.ID, "mode": "inspect"})
	if !ok {
		t.Fatal("inspect after unlock failed")
	}
	afterDiag := after["diagnosis"].(map[string]any)
	if afterDiag["claim_protection"] != "REVIEWED_RELEASED" || afterDiag["disposition"] != "NOT_REQUIRED" || afterDiag["reason"] != "ORIGINAL_PROTECTION_RELEASED" || after["recovery"] != nil {
		t.Fatalf("inspect after unlock still required recovery %+v", after)
	}
	gotOriginal, e := s.CallTool(ctx, &mcp.CallToolParams{Name: "operation_get", Arguments: map[string]any{"operation_id": original.ID}})
	if e != nil || gotOriginal == nil || gotOriginal.IsError {
		t.Fatal("unlocked original get failed")
	}
	origView := b4MCPData(t, gotOriginal, e)
	origReceipt := origView["operation"].(map[string]any)
	origNav := origView["recovery_navigation"].(map[string]any)
	if origReceipt["state"] != "UNKNOWN" || origNav["claim_protection"] != "REVIEWED_RELEASED" {
		t.Fatalf("unlocked original get %+v", origView)
	}
	if origReceipt["next_action"].(map[string]any)["kind"] == "HOST_LOCAL_REVIEW" ||
		origView["diagnostic"].(map[string]any)["next_action"].(map[string]any)["kind"] == "INSPECT_RECOVERY" {
		t.Fatalf("unlocked original still demanded recovery %+v", origView)
	}
	unlockID, _ := unlocked["operation_id"].(string)
	gotUnlock, e := s.CallTool(ctx, &mcp.CallToolParams{Name: "operation_get", Arguments: map[string]any{"operation_id": unlockID}})
	if e != nil || gotUnlock == nil || gotUnlock.IsError {
		t.Fatal("unlock receipt get failed")
	}
	unlockNav := b4MCPData(t, gotUnlock, e)["recovery_navigation"].(map[string]any)
	if unlockNav["disposition"] != "UNKNOWN_UNLOCKED" {
		t.Fatalf("unlock receipt navigation %+v", unlockNav)
	}
	again, ok = call(s, map[string]any{"operation_id": original.ID, "mode": "unlock", "idempotency_key": "unlock-http-already-released-key"})
	if !ok || again["diagnosis"].(map[string]any)["disposition"] != "ORIGINAL_PROTECTION_ALREADY_RELEASED" {
		t.Fatalf("already released unlock %+v", again)
	}
}

func TestP1RecoveryWitnessModeExclusive(t *testing.T) {
	v := (&Service{}).recoveryObserver("user-1001")
	if v.Layer != "user-1001" || v.ScopedPeerWitness == nil || v.ScopedLifecycleWitness == nil {
		t.Fatal("controller did not select exclusively Scoped recovery")
	}
}

func TestPR255ReviewedPlanNavigation(t *testing.T) {
	const id = "0123456789abcdef0123456789abcdef"
	const digest = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
	for _, tt := range []struct {
		name    string
		policy  *install.ProjectPolicyReview
		discard *install.DiscardCreateReview
		want    state.NextAction
	}{
		{"match", &install.ProjectPolicyReview{State: "MATCH"}, nil, state.NextAction{Kind: "NONE"}},
		{"repairable", &install.ProjectPolicyReview{State: "DRIFT", Repairable: true, ReviewSHA256: digest}, nil, state.NextAction{Kind: "REVIEW_APPROVAL_REQUIRED", Tool: "operation_recover", Mode: "project_repair_apply"}},
		{"unsafe drift", &install.ProjectPolicyReview{State: "DRIFT", Reason: "SCOPE_UNVERIFIED"}, nil, state.NextAction{Kind: "LOCAL_REVIEW_REQUIRED"}},
		{"missing digest", &install.ProjectPolicyReview{State: "DRIFT", Repairable: true}, nil, state.NextAction{Kind: "LOCAL_REVIEW_REQUIRED"}},
		{"discard eligible", nil, &install.DiscardCreateReview{State: "REVIEW_READY", OriginalID: id, ReviewSHA256: digest}, state.NextAction{Kind: "REVIEW_APPROVAL_REQUIRED", Tool: "operation_recover", Mode: "discard_create_apply", OperationID: id}},
		{"discard blocked", nil, &install.DiscardCreateReview{State: "BLOCKED", OriginalID: id}, state.NextAction{Kind: "READ_EVIDENCE", Tool: "box_activity_get", OperationID: id, View: "evidence"}},
		{"empty", nil, nil, state.NextAction{Kind: "LOCAL_REVIEW_REQUIRED"}},
	} {
		t.Run(tt.name, func(t *testing.T) {
			if got := reviewedPlanNextAction(tt.policy, tt.discard); *got != tt.want {
				t.Fatalf("next = %+v; want %+v", got, tt.want)
			}
		})
	}
}
