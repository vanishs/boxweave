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
	"os"
	"path/filepath"
	"runtime"
	"slices"
	"strings"
	"sync"
	"syscall"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/networklimits"
	"github.com/vanishs/boxweave/internal/state"
	"golang.org/x/sys/unix"
)

// A separate append-only Root policy log. Its records contain typed
// members/grants, never executable nft syntax. A complete journal without
// a published policy is still uncertain and may not be restored at boot.
type scopedPeerBootPolicy struct {
	Schema, Sequence                                                int
	OriginalID, HostSHA256, Project, Bridge, PreviousSHA256         string
	SourceUUID, TargetUUID                                          string
	Allow                                                           bool
	BeforeSHA256, AfterSHA256, ProofSHA256, PlanSHA256, FinalSHA256 string
	Members                                                         []NativePeerGuardMember
	Active                                                          []state.PeerGrantBinding
}

const scopedPeerBootPolicyLimit = networklimits.ScopedPeerHistoryLimit

func scopedPeerBootPolicyName(n int) string { return fmt.Sprintf("policy-%08d.json", n) }

func scopedPeerBootRead(d *os.File, uid uint32, name string) (scopedPeerBootPolicy, error) {
	p, _, e := scopedPeerBootReadDigest(d, uid, name)
	return p, e
}

// Hash the already validated canonical bytes using the exact existing v2
// nativePrepareStateDigest framing. Avoid a second marshaling of the validated record.
func scopedPeerBootReadDigest(d *os.File, uid uint32, name string) (scopedPeerBootPolicy, string, error) {
	var zero scopedPeerBootPolicy
	fd, e := unix.Openat(int(d.Fd()), name, unix.O_RDONLY|unix.O_NONBLOCK|unix.O_NOFOLLOW|unix.O_CLOEXEC, 0)
	if e != nil {
		return zero, "", e
	}
	f := os.NewFile(uintptr(fd), name)
	defer f.Close()
	st, e := f.Stat()
	if e != nil {
		return zero, "", e
	}
	sys, ok := st.Sys().(*syscall.Stat_t)
	if !ok || sys.Uid != uid || sys.Nlink != 1 || !st.Mode().IsRegular() || st.Mode().Perm() != 0600 {
		return zero, "", errors.New("untrusted boot policy inode")
	}
	b, e := io.ReadAll(io.LimitReader(f, 262145))
	if e != nil || len(b) > 262144 {
		return zero, "", errors.New("oversized boot policy")
	}
	var p scopedPeerBootPolicy
	if json.Unmarshal(b, &p) != nil {
		return zero, "", errors.New("invalid boot policy")
	}
	canonical, e := json.Marshal(p)
	if e != nil || !bytes.Equal(b, append(canonical, '\n')) {
		return zero, "", errors.New("noncanonical boot policy")
	}
	h := sha256.New()
	h.Write([]byte("\"scoped-peer-boot-policy-v2\"\n"))
	h.Write(b)
	return p, hex.EncodeToString(h.Sum(nil)), nil
}
func scopedPeerBootWrite(d *os.File, p scopedPeerBootPolicy) error {
	b, e := json.Marshal(p)
	if e != nil || len(b) > 262143 {
		return errors.New("invalid boot policy length")
	}
	fd, e := unix.Openat(int(d.Fd()), scopedPeerBootPolicyName(p.Sequence), unix.O_WRONLY|unix.O_CREAT|unix.O_EXCL|unix.O_NOFOLLOW|unix.O_CLOEXEC, 0600)
	if e != nil {
		return e
	}
	f := os.NewFile(uintptr(fd), "boot policy")
	_, e = f.Write(append(b, '\n'))
	if e == nil {
		e = f.Sync()
	}
	ce := f.Close()
	if e != nil {
		return e
	}
	if ce != nil {
		return ce
	}
	return d.Sync()
}
func scopedPeerBootPolicyIdentity(r nativePeerFreshJournalRecord, p scopedPeerBootPolicy) error {
	if p.Schema != 2 || p.Sequence < 1 || p.Sequence > scopedPeerBootPolicyLimit || !scopedLifecycleID.MatchString(p.OriginalID) || p.HostSHA256 != r.HostSHA256 || p.Project != r.Project || p.Bridge != r.Bridge ||
		!scopedPeerUUID.MatchString(p.SourceUUID) || !scopedPeerUUID.MatchString(p.TargetUUID) || p.SourceUUID == p.TargetUUID {
		return errors.New("untrusted boot policy identity")
	}
	for _, h := range []string{p.PreviousSHA256, p.BeforeSHA256, p.AfterSHA256, p.ProofSHA256, p.PlanSHA256, p.FinalSHA256} {
		if !nativePeerGuardSHA256Valid(h) {
			return errors.New("invalid boot policy digest")
		}
	}
	return nil
}

