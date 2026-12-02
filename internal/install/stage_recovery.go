package install

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"reflect"
	"strconv"
	"syscall"

	"github.com/lxc/incus/v7/shared/api"
	"golang.org/x/sys/unix"
)

// StageRecoveryReview describes one narrow interrupted fresh-install prefix:
// the original verified native setup, installed binary, all scoped unit
// fragments and private staged manifest exist; only the final controller
// unit is absent. No native effect is replayed and no ledger is adopted.
type StageRecoveryReview struct {
	Project        string `json:"project"`
	State          string `json:"state"`
	Reason         string `json:"reason,omitempty"`
	ReviewSHA256   string `json:"review_sha256,omitempty"`
	HostSHA256     string `json:"host_sha256,omitempty"`
	ManifestSHA256 string `json:"manifest_sha256,omitempty"`
	BinarySHA256   string `json:"binary_sha256,omitempty"`
	UnitSHA256     string `json:"unit_sha256,omitempty"`
	NativeSHA256   string `json:"native_sha256,omitempty"`
	FilesSHA256    string `json:"files_sha256,omitempty"`
	Next           string `json:"next_action,omitempty"`
	IntentSHA256   string `json:"intent_sha256,omitempty"`
}

type stageFileWitness struct {
	Path          string
	SHA256        string
	Device, Inode uint64
	Size          int64
	Mode          uint32
	UID, GID      uint32
}

func stageFile(path string, uid uint32, mode os.FileMode, limit int64) ([]byte, stageFileWitness, error) {
	var w stageFileWitness
	b, st, err := diagnosticReadFile(path, uid, mode == 0600, limit)
	if err != nil || st.Mode().Perm() != mode {
		return nil, w, errors.New("exact staged artifact unavailable")
	}
	own, ok := st.Sys().(*syscall.Stat_t)
	if !ok {
		return nil, w, errors.New("staged inode unverified")
	}
	w = stageFileWitness{path, diagnosticHash(b), uint64(own.Dev), own.Ino, st.Size(), uint32(mode), own.Uid, own.Gid}
	return b, w, nil
}

func stageRecoveryAbsent(paths ...string) bool {
	for _, path := range paths {
		if _, e := os.Lstat(path); !errors.Is(e, os.ErrNotExist) {
			return false
		}
	}
	return true
}

func stageRecoveryInactive(ctx context.Context, name string, absent bool) bool {
	o := diagnosticSystemd(ctx, name, "LoadState", "ActiveState", "MainPID")
	if o["ActiveState"] != "inactive" || o["MainPID"] != "" && o["MainPID"] != "0" {
		return false
	}
	if absent {
		return o["LoadState"] == "not-found"
	}
	return o["LoadState"] == "not-found" || o["LoadState"] == "loaded" && o["MainPID"] == "0"
}

func stageRecoveryManifestValid(m Manifest, p Plan) bool {
	return m.Schema == manifestSchema && m.Project == p.Project && m.ServiceUser == p.User &&
		m.StateDir == p.StateDir && m.BinaryPath == p.BinaryPath && m.Socket == p.Socket &&
		m.ScopedPeerMode == nativePeerFreshMode && m.ForwardBaseline == ForwardBaseline &&
		m.RestartRequired && !m.ServiceActive && validRetirementReviewSHA(m.BinarySHA256) &&
		m.UnitSHA256 == diagnosticHash([]byte(unit(p))) && exactBuildCommit.MatchString(m.BuildCommit) &&
		m.RetirementUnitSHA256 == "" && m.RetirementBridge == "" && m.RetirementACL == "" && m.RetirementNativeReviewSHA == ""
}

