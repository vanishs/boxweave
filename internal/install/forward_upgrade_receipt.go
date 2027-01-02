package install

import (
	"bytes"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"slices"

	"github.com/vanishs/boxweave/internal/hostlayout"
)

// Receipt v2 distinguishes boot epochs from durable native structure. The
// pre-release v1 format is deliberately not converted or silently accepted.
const forwardReceiptSchema = 2
const forwardMigrationReceiptSchema = 3

type ForwardUpgradeReceipt struct {
	LayoutMove *forwardLayoutSequence `json:"layout_move,omitempty"`
	// Derived by status only, never part of the persisted original receipt.
	CandidateState string                `json:"staged_candidate,omitempty"`
	RecoveryHint   string                `json:"recovery_hint,omitempty"`
	Schema         int                   `json:"schema"`
	Phase          string                `json:"phase"`
	Review         ForwardUpgradeReview  `json:"review"`
	SourceManifest Manifest              `json:"source_manifest"`
	NativeBefore   *ForwardNativeWitness `json:"native_before,omitempty"`
	NativeAfter    *ForwardNativeWitness `json:"native_after,omitempty"`
	LedgerSHA256   string                `json:"ledger_sha256,omitempty"`
	FilesSHA256    string                `json:"files_sha256,omitempty"`
}

func forwardTargetManifest(r ForwardUpgradeReceipt) Manifest {
	// The only active production layout is V2. A future explicitly
	// registered layout pair supplies its exact compiled target path.
	return forwardTargetManifestAt(r, hostlayout.V2StateDir)
}

func forwardTargetManifestAt(r ForwardUpgradeReceipt, targetStateDir string) Manifest {
	m := r.SourceManifest
	m.StateDir = targetStateDir
	m.Version = r.Review.Target.Build.Version
	m.BuildCommit = r.Review.Target.Build.Commit
	m.BinarySHA256 = r.Review.Target.SHA256
	m.UnitSHA256 = targetDeliveryUnitSHA(r.Review)
	if r.Review.LayoutUpgrade != nil {
		m.UnitSHA256 = r.Review.LayoutUpgrade.TargetUnitSHA256
	}
	m.RestartRequired = false
	m.ForwardBaseline = r.Review.Target.Build.ForwardBaseline
	m.StateSchema = r.Review.Target.Build.StateSchema
	return m
}

func forwardManifestBytes(m Manifest) ([]byte, error) {
	b, err := json.MarshalIndent(m, "", "  ")
	return append(b, '\n'), err
}

