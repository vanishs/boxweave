package install

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"slices"
	"strings"

	"github.com/vanishs/boxweave/internal/lanpolicy"
)

// nativeLANInstalledUplink pins a root-reviewed uplink by exact live identity.
// Name/index/group/address must all match at boot or activation fails closed.
type nativeLANInstalledUplink struct {
	Name    string `json:"name"`
	Index   int    `json:"index"`
	Group   string `json:"group"`
	Address string `json:"address"`
}

func nativeLANUplinkReviewDigest(uplinks []nativeLANInstalledUplink) string {
	sorted := slices.Clone(uplinks)
	slices.SortFunc(sorted, func(a, b nativeLANInstalledUplink) int {
		if c := strings.Compare(a.Name, b.Name); c != 0 {
			return c
		}
		return a.Index - b.Index
	})
	return nativePrepareStateDigest("native-lan-uplink-review-v1", sorted)
}

func nativeLANInstalledUplinksFromLinks(links []nativeLANLink) ([]nativeLANInstalledUplink, error) {
	if len(links) > 128 {
		return nil, errors.New("unbounded LAN uplink review")
	}
	out := make([]nativeLANInstalledUplink, 0, len(links))
	seen := map[string]bool{}
	for _, link := range links {
		if link.Name == "" || link.Index <= 0 || link.Group == "" || link.Group == "default" || link.Group == "0" {
			return nil, errors.New("reviewed uplink missing exclusive identity")
		}
		if seen[link.Name] {
			return nil, errors.New("duplicate reviewed uplink name")
		}
		seen[link.Name] = true
		out = append(out, nativeLANInstalledUplink{
			Name: link.Name, Index: link.Index, Group: link.Group, Address: link.Address,
		})
	}
	slices.SortFunc(out, func(a, b nativeLANInstalledUplink) int {
		if c := strings.Compare(a.Name, b.Name); c != 0 {
			return c
		}
		return a.Index - b.Index
	})
	return out, nil
}

func nativeLANResolveReviewedUplinks(host nativeLANHostInventory, want []nativeLANInstalledUplink) ([]nativeLANLink, error) {
	return nativeLANResolveReviewedUplinksOpts(host, want, false)
}

// nativeLANResolveReviewedUplinksAllowIndexDrift matches name/group/address and
// accepts a live ifindex change. Nested container stop/start renumbers links;
// boot must recompile with the live index while keeping the reviewed identity.
func nativeLANResolveReviewedUplinksAllowIndexDrift(host nativeLANHostInventory, want []nativeLANInstalledUplink) ([]nativeLANLink, error) {
	return nativeLANResolveReviewedUplinksOpts(host, want, true)
}

func nativeLANResolveReviewedUplinksOpts(host nativeLANHostInventory, want []nativeLANInstalledUplink, allowIndexDrift bool) ([]nativeLANLink, error) {
	if len(want) > 128 {
		return nil, errors.New("unbounded stored uplink review")
	}
	byName := map[string]nativeLANLink{}
	for _, link := range host.Links {
		if byName[link.Name].Index != 0 {
			return nil, errors.New("ambiguous host link name during uplink resolve")
		}
		byName[link.Name] = link
	}
	out := make([]nativeLANLink, 0, len(want))
	for _, u := range want {
		link := byName[u.Name]
		if link.Index == 0 || link.Group != u.Group || link.Address != u.Address {
			return nil, fmt.Errorf("reviewed uplink %q drifted or missing", u.Name)
		}
		if !allowIndexDrift && link.Index != u.Index {
			return nil, fmt.Errorf("reviewed uplink %q drifted or missing", u.Name)
		}
		out = append(out, link)
	}
	return out, nil
}

func nativeLANInventoryForPolicy(work nativeLANWorkloadInventory, top nativeLANReconciled) lanpolicy.Inventory {
	return lanpolicy.Inventory{Own: work.Own, Foreign: work.Foreign, Host: top.HostAddresses}
}