func scopedPeerBootCompile(r nativePeerFreshJournalRecord, p scopedPeerBootPolicy) (NativePeerGuardPlan, error) {
	if e := scopedPeerBootPolicyIdentity(r, p); e != nil {
		return NativePeerGuardPlan{}, e
	}
	return scopedPeerBootCompileProjection(r, p)
}

func scopedPeerBootCompileProjection(r nativePeerFreshJournalRecord, p scopedPeerBootPolicy) (NativePeerGuardPlan, error) {
	nw := &api.Network{Name: r.Bridge, Type: "bridge", Managed: true, Status: "Created", NetworkPut: api.NetworkPut{Config: api.ConfigMap{"ipv4.address": r.IPv4CIDR, "ipv6.address": r.IPv6CIDR}}}
	target := NativePrepareTarget{Project: r.Project, Network: r.Bridge, ACL: "bw-fresh-initial-guard"}
	if len(p.Active) == 0 && len(p.Members) == 0 {
		return nativePeerFreshInitialGuard(target, nw)
	}
	return NativePeerGuardFromSnapshot(target, nw, p.Members, p.Active, nil)
}

// Reuse pure compilation only within a single full history scan of the
// same trusted installation. Two entries cover repeated grant/revoke churn
// without retaining an unbounded number of full member inventories.
// Never cache journal checks, policy identity, digest or transition authority.
type scopedPeerBootCompileCache struct {
	root    nativePeerFreshJournalRecord
	entries [2]struct {
		valid   bool
		members []NativePeerGuardMember
		active  []state.PeerGrantBinding
		plan    NativePeerGuardPlan
	}
	next int
}

func (c *scopedPeerBootCompileCache) compile(r nativePeerFreshJournalRecord, p scopedPeerBootPolicy) (NativePeerGuardPlan, error) {
	if e := scopedPeerBootPolicyIdentity(r, p); e != nil {
		return NativePeerGuardPlan{}, e
	}
	if c.root != r {
		*c = scopedPeerBootCompileCache{root: r}
	}
	for _, v := range c.entries {
		if v.valid && slices.Equal(v.members, p.Members) && slices.Equal(v.active, p.Active) {
			return v.plan, nil
		}
	}
	plan, e := scopedPeerBootCompileProjection(r, p)
	if e != nil {
		return NativePeerGuardPlan{}, e
	}
	v := &c.entries[c.next]
	v.valid = true
	v.members = slices.Clone(p.Members)
	v.active = slices.Clone(p.Active)
	v.plan = plan
	c.next = (c.next + 1) % len(c.entries)
	return plan, nil
}

