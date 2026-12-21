package install

import (
	"context"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"reflect"
	"sort"

	"github.com/lxc/incus/v7/shared/api"
	"golang.org/x/sys/unix"
)

const release171 = "05448a92d4e7e9566dc49215b4142c944ef205e5"

func is171(b BuildIdentity) bool {
	return b.Version == "1.7.1" && b.Commit == release171 && b.LANProtocol == "" && b.StateSchema == 10
}

func lanPairAllowed(a, b BuildIdentity) bool {
	if a.LANProtocol == LANProtocol && b.LANProtocol == LANProtocol {
		return true
	}
	return a.StateSchema == b.StateSchema && (is171(a) && b.LANProtocol == LANProtocol || is171(b) && a.LANProtocol == LANProtocol)
}

// Private to the fenced forward coordinator. Never select a policy by
// probing for a missing file or by retrying a failed current-policy check.
type lanConversionKey struct{}
type lanMigrationState struct {
	record nativeLANRecord
	down   bool
	phase  string
	acls   map[string]lanACLChange
}
type lanACLChange struct {
	old, current api.NetworkACLPut
	seen         api.NetworkACL
	etag, box    string
	instance     *api.Instance
}

func lanConversion(ctx context.Context) *lanMigrationState {
	m, _ := ctx.Value(lanConversionKey{}).(*lanMigrationState)
	return m
}
func (m *lanMigrationState) target(a lanACLChange) api.NetworkACLPut {
	if m.down {
		return a.old
	}
	return a.current
}
func (m *lanMigrationState) accepts(a lanACLChange) bool {
	old := reflect.DeepEqual(a.seen.Writable(), a.old)
	current := reflect.DeepEqual(a.seen.Writable(), a.current)
	switch m.phase {
	case "ACTIVATING":
		return old || current
	case "STARTING", "COMPLETE":
		return m.down && old || !m.down && current
	default:
		return m.down && current || !m.down && old
	}
}

// Compare the complete native double read before projecting only the
// independently classified per-Box policy to its canonical endpoint.
func (m *lanMigrationState) normalize(acls map[string]api.NetworkACL) error {
	for name, a := range m.acls {
		v, ok := acls[name]
		if !ok || !reflect.DeepEqual(v, a.seen) {
			return errors.New("LAN_MIGRATION_ACL_CHANGED")
		}
		v.NetworkACLPut = a.old
		acls[name] = v
	}
	return nil
}

func reviewLANTransition(ctx context.Context, p Plan, r *ForwardUpgradeReview) (context.Context, error) {
	if is171(r.Source.Build) && r.Transition != "FORWARD" || is171(r.Target.Build) && r.Transition != "DOWNGRADE" {
		return ctx, errors.New("LAN_MIGRATION_VERSION_ORDER_INVALID")
	}
	if !is171(r.Source.Build) && (p.LANUplink != "" || p.LANProtected != "") {
		return ctx, errors.New("LAN_EXIT_CHANGE_UNSUPPORTED")
	}
	if !is171(r.Source.Build) && !is171(r.Target.Build) {
		d, e := forwardLANIdentity(ctx, p.Project)
		r.LANSHA256 = d
		return ctx, e
	}
	o, _, err := nativePeerFreshVerifiedPlan()
	if err != nil || o.Project != p.Project {
		return ctx, errors.New("LAN_MIGRATION_ORIGIN_UNVERIFIED")
	}
	if is171(r.Source.Build) {
		n := NativePeerFreshGuardReview{HostSHA256: o.HostSHA256, Project: o.Project, Bridge: o.Bridge, IPv4CIDR: o.IPv4CIDR, IPv6CIDR: o.IPv6CIDR, ReviewSHA256: nativePrepareStateDigest("lan-origin-171", o)}
		v, e := reviewLANBoundary(ctx, n, p.LANUplink, p.LANProtected)
		if e != nil {
			return ctx, e
		}
		r.LANMigration = &v.LAN
	} else {
		record, e := nativeLANLoad(p.Project, o.Bridge)
		if e != nil {
			return ctx, e
		}
		r.LANMigration = &record
	}
	r.LANSHA256 = r.LANMigration.Digest
	return migrationContext(ctx, *r, "DRAINING")
}

