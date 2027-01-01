package control

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"regexp"
	"slices"
	"strconv"
	"time"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/install"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/resourcepolicy"
	"github.com/vanishs/boxweave/internal/state"
	"github.com/vanishs/boxweave/internal/usermetadata"
)

var validBoxName = regexp.MustCompile(`^[a-z][a-z0-9-]{1,62}$`)
var validBoxNamePrefix = regexp.MustCompile(`^[a-z][a-z0-9-]{0,62}$`)

type workLabels struct {
	WorkRef  string `json:"work_ref,omitempty"`
	AgentRef string `json:"agent_ref,omitempty"`
}

type mutationBase struct {
	IdempotencyKey string `json:"idempotency_key"`
	workLabels
}

type createBoxInput struct {
	UserMetadata map[string]string `json:"user_metadata,omitempty" jsonschema:"Initial instance-local discovery metadata; at most 32 keys, 64 ASCII key bytes, 256 UTF-8 value bytes; reserved BoxWeave and legacy cloud-init keys excluded; no secrets."`
	Description  *string           `json:"description,omitempty" jsonschema:"Optional Box description; up to 512 UTF-8 bytes. Empty clears the description."`
	native.InstanceOptions
	IdempotencyKey   string `json:"idempotency_key"`
	Name             string `json:"name"`
	CPU              int    `json:"cpu,omitempty"`
	MemoryMiB        int64  `json:"memory_mib,omitempty"`
	DiskGiB          int64  `json:"disk_gib,omitempty"`
	Image            string `json:"image,omitempty"`
	ImageID          string `json:"image_id,omitempty"`
	ArtifactID       string `json:"artifact_id,omitempty"`
	cloneSourceID    string
	cloneSnapshotID  string
	importArtifactID string
	Start            *bool  `json:"start,omitempty" jsonschema:"Start the new Box immediately (default true). Independent of boot.autostart."`
	Nesting          bool   `json:"security.nesting,omitempty" jsonschema:"Enable Incus nesting, separate from lxc.apparmor.allow_nesting. Grants no AppArmor policy or UID/GID delegation rights."`
	Internet         *bool  `json:"internet,omitempty"`
	WorkRef          string `json:"work_ref,omitempty"`
	AgentRef         string `json:"agent_ref,omitempty"`
}

type boxIdentityInput struct {
	BoxID string `json:"box_id"`
}

type listBoxesInput struct {
	UserMetadataFilter map[string]string `json:"user_metadata_filter,omitempty" jsonschema:"At most 16 conjunctive exact case-sensitive metadata predicates; empty filter value means key exists. Bounded native scan; limit counts scanned Boxes, not matches."`
	Name               string            `json:"name,omitempty" jsonschema:"Exact owned Box name; filtered before pagination. Cannot combine with name_prefix."`
	NamePrefix         string            `json:"name_prefix,omitempty" jsonschema:"Owned Box name prefix matching ^[a-z][a-z0-9-]{0,62}$; filtered before pagination. Cannot combine with name."`
	Status             string            `json:"status,omitempty" jsonschema:"Observed native status Running, Stopped, Frozen or Error; scan continuation can occur on an empty page."`
	BoxIDs             []string          `json:"box_ids,omitempty" jsonschema:"Up to 16 distinct exact Box UUIDs; cannot combine with name, name_prefix, status, limit or cursor."`
	Metrics            bool              `json:"metrics,omitempty" jsonschema:"Include per-item metrics and coverage; unavailable metrics do not imply missing Box."`
	Limit              int               `json:"limit,omitempty" jsonschema:"Page size 1..100; omission defaults to 20."`
	After              string            `json:"cursor,omitempty"`
}

type listBoxesResult struct {
	Items      []boxListItem     `json:"items,omitempty"`
	Scanned    int               `json:"scanned,omitempty"`
	Coverage   string            `json:"coverage,omitempty"`
	TrackingID string            `json:"tracking_id"`
	Boxes      []native.BoxState `json:"boxes"`
	NextCursor string            `json:"next_cursor,omitempty"`
}

type getBoxInput struct {
	Include        []string          `json:"include,omitempty" jsonschema:"Distinct sections metrics, snapshots, backups, volumes, peers, forwards, operations, readiness. Incompatible with view, detail and legacy cursor/limit."`
	SectionCursors map[string]string `json:"section_cursors,omitempty" jsonschema:"Per included paginated section cursor returned by the prior request."`
	SectionLimit   int               `json:"section_limit,omitempty" jsonschema:"Per-section page limit 1..20; default 10."`
	Cursor         string            `json:"cursor,omitempty"`
	Limit          int               `json:"limit,omitempty"`
	BoxID          string            `json:"box_id"`
	View           string            `json:"view,omitempty" jsonschema:"metrics: scoped point sample; snapshots/backups: paginated managed root archive children. Omit for basic state."`
	Detail         bool              `json:"detail,omitempty" jsonschema:"Set true to include runtime State, Snapshots, and Backups; otherwise return basic instance information."`
}

type getBoxResult struct {
	Sections        map[string]boxSection `json:"sections,omitempty"`
	ArchiveChildren []archiveChildView    `json:"archive_children,omitempty"`
	NextCursor      string                `json:"next_cursor,omitempty"`
	TrackingID      string                `json:"tracking_id"`
	Box             native.BoxState       `json:"box"`
	InstanceFull    map[string]any        `json:"instance_full,omitempty"`
	Metrics         map[string]any        `json:"metrics,omitempty"`
	ObservedAt      *time.Time            `json:"observed_at,omitempty"`
	Attention       attentionSnapshot     `json:"attention"`
}

type operateBoxInput struct {
	BoxID          string `json:"box_id"`
	IdempotencyKey string `json:"idempotency_key"`
	WorkRef        string `json:"work_ref,omitempty"`
	AgentRef       string `json:"agent_ref,omitempty"`
}

type startBoxInput struct {
	operateBoxInput
	Mode *string `json:"mode,omitempty" jsonschema:"Omit or use start to start a stopped Box; restart explicitly restarts a running Box; resume unfreezes a paused Box."`
}

type stopBoxInput struct {
	operateBoxInput
	Mode           *string `json:"mode,omitempty" jsonschema:"Omit or use stop to stop a running or paused Box. pause freezes a running Box."`
	TimeoutSeconds *int    `json:"timeout_seconds,omitempty" jsonschema:"Positive graceful stop timeout in seconds, 1 through 600; omitted defaults to 30. Forbidden with force=true or mode=pause."`
	Force          *bool   `json:"force,omitempty" jsonschema:"Immediate forced stop. Omit or false keeps graceful shutdown. Cannot combine with timeout_seconds or mode=pause."`
}