// Independently validate the complete immutable step chain against the
// typed boot policy. No current ACL plan or service-owned DB is needed
// before Incus starts. This does not grant any mutation authority.
func scopedPeerBootJournal(dir string, uid uint32, p scopedPeerBootPolicy) error {
	d, e := nativePeerFreshJournalOpenAt(filepath.Join(dir, "peer-"+p.OriginalID), uid)
	if e != nil {
		return e
	}
	defer d.Close()
	names, e := d.Readdirnames(-1)
	if e != nil || len(names) != 9 {
		return errors.New("incomplete boot original journal")
	}
	final, e := scopedPeerEffectRead(d, uid, "complete.json")
	if e != nil || final.Schema != 2 || final.Status != "COMPLETE_VERIFIED" || final.Index != 4 ||
		final.OriginalID != p.OriginalID || final.Project != p.Project || final.Bridge != p.Bridge ||
		final.SourceUUID != p.SourceUUID || final.TargetUUID != p.TargetUUID || final.Allow != p.Allow ||
		final.Scope.HostSHA256 != p.HostSHA256 || final.Scope.LedgerSHA256 != p.ProofSHA256 ||
		!nativePeerGuardSHA256Valid(final.Scope.NativeSHA256) || final.PlanSHA256 != p.PlanSHA256 ||
		final.BeforeGuardSHA256 != p.BeforeSHA256 || final.AfterGuardSHA256 != p.AfterSHA256 ||
		final.PostimageSHA256 != p.FinalSHA256 || final.Kind != "" || final.OwnerUUID != "" || final.GuardSHA256 != "" || final.PreimageSHA256 != "" {
		return errors.New("boot policy terminal journal mismatch")
	}
	deny := p.BeforeSHA256
	if !p.Allow {
		deny = p.AfterSHA256
	}
	a := nativePeerScopedEffectStep{Kind: nativePeerScopedACLSource, OwnerUUID: p.SourceUUID, GuardMustMatchSHA256: deny}
	b := nativePeerScopedEffectStep{Kind: nativePeerScopedACLTarget, OwnerUUID: p.TargetUUID, GuardMustMatchSHA256: deny}
	g := nativePeerScopedEffectStep{Kind: nativePeerScopedGuardBatch, GuardMustMatchSHA256: p.BeforeSHA256}
	c := nativePeerScopedEffectStep{Kind: nativePeerScopedExactConntrack, GuardMustMatchSHA256: deny}
	steps := []nativePeerScopedEffectStep{a, b, c, g}
	if !p.Allow {
		steps = []nativePeerScopedEffectStep{g, c, a, b}
	}
	base := final
	base.Index = 0
	base.Status = ""
	base.PostimageSHA256 = ""
	prior := ""
	for i, s := range steps {
		intent := scopedPeerStageRecord(base, i, s, prior)
		if !matchPeerStage(d, uid, i, false, &intent) {
			return errors.New("boot policy stage intent mismatch")
		}
		intent.Status = "STAGE_VERIFIED"
		if !matchPeerStage(d, uid, i, true, &intent) {
			return errors.New("boot policy stage receipt mismatch")
		}
		prior = intent.PostimageSHA256
	}
	if prior != p.FinalSHA256 {
		return errors.New("boot policy final postimage mismatch")
	}
	return nil
}

// Only the first preimage and each postimage are unknown. Extract a
// candidate digest, then require every byte to equal the canonical record
// reconstructed from the verified terminal and the previous step. Never
// use a field match alone as evidence of a valid record.
func matchPeerStage(d *os.File, uid uint32, index int, verified bool, want *scopedPeerEffectRecord) bool {
	raw, err := scopedPeerEffectBytes(d, uid, scopedPeerEffectRecordName(index, verified))
	if err != nil {
		return false
	}
	if verified || index == 0 {
		field, dst := `"PreimageSHA256":"`, &want.PreimageSHA256
		if verified {
			field, dst = `"PostimageSHA256":"`, &want.PostimageSHA256
		}
		_, tail, ok := bytes.Cut(raw, []byte(field))
		if !ok || len(tail) < 64 {
			return false
		}
		*dst = string(tail[:64])
		if !nativePeerGuardSHA256Valid(*dst) {
			return false
		}
	}
	canonical, err := json.Marshal(want)
	return err == nil && bytes.Equal(raw, append(canonical, '\n'))
}

// The caller holds the common lock. Only independent immutable journal
// reads overlap. Join the complete bounded batch before advancing and
// report failures in policy order, regardless of filesystem scheduling.
func checkPeerJournals(ctx context.Context, batch []scopedPeerBootPolicy, check func(scopedPeerBootPolicy) error) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	if len(batch) == 1 {
		return check(batch[0])
	}
	var wg sync.WaitGroup
	errs := make([]error, len(batch))
	for i := range batch {
		wg.Add(1)
		go func() {
			defer wg.Done()
			errs[i] = check(batch[i])
		}()
	}
	wg.Wait()
	for _, err := range errs {
		if err != nil {
			return err
		}
	}
	return ctx.Err()
}

func scopedPeerBootCurrent(dir string, uid uint32, r nativePeerFreshJournalRecord, initial NativePeerGuardPlan, except string) (NativePeerGuardPlan, scopedPeerBootPolicy, error) {
	return scopedPeerBootCurrentContext(context.Background(), dir, uid, r, initial, except)
}

func scopedPeerBootCurrentContext(ctx context.Context, dir string, uid uint32, r nativePeerFreshJournalRecord, initial NativePeerGuardPlan, except string) (NativePeerGuardPlan, scopedPeerBootPolicy, error) {
	return scopedPeerBootCurrentReleased(ctx, dir, uid, r, initial, except, nil)
}