func migrationContext(ctx context.Context, r ForwardUpgradeReview, phase string) (context.Context, error) {
	v := r.LANMigration
	if v == nil {
		return ctx, verifyForwardLAN(ctx, r)
	}
	o, _, err := nativePeerFreshVerifiedPlan()
	down := r.Transition == "DOWNGRADE"
	if err != nil || !lanPairAllowed(r.Source.Build, r.Target.Build) || down != is171(r.Target.Build) || down == is171(r.Source.Build) || r.Project != o.Project || v.validate(o.HostSHA256, r.Project, o.Bridge) != nil || v.Digest != r.LANSHA256 || v.Boundary.Gateway4.String() != o.IPv4CIDR || v.Boundary.Gateway6.String() != o.IPv6CIDR || len(r.SchemaRoute) != 0 || r.ProjectEvolution != nil || r.Pending != 0 {
		return ctx, errors.New("LAN_MIGRATION_SCOPE_UNVERIFIED")
	}
	m := &lanMigrationState{record: *v, down: down, phase: phase}
	if phase != "ACTIVATING" {
		target := phase == "STARTING" || phase == "COMPLETE"
		if err = m.endpoint(ctx, target); err != nil {
			return ctx, err
		}
	}
	return context.WithValue(ctx, lanConversionKey{}, m), nil
}

func (m *lanMigrationState) endpoint(ctx context.Context, target bool) error {
	v := m.record
	if m.down != target {
		d, e := forwardLANIdentity(ctx, v.Boundary.Project)
		if e != nil || d != v.Digest {
			return errors.New("LAN_MIGRATION_ACTIVE_GUARD_UNVERIFIED")
		}
		return nil
	}
	if _, e := os.Lstat(filepath.Join(nativePeerFreshJournalDir, lanRecordName)); !os.IsNotExist(e) {
		return errors.New("LAN_MIGRATION_RECORD_NOT_ABSENT")
	}
	if _, e := os.Lstat(v.receipt()); !os.IsNotExist(e) {
		return errors.New("LAN_MIGRATION_RECEIPT_NOT_ABSENT")
	}
	p, e := v.Boundary.bootFence()
	if e != nil {
		return e
	}
	if h, e := nativeLANHandle(ctx, p.Table); e != nil || h != 0 {
		return errors.New("LAN_MIGRATION_TABLE_NOT_ABSENT")
	}
	for _, l := range []nativeLANLink{v.Boundary.Owner, v.Boundary.Uplinks[0]} {
		if g, e := nativeLANGroup(l.Name); e != nil || g != 0 {
			return errors.New("LAN_MIGRATION_GROUP_IN_USE")
		}
	}
	return nil
}

func (m *lanMigrationState) install(ctx context.Context) error {
	v := m.record
	existing, e := nativeLANLoad(v.Boundary.Project, v.Boundary.Owner.Name)
	if errors.Is(e, os.ErrNotExist) {
		if err := m.endpoint(ctx, false); err != nil {
			return err
		}
		d, err := nativePeerFreshJournalOpenAt(nativePeerFreshJournalDir, 0)
		if err != nil {
			return err
		}
		defer d.Close()
		if err = v.save(d); err != nil {
			return err
		}
	} else if e != nil || existing.Digest != v.Digest {
		return errors.New("LAN_MIGRATION_RECORD_CHANGED")
	}
	if e = v.bootstrap(ctx); e != nil {
		return e
	}
	if e = v.activate(ctx, false); e != nil {
		return e
	}
	return m.endpoint(ctx, true)
}

