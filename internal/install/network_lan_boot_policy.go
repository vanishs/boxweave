package install

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"reflect"
	"syscall"

	"golang.org/x/sys/unix"
)

// nativeLANInstalledPolicy is the durable boot/install identity for the
// topology LAN route guard. Absent means legacy blocked-range installs.
// Present records do not by themselves authorize ACL relaxation.
type nativeLANInstalledPolicy struct {
	Schema          int                        `json:"schema"`
	Identity        nativeEgressPolicyIdentity `json:"identity"`
	Project         string                     `json:"project"`
	Bridge          string                     `json:"bridge"`
	HostSHA256      string                     `json:"host_sha256"`
	InventoryDigest string                     `json:"inventory_digest"`
	ReviewDigest    string                     `json:"review_digest"`
	FenceSHA256     string                     `json:"fence_sha256"`
	GuardSHA256     string                     `json:"guard_sha256"`
	Table           string                     `json:"table"`
}

const nativeLANInstalledPolicyName = "installed-policy-v1.json"

func nativeLANInstalledPolicyPathAt(dir string) string {
	return filepath.Join(dir, nativeLANInstalledPolicyName)
}

func nativeLANInstalledPolicyValid(p nativeLANInstalledPolicy) error {
	if p.Schema != 1 || p.Identity != nativeEgressPolicyTopologyLANV1 {
		return errors.New("unsupported LAN installed policy identity")
	}
	if !safePrereqName.MatchString(p.Project) || !safePrereqName.MatchString(p.Bridge) ||
		!nativeLANRouteGuardTable.MatchString(p.Table) {
		return errors.New("untrusted LAN installed policy scope")
	}
	for _, digest := range []string{p.HostSHA256, p.InventoryDigest, p.ReviewDigest, p.FenceSHA256, p.GuardSHA256} {
		if !nativePeerGuardSHA256Valid(digest) {
			return errors.New("untrusted LAN installed policy digest")
		}
	}
	if p.FenceSHA256 == p.GuardSHA256 {
		return errors.New("LAN installed policy missing fence-to-guard delta")
	}
	return nil
}

func nativeLANInstalledPolicyLoadAt(dir string, uid uint32) (nativeLANInstalledPolicy, error) {
	var zero nativeLANInstalledPolicy
	path := nativeLANInstalledPolicyPathAt(dir)
	st, err := os.Lstat(path)
	if err != nil {
		return zero, err
	}
	stat, ok := st.Sys().(*syscall.Stat_t)
	if !ok || !st.Mode().IsRegular() || st.Mode().Perm() != 0600 ||
		st.Mode()&os.ModeSymlink != 0 || stat.Uid != uid || stat.Nlink != 1 {
		return zero, errors.New("LAN installed policy inode owner/mode/links unverified")
	}
	f, err := os.Open(path)
	if err != nil {
		return zero, err
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, 65537))
	if err != nil || len(data) > 65536 {
		return zero, errors.New("LAN installed policy content untrusted or oversized")
	}
	decoder := json.NewDecoder(bytes.NewReader(data))
	decoder.DisallowUnknownFields()
	var p nativeLANInstalledPolicy
	if err := decoder.Decode(&p); err != nil {
		return zero, err
	}
	var extra any
	if err := decoder.Decode(&extra); err != io.EOF {
		return zero, errors.New("LAN installed policy contains trailing data")
	}
	if err := nativeLANInstalledPolicyValid(p); err != nil {
		return zero, err
	}
	return p, nil
}

func nativeLANInstalledPolicyStoreAt(dir string, uid uint32, p nativeLANInstalledPolicy) error {
	if err := nativeLANInstalledPolicyValid(p); err != nil {
		return err
	}
	if err := nativeLANRouteGuardJournalPrepareAt(dir, uid); err != nil {
		return err
	}
	data, err := json.Marshal(p)
	if err != nil {
		return err
	}
	data = append(data, '\n')
	path := nativeLANInstalledPolicyPathAt(dir)
	fd, err := unix.Open(path, unix.O_WRONLY|unix.O_CREAT|unix.O_EXCL|unix.O_CLOEXEC|unix.O_NOFOLLOW, 0600)
	if err != nil {
		return fmt.Errorf("LAN installed policy already present or inaccessible: %w", err)
	}
	f := os.NewFile(uintptr(fd), path)
	_, err = f.Write(data)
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
	d, err := os.Open(dir)
	if err != nil {
		return err
	}
	defer d.Close()
	if err := d.Sync(); err != nil {
		return err
	}
	got, err := nativeLANInstalledPolicyLoadAt(dir, uid)
	if err != nil || !reflect.DeepEqual(got, p) {
		return errors.New("LAN installed policy durable readback mismatch")
	}
	return nil
}

// nativeLANRouteGuardBootRestore restores the restrictive fence and full
// topology guard from durable digests plus independently supplied plans.
// Missing installed policy means legacy installs keep the peer-only boot path.
func nativeLANRouteGuardBootRestore(ctx context.Context, dir string, uid uint32,
	fence, guard nativeLANRouteGuardPlan,
	observe nativeLANRouteGuardObserve,
	witness nativeLANRouteGuardWitness,
	write nativeLANRouteGuardBatch) error {
	p, err := nativeLANInstalledPolicyLoadAt(dir, uid)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return nil
		}
		return err
	}
	if p.FenceSHA256 != fence.DigestSHA256 || p.GuardSHA256 != guard.DigestSHA256 ||
		p.Table != fence.Table || p.Table != guard.Table {
		return errors.New("LAN boot restore plans disagree with installed policy")
	}
	out, err := nativeLANRouteGuardInstallOnce(ctx, fence, guard, observe, witness, write)
	if err != nil {
		return fmt.Errorf("LAN boot restore refused: %w", err)
	}
	if !out.FenceVerified || !out.GuardVerified {
		return errors.New("LAN boot restore incomplete")
	}
	return nil
}

// scopedLANGuardBootAfterPeer runs after the existing Peer bridge guard is
// restored. Absent topology policy keeps legacy behavior. A present but
// incomplete topology policy fails closed and must not relax ACLs.
func scopedLANGuardBootAfterPeer(ctx context.Context) error {
	_, err := nativeLANInstalledPolicyLoadAt(nativeLANRouteGuardRootJournalDir, 0)
	if err == nil {
		// Live inventory/review reconstruction is required before a stored
		// topology policy may restore nft state at boot. Until that wiring
		// lands, refuse rather than skip or invent plans.
		return errors.New("LAN topology installed policy present without boot reconstruction")
	}
	if errors.Is(err, os.ErrNotExist) {
		return nil
	}
	return err
}
