package install

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/netip"
	"os"
	"os/exec"
	"reflect"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"time"

	"github.com/vanishs/boxweave/internal/lanpolicy"
)

var nativeLANRouteGuardTable = regexp.MustCompile(`^bw_lan_[0-9a-f]{16}$`)

type nativeLANKernelChain struct {
	Name  string
	Hook  string
	Rules [][]any
}

type nativeLANKernelIndex struct {
	Name  string
	Index int
}

type nativeLANKernelExpected struct {
	Chains     []nativeLANKernelChain
	Interfaces []nativeLANKernelIndex
}

func nativeLANRouteGuardDigest(p nativeLANRouteGuardPlan) string {
	sum := sha256.Sum256([]byte("boxweave/lan-route-guard/v1/candidate\n" + p.Table + "\n" + p.Ruleset + "\n" + p.ExpectedKernelJSON))
	return hex.EncodeToString(sum[:])
}

func nativeLANKernelSet(v ...any) any { return map[string]any{"set": v} }
func nativeLANKernelMeta(key string, value any, op string) any {
	return nativePeerGuardMatch(map[string]any{"meta": map[string]any{"key": key}}, value, op)
}
func nativeLANKernelCT(key string, value any, op string) any {
	return nativePeerGuardMatch(map[string]any{"ct": map[string]any{"key": key}}, value, op)
}
func nativeLANKernelPayload(proto, field string, value any, op string) any {
	return nativePeerGuardMatch(nativePeerGuardPayload(proto, field), value, op)
}
func nativeLANKernelDrop(expr ...any) []any {
	return append(expr, map[string]any{"counter": map[string]any{"packets": 0, "bytes": 0}}, map[string]any{"drop": nil})
}
func nativeLANKernelAccept(expr ...any) []any { return append(expr, map[string]any{"accept": nil}) }
func nativeLANKernelJump(expr any, target string) []any {
	return []any{expr, map[string]any{"jump": map[string]any{"target": target}}}
}
func nativeLANKernelPrefix(p netip.Prefix) any {
	if p.Bits() == p.Addr().BitLen() {
		return p.Addr().String()
	}
	return nativePeerGuardPrefix(p)
}

// nft interval sets merge adjacent prefixes. Generate the expected canonical
// prefix form from the reviewed policy, not from observed output. Other
// interval encodings fail closed until independently modeled.
func nativeLANKernelPrefixSet(prefixes []netip.Prefix) any {
	m := map[netip.Prefix]bool{}
	for _, p := range prefixes {
		m[p] = true
	}
	for {
		changed := false
		for p := range m {
			if p.Bits() == 0 {
				continue
			}
			parent := netip.PrefixFrom(p.Addr(), p.Bits()-1).Masked()
			raw := p.Addr().AsSlice()
			bit := p.Bits() - 1
			raw[bit/8] ^= 1 << uint(7-bit%8)
			a, _ := netip.AddrFromSlice(raw)
			sibling := netip.PrefixFrom(a, p.Bits())
			if m[sibling] {
				delete(m, p)
				delete(m, sibling)
				m[parent] = true
				changed = true
				break
			}
		}
		if !changed {
			break
		}
	}
	sorted := make([]netip.Prefix, 0, len(m))
	for p := range m {
		sorted = append(sorted, p)
	}
	slices.SortFunc(sorted, func(a, b netip.Prefix) int { return a.Addr().Compare(b.Addr()) })
	values := make([]any, 0, len(sorted))
	for _, v := range sorted {
		values = append(values, nativeLANKernelPrefix(v))
	}
	return nativeLANKernelSet(values...)
}