// nativeLANReconstructPlans rebuilds fence/guard from live topology and the
// durable installed policy. Digests must match exactly or restoration refuses.
func nativeLANReconstructPlans(ctx context.Context, p nativeLANInstalledPolicy) (nativeLANRouteGuardPlan, nativeLANRouteGuardPlan, error) {
	var zero nativeLANRouteGuardPlan
	hostID, err := migrationHostDigest()
	if err != nil {
		return zero, zero, err
	}
	work, err := nativeLANWorkloadSnapshot(ctx, NativePrepareTarget{Project: p.Project, Network: p.Bridge, ACL: "bw-lan-boot"})
	if err != nil {
		return zero, zero, err
	}
	host, err := nativeLANHostSnapshot(ctx)
	if err != nil {
		return zero, zero, err
	}
	return nativeLANReconstructPlansFrom(p, hostID, work, host)
}

// nativeLANReconstructPlansFrom is the pure reconstruction seam used by boot
// and by focused tests with fixture inventories.
func nativeLANReconstructPlansFrom(p nativeLANInstalledPolicy, hostID string,
	work nativeLANWorkloadInventory, host nativeLANHostInventory) (nativeLANRouteGuardPlan, nativeLANRouteGuardPlan, error) {
	var zero nativeLANRouteGuardPlan
	if err := nativeLANInstalledPolicyValid(p); err != nil {
		return zero, zero, err
	}
	if hostID == "" || hostID != p.HostSHA256 {
		return zero, zero, errors.New("LAN installed policy host identity drifted")
	}
	target := NativePrepareTarget{Project: p.Project, Network: p.Bridge, ACL: "bw-lan-boot"}
	uplinks, err := nativeLANResolveReviewedUplinks(host, p.Uplinks)
	if err != nil {
		return zero, zero, err
	}
	top, err := nativeLANReconcile(target, work, host, uplinks)
	if err != nil {
		return zero, zero, err
	}
	inv := nativeLANInventoryForPolicy(work, top)
	if nativeLANInventoryDigest(inv) != p.InventoryDigest {
		return zero, zero, errors.New("LAN installed policy inventory digest drifted")
	}
	fence, err := nativeLANRouteGuardFenceCompile(target, work, host)
	if err != nil {
		return zero, zero, err
	}
	guard, err := nativeLANRouteGuardCompile(target, work, host, uplinks)
	if err != nil {
		return zero, zero, err
	}
	if fence.Table != p.Table || guard.Table != p.Table ||
		fence.DigestSHA256 != p.FenceSHA256 || guard.DigestSHA256 != p.GuardSHA256 {
		return zero, zero, errors.New("reconstructed LAN plans disagree with installed policy")
	}
	return fence, guard, nil
}

// Successful full table inventory is required for absence. A failed
// list-table command is NOT proof of absence. Refuse foreign bw_lan tables.
func nativeLANRouteGuardTablePresent(raw []byte, expected string) (bool, error) {
	if len(raw) == 0 || len(raw) > 1<<20 || !nativeLANRouteGuardTable.MatchString(expected) {
		return false, errors.New("missing or unsafe LAN nft table inventory")
	}
	var root map[string][]map[string]json.RawMessage
	if err := json.Unmarshal(raw, &root); err != nil || len(root) != 1 || len(root["nftables"]) == 0 || len(root["nftables"]) > 4096 {
		return false, errors.New("invalid nft table inventory")
	}
	found, meta := false, false
	seen := map[string]bool{}
	for _, entry := range root["nftables"] {
		if len(entry) != 1 {
			return false, errors.New("ambiguous nft inventory object")
		}
		for key, value := range entry {
			var obj map[string]any
			if json.Unmarshal(value, &obj) != nil {
				return false, errors.New("invalid nft inventory object")
			}
			if key == "metainfo" {
				if meta || len(seen) > 0 || len(obj) != 3 || obj["json_schema_version"] != float64(1) {
					return false, errors.New("untrusted nft inventory schema")
				}
				meta = true
				continue
			}
			if key != "table" || !meta || len(obj) != 3 {
				return false, errors.New("unexpected nft inventory object")
			}
			family, ok := obj["family"].(string)
			name, ok2 := obj["name"].(string)
			if !ok || !ok2 || family == "" || name == "" || nativePeerGuardValidHandle(obj["handle"], map[float64]bool{}) != nil || seen[family+"/"+name] {
				return false, errors.New("untrusted or duplicate nft table")
			}
			seen[family+"/"+name] = true
			if strings.HasPrefix(name, "bw_lan_") {
				if family != "inet" || name != expected || found {
					return false, errors.New("foreign or stale LAN route guard table")
				}
				found = true
			}
		}
	}
	if !meta {
		return false, errors.New("missing nft inventory metadata")
	}
	return found, nil
}

