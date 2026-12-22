package install

import (
	"context"
	"errors"
	"fmt"
	"path/filepath"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/state"
)

var errLANPowerRequired = errors.New("LAN_MIGRATION_STOP_BOXES_AND_DISABLE_AUTOSTART")

// Diagnostic only, after a failed preflight. Never authorize an effect with
// this second snapshot or replace the original refusal with a success.
func explainLANPreparation(ctx context.Context, p Plan, source BuildIdentity, cause error) error {
	s, err := state.OpenForwardSchemaSnapshot(ctx, filepath.Join(p.StateDir, "ledger.sqlite"), source.StateSchema)
	if err != nil {
		return cause
	}
	l, err := s.ReadScopedMaintenanceLedger(ctx, p.Project)
	if closeErr := s.Close(); err != nil || closeErr != nil || l.ForeignRows != 0 || l.OrphanBindings != 0 || l.OrphanFences != 0 {
		return cause
	}
	c, err := prepareClient(ctx)
	if err != nil {
		return cause
	}
	defer c.Disconnect()
	owned, err := c.UseProject(p.Project).GetInstances(api.InstanceTypeAny)
	if err != nil {
		return cause
	}
	return lanPreparationReason(l, owned, is171(source), cause)
}

func lanPreparationReason(l state.MaintenanceLedger, owned []api.Instance, legacy bool, cause error) error {
	ids := make(map[string]string, len(l.Boxes))
	for _, box := range l.Boxes {
		if box.UUID == "" || box.UUID != box.Incarnation || ids[box.Name] != "" {
			return cause
		}
		ids[box.Name] = box.UUID
	}
	need := make(map[string]bool)
	stopOnly := make(map[string]bool)
	for i := range owned {
		v := &owned[i]
		id := ids[v.Name]
		if v.Project != l.Project || id == "" || id != v.Config["volatile.uuid"] {
			return cause
		}
		delete(ids, v.Name)
		if !lanMigrationStopped(v) {
			need[id] = true
			stopOnly[id] = (v.Status == "Running" || v.Status == "Ready") && v.Config["boot.autostart"] == "false" && v.ExpandedConfig["boot.autostart"] == "false"
		}
	}
	if len(ids) != 0 || len(need) == 0 {
		return cause
	}
	var peers, forwards int
	for _, p := range l.Peers {
		if p.State != "REVOKED" && (legacy || p.State != "CONFIRMED") && (need[p.Source] || need[p.Target]) {
			peers++
		}
	}
	for _, f := range l.Forwards {
		if !legacy && stopOnly[f.Box] && f.State == "CONFIRMED" && f.ID != "" && f.ID == f.Original && f.Endpoints.PowerRetainable() {
			continue
		}
		if f.State != "REVOKED" && need[f.Box] {
			forwards++
		}
	}
	return fmt.Errorf("%w: LAN_PREPARATION_REQUIRED boxes=%d blocking_peer_rows=%d blocking_forward_rows=%d", cause, len(need), peers, forwards)
}