type updateBoxInput struct {
	UserMetadata *usermetadata.Patch    `json:"user_metadata,omitempty" jsonschema:"Explicit set map and remove key list; no overlap, empty values, reserved keys or implicit replacement."`
	GPUDevices   *[]native.GPUSelection `json:"gpu_devices,omitempty" jsonschema:"Omit to preserve GPU; empty list removes; one exact PCI GPU selection from host_status attaches it to a stopped Box. GPU is shared, not reserved."`
	Description  *string                `json:"description,omitempty" jsonschema:"Optional Box description; up to 512 UTF-8 bytes. Empty clears the description."`
	native.InstanceOptions
	BoxID          string  `json:"box_id"`
	IdempotencyKey string  `json:"idempotency_key"`
	CPU            *int    `json:"cpu,omitempty"`
	MemoryMiB      *int64  `json:"memory_mib,omitempty"`
	DiskGiB        *int64  `json:"disk_gib,omitempty"`
	Nesting        *bool   `json:"security.nesting,omitempty" jsonschema:"Toggle Incus nesting; omit to preserve. Grants no AppArmor policy or UID/GID delegation rights."`
	Internet       *bool   `json:"internet,omitempty"`
	Name           *string `json:"name,omitempty" jsonschema:"Rename a stopped Box. UUID stays the same. Cannot combine with other box_update fields."`
	WorkRef        string  `json:"work_ref,omitempty"`
	AgentRef       string  `json:"agent_ref,omitempty"`
}

type execBoxInput struct {
	BoxID          string            `json:"box_id"`
	IdempotencyKey string            `json:"idempotency_key"`
	Argv           []string          `json:"argv"`
	Cwd            string            `json:"cwd,omitempty"`
	GuestUID       uint32            `json:"guest_uid,omitempty"`
	GuestGID       uint32            `json:"guest_gid,omitempty"`
	Environment    map[string]string `json:"env,omitempty"`
	TimeoutMS      int               `json:"timeout_ms,omitempty"`
	Mode           string            `json:"mode,omitempty" jsonschema:"recorded (default) or attached. attached holds WaitForWS sockets, allows live output reads and cancel, and does not survive controller restart."`
	WorkRef        string            `json:"work_ref,omitempty"`
	AgentRef       string            `json:"agent_ref,omitempty"`
}

func mutationAnnotations(destructive bool) *mcp.ToolAnnotations {
	return effectAnnotations(destructive, false)
}

// effectAnnotations describes the entire reachable tool surface, not authority.
func effectAnnotations(destructive, openWorld bool) *mcp.ToolAnnotations {
	return &mcp.ToolAnnotations{ReadOnlyHint: false, IdempotentHint: false,
		DestructiveHint: &destructive, OpenWorldHint: &openWorld}
}

func boundedWorkLabels(req *mcp.CallToolRequest, work, agent string) (string, string, error) {
	if req != nil && req.Params != nil {
		meta := req.Params.GetMeta()
		for _, pair := range []struct {
			key  string
			dest *string
		}{
			{"io.boxweave.work_ref", &work}, {"io.boxweave.agent_ref", &agent},
		} {
			raw, exists := meta[pair.key]
			if !exists {
				continue
			}
			label, ok := raw.(string)
			if !ok || label == "" || !state.ValidCorrelationRef(label) {
				return "", "", state.ErrInvalid
			}
			if *pair.dest != "" && *pair.dest != label {
				return "", "", state.ErrConflict
			}
			*pair.dest = label
		}
	}
	if !state.ValidCorrelationRef(work) || !state.ValidCorrelationRef(agent) {
		return "", "", state.ErrInvalid
	}
	return work, agent, nil
}

func safeJSON(v any) ([]byte, error) {
	b, err := json.Marshal(v)
	if err != nil || len(b) > 4096 {
		return nil, state.ErrInvalid
	}
	return b, nil
}

// The Box metadata/typed options use the durable Store's actual encoded
// intent budget. Other existing domains retain their previous budget.
func safeIntentJSON(action string, v any) ([]byte, error) {
	if action != "box_create" && action != "box_update" {
		return safeJSON(v)
	}
	b, err := json.Marshal(v)
	if err != nil || len(b) > 65536 {
		return nil, state.ErrInvalid
	}
	return b, nil
}

// replayNative checks an already accepted original before live Box inspection.
// This preserves exact idempotent receipts across verified deletion, native
// timeout, UNKNOWN and process restart without redispatch or name adoption.
func (s *Service) replayNative(ctx context.Context, req *mcp.CallToolRequest,
	action, key, boxID, work, agent string, intent any) (state.Receipt, bool, error) {
	principal, err := s.requestPrincipal(req)
	if err != nil {
		return state.Receipt{}, false, err
	}
	if key == "" || boxID == "" {
		return state.Receipt{}, false, state.ErrInvalid
	}
	work, agent, err = boundedWorkLabels(req, work, agent)
	if err != nil {
		return state.Receipt{}, false, err
	}
	safe, err := safeIntentJSON(action, intent)
	if err != nil {
		return state.Receipt{}, false, err
	}
	rec, err := s.Store.Replay(ctx, state.Admission{
		Layer: principal.Layer, ActorID: principal.ActorID, TokenID: principal.TokenID,
		Key: key, Action: action, BoxUUID: boxID,
		Incarnation: boxID, SafeIntent: safe,
		WorkRef: work, AgentRef: agent,
	})
	if errors.Is(err, state.ErrNotFound) {
		return state.Receipt{}, false, nil
	}
	return rec, err == nil, err
}

func (s *Service) admitNative(ctx context.Context, req *mcp.CallToolRequest,
	action, key, boxUUID, incarnation, resourceKey, work, agent string, intent any) (state.Receipt, error) {
	principal, err := s.requestPrincipal(req)
	if err != nil {
		return state.Receipt{}, err
	}
	if key == "" {
		return state.Receipt{}, state.ErrInvalid
	}
	work, agent, err = boundedWorkLabels(req, work, agent)
	if err != nil {
		return state.Receipt{}, err
	}
	b, err := safeIntentJSON(action, intent)
	if err != nil {
		return state.Receipt{}, err
	}
	requestID, err := newTrackingID()
	if err != nil {
		return state.Receipt{}, err
	}
	return s.admitNetwork(ctx, state.Admission{
		Layer: principal.Layer, ActorID: principal.ActorID, TokenID: principal.TokenID, Key: key, Action: action,
		BoxUUID: boxUUID, Incarnation: incarnation, ResourceKey: resourceKey,
		WorkRef: work, AgentRef: agent, SafeIntent: b, RequestID: requestID, CleanupDependencies: action == "box_delete",
	})
}

func (s *Service) admitNativeKeys(ctx context.Context, req *mcp.CallToolRequest,
	action, key, boxUUID, incarnation, resourceKey, work, agent string, intent any, extra []string) (state.Receipt, error) {
	principal, err := s.requestPrincipal(req)
	if err != nil {
		return state.Receipt{}, err
	}
	if key == "" {
		return state.Receipt{}, state.ErrInvalid
	}
	work, agent, err = boundedWorkLabels(req, work, agent)
	if err != nil {
		return state.Receipt{}, err
	}
	b, err := safeIntentJSON(action, intent)
	if err != nil {
		return state.Receipt{}, err
	}
	requestID, err := newTrackingID()
	if err != nil {
		return state.Receipt{}, err
	}
	return s.admitNetwork(ctx, state.Admission{
		Layer: principal.Layer, ActorID: principal.ActorID, TokenID: principal.TokenID, Key: key, Action: action,
		BoxUUID: boxUUID, Incarnation: incarnation, ResourceKey: resourceKey, ResourceKeys: extra,
		WorkRef: work, AgentRef: agent, SafeIntent: b, RequestID: requestID,
	})
}

