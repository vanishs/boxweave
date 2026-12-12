package control

import (
	"context"
	"errors"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/state"
)

// Activity is a read-only SQLite evidence projection. A work/agent label is
// not an identity or a task lock; the authenticated Bearer principal supplies
// the only Layer and TokenID authority.
type activityGetInput struct {
	View        string `json:"view,omitempty"`
	BoxID       string `json:"box_id,omitempty"`
	OperationID string `json:"operation_id,omitempty"`
	WorkRef     string `json:"work_ref,omitempty"`
	AgentRef    string `json:"agent_ref,omitempty"`
	Limit       int    `json:"limit,omitempty"`
	Cursor      string `json:"cursor,omitempty"`
}

type activityGetResult struct {
	TrackingID string               `json:"tracking_id"`
	Activity   state.ActivityResult `json:"activity"`
}

func (s *Service) registerActivityTools(server *mcp.Server) {
	addStrictTool(server, &mcp.Tool{
		Name:        "box_activity_get",
		Description: "Inspect durable same-Project activity after reconnect. overview (default) lists originals; issues identifies network pin/address-fence inconsistencies and separates current blockers/dependencies from bounded historical samples (Box scope includes Project barriers); evidence reads original events, claims and recovery_navigation by operation_id. native_network compares bounded full-Project SQLite/native inventory including static dual-stack leases; supports box_id and pagination, not work_ref/agent_ref. Signed cursor pages (overview/issues limit 1..50), explicit coverage. No atomic, root/global trust or guest completion proof; never blindly retry UNKNOWN.",
		Annotations: readToolAnnotations(),
	}, func(ctx context.Context, req *mcp.CallToolRequest, in activityGetInput) (*mcp.CallToolResult, activityGetResult, error) {
		principal, err := s.requestPrincipal(req)
		if err != nil {
			return nil, activityGetResult{}, err
		}
		if in.View == "" {
			in.View = "overview"
		}
		tracking, err := newTrackingID()
		if err != nil {
			return nil, activityGetResult{}, errors.New("TRACKING_UNAVAILABLE")
		}
		if in.View == "native_network" {
			result, err := s.readNativeNetworkActivity(ctx, principal, in)
			if err != nil {
				return nil, activityGetResult{}, err
			}
			return privateReadReply(ctx, s, principal.TokenID, activityGetResult{TrackingID: tracking, Activity: result})
		}
		result, err := s.Store.ReadActivity(ctx, state.ActivityQuery{
			Layer: principal.Layer, Requester: principal.TokenID,
			View: in.View, BoxUUID: in.BoxID, OperationID: in.OperationID,
			WorkRef: in.WorkRef, AgentRef: in.AgentRef,
			Limit: in.Limit, Cursor: in.Cursor,
		})
		if err != nil {
			return nil, activityGetResult{}, err
		}
		// Revocation during/after the SQL snapshot must suppress disclosure.
		return privateReadReply(ctx, s, principal.TokenID, activityGetResult{
			TrackingID: tracking, Activity: result,
		})
	})
}
