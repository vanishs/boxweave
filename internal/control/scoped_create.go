package control

import (
	"bytes"
	"context"
	"encoding/json"
	"net/http"
	"strconv"
	"strings"
	"time"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/install"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/peerscope"
	"github.com/vanishs/boxweave/internal/state"
	"github.com/vanishs/boxweave/internal/usermetadata"
)

func (s *Service) admitScopedCreate(ctx context.Context, req *mcp.CallToolRequest, in createBoxInput, start, internet bool) (*mcp.CallToolResult, state.Receipt, error) {
	principal, err := s.requestPrincipal(req)
	if err != nil {
		return nil, state.Receipt{}, err
	}
	if !usermetadata.Valid(in.UserMetadata) || in.InstanceOptions.ValidateTuning() != nil || in.Description != nil && len(*in.Description) > 512 {
		return nil, state.Receipt{}, state.ErrInvalid
	}
	options, err := json.Marshal(in.InstanceOptions)
	if err != nil {
		return nil, state.Receipt{}, err
	}
	in.InstanceOptions = in.InstanceOptions.ForCreate()
	intent := state.ScopedCreateIntent{Schema: 2, Project: s.Native.Project, Bridge: "incusbr-" + strings.TrimPrefix(s.Native.Project, "user-"),
		Name: in.Name, Start: start, Internet: internet, BootAutostart: *in.BootAutostart, CPU: in.CPU, MemoryMiB: in.MemoryMiB, DiskGiB: in.DiskGiB, Image: in.Image, ImageID: in.ImageID, Nesting: in.Nesting, Options: options, Description: in.Description, UserMetadata: in.UserMetadata}
	var source state.OwnedBox
	var claims []string
	if in.importArtifactID != "" {
		intent.ImportArtifactID = in.importArtifactID
		claims = append(claims, "artifact:"+in.importArtifactID)
	}
	if in.ImageID != "" {
		claims = append(claims, "image:"+in.ImageID)
	}
	if in.cloneSourceID != "" {
		source, err = s.Store.EnvironmentBoxHistory(ctx, principal.Layer, in.cloneSourceID)
		if err != nil {
			return nil, state.Receipt{}, err
		}
		intent.CloneSourceID, intent.CloneSourceName = source.UUID, source.Name
		intent.CloneSnapshotID = in.cloneSnapshotID
		claims = append(claims, "box:"+source.Name)
		if historical, ok, histErr := s.cloneReplaySourceName(ctx, principal, in.IdempotencyKey, intent, source); histErr != nil {
			return nil, state.Receipt{}, histErr
		} else if ok {
			intent.CloneSourceName = historical
			claims[len(claims)-1] = "box:" + historical
		}
	}
	if in.cloneSourceID != "" {
		original, already, replayErr := s.replayEnvironment(ctx, req, "box_create", in.IdempotencyKey, "", "box:"+in.Name, in.WorkRef, in.AgentRef, intent, claims)
		if replayErr != nil {
			return nil, state.Receipt{}, replayErr
		}
		if already {
			return &mcp.CallToolResult{}, original, nil
		}
		if source.State == "OWNED" {
			if err = s.refuseUnstoppedBox(ctx, source); err != nil {
				return nil, state.Receipt{}, err
			}
		}
	}
	r, err := s.admitEnvironment(ctx, req, "box_create", in.IdempotencyKey, "", "box:"+in.Name, in.WorkRef, in.AgentRef, intent, claims)
	if err != nil {
		return nil, state.Receipt{}, err
	}
	var nativeID string
	var reserved state.VerifiedCreateBinding
	var ownedImage *native.OwnedImageIdentity
	effect := func(ctx context.Context) (string, error) {
		// Gate before even a clone publication or archive import. Nothing has
		// been sent to Incus yet, so this refusal can safely release the claim.
		if e := install.NativeLANPreflight(ctx, r.ID); e != nil {
			return "", state.PreDispatchError{Class: "LAN_CREATE_PREFLIGHT_UNVERIFIED"}
		}
		if intent.CloneSourceID != "" || intent.ImportArtifactID != "" {
			if e := s.Native.CheckCreateTuningProject(ctx, in.InstanceOptions); e != nil {
				return "", preflightNative(e)
			}
		}
		if intent.ImageID != "" {
			image, e := s.Store.OwnedImage(ctx, principal.Layer, intent.ImageID)
			if e != nil {
				return "", state.PreDispatchError{Class: "OWNED_IMAGE_UNVERIFIED"}
			}
			identity := nativeImageIdentity(image)
			ownedImage = &identity
		}
		if intent.ImportArtifactID != "" {
			obj, e := s.Store.Artifact(ctx, principal.Layer, intent.ImportArtifactID)
			if e != nil {
				return "", state.PreDispatchError{Class: "SEALED_ARTIFACT_UNVERIFIED"}
			}
			f, e := s.Store.OpenArtifactForImport(ctx, principal.Layer, intent.ImportArtifactID, r.ID)
			if e != nil {
				return "", state.PreDispatchError{Class: "SEALED_ARTIFACT_UNVERIFIED"}
			}
			defer f.Close()
			id, e := s.publishArtifactImage(ctx, f, r.ID, obj)
			if e != nil {
				return id, preflightNative(e)
			}
			if e = s.Store.RecordClonePublicationAck(ctx, r.ID, id); e != nil {
				return id, state.VerificationUncertain{Class: "IMPORT_IMAGE_ACK_UNVERIFIED"}
			}
			identity, e := s.Native.ObservePublishedImage(ctx, id, r.ID)
			if e != nil {
				return "", state.VerificationUncertain{Class: "IMPORT_IMAGE_UNVERIFIED"}
			}
			if e = s.Store.RecordClonePublishedImage(ctx, r.ID, id, identity.Fingerprint); e != nil {
				return "", state.VerificationUncertain{Class: "IMPORT_IMAGE_LEDGER_UNVERIFIED"}
			}
			ownedImage = &identity
		}
		if intent.CloneSourceID != "" {
			var id string
			var e error
			if intent.CloneSnapshotID != "" {
				snap, err := s.Store.OwnedArchiveChild(ctx, principal.Layer, source.UUID, "snapshot", intent.CloneSnapshotID)
				if err != nil {
					return "", state.PreDispatchError{Class: "OWNED_SNAPSHOT_UNVERIFIED"}
				}
				id, e = s.Native.PublishExactSnapshotImage(ctx, source.Name, source.UUID, r.ID, native.ArchiveChild{ID: snap.ID, Kind: "snapshot", CreatedAt: snap.CreatedAt})
			} else {
				id, e = s.Native.PublishExactBoxImage(ctx, source.Name, source.UUID, r.ID)
			}
			if e != nil {
				return id, preflightNative(e)
			}
			if e = s.Store.RecordClonePublicationAck(ctx, r.ID, id); e != nil {
				// Preserve the acknowledged child ID if its event transaction
				// failed; no target Create was sent.
				return id, state.VerificationUncertain{Class: "CLONE_PUBLICATION_ACK_UNVERIFIED"}
			}
			identity, e := s.Native.ObservePublishedImage(ctx, id, r.ID)
			if e != nil {
				return "", state.VerificationUncertain{Class: "CLONE_PUBLICATION_UNVERIFIED"}
			}
			if e = s.Store.RecordClonePublishedImage(ctx, r.ID, id, identity.Fingerprint); e != nil {
				return "", state.VerificationUncertain{Class: "CLONE_PUBLICATION_LEDGER_UNVERIFIED"}
			}
			ownedImage = &identity
		}
		id, e := s.Native.CreateScopedQuarantined(ctx, native.InstanceAction{UserMetadata: in.UserMetadata, Description: in.Description, OperationID: r.ID, Name: in.Name, CPU: in.CPU, MemoryMiB: in.MemoryMiB, DiskGiB: in.DiskGiB, Image: in.Image, OwnedImage: ownedImage, Start: start, Internet: internet, Nesting: in.Nesting, Options: in.InstanceOptions},
			func(b native.VerifiedStaticPeerBinding) (bool, error) {
				ok, e := s.Store.StageCreateBinding(ctx, r.ID, intent.Project, intent.Name, state.VerifiedCreateBinding(b))
				if ok && e == nil {
					reserved = state.VerifiedCreateBinding(b)
				}
				return ok, e
			}, s.Store.ReadScopedCreateAddressHolds)
		nativeID = id
		return id, preflightNative(e)
	}
	verify := func(ctx context.Context) error {
		// Keep the historical compatibility class (the worker previously
		// recorded POSTCONDITION_UNVERIFIED). Only the bounded event detail
		// is refined, never the existing recovery predicates.
		unknown := func(reason string) error {
			return state.VerificationObservation{Reason: reason}
		}
		op, e := s.Native.ObserveUntilFinal(ctx, nativeID)
		if api.StatusErrorCheck(e, http.StatusNotFound) {
			if e = s.Native.OriginalOperationInactive(ctx, nativeID); e != nil {
				return unknown("VERIFY_CREATE_ORIGINAL_INACTIVE_UNVERIFIED")
			}
		} else if e = nativeTerminalObservation(op, e, nativeID); e != nil {
			return e
		}
		receipt, e := install.NativeScopedLifecycleCall(ctx, r.ID, "CREATE")
		if e != nil {
			return unknown("VERIFY_CREATE_ROOT_CALL_UNVERIFIED")
		}
		acl, e := peerscope.ACLName(intent.Project, intent.Bridge, receipt.UUID)
		if e != nil {
			return unknown("VERIFY_CREATE_ROOT_RECEIPT_UNVERIFIED")
		}
		reserved.ACL = acl
		if receipt.Project != intent.Project || receipt.Name != in.Name || receipt.NativeID != nativeID || receipt.Binding != reserved || receipt.Start != start || receipt.Internet != internet || receipt.BootAutostart != intent.BootAutostart {
			return unknown("VERIFY_CREATE_ROOT_RECEIPT_UNVERIFIED")
		}
		if ownedImage != nil {
			if e = s.Native.VerifyCreatedImage(ctx, in.Name, receipt.UUID, r.ID, *ownedImage); e != nil {
				return unknown("VERIFY_CREATE_IMAGE_UNVERIFIED")
			}
		}
		if start {
			if e = install.NativeLANPreflight(ctx, r.ID); e != nil {
				return unknown("VERIFY_CREATE_START_LAN_UNVERIFIED")
			}
			id, e := s.Native.SetPower(ctx, in.Name, receipt.UUID, "start")
			if e != nil {
				return unknown("VERIFY_CREATE_START_DISPATCH_UNVERIFIED")
			}
			op, e := s.Native.ObserveUntilFinal(ctx, id)
			if api.StatusErrorCheck(e, http.StatusNotFound) {
				if e = s.Native.OriginalOperationInactive(ctx, id); e != nil {
					return unknown("VERIFY_CREATE_START_RECEIPT_UNAVAILABLE")
				}
			} else if e = nativeTerminalObservation(op, e, id); e != nil {
				// The Start is a child phase, not the stored original Create
				// native ID. Do not misattribute its terminal status.
				if op != nil && id != "" && op.ID == id && op.StatusCode.IsFinal() && op.StatusCode != api.Success {
					if op.StatusCode == api.Failure {
						return unknown(classifiedStartFailureReason(op, "VERIFY_CREATE_START_TERMINAL_FAILURE"))
					}
					return unknown("VERIFY_CREATE_START_TERMINAL_NON_SUCCESS")
				}
				return unknown("VERIFY_CREATE_START_OBSERVATION_UNVERIFIED")
			}
			deadline := time.Now().Add(10 * time.Second)
			verified := false
			for time.Now().Before(deadline) && ctx.Err() == nil {
				b, e := s.Native.ObserveOriginalCreateStaticPeerBinding(ctx, in.Name, receipt.UUID, r.ID)
				if e == nil && state.VerifiedCreateBinding(b) == receipt.Binding {
					verified = true
					break
				}
				select {
				case <-ctx.Done():
					return unknown("VERIFY_CREATE_START_BINDING_UNVERIFIED")
				case <-time.After(350 * time.Millisecond):
				}
			}
			if !verified {
				return unknown("VERIFY_CREATE_START_BINDING_UNVERIFIED")
			}
		}
		for i := 0; i < 2; i++ {
			got, e := s.Native.ObserveCreatedByOperation(ctx, in.Name, r.ID)
			if e != nil {
				return unknown("VERIFY_RESOURCE_POSTREAD_UNVERIFIED")
			}
			if got.UUID != receipt.UUID || got.Internet != internet || !exactCreateNativeShape(got, in) || got.NativeOptions["boot.autostart"] != strconv.FormatBool(intent.BootAutostart) || start && got.NativeState != "Running" && got.NativeState != "Ready" || !start && got.NativeState != "Stopped" {
				return unknown("VERIFY_REQUESTED_POSTSTATE_MISMATCH")
			}
			if ownedImage != nil {
				if e = s.Native.VerifyCreatedImage(ctx, in.Name, receipt.UUID, r.ID, *ownedImage); e != nil {
					return unknown("VERIFY_CREATE_IMAGE_UNVERIFIED")
				}
			}
			b := receipt.Binding
			if e = s.Native.VerifyPinnedDeleteNIC(ctx, in.Name, receipt.UUID, b.Bridge, b.ACL, b.MAC, b.IPv4, b.IPv6); e != nil {
				return unknown("VERIFY_LIFECYCLE_NATIVE_UNVERIFIED")
			}
		}
		if e = s.Store.FinalizeVerifiedScopedCreate(ctx, r.ID, intent.Project, in.Name, receipt.UUID, receipt.Binding); e != nil {
			return unknown("VERIFY_CREATE_FINAL_DURABILITY_UNVERIFIED")
		}
		return state.ErrVerifiedCreateCommitted
	}
	r, err = s.submitNative(r, effect, verify)
	return &mcp.CallToolResult{}, r, err
}