func (s *Service) admitNetwork(ctx context.Context, a state.Admission) (state.Receipt, error) {
	return s.Store.AdmitScoped(ctx, a)
}

func (s *Service) worker() state.Worker {
	w := state.Worker{Store: s.Store, Budget: 15 * time.Minute}
	if s.automaticRecoveryEnabled {
		w.AfterExecute = s.reconcileRecentOriginal
	}
	return w
}

func preflightNative(err error) error {
	if err == nil {
		return nil
	}
	if class := native.ArchiveDenialClass(err); class != "" {
		return state.PreDispatchError{Class: class}
	}
	if class := native.CapabilityDenialClass(err); class != "" {
		return state.PreDispatchError{Class: class}
	}
	if errors.Is(err, native.ErrNativeExecQuotaLow) {
		return state.PreDispatchError{Class: "NATIVE_EXEC_SPOOL_QUOTA_HEADROOM_LOW"}
	}
	if errors.Is(err, native.ErrNativeUnsupported) ||
		errors.Is(err, native.ErrUnsafeNetwork) ||
		errors.Is(err, native.ErrNotOwned) ||
		errors.Is(err, native.ErrNativeDependents) {
		return state.PreDispatchError{Class: "SAFE_NATIVE_PREFLIGHT_DENIED"}
	}
	return err
}

func (s *Service) readOwnedLedger(ctx context.Context, req *mcp.CallToolRequest, uuid string) (state.OwnedBox, error) {
	principal, err := s.requestPrincipal(req)
	if err != nil {
		return state.OwnedBox{}, err
	}
	return s.readOwnedLedgerFor(ctx, principal, uuid)
}

func (s *Service) readOwnedLedgerFor(ctx context.Context, principal RequestPrincipal, uuid string) (state.OwnedBox, error) {
	box, err := s.Store.OwnedBox(ctx, principal.Layer, uuid)
	if errors.Is(err, state.ErrNotFound) {
		// A missing/foreign UUID is deliberately indistinguishable. Do not
		// expose the backing Operation-store error as the user-facing Box type.
		return state.OwnedBox{}, fmt.Errorf("BOX_NOT_FOUND_OR_NOT_OWNED: %w", err)
	}
	if err != nil {
		return box, err
	}
	return box, nil
}

func (s *Service) readOwned(ctx context.Context, req *mcp.CallToolRequest, uuid string) (state.OwnedBox, error) {
	principal, err := s.requestPrincipal(req)
	if err != nil {
		return state.OwnedBox{}, err
	}
	return s.readOwnedFor(ctx, principal, uuid)
}

func (s *Service) readOwnedFor(ctx context.Context, principal RequestPrincipal, uuid string) (state.OwnedBox, error) {
	box, err := s.readOwnedLedgerFor(ctx, principal, uuid)
	if err != nil {
		return box, err
	}
	if _, _, err = s.Native.GetExactBox(ctx, box.Name, box.UUID); err != nil {
		return state.OwnedBox{}, err
	}
	return box, nil
}

func nativeDone(ctx context.Context, r native.Reader, nativeID string) error {
	op, err := r.ObserveUntilFinal(ctx, nativeID)
	return nativeTerminalObservation(op, err, nativeID)
}

func nativeStartDone(ctx context.Context, r native.Reader, nativeID string, verifyMissing func(*api.Operation) bool) error {
	op, err := r.ObserveUntilFinal(ctx, nativeID)
	obs := nativeTerminalObservation(op, err, nativeID)
	if obs == nil {
		return nil
	}
	var observation state.VerificationObservation
	if !errors.As(obs, &observation) || observation.Reason != "VERIFY_NATIVE_TERMINAL_FAILURE" {
		return obs
	}
	if verifyMissing(op) {
		return state.VerifiedEffectFailure{Class: "DEVICE_REQUIRED_HOTPLUG_MISSING"}
	}
	observation.Reason = classifiedStartFailureReason(op, observation.Reason)
	return observation
}

// Record the observation, not an assertion that the effect did or did not
// occur. Even a known native failure can leave a partial effect.
func nativeTerminalObservation(op *api.Operation, err error, nativeID string) error {
	if err != nil {
		reason := "VERIFY_NATIVE_READ_UNVERIFIED"
		switch {
		case errors.Is(err, context.DeadlineExceeded), errors.Is(err, context.Canceled):
			reason = "VERIFY_NATIVE_OBSERVATION_INTERRUPTED"
		case api.StatusErrorCheck(err, http.StatusNotFound):
			reason = "VERIFY_NATIVE_RECEIPT_UNAVAILABLE"
		}
		return state.VerificationObservation{Reason: reason, Cause: err}
	}
	if op == nil || nativeID == "" || op.ID != nativeID {
		return state.VerificationObservation{Reason: "VERIFY_NATIVE_IDENTITY_UNVERIFIED", Cause: native.ErrUnverified}
	}
	if !op.StatusCode.IsFinal() {
		return state.VerificationObservation{Reason: "VERIFY_NATIVE_READ_UNVERIFIED", Cause: native.ErrUnverified}
	}
	if op.StatusCode == api.Failure {
		return state.VerificationObservation{Reason: "VERIFY_NATIVE_TERMINAL_FAILURE", Cause: native.ErrUnverified}
	}
	if op.StatusCode != api.Success {
		return state.VerificationObservation{Reason: "VERIFY_NATIVE_TERMINAL_NON_SUCCESS", Cause: native.ErrUnverified}
	}
	return nil
}

func classifiedStartFailureReason(op *api.Operation, fallback string) string {
	if op == nil {
		return fallback
	}
	switch native.ClassifyStartConfinementFailure(op.Err) {
	case "APPARMOR":
		if fallback == "VERIFY_CREATE_START_TERMINAL_FAILURE" {
			return "VERIFY_CREATE_START_APPARMOR_DENIED"
		}
		return "VERIFY_NATIVE_START_APPARMOR_DENIED"
	case "BPF":
		if fallback == "VERIFY_CREATE_START_TERMINAL_FAILURE" {
			return "VERIFY_CREATE_START_BPF_DENIED"
		}
		return "VERIFY_NATIVE_START_BPF_DENIED"
	case "CONFINEMENT":
		if fallback == "VERIFY_CREATE_START_TERMINAL_FAILURE" {
			return "VERIFY_CREATE_START_CONFINEMENT_DENIED"
		}
		return "VERIFY_NATIVE_START_CONFINEMENT_DENIED"
	default:
		return fallback
	}
}