// Independently construct the nft JSON ABI expectation from reviewed topology
// and policy, not from the compiler's textual rules or nft's own parser.
func nativeLANExpectedKernel(top nativeLANBoundary, policy lanpolicy.Policy, groups map[string]uint32, own4, own6, gw4, gw6 string) (string, error) {
	p4, p6 := netip.MustParsePrefix(own4), netip.MustParsePrefix(own6)
	owner := top.Owner.Name
	ownerGroup := groups[owner]
	e := nativeLANKernelExpected{
		Interfaces: []nativeLANKernelIndex{{owner, top.Owner.Index}, {"lo", 1}},
		Chains: []nativeLANKernelChain{
			{Name: "route_forward", Hook: "forward", Rules: [][]any{
				nativeLANKernelJump(nativeLANKernelMeta("iif", owner, "=="), "from_owner"),
				nativeLANKernelJump(nativeLANKernelMeta("iifname", owner, "=="), "from_owner"),
				nativeLANKernelJump(nativeLANKernelMeta("iifgroup", ownerGroup, "=="), "from_owner"),
				nativeLANKernelJump(nativeLANKernelMeta("oif", owner, "=="), "to_owner"),
				nativeLANKernelJump(nativeLANKernelMeta("oifname", owner, "=="), "to_owner"),
				nativeLANKernelJump(nativeLANKernelMeta("oifgroup", ownerGroup, "=="), "to_owner"),
				nativeLANKernelJump(nativeLANKernelPayload("ip", "saddr", nativeLANKernelPrefix(p4), "=="), "from_owner"),
				nativeLANKernelJump(nativeLANKernelPayload("ip6", "saddr", nativeLANKernelPrefix(p6), "=="), "from_owner"),
				nativeLANKernelJump(nativeLANKernelPayload("ip", "daddr", nativeLANKernelPrefix(p4), "=="), "to_owner"),
				nativeLANKernelJump(nativeLANKernelPayload("ip6", "daddr", nativeLANKernelPrefix(p6), "=="), "to_owner"),
			}},
			{Name: "from_owner", Rules: [][]any{
				nativeLANKernelDrop(nativeLANKernelMeta("iif", owner, "!=")),
				nativeLANKernelDrop(nativeLANKernelMeta("iifname", owner, "!=")),
				nativeLANKernelDrop(nativeLANKernelMeta("iifgroup", ownerGroup, "!=")),
				nativeLANKernelDrop(nativeLANKernelCT("status", "dnat", "in")),
				nativeLANKernelDrop(nativeLANKernelPayload("ip", "saddr", nativeLANKernelPrefix(p4), "!=")),
				nativeLANKernelDrop(nativeLANKernelPayload("ip6", "saddr", nativeLANKernelPrefix(p6), "!=")),
				nativeLANKernelDrop(nativeLANKernelPayload("ip", "daddr", nativeLANKernelPrefixSet(policy.RejectIPv4), "==")),
				nativeLANKernelDrop(nativeLANKernelPayload("ip6", "daddr", nativeLANKernelPrefixSet(policy.RejectIPv6), "==")),
				nativeLANKernelDrop(nativeLANKernelPayload("ip6", "daddr", nativeLANKernelPrefixSet([]netip.Prefix{netip.MustParsePrefix("fe80::/10"), netip.MustParsePrefix("ff00::/8")}), "==")),
			}},
			{Name: "to_owner", Rules: [][]any{
				nativeLANKernelDrop(nativeLANKernelMeta("oif", owner, "!=")),
				nativeLANKernelDrop(nativeLANKernelMeta("oifname", owner, "!=")),
				nativeLANKernelDrop(nativeLANKernelMeta("oifgroup", ownerGroup, "!=")),
				nativeLANKernelDrop(nativeLANKernelCT("status", "dnat", "in")),
				nativeLANKernelDrop(nativeLANKernelPayload("ip", "daddr", nativeLANKernelPrefix(p4), "!=")),
				nativeLANKernelDrop(nativeLANKernelPayload("ip6", "daddr", nativeLANKernelPrefix(p6), "!=")),
				nativeLANKernelDrop(nativeLANKernelPayload("ip", "saddr", nativeLANKernelPrefixSet(policy.RejectIPv4), "==")),
				nativeLANKernelDrop(nativeLANKernelPayload("ip6", "saddr", nativeLANKernelPrefixSet(policy.RejectIPv6), "==")),
			}},
			{Name: "host_input", Hook: "input", Rules: [][]any{
				nativeLANKernelJump(nativeLANKernelMeta("iif", owner, "=="), "from_owner_local"),
				nativeLANKernelJump(nativeLANKernelMeta("iifname", owner, "=="), "from_owner_local"),
				nativeLANKernelJump(nativeLANKernelMeta("iifgroup", ownerGroup, "=="), "from_owner_local"),
				nativeLANKernelAccept(nativeLANKernelMeta("iif", "lo", "=="), nativeLANKernelMeta("iifname", "lo", "==")),
				nativeLANKernelJump(nativeLANKernelPayload("ip", "saddr", nativeLANKernelPrefix(p4), "=="), "from_owner_local"),
				nativeLANKernelJump(nativeLANKernelPayload("ip6", "saddr", nativeLANKernelPrefix(p6), "=="), "from_owner_local"),
			}},
			{Name: "from_owner_local", Rules: [][]any{
				nativeLANKernelDrop(nativeLANKernelMeta("iif", owner, "!=")),
				nativeLANKernelDrop(nativeLANKernelMeta("iifname", owner, "!=")),
				nativeLANKernelDrop(nativeLANKernelMeta("iifgroup", ownerGroup, "!=")),
				nativeLANKernelDrop(nativeLANKernelCT("status", "dnat", "in")),
				nativeLANKernelAccept(nativeLANKernelPayload("ip", "daddr", nativeLANKernelSet(gw4, "255.255.255.255"), "=="), nativeLANKernelPayload("udp", "sport", 68, "=="), nativeLANKernelPayload("udp", "dport", 67, "==")),
				nativeLANKernelAccept(nativeLANKernelPayload("ip6", "daddr", nativeLANKernelSet(gw6, "ff02::1:2"), "=="), nativeLANKernelPayload("udp", "sport", 546, "=="), nativeLANKernelPayload("udp", "dport", 547, "==")),
				nativeLANKernelAccept(nativeLANKernelPayload("ip6", "hoplimit", 255, "=="), nativeLANKernelPayload("icmpv6", "type", nativeLANKernelSet("nd-router-solicit", "nd-neighbor-solicit", "nd-neighbor-advert"), "==")),
			}},
		},
	}
	for _, l := range top.Uplinks {
		e.Interfaces = append(e.Interfaces, nativeLANKernelIndex{l.Name, l.Index})
		e.Chains[1].Rules = append(e.Chains[1].Rules, nativeLANKernelAccept(nativeLANKernelMeta("oif", l.Name, "=="), nativeLANKernelMeta("oifname", l.Name, "=="), nativeLANKernelMeta("oifgroup", groups[l.Name], "=="), nativeLANKernelCT("direction", "original", "=="), nativeLANKernelCT("state", nativeLANKernelSet("established", "new"), "==")))
		reply := func() []any {
			return []any{nativeLANKernelMeta("iif", l.Name, "=="), nativeLANKernelMeta("iifname", l.Name, "=="), nativeLANKernelMeta("iifgroup", groups[l.Name], "=="), nativeLANKernelCT("direction", "reply", "==")}
		}
		e.Chains[2].Rules = append(e.Chains[2].Rules,
			nativeLANKernelAccept(append(reply(), nativeLANKernelCT("state", "established", "in"))...),
			nativeLANKernelAccept(append(reply(), nativeLANKernelCT("state", "related", "in"), nativeLANKernelPayload("icmp", "type", nativeLANKernelSet("destination-unreachable", "time-exceeded", "parameter-problem"), "=="))...),
			nativeLANKernelAccept(append(reply(), nativeLANKernelCT("state", "related", "in"), nativeLANKernelPayload("icmpv6", "type", nativeLANKernelSet("destination-unreachable", "packet-too-big", "time-exceeded", "parameter-problem"), "=="))...))
	}
	e.Chains[1].Rules = append(e.Chains[1].Rules, nativeLANKernelDrop())
	e.Chains[2].Rules = append(e.Chains[2].Rules, nativeLANKernelDrop())
	for _, f := range []struct {
		proto   string
		prefix  netip.Prefix
		gateway string
	}{{"ip", p4, gw4}, {"ip6", p6, gw6}} {
		for _, proto := range []string{"udp", "tcp"} {
			e.Chains[4].Rules = append(e.Chains[4].Rules, nativeLANKernelAccept(nativeLANKernelPayload(f.proto, "saddr", nativeLANKernelPrefix(f.prefix), "=="), nativeLANKernelPayload(f.proto, "daddr", f.gateway, "=="), nativeLANKernelPayload(proto, "dport", 53, "==")))
		}
	}
	linkLocal := netip.MustParsePrefix("fe80::/10")
	for _, f := range []struct {
		family, proto string
		source        netip.Prefix
		dest          any
	}{
		{"ip", "icmp", p4, gw4}, {"ip6", "icmpv6", p6, gw6}, {"ip6", "icmpv6", linkLocal, nativeLANKernelPrefix(linkLocal)},
	} {
		e.Chains[4].Rules = append(e.Chains[4].Rules, nativeLANKernelAccept(nativeLANKernelPayload(f.family, "saddr", nativeLANKernelPrefix(f.source), "=="), nativeLANKernelPayload(f.family, "daddr", f.dest, "=="), nativeLANKernelPayload(f.proto, "type", "echo-request", "==")))
	}
	e.Chains[4].Rules = append(e.Chains[4].Rules, nativeLANKernelDrop())
	b, err := json.Marshal(e)
	return string(b), err
}

