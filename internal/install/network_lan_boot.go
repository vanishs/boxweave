package install

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"slices"
	"strconv"
	"strings"
	"syscall"

	"github.com/lxc/incus/v7/shared/api"
)

// The bridge need not exist yet. No ifindex in a boot fence can become
// authority to pass traffic. Replace this table in one nft transaction.
func (b nativeLANBoundary) bootFence() (nativeLANRouteGuardPlan, error) {
	p, err := b.compileGuard(true)
	if err != nil {
		return p, err
	}
	name := b.Owner.Name
	v4, v6 := b.Gateway4.Masked(), b.Gateway6.Masked()
	p.Ruleset = fmt.Sprintf(`table inet %s {
 chain boot_forward {
  type filter hook forward priority -150; policy accept;
  meta iifname %q counter drop
  meta oifname %q counter drop
  ip saddr %s counter drop
  ip6 saddr %s counter drop
  ip daddr %s counter drop
  ip6 daddr %s counter drop
 }
 chain boot_input {
  type filter hook input priority -150; policy accept;
  meta iifname %q counter drop
  ip saddr %s counter drop
  ip6 saddr %s counter drop
 }
}
`, p.Table, name, name, v4, v6, v4, v6, name, v4, v6)
	in := nativeLANKernelDrop(nativeLANKernelMeta("iifname", name, "=="))
	out := nativeLANKernelDrop(nativeLANKernelMeta("oifname", name, "=="))
	src4 := nativeLANKernelDrop(nativeLANKernelPayload("ip", "saddr", nativeLANKernelPrefix(v4), "=="))
	src6 := nativeLANKernelDrop(nativeLANKernelPayload("ip6", "saddr", nativeLANKernelPrefix(v6), "=="))
	dst4 := nativeLANKernelDrop(nativeLANKernelPayload("ip", "daddr", nativeLANKernelPrefix(v4), "=="))
	dst6 := nativeLANKernelDrop(nativeLANKernelPayload("ip6", "daddr", nativeLANKernelPrefix(v6), "=="))
	data, err := json.Marshal(nativeLANKernelExpected{Chains: []nativeLANKernelChain{
		{Name: "boot_forward", Hook: "forward", Rules: [][]any{in, out, src4, src6, dst4, dst6}},
		{Name: "boot_input", Hook: "input", Rules: [][]any{in, src4, src6}},
	}})
	p.ExpectedKernelJSON = string(data)
	p.DigestSHA256 = nativeLANRouteGuardDigest(p)
	return p, err
}

// The boot-local receipt binds the exact rule digest and table handle to
// the reviewed installation. Never adopt a pre-existing named table.
func (r nativeLANRecord) receipt() string { return "/run/boxweave-lan-" + r.Digest }
func nativeLANHandle(ctx context.Context, table string) (uint64, error) {
	if !nativeLANRouteGuardTable.MatchString(table) {
		return 0, errors.New("invalid LAN table")
	}
	cmd := exec.CommandContext(ctx, "/usr/sbin/nft", "-j", "-a", "list", "tables", "inet")
	cmd.Env = []string{"LC_ALL=C", "PATH=/usr/sbin:/usr/bin:/sbin:/bin"}
	var buf nativeLANBoundedOutput
	cmd.Stdout = &buf
	if err := cmd.Run(); err != nil {
		return 0, err
	}
	var env struct {
		NFTables []map[string]map[string]any `json:"nftables"`
	}
	if json.Unmarshal(buf.buf.Bytes(), &env) != nil || len(env.NFTables) == 0 || env.NFTables[0]["metainfo"]["json_schema_version"] != float64(1) {
		return 0, errors.New("invalid LAN table inventory")
	}
	var h uint64
	for _, obj := range env.NFTables[1:] {
		t := obj["table"]
		if len(obj) != 1 || t["family"] != "inet" || t["name"] == nil {
			return 0, errors.New("unexpected LAN table object")
		}
		if t["name"] == table {
			if h != 0 || nativePeerGuardValidHandle(t["handle"], map[float64]bool{}) != nil {
				return 0, errors.New("ambiguous LAN table handle")
			}
			h = uint64(t["handle"].(float64))
		}
	}
	return h, nil
}