// observeOriginalCreateSettled tolerates Incus post-create status propagation.
// It is read-only and never retries Create or Start. Foreign identity or
// unsafe NIC evidence refuses immediately; other transient observations get
// a bounded read window. A stable stopped guest is returned as a residual
// only after giving the requested startup a chance to settle.
// A postread must prove the requested native shape as well as the user
// marker and effective ACL. A native operation that left a same-name but
// differently sized/resourced guest is NOT considered a complete Create.
func exactCreateNativeShape(g native.BoxState, in createBoxInput) bool {
	return len(g.DeviceInventory) == 0 && g.GPUConfigState == "NONE" && len(g.GPUDevices) == 0 &&
		(in.Description == nil || g.Description == *in.Description) && g.CPU == strconv.Itoa(in.CPU) &&
		g.Memory == fmt.Sprintf("%dMiB", in.MemoryMiB) &&
		g.RootDiskSize == fmt.Sprintf("%dGiB", in.DiskGiB) &&
		g.Nesting == in.Nesting &&
		in.InstanceOptions.Matches(g.NativeOptions) && g.UserMetadataCoverage != "UNVERIFIED" && usermetadata.Equal(in.UserMetadata, g.MetadataMap())
}

func (s *Service) observeOriginalCreateSettled(ctx context.Context, name, originalID string, start, internet, nativeFailed bool) (native.BoxState, error) {
	return settleOriginalCreateWithNativeFailure(ctx, 6*time.Second, func(readCtx context.Context) (native.BoxState, error) {
		return s.Native.ObserveCreatedByOperation(readCtx, name, originalID)
	}, start, internet, nativeFailed)
}

// The injected read-only observation makes the settle rules testable without
// inventing native operation replies or issuing additional mutations.
func settleOriginalCreate(ctx context.Context, budget time.Duration, observe func(context.Context) (native.BoxState, error), start, internet bool) (native.BoxState, error) {
	return settleOriginalCreateWithNativeFailure(ctx, budget, observe, start, internet, false)
}

// A terminal FAILED Incus Create operation must never be reconciled from an
// instantaneous Running observation: Incus can transiently report Running
// before a failed LXC start settles back to Stopped. Require two consistent
// STOPPED readbacks with the same native UUID, or leave the original UNKNOWN.
func settleOriginalCreateWithNativeFailure(ctx context.Context, budget time.Duration, observe func(context.Context) (native.BoxState, error), start, internet, nativeFailed bool) (native.BoxState, error) {
	ctx, cancel := context.WithTimeout(ctx, budget)
	defer cancel()
	var stopped native.BoxState
	for {
		observed, err := observe(ctx)
		if errors.Is(err, native.ErrNotOwned) || errors.Is(err, native.ErrUnsafeNetwork) {
			return native.BoxState{}, state.VerificationUncertain{Class: "NATIVE_CREATE_IDENTITY_OR_NIC_UNVERIFIED"}
		}
		if err == nil {
			if observed.Internet != internet {
				return native.BoxState{}, state.VerificationUncertain{Class: "NATIVE_CREATE_EGRESS_UNVERIFIED"}
			}
			if nativeFailed {
				if observed.NativeState == "Stopped" && observed.UUID != "" {
					if stopped.UUID != "" && stopped.UUID != observed.UUID {
						return native.BoxState{}, state.VerificationUncertain{Class: "NATIVE_CREATE_IDENTITY_OR_NIC_UNVERIFIED"}
					}
					if stopped.UUID == observed.UUID && stopped.UUID != "" {
						return observed, nil
					}
					stopped = observed
				} else {
					stopped = native.BoxState{}
				}
			} else {
				if (start && observed.NativeState == "Running") ||
					(!start && observed.NativeState == "Stopped") {
					return observed, nil
				}
				if start && observed.NativeState == "Stopped" {
					stopped = observed
				}
			}
		}
		timer := time.NewTimer(350 * time.Millisecond)
		select {
		case <-ctx.Done():
			timer.Stop()
			if stopped.UUID != "" {
				// Re-read the exact UUID after settling to reject name reuse.
				finalCtx, finalCancel := context.WithTimeout(context.Background(), 2*time.Second)
				final, err := observe(finalCtx)
				finalCancel()
				if err == nil && final.UUID == stopped.UUID && final.NativeState == "Stopped" &&
					final.Internet == internet {
					return final, nil
				}
			}
			return native.BoxState{}, state.VerificationUncertain{Class: "NATIVE_CREATE_POSTREAD_UNVERIFIED"}
		case <-timer.C:
		}
	}
}

func (s *Service) submitNative(r state.Receipt, effect state.NativeEffect, verify state.VerifyEffect) (state.Receipt, error) {
	return s.submitNativeBudget(r, effect, verify, 15*time.Minute)
}

func (s *Service) submitNativeBudget(r state.Receipt, effect state.NativeEffect, verify state.VerifyEffect, budget time.Duration) (state.Receipt, error) {
	if r.Duplicate {
		return r, nil
	}
	w := s.worker()
	w.Budget = budget
	if err := w.Submit(r.ID, effect, verify); err != nil {
		// Do not resubmit by creating a new native key if the first worker
		// scheduling attempt is uncertain. The persisted receipt remains.
		// If Submit failed before a worker claimed the original, settle a
		// leftover ADMITTED row so the resource lock does not survive.
		_ = s.Store.SettleUnclaimedAdmission(r.ID)
		return r, err
	}
	return r, nil
}

// Verify existing pin before and after a mutation; no implicit change to
// network bindings or address fences during ordinary power/resource operations.
func (s *Service) verifyLifecyclePin(ctx context.Context, id string, box state.OwnedBox) error {
	_, err := s.observeLifecyclePin(ctx, id, box)
	return err
}