func stageRecoveryNative(ctx context.Context, project string) (string, error) {
	r, initial, err := nativePeerFreshVerifiedPlan()
	if err != nil || r.Project != project || nativePeerFreshQuarantineReceipt(r) != nil {
		return "", errors.New("STAGE_NATIVE_ORIGINAL_UNVERIFIED")
	}
	pre, err := scopedPreimageReadValidated(r, scopedRetirementPreimageValid)
	if err != nil {
		return "", errors.New("STAGE_NATIVE_PREIMAGE_UNVERIFIED")
	}
	// No later root lifecycle history is eligible. The five original files
	// describe the original empty installation, never a reconstructed one.
	names, err := os.ReadDir(nativePeerFreshJournalDir)
	expected := map[string]bool{"intent.json": true, "guard-verified.json": true,
		"quarantine-intent.json": true, "quarantine-verified.json": true,
		scopedRetirementPreimageName: true}
	// A fresh setup may have other fixed files written before Stage in
	// future versions. Until their semantics are known, refuse adoption.
	if !stageRecoveryAbsent(filepath.Join(nativePeerFreshJournalDir, freshStageIntentName)) {
		expected[freshStageIntentName] = true
	}
	if err != nil || len(names) != len(expected) {
		return "", errors.New("STAGE_ROOT_HISTORY_UNVERIFIED")
	}
	files := make([]stageFileWitness, 0, len(names))
	for _, n := range names {
		if !expected[n.Name()] {
			return "", errors.New("STAGE_ROOT_HISTORY_UNVERIFIED")
		}
		_, w, e := stageFile(filepath.Join(nativePeerFreshJournalDir, n.Name()), 0, 0600, 262144)
		if e != nil {
			return "", errors.New("STAGE_ROOT_HISTORY_UNVERIFIED")
		}
		files = append(files, w)
	}
	if o := diagnosticSystemd(ctx, "incus.service", "LoadState", "ActiveState", "MainPID"); o["LoadState"] != "loaded" || o["ActiveState"] != "active" || o["MainPID"] == "" || o["MainPID"] == "0" {
		return "", errors.New("STAGE_INCUS_RUNTIME_UNVERIFIED")
	}
	c, err := prepareClient(ctx)
	if err != nil {
		return "", errors.New("STAGE_NATIVE_UNAVAILABLE")
	}
	c = c.UseProject("default")
	own := c.UseProject(project)
	pf, pr, nw, err := nativePeerFreshQuarantineRead(ctx, c, r, "")
	if err != nil || !reflect.DeepEqual(pf.Writable(), pre.AfterProfile) ||
		!reflect.DeepEqual(pr.Writable(), pre.AfterProject) || !reflect.DeepEqual(nw.Writable(), pre.Bridge) ||
		len(pf.UsedBy) != 0 || nativePeerBridgeConsumersOwned(nw.UsedBy, project, nil) != nil {
		return "", errors.New("STAGE_NATIVE_POSTIMAGE_DRIFT")
	}
	instances, err := own.GetInstanceNames(api.InstanceTypeAny)
	if err != nil || len(instances) != 0 {
		return "", errors.New("STAGE_NATIVE_PROJECT_NOT_EMPTY")
	}
	ops, err := own.GetOperations()
	if err != nil {
		return "", errors.New("STAGE_NATIVE_OPERATIONS_UNVERIFIED")
	}
	for _, op := range ops {
		if !op.StatusCode.IsFinal() {
			return "", errors.New("STAGE_NATIVE_OPERATIONS_ACTIVE")
		}
	}
	owned, _, err := nativeScopedInstances(c, project, nw)
	if err != nil || len(owned) != 0 || nativePeerBridgeKernelNoLivePorts(ctx, r.Bridge) != nil ||
		NativePeerGuardKernelReadback(ctx, initial) != nil {
		return "", errors.New("STAGE_NATIVE_GUARD_OR_SCOPE_DRIFT")
	}
	return nativePrepareStateDigest("stage-recovery-native-v1", r, pre, files, initial.DigestSHA256), ctx.Err()
}