func (r nativeLANRecord) witness(ctx context.Context, p nativeLANRouteGuardPlan, create bool) (uint64, error) {
	var h uint64
	if err := nativeLANReadbackHandle(ctx, p, &h); err != nil {
		return 0, err
	}
	if h == 0 {
		return 0, errors.New("missing LAN table handle")
	}
	value := fmt.Sprintf("%d %s\n", h, p.DigestSHA256)
	path := r.receipt()
	if create {
		// An interrupted writer must not reserve the next boot receipt.
		f, err := os.CreateTemp("/run", "boxweave-lan-"+r.Digest+".new-*")
		if err != nil {
			return 0, err
		}
		defer os.Remove(f.Name())
		_, err = f.WriteString(value)
		if e := errors.Join(err, f.Close()); e != nil {
			return 0, e
		}
		if err = os.Rename(f.Name(), path); err != nil {
			return 0, err
		}
	}
	got, err := readLANReceipt(path, p.DigestSHA256)
	if err != nil {
		return 0, err
	}
	if got != h {
		return 0, errors.New("LAN guard incarnation changed")
	}
	return h, nil
}

// Active verification and retirement require the same root-owned, canonical
// receipt. Check metadata and contents through one descriptor. Only a missing
// file may select the already-cleared path.
func readLANReceipt(path, digest string) (uint64, error) {
	f, err := os.OpenFile(path, os.O_RDONLY|syscall.O_NOFOLLOW|syscall.O_NONBLOCK, 0)
	if err != nil {
		return 0, err
	}
	defer f.Close()
	st, err := f.Stat()
	if err != nil || st.Mode() != 0600 || st.Size() > 86 || st.Sys().(*syscall.Stat_t).Uid != 0 || st.Sys().(*syscall.Stat_t).Nlink != 1 {
		return 0, errors.New("untrusted LAN boot receipt")
	}
	data, err := io.ReadAll(io.LimitReader(f, 87))
	if err != nil {
		return 0, err
	}
	return parseLANReceipt(string(data), digest)
}

func parseLANReceipt(data, digest string) (uint64, error) {
	raw, rest, ok := strings.Cut(data, " ")
	h, err := strconv.ParseUint(raw, 10, 64)
	if !ok || err != nil || h == 0 || strconv.FormatUint(h, 10) != raw || !nativePeerGuardSHA256Valid(digest) || rest != digest+"\n" {
		return 0, errors.New("invalid LAN receipt or changed link identity")
	}
	return h, nil
}

func (b nativeLANBoundary) verifyActive(ctx context.Context, r nativeLANRecord) (uint64, error) {
	for _, link := range []nativeLANLink{b.Owner, b.Uplinks[0]} {
		g, err := nativeLANGroup(link.Name)
		if err != nil || g != link.Group {
			return 0, errors.New("LAN link marker missing")
		}
	}
	p, err := b.compileGuard(false)
	if err != nil {
		return 0, err
	}
	return r.witness(ctx, p, false)
}

func (r nativeLANRecord) bootstrap(ctx context.Context) error {
	p, err := r.Boundary.bootFence()
	if err != nil {
		return err
	}
	if _, err = os.Lstat(r.receipt()); err == nil {
		if _, e := r.witness(ctx, p, false); e == nil {
			return nil
		}
		_, err = r.ready(ctx)
		return err
	} else if !os.IsNotExist(err) {
		return err
	}
	if err = nativePeerGuardFixedNftBatch(ctx, "create table inet "+p.Table+"\n"+p.Ruleset); err != nil {
		return err
	}
	_, err = r.witness(ctx, p, true)
	return err
}

func (b nativeLANBoundary) mark(ctx context.Context, clear bool) error {
	for _, l := range []nativeLANLink{b.Owner, b.Uplinks[0]} {
		from, to := uint32(0), l.Group
		if clear {
			from, to = to, from
		}
		g, err := nativeLANGroup(l.Name)
		if err != nil || g != from && g != to {
			return errors.New("LAN marker ownership lost")
		}
		if g == to {
			continue
		}
		idx, err := os.ReadFile("/sys/class/net/" + l.Name + "/ifindex")
		if err != nil || strings.TrimSpace(string(idx)) != strconv.Itoa(l.Index) {
			return errors.New("LAN link changed before marker update")
		}
		cmd := exec.CommandContext(ctx, "/usr/sbin/ip", "link", "set", "dev", l.Name, "group", strconv.Itoa(int(to)))
		cmd.Env = []string{"LC_ALL=C", "PATH=/usr/sbin:/usr/bin:/sbin:/bin"}
		if err = cmd.Run(); err != nil {
			return err
		}
		if g, err = nativeLANGroup(l.Name); err != nil || g != to {
			return errors.New("LAN marker write unverified")
		}
	}
	return nil
}