// nft JSON renders index matches as interface names even with --numeric.
// The same invocation's netlink diagnostic exposes the raw index. Require
// both by rule handle, not a later name lookup that could mask replacement.
type nativeLANIndexCheck struct {
	key, op string
	index   int
}

func nativeLANIndexChecks(expr []any, indexes map[string]int) []nativeLANIndexCheck {
	var out []nativeLANIndexCheck
	for _, item := range expr {
		m, _ := item.(map[string]any)
		match, _ := m["match"].(map[string]any)
		left, _ := match["left"].(map[string]any)
		meta, _ := left["meta"].(map[string]any)
		key, _ := meta["key"].(string)
		if key != "iif" && key != "oif" {
			continue
		}
		name, _ := match["right"].(string)
		op := "eq"
		if match["op"] == "!=" {
			op = "neq"
		}
		out = append(out, nativeLANIndexCheck{key, op, indexes[name]})
	}
	return out
}

func nativeLANVerifyIndexDiagnostic(table string, debug []byte, rules map[uint64][]nativeLANIndexCheck) error {
	seen := map[uint64]bool{}
	var current uint64
	var pending string
	count := 0
	for _, rawLine := range strings.Split(string(debug), "\n") {
		line := strings.TrimSpace(rawLine)
		if strings.HasPrefix(line, "inet ") {
			if pending != "" || (current != 0 && count != len(rules[current])) {
				return errors.New("incomplete nft index diagnostic")
			}
			current, count = 0, 0
			fields := strings.Fields(line)
			if len(fields) < 3 || fields[1] != table {
				return errors.New("foreign nft diagnostic")
			}
			if strings.HasPrefix(fields[2], "@__set") {
				continue
			}
			if len(fields) < 4 || len(fields) > 5 {
				return errors.New("unrecognized nft rule diagnostic")
			}
			id, err := strconv.ParseUint(fields[3], 10, 64)
			if _, ok := rules[id]; err != nil || !ok || seen[id] {
				return errors.New("unexpected nft diagnostic rule handle")
			}
			current = id
			seen[id] = true
			continue
		}
		if pending != "" {
			want := rules[current][count]
			if line != fmt.Sprintf("[ cmp %s reg 1 0x%08x ]", want.op, want.index) {
				return errors.New("raw nft interface index mismatch")
			}
			count++
			pending = ""
			continue
		}
		if line == "[ meta load iif => reg 1 ]" || line == "[ meta load oif => reg 1 ]" {
			f := strings.Fields(line)
			if current == 0 || count >= len(rules[current]) || rules[current][count].key != f[3] || rules[current][count].index <= 0 {
				return errors.New("unexpected nft index expression")
			}
			pending = f[3]
		}
	}
	if pending != "" || (current != 0 && count != len(rules[current])) || len(seen) != len(rules) {
		return errors.New("incomplete nft index readback")
	}
	return nil
}

