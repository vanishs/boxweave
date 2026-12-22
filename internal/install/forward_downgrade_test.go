package install

import (
	"strings"
	"testing"
)

func TestForwardLANAgreement(t *testing.T) {
	r := testForwardReceipt().Review
	r.Source.Build.LANProtocol = LANProtocol
	r.Target.Build.LANProtocol = LANProtocol
	r.LANSHA256 = strings.Repeat("a", 64)
	for _, direction := range []string{"FORWARD", "DOWNGRADE", "EXACT_NOOP"} {
		r.Transition = direction
		if err := forwardLANMatches(r, r.LANSHA256); err != nil {
			t.Fatal(direction, err)
		}
		before := forwardReviewDigest(r)
		for _, change := range []func(*ForwardUpgradeReview){
			func(x *ForwardUpgradeReview) { x.Source.Build.LANProtocol = "" },
			func(x *ForwardUpgradeReview) { x.Target.Build.LANProtocol = "unknown" },
			func(x *ForwardUpgradeReview) { x.LANSHA256 = strings.Repeat("b", 64) },
			func(x *ForwardUpgradeReview) { x.LANSHA256 = "" },
		} {
			other := r
			change(&other)
			if forwardLANMatches(other, r.LANSHA256) == nil || forwardReviewDigest(other) == before {
				t.Fatal("accepted incompatible LAN approval", direction)
			}
		}
	}
}

func TestDowngradeOriginalReceiptAndCoordinator(t *testing.T) {
	r := testForwardReceipt()
	r.Review.Source.Build.Version = "1.8.0-rc.2"
	r.SourceManifest.Version = r.Review.Source.Build.Version
	r.Review.Target.Build.Version = "1.8.0-rc.1"
	r.Review.Transition = "DOWNGRADE"
	r.Review.ReviewSHA256 = forwardReviewDigest(r.Review)
	if got, err := forwardUpgradeTransition(r.Review.Source, r.Review.Target); err != nil || got != "DOWNGRADE" {
		t.Fatal(got, err)
	}
	if forwardCoordinatorDigest(r.Review.Source, r.Review.Target) != r.Review.Source.SHA256 {
		t.Fatal("wrong reverse coordinator")
	}
	for _, phase := range []string{"DRAINING", "SEALED", "ACTIVATING", "STARTING", "COMPLETE"} {
		x := r
		x.Phase = phase
		if phase != "DRAINING" {
			x.NativeBefore = &ForwardNativeWitness{BootSHA256: strings.Repeat("a", 64), StructureSHA256: strings.Repeat("b", 64), RuntimeSHA256: strings.Repeat("c", 64)}
			x.LedgerSHA256 = strings.Repeat("d", 64)
			x.FilesSHA256 = strings.Repeat("e", 64)
		}
		if phase == "COMPLETE" {
			n := *x.NativeBefore
			x.NativeAfter = &n
		}
		raw, err := encodeForwardReceiptWire(x)
		if err != nil {
			t.Fatal(phase, err)
		}
		e, err := decodeForwardAdmission(raw)
		if err != nil {
			t.Fatal(phase, err)
		}
		if _, err = decodeForwardReceiptBody(e); err != nil {
			t.Fatal(phase, err)
		}
		h := e.Admission
		if h.CoordinatorSHA256 != x.Review.Source.SHA256 {
			t.Fatal("wrong coordinator in header")
		}
		if h.permitsStartup(h.HostSHA256, h.Project, h.TargetSHA256, h.TargetManifestSHA256, h.TargetSchema, h.TargetLayout) != (phase == "STARTING" || phase == "COMPLETE") {
			t.Fatal("wrong startup admission", phase)
		}
		if forwardCancellationAllowed(x) != (phase == "DRAINING" || phase == "SEALED") {
			t.Fatal("wrong cancellation phase", phase)
		}
	}
	for _, mutate := range []func(*ForwardUpgradeReview){
		func(x *ForwardUpgradeReview) {
			x.Target.Build.ForwardBaseline = "scoped-v2-schema10-endpoint-forward-v1"
		},
		func(x *ForwardUpgradeReview) { x.Target.Build.Version = x.Source.Build.Version },
		func(x *ForwardUpgradeReview) { x.Transition = "FORWARD" },
		func(x *ForwardUpgradeReview) { x.DeliveryUnitSHA256 = strings.Repeat("b", 64) },
	} {
		x := r
		mutate(&x.Review)
		x.Review.ReviewSHA256 = forwardReviewDigest(x.Review)
		if err := validateForwardReceipt(x); err == nil {
			t.Fatal("wrong downgrade receipt accepted")
		}
	}
}
