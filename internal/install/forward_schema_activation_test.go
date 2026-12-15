package install

import (
	"errors"
	"testing"

	"github.com/vanishs/boxweave/internal/state"
)

func TestForwardSchemaActivationInterruptionBoundaries(t *testing.T) {
	injected := errors.New("synthetic interruption")
	for _, cut := range []string{"before-intent", "before-commit", "after-commit", "after-verify", "after-activation"} {
		t.Run(cut, func(t *testing.T) {
			r := syntheticSchemaActivationReceipt()
			r.Phase = "SEALED"
			durable := r
			version := 10
			writes := 0
			persist := func(next ForwardUpgradeReceipt) error {
				if cut == "before-intent" && next.Phase == "MIGRATING" {
					return injected
				}
				durable = next
				if cut == "after-activation" && next.Phase == "ACTIVATING" {
					return injected
				}
				return nil
			}
			migrate := func() error {
				if durable.Phase != "MIGRATING" {
					t.Fatal("write before durable original")
				}
				writes++
				if cut == "before-commit" {
					return injected
				}
				version = 11
				if cut == "after-commit" {
					return injected
				}
				return nil
			}
			verify := func() error {
				if version != 11 {
					t.Fatal("verified wrong target")
				}
				if cut == "after-verify" {
					return injected
				}
				return nil
			}
			if err := advanceForwardSchemaActivation(&r, version, persist, migrate, verify); !errors.Is(err, injected) {
				t.Fatal(err)
			}
			if durable.Phase != "SEALED" && forwardCancellationAllowed(durable) {
				t.Fatal("cancellation after migration intent")
			}
			// Simulate loss of all process memory. Only the durable original and
			// independently observed exact endpoint are used on the resumed call.
			r = durable
			before := writes
			observed := version
			err := advanceForwardSchemaActivation(&r, version, func(next ForwardUpgradeReceipt) error { durable = next; return nil }, func() error { writes++; version = 11; return nil }, func() error {
				if version != 11 {
					return injected
				}
				return nil
			})
			if err != nil || durable.Phase != "ACTIVATING" || version != 11 {
				t.Fatal(durable.Phase, version, err)
			}
			if observed == 11 && writes != before {
				t.Fatal("committed migration replayed")
			}
		})
	}
}

func TestForwardSchemaActivationRejectsWrongEndpointAndVerification(t *testing.T) {
	r := syntheticSchemaActivationReceipt()
	persist := func(ForwardUpgradeReceipt) error { return nil }
	forbidden := func() error { t.Fatal("unexpected worker/proof"); return nil }
	r.Phase = "SEALED"
	if err := advanceForwardSchemaActivation(&r, 11, persist, forbidden, forbidden); err == nil {
		t.Fatal("unreviewed target accepted")
	}
	r.Phase = "ACTIVATING"
	if err := advanceForwardSchemaActivation(&r, 10, persist, forbidden, forbidden); err == nil {
		t.Fatal("old schema accepted for activation")
	}
	r.Phase = "MIGRATING"
	if err := advanceForwardSchemaActivation(&r, 11, persist, forbidden, func() error { return errors.New("drift") }); err == nil || r.Phase != "MIGRATING" {
		t.Fatal("unverified target activated")
	}
}

// This bypasses receipt construction only to exercise the pure activation
// state machine. No product route, receipt, or future build is admitted.
func syntheticSchemaActivationReceipt() ForwardUpgradeReceipt {
	r := testForwardReceipt()
	r.Review.Source.Build.StateSchema = 10
	r.Review.Target.Build.StateSchema = 11
	r.Review.SchemaRoute = []state.ForwardSchemaStep{{
		From: 10, To: 11, ID: "test-only-schema-10-to-11-probe-v1",
		SourceFingerprint: "f86dccd3c4f7ff08dba6844e3ac533950a882416313604c36bb05d762053c770",
		TargetFingerprint: "ea86b208fb72f0f7292148c30bddf40ca1c3009f3baacf7a244c9a2504ed4767",
	}}
	r.Review.Schema = forwardReviewSchemaFor(r.Review.SchemaRoute)
	r.Schema = forwardReceiptSchemaFor(r.Review.SchemaRoute)
	return r
}