func (s *Service) observeLifecyclePin(ctx context.Context, id string, box state.OwnedBox) (*native.PowerNIC, error) {
	pin, err := s.Store.LifecyclePinnedNIC(ctx, id, box)
	if err != nil {
		return nil, state.VerificationObservation{Reason: "VERIFY_LIFECYCLE_LEDGER_UNVERIFIED", Cause: err}
	}
	if pin == nil {
		return nil, nil
	}
	observed, err := s.Native.ObservePowerNIC(ctx, box.Name, box.UUID, pin.Bridge, pin.ACL, pin.MAC, pin.IPv4, pin.IPv6)
	if err != nil {
		return nil, state.VerificationObservation{Reason: "VERIFY_LIFECYCLE_NATIVE_UNVERIFIED", Cause: err}
	}
	return observed, nil
}
func (s *Service) registerBoxTools(server *mcp.Server) {
	s.registerDeviceTools(server)
	addStrictTool(server, &mcp.Tool{Name: "box_create",
		Description: "Create a Box from a local/official catalog image, owned image_id or sealed artifact_id. Choose at most one; omit all for the default image. Keep secrets out of user_metadata. After startup use box_wait_ready. Never disable Host AppArmor for nesting. For nesting, try default settings first. Do not set lxc.apparmor.profile=unchanged unless the user confirmed that experimental path.",
		Annotations: effectAnnotations(true, true)},
		func(ctx context.Context, req *mcp.CallToolRequest, in createBoxInput) (*mcp.CallToolResult, state.Receipt, error) {
			return s.createEnvironmentBox(ctx, req, in, false)
		})

	addStrictTool(server, &mcp.Tool{Name: "box_list",
		Description: "List Boxes with verified native identity; filter by exact name, name_prefix, status or conjunctive user_metadata_filter, or select up to 16 distinct box_ids. Optional metrics; follow next_cursor even on empty filtered pages.",
		Annotations: readToolAnnotations()},
		s.listObservedBoxes)

	addStrictTool(server, &mcp.Tool{Name: "box_get",
		Description: "Inspect a Box's independently observed native state and bounded ledger attention. nesting and apparmor_profile report this Box configuration, including unset defaults; they are not the guest runtime AppArmor label. include selects independent paged sections: metrics, snapshots, backups, volumes, peers, forwards, operations, readiness; incompatible with legacy view/detail/cursor/limit. Legacy view=metrics/snapshots/backups; detail=true exposes potentially sensitive native InstanceFull. Running does not prove guest readiness. Foreign/missing UUIDs are non-enumerating.",
		Annotations: readToolAnnotations()},
		func(ctx context.Context, req *mcp.CallToolRequest, in getBoxInput) (*mcp.CallToolResult, getBoxResult, error) {
			principal, err := s.requestPrincipal(req)
			if err != nil {
				return nil, getBoxResult{}, err
			}
			if len(in.Include) > 0 {
				return s.readBoxSections(ctx, req, principal, in)
			}
			if in.SectionLimit != 0 || len(in.SectionCursors) != 0 {
				return nil, getBoxResult{}, state.ErrInvalid
			}
			if in.View == "snapshots" || in.View == "backups" {
				return s.readArchiveChildren(ctx, req, principal, in)
			}
			if in.Cursor != "" || in.Limit != 0 || (in.View != "" && (in.View != "metrics" || in.Detail)) {
				return nil, getBoxResult{}, state.ErrInvalid
			}
			if in.Detail || in.View == "metrics" {
				return s.readDetailedBox(ctx, req, principal, in.BoxID, in.View == "metrics")
			}
			box, err := s.readOwnedLedger(ctx, req, in.BoxID)
			if err != nil {
				return nil, getBoxResult{}, err
			}
			status, _, err := s.Native.GetExactBox(ctx, box.Name, box.UUID)
			if err != nil {
				return nil, getBoxResult{}, err
			}
			tracking, err := newTrackingID()
			if err != nil {
				return nil, getBoxResult{}, err
			}
			attention := s.readAttention(ctx, principal, box.UUID)
			current, err := s.readOwnedLedger(ctx, req, in.BoxID)
			if err != nil {
				return nil, getBoxResult{}, err
			}
			if current != box {
				return nil, getBoxResult{}, native.ErrNotOwned
			}
			return privateReadReply(ctx, s, principal.TokenID, getBoxResult{TrackingID: tracking, Box: status, Attention: attention})
		})

	addStrictTool(server, &mcp.Tool{Name: "box_start", Description: "Start a Box with verified private network preconditions. mode=restart explicitly restarts a running Box and interrupts workloads. mode=resume unfreezes a paused Box. Start and restart of a Frozen Box are refused. Use box_wait_ready for guest readiness.", Annotations: mutationAnnotations(true)},
		func(ctx context.Context, req *mcp.CallToolRequest, in startBoxInput) (*mcp.CallToolResult, state.Receipt, error) {
			action := "box_start"
			if in.Mode != nil {
				switch *in.Mode {
				case "start":
				case "restart":
					action = "box_restart"
				case "resume":
					action = "box_resume"
				default:
					return nil, state.Receipt{}, state.ErrInvalid
				}
			}
			return s.operateBoxPower(ctx, req, in.operateBoxInput, action)
		})
	addStrictTool(server, &mcp.Tool{Name: "box_stop", Description: "Stop a running or paused Box, interrupting workloads. Default is graceful: timeout_seconds is 1..600 (default 30), distinct from boot.host_shutdown_timeout. force=true requests an immediate native stop and cannot combine with timeout_seconds. A paused Box is stopped immediately because the guest cannot complete graceful shutdown. mode=pause freezes a running Box; Exec, files and forwards are refused while Frozen. Success is observed Stopped or Frozen; existing forward and peer fences remain.", Annotations: mutationAnnotations(true)},
		func(ctx context.Context, req *mcp.CallToolRequest, in stopBoxInput) (*mcp.CallToolResult, state.Receipt, error) {
			action := "box_stop"
			if in.Mode != nil {
				switch *in.Mode {
				case "stop":
				case "pause":
					if in.TimeoutSeconds != nil || in.Force != nil {
						return nil, state.Receipt{}, state.ErrInvalid
					}
					action = "box_pause"
				default:
					return nil, state.Receipt{}, state.ErrInvalid
				}
			}
			return s.operateBoxPowerStop(ctx, req, in.operateBoxInput, action, in.TimeoutSeconds, in.Force)
		})

	addStrictTool(server, &mcp.Tool{Name: "box_update",
		Description: "Patch typed Box options, rename a stopped Box, or set/remove user_metadata; omission preserves, explicit false changes. Rename keeps the UUID, requires a stopped Box, and cannot combine with other update fields. Root disk grows only. GPU changes require stopped Box and exact PCI selection (empty list removes). Mapping, AppArmor and interception changes require safe stopped-instance capability; no privileged/raw config fallback. Do not set lxc.apparmor.profile=unchanged unless the user confirmed that experimental path.",
		Annotations: mutationAnnotations(true)},
		func(ctx context.Context, req *mcp.CallToolRequest, in updateBoxInput) (*mcp.CallToolResult, state.Receipt, error) {
			return s.updateBox(ctx, req, in, nil)
		})

	addStrictTool(server, &mcp.Tool{Name: "box_delete",
		Description: "Delete an owned Box. With confirmed endpoint forwards or Peer dependencies, the original reserves the Project and cleans them through linked child Operations before stop/delete. With no dependencies the Box must already be STOPPED. A paused Box must be stopped first. Unknown or foreign dependencies refuse; independent Volume data is retained.",
		Annotations: mutationAnnotations(true)},
		s.operateBoxDelete)

	addStrictTool(server, &mcp.Tool{Name: "box_exec",
		Description: "Execute argv asynchronously inside a Box, not on the Host; no implicit shell. Default mode records output after the command ends. mode=attached holds the command sockets so operation_output_get can read growing output and operation_cancel can stop a running command. Upload larger scripts as files. Poll operation_get for guest exit evidence; read stdout/stderr with operation_output_get (format=text for UTF-8). Operation SUCCEEDED is not proof of exit code 0. If guest output shows apparmor_parser exit 243, keep the error. Do not disable Host AppArmor. Warn the user before any inner daemon AppArmor change.",
		Annotations: effectAnnotations(true, true)},
		func(ctx context.Context, req *mcp.CallToolRequest, in execBoxInput) (*mcp.CallToolResult, state.Receipt, error) {
			if _, err := s.requestPrincipal(req); err != nil {
				return nil, state.Receipt{}, err
			}
			mode, err := execMode(in.Mode)
			if err != nil {
				return nil, state.Receipt{}, err
			}
			if f, reason := native.ExecInputIssue(execSpec(in)); f != "" {
				return nil, state.Receipt{}, inputFieldFailure(f, reason)
			}
			canonical, _ := json.Marshal(struct {
				Argv []string          `json:"argv"`
				Cwd  string            `json:"cwd"`
				UID  uint32            `json:"uid"`
				GID  uint32            `json:"gid"`
				Env  map[string]string `json:"env"`
			}{in.Argv, in.Cwd, in.GuestUID, in.GuestGID, in.Environment})
			hash := sha256.Sum256(canonical)
			intent := struct {
				BoxID              string `json:"box_id"`
				GuestCommandDigest string `json:"guest_command_digest"`
				TimeoutMS          int    `json:"timeout_ms"`
				Mode               string `json:"mode,omitempty"`
			}{in.BoxID, hex.EncodeToString(hash[:]), in.TimeoutMS, mode}
			original, already, err := s.replayNative(ctx, req, "box_exec", in.IdempotencyKey,
				in.BoxID, in.WorkRef, in.AgentRef, intent)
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
			if err = s.refusePausedBox(ctx, box); err != nil {
				return nil, state.Receipt{}, err
			}
			spec := execSpec(in)
			r, err := s.admitNative(ctx, req, "box_exec", in.IdempotencyKey, box.UUID, box.Incarnation,
				"box:"+box.Name, in.WorkRef, in.AgentRef, intent)
			if err != nil {
				return nil, state.Receipt{}, err
			}
			if mode == "attached" {
				return s.submitAttachedExec(r, box, spec)
			}
			var nativeID string
			effect := func(ctx context.Context) (string, error) {
				id, e := s.Native.Exec(ctx, box.Name, box.UUID, spec)
				nativeID = id
				return id, preflightNative(e)
			}
			verify := func(ctx context.Context) error {
				final, err := s.Native.ObserveUntilFinal(ctx, nativeID)
				if err != nil {
					class := "EXEC_NATIVE_READ_UNVERIFIED"
					if errors.Is(err, context.DeadlineExceeded) || errors.Is(ctx.Err(), context.DeadlineExceeded) {
						class = "EXEC_NATIVE_OBSERVATION_DEADLINE"
					} else if api.StatusErrorCheck(err, http.StatusNotFound) {
						class = "EXEC_NATIVE_RECEIPT_MISSING"
					}
					return state.VerificationUncertain{Class: class}
				}
				// The original Incus terminal result and its recorded log
				// paths must belong to this exact admitted guest/Operation.
				if final == nil || final.ID != nativeID {
					return state.VerificationUncertain{Class: "EXEC_NATIVE_IDENTITY_UNVERIFIED"}
				}
				// Incus 7.6 creates recorded logs BEFORE it calls Guest
				// Exec. An exact failed log-open with no Guest metadata is
				// a proven terminal pre-start native failure, not UNKNOWN.
				// Unclassified native failures stay UNKNOWN/fail-closed.
				if native.ExecRecordingQuotaPreStartFailure(final, box.Name, nativeID) {
					return state.VerifiedEffectFailure{Class: "NATIVE_EXEC_SPOOL_QUOTA_EXHAUSTED_PRESTART"}
				}
				out, err := native.ExecEvidenceFromFinal(final)
				if err != nil {
					return state.VerificationUncertain{Class: "EXEC_TERMINAL_EVIDENCE_UNVERIFIED"}
				}
				if !native.ExecEvidenceMatchesOriginal(out, box.Name, nativeID) {
					return state.VerificationUncertain{Class: "EXEC_TERMINAL_EVIDENCE_UNVERIFIED"}
				}
				if out.Exit == nil {
					return state.VerificationUncertain{Class: "EXEC_TERMINAL_EVIDENCE_UNVERIFIED"}
				}
				// Capture bounded private output while the original Exec claim still
				// protects the Box from concurrent Delete. A spool failure must
				// not erase an independently verified native terminal result.
				s.captureExecArchive(ctx, r.ID, out.StdoutPath, out.StderrPath)
				// The final native Exec receipt, Guest exit, paths and
				// BoxWeave SUCCEEDED event are ONE SQLite commit. Never
				// leave a separate output-row / final-state crash gap.
				if err := s.Store.FinalizeVerifiedExec(ctx, r.ID, box,
					nativeID, out.StdoutPath, out.StderrPath, *out.Exit); err != nil {
					return state.VerificationUncertain{Class: "EXEC_SQLITE_FINALIZATION_UNVERIFIED"}
				}
				return state.ErrVerifiedExecCommitted
			}
			r, err = s.submitNative(r, effect, verify)
			return &mcp.CallToolResult{}, r, err
		})
}