func nativeLANRouteGuardTableLive(ctx context.Context, table string) (bool, error) {
	if os.Geteuid() != 0 || !nativeLANRouteGuardTable.MatchString(table) {
		return false, errors.New("untrusted LAN route guard table observation")
	}
	raw, err := nativeLANRouteGuardListTablesJSON(ctx)
	if err != nil {
		return false, err
	}
	return nativeLANRouteGuardTablePresent(raw, table)
}

// nativeLANRouteGuardListTablesJSON returns a full nft -j -a list tables
// inventory. Failed inventory is not proof of absence.
func nativeLANRouteGuardListTablesJSON(ctx context.Context) ([]byte, error) {
	if os.Geteuid() != 0 {
		return nil, errors.New("native nft table inventory requires local root")
	}
	cmd := exec.CommandContext(ctx, "/usr/sbin/nft", "-j", "-a", "list", "tables")
	cmd.Env = []string{"LC_ALL=C", "PATH=/usr/sbin:/usr/bin:/sbin:/bin"}
	var data bytes.Buffer
	cmd.Stdout = &nativePeerGuardLimitWriter{dst: &data, max: 1 << 20}
	cmd.Stderr = io.Discard
	if err := cmd.Run(); err != nil {
		return nil, errors.New("native nft table inventory unavailable")
	}
	return data.Bytes(), nil
}

// nativeLANRouteGuardAnyLANTableLive reports whether any inet bw_lan_* table
// exists. Used to refuse forward migrate after an interrupted prior apply
// that left a guard table without durable installed policy.
func nativeLANRouteGuardAnyLANTableLive(ctx context.Context) (bool, error) {
	raw, err := nativeLANRouteGuardListTablesJSON(ctx)
	if err != nil {
		return false, err
	}
	return nativeLANRouteGuardAnyLANTablePresent(raw)
}

// nativeLANRouteGuardAnyLANTablePresent parses a full table inventory and
// returns whether any inet bw_lan_* name is present. Inventory failure is
// never treated as absence.
func nativeLANRouteGuardAnyLANTablePresent(raw []byte) (bool, error) {
	if len(raw) == 0 || len(raw) > 1<<20 {
		return false, errors.New("missing or unsafe LAN nft table inventory")
	}
	var root map[string][]map[string]json.RawMessage
	if err := json.Unmarshal(raw, &root); err != nil || len(root) != 1 || len(root["nftables"]) == 0 || len(root["nftables"]) > 4096 {
		return false, errors.New("invalid nft table inventory")
	}
	found, meta := false, false
	seen := map[string]bool{}
	for _, entry := range root["nftables"] {
		if len(entry) != 1 {
			return false, errors.New("ambiguous nft inventory object")
		}
		for key, value := range entry {
			var obj map[string]any
			if json.Unmarshal(value, &obj) != nil {
				return false, errors.New("invalid nft inventory object")
			}
			if key == "metainfo" {
				if meta || len(seen) > 0 || len(obj) != 3 || obj["json_schema_version"] != float64(1) {
					return false, errors.New("untrusted nft inventory schema")
				}
				meta = true
				continue
			}
			if key != "table" || !meta || len(obj) != 3 {
				return false, errors.New("unexpected nft inventory object")
			}
			family, ok := obj["family"].(string)
			name, ok2 := obj["name"].(string)
			if !ok || !ok2 || family == "" || name == "" || nativePeerGuardValidHandle(obj["handle"], map[float64]bool{}) != nil || seen[family+"/"+name] {
				return false, errors.New("untrusted or duplicate nft table")
			}
			seen[family+"/"+name] = true
			if strings.HasPrefix(name, "bw_lan_") {
				if family != "inet" || !nativeLANRouteGuardTable.MatchString(name) {
					return false, errors.New("foreign or malformed LAN route guard table")
				}
				found = true
			}
		}
	}
	if !meta {
		return false, errors.New("missing nft inventory metadata")
	}
	return found, nil
}