// Read-only. Root-owned evidence and exact scope are necessary even for a
// candidate observer; the runtime architecture does not become "proven" here.
func ReviewStageRecovery(ctx context.Context, p Plan) StageRecoveryReview {
	out := StageRecoveryReview{Project: p.Project, State: "BLOCKED"}
	refuse := func(code string) StageRecoveryReview { out.Reason = code; return out }
	if os.Geteuid() != 0 || safe(p) != nil || p.User != "boxweave" || p.Socket != "/var/lib/incus/unix.socket.user" {
		return refuse("STAGE_FIXED_LOCAL_ROOT_REQUIRED")
	}
	uid, gid, err := ServiceIdentity(p)
	if err != nil || p.Project != "user-"+strconv.Itoa(uid) {
		return refuse("STAGE_SERVICE_IDENTITY_UNVERIFIED")
	}
	for _, check := range []func() error{CheckForwardFence, CheckScopedDrainFence, CheckOfflineRetirementFence, CheckScopedRetirementFence, CheckScopedGuardDegraded} {
		if check() != nil {
			return refuse("STAGE_OTHER_ORIGINAL_OR_GUARD_BLOCKED")
		}
	}
	if !stageRecoveryAbsent(controllerProtectionPath, scopedLifecycleSocket, nativePrepareJournalPath, nativePeerRootUnitPath, nativeRetirementUnitPath) {
		return refuse("STAGE_UNEXPECTED_LOCAL_ARTIFACT")
	}
	st, err := os.Lstat(p.StateDir)
	if err != nil || !st.IsDir() || st.Mode().Perm() != 0700 {
		return refuse("STAGE_STATE_DIRECTORY_UNVERIFIED")
	}
	d, ok := st.Sys().(*syscall.Stat_t)
	if !ok || d.Uid != uint32(uid) || d.Gid != uint32(gid) {
		return refuse("STAGE_STATE_DIRECTORY_UNVERIFIED")
	}
	entries, err := os.ReadDir(p.StateDir)
	missingManifest := err == nil && len(entries) == 0
	if err != nil || !missingManifest && (len(entries) != 1 || entries[0].Name() != "install-manifest.json") {
		return refuse("STAGE_EXISTING_LEDGER_OR_STATE_UNVERIFIED")
	}
	var m Manifest
	var mf stageFileWitness
	files := []stageFileWitness{}
	if !missingManifest {
		raw, w, e := stageFile(manifestPath(p), uint32(uid), 0600, 65536)
		mf = w
		if e != nil || mf.GID != uint32(gid) || json.Unmarshal(raw, &m) != nil || !stageRecoveryManifestValid(m, p) {
			return refuse("STAGE_MANIFEST_UNVERIFIED")
		}
		files = append(files, mf)
	}
	if missingManifest || !stageRecoveryAbsent(filepath.Join(nativePeerFreshJournalDir, freshStageIntentName)) {
		origin, _, e := nativePeerFreshVerifiedPlan()
		if e != nil {
			return refuse("STAGE_NATIVE_ORIGINAL_UNVERIFIED")
		}
		i, w, e := readFreshStageIntent(p, origin)
		if e != nil {
			return refuse(e.Error())
		}
		if !missingManifest && !sameStageManifest(m, i.Manifest) {
			return refuse("STAGE_MANIFEST_ORIGINAL_CONFLICT")
		}
		m = i.Manifest
		out.IntentSHA256 = w.SHA256
		files = append(files, w)
	}
	_, exe, err := stageFile(p.BinaryPath, 0, 0755, 128<<20)
	if err != nil || exe.GID != 0 || exe.SHA256 != m.BinarySHA256 {
		return refuse("STAGE_BINARY_UNVERIFIED")
	}
	b, err := verifiedSourceBuild(p, p.BinaryPath)
	if err != nil || b.Version != m.Version || b.Commit != m.BuildCommit || b.ForwardBaseline != ForwardBaseline || b.StateSchema != ForwardStateSchema {
		return refuse("STAGE_BINARY_BUILD_UNVERIFIED")
	}
	files = append(files, exe)
	for _, u := range []struct{ path, body string }{{scopedGuardUnitPath, scopedGuardUnitText}, {scopedLifecycleUnitPath, scopedLifecycleUnitText}, {scopedIncusDropIn, scopedIncusDropInText}} {
		raw, w, e := stageFile(u.path, 0, 0644, 65536)
		if e != nil || w.GID != 0 || string(raw) != u.body {
			return refuse("STAGE_SCOPED_UNIT_UNVERIFIED")
		}
		files = append(files, w)
	}
	missing := stageRecoveryAbsent(p.UnitPath)
	if missingManifest && !missing {
		return refuse("STAGE_UNEXPECTED_CONTROLLER_UNIT")
	}
	if !missing {
		raw, w, e := stageFile(p.UnitPath, 0, 0644, 65536)
		if e != nil || w.GID != 0 || string(raw) != unit(p) {
			return refuse("STAGE_CONTROLLER_UNIT_CONFLICT")
		}
		files = append(files, w)
	}
	if !stageRecoveryInactive(ctx, serviceName, missing) ||
		!stageRecoveryInactive(ctx, scopedGuardUnitName, false) || !stageRecoveryInactive(ctx, scopedLifecycleUnitName, false) {
		return refuse("STAGE_RUNTIME_NOT_PROVEN_INACTIVE")
	}
	host, err := migrationHostDigest()
	if err != nil {
		return refuse("STAGE_HOST_UNVERIFIED")
	}
	digest, err := stageRecoveryNative(ctx, p.Project)
	if err != nil {
		return refuse(err.Error())
	}
	// Re-read every file and the absent prefix before returning evidence.
	for _, w := range files {
		_, again, e := stageFile(w.Path, w.UID, os.FileMode(w.Mode), 128<<20)
		if e != nil || again != w {
			return refuse("STAGE_EVIDENCE_CHANGED")
		}
	}
	entries, err = os.ReadDir(p.StateDir)
	again, statErr := os.Lstat(p.StateDir)
	if err != nil || statErr != nil || !os.SameFile(st, again) || (missingManifest && len(entries) != 0 || !missingManifest && (len(entries) != 1 || entries[0].Name() != "install-manifest.json")) ||
		missing && !stageRecoveryAbsent(p.UnitPath) || !stageRecoveryInactive(ctx, serviceName, missing) || ctx.Err() != nil {
		return refuse("STAGE_EVIDENCE_CHANGED")
	}
	out.HostSHA256 = host
	out.ManifestSHA256 = mf.SHA256
	if missingManifest {
		raw, e := json.MarshalIndent(m, "", "  ")
		if e != nil {
			return refuse("STAGE_MANIFEST_UNVERIFIED")
		}
		out.ManifestSHA256 = diagnosticHash(raw)
	}
	out.BinarySHA256 = exe.SHA256
	out.UnitSHA256 = m.UnitSHA256
	out.NativeSHA256 = digest
	out.FilesSHA256 = nativePrepareStateDigest("stage-recovery-files-v1", files)
	if !missing {
		out.State = "STAGED"
		out.Next = "INSTALL_ACTIVATE"
		return out
	}
	out.State = "REVIEW_READY"
	out.Next = "RESTORE_EXACT_MISSING_CONTROLLER_UNIT"
	if missingManifest {
		out.Next = "RESTORE_EXACT_MISSING_MANIFEST_AND_CONTROLLER_UNIT"
	}
	out.ReviewSHA256 = nativePrepareStateDigest("stage-recovery-review-v1", out)
	return out
}