// Ensure the wire handler imports only ordinary typed SDK/native data and
// does not create an extra transport, host-shell endpoint or task service.
var _ = http.StatusNotFound

func (s *Service) operateBoxPower(ctx context.Context, req *mcp.CallToolRequest, in operateBoxInput, action string) (*mcp.CallToolResult, state.Receipt, error) {
	return s.operateBoxPowerTimeout(ctx, req, in, action, nil)
}
func (s *Service) operateBoxPowerTimeout(ctx context.Context, req *mcp.CallToolRequest, in operateBoxInput, action string, timeout *int) (*mcp.CallToolResult, state.Receipt, error) {
	return s.operateBoxPowerStop(ctx, req, in, action, timeout, nil)
}
func (s *Service) operateBoxPowerStop(ctx context.Context, req *mcp.CallToolRequest, in operateBoxInput, action string, timeout *int, force *bool) (*mcp.CallToolResult, state.Receipt, error) {
	if _, err := s.requestPrincipal(req); err != nil {
		return nil, state.Receipt{}, err
	}
	if force != nil && !*force {
		force = nil
	}
	intent := struct {
		BoxID          string `json:"box_id"`
		TimeoutSeconds *int   `json:"timeout_seconds,omitempty"`
		Force          *bool  `json:"force,omitempty"`
	}{in.BoxID, timeout, force}
	original, already, err := s.replayNative(ctx, req, action, in.IdempotencyKey,
		in.BoxID, in.WorkRef, in.AgentRef, intent)
	if err != nil {
		return nil, state.Receipt{}, err
	}
	if already {
		return &mcp.CallToolResult{}, original, nil
	}
	seconds := 30
	forced := force != nil && *force
	if forced {
		if action != "box_stop" || timeout != nil {
			return nil, state.Receipt{}, state.ErrInvalid
		}
		seconds = 0
	} else if timeout != nil {
		if action != "box_stop" || *timeout < 1 || *timeout > 600 {
			return nil, state.Receipt{}, state.ErrInvalid
		}
		seconds = *timeout
	}
	box, err := s.readOwned(ctx, req, in.BoxID)
	if err != nil {
		return nil, state.Receipt{}, err
	}
	if action == "box_start" || action == "box_restart" {
		if err = s.refusePausedBox(ctx, box); err != nil {
			return nil, state.Receipt{}, err
		}
	}
	r, err := s.admitNative(ctx, req, action, in.IdempotencyKey, box.UUID, box.Incarnation,
		"box:"+box.Name, in.WorkRef, in.AgentRef, intent)
	if err != nil {
		return nil, state.Receipt{}, err
	}
	power := "start"
	want := "Running"
	switch action {
	case "box_stop":
		power, want = "stop", "Stopped"
	case "box_restart":
		power = "restart"
	case "box_pause":
		power, want = "freeze", "Frozen"
	case "box_resume":
		power, want = "unfreeze", "Running"
	}
	var nativeID string
	var retained []native.ForwardSpec
	var prior native.BoxState
	effect := func(ctx context.Context) (string, error) {
		pin, e := s.observeLifecyclePin(ctx, r.ID, box)
		if e != nil {
			return "", state.PreDispatchError{Class: "LIFECYCLE_PIN_UNVERIFIED"}
		}
		if action == "box_start" || action == "box_stop" || action == "box_pause" || action == "box_resume" {
			claims, err := s.Store.PowerForwards(ctx, r.ID, box)
			if err != nil {
				return "", state.PreDispatchError{Class: "POWER_FORWARD_UNVERIFIED"}
			}
			for _, f := range claims {
				retained = append(retained, native.NewEndpointForwardSpec(f.ForwardID, f.NativeDevice, f.Endpoints, false))
			}
		}
		boxStatus, _, e := s.Native.GetExactBox(ctx, box.Name, box.UUID)
		if e != nil {
			return "", preflightNative(e)
		}
		if power != "stop" && len(retained) == 0 && boxStatus.HasProxy {
			return "", preflightNative(native.ErrNativeDependents)
		}
		if power != "restart" && boxStatus.NativeState == want {
			return "", state.ErrNoNativeChange
		}
		if power == "stop" && boxStatus.NativeState == "Frozen" {
			// A Frozen guest cannot complete graceful shutdown. Force is the
			// native stop that actually reaches Stopped.
			forced, seconds = true, 0
		}
		if power != "stop" {
			prior = boxStatus
			if e = s.Native.CheckPowerDeviceGrants(ctx, prior); e != nil {
				return "", preflightNative(e)
			}
			if e = install.NativeLANPreflight(ctx, r.ID); e != nil {
				return "", state.PreDispatchError{Class: "LAN_POWER_PREFLIGHT_UNVERIFIED"}
			}
		}
		id, e := s.Native.SetPowerWithForwards(ctx, box.Name, box.UUID, power, seconds, forced, retained, pin)
		nativeID = id
		return id, preflightNative(e)
	}
	verify := func(ctx context.Context) error {
		if power == "restart" {
			op, err := s.Native.ObserveUntilFinal(ctx, nativeID)
			if err := nativeTerminalObservation(op, err, nativeID); err != nil {
				return err
			}
			if !native.VerifiedRestartOperation(op, nativeID, box.Project, box.Name) {
				return state.VerificationObservation{Reason: "VERIFY_RESTART_PROOF_UNVERIFIED", Cause: native.ErrUnverified}
			}
		} else if nativeID != "" {
			if power == "start" {
				err := nativeStartDone(ctx, s.Native, nativeID, func(op *api.Operation) bool {
					if len(retained) != 0 || len(prior.DeviceInventory) == 0 {
						return false
					}
					current, _, e := s.Native.GetExactBox(ctx, box.Name, box.UUID)
					return e == nil && native.MissingRequiredHotplug(op, nativeID, prior, current) &&
						s.verifyLifecyclePin(ctx, r.ID, box) == nil
				})
				if err != nil {
					return err
				}
			} else if err := nativeDone(ctx, s.Native, nativeID); err != nil {
				return err
			}
		}
		current, _, err := s.Native.GetExactBox(ctx, box.Name, box.UUID)
		if err != nil {
			return state.VerificationObservation{Reason: "VERIFY_RESOURCE_POSTREAD_UNVERIFIED", Cause: err}
		}
		if current.NativeState != want {
			return state.VerificationObservation{Reason: "VERIFY_REQUESTED_POSTSTATE_MISMATCH", Cause: native.ErrUnverified}
		}
		if power != "stop" && len(retained) == 0 && current.HasProxy {
			return state.VerificationObservation{Reason: "VERIFY_POWER_FORWARD_DEVICE", Cause: native.ErrNativeDependents}
		}
		if len(retained) != 0 {
			if _, e := s.Store.PowerForwards(ctx, r.ID, box); e != nil {
				return state.VerificationObservation{Reason: "VERIFY_POWER_FORWARD_LEDGER", Cause: e}
			}
			if e := s.Native.VerifyPowerForwards(ctx, box.Name, box.UUID, retained); e != nil {
				return state.VerificationObservation{Reason: "VERIFY_POWER_FORWARD_DEVICE", Cause: e}
			}
		}
		return s.verifyLifecyclePin(ctx, r.ID, box)
	}
	r, err = s.submitNative(r, effect, verify)
	return &mcp.CallToolResult{}, r, err
}
func (s *Service) operateBoxDelete(ctx context.Context, req *mcp.CallToolRequest, in operateBoxInput) (*mcp.CallToolResult, state.Receipt, error) {
	if _, err := s.requestPrincipal(req); err != nil {
		return nil, state.Receipt{}, err
	}
	intent := struct {
		BoxID string `json:"box_id"`
	}{in.BoxID}
	original, already, err := s.replayNative(ctx, req, "box_delete", in.IdempotencyKey,
		in.BoxID, in.WorkRef, in.AgentRef, intent)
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
	if err = s.refusePausedBox(ctx, box); err != nil {
		return nil, state.Receipt{}, err
	}
	r, err := s.admitNative(ctx, req, "box_delete", in.IdempotencyKey, box.UUID, box.Incarnation,
		"box:"+box.Name, in.WorkRef, in.AgentRef, struct {
			BoxID string `json:"box_id"`
		}{in.BoxID})
	if err != nil {
		return nil, state.Receipt{}, err
	}
	var nativeID string
	effect := func(ctx context.Context) (string, error) {
		id, e := s.executeDependentDelete(ctx, r.ID, box)
		nativeID = id
		return id, e
	}
	verify := func(ctx context.Context) error {
		if err := nativeDone(ctx, s.Native, nativeID); err != nil {
			return errors.Join(state.VerificationUncertain{Class: "SCOPED_DELETE_NATIVE_TERMINAL_UNVERIFIED"}, err)
		}
		if err := s.Native.ConfirmDeleteAbsence(ctx, box.Name); err != nil {
			return state.VerificationUncertain{Class: "SCOPED_DELETE_NATIVE_ABSENCE_UNVERIFIED"}
		}
		return s.finalizeScopedDelete(ctx, r.ID, box, nativeID)
	}
	r, err = s.submitNative(r, effect, verify)
	return &mcp.CallToolResult{}, r, err
}

