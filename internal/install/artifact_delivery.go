package install

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"syscall"

	"github.com/vanishs/boxweave/internal/endpoint"
	"github.com/vanishs/boxweave/internal/state"
	"golang.org/x/sys/unix"
)

const deliveryRoot = state.LocalArtifactDeliveryDirectory

func legacyDeliveryUnit(p Plan) string {
	return strings.Replace(unit(p), "ReadWritePaths="+p.StateDir+" -"+deliveryRoot+" "+endpoint.HostSocketDir+"\n", "ReadWritePaths="+p.StateDir+"\n", 1)
}

func deliveryUnitSHA(p Plan) string       { return diagnosticHash([]byte(unit(p))) }
func legacyDeliveryUnitSHA(p Plan) string { return diagnosticHash([]byte(legacyDeliveryUnit(p))) }

func stageUnitForManifest(p Plan, m Manifest) (string, error) {
	switch m.UnitSHA256 {
	case deliveryUnitSHA(p):
		return unit(p), nil
	case legacyDeliveryUnitSHA(p):
		return legacyDeliveryUnit(p), nil
	default:
		return "", errors.New("STAGE_CONTROLLER_UNIT_CONFLICT")
	}
}

// Fixed installer-owned directory entry; delivered contents belong to the
// service/operator and are outside the controller retirement inventory.
func inspectDeliveryDirectory(path string, uid, gid int) (bool, error) {
	if !filepath.IsAbs(path) || filepath.Clean(path) != path || uid == 0 {
		return false, errors.New("ARTIFACT_DELIVERY_ROOT_UNVERIFIED")
	}
	parent := filepath.Dir(path)
	if err := stageTrustedRootDirectory(parent); err != nil {
		return false, err
	}
	fd, err := unix.Openat2(unix.AT_FDCWD, parent, &unix.OpenHow{Flags: unix.O_RDONLY | unix.O_DIRECTORY | unix.O_CLOEXEC, Resolve: unix.RESOLVE_NO_SYMLINKS | unix.RESOLVE_NO_MAGICLINKS})
	if err != nil {
		return false, err
	}
	defer unix.Close(fd)
	n, err := unix.Openat2(fd, filepath.Base(path), &unix.OpenHow{Flags: unix.O_RDONLY | unix.O_DIRECTORY | unix.O_CLOEXEC, Resolve: unix.RESOLVE_BENEATH | unix.RESOLVE_NO_SYMLINKS | unix.RESOLVE_NO_XDEV})
	if errors.Is(err, unix.ENOENT) {
		return false, nil
	}
	if err != nil {
		return false, errors.New("ARTIFACT_DELIVERY_ROOT_UNVERIFIED")
	}
	f := os.NewFile(uintptr(n), "artifact-delivery-root")
	defer f.Close()
	st, err := f.Stat()
	if err != nil {
		return false, err
	}
	own, ok := st.Sys().(*syscall.Stat_t)
	if !ok || own.Uid != uint32(uid) || own.Gid != uint32(gid) || st.Mode()&(os.ModePerm|os.ModeSetuid|os.ModeSetgid|os.ModeSticky) != 0700 {
		return false, errors.New("ARTIFACT_DELIVERY_ROOT_CONFLICT")
	}
	current, err := os.Lstat(path)
	if err != nil || !os.SameFile(st, current) {
		return false, errors.New("ARTIFACT_DELIVERY_ROOT_CHANGED")
	}
	return true, nil
}

func ensureDeliveryDirectory(path string, uid, gid int) error {
	present, err := inspectDeliveryDirectory(path, uid, gid)
	if err != nil || present {
		return err
	}
	if err = stageRecoverDirectory(path, uid, gid, 0700); err != nil {
		return err
	}
	present, err = inspectDeliveryDirectory(path, uid, gid)
	if err != nil {
		return err
	}
	if !present {
		return errors.New("ARTIFACT_DELIVERY_ROOT_UNVERIFIED")
	}
	return nil
}

func installedDeliveryRoot(p Plan, create bool) error {
	uid, gid, err := ServiceIdentity(p)
	if err != nil {
		return err
	}
	for _, a := range []string{"/", "/var", "/var/lib"} {
		if err = stageTrustedRootDirectory(a); err != nil {
			return err
		}
	}
	if create {
		return ensureDeliveryDirectory(deliveryRoot, uid, gid)
	}
	_, err = inspectDeliveryDirectory(deliveryRoot, uid, gid)
	return err
}

