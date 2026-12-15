package install

import (
	"bytes"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/vanishs/boxweave/internal/state"
)

// A deliberately small, private example of a rare future layout change.
// The real product remains on layout 2. This is not a route registration,
// installed receipt, native effect, or future release candidate.
func TestEvolutionBaselineLayoutRoundTrip(t *testing.T) {
	ctx := t.Context()
	dir := t.TempDir()
	owner, group := os.Getuid(), os.Getgid()
	uid, gid := uint32(owner), uint32(group)
	must := func(e error) {
		t.Helper()
		if e != nil {
			t.Fatal(e)
		}
	}
	a, b := filepath.Join(dir, "current", "state"), filepath.Join(dir, "future", "data")
	journal, home := filepath.Join(dir, "journal"), filepath.Join(dir, "private-home")
	for _, p := range []string{a, filepath.Dir(b), journal, home} {
		must(os.MkdirAll(p, 0700))
	}
	// All paths and mode changes are fixed in this one test pair. Real
	// service and root identities are proved independently in installed P7.
	write := func(p, value string) {
		t.Helper()
		must(os.WriteFile(p, []byte(value), 0600))
	}
	write(filepath.Join(journal, "original"), "immutable-original")
	write(filepath.Join(home, "setting"), "owner-setting")
	must(os.Mkdir(filepath.Join(a, "artifacts"), 0700))
	write(filepath.Join(a, "artifacts", "payload"), "opaque-artifact")
	path := filepath.Join(a, "ledger.sqlite")
	db, e := state.Open(path)
	must(e)
	const original = "10000000-0000-4000-8000-000000000301"
	const added = "10000000-0000-4000-8000-000000000303"
	const project = "user-1002"
	must(db.RegisterOwnedBox(ctx, original, project, "original", original))
	rawToken, token, e := db.IssueToken(ctx, time.Hour)
	must(e)
	must(db.Close())
	inode, e := os.Stat(path)
	must(e)
	artifactInode, e := os.Stat(filepath.Join(a, "artifacts", "payload"))
	must(e)
	settingInode, e := os.Stat(filepath.Join(home, "setting"))
	must(e)

	ledger := func(path string) string {
		t.Helper()
		snap, e := state.OpenForwardSchemaSnapshot(ctx, filepath.Join(path, "ledger.sqlite"), ForwardStateSchema)
		must(e)
		defer snap.Close()
		value, e := snap.ForwardUpgradeDigest(ctx)
		must(e)
		return value
	}
	files := func(observed, label string) string {
		t.Helper()
		value, e := forwardFilesAt(ctx, []forwardFileRoot{
			{path: observed, witnessPath: label, uid: uid, state: true},
			{path: journal, witnessPath: journal, uid: uid},
		})
		must(e)
		return value
	}
	read := func(p string) []byte { t.Helper(); raw, e := os.ReadFile(p); must(e); return raw }
	checkIdentities := func(p string) {
		t.Helper()
		for _, pair := range []struct {
			path string
			want os.FileInfo
		}{
			{filepath.Join(p, "ledger.sqlite"), inode},
			{filepath.Join(p, "artifacts", "payload"), artifactInode},
			{filepath.Join(home, "setting"), settingInode},
		} {
			got, e := os.Stat(pair.path)
			must(e)
			if !os.SameFile(got, pair.want) || got.Mode() != pair.want.Mode() {
				t.Fatal("identity changed", pair.path)
			}
		}
		if string(read(filepath.Join(home, "setting"))) != "owner-setting" ||
			string(read(filepath.Join(p, "artifacts", "payload"))) != "opaque-artifact" ||
			string(read(filepath.Join(journal, "original"))) != "immutable-original" {
			t.Fatal("private data changed")
		}
	}
	bin := filepath.Join(dir, "controller")
	candidateA, candidateB := []byte("private A identity fixture"), []byte("private B identity fixture")
	must(forwardAtomicWrite(bin, candidateA, 0755, owner, group))
	r := testForwardReceipt()
	r.Review.Source.SHA256, r.Review.Target.SHA256 = diagnosticHash(candidateA), diagnosticHash(candidateB)
	r.Review.Target.Build.Commit = strings.Repeat("b", 40)
	r.Review.Target.Build.FilesystemLayout = 3 // test-only future layout
	r.SourceManifest.StateDir, r.SourceManifest.BinaryPath = a, bin
	r.SourceManifest.BinarySHA256 = r.Review.Source.SHA256
	sourceBytes, e := forwardManifestBytes(r.SourceManifest)
	must(e)
	must(forwardAtomicWrite(filepath.Join(a, "install-manifest.json"), sourceBytes, 0600, owner, group))
	r.Review.ManifestSHA = diagnosticHash(sourceBytes)
	r.Review.ReviewSHA256 = forwardReviewDigest(r.Review)
	// The ordinary route still rejects the private future, in both directions.
	for _, pair := range [][2]ForwardUpgradeIdentity{{r.Review.Source, r.Review.Target}, {r.Review.Target, r.Review.Source}} {
		if _, e := forwardUpgradeTransition(pair[0], pair[1]); e == nil {
			t.Fatal("test layout escaped into product")
		}
	}
	if _, e := encodeForwardReceiptWire(r); e == nil {
		t.Fatal("unregistered test receipt encoded")
	}
	if forwardTargetManifest(r).StateDir == b {
		t.Fatal("ordinary manifest used private path")
	}
	target := forwardTargetManifestAt(r, b)
	targetBytes, e := forwardManifestBytes(target)
	must(e)
	if target.StateDir != b || target.BinarySHA256 != diagnosticHash(candidateB) ||
		target.Version != r.Review.Target.Build.Version || target.BuildCommit != r.Review.Target.Build.Commit ||
		target.StateSchema != r.SourceManifest.StateSchema || target.Project != project {
		t.Fatal("wrong target manifest")
	}
	plan := func(path string) Plan {
		return Plan{StateDir: path, BinaryPath: bin, User: r.SourceManifest.ServiceUser, Socket: r.SourceManifest.Socket, Project: project}
	}

	// Before recording a move the target must be absent. A foreign even
	// empty directory is not ours to adopt or replace.
	must(os.Mkdir(b, 0700))
	if _, e := captureForwardLayoutMovePair(a, b, uid, uid, gid, 0700); e == nil {
		t.Fatal("occupied target accepted")
	}
	must(os.Remove(b))
	if _, e := captureForwardLayoutMovePair(a, filepath.Join(a, "artifacts", "nested"), uid, uid, gid, 0700); e == nil {
		t.Fatal("nested target accepted")
	}
	id, e := captureForwardLayoutMovePair(a, b, uid, uid, gid, 0700)
	must(e)
	modeID, e := captureForwardLayoutMove(home, uid, uid, gid, 0700)
	must(e)
	sealedFiles, sealedLedger := files(a, a), ledger(a)
	// File/ledger seals are checked before and after each exact move.
	// This is the fixture's cold orchestration, not an installed gate.
	move := func(from, to, label, fseal, lseal string, moveID forwardLayoutMoveIdentity) error {
		at := from
		if _, e := os.Lstat(from); errors.Is(e, os.ErrNotExist) {
			at = to
		}
		if files(at, label) != fseal || ledger(at) != lseal {
			return errors.New("sealed endpoint changed")
		}
		if e := reconcileForwardLayoutMove(from, to, moveID, uid); e != nil {
			return e
		}
		if files(to, label) != fseal || ledger(to) != lseal {
			return errors.New("postimage changed")
		}
		return nil
	}
	write(filepath.Join(journal, "original"), "tampered")
	if e := move(a, b, a, sealedFiles, sealedLedger, id); e == nil {
		t.Fatal("unrelated drift accepted")
	}
	if _, e := os.Stat(a); e != nil {
		t.Fatal("moved source despite drift", e)
	}
	write(filepath.Join(journal, "original"), "immutable-original")
	// A wrong root mode is not repaired implicitly.
	must(os.Chmod(home, 0710))
	if e := reconcileForwardLayoutDirectoryMode(home, modeID, 0500, uid); e == nil {
		t.Fatal("unreviewed mode accepted")
	}
	must(os.Chmod(home, 0700))
	must(move(a, b, a, sealedFiles, sealedLedger, id))
	// Repeat original after rename succeeded but acknowledgement was lost.
	must(move(a, b, a, sealedFiles, sealedLedger, id))
	must(reconcileForwardLayoutDirectoryMode(home, modeID, 0500, uid))
	must(reconcileForwardLayoutDirectoryMode(home, modeID, 0500, uid))
	modeB, e := captureForwardLayoutMove(home, uid, uid, gid, 0500)
	must(e)
	if modeB.Inode != modeID.Inode || modeB.UID != modeID.UID || modeB.GID != modeID.GID {
		t.Fatal("permission change replaced directory")
	}
	checkIdentities(b)
	if _, e := ReadManifest(plan(b)); e == nil {
		t.Fatal("moved source manifest admitted as target")
	}
	if e := forwardArtifactEndpoints(r, target, diagnosticHash(read(bin)), diagnosticHash(targetBytes)); e == nil {
		t.Fatal("new manifest with old binary accepted")
	}
	// Actual atomic binary and manifest writes. Only the independently
	// verified target bytes can complete the partial activation.
	must(forwardAtomicWrite(bin, candidateB, 0755, owner, group))
	must(forwardArtifactEndpoints(r, target, diagnosticHash(read(bin)), diagnosticHash(read(filepath.Join(b, "install-manifest.json")))))
	must(forwardAtomicWrite(filepath.Join(b, "install-manifest.json"), targetBytes, 0600, owner, group))
	must(forwardArtifactEndpoints(r, target, diagnosticHash(read(bin)), diagnosticHash(read(filepath.Join(b, "install-manifest.json")))))
	if m, e := ReadManifest(plan(b)); e != nil || m != target {
		t.Fatal("target manifest disagrees", e)
	}
	if e := forwardArtifactEndpoints(r, target, diagnosticHash(read(bin)), diagnosticHash([]byte("foreign-manifest"))); e == nil {
		t.Fatal("foreign manifest accepted")
	}
	if files(b, a) != sealedFiles || ledger(b) != sealedLedger {
		t.Fatal("activation changed persistent data")
	}

	// B creates compatible state; the reverse must seal those actual new
	// rows/files, never reuse A's stale seal or restore A's old DB.
	db, e = state.Open(filepath.Join(b, "ledger.sqlite"))
	must(e)
	must(db.RegisterOwnedBox(ctx, added, project, "created-on-B", added))
	must(db.Close())
	write(filepath.Join(b, "artifacts", "new"), "created-on-B")
	if e := move(b, a, a, sealedFiles, sealedLedger, id); e == nil {
		t.Fatal("stale seal accepted")
	}
	reverseFiles, reverseLedger := files(b, b), ledger(b)
	reverseID, e := captureForwardLayoutMovePair(b, a, uid, uid, gid, 0700)
	must(e)
	if reverseID != id {
		t.Fatal("original directory replaced")
	}
	reverse := r
	reverse.Review.Source, reverse.Review.Target = r.Review.Target, r.Review.Source
	reverse.Review.ManifestSHA = diagnosticHash(targetBytes)
	reverse.SourceManifest = target
	back := forwardTargetManifestAt(reverse, a)
	backBytes, e := forwardManifestBytes(back)
	must(e)
	if !bytes.Equal(backBytes, sourceBytes) {
		t.Fatal("reverse manifest is not exact A")
	}
	must(move(b, a, b, reverseFiles, reverseLedger, reverseID))
	must(move(b, a, b, reverseFiles, reverseLedger, reverseID))
	must(reconcileForwardLayoutDirectoryMode(home, modeB, 0700, uid))
	must(reconcileForwardLayoutDirectoryMode(home, modeB, 0700, uid))
	gotMode, e := captureForwardLayoutMove(home, uid, uid, gid, 0700)
	must(e)
	if gotMode != modeID {
		t.Fatal("reverse mode identity mismatch")
	}
	must(forwardAtomicWrite(bin, candidateA, 0755, owner, group))
	must(forwardArtifactEndpoints(reverse, back, diagnosticHash(read(bin)), diagnosticHash(read(filepath.Join(a, "install-manifest.json")))))
	must(forwardAtomicWrite(filepath.Join(a, "install-manifest.json"), backBytes, 0600, owner, group))
	must(forwardArtifactEndpoints(reverse, back, diagnosticHash(read(bin)), diagnosticHash(read(filepath.Join(a, "install-manifest.json")))))
	if m, e := ReadManifest(plan(a)); e != nil || m != back {
		t.Fatal("reverse manifest disagrees", e)
	}
	if files(a, b) != reverseFiles || ledger(a) != reverseLedger {
		t.Fatal("reverse lost new state")
	}
	checkIdentities(a)
	if string(read(filepath.Join(a, "artifacts", "new"))) != "created-on-B" {
		t.Fatal("B artifact lost")
	}
	db, e = state.Open(filepath.Join(a, "ledger.sqlite"))
	must(e)
	defer db.Close()
	if got, e := db.OwnedBox(ctx, project, added); e != nil || got.Name != "created-on-B" {
		t.Fatal("B row lost", e)
	}
	if got, e := db.VerifyToken(ctx, rawToken); e != nil || got.ID != token.ID {
		t.Fatal("credential lost", e)
	}
}