func (m *lanMigrationState) remove(ctx context.Context) error {
	v := m.record
	existing, e := nativeLANLoad(v.Boundary.Project, v.Boundary.Owner.Name)
	if errors.Is(e, os.ErrNotExist) {
		return m.endpoint(ctx, true)
	}
	if e != nil || existing.Digest != v.Digest {
		return errors.New("LAN_MIGRATION_RECORD_CHANGED")
	}
	b, e := v.live(true)
	if e != nil {
		return e
	}
	p, e := b.compileGuard(false)
	if e != nil {
		return e
	}
	h, e := nativeLANHandle(ctx, p.Table)
	if e != nil {
		return e
	}
	if h != 0 {
		verified, e := b.verifyActive(ctx, v)
		if e != nil || verified != h {
			return errors.New("LAN_MIGRATION_HANDLE_CHANGED")
		}
		if e = nativePeerGuardFixedNftBatch(ctx, fmt.Sprintf("delete table inet handle %d\n", h)); e != nil {
			return e
		}
	}
	if e = v.clearMarkers(ctx); e != nil {
		return e
	}
	d, e := nativePeerFreshJournalOpenAt(nativePeerFreshJournalDir, 0)
	if e != nil {
		return e
	}
	defer d.Close()
	if e = unix.Unlinkat(int(d.Fd()), lanRecordName, 0); e != nil {
		return e
	}
	if e = d.Sync(); e != nil {
		return e
	}
	return m.endpoint(ctx, true)
}

func lanMigrationStopped(inst *api.Instance) bool {
	return inst != nil && inst.Status == "Stopped" && inst.Config["boot.autostart"] == "false" &&
		inst.ExpandedConfig["boot.autostart"] == "false"
}

// The ACL ETag protects only the ACL. A Box can be replaced under the
// same name, or its NIC/profile can drift independently of that ETag.
func (a lanACLChange) sameTarget(inst *api.Instance, project, acl string) bool {
	before := a.instance
	return lanMigrationStopped(before) && lanMigrationStopped(inst) &&
		!lanNICOverride(before) && !lanNICOverride(inst) &&
		reflect.DeepEqual(before.Profiles, inst.Profiles) &&
		reflect.DeepEqual(before.Devices, inst.Devices) &&
		before.Name == a.box && inst.Name == a.box && before.Project == project && inst.Project == project &&
		before.Config["volatile.uuid"] != "" && before.Config["volatile.uuid"] == inst.Config["volatile.uuid"] &&
		before.Config["user.boxweave.create_operation"] != "" &&
		before.Config["user.boxweave.create_operation"] == inst.Config["user.boxweave.create_operation"] &&
		inst.ExpandedDevices["eth0"]["security.acls"] == acl &&
		reflect.DeepEqual(before.ExpandedDevices, inst.ExpandedDevices)
}

func (m *lanMigrationState) convert(ctx context.Context) error {
	if m.acls == nil {
		return errors.New("LAN_MIGRATION_INVENTORY_REQUIRED")
	}
	client, e := prepareClient(ctx)
	if e != nil {
		return e
	}
	defer client.Disconnect()
	root := client.UseProject("default")
	tenant := client.UseProject(m.record.Boundary.Project)
	var names []string
	for n := range m.acls {
		names = append(names, n)
	}
	sort.Strings(names)
	for _, name := range names {
		a := m.acls[name]
		want := m.target(a)
		if reflect.DeepEqual(a.seen.Writable(), want) {
			continue
		}
		if e = m.endpoint(ctx, !m.down); e != nil {
			return e
		}
		inst, _, err := tenant.GetInstance(a.box)
		if err != nil || !a.sameTarget(inst, m.record.Boundary.Project, name) {
			return errors.New("LAN_MIGRATION_BOX_CHANGED")
		}
		actual, tag, err := root.GetNetworkACL(name)
		if err != nil || tag != a.etag || !reflect.DeepEqual(actual, &a.seen) {
			return errors.New("LAN_MIGRATION_PREIMAGE_CHANGED")
		}
		if err = root.UpdateNetworkACL(name, want, tag); err != nil {
			return fmt.Errorf("LAN_MIGRATION_DISPATCH_UNKNOWN: %w", err)
		}
		actual, tag, err = root.GetNetworkACL(name)
		if err != nil {
			return fmt.Errorf("LAN_MIGRATION_READBACK_FAILED: %w", err)
		}
		inst, _, err = tenant.GetInstance(a.box)
		if err != nil || !a.sameTarget(inst, m.record.Boundary.Project, name) {
			return errors.New("LAN_MIGRATION_BOX_CHANGED_AFTER_WRITE")
		}
		a.seen.NetworkACLPut = want
		if tag == "" || !reflect.DeepEqual(actual, &a.seen) {
			return errors.New("LAN_MIGRATION_READBACK_FAILED")
		}
	}
	return nil
}
