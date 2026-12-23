package control

import (
	"context"
	"encoding/json"
	"net/http"
	"testing"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
)

func TestBoxStopForceRejectsTimeoutCombination(t *testing.T) {
	_, server, admin, _ := fixture(t)
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	client := mcp.NewClient(&mcp.Implementation{Name: "box-stop-force", Version: "1"}, nil)
	s, err := client.Connect(ctx, &mcp.StreamableClientTransport{
		Endpoint: server.URL + "/mcp",
		HTTPClient: &http.Client{Transport: bearerTransport{
			base: http.DefaultTransport, token: admin,
		}},
		DisableStandaloneSSE: true, MaxRetries: -1,
	}, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer s.Close()
	got, err := s.CallTool(ctx, &mcp.CallToolParams{Name: "box_stop", Arguments: map[string]any{
		"box_id": "11111111-1111-4111-8111-111111111111", "idempotency_key": "force-timeout-exclusive-0001",
		"force": true, "timeout_seconds": 30,
	}})
	if err != nil {
		t.Fatal(err)
	}
	if got == nil || !got.IsError {
		t.Fatalf("force+timeout accepted: %+v", got)
	}
	raw, _ := json.Marshal(got.StructuredContent)
	if !json.Valid(raw) {
		t.Fatalf("unstructured force refusal: %+v", got)
	}
}
