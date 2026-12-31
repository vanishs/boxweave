package install

import (
	"context"
	"errors"
	"github.com/vanishs/boxweave/internal/hostshares"
	"net/http"
	"reflect"

	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/peerscope"
	"github.com/vanishs/boxweave/internal/state"
)

// Only complete, immutable Root journals can be observed here. This path
// never calls a lifecycle apply, creates a journal, or changes native state.
func nativeScopedLifecycleRecover(ctx context.Context, db *state.Store, id, action string) (state.ScopedLifecycleRecoveryProof, error) {
	var zero state.ScopedLifecycleRecoveryProof
	kind := ""
	switch action {
	case "box_create":
		kind = "CREATE"
	case "box_delete":
		kind = "DELETE"
	default:
		return zero, errors.New("invalid lifecycle recovery action")
	}
	r, _, e := nativePeerFreshVerifiedPlan()
	if e != nil {
		return zero, e
	}
	if e = nativePeerFreshQuarantineReceipt(r); e != nil {
		return zero, e
	}
	rec, e := nativeScopedCompletedLifecycleReceipt(id, kind)
	if e != nil || rec.HostSHA256 != r.HostSHA256 || rec.GuardSHA256 != r.GuardSHA256 || rec.Project != r.Project || rec.Binding.Bridge != r.Bridge {
		return zero, errors.New("completed original lifecycle journal unavailable")
	}
	c, e := prepareClient(ctx)
	if e != nil {
		return zero, e
	}
	c = c.UseProject("default")
	own := c.UseProject(r.Project)
	originalSHA := ""
	startFailed := false
	for i := 0; i < 2; i++ {
		if e = nativeScopedRecoveryIdle(ctx, own, rec.NativeID); e != nil {
			return zero, e
		}
		_, _, nw, e := nativePeerFreshQuarantineReadRuntime(ctx, c, r, "")
		if e != nil {
			return zero, e
		}
		var sha string
		if kind == "CREATE" {
			p, e := db.ReadRootScopedCreateUnknownOriginal(ctx, id, r.Project, r.Bridge)
			if e != nil {
				return zero, e
			}
			b := p.Quarantine
			b.ACL, e = peerscope.ACLName(r.Project, r.Bridge, rec.UUID)
			if e != nil || b != rec.Binding || p.NativeID != rec.NativeID || p.Intent.Name != rec.Name || p.Intent.Start != rec.Start || p.Intent.Internet != rec.Internet || p.Intent.BootAutostart != rec.BootAutostart {
				return zero, errors.New("scoped Create original differs from completed journal")
			}
			failed, e := nativeScopedCompletedCreateRead(ctx, c, r, nw, db, p, rec)
			if e != nil {
				return zero, e
			}
			if i > 0 && failed != startFailed {
				return zero, errors.New("scoped Create recovery outcome changed")
			}
			startFailed = failed
			sha = state.ScopedLifecycleOriginalSHA256(p)
		} else {
			p, e := db.ReadRootScopedDeleteUnknownOriginal(ctx, id, r.Project, r.Bridge)
			if e != nil {
				return zero, e
			}
			created, e := nativeScopedCreateReceipt(p.CreateID)
			lineageOK, lineageErr := db.CreateNameLineageAccepts(ctx, p.Box.Project, p.Box.UUID, p.Box.Incarnation, p.Box.Name, created.Name)
			if e != nil || lineageErr != nil || !lineageOK || created.HostSHA256 != r.HostSHA256 || created.GuardSHA256 != r.GuardSHA256 || created.Project != r.Project || created.UUID != p.Box.UUID || created.Binding != p.Binding || p.NativeID != rec.NativeID || p.Box.UUID != rec.UUID || p.Box.Name != rec.Name || p.Binding != rec.Binding || rec.Start || rec.Internet || rec.BootAutostart {
				return zero, errors.New("scoped Delete original differs from completed journal")
			}
			if _, _, e = own.GetInstance(rec.Name); !api.StatusErrorCheck(e, http.StatusNotFound) {
				return zero, errors.New("scoped Delete absence unverified")
			}
			if _, _, e = c.GetNetworkACL(rec.Binding.ACL); !api.StatusErrorCheck(e, http.StatusNotFound) {
				return zero, errors.New("scoped Delete ACL absence unverified")
			}
			if e = hostshares.VerifyRetired(rec.UUID); e != nil {
				return zero, e
			}
			if e = nativeScopedLifecycleInventory(ctx, c, db, r, nw, "", "", rec.UUID); e != nil {
				return zero, e
			}
			if _, e = nativeScopedDeleteSiblingWitness(ctx, own, p); e != nil {
				return zero, e
			}
			sha = state.ScopedLifecycleOriginalSHA256(p)
		}
		if sha == "" || i > 0 && sha != originalSHA {
			return zero, errors.New("scoped lifecycle original changed")
		}
		originalSHA = sha
		if _, e = nativePeerFreshGuardCurrent(ctx, r.Project, r.Bridge); e != nil {
			return zero, e
		}
		if e = nativeScopedRecoveryIdle(ctx, own, rec.NativeID); e != nil {
			return zero, e
		}
	}
	again, e := nativeScopedCompletedLifecycleReceipt(id, kind)
	if e != nil || again != rec {
		return zero, errors.New("scoped lifecycle journal changed")
	}
	return state.ScopedLifecycleRecoveryProof{Record: rec, OriginalSHA256: originalSHA, RecoveryOnly: true, StartFailed: startFailed}, nil
}

