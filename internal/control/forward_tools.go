package control

import (
	"context"
	"errors"
	"github.com/vanishs/boxweave/internal/endpoint"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

type forwardCreateInput struct {
	BoxID                   string        `json:"box_id"`
	Endpoints               endpoint.Pair `json:"endpoints"`
	ConfirmExternalExposure bool          `json:"confirm_external_exposure,omitempty"`
	IdempotencyKey          string        `json:"idempotency_key"`
	WorkRef                 string        `json:"work_ref,omitempty"`
	AgentRef                string        `json:"agent_ref,omitempty"`
}
type forwardDeleteInput struct {
	ForwardID      string `json:"forward_id"`
	IdempotencyKey string `json:"idempotency_key"`
	WorkRef        string `json:"work_ref,omitempty"`
	AgentRef       string `json:"agent_ref,omitempty"`
}
type forwardListInput struct {
	BoxID  string `json:"box_id,omitempty"`
	Cursor string `json:"cursor,omitempty"`
	Limit  int    `json:"limit,omitempty"`
}
type forwardView struct {
	state.ForwardClaim
	NativeVerified bool `json:"native_verified"`
}
type forwardListResult struct {
	TrackingID string        `json:"tracking_id"`
	Forwards   []forwardView `json:"forwards"`
	NextCursor string        `json:"next_cursor,omitempty"`
}

// Normalize only omitted network addresses. All endpoint types/ports and
// Unix paths are validated by the same canonical admission contract.
func forwardCreateIntent(in forwardCreateInput) state.EndpointForwardIntent {
	p := in.Endpoints
	if p.Listen.Type == endpoint.TCP || p.Listen.Type == endpoint.UDP {
		if p.Listen.Address == "" {
			p.Listen.Address = "127.0.0.1"
		}
	}
	if p.Connect.Type == endpoint.TCP || p.Connect.Type == endpoint.UDP {
		if p.Connect.Address == "" {
			p.Connect.Address = "127.0.0.1"
		}
	}
	return state.EndpointForwardIntent{BoxID: in.BoxID, Endpoints: p, ExternalAcknowledged: in.ConfirmExternalExposure}
}
func specForClaim(f state.ForwardClaim) native.ForwardSpec {
	return native.NewEndpointForwardSpec(f.ForwardID, f.NativeDevice, f.Endpoints, true)
}
func (s *Service) registerForwardTools(server *mcp.Server) {
	addStrictTool(server, &mcp.Tool{
		Name:        "endpoint_forward_list",
		Description: "List owned endpoint forwards, optionally by Box. Rows report independent TCP/UDP/Unix stream listen/connect endpoints; Unix listen paths are managed and Host-local. native_verified proves observed exact device and applicable socket identity, not application reachability. Page limit 1..50 (default 20).",
		Annotations: readToolAnnotations(),
	}, func(ctx context.Context, req *mcp.CallToolRequest, in forwardListInput) (*mcp.CallToolResult, forwardListResult, error) {
		principal, err := s.requestPrincipal(req)
		if err != nil {
			return nil, forwardListResult{}, err
		}
		limit := in.Limit
		if limit == 0 {
			limit = 20
		}
		claims, next, err := s.Store.ListForwards(ctx, principal.Layer, in.BoxID, in.Cursor, limit)
		if err != nil {
			return nil, forwardListResult{}, err
		}
		views := make([]forwardView, len(claims))
		type group struct {
			box     state.OwnedBox
			indices []int
			specs   []native.ForwardSpec
		}
		groups := map[string]*group{}
		order := []string{}
		for i, claim := range claims {
			views[i] = forwardView{ForwardClaim: claim}
			if claim.State != "CONFIRMED" {
				continue
			}
			box, e := s.Store.OwnedBox(ctx, principal.Layer, claim.BoxID)
			if e != nil || box.Incarnation != claim.Incarnation {
				continue
			}
			g := groups[box.UUID]
			if g == nil {
				g = &group{box: box}
				groups[box.UUID] = g
				order = append(order, box.UUID)
			}
			if g.box.Incarnation != box.Incarnation || g.box.Name != box.Name {
				continue
			}
			g.indices = append(g.indices, i)
			g.specs = append(g.specs, specForClaim(claim))
		}
		if len(order) > 0 {
			session, e := s.Native.NewBoxObservationSession(ctx)
			if e == nil {
				for _, id := range order {
					g := groups[id]
					present, e := session.VerifiedForwards(g.box.Name, g.box.UUID, g.specs)
					if e != nil || s.recheckBox(ctx, principal, g.box) != nil {
						continue
					}
					for j, i := range g.indices {
						views[i].NativeVerified = present[j] && g.specs[j].VerifyForwardSocketIdentity(claims[i].SocketEvidence.Created) == nil
					}
				}
			}
		}

		tracking, err := newTrackingID()
		if err != nil {
			return nil, forwardListResult{}, errors.New("TRACKING_UNAVAILABLE")
		}
		return privateReadReply(ctx, s, principal.TokenID, forwardListResult{TrackingID: tracking, Forwards: views, NextCursor: next})
	})

	addStrictTool(server, &mcp.Tool{
		Name:        "endpoint_forward_create",
		Description: "Publish an owned Running/Ready Box service to the current Host using one non-NAT instance proxy. Listen/connect independently select tcp, udp or unix (stream); UDP listen requires UDP connect. Network addresses default to 127.0.0.1; network connect is guest IPv4 loopback only. Unix listen accepts only type (managed Host path); Unix connect uses an absolute canonical guest path or @abstract name. External IP listen requires confirm_external_exposure and Host policy; see host_status. Verified operation_get returns forward_id and resolved endpoints. Verify live identity with endpoint_forward_list and reachability separately. No reverse or arbitrary Host path.",
		Annotations: mutationAnnotations(true),
	}, func(ctx context.Context, req *mcp.CallToolRequest, in forwardCreateInput) (*mcp.CallToolResult, state.Receipt, error) {
		principal, err := s.requestPrincipal(req)
		if err != nil {
			return nil, state.Receipt{}, err
		}
		intent := forwardCreateIntent(in)
		if in.IdempotencyKey == "" || in.BoxID == "" {
			return nil, state.Receipt{}, state.ErrInvalid
		}
		admission, safe, keys, err := state.EndpointForwardAdmission(intent)
		if err != nil {
			return nil, state.Receipt{}, err
		}
		const placeholder = "00000000000000000000000000000000"
		pair, err := endpoint.ResolveRequest(placeholder, intent.Endpoints)
		if err != nil {
			return nil, state.Receipt{}, state.ErrInvalid
		}
		work, agent, err := boundedWorkLabels(req, in.WorkRef, in.AgentRef)
		if err != nil {
			return nil, state.Receipt{}, err
		}
		box, err := s.Store.ForwardReplayBox(ctx, principal.Layer, in.BoxID)
		if err != nil {
			return nil, state.Receipt{}, err
		}
		newRequest := func() state.Admission {
			return state.Admission{Layer: principal.Layer, ActorID: principal.ActorID, TokenID: principal.TokenID,
				Key: in.IdempotencyKey, Action: "endpoint_forward_create", BoxUUID: box.UUID, Incarnation: box.Incarnation,
				ResourceKey: "box:" + box.Name, ResourceKeys: keys, SafeIntent: safe, WorkRef: work, AgentRef: agent, ForwardCreate: admission}
		}
		a := newRequest()
		previous, err := s.Store.Replay(ctx, a)
		if err == nil {
			return &mcp.CallToolResult{}, previous, nil
		}
		if !errors.Is(err, state.ErrNotFound) {
			return nil, state.Receipt{}, err
		}
		// Network policy is checked before admission and again at dispatch.
		// Never inspect a synthetic Unix pathname; only the allocated original
		// can be checked for absence, immediately before native dispatch.
		if pair.Listen.Type != endpoint.Unix {
			spec := native.NewEndpointForwardSpec(placeholder, "bwpf-"+placeholder[:16], pair, in.ConfirmExternalExposure)
			if err = s.Native.AuthorizeForwardCreate(spec); err != nil {
				return nil, state.Receipt{}, err
			}
		}
		owned, err := s.readOwned(ctx, req, box.UUID)
		if err != nil {
			return nil, state.Receipt{}, err
		}
		if err = s.refusePausedBox(ctx, owned); err != nil {
			return nil, state.Receipt{}, err
		}
		reqID, err := newTrackingID()
		if err != nil {
			return nil, state.Receipt{}, errors.New("TRACKING_UNAVAILABLE")
		}
		a.RequestID = reqID
		r, err := s.admitNetwork(ctx, a)
		if err != nil {
			return nil, state.Receipt{}, err
		}
		if r.Duplicate {
			return &mcp.CallToolResult{}, r, nil
		}
		resolved, e := endpoint.ResolveRequest(r.ID, intent.Endpoints)
		if e != nil {
			_ = s.Store.SettleUnclaimedAdmission(r.ID)
			return nil, r, e
		}
		spec := native.NewEndpointForwardSpec(r.ID, "bwpf-"+r.ID[:16], resolved, in.ConfirmExternalExposure)
		var nativeID string
		effect := func(ctx context.Context) (string, error) {
			id, e := s.dispatchForwardOriginal(ctx, r.ID, box, spec, true)
			nativeID = id
			return id, preflightNative(e)
		}
		verify := func(ctx context.Context) error {
			return s.verifyForwardOriginal(ctx, r.ID, nativeID, box, spec, true)
		}
		r, err = s.submitNative(r, effect, verify)
		return &mcp.CallToolResult{}, r, err
	})

	addStrictTool(server, &mcp.Tool{
		Name:        "endpoint_forward_delete",
		Description: "Remove an exact same-Project endpoint forward by forward_id, including verified stale managed Unix pathname cleanup after native success. Native ambiguity remains UNKNOWN; no foreign or arbitrary pathname deletion.",
		Annotations: mutationAnnotations(true),
	}, s.operateForwardDelete)
}
func (s *Service) operateForwardDelete(ctx context.Context, req *mcp.CallToolRequest, in forwardDeleteInput) (*mcp.CallToolResult, state.Receipt, error) {
	principal, err := s.requestPrincipal(req)
	if err != nil {
		return nil, state.Receipt{}, err
	}
	if in.IdempotencyKey == "" || len(in.ForwardID) != 32 {
		return nil, state.Receipt{}, state.ErrInvalid
	}
	work, agent, err := boundedWorkLabels(req, in.WorkRef, in.AgentRef)
	if err != nil {
		return nil, state.Receipt{}, err
	}
	claim, err := s.Store.GetForward(ctx, principal.Layer, in.ForwardID)
	if err != nil {
		return nil, state.Receipt{}, err
	}
	box, err := s.Store.ForwardReplayBox(ctx, principal.Layer, claim.BoxID)
	if err != nil {
		return nil, state.Receipt{}, err
	}
	if box.Incarnation != claim.Incarnation {
		return nil, state.Receipt{}, state.ErrResourceLocked
	}
	listenerKey, err := claim.Endpoints.ListenerKey(claim.ForwardID)
	if err != nil {
		return nil, state.Receipt{}, state.ErrInvalid
	}
	safe, err := safeJSON(struct {
		ForwardID string `json:"forward_id"`
	}{in.ForwardID})
	if err != nil {
		return nil, state.Receipt{}, err
	}
	a := state.Admission{Layer: principal.Layer, ActorID: principal.ActorID, TokenID: principal.TokenID,
		Key: in.IdempotencyKey, Action: "endpoint_forward_delete", BoxUUID: box.UUID, Incarnation: box.Incarnation,
		ResourceKey:  "box:" + box.Name,
		ResourceKeys: []string{"box:" + box.UUID, listenerKey},
		SafeIntent:   safe, WorkRef: work, AgentRef: agent, ForwardDeleteID: in.ForwardID}
	previous, err := s.Store.Replay(ctx, a)
	if err == nil {
		return &mcp.CallToolResult{}, previous, nil
	}
	if !errors.Is(err, state.ErrNotFound) {
		return nil, state.Receipt{}, err
	}
	if claim.State != "CONFIRMED" {
		return nil, state.Receipt{}, state.ErrResourceLocked
	}
	if _, err = s.readOwned(ctx, req, box.UUID); err != nil {
		return nil, state.Receipt{}, err
	}
	spec := specForClaim(claim)
	if err = s.Native.ObserveOwnedForward(ctx, box.Name, box.UUID, spec, true); err != nil {
		return nil, state.Receipt{}, err
	}
	reqID, err := newTrackingID()
	if err != nil {
		return nil, state.Receipt{}, errors.New("TRACKING_UNAVAILABLE")
	}
	a.RequestID = reqID
	r, err := s.admitNetwork(ctx, a)
	if err != nil {
		return nil, state.Receipt{}, err
	}
	var nativeID string
	effect := func(ctx context.Context) (string, error) {
		id, e := s.dispatchForwardOriginal(ctx, r.ID, box, spec, false)
		nativeID = id
		return id, preflightNative(e)
	}
	verify := func(ctx context.Context) error {
		return s.verifyForwardOriginal(ctx, r.ID, nativeID, box, spec, false)
	}
	r, err = s.submitNative(r, effect, verify)
	return &mcp.CallToolResult{}, r, err
}