// Strict table/chain/rule order and independent semantic expressions.
// Accept only the observed nft JSON schema; normalized fields are counters
// and handles, with raw handle-bound index checks from the same capture.
func nativeLANRouteGuardVerifyKernel(plan nativeLANRouteGuardPlan, data []byte) error {
	return nativeLANVerifyHandle(plan, data, nil)
}

// Take the handle from the very same capture as the rules and raw ifindexes.
// A separate list-tables query cannot authenticate the object just verified.
func nativeLANVerifyHandle(plan nativeLANRouteGuardPlan, data []byte, handle *uint64) error {
	if !nativeLANRouteGuardTable.MatchString(plan.Table) || plan.DigestSHA256 != nativeLANRouteGuardDigest(plan) || len(data) == 0 || len(data) > 4<<20 || len(plan.ExpectedKernelJSON) > 1<<20 {
		return errors.New("invalid bounded LAN guard readback or plan")
	}
	var expected nativeLANKernelExpected
	if json.Unmarshal([]byte(plan.ExpectedKernelJSON), &expected) != nil || !((len(expected.Chains) == 5 && len(expected.Interfaces) >= 2 && len(expected.Interfaces) <= 130) || (len(expected.Chains) == 2 && len(expected.Interfaces) == 0 && expected.Chains[0].Name == "boot_forward" && expected.Chains[1].Name == "boot_input")) {
		return errors.New("invalid LAN guard expectation")
	}
	indexes := map[string]int{}
	seenIndices := map[int]bool{}
	for _, v := range expected.Interfaces {
		if !nativeLANNFTIfName.MatchString(v.Name) || v.Index <= 0 || indexes[v.Name] != 0 || seenIndices[v.Index] {
			return errors.New("invalid LAN index expectation")
		}
		indexes[v.Name] = v.Index
		seenIndices[v.Index] = true
	}
	start := bytes.Index(data, []byte(`{"nftables":`))
	if start <= 0 {
		return errors.New("nft JSON or numeric diagnostic missing")
	}
	var env struct {
		NFTables []map[string]map[string]any `json:"nftables"`
	}
	dec := json.NewDecoder(bytes.NewReader(data[start:]))
	dec.DisallowUnknownFields()
	if err := dec.Decode(&env); err != nil {
		return err
	}
	var extra any
	if dec.Decode(&extra) != io.EOF {
		return errors.New("trailing nft data")
	}
	nrules := 0
	for _, c := range expected.Chains {
		nrules += len(c.Rules)
	}
	if len(env.NFTables) != 2+len(expected.Chains)+nrules {
		return errors.New("unexpected LAN table object count")
	}
	meta := env.NFTables[0]["metainfo"]
	if len(env.NFTables[0]) != 1 || len(meta) != 3 || meta["json_schema_version"] != float64(1) {
		return errors.New("unverified nft JSON schema")
	}
	tbl := env.NFTables[1]["table"]
	if len(env.NFTables[1]) != 1 || len(tbl) != 3 || tbl["family"] != "inet" || tbl["name"] != plan.Table || nativePeerGuardValidHandle(tbl["handle"], map[float64]bool{}) != nil {
		return errors.New("incorrect LAN table")
	}
	handles := map[float64]bool{}
	i := 2
	for _, c := range expected.Chains {
		obj := env.NFTables[i]
		i++
		v := obj["chain"]
		if len(obj) != 1 || v["family"] != "inet" || v["table"] != plan.Table || v["name"] != c.Name || nativePeerGuardValidHandle(v["handle"], handles) != nil {
			return errors.New("incorrect LAN chain identity")
		}
		if c.Hook == "" {
			if len(v) != 4 {
				return errors.New("unexpected non-base LAN chain attributes")
			}
		} else if len(v) != 8 || v["type"] != "filter" || v["hook"] != c.Hook || v["prio"] != float64(-150) || v["policy"] != "accept" {
			return errors.New("incorrect LAN chain hook, priority or policy")
		}
	}
	// Chain and rule handles share a table handle space in observed ABI.
	rules := map[uint64][]nativeLANIndexCheck{}
	for _, c := range expected.Chains {
		for _, expr := range c.Rules {
			obj := env.NFTables[i]
			i++
			v := obj["rule"]
			if len(obj) != 1 || len(v) != 5 || v["family"] != "inet" || v["table"] != plan.Table || v["chain"] != c.Name || nativePeerGuardValidHandle(v["handle"], handles) != nil {
				return errors.New("incorrect LAN rule identity or order")
			}
			observed, ok := v["expr"].([]any)
			if !ok || !nativePeerGuardNormalizeCounters(observed) || !reflect.DeepEqual(observed, expr) {
				return fmt.Errorf("LAN rule %s/%d differs from independent expectation", c.Name, i-1)
			}
			rules[uint64(v["handle"].(float64))] = nativeLANIndexChecks(expr, indexes)
		}
	}
	if err := nativeLANVerifyIndexDiagnostic(plan.Table, data[:start], rules); err != nil {
		return err
	}
	if handle != nil {
		*handle = uint64(tbl["handle"].(float64))
	}
	return nil
}