// finalizeScopedDelete verifies the original Root ACL receipt before tombstoning.
func (s *Service) finalizeScopedDelete(ctx context.Context, originalID string, box state.OwnedBox, nativeID string) error {
	receipt, e := install.NativeScopedLifecycleCall(ctx, originalID, "DELETE")
	if e != nil || receipt.Project != box.Project || receipt.Name != box.Name || receipt.UUID != box.UUID || receipt.NativeID != nativeID {
		return state.VerificationUncertain{Class: "SCOPED_DELETE_ROOT_ACL_UNVERIFIED"}
	}
	if e = s.Store.FinalizeVerifiedScopedDelete(ctx, originalID, box); e != nil {
		return state.VerificationUncertain{Class: "SCOPED_DELETE_TOMBSTONE_UNVERIFIED"}
	}
	return state.ErrVerifiedDeleteCommitted
}

func (s *Service) createEnvironmentBox(ctx context.Context, req *mcp.CallToolRequest, in createBoxInput, clone bool) (*mcp.CallToolResult, state.Receipt, error) {
	if in.ArtifactID != "" {
		if in.importArtifactID != "" && in.importArtifactID != in.ArtifactID {
			return nil, state.Receipt{}, state.ErrInvalid
		}
		in.importArtifactID = in.ArtifactID
	}
	if !validBoxName.MatchString(in.Name) || !native.ValidImageChoice(in.Image) ||
		(in.Image != "" && in.ImageID != "") || (clone && (in.Image != "" || in.ImageID != "" || in.cloneSourceID == "")) || (in.importArtifactID != "" && (clone || in.Image != "" || in.ImageID != "" || in.cloneSourceID != "")) {
		return nil, state.Receipt{}, state.ErrInvalid
	}
	if in.CPU == 0 {
		in.CPU = resourcepolicy.DefaultCPU
	}
	if in.MemoryMiB == 0 {
		in.MemoryMiB = resourcepolicy.DefaultMemoryMiB
	}
	if in.DiskGiB == 0 {
		in.DiskGiB = resourcepolicy.DefaultRootGiB
	}
	if field, reason := resourcepolicy.BoxInputIssue(&in.CPU, &in.MemoryMiB, &in.DiskGiB); field != "" {
		return nil, state.Receipt{}, inputFieldFailure(field, reason)
	}
	start, internet := true, !clone && in.importArtifactID == ""
	if in.Start != nil {
		start = *in.Start
	}
	if in.Internet != nil {
		internet = *in.Internet
	}
	return s.admitScopedCreate(ctx, req, in, start, internet)
}