func cloneIntentCallerFieldsMatch(prior, current state.ScopedCreateIntent) bool {
	return prior.Schema == current.Schema && prior.Project == current.Project && prior.Bridge == current.Bridge &&
		prior.Name == current.Name && prior.Start == current.Start && prior.Internet == current.Internet &&
		prior.BootAutostart == current.BootAutostart && prior.CPU == current.CPU && prior.MemoryMiB == current.MemoryMiB &&
		prior.DiskGiB == current.DiskGiB && prior.Image == current.Image && prior.ImageID == current.ImageID &&
		prior.CloneSourceID == current.CloneSourceID && prior.CloneSnapshotID == current.CloneSnapshotID &&
		prior.ImportArtifactID == current.ImportArtifactID && prior.Nesting == current.Nesting &&
		bytes.Equal(prior.Options, current.Options) && equalStringPtr(prior.Description, current.Description) &&
		mapsEqual(prior.UserMetadata, current.UserMetadata)
}

func equalStringPtr(a, b *string) bool {
	if a == nil || b == nil {
		return a == b
	}
	return *a == *b
}

func mapsEqual(a, b map[string]string) bool {
	if len(a) != len(b) {
		return false
	}
	for k, v := range a {
		if b[k] != v {
			return false
		}
	}
	return true
}

// cloneReplaySourceName keeps the clone-time source name on exact original
// retry after a later source rename. Caller-visible clone fields must match.
func (s *Service) cloneReplaySourceName(ctx context.Context, principal RequestPrincipal, key string, current state.ScopedCreateIntent, source state.OwnedBox) (string, bool, error) {
	action, raw, found, err := s.Store.OriginalActorIntent(ctx, principal.Layer, principal.ActorID, key)
	if err != nil || !found || action != "box_create" {
		return "", false, err
	}
	var prior state.ScopedCreateIntent
	if json.Unmarshal(raw, &prior) != nil || prior.CloneSourceName == "" || prior.CloneSourceName == source.Name {
		return "", false, nil
	}
	if !cloneIntentCallerFieldsMatch(prior, current) {
		return "", false, nil
	}
	ok, err := s.Store.CreateNameLineageIncludes(ctx, principal.Layer, source.UUID, source.Incarnation, source.Name, prior.CloneSourceName)
	if err != nil || !ok {
		return "", false, err
	}
	return prior.CloneSourceName, true, nil
}