func validateForwardReceipt(r ForwardUpgradeReceipt) error {
	if r.Review.LayoutUpgrade != nil || r.LayoutMove != nil || r.Schema == forwardLayoutReceiptSchema {
		return validateForwardLayoutReceipt(r)
	}
	transition, err := forwardUpgradeTransition(r.Review.Source, r.Review.Target)
	route, routeErr := forwardSchemaRouteFor(r.Review.Source, r.Review.Target)
	if r.CandidateState != "" || r.RecoveryHint != "" || err != nil || routeErr != nil || !slices.Equal(route, r.Review.SchemaRoute) || (transition != "FORWARD" && transition != "DOWNGRADE") || r.Schema != forwardReceiptSchemaFor(route, r.Review.ProjectEvolution != nil) || r.Review.Schema != forwardReviewSchemaFor(route, r.Review.ProjectEvolution != nil) ||
		r.Review.Baseline != r.Review.Source.Build.ForwardBaseline || r.Review.Transition != transition ||
		r.Review.ReviewSHA256 != forwardReviewDigest(r.Review) ||
		!validRetirementReviewSHA(r.Review.HostSHA256) || !validRetirementReviewSHA(r.Review.ManifestSHA) ||
		!validRetirementReviewSHA(r.Review.UnitSHA256) ||
		(r.Review.UnitOverlaySHA256 != "" && !validRetirementReviewSHA(r.Review.UnitOverlaySHA256)) || !forwardManifestSchemaMatches(r.SourceManifest, r.Review.Source.Build) ||
		r.SourceManifest.Schema != manifestSchema || r.SourceManifest.ScopedPeerMode != nativePeerFreshMode ||
		r.SourceManifest.Project != r.Review.Project || r.SourceManifest.Version != r.Review.Source.Build.Version ||
		r.SourceManifest.BuildCommit != r.Review.Source.Build.Commit || r.SourceManifest.BinarySHA256 != r.Review.Source.SHA256 ||
		r.SourceManifest.UnitSHA256 != r.Review.UnitSHA256 || r.SourceManifest.RestartRequired ||
		r.SourceManifest.ServiceUser != "boxweave" || r.SourceManifest.StateDir != hostlayout.V2StateDir ||
		r.SourceManifest.BinaryPath != "/usr/local/bin/boxweave" || r.SourceManifest.Socket != "/var/lib/incus/unix.socket.user" ||
		!forwardReceiptPhaseValid(r.Phase, len(route) != 0 || r.Review.ProjectEvolution != nil) {
		return errors.New("UPGRADE_RECEIPT_IDENTITY_UNVERIFIED")
	}
	if transition == "DOWNGRADE" && (r.Review.ProjectEvolution != nil || r.Review.DeliveryUnitSHA256 != "") {
		return errors.New("DOWNGRADE_INCOMPATIBLE_RECEIPT")
	}
	if r.Review.ProjectEvolution != nil && !r.Review.ProjectEvolution.valid() {
		return errors.New("UPGRADE_RECEIPT_PROJECT_EVOLUTION_INVALID")
	}
	if !forwardLocalReviewValid(r.Review) {
		return errors.New("UPGRADE_RECEIPT_LOCAL_ORIGINALS_INVALID")
	}
	if (len(route) != 0 || r.Review.ProjectEvolution != nil) && (r.Review.RetainedCreateID != "" || r.Review.RetainedCreateSHA != "" || r.Review.RetainedUpdateID != "" || r.Review.RetainedUpdateSHA != "" || (r.Review.Pending != 0 && len(r.Review.RetainedLocal) == 0) || len(r.Review.PersistentBlockers) != 0) {
		return errors.New("UPGRADE_SCHEMA_MIGRATION_UNSETTLED_WORK")
	}
	if !deliveryUnitTransitionValid(Plan{User: r.SourceManifest.ServiceUser, StateDir: r.SourceManifest.StateDir, BinaryPath: r.SourceManifest.BinaryPath, Socket: r.SourceManifest.Socket, Project: r.SourceManifest.Project}, r.Review) {
		return errors.New("UPGRADE_DELIVERY_UNIT_TRANSITION_INVALID")
	}
	if (r.Review.RetainedCreateID == "") != (r.Review.RetainedCreateSHA == "") ||
		r.Review.RetainedCreateID != "" && (!scopedLifecycleID.MatchString(r.Review.RetainedCreateID) ||
			!validRetirementReviewSHA(r.Review.RetainedCreateSHA) || r.Review.Pending != 1) {
		return errors.New("UPGRADE_RECEIPT_RETAINED_CREATE_INVALID")
	}
	if (r.Review.RetainedUpdateID == "") != (r.Review.RetainedUpdateSHA == "") ||
		r.Review.RetainedUpdateID != "" && (!scopedLifecycleID.MatchString(r.Review.RetainedUpdateID) ||
			!validRetirementReviewSHA(r.Review.RetainedUpdateSHA) || r.Review.Pending != 1 || r.Review.RetainedCreateID != "") {
		return errors.New("UPGRADE_RECEIPT_RETAINED_UPDATE_INVALID")
	}
	if r.Review.DeviceProjectSHA != "" || r.Review.DeviceStructureSHA != "" {
		if transition != "FORWARD" || len(route) != 0 || r.Review.ProjectEvolution != nil || r.Review.LANMigration != nil ||
			r.Review.LayoutUpgrade != nil || !validRetirementReviewSHA(r.Review.DeviceProjectSHA) ||
			!validRetirementReviewSHA(r.Review.DeviceStructureSHA) ||
			(r.NativeBefore != nil && r.NativeBefore.StructureSHA256 != r.Review.DeviceStructureSHA) {
			return errors.New("UPGRADE_DEVICE_RECEIPT_INVALID")
		}
	}
	if r.NativeBefore != nil && !r.NativeBefore.valid() {
		return errors.New("UPGRADE_RECEIPT_NATIVE_WITNESS_INVALID")
	}
	if r.Phase != "DRAINING" && (r.NativeBefore == nil ||
		!validRetirementReviewSHA(r.LedgerSHA256) || !validRetirementReviewSHA(r.FilesSHA256)) {
		return errors.New("UPGRADE_RECEIPT_SEALED_WITNESS_MISSING")
	}
	if r.Phase == "COMPLETE" {
		if r.NativeAfter == nil || r.NativeBefore == nil || !forwardNativeMatches(*r.NativeBefore, *r.NativeAfter) {
			return errors.New("UPGRADE_RECEIPT_POSTFLIGHT_WITNESS_MISSING_OR_CHANGED")
		}
	} else if r.NativeAfter != nil {
		return errors.New("UPGRADE_RECEIPT_PREMATURE_POSTFLIGHT_WITNESS")
	}
	return nil
}

func readForwardReceipt() (ForwardUpgradeReceipt, error) {
	if forwardLayoutOriginalPresent() {
		return ForwardUpgradeReceipt{}, errors.New("UPGRADE_UNSUPPORTED_BASELINE: preserve original")
	}
	r, err := readForwardReceiptPath(forwardFencePath)
	if err == nil && r.Schema == forwardLayoutReceiptSchema {
		return ForwardUpgradeReceipt{}, errors.New("UPGRADE_LAYOUT_RECEIPT_PATH_UNVERIFIED")
	}
	return r, err
}