func nativeLANRouteGuardObserveLive(ctx context.Context, table string, fence, guard nativeLANRouteGuardPlan) (nativeLANRouteGuardPresence, string, error) {
	live, err := nativeLANRouteGuardTableLive(ctx, table)
	if err != nil {
		return nativeLANRouteGuardUncertain, "", err
	}
	if !live {
		return nativeLANRouteGuardAbsent, "", nil
	}
	if err := nativeLANRouteGuardKernelReadback(ctx, fence); err == nil {
		return nativeLANRouteGuardPresent, fence.DigestSHA256, nil
	}
	if err := nativeLANRouteGuardKernelReadback(ctx, guard); err == nil {
		return nativeLANRouteGuardPresent, guard.DigestSHA256, nil
	}
	return nativeLANRouteGuardForeign, "", nil
}

func nativeLANRouteGuardLiveAdapters(fence, guard nativeLANRouteGuardPlan) (
	nativeLANRouteGuardObserve, nativeLANRouteGuardWitness, nativeLANRouteGuardBatch) {
	observe := func(ctx context.Context, table string) (nativeLANRouteGuardPresence, string, error) {
		return nativeLANRouteGuardObserveLive(ctx, table, fence, guard)
	}
	witness := func(ctx context.Context, plan nativeLANRouteGuardPlan) error {
		return nativeLANRouteGuardKernelReadback(ctx, plan)
	}
	return observe, witness, nativeLANRouteGuardFixedNftBatch
}

// scopedLANGuardBootAfterPeer restores the topology LAN route guard after the
// Peer bridge guard. Absent policy keeps legacy boot. Present policy restores
// from durable fence/guard plans so boot never connects to Incus (Incus
// Requires this unit; socket activation would deadlock). When durable plans
// are missing and Incus is already ACTIVE, live reconstruct seals plans once.
func scopedLANGuardBootAfterPeer(ctx context.Context) error {
	return scopedLANGuardBootAfterPeerAt(ctx, nativeLANRouteGuardRootJournalDir, 0)
}

func scopedLANGuardBootAfterPeerAt(ctx context.Context, dir string, uid uint32) error {
	p, err := nativeLANInstalledPolicyLoadAt(dir, uid)
	if errors.Is(err, os.ErrNotExist) {
		return nil
	}
	if err != nil {
		return err
	}
	if _, err := os.Lstat("/sys/class/net/" + p.Bridge); err != nil {
		if errors.Is(err, os.ErrNotExist) {
			// Peer restore already finished. Incus-managed bridges appear only
			// after the daemon starts; lifecycle re-runs LAN restore then.
			fmt.Fprintln(os.Stderr, "LAN_BOOT_DEFER_UNTIL_BRIDGE:", p.Bridge)
			return nil
		}
		return err
	}
	if err := nativeLANReapplyInstalledGroups(ctx, p); err != nil {
		return fmt.Errorf("LAN boot group reapply refused: %w", err)
	}
	fence, guard, p, err := nativeLANBootPlansForRestore(ctx, dir, uid, p)
	if err != nil {
		return err
	}
	observe, witness, write := nativeLANRouteGuardLiveAdapters(fence, guard)
	err = nativeLANRouteGuardBootRestore(ctx, dir, uid, fence, guard, observe, witness, write)
	if err == nil {
		return nil
	}
	// Nested restart can leave a stale same-name table whose rules no longer
	// match fence/guard digests (ifindex renumber). Only an exact owned
	// policy table name is eligible for atomic fence-first replace. Unproven
	// or foreign occupancy is left untouched and boot refuses.
	if !errors.Is(err, errLANRouteGuardForeignTable) {
		return err
	}
	if !nativeLANRouteGuardTable.MatchString(p.Table) || fence.Table != p.Table || guard.Table != p.Table {
		return fmt.Errorf("LAN boot refused: unproven nft table occupancy (left intact): %w", err)
	}
	return nativeLANRouteGuardBootReplaceOwnedStale(ctx, p, fence, guard, observe, witness, write)
}

