package install

import (
	"encoding/json"
	"fmt"
	"strings"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestPR255ForwardNativeOperationSummary(t *testing.T) {
	const project = "user-1001"
	exact := api.Operation{ID: "12345678-1234-1234-1234-123456789abc", Class: api.OperationClassWebsocket, StatusCode: api.Running, MayCancel: true, Resources: map[string][]string{"instances": {"/1.0/instances/private-name?project=user-1001"}}, Metadata: map[string]any{"secret": "private-secret"}, Err: "private-error", Description: "private-description", Location: "private-location"}
	foreign := exact
	foreign.ID = "12345678-1234-1234-1234-123456789abd"
	foreign.Resources = map[string][]string{"instances": {"/1.0/instances/foreign-name?project=user-1002"}}
	global := exact
	global.ID = "12345678-1234-1234-1234-123456789abe"
	global.Resources = nil
	token := exact
	token.Class = api.OperationClassToken
	final := exact
	final.StatusCode = api.Success
	ops := []api.Operation{exact, foreign, global, token, final}
	got := forwardNativeOperationSummary(ops, project)
	if got == nil || got.Active != 4 || got.Scoped != 1 || got.Withheld != 3 || len(got.Sample) != 1 || got.Sample[0].ID != exact.ID || !got.Sample[0].MayCancel || got.Truncated {
		t.Fatal(got)
	}
	raw, err := json.Marshal(got)
	if err != nil || strings.Contains(string(raw), "private-") || strings.Contains(string(raw), "foreign-") || strings.Contains(string(raw), foreign.ID) || strings.Contains(string(raw), global.ID) {
		t.Fatal("unverified scope or private data exposed", err)
	}
	if err := forwardOperationInventoryError(ops); err == nil || !strings.Contains(err.Error(), "count=4") {
		t.Fatal("summary changed the original quiescence blocker", err)
	}
	for _, resource := range []string{"/1.0/instances/x", "/1.0/instances/x?project=user-1001&project=user-1002", "https://foreign.example/1.0/instances/x?project=user-1001", "/1.0/instances/x?project=%ZZ"} {
		v := exact
		v.Resources = map[string][]string{"instances": {resource}}
		if forwardOperationScopeVerified(v, project) {
			t.Fatal("ambiguous resource admitted to sample")
		}
	}
	many := []api.Operation{}
	for i := 20; i > 0; i-- {
		v := exact
		v.ID = fmt.Sprintf("12345678-1234-1234-1234-%012d", i)
		many = append(many, v)
	}
	got = forwardNativeOperationSummary(many, project)
	if got == nil || got.Active != 20 || got.Scoped != 20 || !got.Truncated || len(got.Sample) != 16 || got.Sample[0].ID != "12345678-1234-1234-1234-000000000001" {
		t.Fatal(got)
	}
	if forwardNativeOperationSummary([]api.Operation{final}, project) != nil || forwardNativeOperationSummary(make([]api.Operation, 8193), project) != nil {
		t.Fatal("no valid active inventory")
	}
}