// observeOwned is shared by cold activation and the read-only pre-dispatch gate.
// Every SDK call is scoped to the reviewed tenant or its default-project bridge.
func (b nativeLANBoundary) observeOwned(ctx context.Context) error {
	c, err := prepareClient(ctx)
	if err != nil {
		return err
	}
	root := c.UseProject("default")
	def, dt, err := root.GetProject("default")
	if err != nil || dt == "" || def == nil || def.Name != "default" || def.Config["features.networks"] != "true" {
		return errors.New("default LAN network namespace unverified")
	}
	nw, tag, err := c.UseProject("default").GetNetwork(b.Owner.Name)
	if err != nil || tag == "" || !b.matchesBridge(nw) {
		return errors.New("Incus LAN bridge differs from reviewed scope")
	}
	project, pt, err := c.UseProject(b.Project).GetProject(b.Project)
	if err != nil || pt == "" || project == nil || project.Name != b.Project || project.Config["features.networks"] != "false" || !scopedProjectScopeMatches(project.Config, b.Owner.Name) {
		return errors.New("unverified LAN project network scope")
	}
	owned, err := c.UseProject(b.Project).GetInstances(api.InstanceTypeAny)
	if err != nil {
		return err
	}
	names, err := b.ownedNames(owned)
	if err != nil {
		return err
	}
	if err = nativePeerBridgeConsumersOwned(nw.UsedBy, b.Project, names); err != nil {
		return err
	}
	if err = nativeLANPorts(ctx, b.Owner.Name, owned); err != nil {
		return err
	}

	again, etag, err := c.UseProject("default").GetNetwork(b.Owner.Name)
	if err != nil || !b.matchesBridge(again) || etag != tag || !sameLANConsumers(nw.UsedBy, again.UsedBy) {
		return errors.New("LAN bridge changed during observation")
	}
	projectAgain, ptAgain, err := c.UseProject(b.Project).GetProject(b.Project)
	if err != nil || projectAgain == nil || projectAgain.Name != b.Project || ptAgain != pt || projectAgain.Config["features.networks"] != "false" || !scopedProjectScopeMatches(projectAgain.Config, b.Owner.Name) {
		return errors.New("LAN project changed during observation")
	}
	defAgain, dtAgain, err := root.GetProject("default")
	if err != nil || dtAgain != dt || defAgain == nil || defAgain.Name != "default" || defAgain.Config["features.networks"] != "true" {
		return errors.New("default LAN project changed during observation")
	}
	last, err := c.UseProject(b.Project).GetInstances(api.InstanceTypeAny)
	if err != nil {
		return err
	}
	if err = b.stableConsumers(owned, last); err != nil {
		return err
	}
	return nativeLANPorts(ctx, b.Owner.Name, last)
}

func sameLANConsumers(a, b []string) bool {
	return slices.Equal(slices.Sorted(slices.Values(a)), slices.Sorted(slices.Values(b)))
}

func (r nativeLANRecord) activate(ctx context.Context, fresh bool) error {
	fence, err := r.Boundary.bootFence()
	if err != nil {
		return err
	}
	h, err := r.witness(ctx, fence, false)
	if err != nil {
		if fresh {
			return err
		}
		// A service restart may find an active table. Its receipt says
		// nothing about consumers attached while the service was down.
		active, readyErr := r.ready(ctx)
		if readyErr != nil {
			return readyErr
		}
		return active.observeOwned(ctx)
	}
	b, err := r.live(true)
	if err != nil {
		return err
	}
	if fresh && (b.Owner != r.Boundary.Owner || b.Uplinks[0] != r.Boundary.Uplinks[0]) {
		return errors.New("LAN indexes changed since review")
	}
	if err = b.observeOwned(ctx); err != nil {
		return err
	}
	if err = b.mark(ctx, false); err != nil {
		return err
	}
	current := r
	current.Boundary = b
	if _, err = current.live(false); err != nil {
		return err
	}
	guard, err := b.compileGuard(false)
	if err != nil {
		return err
	}
	return replaceLANFence(ctx, fence, guard, h, r.witness, nativePeerGuardFixedNftBatch)
}

func (r nativeLANRecord) clearMarkers(ctx context.Context) error {
	b, err := r.live(true)
	if err != nil {
		return err
	}
	p, err := b.compileGuard(false)
	if err != nil {
		return err
	}
	_, err = readLANReceipt(r.receipt(), p.DigestSHA256)
	if os.IsNotExist(err) {
		for _, l := range []nativeLANLink{b.Owner, b.Uplinks[0]} {
			if g, e := nativeLANGroup(l.Name); e != nil || g != 0 {
				return errors.New("LAN marker ownership uncertain")
			}
		}
		return nil
	}
	if err != nil {
		return err
	}
	if h, e := nativeLANHandle(ctx, p.Table); e != nil || h != 0 {
		return errors.New("LAN guard still present")
	}
	if err = b.mark(ctx, true); err != nil {
		return err
	}
	return os.Remove(r.receipt())
}
