package install

import (
	"errors"
	"testing"
)

func TestForwardSchemaActivationInterruptionBoundaries(t *testing.T) {
	injected := errors.New("synthetic interruption")
	for _, cut := range []string{"before-intent", "before-commit", "after-commit", "after-verify", "after-activation"} {
		t.Run(cut, func(t *testing.T) {
			r := schemaMigrationReceiptFixture(t)
			r.Phase = "SEALED"
			durable := r
			version := 8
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
				version = 9
				if cut == "after-commit" {
					return injected
				}
				return nil
			}
			verify := func() error {
				if version != 9 {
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
			err := advanceForwardSchemaActivation(&r, version, func(next ForwardUpgradeReceipt) error { durable = next; return nil }, func() error { writes++; version = 9; return nil }, func() error {
				if version != 9 {
					return injected
				}
				return nil
			})
			if err != nil || durable.Phase != "ACTIVATING" || version != 9 {
				t.Fatal(durable.Phase, version, err)
			}
			if observed == 9 && writes != before {
				t.Fatal("committed migration replayed")
			}
		})
	}
}

func TestForwardSchemaActivationRejectsWrongEndpointAndVerification(t *testing.T) {
	r := schemaMigrationReceiptFixture(t)
	persist := func(ForwardUpgradeReceipt) error { return nil }
	forbidden := func() error { t.Fatal("unexpected worker/proof"); return nil }
	r.Phase = "SEALED"
	if err := advanceForwardSchemaActivation(&r, 9, persist, forbidden, forbidden); err == nil {
		t.Fatal("unreviewed target accepted")
	}
	r.Phase = "ACTIVATING"
	if err := advanceForwardSchemaActivation(&r, 8, persist, forbidden, forbidden); err == nil {
		t.Fatal("old schema accepted for activation")
	}
	r.Phase = "MIGRATING"
	if err := advanceForwardSchemaActivation(&r, 9, persist, forbidden, func() error { return errors.New("drift") }); err == nil || r.Phase != "MIGRATING" {
		t.Fatal("unverified target activated")
	}
}
