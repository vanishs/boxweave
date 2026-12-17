package install

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/netip"
	"os"
	"os/exec"
	"slices"
	"strings"
	"time"
)

// nativeLANHostInventory is a local, relative-to-this-controller kernel
// observation. Raw routing and rule objects are retained for subsequent
// semantic review; this type is deliberately NOT a guard admission proof.
type nativeLANHostInventory struct {
	Links                                      []nativeLANLink
	Addresses                                  []nativeLANHostAddress
	Routes4, Routes6, Rules4, Rules6, Nexthops []json.RawMessage
	BridgeNetfilter                            string
}

type nativeLANLink struct {
	Index       int    `json:"ifindex"`
	Name        string `json:"ifname"`
	Group       string `json:"group"`
	Master      string `json:"master"`
	LinkIndex   int    `json:"link_index"`
	LinkNetNSID *int   `json:"link_netnsid"`
	LinkType    string `json:"link_type"`
	Address     string `json:"address"`
	LinkInfo    struct {
		Kind      string `json:"info_kind"`
		SlaveKind string `json:"info_slave_kind"`
		Data      struct {
			NFCallIPv4 *int `json:"nf_call_iptables"`
			NFCallIPv6 *int `json:"nf_call_ip6tables"`
		} `json:"info_data"`
	} `json:"linkinfo"`
}

type nativeLANHostAddress struct {
	Interface    int
	Address      netip.Addr
	PrefixLength int
	Scope        string
}

type nativeLANAddressLink struct {
	Index int    `json:"ifindex"`
	Name  string `json:"ifname"`
	Info  []struct {
		Family       string `json:"family"`
		Local        string `json:"local"`
		PrefixLength int    `json:"prefixlen"`
		Scope        string `json:"scope"`
	} `json:"addr_info"`
}

const nativeLANMaxIPJSON = 4 << 20

type nativeLANBoundedOutput struct{ buf bytes.Buffer }

func (b *nativeLANBoundedOutput) Write(p []byte) (int, error) {
	if len(p) > nativeLANMaxIPJSON-b.buf.Len() {
		return 0, errors.New("kernel LAN observation exceeds bound")
	}
	return b.buf.Write(p)
}

// Fixed, read-only commands, no caller-selected argv, shell, PATH lookup
// or mutation. Capture all routing tables and selectors, not just main.
// Multiple dumps are not atomic; drift across these reads and installation
// is a separate fail-closed transaction/guard requirement.
func nativeLANHostSnapshot(ctx context.Context) (nativeLANHostInventory, error) {
	var zero nativeLANHostInventory
	if lanObserveCountsEnabled() {
		lanObserveHostSnapshots.Add(1)
	}
	if os.Geteuid() != 0 {
		return zero, errors.New("kernel LAN inventory requires local root")
	}
	ctx, cancel := context.WithTimeout(ctx, 15*time.Second)
	defer cancel()
	commands := [][]string{
		{"-j", "-d", "link", "show"},
		{"-j", "address", "show"},
		{"-j", "-4", "route", "show", "table", "all"},
		{"-j", "-6", "route", "show", "table", "all"},
		{"-j", "-4", "rule", "show"},
		{"-j", "-6", "rule", "show"},
		{"-j", "nexthop", "show"},
	}
	var dumps [7][]byte
	for i, args := range commands {
		cmd := exec.CommandContext(ctx, "/usr/sbin/ip", args...)
		cmd.Env = []string{"LC_ALL=C"}
		var output nativeLANBoundedOutput
		cmd.Stdout = &output
		if err := cmd.Run(); err != nil {
			return zero, fmt.Errorf("kernel LAN dump %d unavailable: %w", i, err)
		}
		dumps[i] = output.buf.Bytes()
	}
	out, err := nativeLANHostFromDumps(dumps)
	if err != nil {
		return zero, err
	}
	out.BridgeNetfilter, err = nativeLANBridgeNetfilterState()
	if err != nil {
		return zero, err
	}
	return out, nil
}

// Both sysctls are absent if br_netfilter is not available in this
// namespace. Partial/unknown observations refuse; enabled mode can
// send direct L2 Peer traffic through the routed inet guard.
func nativeLANBridgeNetfilterState() (string, error) {
	var values [2]string
	for i, path := range []string{"/proc/sys/net/bridge/bridge-nf-call-iptables", "/proc/sys/net/bridge/bridge-nf-call-ip6tables"} {
		raw, err := os.ReadFile(path)
		if errors.Is(err, os.ErrNotExist) {
			values[i] = "absent"
			continue
		}
		if err != nil || len(raw) > 16 {
			return "", errors.New("unverified bridge netfilter sysctl")
		}
		values[i] = strings.TrimSpace(string(raw))
		if values[i] != "0" && values[i] != "1" {
			return "", errors.New("unrecognized bridge netfilter sysctl")
		}
	}
	if values[0] == "absent" && values[1] == "absent" {
		return "absent", nil
	}
	if values[0] == "absent" || values[1] == "absent" {
		return "", errors.New("partial bridge netfilter observation")
	}
	if values[0] == "1" || values[1] == "1" {
		return "enabled", nil
	}
	return "disabled", nil
}

