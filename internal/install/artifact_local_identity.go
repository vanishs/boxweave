package install

import (
	"encoding/json"
	"errors"
	"os"
	"strconv"
	"syscall"

	"github.com/vanishs/boxweave/internal/hostlayout"
)

// VerifyLocalArtifactExportIdentity checks only the fixed installed identity
// under the existing nonroot local operator principal. It is not a new grant
// of authority, and does not access or modify the protected Root journal.
func VerifyLocalArtifactExportIdentity(project, version, commit string) error {
	p := Plan{
		User: "boxweave", StateDir: hostlayout.V2StateDir, BinaryPath: "/usr/local/bin/boxweave",
		UnitPath: "/etc/systemd/system/boxweave.service", Socket: "/var/lib/incus/unix.socket.user",
		Project: project, Version: version,
	}
	uid, gid, err := ServiceIdentity(p)
	if err != nil || uid == 0 || os.Getuid() != uid || os.Geteuid() != uid ||
		os.Getgid() != gid || os.Getegid() != gid || project != "user-"+strconv.Itoa(uid) {
		return errors.New("LOCAL_ARTIFACT_IDENTITY_UNVERIFIED")
	}
	for _, check := range []func() error{CheckForwardFence, CheckScopedDrainFence, CheckOfflineRetirementFence, CheckScopedRetirementFence, CheckScopedGuardDegraded, CheckScopedServeMode} {
		if err := check(); err != nil {
			return err
		}
	}
	raw, _, err := diagnosticReadFile(manifestPath(p), uint32(uid), true, 65536)
	if err != nil {
		return errors.New("LOCAL_ARTIFACT_MANIFEST_UNVERIFIED")
	}
	var m Manifest
	if json.Unmarshal(raw, &m) != nil || !localArtifactManifestMatches(p, m, commit) {
		return errors.New("LOCAL_ARTIFACT_MANIFEST_UNVERIFIED")
	}
	binary, err := os.Lstat(p.BinaryPath)
	if err != nil {
		return errors.New("LOCAL_ARTIFACT_BINARY_UNVERIFIED")
	}
	owner, ok := binary.Sys().(*syscall.Stat_t)
	running, err := os.Stat("/proc/self/exe")
	if err != nil || !ok || owner.Uid != 0 || owner.Nlink != 1 ||
		!binary.Mode().IsRegular() || binary.Mode().Perm()&0022 != 0 ||
		binary.Size() <= 0 || binary.Size() > 128<<20 || !os.SameFile(binary, running) {
		return errors.New("LOCAL_ARTIFACT_BINARY_UNVERIFIED")
	}
	digest, err := sha("/proc/self/exe")
	after, se := os.Lstat(p.BinaryPath)
	if err != nil || se != nil || digest != m.BinarySHA256 ||
		!os.SameFile(binary, after) || binary.Size() != after.Size() || binary.Mode() != after.Mode() ||
		!binary.ModTime().Equal(after.ModTime()) {
		return errors.New("LOCAL_ARTIFACT_BINARY_UNVERIFIED")
	}
	unit, _, err := diagnosticReadFile(p.UnitPath, 0, false, 65536)
	if err != nil || diagnosticHash(unit) != m.UnitSHA256 {
		return errors.New("LOCAL_ARTIFACT_UNIT_UNVERIFIED")
	}
	again, _, err := diagnosticReadFile(manifestPath(p), uint32(uid), true, 65536)
	if err != nil || diagnosticHash(again) != diagnosticHash(raw) {
		return errors.New("LOCAL_ARTIFACT_MANIFEST_CHANGED")
	}
	return nil
}

func localArtifactManifestMatches(p Plan, m Manifest, commit string) bool {
	return m.Schema == manifestSchema && m.ScopedPeerMode == nativePeerFreshMode &&
		forwardManifestSchemaMatches(m, BuildIdentity{ForwardBaseline: ForwardBaseline, StateSchema: ForwardStateSchema}) && !m.RestartRequired &&
		m.StateDir == p.StateDir && m.BinaryPath == p.BinaryPath && m.Project == p.Project &&
		m.ServiceUser == p.User && m.Socket == p.Socket && m.Version == p.Version &&
		commit != "" && commit != "unverified" && m.BuildCommit == commit &&
		validRetirementReviewSHA(m.BinarySHA256) && validRetirementReviewSHA(m.UnitSHA256) &&
		m.RetirementUnitSHA256 == "" && m.RetirementBridge == "" &&
		m.RetirementACL == "" && m.RetirementNativeReviewSHA == ""
}
