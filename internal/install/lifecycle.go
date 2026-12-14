package install

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"time"

	"github.com/vanishs/boxweave/internal/hostlayout"
)

// The production paths are fixed by safe(Plan). All actions are explicit,
// host-local and root-only. No Incus or unrelated service restart is attempted.
const serviceName = "boxweave.service"

func localApproval(p Plan, approved bool) error {
	if !approved || os.Geteuid() != 0 {
		return errors.New("explicit host-local root authorization required")
	}
	return safe(p)
}
func runLocal(name string, args ...string) error {
	c := exec.Command(name, args...)
	if err := c.Run(); err != nil {
		return fmt.Errorf("%s failed: %w", filepath.Base(name), err)
	}
	return nil
}

// A service can be installed before any root disk, private NIC or Guest
// image exists. Never call the full Box-create doctor from installation.
func doctorAsService(p Plan, binary string) error {
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, "runuser", "-u", p.User, "--", "env",
		"-u", "INCUS_CONF", "-u", "INCUS_CONFIG_DIR", "-u", "XDG_CONFIG_HOME",
		"HOME="+hostlayout.V2HomeDir, "XDG_CONFIG_HOME="+hostlayout.V2HomeConfig,
		binary, "status", "-db", filepath.Join(p.StateDir, "ledger.sqlite"),
		"-project", p.Project, "-incus-socket", p.Socket)
	out, err := cmd.Output()
	if err != nil {
		return fmt.Errorf("restricted service preflight unavailable: %w", err)
	}
	var status struct {
		MCPReady bool `json:"mcp_ready"`
		Native   struct {
			ServiceReady bool   `json:"service_ready"`
			ErrorClass   string `json:"error_class"`
		} `json:"native"`
	}
	if err := json.Unmarshal(out, &status); err != nil {
		return fmt.Errorf("service preflight returned invalid status: %w", err)
	}
	if !status.MCPReady || !status.Native.ServiceReady {
		return fmt.Errorf("service preflight blocked: MCP schema ready=%t; Incus runtime ready=%t (%s)",
			status.MCPReady, status.Native.ServiceReady, status.Native.ErrorClass)
	}
	return nil
}
func serviceActive() error {
	return runLocal("systemctl", "is-active", "--quiet", serviceName)
}
func writeManifest(p Plan, m Manifest) error {
	b, err := json.MarshalIndent(m, "", "  ")
	if err != nil {
		return err
	}
	if err = atomicWrite(manifestPath(p), append(b, '\n'), 0600); err != nil {
		return err
	}
	uid, gid, err := ServiceIdentity(p)
	if err != nil {
		return err
	}
	return os.Chown(manifestPath(p), uid, gid)
}

// Only an independently observed original empty Stage may enter the
// installed status command's first-ledger initialization exception.
// Existing ledgers (including unresolved UNKNOWN originals) are not
// fresh-install candidates; the ordinary exact status and health checks
// still apply. Missing state after an interrupted activation must not
// be replaced merely because restart_required is still true.
func activationLedgerPreflight(path string, m Manifest, observe func() StageRecoveryReview) error {
	if _, err := os.Lstat(path); err == nil {
		return nil
	} else if !errors.Is(err, os.ErrNotExist) {
		return err
	}
	if !m.PendingFreshActivation() {
		return errors.New("CONTROLLER_LEDGER_MISSING: preserve original state")
	}
	r := observe()
	if r.State != "STAGED" || r.Next != "INSTALL_ACTIVATE" || r.Project != m.Project ||
		r.BinarySHA256 != m.BinarySHA256 || r.UnitSHA256 != m.UnitSHA256 || len(r.MissingArtifacts) != 0 {
		// The underlying read-only review already exposes controlled
		// reason codes. Preserve them for CI/BOB navigation without
		// accepting a blocked review or inventing fresh state.
		return fmt.Errorf("ACTIVATION_FRESH_LEDGER_SCOPE_UNVERIFIED: stage_state=%s stage_reason=%s next=%s; inspect original Stage and preserve missing ledger evidence", r.State, r.Reason, r.Next)
	}
	return nil
}

// Fresh Stage can finish while Incus is still retiring an asynchronous
// native operation (seen during nested image/bootstrap CI). Observe only
// this specific transient condition, never retry a mutation or weaken
// another refusal. Every successful retry is a fresh complete Stage proof.
func awaitActivationStageReview(ctx context.Context, observe func(context.Context) StageRecoveryReview, pause time.Duration) StageRecoveryReview {
	for {
		r := observe(ctx)
		if r.State != "BLOCKED" || r.Reason != "STAGE_NATIVE_OPERATIONS_ACTIVE" {
			return r
		}
		timer := time.NewTimer(pause)
		select {
		case <-ctx.Done():
			timer.Stop()
			return r
		case <-timer.C:
		}
	}
}

// A staged installation is NOT yet active or accepted.
func Activate(p Plan, approved bool) (Manifest, error) {
	if err := localApproval(p, approved); err != nil {
		return Manifest{}, err
	}
	m, err := Status(p)
	if err != nil {
		return m, err
	}
	if m.ScopedPeerMode != nativePeerFreshMode || m.RetirementUnitSHA256 != "" || m.RetirementBridge != "" || m.RetirementACL != "" || m.RetirementNativeReviewSHA != "" {
		return m, errors.New("scoped fresh activation required; legacy installation unsupported")
	}
	if err = activationLedgerPreflight(filepath.Join(p.StateDir, "ledger.sqlite"), m, func() StageRecoveryReview {
		ctx, cancel := context.WithTimeout(context.Background(), 45*time.Second)
		defer cancel()
		return awaitActivationStageReview(ctx, func(ctx context.Context) StageRecoveryReview {
			return ReviewStageRecovery(ctx, p)
		}, 500*time.Millisecond)
	}); err != nil {
		return m, err
	}
	if m.UnitSHA256 == deliveryUnitSHA(p) {
		if err = installedDeliveryRoot(p, true); err != nil {
			return m, err
		}
	}
	if err = doctorAsService(p, p.BinaryPath); err != nil {
		return m, err
	}
	if m.RestartRequired {
		if err = runLocal("systemctl", "daemon-reload"); err != nil {
			return m, err
		}
		ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
		err = restoreControllerProtection(ctx, p, "")
		if err == nil && m.UnitSHA256 == deliveryUnitSHA(p) {
			err = verifyDeliveryUnitLoaded(ctx, p)
		}
		cancel()
		if err != nil {
			return m, err
		}
		if err = activateScopedGuard(); err != nil {
			return m, err
		}
		if err = runLocal("systemctl", "enable", "--now", serviceName); err != nil {
			return m, err
		}
	}
	if err = waitInstalledHealthy(p, m); err != nil {
		return m, fmt.Errorf("activated service is not stable: %w", err)
	}
	m.RestartRequired = false
	if err = writeManifest(p, m); err != nil {
		return m, err
	}
	return Status(p)
}