// Publish one fixed unit atomically, without replacing any existing path.
// No service activation or native mutation is bundled into this action.
func stageRecoveryPublish(path string, body []byte) error {
	parent := filepath.Dir(path)
	physical, e := filepath.EvalSymlinks(parent)
	st, err := os.Lstat(parent)
	if e != nil || physical != parent || err != nil || !st.IsDir() || st.Mode().Perm()&0022 != 0 {
		return errors.New("STAGE_UNIT_DIRECTORY_UNVERIFIED")
	}
	own, ok := st.Sys().(*syscall.Stat_t)
	if !ok || own.Uid != 0 {
		return errors.New("STAGE_UNIT_DIRECTORY_UNVERIFIED")
	}
	f, err := os.CreateTemp(parent, ".boxweave-stage-recovery-")
	if err != nil {
		return err
	}
	tmp := f.Name()
	defer os.Remove(tmp)
	if err = f.Chown(0, 0); err == nil {
		err = f.Chmod(0644)
	}
	if err == nil {
		_, err = f.Write(body)
	}
	if err == nil {
		err = f.Sync()
	}
	closeErr := f.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	if err = unix.Renameat2(unix.AT_FDCWD, tmp, unix.AT_FDCWD, path, unix.RENAME_NOREPLACE); err != nil {
		return err
	}
	dir, err := os.Open(parent)
	if err != nil {
		return err
	}
	defer dir.Close()
	return dir.Sync()
}

