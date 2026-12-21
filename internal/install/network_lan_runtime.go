package install

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/netip"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
	"golang.org/x/sys/unix"
)

const lanRecordName = "lan-boundary.json"

type nativeLANRecord struct {
	Boundary                                    nativeLANBoundary
	UplinkMAC, HostSHA256, NativeReview, Digest string
}

func (r nativeLANRecord) digest() string {
	r.Digest = ""
	return nativePrepareStateDigest("lan-boundary-v1", r)
}

func (r nativeLANRecord) validate(host, project, bridge string) error {
	b := r.Boundary
	mac, err := net.ParseMAC(r.UplinkMAC)
	if err != nil || len(mac) != 6 || mac[0]&1 != 0 || mac.String() == "00:00:00:00:00:00" || r.HostSHA256 != host || !nativePeerGuardSHA256Valid(host) || !nativePeerGuardSHA256Valid(r.NativeReview) || r.Digest != r.digest() || b.Project != project || b.Owner.Name != bridge || len(b.Uplinks) != 1 || b.Owner.Group != 31415 || b.Uplinks[0].Group != 31416 {
		return errors.New("unverified LAN review or scope")
	}
	_, err = b.compileGuard(false)
	return err
}

const lanRecordTmpName = ".lan-boundary.json.tmp"

func (r nativeLANRecord) save(d *os.File) error {
	data, err := json.Marshal(r)
	if err != nil || len(data) >= 65536 {
		return errors.New("invalid LAN review size")
	}
	return nativeLANPublish(d, append(data, '\n'), nil)
}

