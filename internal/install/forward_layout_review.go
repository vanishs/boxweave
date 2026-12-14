package install

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"os/user"
	"path/filepath"
	"strings"

	"github.com/vanishs/boxweave/internal/hostlayout"
)

// The old reader understands its own layout and native policy. Reuse its
// non-mutating review, but never delegate the actual layout-changing apply.
// The new approval binds the old review digest and the canonical v2 unit.
type ForwardLayoutReview struct {
	LegacyReviewSHA256 string                      `json:"legacy_review_sha256"`
	TargetUnitSHA256   string                      `json:"target_unit_sha256"`
	SharesDefault      *ForwardLayoutSharesDefault `json:"shares_default,omitempty"`
}

const forwardLayoutReviewSchema = 3
const forwardLayoutReceiptSchema = 4

func forwardLegacyPlan(p Plan) Plan {
	p.StateDir = hostlayout.V1StateDir
	return p
}

func forwardLegacyUnit(p Plan) string {
	return strings.ReplaceAll(unit(forwardLegacyPlan(p)), hostlayout.V2DeliveryDir, hostlayout.V1DeliveryDir)
}

func forwardLayoutPlan(project string) Plan {
	return Plan{User: "boxweave", StateDir: hostlayout.V2StateDir, BinaryPath: "/usr/local/bin/boxweave",
		UnitPath: "/etc/systemd/system/boxweave.service", Socket: "/var/lib/incus/unix.socket.user", Project: project}
}

// This is an exact fixed route, not inference from missing build-info
// fields. It preserves the existing same-layout review contract.
func validForwardLayoutReview(r ForwardUpgradeReview) bool {
	if r.LayoutUpgrade == nil || r.Schema != forwardLayoutReviewSchema ||
		forwardLayoutIdentity(r.Source) != hostlayout.LayoutV1 ||
		forwardLayoutIdentity(r.Target) != hostlayout.LayoutV2 ||
		r.Target.Build.StateSchema != ForwardStateSchema || r.Target.Build.ForwardBaseline != ForwardBaseline ||
		!r.Target.Build.ArtifactHostDelivery || r.Target.Build.UnknownLabEnabled ||
		r.Transition != "FORWARD" || r.ProjectEvolution != nil || len(r.SchemaRoute) != 0 ||
		r.DeliveryUnitSHA256 != "" || r.Pending != 0 || len(r.PersistentBlockers) != 0 ||
		r.RetainedCreateID != "" || r.RetainedCreateSHA != "" || r.RetainedUpdateID != "" ||
		r.RetainedUpdateSHA != "" || len(r.RetainedLocal) != 0 || !r.Ready || len(r.Blockers) != 0 {
		return false
	}
	if r.LayoutUpgrade.SharesDefault != nil && !r.LayoutUpgrade.SharesDefault.valid() {
		return false
	}
	p := forwardLayoutPlan(r.Project)
	if r.UnitSHA256 != diagnosticHash([]byte(forwardLegacyUnit(p))) ||
		r.LayoutUpgrade.TargetUnitSHA256 != deliveryUnitSHA(p) {
		return false
	}
	old := r
	old.Schema, old.LayoutUpgrade = 1, nil
	// The exact published reader's BuildIdentity does not include layout.
	old.Target.Build.FilesystemLayout = 0
	return validRetirementReviewSHA(r.LayoutUpgrade.LegacyReviewSHA256) &&
		forwardReviewDigest(old) == r.LayoutUpgrade.LegacyReviewSHA256
}

