package endpoint

import (
	"errors"
	"strings"
	"testing"
)

const id = "0123456789abcdef0123456789abcdef"

func TestEndpointPairMatrix(t *testing.T) {
	unix, err := ManagedUnixListener(id)
	if err != nil {
		t.Fatal(err)
	}
	for _, l := range []Endpoint{{Type: TCP, Address: "127.0.0.1", Port: 1234}, {Type: UDP, Address: "::1", Port: 1234}, unix} {
		for _, c := range []Endpoint{{Type: TCP, Address: "127.0.0.1", Port: 4567}, {Type: UDP, Address: "127.0.0.1", Port: 4567}, {Type: Unix, Path: "/run/app.sock"}, {Type: Unix, Path: "@app"}} {
			p := Pair{Listen: l, Connect: c}
			err := p.Validate(id)
			if l.Type == UDP && c.Type != UDP {
				if !errors.Is(err, ErrUnsupportedPair) {
					t.Fatalf("%+v: %v", p, err)
				}
			} else if err != nil {
				t.Fatalf("%+v: %v", p, err)
			}
		}
	}
}
func TestEndpointInvalidShapesAndPaths(t *testing.T) {
	unix, _ := ManagedUnixListener(id)
	for _, e := range []Endpoint{
		{Type: Unix, Path: "/tmp/host.sock"},
		{Type: Unix, Path: "@host"},
		{Type: Unix, Path: unix.Path, Port: 1},
		{Type: Unix, Path: unix.Path, Address: "127.0.0.1"},
		{Type: TCP, Address: "127.0.0.2", Port: 12},
		{Type: TCP, Address: "::ffff:127.0.0.1", Port: 12},
		{Type: TCP, Address: "224.0.0.1", Port: 12},
		{Type: UDP, Address: "fe80::1", Port: 12},
		{Type: TCP, Address: "127.0.0.1", Port: 65536},
		{Type: UDP, Address: "127.0.0.1", Port: 0},
		{Type: TCP, Address: "127.0.0.1", Port: 1, Path: "/tmp/x"},
	} {
		if e.ValidateListen(id) == nil {
			t.Fatalf("accepted listener %+v", e)
		}
	}
	if _, err := ManagedUnixListener("../escape"); err == nil {
		t.Fatal("accepted invalid ID")
	}
	if unix.ValidateListen(strings.Repeat("f", 32)) == nil {
		t.Fatal("accepted wrong listener identity")
	}
	for _, e := range []Endpoint{
		{Type: Unix, Path: "relative"},
		{Type: Unix, Path: "/"},
		{Type: Unix, Path: "@"},
		{Type: Unix, Path: "/run/../tmp/socket"},
		{Type: Unix, Path: "/run//socket"},
		{Type: Unix, Path: "/run/socket/"},
		{Type: Unix, Path: "/run/so\x00cket"},
		{Type: Unix, Path: "/run/so\ncket"},
		{Type: Unix, Path: "/" + strings.Repeat("é", 54)},
		{Type: Unix, Path: "/run/socket", Port: 1},
		{Type: Unix, Path: "/run/socket", Address: "127.0.0.1"},
		{Type: TCP, Address: "10.0.0.2", Port: 1234},
		{Type: TCP, Address: "::1", Port: 1234},
		{Type: UDP, Address: "127.0.0.1", Port: -1},
	} {
		if e.ValidateConnect() == nil {
			t.Fatalf("accepted target %+v", e)
		}
	}
	if err := (Endpoint{Type: Unix, Path: "/" + strings.Repeat("x", 106)}).ValidateConnect(); err != nil {
		t.Fatal(err)
	}
}