// nativeLANRouteGuardBootReplaceOwnedStale atomically replaces a same-name
// table that failed fence/guard readback under the durable installed policy.
// Protection continuity uses one nft batch (delete+fence install) then guard
// replace; bare delete without a following install is never used.
func nativeLANRouteGuardBootReplaceOwnedStale(ctx context.Context, p nativeLANInstalledPolicy,
	fence, guard nativeLANRouteGuardPlan,
	observe nativeLANRouteGuardObserve, witness nativeLANRouteGuardWitness,
	write nativeLANRouteGuardBatch) error {
	if observe == nil || witness == nil || write == nil {
		return errors.New("LAN boot owned-stale replace missing observe/witness/write")
	}
	if err := nativeLANInstalledPolicyValid(p); err != nil {
		return err
	}
	if p.Table != fence.Table || p.Table != guard.Table || fence.Table != guard.Table {
		return errors.New("LAN boot owned-stale replace refused: unproven table occupancy (left intact)")
	}
	if fence.DigestSHA256 != p.FenceSHA256 || guard.DigestSHA256 != p.GuardSHA256 {
		return errors.New("LAN boot owned-stale replace refused: plan digests disagree with policy")
	}
	presence, _, err := observe(ctx, p.Table)
	if err != nil {
		return err
	}
	if presence != nativeLANRouteGuardForeign {
		return fmt.Errorf("LAN boot owned-stale replace refused: presence=%s", presence)
	}
	// Fence-first: one nft batch reclaims the name into the restrictive fence
	// (never a multi-step delete-then-absent gap), then fence→guard replace.
	reclaim, err := nativeLANRouteGuardReclaimBatch(fence)
	if err != nil {
		return err
	}
	if err := write(ctx, reclaim); err != nil {
		return fmt.Errorf("LAN boot owned-stale fence reclaim UNKNOWN; table left as observed: %w", err)
	}
	if err := witness(ctx, fence); err != nil {
		return fmt.Errorf("LAN boot owned-stale fence witness refused; leave restrictive fence: %w", err)
	}
	guardReplace, err := nativeLANRouteGuardReplaceBatch(fence, guard)
	if err != nil {
		return err
	}
	if err := write(ctx, guardReplace); err != nil {
		return fmt.Errorf("LAN boot owned-stale guard replace UNKNOWN; leave fence: %w", err)
	}
	if err := witness(ctx, guard); err != nil {
		return fmt.Errorf("LAN boot owned-stale guard witness refused; leave restrictive state: %w", err)
	}
	return nil
}

