package state

import (
	"context"
	"fmt"
	"testing"
	"time"
)

func TestActivityIssuesFirstPageShowsUnknownBeforeRetainedDependencies(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	tok := activityTestToken(t, s)
	unknown := activityAdmit(t, s, tok, "user-1001", "issues-first-page-unknown-001", "box_exec",
		"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "box:hidden-unknown")
	if err := s.Claim(ctx, unknown.ID); err != nil {
		t.Fatal(err)
	}
	if err := s.Unknown(ctx, unknown.ID, "DISPATCHING", "LOST_RECEIPT"); err != nil {
		t.Fatal(err)
	}
	later := time.Now().UnixNano()
	if _, err := s.db.ExecContext(ctx, "UPDATE operations SET created_at=?, updated_at=? WHERE id=?", later, later, unknown.ID); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 12; i++ {
		uuid := fmt.Sprintf("%08x-1111-4111-8111-%012x", i+1, i+1)
		if _, err := s.db.ExecContext(ctx, "INSERT INTO owned_boxes(uuid,project,name,incarnation,state,created_at) VALUES(?,'user-1001',?,?,'OWNED',1)",
			uuid, fmt.Sprintf("dep-%d", i+1), uuid); err != nil {
			t.Fatal(err)
		}
		v4 := fmt.Sprintf("10.40.0.%d", i+1)
		v6 := fmt.Sprintf("fd42::%x", i+1)
		mac := fmt.Sprintf("02:16:3e:40:00:%02x", i+1)
		if _, err := s.db.ExecContext(ctx, "INSERT INTO network_bindings(project,box_uuid,incarnation,nic,bridge,acl,mac,ipv4,ipv6,state,observed_at) VALUES('user-1001',?,?,'eth0','bwbr0','bw-s4b2',?,?,?,'PINNED',1)",
			uuid, uuid, mac, v4, v6); err != nil {
			t.Fatal(err)
		}
		observed := later - int64(1000-i)
		if _, err := s.db.ExecContext(ctx, "INSERT INTO network_address_fences(bridge,family,address,project,box_uuid,incarnation,state,observed_at) VALUES('bwbr0','ipv4',?,'user-1001',?,?,'RESERVED',?)",
			v4, uuid, uuid, observed); err != nil {
			t.Fatal(err)
		}
		if _, err := s.db.ExecContext(ctx, "INSERT INTO network_address_fences(bridge,family,address,project,box_uuid,incarnation,state,observed_at) VALUES('bwbr0','ipv6',?,'user-1001',?,?,'RESERVED',?)",
			v6, uuid, uuid, observed); err != nil {
			t.Fatal(err)
		}
	}
	if _, err := s.db.ExecContext(ctx, "INSERT INTO peer_grants(project,source_uuid,source_incarnation,target_uuid,target_incarnation,desired,status) VALUES('user-1001',?,?,?,?,1,'CONFIRMED')",
		"bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
		"cccccccc-cccc-4ccc-8ccc-cccccccccccc", "cccccccc-cccc-4ccc-8ccc-cccccccccccc"); err != nil {
		t.Fatal(err)
	}

	attention, err := s.ReadActivity(ctx, ActivityQuery{Layer: "user-1001", Requester: tok.ID, View: "issues", Limit: 10, BlockersOnly: true})
	if err != nil {
		t.Fatal(err)
	}
	foundAttention := false
	for _, issue := range attention.Issues {
		if issue.OperationID == unknown.ID && issue.State == "UNKNOWN" {
			foundAttention = true
		}
	}
	if !foundAttention {
		t.Fatalf("attention BlockersOnly lost UNKNOWN: %+v", attention)
	}

	page, err := s.ReadActivity(ctx, ActivityQuery{Layer: "user-1001", Requester: tok.ID, View: "issues", Limit: 20})
	if err != nil {
		t.Fatal(err)
	}
	if !page.Truncated || page.NextCursor == "" {
		t.Fatalf("fixture did not fill the first issues page: %+v", page)
	}
	found := false
	for _, issue := range page.Issues {
		if issue.OperationID == unknown.ID && issue.Reason == "UNRESOLVED_OPERATION" && issue.State == "UNKNOWN" {
			found = true
		}
	}
	if !found {
		t.Fatalf("first issues page hid the attention UNKNOWN behind retained dependencies: %+v", page.Issues)
	}

	seen := map[string]bool{}
	cursor := ""
	pages := 0
	unknownSeen := false
	depSeen := 0
	for {
		got, err := s.ReadActivity(ctx, ActivityQuery{Layer: "user-1001", Requester: tok.ID, View: "issues", Limit: 20, Cursor: cursor})
		if err != nil {
			t.Fatal(err)
		}
		for _, issue := range got.Issues {
			key := issue.Reason + "|" + issue.OperationID + "|" + issue.ResourceRef
			if seen[key] {
				t.Fatalf("duplicate issue across pages: %s", key)
			}
			seen[key] = true
			if issue.OperationID == unknown.ID && issue.State == "UNKNOWN" {
				unknownSeen = true
			}
			if issue.Reason == "ADDRESS_FENCE_DEPENDENCY" || issue.Reason == "PEER_ACTIVE_DEPENDENCY" {
				depSeen++
			}
		}
		pages++
		if !got.Truncated {
			if got.NextCursor != "" {
				t.Fatal("nontruncated issues result has misleading cursor")
			}
			break
		}
		if got.NextCursor == "" || pages > 8 {
			t.Fatalf("broken issues pagination: %+v", got)
		}
		cursor = got.NextCursor
	}
	if !unknownSeen {
		t.Fatal("paginated issues lost UNKNOWN")
	}
	if depSeen < 20 {
		t.Fatalf("paginated issues dropped retained dependencies: %d", depSeen)
	}
	foreign, err := s.ReadActivity(ctx, ActivityQuery{Layer: "foreign-layer", Requester: tok.ID, View: "issues", Limit: 20})
	if err != nil {
		t.Fatal(err)
	}
	if len(foreign.Issues) != 0 {
		t.Fatalf("foreign layer leaked issues: %+v", foreign)
	}
}