func nativeScopedRecoveryIdle(ctx context.Context, c incus.InstanceServer, id string) error {
	if id == "" {
		return errors.New("original native ACK absent")
	}
	if e := nativeScopedCreateOriginalInactive(ctx, c, id); e != nil {
		return e
	}
	ops, e := c.GetOperations()
	if e != nil {
		return e
	}
	for _, o := range ops {
		if o.ID == "" || !o.StatusCode.IsFinal() {
			return errors.New("native Project not quiescent")
		}
	}
	return ctx.Err()
}

func nativeScopedCompletedCreateRead(ctx context.Context, c incus.InstanceServer, r nativePeerFreshJournalRecord, nw *api.Network, db *state.Store, p state.ScopedCreateOriginalProof, rec scopedLifecycleRecord) (bool, error) {
	inst, tag, e := c.UseProject(r.Project).GetInstance(rec.Name)
	if e != nil || inst == nil || tag == "" || inst.Config["volatile.uuid"] != rec.UUID {
		return false, errors.New("scoped Create exact UUID unverified")
	}
	startFailed, e := scopedCreateRecoveryPower(rec, p.Intent, inst.Status, func() (state.UnknownIncident, error) {
		return db.ReadUnknownIncident(ctx, r.Project, rec.OriginalID)
	})
	if e != nil {
		return false, e
	}
	if e = nativeScopedCreateShapeCheck(inst, p, rec.Binding.ACL, rec.BootAutostart, rec.Internet, rec.Start && !startFailed); e != nil {
		return false, e
	}
	if has, err := hostshares.InstanceShape(inst); err != nil || has != rec.Shares {
		return false, errors.New("SHARES_CREATE_RECOVERY_UNVERIFIED")
	}
	want, e := nativeLANCurrentACL(ctx, NativePrepareTarget{Project: r.Project, Network: r.Bridge, ACL: rec.Binding.ACL}, nw, nil, nil, NativePeerACLSubject{UUID: rec.UUID, IPv4: rec.Binding.IPv4, IPv6: rec.Binding.IPv6})
	if e != nil {
		return false, e
	}
	actual, at, e := c.GetNetworkACL(rec.Binding.ACL)
	if e != nil || actual == nil || at == "" || actual.Project != "default" || !reflect.DeepEqual(actual.Writable(), want.NetworkACLPut) || len(actual.UsedBy) != 1 || !nativePeerGuardOwnedURL(actual.UsedBy[0], "instances", rec.Name, r.Project) {
		return false, errors.New("completed Create ACL unverified")
	}
	// A requested-running Create still requires exact live static leases,
	// even for a verified stopped residue; do not use the preboot exception.
	if e = nativeScopedCompletedCreateLeaseCheck(c, r.Project, rec); e != nil {
		return false, e
	}
	if e = nativeScopedLifecycleInventory(ctx, c, db, r, nw, rec.Name, rec.Binding.ACL, ""); e != nil {
		return false, e
	}
	return startFailed, nil
}

// Keep the immutable requested power intent. Only a genuine terminal Start
// failure can select the separate stopped-residue outcome; other mismatches
// remain blocked. The caller still checks all native shape/ACL/lease facts.
func scopedCreateRecoveryPower(rec scopedLifecycleRecord, intent state.ScopedCreateIntent, status string, readIncident func() (state.UnknownIncident, error)) (bool, error) {
	if rec.Start != intent.Start {
		return false, errors.New("scoped Create power intent differs")
	}
	if !rec.Start && status == "Stopped" || rec.Start && (status == "Running" || status == "Ready") {
		return false, nil
	}
	if !rec.Start || status != "Stopped" || readIncident == nil {
		return false, errors.New("scoped Create final power unverified")
	}
	incident, e := readIncident()
	if e != nil || !state.ConfirmedScopedCreateStartFailure(incident) ||
		intent.CloneSourceID != "" || intent.CloneSourceName != "" || intent.CloneSnapshotID != "" || intent.ImportArtifactID != "" {
		return false, errors.New("scoped Create terminal Start failure unproved")
	}
	return true, nil
}

// The bridge lives in the default Project, but Incus GetNetworkLeases is
// Project-filtered. Read the owned instance Project, as the existing global
// Scoped Peer provenance check does. The remaining inventory/ACL checks
// deliberately retain their default/all-project Root scope.
func nativeScopedCompletedCreateLeaseCheck(c incus.InstanceServer, project string, rec scopedLifecycleRecord) error {
	if project == "" || project == "default" || rec.Project != project {
		return errors.New("scoped Create lease project mismatch")
	}
	return nativeScopedCreateLeaseCheck(c.UseProject(project), rec.Binding.Bridge, rec.Name, rec.Binding, !rec.Start)
}