// nativeLANBootPlansForRestore returns fence/guard for pre-Incus boot and the
// effective installed policy (possibly refreshed). Prefers live recompile from
// durable workload + live host with ifindex drift allowed. Live uplink
// identity failure refuses closed and never falls back to cached plans. Other
// live compile failures fall through to durable sealed plans so nft restore
// can continue without rewriting groups from an unverified inventory.
func nativeLANBootPlansForRestore(ctx context.Context, dir string, uid uint32, p nativeLANInstalledPolicy) (nativeLANRouteGuardPlan, nativeLANRouteGuardPlan, nativeLANInstalledPolicy, error) {
	var zero nativeLANRouteGuardPlan
	work, workErr := nativeLANInstalledWorkloadLoadAt(dir, uid)
	host, hostErr := nativeLANHostSnapshot(ctx)
	if workErr == nil && hostErr == nil {
		resolved, err := nativeLANResolveReviewedUplinksAllowIndexDrift(host, p.Uplinks)
		if err != nil {
			// Ka: live device identity failure must not silently use cached plans.
			return zero, zero, p, fmt.Errorf("LAN boot live uplink identity refused (no cached-plan fallback): %w", err)
		}
		target := NativePrepareTarget{Project: p.Project, Network: p.Bridge, ACL: "bw-lan-boot"}
		// Boot nft restore encodes owner+uplink only. Ephemeral bridge ports
		// (and empty sealed NIC inventories with live veths) must not block
		// ifindex renumber recompile; activation/migrate stay strict.
		fence, err1 := nativeLANRouteGuardFenceCompileAllowPortDrift(target, work, host)
		guard, err2 := nativeLANRouteGuardCompileAllowPortDrift(target, work, host, resolved)
		if err1 == nil && err2 == nil && fence.Table == p.Table && guard.Table == p.Table {
			liveUplinks, uerr := nativeLANInstalledUplinksFromLinks(resolved)
			if uerr != nil {
				return zero, zero, p, fmt.Errorf("LAN boot live uplink seal refused: %w", uerr)
			}
			liveReview := nativeLANUplinkReviewDigest(liveUplinks)
			if fence.DigestSHA256 == p.FenceSHA256 && guard.DigestSHA256 == p.GuardSHA256 && liveReview == p.ReviewDigest {
				return fence, guard, p, nil
			}
			updated := p
			updated.FenceSHA256 = fence.DigestSHA256
			updated.GuardSHA256 = guard.DigestSHA256
			updated.Uplinks = liveUplinks
			updated.ReviewDigest = liveReview
			if err := nativeLANInstalledPolicyReplaceAt(dir, uid, updated); err != nil {
				return zero, zero, p, fmt.Errorf("LAN boot policy digest refresh refused: %w", err)
			}
			if err := nativeLANInstalledPlansReplaceAt(dir, uid, updated, fence, guard); err != nil {
				return zero, zero, p, fmt.Errorf("LAN boot plan refresh refused: %w", err)
			}
			// Return refreshed policy so owned-stale replace witnesses against
			// the same digests just sealed (not the pre-refresh snapshot).
			return fence, guard, updated, nil
		}
		// Live uplink identity held; compile failure falls through to durable
		// plans rather than refusing the whole boot unit.
	}
	fence, guard, err := nativeLANInstalledPlansLoadAt(dir, uid, p)
	if err == nil {
		return fence, guard, p, nil
	}
	if !errors.Is(err, os.ErrNotExist) {
		return zero, zero, p, fmt.Errorf("LAN boot durable plans refused: %w", err)
	}
	if !nativeLANIncusDaemonActive(ctx) {
		return zero, zero, p, errors.New("LAN boot durable plans absent and Incus inactive; refuse socket activation")
	}
	fence, guard, err = nativeLANReconstructPlans(ctx, p)
	if err != nil {
		return zero, zero, p, fmt.Errorf("LAN boot reconstruction refused: %w", err)
	}
	if err := nativeLANInstalledPlansStoreAt(dir, uid, p, fence, guard); err != nil {
		return zero, zero, p, fmt.Errorf("LAN boot plan seal refused: %w", err)
	}
	if workErr != nil {
		if w, werr := nativeLANWorkloadSnapshot(ctx, NativePrepareTarget{Project: p.Project, Network: p.Bridge, ACL: "bw-lan-boot"}); werr == nil {
			_ = nativeLANInstalledWorkloadStoreAt(dir, uid, w)
		}
	}
	return fence, guard, p, nil
}

