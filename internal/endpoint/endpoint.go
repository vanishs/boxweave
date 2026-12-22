// Package endpoint defines the layer-relative instance proxy contract.
// It performs no native or filesystem mutations.
package endpoint

import (
	"errors"
	"net"
	"path"
	"strconv"
	"strings"
	"unicode"
	"unicode/utf8"
)

type Kind string

const (
	TCP  Kind = "tcp"
	UDP  Kind = "udp"
	Unix Kind = "unix"
	// HostSocketDir is the fixed Layout v2 publication namespace.
	HostSocketDir = "/var/lib/boxweave/endpoints"
	// Linux sockaddr_un.sun_path reserves one byte for the terminator
	// (pathname) or leading NUL (abstract). Abstract API names include @.
	MaxSocketPathBytes = 107
)

var (
	ErrInvalid         = errors.New("invalid endpoint")
	ErrUnsupportedPair = errors.New("UDP listener requires a UDP target")
)

// Endpoint is one tagged union. Network endpoints carry address and port;
// Unix stream endpoints carry only a pathname or explicit guest abstract name.
type Endpoint struct {
	Type    Kind   `json:"type"`
	Address string `json:"address,omitempty"`
	Port    int    `json:"port,omitempty"`
	Path    string `json:"path,omitempty"`
}

type Pair struct {
	Listen  Endpoint `json:"listen"`
	Connect Endpoint `json:"connect"`
}

func validID(id string) bool {
	return len(id) == 32 && strings.IndexFunc(id, func(r rune) bool {
		return !strings.ContainsRune("0123456789abcdef", r)
	}) == -1
}

// ManagedUnixListener derives the only allowable Host pathname from an
// original Forward ID. No caller-chosen Host path is interpreted here.
func ManagedUnixListener(id string) (Endpoint, error) {
	if !validID(id) {
		return Endpoint{}, ErrInvalid
	}
	return Endpoint{Type: Unix, Path: HostSocketDir + "/" + id + ".sock"}, nil
}

func (e Endpoint) network() bool { return e.Type == TCP || e.Type == UDP }

func (e Endpoint) networkShape() bool {
	return e.network() && e.Path == "" && e.Port >= 1 && e.Port <= 65535
}

func validGuestSocket(s string) bool {
	if len(s) < 2 || len(s) > MaxSocketPathBytes || !utf8.ValidString(s) ||
		strings.IndexFunc(s, unicode.IsControl) >= 0 {
		return false
	}
	if strings.HasPrefix(s, "@") {
		return true
	}
	return strings.HasPrefix(s, "/") && path.Clean(s) == s
}

func (e Endpoint) ValidateListen(id string) error {
	if e.Type == Unix {
		want, err := ManagedUnixListener(id)
		if err != nil || e != want {
			return ErrInvalid
		}
		return nil
	}
	if !e.networkShape() {
		return ErrInvalid
	}
	ip := net.ParseIP(e.Address)
	if ip == nil || ip.String() != e.Address || ip.IsMulticast() ||
		ip.IsLinkLocalUnicast() || ip.Equal(net.IPv4bcast) ||
		(ip.IsLoopback() && e.Address != "127.0.0.1" && e.Address != "::1") {
		return ErrInvalid
	}
	return nil
}

func (e Endpoint) ValidateConnect() error {
	if e.Type == Unix {
		if e.Address != "" || e.Port != 0 || !validGuestSocket(e.Path) {
			return ErrInvalid
		}
		return nil
	}
	if !e.networkShape() || e.Address != "127.0.0.1" {
		return ErrInvalid
	}
	return nil
}

// Validate is structural, not exposure approval or proof of reachability.
// Incus 7.7 rejects UDP listeners with non-UDP targets. Stream to datagram
// pairs do not imply message-boundary preservation.
func (p Pair) Validate(id string) error {
	if err := p.Listen.ValidateListen(id); err != nil {
		return err
	}
	if err := p.Connect.ValidateConnect(); err != nil {
		return err
	}
	if p.Listen.Type == UDP && p.Connect.Type != UDP {
		return ErrUnsupportedPair
	}
	return nil
}

// NetworkPair is the transitional in-process TCP/UDP adapter used by the
// unchanged Port Forward entrypoint until P2–P6 switch to the typed contract.
// No historical database compatibility is implied.
func NetworkPair(protocol, hostBind string, hostPort, guestPort int) Pair {
	return Pair{Listen: Endpoint{Type: Kind(protocol), Address: hostBind, Port: hostPort},
		Connect: Endpoint{Type: Kind(protocol), Address: "127.0.0.1", Port: guestPort}}
}

func (p Pair) SameNetworkKind() bool {
	return p.Listen.network() && p.Listen.Type == p.Connect.Type
}

// ResolveRequest derives a server-owned pathname from the admitted original
// ID. An input Unix listen endpoint must contain only its type.
func ResolveRequest(id string, p Pair) (Pair, error) {
	if !validID(id) {
		return Pair{}, ErrInvalid
	}
	if p.Listen.Type == Unix {
		if p.Listen != (Endpoint{Type: Unix}) {
			return Pair{}, ErrInvalid
		}
		var err error
		p.Listen, err = ManagedUnixListener(id)
		if err != nil {
			return Pair{}, err
		}
	}
	if err := p.Validate(id); err != nil {
		return Pair{}, err
	}
	return p, nil
}

func (p Pair) ListenerKey(id string) (string, error) {
	if err := p.Validate(id); err != nil {
		return "", err
	}
	if p.Listen.Type == Unix {
		return "listener:unix:" + id, nil
	}
	// Exact legacy key encoding; bounded canonical IP and numeric port.
	return "listener:" + string(p.Listen.Type) + ":" + p.Listen.Address + ":" + strconv.Itoa(p.Listen.Port), nil
}

// PowerRetainable narrows a validated pair to loopback network endpoints.
// External publication and Unix socket identities require separate review.
func (p Pair) PowerRetainable() bool {
	return p.Listen.network() && p.Connect.network() &&
		(p.Listen.Address == "127.0.0.1" || p.Listen.Address == "::1") &&
		p.Connect.Address == "127.0.0.1"
}