func (s *Service) updateBox(ctx context.Context, req *mcp.CallToolRequest, in updateBoxInput, device *native.DeviceChange) (*mcp.CallToolResult, state.Receipt, error) {
	if _, err := s.requestPrincipal(req); err != nil {
		return nil, state.Receipt{}, err
	}
	if in.Name != nil {
		return s.operateBoxRename(ctx, req, in)
	}
	if device == nil && in.UserMetadata == nil && in.GPUDevices == nil && in.Description == nil && in.Internet == nil && in.CPU == nil && in.MemoryMiB == nil &&
		in.DiskGiB == nil && in.Nesting == nil && in.InstanceOptions.IsZero() {
		return nil, state.Receipt{}, native.ErrNativeUnsupported
	}
	if !in.UserMetadata.Valid() {
		return nil, state.Receipt{}, state.ErrInvalid
	}
	if in.UserMetadata != nil {
		slices.Sort(in.UserMetadata.Remove)
	}
	changes := native.InstanceChanges{Device: device, UserMetadata: in.UserMetadata, GPUDevices: in.GPUDevices, Description: in.Description, CPU: in.CPU, MemoryMiB: in.MemoryMiB, DiskGiB: in.DiskGiB,
		Nesting: in.Nesting, Internet: in.Internet, Options: in.InstanceOptions}
	intent := struct {
		BoxID   string                 `json:"box_id"`
		Changes native.InstanceChanges `json:"changes"`
	}{in.BoxID, changes}
	original, already, err := s.replayNative(ctx, req, "box_update", in.IdempotencyKey,
		in.BoxID, in.WorkRef, in.AgentRef, intent)
	if err != nil {
		return nil, state.Receipt{}, err
	}
	if already {
		return &mcp.CallToolResult{}, original, nil
	}
	if device != nil {
		if field := device.InvalidField(); field != "" {
			return nil, state.Receipt{}, inputFieldFailure(field, "Invalid device field for this action. Use the complete before image for changes and removal.")
		}
	}
	// Reject impossible native dimensions before admitting a durable
	// operation. Replay precedes this check so historical originals
	// (including failed ones) retain their exact idempotency receipt.
	if field, reason := resourcepolicy.BoxInputIssue(in.CPU, in.MemoryMiB, in.DiskGiB); field != "" {
		return nil, state.Receipt{}, inputFieldFailure(field, reason)
	}
	if !in.UserMetadata.Valid() || in.InstanceOptions.ValidateTuning() != nil || native.ValidateGPUSelection(in.GPUDevices) != nil || in.Description != nil && len(*in.Description) > 512 {
		return nil, state.Receipt{}, state.ErrInvalid
	}
	box, err := s.readOwned(ctx, req, in.BoxID)
	if err != nil {
		return nil, state.Receipt{}, err
	}
	if err = s.refusePausedBox(ctx, box); err != nil {
		return nil, state.Receipt{}, err
	}
	if device != nil {
		current, _, e := s.Native.GetExactBox(ctx, box.Name, box.UUID)
		if e != nil {
			return nil, state.Receipt{}, e
		}
		if e = device.CheckAdmission(current); e != nil {
			if errors.Is(e, native.ErrInvalidDevice) {
				return nil, state.Receipt{}, inputFieldFailure("config", "Device source, guest path or NIC name conflicts with another device.")
			}
			return nil, state.Receipt{}, e
		}
	}
	r, err := s.admitNative(ctx, req, "box_update", in.IdempotencyKey, box.UUID, box.Incarnation,
		"box:"+box.Name, in.WorkRef, in.AgentRef, struct {
			BoxID   string                 `json:"box_id"`
			Changes native.InstanceChanges `json:"changes"`
		}{in.BoxID, changes})
	if err != nil {
		return nil, state.Receipt{}, err
	}
	var nativeID string
	effect := func(ctx context.Context) (string, error) {
		if e := s.verifyLifecyclePin(ctx, r.ID, box); e != nil {
			return "", state.PreDispatchError{Class: "LIFECYCLE_PIN_UNVERIFIED"}
		}
		if in.Internet != nil && *in.Internet {
			if e := install.NativeLANPreflight(ctx, r.ID); e != nil {
				return "", state.PreDispatchError{Class: "LAN_EGRESS_PREFLIGHT_UNVERIFIED"}
			}
		}
		id, e := s.Native.UpdateBox(ctx, box.Name, box.UUID, changes)
		nativeID = id
		return id, preflightNative(e)
	}
	verify := func(ctx context.Context) error {
		if err := nativeDone(ctx, s.Native, nativeID); err != nil {
			return err
		}
		actual, _, err := s.Native.GetExactBox(ctx, box.Name, box.UUID)
		if err != nil {
			return state.VerificationObservation{Reason: "VERIFY_RESOURCE_POSTREAD_UNVERIFIED", Cause: err}
		}
		if !native.InstanceChangesMatch(changes, actual) {
			return state.VerificationObservation{Reason: "VERIFY_REQUESTED_POSTSTATE_MISMATCH", Cause: native.ErrUnverified}
		}
		if err := s.verifyLifecyclePin(ctx, r.ID, box); err != nil {
			return err
		}
		if changes.Internet != nil && !*changes.Internet {
			if err := install.NativeLANDisableFlows(ctx, r.ID); err != nil {
				return state.VerificationObservation{Reason: "VERIFY_LAN_FLOWS_UNVERIFIED", Cause: err}
			}
		}
		return nil
	}
	r, err = s.submitNative(r, effect, verify)
	return &mcp.CallToolResult{}, r, err
}