// Root-only, bounded, read-only command.
func nativeLANRouteGuardKernelReadback(ctx context.Context, plan nativeLANRouteGuardPlan) error {
	return nativeLANReadbackHandle(ctx, plan, nil)
}
func nativeLANReadbackHandle(ctx context.Context, plan nativeLANRouteGuardPlan, handle *uint64) error {
	if os.Geteuid() != 0 || !nativeLANRouteGuardTable.MatchString(plan.Table) || plan.DigestSHA256 != nativeLANRouteGuardDigest(plan) {
		return errors.New("untrusted LAN guard readback")
	}
	ctx, cancel := context.WithTimeout(ctx, 15*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, "/usr/sbin/nft", "-d", "netlink", "-j", "-a", "list", "table", "inet", plan.Table)
	cmd.Env = []string{"LC_ALL=C", "PATH=/usr/sbin:/usr/bin:/sbin:/bin"}
	var out nativeLANBoundedOutput
	cmd.Stdout = &out
	cmd.Stderr = io.Discard
	if err := cmd.Run(); err != nil {
		return fmt.Errorf("LAN guard kernel readback uncertain: %w", err)
	}
	return nativeLANVerifyHandle(plan, out.buf.Bytes(), handle)
}

type nativeLANBoundedOutput struct{ buf bytes.Buffer }

func (b *nativeLANBoundedOutput) Write(p []byte) (int, error) {
	if len(p) > (4<<20)-b.buf.Len() {
		return 0, errors.New("LAN kernel observation exceeds bound")
	}
	return b.buf.Write(p)
}
