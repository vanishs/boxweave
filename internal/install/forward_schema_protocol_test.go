package install

import (
	"reflect"
	"strings"
	"testing"

	"github.com/vanishs/boxweave/internal/state"
)

const schema9ForwardBaseline = ForwardBaseline

func schemaMigrationReceiptFixture(t *testing.T) ForwardUpgradeReceipt {
	t.Helper()
	r := testForwardReceipt()
	r.Review.Source.Build.ForwardBaseline = legacyForwardBaseline
	r.Review.Source.Build.StateSchema = 8
	r.SourceManifest.ForwardBaseline = legacyForwardBaseline
	r.SourceManifest.StateSchema = 0
	r.Review.Target.Build.ForwardBaseline = schema9ForwardBaseline
	r.Review.Target.Build.StateSchema = 9
	r.Review.Target.Build.Version = "1.4.0-rc.1"
	r.Review.Baseline = legacyForwardBaseline
	route, err := state.ForwardSchemaRoute(8, 9)
	if err != nil {
		t.Fatal(err)
	}
	r.Review.SchemaRoute = route
	r.Review.Schema = forwardReviewSchemaFor(route)
	r.Schema = forwardReceiptSchemaFor(route)
	r.Review.ReviewSHA256 = forwardReviewDigest(r.Review)
	return r
}

func TestForwardSchemaMigrationReceiptRouteAndPhases(t *testing.T) {
	t.Skip("pre-baseline compatibility fixture; reproduce at the recorded historical checkout")
	r := schemaMigrationReceiptFixture(t)
	if err := validateForwardReceipt(r); err != nil {
		t.Fatal(err)
	}
	if m := forwardTargetManifest(r); m.ForwardBaseline != schema9ForwardBaseline || m.StateSchema != 9 {
		t.Fatal("target manifest did not bind schema")
	}
	for _, tc := range []struct {
		phase    string
		versions []int
	}{
		{"DRAINING", []int{8}}, {"SEALED", []int{8}}, {"MIGRATING", []int{8, 9}}, {"ACTIVATING", []int{9}}, {"STARTING", []int{9}}, {"COMPLETE", []int{9}},
	} {
		x := r
		x.Phase = tc.phase
		if tc.phase != "DRAINING" {
			x.NativeBefore = &ForwardNativeWitness{BootSHA256: strings.Repeat("a", 64), StructureSHA256: strings.Repeat("b", 64), RuntimeSHA256: strings.Repeat("c", 64)}
			x.LedgerSHA256, x.FilesSHA256 = strings.Repeat("d", 64), strings.Repeat("e", 64)
			if tc.phase == "COMPLETE" {
				w := *x.NativeBefore
				x.NativeAfter = &w
			}
		}
		if err := validateForwardReceipt(x); err != nil {
			t.Fatal(tc.phase, err)
		}
		if got := forwardReceiptSchemaEndpoints(x); !reflect.DeepEqual(got, tc.versions) {
			t.Fatal(tc.phase, got)
		}
	}
	for _, change := range []func(*ForwardUpgradeReceipt){
		func(x *ForwardUpgradeReceipt) { x.Schema = forwardReceiptSchema },
		func(x *ForwardUpgradeReceipt) { x.Review.SchemaRoute = nil },
		func(x *ForwardUpgradeReceipt) {
			x.Review.SchemaRoute = []state.ForwardSchemaStep{{From: 8, To: 9, ID: "foreign"}}
		},
		func(x *ForwardUpgradeReceipt) {
			x.Review.RetainedCreateID = strings.Repeat("a", 32)
			x.Review.RetainedCreateSHA = strings.Repeat("b", 64)
			x.Review.Pending = 1
		},
		func(x *ForwardUpgradeReceipt) { x.SourceManifest.StateSchema = 9 },
	} {
		x := r
		change(&x)
		x.Review.ReviewSHA256 = forwardReviewDigest(x.Review)
		if err := validateForwardReceipt(x); err == nil {
			t.Fatal("changed migration original accepted")
		}
	}
	old := testForwardReceipt()
	old.Phase = "MIGRATING"
	if err := validateForwardReceipt(old); err == nil {
		t.Fatal("legacy receipt accepted migration phase")
	}
}

func TestForwardSchemaMigrationRejectsWrongLineageAndDevelopmentSource(t *testing.T) {
	t.Skip("pre-baseline compatibility fixture; reproduce at the recorded historical checkout")
	r := schemaMigrationReceiptFixture(t)
	from, to := r.Review.Source, r.Review.Target
	if got, err := forwardUpgradeTransition(from, to); err != nil || got != "FORWARD" {
		t.Fatal(got, err)
	}
	from.Build.Version = "1.0.0-dev.1"
	if _, err := forwardUpgradeTransition(from, to); err == nil {
		t.Fatal("unsupported development source accepted")
	}
	from = r.Review.Source
	to.Build.ForwardBaseline = legacyForwardBaseline
	if _, err := forwardUpgradeTransition(from, to); err == nil {
		t.Fatal("schema/lineage mismatch accepted")
	}
}
