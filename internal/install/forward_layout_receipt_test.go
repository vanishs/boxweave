package install

import (
	"runtime"
	"strings"
	"testing"

	"github.com/vanishs/boxweave/internal/hostlayout"
	"golang.org/x/sys/unix"
)

func testForwardLayoutReceipt(t *testing.T) ForwardUpgradeReceipt {
	t.Helper()
	digest := map[string]string{"amd64": "b000e39dd1e06520576c2ab0b78784fdccc4629c09bb4d7b7fa289b9a1e2a8c8", "arm64": "0853871dffd0889b96df146f1a5a1432b3df18467b2c543b91ae8ea29a1dc108"}[runtime.GOARCH]
	if digest == "" {
		t.Skip("only supported release architectures")
	}
	r := testForwardReceipt()
	from := ForwardUpgradeIdentity{Build: BuildIdentity{Version: "1.6.0", Commit: "7c9efce62d0a153e3ed16b9da7690a15cb56316c", ForwardBaseline: ForwardBaseline, StateSchema: 9, ArtifactHostDelivery: true}, SHA256: digest}
	to := forwardTestIdentity("1.6.1-dev.pr293", "b")
	to.Build.ArtifactHostDelivery = true
	r.Review.Source, r.Review.Target = from, to
	r.Review.Ready = true
	p := forwardLayoutPlan(r.Review.Project)
	r.Review.UnitSHA256 = diagnosticHash([]byte(forwardLegacyUnit(p)))
	oldReview := forwardReviewDigest(r.Review)
	r.Review.Target.Build.FilesystemLayout = hostlayout.LayoutV2
	r.Review.Schema = forwardLayoutReviewSchema
	r.Review.LayoutUpgrade = &ForwardLayoutReview{LegacyReviewSHA256: oldReview, TargetUnitSHA256: deliveryUnitSHA(p)}
	r.Review.ReviewSHA256 = forwardReviewDigest(r.Review)
	r.Schema = forwardLayoutReceiptSchema
	r.SourceManifest.StateDir = hostlayout.V1StateDir
	r.SourceManifest.Version = from.Build.Version
	r.SourceManifest.BuildCommit = from.Build.Commit
	r.SourceManifest.BinarySHA256 = from.SHA256
	r.SourceManifest.UnitSHA256 = r.Review.UnitSHA256
	return r
}

func TestForwardLayoutReceiptBinding(t *testing.T) {
	t.Skip("pre-baseline compatibility fixture; reproduce at the recorded historical checkout")
	r := testForwardLayoutReceipt(t)
	if err := validateForwardReceipt(r); err != nil {
		t.Fatal(err)
	}
	m := forwardTargetManifest(r)
	if m.StateDir != hostlayout.V2StateDir || m.UnitSHA256 != r.Review.LayoutUpgrade.TargetUnitSHA256 || m.BinarySHA256 != r.Review.Target.SHA256 || m.Project != r.SourceManifest.Project {
		t.Fatal("target manifest not bound")
	}
	for _, change := range []func(*ForwardUpgradeReceipt){
		func(x *ForwardUpgradeReceipt) { x.Schema = 2 },
		func(x *ForwardUpgradeReceipt) { x.Review.Target.Build.FilesystemLayout = 0 },
		func(x *ForwardUpgradeReceipt) { x.Review.Source.SHA256 = strings.Repeat("f", 64) },
		func(x *ForwardUpgradeReceipt) {
			x.Review.LayoutUpgrade = &ForwardLayoutReview{LegacyReviewSHA256: strings.Repeat("e", 64), TargetUnitSHA256: r.Review.LayoutUpgrade.TargetUnitSHA256}
		},
		func(x *ForwardUpgradeReceipt) { x.SourceManifest.StateDir = hostlayout.V2StateDir },
		func(x *ForwardUpgradeReceipt) { x.Review.Pending = 1 },
		func(x *ForwardUpgradeReceipt) { x.Phase = "SEALED" },
	} {
		x := r
		change(&x)
		x.Review.ReviewSHA256 = forwardReviewDigest(x.Review)
		if validateForwardReceipt(x) == nil {
			t.Fatalf("accepted changed receipt: %+v", x)
		}
	}
}

func TestForwardLayoutReceiptPhases(t *testing.T) {
	t.Skip("pre-baseline compatibility fixture; reproduce at the recorded historical checkout")
	r := testForwardLayoutReceipt(t)
	r.NativeBefore = &ForwardNativeWitness{BootSHA256: strings.Repeat("a", 64), StructureSHA256: strings.Repeat("b", 64), RuntimeSHA256: strings.Repeat("c", 64)}
	r.LedgerSHA256, r.FilesSHA256 = strings.Repeat("d", 64), strings.Repeat("e", 64)
	id := func(inode uint64, uid, gid uint32, mode uint16) forwardLayoutMoveIdentity {
		return forwardLayoutMoveIdentity{Inode: inode, UID: uid, GID: gid, Mode: unix.S_IFDIR | mode}
	}
	r.LayoutMove = &forwardLayoutSequence{State: id(1, 1002, 1001, 0700), Home: id(2, 1002, 1001, 0750), Delivery: id(3, 1002, 1001, 0700), Scoped: id(4, 0, 0, 0700)}
	r.Phase = "SEALED"
	if err := validateForwardReceipt(r); err != nil {
		t.Fatal(err)
	}
	for step := 0; step <= forwardLayoutSequenceDone; step++ {
		r.Phase = "MIGRATING"
		r.LayoutMove.Step = step
		if err := validateForwardReceipt(r); err != nil {
			t.Fatal(step, err)
		}
		r.Phase = "ACTIVATING"
		if (validateForwardReceipt(r) == nil) != (step == forwardLayoutSequenceDone) {
			t.Fatal("incorrect activation endpoint", step)
		}
		if forwardCancellationAllowed(r) {
			t.Fatal("cancel allowed after migration intent")
		}
	}
	r.Phase = "COMPLETE"
	if validateForwardReceipt(r) == nil {
		t.Fatal("accepted missing native postflight")
	}
	r.NativeAfter = r.NativeBefore
	if err := validateForwardReceipt(r); err != nil {
		t.Fatal(err)
	}
}