// The old executable is trusted only after root-owned file and published
// digest/build verification. Its plan is read-only and remains subject to
// exact identity, source digest, host/Project, unit and pending-work checks.
func reviewForwardLayoutUpgrade(ctx context.Context, p Plan) (ForwardUpgradeReview, error) {
	var zero ForwardUpgradeReview
	if os.Geteuid() != 0 || !fixedMaintenancePlan(p, hostlayout.V2Ledger) || p.AllowSchemaDowngrade {
		return zero, errors.New("UPGRADE_ROOT_FIXED_SCOPE_REQUIRED")
	}
	uid, gid, err := ServiceIdentity(p)
	if err != nil || p.Project != fmt.Sprintf("user-%d", uid) {
		return zero, errors.New("UPGRADE_SERVICE_IDENTITY_UNVERIFIED")
	}
	if err = CheckForwardFence(); err != nil {
		return zero, err
	}
	account, err := user.Lookup(p.User)
	if err != nil || account.HomeDir != hostlayout.V1HomeDir {
		return zero, errors.New("UPGRADE_LAYOUT_LEGACY_HOME_UNVERIFIED")
	}
	raw, _, err := diagnosticReadFile(p.BinaryPath, 0, false, 128<<20)
	if err != nil {
		return zero, err
	}
	oldBuild, err := verifiedSourceBuild(p, p.BinaryPath)
	if err != nil {
		return zero, err
	}
	source := ForwardUpgradeIdentity{Build: oldBuild, SHA256: diagnosticHash(raw)}
	if forwardLayoutIdentity(source) != hostlayout.LayoutV1 {
		return zero, errors.New("UPGRADE_FILESYSTEM_LAYOUT_ROUTE_REQUIRED: unsupported legacy source")
	}
	target, err := forwardCandidate(p)
	if err != nil {
		return zero, err
	}
	if forwardLayoutIdentity(target) != hostlayout.LayoutV2 {
		return zero, errors.New("UPGRADE_FILESYSTEM_LAYOUT_TARGET_UNSUPPORTED")
	}
	self, err := sha("/proc/self/exe")
	if err != nil || self != target.SHA256 {
		return zero, errors.New("UPGRADE_LAYOUT_EXACT_TARGET_COORDINATOR_REQUIRED")
	}
	if direction, e := forwardUpgradeTransition(source, target); e != nil || direction != "FORWARD" {
		return zero, errors.New("UPGRADE_FILESYSTEM_LAYOUT_ROUTE_REQUIRED")
	}
	// Check fixed endpoints without mutating the old source. Capture is
	// repeated cold before the move intent is persisted.
	if _, err = captureForwardLayoutSequence(installedForwardLayoutSequencePaths(), uint32(uid), uint32(gid), 0); err != nil {
		return zero, err
	}
	if err = forwardLayoutLegacyFencesClear(); err != nil {
		return zero, err
	}
	cmd := exec.CommandContext(ctx, p.BinaryPath, "upgrade-plan", "-project", p.Project, "-source-binary", p.SourceBinary, "-expect-sha256", p.ExpectedDigest)
	cmd.Env = []string{"PATH=/usr/sbin:/usr/bin:/sbin:/bin", "LANG=C", "HOME=/root"}
	out, err := cmd.Output()
	if err != nil || len(out) > 65536 {
		return zero, errors.New("UPGRADE_LAYOUT_LEGACY_REVIEW_REFUSED")
	}
	var old ForwardUpgradeReview
	if json.Unmarshal(out, &old) != nil {
		return zero, errors.New("UPGRADE_LAYOUT_LEGACY_REVIEW_UNVERIFIED")
	}
	projected := target
	projected.Build.FilesystemLayout = 0
	host, err := migrationHostDigest()
	if err != nil || old.Source != source || old.Target != projected || old.Project != p.Project || old.HostSHA256 != host ||
		old.Schema != 1 || old.LayoutUpgrade != nil || old.ReviewSHA256 != forwardReviewDigest(old) {
		return zero, errors.New("UPGRADE_LAYOUT_LEGACY_REVIEW_UNVERIFIED")
	}
	sharesDefault, err := reviewForwardLayoutSharesDefault(ctx, p)
	if err != nil {
		return zero, err
	}
	old.LayoutUpgrade = &ForwardLayoutReview{LegacyReviewSHA256: old.ReviewSHA256, TargetUnitSHA256: deliveryUnitSHA(p), SharesDefault: sharesDefault}
	old.Target = target
	old.Schema = forwardLayoutReviewSchema
	if !validForwardLayoutReview(old) {
		return zero, errors.New("UPGRADE_LAYOUT_LEGACY_REVIEW_UNSUPPORTED")
	}
	manifest, _, err := diagnosticReadFile(filepath.Join(hostlayout.V1StateDir, "install-manifest.json"), uint32(uid), true, 65536)
	if err != nil || diagnosticHash(manifest) != old.ManifestSHA {
		return zero, errors.New("UPGRADE_SOURCE_MANIFEST_CHANGED")
	}
	old.ReviewSHA256 = forwardReviewDigest(old)
	return old, nil
}

// An unfinished old maintenance operation is not an optional historical
// file. The old reader also checks its own policy, but these fixed
// transition/retirement originals must be absent before layout admission.
func forwardLayoutLegacyFencesClear() error {
	for _, path := range []string{hostlayout.V1ForwardCandidate, hostlayout.V2ForwardCandidate,
		hostlayout.V1DowngradeSource, hostlayout.V2DowngradeSource,
		hostlayout.V1ScopedDrain, hostlayout.V1ScopedRetirement, hostlayout.V1OfflineRetirement,
		hostlayout.V1PurgeFence} {
		if _, err := os.Lstat(path); !errors.Is(err, os.ErrNotExist) {
			return errors.New("UPGRADE_LAYOUT_LEGACY_ORIGINAL_PRESENT:" + path)
		}
	}
	return nil
}