func scopedPeerBootCurrentReleased(ctx context.Context, dir string, uid uint32, r nativePeerFreshJournalRecord, initial NativePeerGuardPlan, except string, released []string) (NativePeerGuardPlan, scopedPeerBootPolicy, error) {
	var last scopedPeerBootPolicy
	var zero NativePeerGuardPlan
	if e := ctx.Err(); e != nil {
		return zero, last, e
	}
	d, e := nativePeerFreshJournalOpenAt(dir, uid)
	if e != nil {
		return zero, last, e
	}
	defer d.Close()
	names, e := d.Readdirnames(-1)
	if e != nil {
		return zero, last, e
	}
	var files []string
	pending := map[string]bool{}
	for _, name := range names {
		if strings.HasPrefix(name, "policy-") {
			files = append(files, name)
		}
		if strings.HasPrefix(name, "peer-") {
			id := strings.TrimPrefix(name, "peer-")
			if !scopedLifecycleID.MatchString(id) {
				return zero, last, errors.New("invalid boot Peer journal name")
			}
			pending[id] = true
		}
	}
	if len(files) > scopedPeerBootPolicyLimit || len(pending) > scopedPeerBootPolicyLimit {
		return zero, last, errors.New("boot policy history capacity reached")
	}
	slices.Sort(files)
	if except == "" && len(released) == 0 {
		if plan, cached, ok, hitErr := scopedPeerBootVerifiedHit(ctx, d, dir, uid, r, initial, files, pending); hitErr != nil {
			return zero, last, hitErr
		} else if ok {
			return plan, cached, nil
		}
	}
	current := initial
	prev := initial.DigestSHA256
	var cache scopedPeerBootCompileCache
	var projections peerGuardGroupCache
	limit := min(4, runtime.GOMAXPROCS(0), len(files))
	batch := make([]scopedPeerBootPolicy, 0, limit)
	for i, name := range files {
		if e := ctx.Err(); e != nil {
			return zero, scopedPeerBootPolicy{}, e
		}
		if name != scopedPeerBootPolicyName(i+1) {
			return zero, last, errors.New("noncontiguous boot policy history")
		}
		p, digest, e := scopedPeerBootReadDigest(d, uid, name)
		if e != nil || p.Sequence != i+1 || p.PreviousSHA256 != prev || p.BeforeSHA256 != current.DigestSHA256 || !pending[p.OriginalID] || p.OriginalID == except {
			return zero, last, errors.New("boot policy lineage mismatch")
		}
		next, e := cache.compile(r, p)
		if e != nil || next.DigestSHA256 != p.AfterSHA256 || projections.validate(current, next) != nil || !scopedPeerBootDelta(last.Active, p) {
			return zero, last, errors.New("untrusted boot policy direction delta")
		}
		batch = append(batch, p)
		if len(batch) == limit || i+1 == len(files) {
			e = checkPeerJournals(ctx, batch, func(item scopedPeerBootPolicy) error {
				return scopedPeerBootJournal(dir, uid, item)
			})
			if e != nil {
				return zero, scopedPeerBootPolicy{}, e
			}
			batch = batch[:0]
		}
		delete(pending, p.OriginalID)
		prev = digest
		current = next
		last = p
	}
	if except != "" {
		if !pending[except] {
			return zero, last, errors.New("missing pending policy original")
		}
		delete(pending, except)
	}
	for _, id := range released {
		delete(pending, id)
	}
	if len(pending) != 0 {
		return zero, last, errors.New("unpublished Peer original: refuse boot restore")
	}
	if e := ctx.Err(); e != nil {
		return zero, scopedPeerBootPolicy{}, e
	}
	if except == "" && len(released) == 0 {
		scopedPeerBootVerifiedStore(dir, uid, r, initial, files, prev, current, last)
	}
	return current, last, nil
}

// Process-level snapshot of a fully verified boot-policy walk. A later
// walk still re-reads every policy digest, recompiles every cached policy,
// and re-checks lineage, journals, pending originals, root identity and
// the initial digest. The snapshot skips directory listing only when the
// directory identity, file list, initial guard and last policy digest match.
type scopedPeerBootVerifiedSnapshot struct {
	dir, lastDigest, initialDigest string
	uid                            uint32
	root                           nativePeerFreshJournalRecord
	files                          []string
	plan                           NativePeerGuardPlan
	last                           scopedPeerBootPolicy
}

