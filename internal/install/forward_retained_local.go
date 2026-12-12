package install

import (
	"context"
	"errors"
	"net/http"
	"path/filepath"
	"reflect"
	"slices"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

// ForwardLocalOriginal binds the original and its exact native observation.
// The list is bounded, sorted, and complete. No raw intent or native secret
// appears in a public review.
type ForwardLocalOriginal struct {
	ID           string `json:"id"`
	SHA256       string `json:"sha256"`
	LedgerSHA256 string `json:"ledger_sha256,omitempty"`
}

func forwardLocalReviewValid(r ForwardUpgradeReview) bool {
	if len(r.RetainedLocal) == 0 {
		return true
	}
	if len(r.RetainedLocal) > 128 || len(r.RetainedLocal) != r.Pending || (r.Transition != "FORWARD" && r.Transition != "DOWNGRADE") ||
		r.RetainedCreateID != "" || r.RetainedCreateSHA != "" || r.RetainedUpdateID != "" || r.RetainedUpdateSHA != "" || len(r.PersistentBlockers) != 0 {
		return false
	}
	last := ""
	for _, o := range r.RetainedLocal {
		if !scopedLifecycleID.MatchString(o.ID) || !validRetirementReviewSHA(o.SHA256) || o.ID <= last {
			return false
		}
		if len(r.SchemaRoute) != 0 && !validRetirementReviewSHA(o.LedgerSHA256) || len(r.SchemaRoute) == 0 && o.LedgerSHA256 != "" {
			return false
		}
		last = o.ID
	}
	return true
}

func forwardLocalIDs(l state.MaintenanceLedger) ([]string, error) {
	originals := forwardBlockingOriginals(l)
	if len(originals) == 0 || len(originals) > 128 {
		return nil, errors.New("UPGRADE_LOCAL_SCOPE_UNVERIFIED")
	}
	ids := make([]string, 0, len(originals))
	boxes := map[string]bool{}
	for _, o := range originals {
		if !scopedLifecycleID.MatchString(o.ID) || o.State != "UNKNOWN" || o.Claims != 1 || o.ClaimProtection != "RETAINED" ||
			o.BoxUUID == "" || o.BoxUUID != o.Incarnation || boxes[o.BoxUUID] {
			return nil, errors.New("UPGRADE_LOCAL_SCOPE_UNVERIFIED")
		}
		matched := false
		for _, b := range l.Boxes {
			if b.UUID == o.BoxUUID && b.Incarnation == o.Incarnation && b.CreateProof && b.BindingState == "PINNED" {
				matched = true
			}
		}
		if !matched {
			return nil, errors.New("UPGRADE_LOCAL_SCOPE_UNVERIFIED")
		}
		boxes[o.BoxUUID] = true
		ids = append(ids, o.ID)
	}
	slices.Sort(ids)
	for i := 1; i < len(ids); i++ {
		if ids[i] == ids[i-1] {
			return nil, errors.New("UPGRADE_LOCAL_SCOPE_UNVERIFIED")
		}
	}
	return ids, nil
}

func forwardReadLocalOriginal(ctx context.Context, p Plan, s *state.DiagnosticSnapshot, id string) (ForwardLocalOriginal, state.LocalOriginalSeal, error) {
	var zero ForwardLocalOriginal
	var empty state.LocalOriginalSeal
	block := func() (ForwardLocalOriginal, state.LocalOriginalSeal, error) {
		return zero, empty, errors.New("UPGRADE_LOCAL_CONTAINMENT_UNVERIFIED")
	}
	if diagnosticUnitState(diagnosticSystemd(ctx, "incus.service", "LoadState", "ActiveState")) != "ACTIVE" {
		return block()
	}
	proof, err := s.ReadForwardLocalOriginal(ctx, p.Project, id)
	if err != nil || proof.Impact != state.ImpactBoxLocal {
		return block()
	}
	t := proof.Original.Target
	c, err := prepareClient(ctx)
	if err != nil {
		return block()
	}
	own := c.UseProject(p.Project)
	var before *api.Instance
	var etag string
	binding := t.LifecycleBinding
	for i := 0; i < 2; i++ {
		if t.NativeID != "" {
			if _, _, e := own.GetOperation(t.NativeID); !api.StatusErrorCheck(e, http.StatusNotFound) {
				return block()
			}
		}
		ops, e := own.GetOperations()
		if e != nil || forwardOperationInventoryError(ops) != nil {
			return block()
		}
		inst, tag, e := own.GetInstance(t.Name)
		if e != nil || tag == "" || !native.ContainedStoppedLocalInstance(inst, t.Layer, t.Name, t.UUID, binding.Bridge, binding.ACL, binding.MAC, binding.IPv4, binding.IPv6) {
			return block()
		}
		power, _, e := own.GetInstanceState(t.Name)
		if e != nil || power == nil || power.Status != "Stopped" || power.Pid > 0 {
			return block()
		}
		if i == 0 {
			before, etag = inst, tag
		} else if etag != tag || !reflect.DeepEqual(before, inst) {
			return block()
		}
	}
	if ctx.Err() != nil {
		return block()
	}
	digest := nativePrepareStateDigest("boxweave-forward-local-original-v1", proof.Original.Digest, proof.Impact, before.Writable(), before.ExpandedDevices, before.ExpandedConfig, before.Status, etag)
	return ForwardLocalOriginal{ID: id, SHA256: digest}, state.LocalOriginalSeal{ID: id, SHA256: proof.Original.Digest}, nil
}

func forwardReadLocalSet(ctx context.Context, p Plan, s *state.DiagnosticSnapshot, l state.MaintenanceLedger) ([]ForwardLocalOriginal, []state.LocalOriginalSeal, error) {
	ids, e := forwardLocalIDs(l)
	if e != nil {
		return nil, nil, e
	}
	out := make([]ForwardLocalOriginal, 0, len(ids))
	seals := make([]state.LocalOriginalSeal, 0, len(ids))
	for _, id := range ids {
		observed, seal, e := forwardReadLocalOriginal(ctx, p, s, id)
		if e != nil {
			return nil, nil, e
		}
		out = append(out, observed)
		seals = append(seals, seal)
	}
	return out, seals, nil
}

func forwardReviewLocalSet(ctx context.Context, p Plan, l state.MaintenanceLedger, version int, route []state.ForwardSchemaStep) ([]ForwardLocalOriginal, error) {
	s, e := state.OpenForwardSchemaSnapshot(ctx, filepath.Join(p.StateDir, "ledger.sqlite"), version)
	if e != nil {
		return nil, e
	}
	out, seals, e := forwardReadLocalSet(ctx, p, s, l)
	if e == nil {
		if len(route) == 1 {
			for i := range out {
				out[i].LedgerSHA256 = seals[i].SHA256
			}
			_, e = s.ForwardMigrationDigest(ctx, route[0], version, seals...)
		} else {
			_, e = s.ForwardUpgradeDigestRetainingLocal(ctx, p.Project, seals)
		}
	}
	ce := s.Close()
	if e != nil {
		return nil, e
	}
	return out, ce
}