// Caller holds the existing local maintenance lock and explicit reviewed
// approval. Recompute the complete precondition; never overwrite a unit.
func ApplyStageRecovery(ctx context.Context, p Plan, review string, approved bool) (StageRecoveryReview, error) {
	if !approved || !validRetirementReviewSHA(review) || os.Geteuid() != 0 {
		return StageRecoveryReview{Project: p.Project, State: "BLOCKED", Reason: "STAGE_EXACT_APPROVAL_REQUIRED"}, errors.New("exact local stage recovery approval required")
	}
	r := ReviewStageRecovery(ctx, p)
	if r.State != "REVIEW_READY" || r.ReviewSHA256 != review {
		return r, errors.New("STAGE_REVIEW_CHANGED_OR_BLOCKED")
	}
	if r.Next == "RESTORE_EXACT_MISSING_MANIFEST_AND_CONTROLLER_UNIT" {
		origin, _, err := nativePeerFreshVerifiedPlan()
		if err != nil {
			return r, err
		}
		i, w, err := readFreshStageIntent(p, origin)
		if err != nil || w.SHA256 != r.IntentSHA256 {
			return r, errors.New("STAGE_ORIGINAL_INSTALL_INTENT_CHANGED")
		}
		uid, gid, err := ServiceIdentity(p)
		if err != nil {
			return r, err
		}
		if err = stageRecoverManifest(p, i.Manifest, uid, gid); err != nil {
			return r, err
		}
		// New durable checkpoint: re-review exact installed manifest before
		// publishing the final unit. A lost response can use the same leaf.
		next := ReviewStageRecovery(ctx, p)
		if next.State != "REVIEW_READY" || next.Next != "RESTORE_EXACT_MISSING_CONTROLLER_UNIT" ||
			next.ManifestSHA256 != r.ManifestSHA256 || next.IntentSHA256 != r.IntentSHA256 ||
			next.NativeSHA256 != r.NativeSHA256 || next.BinarySHA256 != r.BinarySHA256 {
			return next, errors.New("STAGE_MANIFEST_POSTCONDITION_UNVERIFIED")
		}
	}
	if err := stageRecoveryPublish(p.UnitPath, []byte(unit(p))); err != nil {
		return r, fmt.Errorf("STAGE_UNIT_PUBLICATION_UNVERIFIED: %w", err)
	}
	// A lost response is resolved by a new read-only plan, which reports
	// STAGED, not a second publication. Activation remains separate.
	after := ReviewStageRecovery(ctx, p)
	if after.State != "STAGED" || after.ManifestSHA256 != r.ManifestSHA256 ||
		after.BinarySHA256 != r.BinarySHA256 || after.NativeSHA256 != r.NativeSHA256 || after.UnitSHA256 != r.UnitSHA256 {
		return after, errors.New("STAGE_POSTCONDITION_UNVERIFIED")
	}
	return after, nil
}
