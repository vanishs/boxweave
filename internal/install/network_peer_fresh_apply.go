package install

import (
	"context"
	"errors"
	"os"
	"time"

	"github.com/lxc/incus/v7/shared/api"
)

type NativePeerFreshGuardReview struct {
	Mode, HostSHA256, Project, Bridge, NativeSHA256, GuardSHA256, ReviewSHA256 string
	IPv4CIDR, IPv6CIDR                                                         string
	IncusVersion, StoragePool, StorageDriver                                   string
	SharesDefault                                                              string `json:",omitempty"`
}

func nativePeerFreshGuardReviewFrom(host string, e nativePeerFreshEvidence) NativePeerFreshGuardReview {
	r := NativePeerFreshGuardReview{Mode: nativePeerFreshMode, HostSHA256: host, Project: e.Project, Bridge: e.Bridge,
		NativeSHA256: e.NativeSHA256, GuardSHA256: e.Guard.DigestSHA256, IPv4CIDR: e.IPv4CIDR, IPv6CIDR: e.IPv6CIDR,
		IncusVersion: e.IncusVersion, StoragePool: e.StoragePool, StorageDriver: e.StorageDriver, SharesDefault: freshSharesDefaultContract}
	r.ReviewSHA256 = nativePrepareStateDigest("fresh-guard-review-v2", r)
	return r
}

// Internal root-local native setup, not a new MCP operation. A future
// installer must hold the common maintenance lock across the whole setup.
func nativePeerFreshGuardReview(ctx context.Context) (NativePeerFreshGuardReview, error) {
	var zero NativePeerFreshGuardReview
	host, err := migrationHostDigest()
	if err != nil {
		return zero, err
	}
	e, err := nativePeerFreshCollectReadOnly(ctx, false)
	if err != nil {
		return zero, err
	}
	if err = nativePeerFreshGuardAbsent(ctx, e.Guard); err != nil {
		return zero, err
	}
	return nativePeerFreshGuardReviewFrom(host, e), nil
}

func nativePeerFreshGuardApply(ctx context.Context, approvedSHA string, approved bool, bind ...func(*os.File, nativePeerFreshJournalRecord) error) (nativePeerFreshJournalRecord, error) {
	var zero nativePeerFreshJournalRecord
	if os.Geteuid() != 0 || !approved || !nativePeerGuardSHA256Valid(approvedSHA) {
		return zero, errors.New("explicit reviewed fresh local root approval required")
	}
	review, err := nativePeerFreshGuardReview(ctx)
	if err != nil {
		return zero, err
	}
	if review.ReviewSHA256 != approvedSHA {
		return zero, errors.New("fresh guard review changed")
	}
	inspect := func(ctx context.Context) (nativePeerFreshEvidence, error) {
		var empty nativePeerFreshEvidence
		host, e := migrationHostDigest()
		if e != nil || host != review.HostSHA256 {
			return empty, errors.New("fresh guard host identity changed")
		}
		observed, e := nativePeerFreshRootSnapshot(ctx)
		if e != nil {
			return empty, e
		}
		if nativePeerFreshGuardReviewFrom(host, observed) != review {
			return empty, errors.New("fresh reviewed native evidence changed")
		}
		return observed, nil
	}
	return nativePeerFreshBootstrapOnce(ctx, nativePeerFreshJournalDir, 0, review.HostSHA256, false, os.Lstat, inspect,
		nativePeerFreshGuardAbsent, nativePeerFreshGuardInstall, NativePeerGuardKernelReadback, bind...)
}

func nativePeerFreshPlanFromRecord(r nativePeerFreshJournalRecord) (NativePeerGuardPlan, error) {
	var zero NativePeerGuardPlan
	if !nativePeerFreshJournalRecordValid(r) {
		return zero, errors.New("untrusted fresh guard record")
	}
	nw := &api.Network{Name: r.Bridge, Type: "bridge", Managed: true, Status: "Created",
		NetworkPut: api.NetworkPut{Config: api.ConfigMap{"ipv4.address": r.IPv4CIDR, "ipv6.address": r.IPv6CIDR}}}
	p, err := nativePeerFreshInitialGuard(NativePrepareTarget{Project: r.Project, Network: r.Bridge, ACL: "bw-fresh-initial-guard"}, nw)
	if err != nil {
		return zero, err
	}
	if err = nativePeerFreshEvidenceValid(nativePeerFreshEvidence{Project: r.Project, Bridge: r.Bridge, NativeSHA256: r.NativeSHA256,
		IPv4CIDR: r.IPv4CIDR, IPv6CIDR: r.IPv6CIDR, Guard: p}); err != nil || p.DigestSHA256 != r.GuardSHA256 {
		return zero, errors.New("fresh guard record cannot reproduce exact reviewed policy")
	}
	return p, nil
}

// Reproduce the exact reviewed initial policy from the fixed root-owned
// journal, not from service-owned SQLite or RPC parameters. Until N3, only
// the no-grant initial policy is supported. A conflicting table is never
// flushed or adopted.
func nativePeerFreshVerifiedPlan() (nativePeerFreshJournalRecord, NativePeerGuardPlan, error) {
	return nativePeerFreshVerifiedPlanAt(nativePeerFreshJournalDir)
}