// Only the exact canonical legacy unit may transition to the exact new
// canonical unit. The target executable declares support; no generic unit
// editing or arbitrary writable directory is permitted.
func reviewDeliveryUnit(p Plan, r *ForwardUpgradeReview) error {
	if !r.Target.Build.ArtifactHostDelivery {
		if r.Source.Build.ArtifactHostDelivery {
			return errors.New("UPGRADE_ARTIFACT_DELIVERY_CAPABILITY_REGRESSION")
		}
		return nil
	}
	if err := installedDeliveryRoot(p, false); err != nil {
		return err
	}
	switch r.UnitSHA256 {
	case deliveryUnitSHA(p):
		return nil
	case legacyDeliveryUnitSHA(p):
		if r.Transition != "FORWARD" {
			return errors.New("UPGRADE_ARTIFACT_DELIVERY_UNIT_REVIEW_REQUIRED")
		}
		r.DeliveryUnitSHA256 = deliveryUnitSHA(p)
		return nil
	default:
		return errors.New("UPGRADE_ARTIFACT_DELIVERY_UNIT_UNVERIFIED")
	}
}

func deliveryUnitTransitionValid(p Plan, r ForwardUpgradeReview) bool {
	if r.DeliveryUnitSHA256 == "" {
		if r.Target.Build.ArtifactHostDelivery {
			return r.UnitSHA256 == deliveryUnitSHA(p)
		}
		return !r.Source.Build.ArtifactHostDelivery
	}
	return r.Target.Build.ArtifactHostDelivery && r.Transition == "FORWARD" &&
		r.UnitSHA256 == legacyDeliveryUnitSHA(p) && r.DeliveryUnitSHA256 == deliveryUnitSHA(p)
}

func targetDeliveryUnitSHA(r ForwardUpgradeReview) string {
	if r.DeliveryUnitSHA256 != "" {
		return r.DeliveryUnitSHA256
	}
	return r.UnitSHA256
}

func verifyDeliveryUnitLoaded(ctx context.Context, p Plan) error {
	uid, gid, err := ServiceIdentity(p)
	if err != nil {
		return err
	}
	present, err := inspectDeliveryDirectory(deliveryRoot, uid, gid)
	if err != nil {
		return err
	}
	if !present {
		return errors.New("ARTIFACT_DELIVERY_ROOT_UNVERIFIED")
	}

	present, err = inspectDeliveryDirectory(endpoint.HostSocketDir, uid, gid)
	if err != nil || !present {
		return errors.New("ENDPOINT_NAMESPACE_UNVERIFIED")
	}
	observed := diagnosticSystemd(ctx, serviceName, "LoadState", "FragmentPath", "NeedDaemonReload", "ReadWritePaths")
	if observed["LoadState"] != "loaded" || observed["FragmentPath"] != p.UnitPath || observed["NeedDaemonReload"] != "no" {
		return errors.New("ARTIFACT_DELIVERY_UNIT_UNVERIFIED")
	}
	paths := strings.Fields(observed["ReadWritePaths"])
	if len(paths) != 3 || paths[0] != p.StateDir || strings.TrimPrefix(paths[1], "-") != deliveryRoot || paths[2] != endpoint.HostSocketDir {
		return errors.New("ARTIFACT_DELIVERY_UNIT_UNVERIFIED")
	}
	return nil
}

func activateDeliveryUnit(ctx context.Context, p Plan, r ForwardUpgradeReceipt) error {
	if !r.Review.Target.Build.ArtifactHostDelivery {
		return nil
	}
	if err := installedDeliveryRoot(p, true); err != nil {
		return err
	}
	if r.Review.DeliveryUnitSHA256 != "" {
		if r.Phase != "ACTIVATING" || !deliveryUnitTransitionValid(p, r.Review) {
			return errors.New("UPGRADE_ARTIFACT_DELIVERY_UNIT_REVIEW_REQUIRED")
		}
		raw, _, err := diagnosticReadFile(p.UnitPath, 0, false, 65536)
		if err != nil {
			return err
		}
		switch diagnosticHash(raw) {
		case r.Review.UnitSHA256:
			if err = forwardAtomicWrite(p.UnitPath, []byte(unit(p)), 0644, 0, 0); err != nil {
				return err
			}
		case r.Review.DeliveryUnitSHA256:
			// Resume only the original exact target; never restore old bytes.
		default:
			return errors.New("UPGRADE_UNIT_DRIFT")
		}
		if err = forwardSystemctl(ctx, "daemon-reload"); err != nil {
			return err
		}
		if _, _, err = forwardArtifacts(p, r); err != nil {
			return err
		}
	}
	return verifyDeliveryUnitLoaded(ctx, p)
}