// nativeLANTopologyActivate installs the fence-first topology guard and stores
// the durable installed policy. It does not rewrite Box ACLs. Callers must
// supply root-reviewed uplinks; MCP cannot authorize this path.
func nativeLANTopologyActivate(ctx context.Context, target NativePrepareTarget, reviewed []nativeLANLink, originalID string) (nativeLANInstalledPolicy, error) {
	var zero nativeLANInstalledPolicy
	if os.Geteuid() != 0 {
		return zero, errors.New("LAN topology activation requires local root")
	}
	hostID, err := migrationHostDigest()
	if err != nil {
		return zero, err
	}
	uplinks, err := nativeLANInstalledUplinksFromLinks(reviewed)
	if err != nil {
		return zero, err
	}
	reviewDigest := nativeLANUplinkReviewDigest(uplinks)
	work, err := nativeLANWorkloadSnapshot(ctx, target)
	if err != nil {
		return zero, err
	}
	if owned := nativeLANMigrateOwnedNICs(target, work); len(owned) > 0 {
		return zero, fmt.Errorf("LAN topology activate refused: %d owned Box(es) present; use migrate", len(owned))
	}
	host, err := nativeLANHostSnapshot(ctx)
	if err != nil {
		return zero, err
	}
	resolved, err := nativeLANResolveReviewedUplinks(host, uplinks)
	if err != nil {
		return zero, err
	}
	top, err := nativeLANReconcile(target, work, host, resolved)
	if err != nil {
		return zero, err
	}
	inv := nativeLANInventoryForPolicy(work, top)
	inventoryDigest := nativeLANInventoryDigest(inv)
	fence, err := nativeLANRouteGuardFenceCompile(target, work, host)
	if err != nil {
		return zero, err
	}
	guard, err := nativeLANRouteGuardCompile(target, work, host, resolved)
	if err != nil {
		return zero, err
	}
	scope := nativeLANRouteGuardJournalScope{
		OriginalID:      originalID,
		Project:         target.Project,
		Bridge:          target.Network,
		PolicyIdentity:  nativeEgressPolicyTopologyLANV1,
		InventoryDigest: inventoryDigest,
		ReviewDigest:    reviewDigest,
		FenceSHA256:     fence.DigestSHA256,
		GuardSHA256:     guard.DigestSHA256,
	}
	observe, witness, write := nativeLANRouteGuardLiveAdapters(fence, guard)
	receipt, err := nativeLANRouteGuardJournaledInstallOnce(ctx, nativeLANRouteGuardRootJournalDir, 0,
		scope, fence, guard, observe, witness, write, nil)
	if err != nil || !receipt.GuardStepVerified {
		return zero, fmt.Errorf("LAN topology guard activation refused: %w", err)
	}
	policy := nativeLANInstalledPolicy{
		Schema:          1,
		Identity:        nativeEgressPolicyTopologyLANV1,
		Project:         target.Project,
		Bridge:          target.Network,
		BridgeGroup:     top.Owner.Group,
		HostSHA256:      hostID,
		InventoryDigest: inventoryDigest,
		InventorySealed: true,
		ReviewDigest:    reviewDigest,
		FenceSHA256:     fence.DigestSHA256,
		GuardSHA256:     guard.DigestSHA256,
		Table:           guard.Table,
		Uplinks:         uplinks,
	}
	if err := nativeLANInstalledPolicyStoreAt(nativeLANRouteGuardRootJournalDir, 0, policy); err != nil {
		return zero, fmt.Errorf("LAN topology guard installed but policy store refused: %w", err)
	}
	if err := nativeLANInstalledPlansStoreAt(nativeLANRouteGuardRootJournalDir, 0, policy, fence, guard); err != nil {
		return zero, fmt.Errorf("LAN topology guard installed but plan store refused: %w", err)
	}
	if err := nativeLANInstalledWorkloadStoreAt(nativeLANRouteGuardRootJournalDir, 0, work); err != nil {
		return zero, fmt.Errorf("LAN topology guard installed but workload store refused: %w", err)
	}
	if err := nativeLANInstalledInventoryStoreAt(nativeLANRouteGuardRootJournalDir, 0, inv, inventoryDigest); err != nil {
		return zero, fmt.Errorf("LAN topology guard installed but inventory seal refused: %w", err)
	}
	return policy, nil
}
