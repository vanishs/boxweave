package install

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"strconv"
	"strings"
	"syscall"
)

// The bridge need not exist yet. No ifindex in a boot fence can become
// authority to pass traffic. Replace this table in one nft transaction.
func (b nativeLANBoundary) bootFence() (nativeLANRouteGuardPlan, error) {
	p, err := b.compileGuard(true)
	if err != nil {
		return p, err
	}
	name := b.Owner.Name
	p.Ruleset = fmt.Sprintf(`table inet %s {
 chain boot_forward {
  type filter hook forward priority -150; policy accept;
  meta iifname %q counter drop
  meta oifname %q counter drop
 }
 chain boot_input {
  type filter hook input priority -150; policy accept;
  meta iifname %q counter drop
 }
}
`, p.Table, name, name, name)
	in := nativeLANKernelDrop(nativeLANKernelMeta("iifname", name, "=="))
	out := nativeLANKernelDrop(nativeLANKernelMeta("oifname", name, "=="))
	data, err := json.Marshal(nativeLANKernelExpected{Chains: []nativeLANKernelChain{
		{Name: "boot_forward", Hook: "forward", Rules: [][]any{in, out}},
		{Name: "boot_input", Hook: "input", Rules: [][]any{in}},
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
	h, err := nativeLANHandle(ctx, p.Table)
	if err != nil || h == 0 {
		return 0, errors.New("missing LAN table handle")
	}
	if err = nativeLANRouteGuardKernelReadback(ctx, p); err != nil {
		return 0, err
	}
	if end, e := nativeLANHandle(ctx, p.Table); e != nil || end != h {
		return 0, errors.New("LAN table changed during readback")
	}
	value := fmt.Sprintf("%d %s\n", h, p.DigestSHA256)
	path := r.receipt()
	if create {
		f, err := os.OpenFile(path+".new", os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
		if err != nil {
			return 0, err
		}
		_, err = f.WriteString(value)
		if e := errors.Join(err, f.Close()); e != nil {
			return 0, e
		}
		if err = os.Rename(path+".new", path); err != nil {
			return 0, err
		}
	}
	st, err := os.Lstat(path)
	if err != nil || st.Mode() != 0600 || st.Size() != int64(len(value)) || st.Sys().(*syscall.Stat_t).Uid != 0 || st.Sys().(*syscall.Stat_t).Nlink != 1 {
		return 0, errors.New("untrusted LAN boot receipt")
	}
	data, err := os.ReadFile(path)
	if err != nil || string(data) != value {
		return 0, errors.New("LAN guard incarnation changed")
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
		_, err = nativeLANReady(ctx, r.Boundary.Project, r.Boundary.Owner.Name)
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
		_, err = nativeLANReady(ctx, r.Boundary.Project, r.Boundary.Owner.Name)
		return err
	}
	b, err := r.live(true)
	if err != nil {
		return err
	}
	if fresh && (b.Owner != r.Boundary.Owner || b.Uplinks[0] != r.Boundary.Uplinks[0]) {
		return errors.New("LAN indexes changed since review")
	}
	c, err := prepareClient(ctx)
	if err != nil {
		return err
	}
	nw, tag, err := c.UseProject("default").GetNetwork(b.Owner.Name)
	if err != nil || tag == "" || nw == nil || !nw.Managed || nw.Type != "bridge" || nw.Project != "default" || nw.Name != b.Owner.Name || nw.Config["ipv4.address"] != b.Gateway4.String() || nw.Config["ipv6.address"] != b.Gateway6.String() {
		return errors.New("Incus LAN bridge differs from reviewed scope")
	}
	project, pt, err := c.UseProject(b.Project).GetProject(b.Project)
	if err != nil || pt == "" || project == nil || project.Name != b.Project || !scopedProjectScopeMatches(project.Config, b.Owner.Name) {
		return errors.New("unverified LAN project network scope")
	}
	owned, err := c.UseProject(b.Project).GetInstances("container")
	if err != nil {
		return err
	}
	names := map[string]string{}
	for _, inst := range owned {
		uuid := inst.Config["volatile.uuid"]
		if inst.Project != b.Project || uuid == "" || names[inst.Name] != "" || inst.ExpandedDevices["eth0"]["network"] != b.Owner.Name {
			return errors.New("ambiguous LAN bridge consumer")
		}
		names[inst.Name] = uuid
	}
	if err = nativePeerBridgeConsumersOwned(nw.UsedBy, b.Project, names); err != nil {
		return err
	}
	if err = nativeLANPorts(ctx, b.Owner.Name, owned); err != nil {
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
	if _, err = r.witness(ctx, fence, false); err != nil {
		return err
	}
	batch := fmt.Sprintf("delete table inet handle %d\ncreate table inet %s\n%s", h, guard.Table, guard.Ruleset)
	if err = nativePeerGuardFixedNftBatch(ctx, batch); err != nil {
		return err
	}
	_, err = r.witness(ctx, guard, true)
	return err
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
	data, err := os.ReadFile(r.receipt())
	if os.IsNotExist(err) {
		for _, l := range []nativeLANLink{b.Owner, b.Uplinks[0]} {
			if g, e := nativeLANGroup(l.Name); e != nil || g != 0 {
				return errors.New("LAN marker ownership uncertain")
			}
		}
		return nil
	}
	if err != nil || !strings.HasSuffix(string(data), " "+p.DigestSHA256+"\n") {
		return errors.New("LAN link identity changed during retirement")
	}
	if h, e := nativeLANHandle(ctx, p.Table); e != nil || h != 0 {
		return errors.New("LAN guard still present")
	}
	if err = b.mark(ctx, true); err != nil {
		return err
	}
	return os.Remove(r.receipt())
}
