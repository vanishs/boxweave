package install

import (
	"runtime"
	"strings"
	"testing"

	"github.com/vanishs/boxweave/internal/state"
)

func TestDowngradeOriginalReceiptAndCoordinator(t *testing.T) {
	t.Skip("pre-baseline compatibility fixture; reproduce at the recorded historical checkout")
	r := testForwardReceipt()
	r.Review.Source.Build.Version = "1.5.0-rc.1"
	r.SourceManifest.Version = r.Review.Source.Build.Version
	r.Review.Target.Build = BuildIdentity{Version: "1.4.0", Commit: "47f383dc0ad5bd5759fca607fd9d19a06ab4d146", ForwardBaseline: legacyForwardBaseline, StateSchema: 8, ArtifactHostDelivery: true}
	switch runtime.GOARCH {
	case "amd64":
		r.Review.Target.SHA256 = "d3934380b50f9f64916730963120ff023cedc32361961f691add700e0f0cf504"
	case "arm64":
		r.Review.Target.SHA256 = "00ece68130bd319b01c1696e0d3d2eb26f588bf2cdcf0d6f9c9735681b1aec75"
	default:
		t.Skip("unsupported distribution arch")
	}
	r.Review.Source.Build.ArtifactHostDelivery = true
	p := Plan{User: r.SourceManifest.ServiceUser, StateDir: r.SourceManifest.StateDir, BinaryPath: r.SourceManifest.BinaryPath, Socket: r.SourceManifest.Socket, Project: r.SourceManifest.Project}
	r.Review.UnitSHA256 = deliveryUnitSHA(p)
	r.SourceManifest.UnitSHA256 = r.Review.UnitSHA256
	route, e := state.ForwardSchemaRoute(9, 8)
	if e != nil {
		t.Fatal(e)
	}
	r.Review.SchemaRoute = route
	r.Review.Transition = "DOWNGRADE"
	r.Schema = forwardReceiptSchemaFor(route)
	r.Review.Schema = forwardReviewSchemaFor(route)
	r.Review.ReviewSHA256 = forwardReviewDigest(r.Review)
	if got, e := forwardUpgradeTransition(r.Review.Source, r.Review.Target); e != nil || got != "DOWNGRADE" {
		t.Fatal(got, e)
	}
	if forwardCoordinatorDigest(r.Review.Source, r.Review.Target) != r.Review.Source.SHA256 {
		t.Fatal("old target chosen as coordinator")
	}
	if e := validateForwardReceipt(r); e != nil {
		t.Fatal(e)
	}
	for _, phase := range []string{"SEALED", "MIGRATING", "ACTIVATING", "COMPLETE", "STARTING"} {
		x := r
		x.Phase = phase
		x.LedgerSHA256 = strings.Repeat("d", 64)
		x.FilesSHA256 = strings.Repeat("e", 64)
		x.NativeBefore = &ForwardNativeWitness{BootSHA256: strings.Repeat("a", 64), StructureSHA256: strings.Repeat("b", 64), RuntimeSHA256: strings.Repeat("c", 64)}
		if phase == "COMPLETE" {
			n := *x.NativeBefore
			x.NativeAfter = &n
		}
		e := validateForwardReceipt(x)
		if (phase == "STARTING") != (e != nil) {
			t.Fatal(phase, e)
		}
		if phase == "MIGRATING" && forwardCancellationAllowed(x) {
			t.Fatal("migration cancellation permitted")
		}
	}
	for _, mutate := range []func(*ForwardUpgradeReview){
		func(x *ForwardUpgradeReview) { x.Target.SHA256 = strings.Repeat("a", 64) },
		func(x *ForwardUpgradeReview) { x.Target.Build.Commit = strings.Repeat("a", 40) },
		func(x *ForwardUpgradeReview) { x.Target.Build.Version = "1.3.2" },
		func(x *ForwardUpgradeReview) { x.Transition = "FORWARD" },
		func(x *ForwardUpgradeReview) { x.DeliveryUnitSHA256 = strings.Repeat("b", 64) },
	} {
		x := r
		mutate(&x.Review)
		x.Review.ReviewSHA256 = forwardReviewDigest(x.Review)
		if e := validateForwardReceipt(x); e == nil {
			t.Fatal("wrong downgrade receipt accepted")
		}
	}
}
