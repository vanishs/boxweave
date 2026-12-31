package native

import (
	"os"
	"strings"
	"syscall"
	"testing"
)

const routeFixture = "Iface Destination Gateway Flags RefCnt Use Metric Mask MTU Window IRTT\neth0 00000000 01001EAC 0003 0 0 0 00000000 0 0 0\n"
const route6Fixture = "00000000000000000000000000000000 00 00000000000000000000000000000000 00 00000000000000000000000000000000 00000000 00000000 00000000 00000001 wan6\n"

func TestManagementTopology(t *testing.T) {
	for _, fault := range []string{"", "ipv6", "directory", "member", "scan", "malformed"} {
		read := func(p string) ([]byte, error) {
			if p == "/proc/net/route" {
				if fault == "scan" {
					return []byte(routeFixture + strings.Repeat("a", 70000)), nil
				}
				return []byte(routeFixture), nil
			}
			if fault == "ipv6" {
				return nil, os.ErrPermission
			}
			if fault == "malformed" {
				return []byte("truncated"), nil
			}
			return []byte(route6Fixture), nil
		}
		dir := func(p string) ([]os.DirEntry, error) {
			switch p {
			case "/sys/class/net/eth0":
				return []os.DirEntry{fakeDirEntry("brif")}, nil
			case "/sys/class/net/eth0/brif":
				if fault == "member" {
					return nil, os.ErrPermission
				}
				return []os.DirEntry{fakeDirEntry("bond")}, nil
			case "/sys/class/net/bond":
				if fault == "directory" {
					return nil, os.ErrNotExist
				}
				return []os.DirEntry{fakeDirEntry("lower_eno1")}, nil
			}
			return nil, nil
		}
		blocked, e := observedManagementParents("br0", read, dir)
		if fault != "" {
			if e == nil {
				t.Fatal(fault)
			}
			continue
		}
		for _, name := range []string{"lo", "br0", "eth0", "wan6", "bond", "eno1"} {
			if e != nil || !blocked[name] || blocked["eno2"] {
				t.Fatal(name, e, blocked)
			}
		}
	}
}

func TestSourceEvidence(t *testing.T) {
	d := map[string]string{"type": "unix-char", "source": "/dev/test"}
	var st syscall.Stat_t
	var err error
	stat := func(_ string, out *syscall.Stat_t) error { *out = st; return err }
	if _, e := sourceID(d, stat); e == nil {
		t.Fatal("non-device")
	}
	st.Mode = syscall.S_IFCHR
	st.Rdev = 123
	if id, e := sourceID(d, stat); e != nil || id != 123 {
		t.Fatal(id, e)
	}
	err = os.ErrNotExist
	if _, e := sourceID(d, stat); e == nil {
		t.Fatal("required")
	}
	d["required"] = "false"
	if id, e := sourceID(d, stat); e != nil || id != 0 {
		t.Fatal(id, e)
	}
	err = os.ErrPermission
	if _, e := sourceID(d, stat); e == nil {
		t.Fatal("permission")
	}
	d["type"] = "unix-block"
	err = nil
	if _, e := sourceID(d, stat); e != errDeviceObservation {
		t.Fatal("accepted character node as block")
	}
	st.Mode = syscall.S_IFBLK
	if id, e := sourceID(d, stat); e != nil || id != 123 {
		t.Fatal(id, e)
	}
	d["type"] = "unix-char"
	if _, e := sourceID(d, stat); e != errDeviceObservation {
		t.Fatal(e)
	}
}

type fakeDirEntry string

func (f fakeDirEntry) Name() string               { return string(f) }
func (f fakeDirEntry) IsDir() bool                { return false }
func (f fakeDirEntry) Type() os.FileMode          { return 0 }
func (f fakeDirEntry) Info() (os.FileInfo, error) { return nil, os.ErrNotExist }
