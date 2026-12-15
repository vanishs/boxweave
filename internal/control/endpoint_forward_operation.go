package control

import (
	"context"

	"github.com/vanishs/boxweave/internal/endpoint"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

func (s *Service) dispatchForwardOriginal(ctx context.Context, original string, box state.OwnedBox, spec native.ForwardSpec, create bool) (string, error) {
	if spec.Endpoints.Listen.Type != endpoint.Unix {
		return s.Native.UpdateOwnedForward(ctx, box.Name, box.UUID, spec, create)
	}
	if spec.ForwardID == "" {
		return "", native.ErrEndpointEvidenceRequired
	}
	before, err := spec.ObserveEndpointSocket()
	if err != nil {
		return "", native.ErrEndpointPathUnverified
	}
	if err = s.Store.RecordEndpointDispatchEvidence(ctx, original, before); err != nil {
		return "", state.PreDispatchError{Class: "FORWARD_ENDPOINT_ORIGINAL_EVIDENCE_UNVERIFIED"}
	}
	return s.Native.UpdateOwnedEndpointForward(ctx, box.Name, box.UUID, spec, create, before)
}

func (s *Service) verifyForwardOriginal(ctx context.Context, original, nativeID string, box state.OwnedBox, spec native.ForwardSpec, create bool) error {
	if err := nativeDone(ctx, s.Native, nativeID); err != nil {
		return err
	}
	if err := s.Native.ObserveOwnedForward(ctx, box.Name, box.UUID, spec, create); err != nil {
		return state.VerificationObservation{Reason: "VERIFY_FORWARD_POSTSTATE_UNVERIFIED", Cause: err}
	}
	var err error
	if spec.Endpoints.Listen.Type == endpoint.Unix {
		socket, e := spec.ObserveEndpointSocket()
		if e != nil {
			return state.VerificationObservation{Reason: "VERIFY_FORWARD_SOCKET_POSTSTATE_UNVERIFIED", Cause: e}
		}
		if !create && socket.Present {
			claim, e := s.Store.EndpointDeleteCleanupEvidence(ctx, box.Project, original, nativeID)
			if e != nil || claim.ForwardID != spec.ForwardID || claim.Endpoints != spec.Endpoints || claim.NativeDevice != spec.Device || claim.BoxID != box.UUID || claim.Incarnation != box.Incarnation {
				return state.VerificationObservation{Reason: "VERIFY_FORWARD_CLEANUP_EVIDENCE_UNVERIFIED", Cause: state.ErrResourceLocked}
			}
			socket, e = s.Native.CleanupDeletedEndpoint(ctx, box.Name, box.UUID, spec, nativeID, claim.SocketEvidence.DeleteBefore)
			if e != nil {
				return state.VerificationObservation{Reason: "VERIFY_FORWARD_STALE_SOCKET_CLEANUP_UNVERIFIED", Cause: e}
			}
		}
		err = s.Store.FinalizeVerifiedEndpointForward(ctx, original, create, state.EndpointTerminalProof{NativeID: nativeID, Socket: socket})
	} else {
		err = s.Store.FinalizeVerifiedForward(ctx, original, create)
	}
	if err != nil {
		return state.VerificationObservation{Reason: "VERIFY_FORWARD_FINAL_DURABILITY_UNVERIFIED", Cause: err}
	}
	return state.ErrVerifiedForwardCommitted
}
