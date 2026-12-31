package native

import (
	"os"
	"testing"
)

func TestParseDefaultRoutes(t *testing.T) {
	v4 := []byte("Iface\tDestination\tGateway\neth0\t00000000\t01001EAC\nenp0s3\t00001EAC\t00000000\n")
	got := parseIPv4DefaultRoutes(v4)
	if len(got) != 1 || got[0] != "eth0" {
		t.Fatalf("ipv4 default routes: %v", got)
	}
	v6 := []byte("00000000000000000000000000000000 00 00000000000000000000000000000000 00 00000000000000000000000000000000 00000000 00000000 00000000 00000001 eth0\n")
	got = parseIPv6DefaultRoutes(v6)
	if len(got) != 1 || got[0] != "eth0" {
		t.Fatalf("ipv6 default routes: %v", got)
	}
}

func TestObservedManagementParentsIncludesBridgeMembersAndDefaultRoute(t *testing.T) {
	readFile := func(path string) ([]byte, error) {
		switch path {
		case "/proc/net/route":
			return []byte("Iface Destination Gateway\neth0 00000000 01001EAC\n"), nil
		case "/proc/net/ipv6_route":
			return nil, os.ErrNotExist
		default:
			return nil, os.ErrNotExist
		}
	}
	readDir := func(path string) ([]os.DirEntry, error) {
		if path == "/sys/class/net/br0/brif" {
			return []os.DirEntry{fakeDirEntry("eno0")}, nil
		}
		return nil, os.ErrNotExist
	}
	blocked, err := observedManagementParents("br0", readFile, readDir)
	if err != nil {
		t.Fatal(err)
	}
	for _, name := range []string{"lo", "br0", "eno0", "eth0"} {
		if !blocked[name] {
			t.Fatalf("missing management parent %s in %v", name, blocked)
		}
	}
	if blocked["eno2"] {
		t.Fatal("spare parent blocked")
	}
}

type fakeDirEntry string

func (f fakeDirEntry) Name() string               { return string(f) }
func (f fakeDirEntry) IsDir() bool                { return false }
func (f fakeDirEntry) Type() os.FileMode          { return 0 }
func (f fakeDirEntry) Info() (os.FileInfo, error) { return nil, os.ErrNotExist }
