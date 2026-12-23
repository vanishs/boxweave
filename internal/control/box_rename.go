package control

import (
	"context"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/state"
)

func (s *Service) operateBoxRename(ctx context.Context, req *mcp.CallToolRequest, in updateBoxInput) (*mcp.CallToolResult, state.Receipt, error) {
	if in.Name == nil || !validBoxName.MatchString(*in.Name) {
		return nil, state.Receipt{}, state.ErrInvalid
	}
	if in.UserMetadata != nil || in.GPUDevices != nil || in.Description != nil || in.Internet != nil || in.CPU != nil || in.MemoryMiB != nil ||
		in.DiskGiB != nil || in.Nesting != nil || !in.InstanceOptions.IsZero() {
		return nil, state.Receipt{}, state.ErrInvalid
	}
	intent := struct {
		BoxID string `json:"box_id"`
		Name  string `json:"name"`
	}{in.BoxID, *in.Name}
	original, already, err := s.replayNative(ctx, req, "box_rename", in.IdempotencyKey, in.BoxID, in.WorkRef, in.AgentRef, intent)
	if err != nil {
		return nil, state.Receipt{}, err
	}
	if already {
		return &mcp.CallToolResult{}, original, nil
	}
	box, err := s.readOwned(ctx, req, in.BoxID)
	if err != nil {
		return nil, state.Receipt{}, err
	}
	if *in.Name == box.Name {
		return nil, state.Receipt{}, state.ErrInvalid
	}
	if err = s.refuseUnstoppedBox(ctx, box); err != nil {
		return nil, state.Receipt{}, err
	}
	r, err := s.admitNativeKeys(ctx, req, "box_rename", in.IdempotencyKey, box.UUID, box.Incarnation, "box:"+box.Name, in.WorkRef, in.AgentRef, intent, []string{"box:" + *in.Name})
	if err != nil {
		return nil, state.Receipt{}, err
	}
	var nativeID string
	effect := func(ctx context.Context) (string, error) {
		if e := s.verifyLifecyclePin(ctx, r.ID, box); e != nil {
			return "", state.PreDispatchError{Class: "LIFECYCLE_PIN_UNVERIFIED"}
		}
		id, e := s.Native.RenameBox(ctx, box.Name, box.UUID, *in.Name)
		nativeID = id
		return id, preflightNative(e)
	}
	verify := func(ctx context.Context) error {
		if err := s.Native.VerifyRenamedBox(ctx, box.Name, *in.Name, box.UUID, nativeID); err != nil {
			return state.VerificationObservation{Reason: "VERIFY_REQUESTED_POSTSTATE_MISMATCH", Cause: err}
		}
		if err := s.Store.RenameOwnedBox(ctx, box, *in.Name); err != nil {
			return state.VerificationObservation{Reason: "VERIFY_RENAME_LEDGER_UNVERIFIED", Cause: err}
		}
		renamed := box
		renamed.Name = *in.Name
		return s.verifyLifecyclePin(ctx, r.ID, renamed)
	}
	r, err = s.submitNative(r, effect, verify)
	return &mcp.CallToolResult{}, r, err
}