// nativeLANPublish writes a complete synced inode, then publishes the final
// name without replacement. Crash leftovers may remain as the unpublished
// temp file; the final name is either absent or the complete approved record.
func nativeLANPublish(d *os.File, data []byte, fault func(string) error) error {
	fd := int(d.Fd())
	var final unix.Stat_t
	if err := unix.Fstatat(fd, lanRecordName, &final, unix.AT_SYMLINK_NOFOLLOW); err == nil {
		return os.ErrExist
	} else if !errors.Is(err, unix.ENOENT) {
		return err
	}
	if err := checkLANPartial(fd, data, true); err != nil {
		return err
	}
	n, err := unix.Openat(fd, lanRecordTmpName, unix.O_WRONLY|unix.O_CREAT|unix.O_EXCL|unix.O_NOFOLLOW|unix.O_CLOEXEC, 0600)
	if err != nil {
		return err
	}
	f := os.NewFile(uintptr(n), lanRecordTmpName)
	if err = nativeLANFault(fault, "after_create"); err != nil {
		return errors.Join(err, f.Close())
	}
	mid := len(data) / 2
	_, err = f.Write(data[:mid])
	if err == nil {
		err = nativeLANFault(fault, "during_write")
	}
	if err == nil {
		_, err = f.Write(data[mid:])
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
	if err = unix.Renameat2(fd, lanRecordTmpName, fd, lanRecordName, unix.RENAME_NOREPLACE); err != nil {
		return err
	}
	if err = nativeLANFault(fault, "after_publish"); err != nil {
		return err
	}
	return d.Sync()
}

// Residue outside an active conversion is unverified external state, not a
// panic and not an adoptable file.
func lanJournalTmpSeal(ctx context.Context, dir string) error {
	migration := lanConversion(ctx)
	if migration == nil {
		return errors.New("UPGRADE_EXTERNAL_STATE_UNVERIFIED")
	}
	return migration.verifyPartial(dir)
}

// The seal may project away only a prefix of this exact approved record.
func (m *lanMigrationState) verifyPartial(dir string) error {
	if m == nil || m.down || m.phase != "ACTIVATING" {
		return errors.New("unexpected LAN publication outside forward activation")
	}
	d, err := os.Open(dir)
	if err != nil {
		return err
	}
	defer d.Close()
	fd := int(d.Fd())
	var st unix.Stat_t
	if err = unix.Fstatat(fd, lanRecordName, &st, unix.AT_SYMLINK_NOFOLLOW); !errors.Is(err, unix.ENOENT) {
		return errors.New("ambiguous LAN publication")
	}
	data, err := json.Marshal(m.record)
	if err != nil {
		return err
	}
	return checkLANPartial(fd, append(data, '\n'), false)
}

func checkLANPartial(fd int, data []byte, remove bool) error {
	var st unix.Stat_t
	err := unix.Fstatat(fd, lanRecordTmpName, &st, unix.AT_SYMLINK_NOFOLLOW)
	if remove && errors.Is(err, unix.ENOENT) {
		return nil
	}
	if err != nil {
		return err
	}
	var dir unix.Stat_t
	if err = unix.Fstat(fd, &dir); err != nil {
		return err
	}
	if st.Uid != dir.Uid || st.Nlink != 1 || st.Mode&unix.S_IFMT != unix.S_IFREG || st.Mode&07777 != 0600 || st.Size > 65536 {
		return errors.New("untrusted unpublished LAN review")
	}
	n, err := unix.Openat(fd, lanRecordTmpName, unix.O_RDONLY|unix.O_NOFOLLOW|unix.O_NONBLOCK|unix.O_CLOEXEC, 0)
	if err != nil {
		return err
	}
	f := os.NewFile(uintptr(n), lanRecordTmpName)
	defer f.Close()
	var seen unix.Stat_t
	if err = unix.Fstat(n, &seen); err != nil || seen.Dev != st.Dev || seen.Ino != st.Ino {
		return errors.New("LAN publication identity changed")
	}
	raw, err := io.ReadAll(io.LimitReader(f, 65537))
	if err != nil || int64(len(raw)) != st.Size || !bytes.HasPrefix(data, raw) {
		return errors.New("unrelated LAN publication")
	}
	if !remove {
		return nil
	}
	return unix.Unlinkat(fd, lanRecordTmpName, 0)
}

func nativeLANFault(fault func(string) error, step string) error {
	if fault == nil {
		return nil
	}
	return fault(step)
}

func nativeLANLoad(project, bridge string) (nativeLANRecord, error) {
	var r nativeLANRecord
	host, err := migrationHostDigest()
	if err != nil {
		return r, err
	}
	d, err := nativePeerFreshJournalOpenAt(nativePeerFreshJournalDir, 0)
	if err != nil {
		return r, err
	}
	defer d.Close()
	fd, err := unix.Openat(int(d.Fd()), lanRecordName, unix.O_RDONLY|unix.O_NONBLOCK|unix.O_NOFOLLOW|unix.O_CLOEXEC, 0)
	if err != nil {
		return r, fmt.Errorf("LAN baseline required (use reviewed migration for v1.7.1): %w", err)
	}
	f := os.NewFile(uintptr(fd), lanRecordName)
	defer f.Close()
	st, err := f.Stat()
	if err != nil {
		return r, err
	}
	sys, ok := st.Sys().(*syscall.Stat_t)
	if !ok || sys.Uid != 0 || sys.Nlink != 1 || st.Mode() != 0600 || st.Size() > 65536 {
		return r, errors.New("untrusted LAN review file")
	}
	data, err := io.ReadAll(io.LimitReader(f, 65537))
	if err != nil || json.Unmarshal(data, &r) != nil {
		return r, errors.New("invalid LAN review")
	}
	canonical, err := json.Marshal(r)
	if err != nil || !bytes.Equal(data, append(canonical, '\n')) {
		return r, errors.New("noncanonical LAN review")
	}
	return r, r.validate(host, project, bridge)
}

var errLANBridgeNotEmpty = errors.New("unverified empty LAN bridge")

func nativeLANPorts(ctx context.Context, bridge string, owned []api.Instance) error {
	if len(owned) == 0 {
		entries, err := os.ReadDir(filepath.Join("/sys/class/net", bridge, "brif"))
		if err != nil {
			return err
		}
		if len(entries) != 0 {
			return errLANBridgeNotEmpty
		}
		return ctx.Err()
	}
	claims := make([]native.PeerACLBox, 0, len(owned))
	observed := map[string]NativePeerGuardObservedOwner{}
	for i := range owned {
		inst := &owned[i]
		claims = append(claims, native.PeerACLBox{Name: inst.Name, UUID: inst.Config["volatile.uuid"]})
		observed[inst.Name] = NativePeerGuardObservedOwner{Instance: inst}
	}
	return nativePeerGuardKernelPortsExact(ctx, bridge, claims, observed)
}

func nativeLANGroup(name string) (uint32, error) {
	data, err := os.ReadFile(filepath.Join("/sys/class/net", name, "netdev_group"))
	if err != nil {
		return 0, err
	}
	g, err := strconv.ParseUint(strings.TrimSpace(string(data)), 10, 32)
	return uint32(g), err
}

// Read only local links. Do not enumerate foreign Incus projects or their NICs.
// Rebinding indexes is allowed only behind the pre-Incus boot fence.
func (r nativeLANRecord) live(rebind bool) (nativeLANBoundary, error) {
	b := r.Boundary
	b.Uplinks = append([]nativeLANLink(nil), b.Uplinks...)
	links, err := net.Interfaces()
	if err != nil {
		return b, err
	}
	for _, l := range links {
		g, err := nativeLANGroup(l.Name)
		if err != nil {
			return b, err
		}
		if g == b.Owner.Group && l.Name != b.Owner.Name || g == b.Uplinks[0].Group && l.Name != b.Uplinks[0].Name {
			return b, errors.New("LAN group already used by another interface")
		}
	}
	for _, link := range []*nativeLANLink{&b.Owner, &b.Uplinks[0]} {
		nic, err := net.InterfaceByName(link.Name)
		if err != nil || (!rebind && nic.Index != link.Index) || (link == &b.Uplinks[0] && nic.HardwareAddr.String() != r.UplinkMAC) {
			return b, fmt.Errorf("LAN interface identity changed: %s", link.Name)
		}
		if _, err = os.Lstat(filepath.Join("/sys/class/net", link.Name, "master")); !os.IsNotExist(err) {
			return b, errors.New("unexpected LAN master")
		}
		g, err := nativeLANGroup(link.Name)
		if err != nil || g != link.Group && !(rebind && g == 0) {
			return b, errors.New("LAN group drift")
		}
		link.Index = nic.Index
	}
	// Rebinding permits a new ifindex after reboot, never a new bridge
	// impersonating the reviewed uplink with the same name and MAC.
	if _, err := os.Lstat(filepath.Join("/sys/class/net", b.Uplinks[0].Name, "bridge")); !os.IsNotExist(err) {
		return b, errors.New("a bridge cannot be a LAN exit")
	}
	br := filepath.Join("/sys/class/net", b.Owner.Name, "bridge")
	if s, err := os.Stat(br); err != nil || !s.IsDir() {
		return b, errors.New("missing managed LAN bridge")
	}
	for _, k := range []string{"iptables", "ip6tables"} {
		for _, path := range []string{filepath.Join(br, "nf_call_"+k), "/proc/sys/net/bridge/bridge-nf-call-" + k} {
			data, err := os.ReadFile(path)
			if os.IsNotExist(err) {
				continue
			}
			if err != nil || strings.TrimSpace(string(data)) != "0" {
				return b, errors.New("LAN requires bridge netfilter passthrough disabled")
			}
		}
	}
	nic, err := net.InterfaceByName(b.Owner.Name)
	if err != nil {
		return b, err
	}
	addrs, err := nic.Addrs()
	if err != nil {
		return b, err
	}
	seen := map[string]bool{}
	for _, a := range addrs {
		p, e := netip.ParsePrefix(a.String())
		if e != nil {
			return b, e
		}
		if p.Addr().IsLinkLocalUnicast() {
			continue
		}
		seen[a.String()] = true
	}
	if len(seen) != 2 || !seen[b.Gateway4.String()] || !seen[b.Gateway6.String()] {
		return b, errors.New("LAN gateway addresses changed")
	}
	return b, nil
}

func nativeLANReady(ctx context.Context, project, bridge string) (*nativeLANBoundary, error) {
	r, err := nativeLANLoad(project, bridge)
	if err != nil {
		return nil, err
	}
	return r.ready(ctx)
}

func (r nativeLANRecord) ready(ctx context.Context) (*nativeLANBoundary, error) {
	b, err := r.live(true)
	if err != nil {
		return nil, err
	}
	if _, err = b.verifyActive(ctx, r); err != nil {
		return nil, err
	}
	return &b, nil
}

func nativeLANCurrentACL(ctx context.Context, t NativePrepareTarget, nw *api.Network, active, revoked []state.PeerGrantBinding, subject NativePeerACLSubject) (api.NetworkACLsPost, error) {
	b, err := nativeLANReady(ctx, t.Project, t.Network)
	if err != nil {
		return api.NetworkACLsPost{}, err
	}
	return nativeScopedBoundaryACL(b, t, nw, active, revoked, subject)
}