var scopedPeerBootVerified struct {
	mu   sync.Mutex
	snap *scopedPeerBootVerifiedSnapshot
}

func scopedPeerBootVerifiedStore(dir string, uid uint32, r nativePeerFreshJournalRecord, initial NativePeerGuardPlan, files []string, lastDigest string, plan NativePeerGuardPlan, last scopedPeerBootPolicy) {
	if lastDigest == "" {
		lastDigest = initial.DigestSHA256
	}
	scopedPeerBootVerified.mu.Lock()
	defer scopedPeerBootVerified.mu.Unlock()
	scopedPeerBootVerified.snap = &scopedPeerBootVerifiedSnapshot{
		dir: dir, uid: uid, root: r, initialDigest: initial.DigestSHA256,
		lastDigest: lastDigest, files: slices.Clone(files), plan: plan, last: last,
	}
}

func scopedPeerBootVerifiedHit(ctx context.Context, d *os.File, dir string, uid uint32, r nativePeerFreshJournalRecord, initial NativePeerGuardPlan, files []string, pending map[string]bool) (NativePeerGuardPlan, scopedPeerBootPolicy, bool, error) {
	var zero NativePeerGuardPlan
	var last scopedPeerBootPolicy
	scopedPeerBootVerified.mu.Lock()
	snap := scopedPeerBootVerified.snap
	if snap == nil || snap.dir != dir || snap.uid != uid || snap.root != r || snap.initialDigest != initial.DigestSHA256 || !slices.Equal(snap.files, files) {
		scopedPeerBootVerified.mu.Unlock()
		return zero, last, false, nil
	}
	cachedFiles := slices.Clone(snap.files)
	cachedDigest := snap.lastDigest
	cachedPlan := snap.plan
	cachedLast := snap.last
	scopedPeerBootVerified.mu.Unlock()

	policies := make([]scopedPeerBootPolicy, 0, len(cachedFiles))
	prev := initial.DigestSHA256
	current := initial
	var walked scopedPeerBootPolicy
	var projections peerGuardGroupCache
	for i, name := range cachedFiles {
		if e := ctx.Err(); e != nil {
			return zero, last, false, e
		}
		if name != scopedPeerBootPolicyName(i+1) {
			return zero, last, false, errors.New("noncontiguous boot policy history")
		}
		p, digest, e := scopedPeerBootReadDigest(d, uid, name)
		if e != nil || p.Sequence != i+1 || p.PreviousSHA256 != prev || p.BeforeSHA256 != current.DigestSHA256 {
			return zero, last, false, errors.New("boot policy lineage mismatch")
		}
		if !pending[p.OriginalID] {
			return zero, last, false, errors.New("boot policy lineage mismatch")
		}
		next, e := scopedPeerBootCompile(r, p)
		if e != nil || next.DigestSHA256 != p.AfterSHA256 || projections.validate(current, next) != nil || !scopedPeerBootDelta(walked.Active, p) {
			return zero, last, false, errors.New("untrusted boot policy direction delta")
		}
		policies = append(policies, p)
		prev = digest
		current = next
		walked = p
	}
	if current.DigestSHA256 != cachedPlan.DigestSHA256 {
		return zero, last, false, nil
	}
	if prev != cachedDigest {
		scopedPeerBootVerified.mu.Lock()
		if scopedPeerBootVerified.snap == snap {
			scopedPeerBootVerified.snap = nil
		}
		scopedPeerBootVerified.mu.Unlock()
		return zero, last, false, nil
	}
	limit := min(4, runtime.GOMAXPROCS(0), max(len(policies), 1))
	for i := 0; i < len(policies); i += limit {
		end := min(i+limit, len(policies))
		if e := checkPeerJournals(ctx, policies[i:end], func(item scopedPeerBootPolicy) error {
			return scopedPeerBootJournal(dir, uid, item)
		}); e != nil {
			return zero, last, false, e
		}
	}
	remain := map[string]bool{}
	for id := range pending {
		remain[id] = true
	}
	for _, p := range policies {
		delete(remain, p.OriginalID)
	}
	if len(remain) != 0 {
		return zero, last, false, errors.New("unpublished Peer original: refuse boot restore")
	}
	if e := ctx.Err(); e != nil {
		return zero, last, false, e
	}
	if len(cachedFiles) > 0 {
		cachedLast = walked
	}
	return current, cachedLast, true, nil
}