// The full receipt reader belongs to the exact coordinator. The target
// startup path reads only the stable admission envelope.
func forwardAdmissionForReceipt(r ForwardUpgradeReceipt, body []byte) (forwardAdmissionV1, error) {
	manifest, err := forwardManifestBytes(forwardTargetManifest(r))
	if err != nil {
		return forwardAdmissionV1{}, err
	}
	h := forwardAdmissionV1{
		Version: forwardAdmissionVersion, Lineage: r.Review.Baseline, Phase: r.Phase,
		HostSHA256: r.Review.HostSHA256, Project: r.Review.Project, ReviewSHA256: r.Review.ReviewSHA256,
		SourceSHA256: r.Review.Source.SHA256, TargetSHA256: r.Review.Target.SHA256,
		CoordinatorSHA256:    forwardCoordinatorDigest(r.Review.Source, r.Review.Target),
		TargetManifestSHA256: diagnosticHash(manifest), TargetSchema: r.Review.Target.Build.StateSchema,
		TargetLayout: r.Review.Target.Build.FilesystemLayout, BodySHA256: diagnosticHash(body),
	}
	if !h.valid() {
		return forwardAdmissionV1{}, errForwardAdmission
	}
	return h, nil
}

func encodeForwardReceiptWire(r ForwardUpgradeReceipt) ([]byte, error) {
	if r.Schema == forwardLayoutReceiptSchema || r.Review.LayoutUpgrade != nil || r.LayoutMove != nil {
		return nil, errors.New("UPGRADE_LAYOUT_RECEIPT_PATH_UNVERIFIED")
	}
	if err := validateForwardReceipt(r); err != nil {
		return nil, err
	}
	body, err := json.Marshal(r)
	if err != nil {
		return nil, err
	}
	h, err := forwardAdmissionForReceipt(r, body)
	if err != nil {
		return nil, err
	}
	return encodeForwardAdmission(h, body)
}

func decodeForwardReceiptBody(e forwardAdmissionEnvelope) (ForwardUpgradeReceipt, error) {
	var r ForwardUpgradeReceipt
	if json.Unmarshal(e.Body, &r) != nil {
		return r, errors.New("UPGRADE_UNTRUSTED_RECEIPT")
	}
	canonical, err := json.Marshal(r)
	if err != nil || !bytes.Equal(canonical, e.Body) {
		return r, errors.New("UPGRADE_UNTRUSTED_RECEIPT")
	}
	if r.Schema == forwardLayoutReceiptSchema || r.Review.LayoutUpgrade != nil || r.LayoutMove != nil {
		return r, errors.New("UPGRADE_LAYOUT_RECEIPT_PATH_UNVERIFIED")
	}
	if len(r.Review.SchemaRoute) != 0 && !forwardSchemaCoordinatorIntegrated {
		return r, errors.New("UPGRADE_SCHEMA_COORDINATOR_NOT_INTEGRATED")
	}
	if err := validateForwardReceipt(r); err != nil {
		return r, err
	}
	h, err := forwardAdmissionForReceipt(r, e.Body)
	if err != nil || h != e.Admission {
		return r, errForwardAdmission
	}
	return r, nil
}

func readForwardAdmissionPath(path string) (forwardAdmissionEnvelope, error) {
	if path != forwardFencePath && path != forwardDowngradeHandoffPath {
		return forwardAdmissionEnvelope{}, errForwardAdmission
	}
	if err := hostlayout.RequireV2Root(); err != nil {
		return forwardAdmissionEnvelope{}, err
	}
	return readForwardAdmissionFile(path)
}

// Caller selected the fixed trusted path; this private seam also permits
// source-only fixtures to exercise the actual owned-file decoder.
func readForwardAdmissionFile(path string) (forwardAdmissionEnvelope, error) {
	raw, st, err := diagnosticReadFile(path, 0, false, forwardAdmissionWireLimit)
	if err != nil {
		return forwardAdmissionEnvelope{}, err
	}
	if st.Mode().Perm() != 0644 {
		return forwardAdmissionEnvelope{}, errForwardAdmission
	}
	return decodeForwardAdmission(raw)
}

func readForwardReceiptPath(path string) (ForwardUpgradeReceipt, error) {
	e, err := readForwardAdmissionPath(path)
	if err != nil {
		return ForwardUpgradeReceipt{}, err
	}
	return decodeForwardReceiptBody(e)
}

// A single root-owned, service-readable atomic publication binds the
// admission projection and original body. No credentials are included.
func writeForwardReceipt(r ForwardUpgradeReceipt) error {
	raw, err := encodeForwardReceiptWire(r)
	if err != nil {
		return err
	}
	return forwardAtomicWrite(forwardFencePath, raw, 0644, 0, 0)
}

func forwardSyncParent(path string) error {
	dir, err := os.Open(filepath.Dir(path))
	if err != nil {
		return err
	}
	defer dir.Close()
	return dir.Sync()
}

func forwardAtomicWrite(path string, data []byte, mode os.FileMode, uid, gid int) error {
	f, err := os.CreateTemp(filepath.Dir(path), ".boxweave-forward-")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	defer f.Close()
	if err = f.Chown(uid, gid); err != nil {
		return err
	}
	if err = f.Chmod(mode); err != nil {
		return err
	}
	if _, err = f.Write(data); err != nil {
		return err
	}
	if err = f.Sync(); err != nil {
		return err
	}
	if err = f.Close(); err != nil {
		return err
	}
	if err = os.Rename(f.Name(), path); err != nil {
		return err
	}
	return forwardSyncParent(path)
}
