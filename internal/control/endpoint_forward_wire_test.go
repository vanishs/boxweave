package control

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"testing"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/endpoint"
	"github.com/vanishs/boxweave/internal/hostlayout"
	"github.com/vanishs/boxweave/internal/state"
)

// Real wire schema, actual SDK, scoped SQLite and stable original replay.
// Native evidence is deliberately seeded, not an installed Incus claim.
func TestEndpointForwardWireContractAndOriginalReplay(t *testing.T) {
	st, server, token, _ := fixture(t)
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	actor, e := st.VerifyToken(ctx, token)
	if e != nil {
		t.Fatal(e)
	}
	client := mcp.NewClient(&mcp.Implementation{Name: "endpoint-wire", Version: "1"}, nil)
	sess, e := client.Connect(ctx, &mcp.StreamableClientTransport{Endpoint: server.URL + "/mcp", HTTPClient: &http.Client{Transport: bearerTransport{base: http.DefaultTransport, token: token}}, DisableStandaloneSSE: true, MaxRetries: -1}, nil)
	if e != nil {
		t.Fatal(e)
	}
	defer sess.Close()
	tools, e := sess.ListTools(ctx, nil)
	if e != nil {
		t.Fatal(e)
	}
	names := map[string]bool{}
	for _, tool := range tools.Tools {
		names[tool.Name] = true
	}
	for _, suffix := range []string{"create", "list", "delete"} {
		if !names["endpoint_forward_"+suffix] || names["port_forward_"+suffix] {
			t.Fatal("incorrect public surface", suffix)
		}
	}
	const box = "b2c122c0-a9f4-4a2f-a63e-3982247e359e"
	if e = st.RegisterOwnedBox(ctx, box, testScopedProject, "endpoint-wire-box", box); e != nil {
		t.Fatal(e)
	}
	call := func(name string, args any) map[string]any {
		t.Helper()
		r, e := sess.CallTool(ctx, &mcp.CallToolParams{Name: name, Arguments: args})
		return b4MCPData(t, r, e)
	}
	n := 0
	for _, l := range []endpoint.Kind{endpoint.TCP, endpoint.UDP, endpoint.Unix} {
		for _, c := range []endpoint.Kind{endpoint.TCP, endpoint.UDP, endpoint.Unix} {
			if l == endpoint.UDP && c != endpoint.UDP {
				continue
			}
			n++
			pair := endpoint.Pair{Listen: endpoint.Endpoint{Type: l}, Connect: endpoint.Endpoint{Type: c}}
			if l != endpoint.Unix {
				pair.Listen.Port = 24100 + n
			}
			if c == endpoint.Unix {
				pair.Connect.Path = "@endpoint-wire"
			} else {
				pair.Connect.Port = 18080
			}
			in := forwardCreateInput{BoxID: box, Endpoints: pair, IdempotencyKey: fmt.Sprintf("endpoint-wire-original-%02d", n)}
			intent := forwardCreateIntent(in)
			adm, raw, keys, e := state.EndpointForwardAdmission(intent)
			if e != nil {
				t.Fatal(e)
			}
			a := state.Admission{Layer: testScopedProject, ActorID: actor.ID, TokenID: actor.ID, Key: in.IdempotencyKey, RequestID: in.IdempotencyKey, Action: "endpoint_forward_create", BoxUUID: box, Incarnation: box, ResourceKey: "box:endpoint-wire-box", ResourceKeys: keys, SafeIntent: raw, ForwardCreate: adm}
			original, e := st.AdmitScoped(ctx, a)
			if e != nil {
				t.Fatal(e)
			}
			pending := call("operation_get", map[string]any{"operation_id": original.ID, "sections": []string{"receipt"}})["operation"].(map[string]any)
			if pending["forward_id"] != nil || pending["endpoints"] != nil {
				t.Fatal("unsettled result advertised created ID", pending)
			}
			if e = st.Claim(ctx, original.ID); e != nil {
				t.Fatal(e)
			}
			before := hostlayout.EndpointObservation{Directory: hostlayout.EndpointIdentity{Device: 2, Inode: 3, ChangeSec: 4}}
			after := before
			after.Present = true
			after.Socket = hostlayout.EndpointIdentity{Device: 2, Inode: uint64(20 + n), ChangeSec: 5}
			if l == endpoint.Unix {
				if e = st.RecordEndpointDispatchEvidence(ctx, original.ID, before); e != nil {
					t.Fatal(e)
				}
			}
			nativeID := fmt.Sprintf("fixture-native-%d", n)
			if e = st.NativeAck(ctx, original.ID, nativeID); e != nil {
				t.Fatal(e)
			}
			if l == endpoint.Unix {
				e = st.FinalizeVerifiedEndpointForward(ctx, original.ID, true, state.EndpointTerminalProof{NativeID: nativeID, Socket: after})
			} else {
				e = st.FinalizeVerifiedForward(ctx, original.ID, true)
			}
			if e != nil {
				t.Fatal(e)
			}
			resolved, e := endpoint.ResolveRequest(original.ID, intent.Endpoints)
			if e != nil {
				t.Fatal(e)
			}
			check := func(op map[string]any) {
				t.Helper()
				if op["operation_id"] != original.ID || op["forward_id"] != original.ID || op["state"] != "SUCCEEDED" || op["action"] != "endpoint_forward_create" {
					t.Fatal(op)
				}
				wire, _ := json.Marshal(op["endpoints"])
				var got endpoint.Pair
				if json.Unmarshal(wire, &got) != nil || got != resolved {
					t.Fatal(got, resolved)
				}
			}
			got := call("endpoint_forward_create", in)
			if got["duplicate"] != true {
				t.Fatal("not replay", got)
			}
			check(got)
			check(call("operation_get", map[string]any{"operation_id": original.ID, "sections": []string{"receipt"}})["operation"].(map[string]any))
			// Altered intent cannot replay; the source fixture has no Incus.
			modified := in
			if c == endpoint.Unix {
				modified.Endpoints.Connect.Path = "@other"
			} else {
				modified.Endpoints.Connect.Port++
			}
			refused, e := sess.CallTool(ctx, &mcp.CallToolParams{Name: "endpoint_forward_create", Arguments: modified})
			if e == nil && (refused == nil || !refused.IsError) {
				t.Fatal("changed intent admitted")
			}
		}
	}
	if n != 7 {
		t.Fatal(n)
	}
	rows := call("endpoint_forward_list", map[string]any{"box_id": box, "limit": 50})["forwards"].([]any)
	if len(rows) != 7 {
		t.Fatal(rows)
	}
	for _, item := range rows {
		row := item.(map[string]any)
		if row["endpoints"] == nil || row["native_verified"] != false {
			t.Fatal("list lost typed identity or fabricated native verification", row)
		}
		for _, key := range []string{"protocol", "host_bind", "host_port", "guest_port", "guest_ip", "SocketEvidence"} {
			if _, ok := row[key]; ok {
				t.Fatal("legacy or private field exposed", key, row)
			}
		}
	}
	for _, bad := range []string{
		`{"protocol":"tcp","host_port":1234,"guest_port":80}`,
		`{"endpoints":{"listen":{"type":"unix","path":"/tmp/foreign.sock"},"connect":{"type":"tcp","port":80}}}`,
		`{"endpoints":{"listen":{"type":"unix","port":0},"connect":{"type":"tcp","port":80}}}`,
		`{"endpoints":{"listen":{"type":"tcp","port":24199,"unexpected":true},"connect":{"type":"tcp","port":80}}}`,
		`{"endpoints":{"listen":{"type":"udp","port":24199},"connect":{"type":"unix","path":"@app"}}}`,
		`{"endpoints":{"listen":{"type":"udp","port":24199},"connect":{"type":"tcp","port":80}}}`,
		`{"endpoints":{"listen":{"type":"tcp","port":24199},"connect":{"type":"tcp","address":"192.0.2.1","port":80}}}`,
		`{"endpoints":{"listen":{"type":"tcp","port":24199},"connect":{"type":"unix","path":"relative"}}}`,
		`{"endpoints":{"listen":{"type":"tcp","port":24199,"address":"0.0.0.0"},"connect":{"type":"tcp","port":80}}}`,
	} {
		var args map[string]any
		if e = json.Unmarshal([]byte(bad), &args); e != nil {
			t.Fatal(e)
		}
		args["box_id"] = box
		args["idempotency_key"] = "endpoint-wire-invalid-original"
		r, e := sess.CallTool(ctx, &mcp.CallToolParams{Name: "endpoint_forward_create", Arguments: args})
		if e == nil && (r == nil || !r.IsError) {
			t.Fatal("invalid payload admitted", bad)
		}
	}
	if got := call("endpoint_forward_list", map[string]any{"box_id": box})["forwards"].([]any); len(got) != 7 {
		t.Fatal("refusals changed inventory")
	}
	// Public delete replay uses exact original IDs and never redispatches.
	for _, item := range rows {
		row := item.(map[string]any)
		id := row["forward_id"].(string)
		f, e := st.GetForward(ctx, testScopedProject, id)
		if e != nil {
			t.Fatal(e)
		}
		key, e := f.Endpoints.ListenerKey(id)
		if e != nil {
			t.Fatal(e)
		}
		raw, _ := json.Marshal(map[string]string{"forward_id": id})
		dk := "endpoint-wire-delete-" + id
		a := state.Admission{Layer: testScopedProject, ActorID: actor.ID, TokenID: actor.ID, Key: dk, RequestID: dk, Action: "endpoint_forward_delete", BoxUUID: box, Incarnation: box, ResourceKey: "box:endpoint-wire-box", ResourceKeys: []string{"box:" + box, key}, SafeIntent: raw, ForwardDeleteID: id}
		d, e := st.AdmitScoped(ctx, a)
		if e != nil {
			t.Fatal(e)
		}
		if e = st.Claim(ctx, d.ID); e != nil {
			t.Fatal(e)
		}
		if f.Endpoints.Listen.Type == endpoint.Unix {
			if e = st.RecordEndpointDispatchEvidence(ctx, d.ID, f.SocketEvidence.Created); e != nil {
				t.Fatal(e)
			}
		}
		nid := "fixture-delete-" + id
		if e = st.NativeAck(ctx, d.ID, nid); e != nil {
			t.Fatal(e)
		}
		if f.Endpoints.Listen.Type == endpoint.Unix {
			absent := f.SocketEvidence.Before
			e = st.FinalizeVerifiedEndpointForward(ctx, d.ID, false, state.EndpointTerminalProof{NativeID: nid, Socket: absent})
		} else {
			e = st.FinalizeVerifiedForward(ctx, d.ID, false)
		}
		if e != nil {
			t.Fatal(e)
		}
		got := call("endpoint_forward_delete", map[string]any{"forward_id": id, "idempotency_key": dk})
		if got["operation_id"] != d.ID || got["duplicate"] != true || got["forward_id"] != nil || got["endpoints"] != nil {
			t.Fatal(got)
		}
	}
	if len(call("endpoint_forward_list", map[string]any{"box_id": box})["forwards"].([]any)) != 0 {
		t.Fatal("revoked rows still listed")
	}
}