func scopedPeerBootDelta(before []state.PeerGrantBinding, p scopedPeerBootPolicy) bool {
	a, b := map[string]state.PeerGrantBinding{}, map[string]state.PeerGrantBinding{}
	for _, q := range before {
		key := q.SourceUUID + "/" + q.TargetUUID
		if _, ok := a[key]; ok {
			return false
		}
		a[key] = q
	}
	for _, q := range p.Active {
		key := q.SourceUUID + "/" + q.TargetUUID
		if _, ok := b[key]; ok {
			return false
		}
		b[key] = q
	}
	key := p.SourceUUID + "/" + p.TargetUUID
	_, hasA := a[key]
	_, hasB := b[key]
	if p.Allow && (!hasB || hasA) || !p.Allow && (!hasA || hasB) {
		return false
	}
	delete(a, key)
	delete(b, key)
	if len(a) != len(b) {
		return false
	}
	for k, v := range a {
		if b[k] != v {
			return false
		}
	}
	return true
}

// Publish only after all four native stages have a complete root receipt
// and the current kernel guard independently matches the exact after image.
// Root caller holds the common lifecycle/effect lock.
func scopedPeerBootPublish(ctx context.Context, dir string, uid uint32, r nativePeerFreshJournalRecord, initial NativePeerGuardPlan, proof state.ScopedPeerOriginalProof, rec state.ScopedPeerRootReceipt, witness nativePeerGuardWitness) error {
	if witness == nil || proof.RecoveryOnly || rec.Status != "COMPLETE_VERIFIED" || rec.VerifiedSteps != 4 || rec.RecoveryOnly || rec.OriginalID != proof.OriginalID || rec.Project != r.Project || rec.Bridge != r.Bridge || rec.ProofSHA256 != state.ScopedPeerProofSHA256(proof) {
		return errors.New("unverified boot publication original")
	}
	current, last, e := scopedPeerBootCurrentContext(ctx, dir, uid, r, initial, rec.OriginalID)
	if e != nil {
		return e
	}
	p := scopedPeerBootPolicy{Schema: 2, Sequence: last.Sequence + 1, OriginalID: rec.OriginalID, HostSHA256: r.HostSHA256, Project: r.Project, Bridge: r.Bridge, SourceUUID: proof.Intent.SourceUUID, TargetUUID: proof.Intent.TargetUUID, Allow: proof.Intent.Allow, PreviousSHA256: initial.DigestSHA256, BeforeSHA256: current.DigestSHA256, ProofSHA256: rec.ProofSHA256, PlanSHA256: rec.PlanSHA256, FinalSHA256: rec.FinalSHA256, Active: proof.After}
	if last.Sequence != 0 {
		p.PreviousSHA256 = nativePrepareStateDigest("scoped-peer-boot-policy-v2", last)
	}
	for _, b := range proof.Inventory.Boxes {
		p.Members = append(p.Members, NativePeerGuardMember{UUID: b.UUID, MAC: b.MAC, IPv4: b.IPv4, IPv6: b.IPv6})
	}
	// Compile without executable text from storage; the journal binds the
	// expected after digest to the complete effect receipt.
	p.AfterSHA256 = strings.Repeat("0", 64)
	next, e := scopedPeerBootCompile(r, p)
	if e != nil {
		return e
	}
	p.AfterSHA256 = next.DigestSHA256
	if !scopedPeerBootDelta(last.Active, p) || nativePeerGuardValidateOneDirectionDelta(current, next) != nil {
		return errors.New("boot policy delta differs from original")
	}
	if e = scopedPeerBootJournal(dir, uid, p); e != nil {
		return e
	}
	if e = witness(ctx, next); e != nil {
		return e
	}
	if e = ctx.Err(); e != nil {
		return e
	}
	d, e := nativePeerFreshJournalOpenAt(dir, uid)
	if e != nil {
		return e
	}
	defer d.Close()
	if e = scopedPeerBootWrite(d, p); e != nil {
		return e
	}
	got, _, e := scopedPeerBootCurrentContext(ctx, dir, uid, r, initial, "")
	if e != nil || got != next {
		return errors.New("boot policy durable readback failed")
	}
	return nil
}