func nativeLANDecodeArray[T any](raw []byte) ([]T, error) {
	var data []T
	if len(raw) > nativeLANMaxIPJSON || json.Unmarshal(raw, &data) != nil || data == nil || len(data) > 16384 {
		return nil, errors.New("missing, malformed or unbounded kernel LAN array")
	}
	return data, nil
}

func nativeLANHostFromDumps(dumps [7][]byte) (nativeLANHostInventory, error) {
	var zero nativeLANHostInventory
	var out nativeLANHostInventory
	var err error
	out.Links, err = nativeLANDecodeArray[nativeLANLink](dumps[0])
	if err != nil || len(out.Links) == 0 {
		return zero, errors.New("kernel link identities unavailable")
	}
	byName := map[string]int{}
	byIndex := map[int]string{}
	for _, link := range out.Links {
		if link.Index <= 0 || link.Name == "" || byName[link.Name] != 0 || byIndex[link.Index] != "" {
			return zero, errors.New("ambiguous kernel link identity")
		}
		byName[link.Name], byIndex[link.Index] = link.Index, link.Name
	}
	for _, link := range out.Links {
		if link.Master != "" && (byName[link.Master] == 0 || link.Master == link.Name) {
			return zero, errors.New("unresolved kernel link master")
		}
		// A peer can reside outside this network namespace (e.g. inner
		// Box uplink). Its identity must not be confused with a local link.
		if link.LinkIndex != 0 && link.LinkNetNSID == nil && byIndex[link.LinkIndex] == "" {
			return zero, errors.New("unresolved local lower/peer link")
		}
	}
	addressLinks, err := nativeLANDecodeArray[nativeLANAddressLink](dumps[1])
	if err != nil || len(addressLinks) != len(out.Links) {
		return zero, errors.New("address and link observations differ")
	}
	seen := map[int]bool{}
	for _, link := range addressLinks {
		if link.Index <= 0 || byName[link.Name] != link.Index || seen[link.Index] {
			return zero, errors.New("address dump link identity drift")
		}
		seen[link.Index] = true
		for _, info := range link.Info {
			a, err := netip.ParseAddr(info.Local)
			if err != nil || a.Is4In6() || a.Zone() != "" || info.PrefixLength < 0 || info.PrefixLength > a.BitLen() ||
				(a.Is4() && info.Family != "inet") || (a.Is6() && info.Family != "inet6") || info.Scope == "" {
				return zero, errors.New("unverified local host address")
			}
			out.Addresses = append(out.Addresses, nativeLANHostAddress{link.Index, a, info.PrefixLength, info.Scope})
		}
	}
	destinations := []*[]json.RawMessage{&out.Routes4, &out.Routes6, &out.Rules4, &out.Rules6, &out.Nexthops}
	for i, dest := range destinations {
		*dest, err = nativeLANDecodeArray[json.RawMessage](dumps[i+2])
		if err != nil {
			return zero, err
		}
		for _, raw := range *dest {
			var object map[string]json.RawMessage
			if json.Unmarshal(raw, &object) != nil || len(object) == 0 {
				return zero, errors.New("unverified kernel route/rule/nexthop object")
			}
			// Retain unknown attributes rather than silently losing route
			// semantics (policy selectors, multipath, nhid, encap, etc.).
			// The later guard admission must understand or refuse these.
			for _, key := range []string{"dev", "iif", "oif"} {
				if value, ok := object[key]; ok {
					var name string
					if json.Unmarshal(value, &name) != nil || byName[name] == 0 {
						return zero, errors.New("unresolved route/rule/nexthop interface")
					}
				}
			}
		}
	}
	slices.SortFunc(out.Links, func(a, b nativeLANLink) int { return a.Index - b.Index })
	slices.SortFunc(out.Addresses, func(a, b nativeLANHostAddress) int {
		if a.Interface != b.Interface {
			return a.Interface - b.Interface
		}
		if c := a.Address.Compare(b.Address); c != 0 {
			return c
		}
		return a.PrefixLength - b.PrefixLength
	})
	return out, nil
}