func nativePeerFreshVerifiedPlanAt(dir string) (nativePeerFreshJournalRecord, NativePeerGuardPlan, error) {
	var r nativePeerFreshJournalRecord
	var p NativePeerGuardPlan
	if os.Geteuid() != 0 {
		return r, p, errors.New("fresh guard requires local root")
	}
	d, err := nativePeerFreshJournalOpenAt(dir, 0)
	if err != nil {
		return r, p, err
	}
	defer d.Close()
	r, err = nativePeerFreshJournalRead(d, "INITIAL_GUARD_VERIFIED")
	if err != nil {
		return r, p, err
	}
	if err = nativePeerFreshJournalVerifiedAt(dir, 0, r); err != nil {
		return r, p, err
	}
	h, err := migrationHostDigest()
	if err != nil || h != r.HostSHA256 {
		return r, p, errors.New("fresh guard host changed")
	}
	p, err = nativePeerFreshPlanFromRecord(r)
	return r, p, err
}

func nativePeerFreshGuardRestore(ctx context.Context) error {
	r, initial, err := nativePeerFreshVerifiedPlan()
	if err != nil {
		return err
	}
	p, _, err := scopedPeerBootCurrentContext(ctx, nativePeerFreshJournalDir, 0, r, initial, "")
	if err != nil {
		return err
	}
	return nativePeerFreshGuardRestorePlan(ctx, p)
}

func nativePeerFreshGuardRestorePlan(ctx context.Context, p NativePeerGuardPlan) error {
	present, err := nativePeerFreshTableLive(ctx, p)
	if err != nil {
		return err
	}
	if !present {
		if err = nativePeerFreshGuardInstall(ctx, p); err != nil {
			return err
		}
	}
	return NativePeerGuardKernelReadback(ctx, p)
}

func nativePeerFreshGuardCurrent(ctx context.Context, project, bridge string) (nativePeerFreshJournalRecord, error) {
	return nativePeerFreshGuardCurrentAt(ctx, nativePeerFreshJournalDir, project, bridge)
}

func nativePeerFreshGuardCurrentAt(ctx context.Context, dir, project, bridge string) (nativePeerFreshJournalRecord, error) {
	r, _, err := nativePeerFreshCurrentWithLAN(ctx, dir, project, bridge)
	return r, err
}

// Return the same observed LAN boundary used in the combined guard check.
// Callers must not carry it across an effect or a new dispatch.
func nativePeerFreshCurrentWithLAN(ctx context.Context, dir, project, bridge string) (nativePeerFreshJournalRecord, *nativeLANBoundary, error) {
	return readScopedGuard(ctx, dir, project, bridge, true)
}

func readScopedGuard(ctx context.Context, dir, project, bridge string, requireLAN bool) (nativePeerFreshJournalRecord, *nativeLANBoundary, error) {
	return observeScopedGuard(ctx, dir, project, bridge, requireLAN, nil)
}

type lanGuardTiming struct {
	origin, history, lan, peer time.Duration
	records                    int
}

// Only the serialized LAN preflight overlaps independent readbacks. Boot,
// recovery and transition callers retain their original observation order.
func observeScopedGuard(ctx context.Context, dir, project, bridge string, requireLAN bool, timing *lanGuardTiming) (nativePeerFreshJournalRecord, *nativeLANBoundary, error) {
	start := time.Now()
	r, p, err := nativePeerFreshVerifiedPlanAt(dir)
	if err != nil {
		return r, nil, err
	}
	if r.Project != project || r.Bridge != bridge {
		return r, nil, errors.New("fresh guard scope changed")
	}
	history := time.Now()
	current, last, err := scopedPeerBootCurrentContext(ctx, dir, 0, r, p, "")
	if err != nil {
		return r, nil, err
	}
	if timing != nil && requireLAN {
		timing.origin = history.Sub(start)
		timing.history = time.Since(history)
		timing.records = last.Sequence
		lan, e := timing.readBoth(ctx, func() (*nativeLANBoundary, error) {
			return nativeLANReady(ctx, project, bridge)
		}, func() error {
			return NativePeerGuardKernelReadback(ctx, current)
		})
		return r, lan, e
	}
	var lan *nativeLANBoundary
	if requireLAN {
		lan, err = nativeLANReady(ctx, project, bridge)
	}
	if err != nil {
		return r, nil, err
	}
	if err = NativePeerGuardKernelReadback(ctx, current); err != nil {
		return r, nil, err
	}
	return r, lan, nil
}

func (t *lanGuardTiming) readBoth(ctx context.Context, readLAN func() (*nativeLANBoundary, error), readPeer func() error) (*nativeLANBoundary, error) {
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	done := make(chan error, 1)
	go func() {
		start := time.Now()
		err := readPeer()
		t.peer = time.Since(start)
		done <- err
	}()
	start := time.Now()
	lan, err := readLAN()
	t.lan = time.Since(start)
	peerErr := <-done
	if err = errors.Join(err, peerErr, ctx.Err()); err != nil {
		return nil, err
	}
	if lan == nil {
		return nil, errors.New("missing verified LAN boundary")
	}
	return lan, nil
}
