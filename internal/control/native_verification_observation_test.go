package control

import (
	"context"
	"errors"
	"net/http"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/state"
)

func TestNativeVerificationObservation(t *testing.T) {
	const id = "original"
	op := func(status api.StatusCode, identity string) *api.Operation {
		return &api.Operation{ID: identity, StatusCode: status, Err: "private-test-canary"}
	}
	for _, tc := range []struct {
		name string
		op   *api.Operation
		err  error
		want string
	}{
		{"success", op(api.Success, id), nil, ""},
		{"failure", op(api.Failure, id), nil, "VERIFY_NATIVE_TERMINAL_FAILURE"},
		{"wrong_identity", op(api.Failure, "other"), nil, "VERIFY_NATIVE_IDENTITY_UNVERIFIED"},
		{"nil", nil, nil, "VERIFY_NATIVE_IDENTITY_UNVERIFIED"},
		{"active", op(api.Running, id), nil, "VERIFY_NATIVE_READ_UNVERIFIED"},
		{"deadline", nil, context.DeadlineExceeded, "VERIFY_NATIVE_OBSERVATION_INTERRUPTED"},
		{"missing", nil, api.StatusErrorf(http.StatusNotFound, "private-test-canary"), "VERIFY_NATIVE_RECEIPT_UNAVAILABLE"},
		{"transport", nil, errors.New("private-test-canary"), "VERIFY_NATIVE_READ_UNVERIFIED"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			err := nativeTerminalObservation(tc.op, tc.err, id)
			if tc.want == "" {
				if err != nil {
					t.Fatal(err)
				}
				return
			}
			var observation state.VerificationObservation
			if !errors.As(err, &observation) || observation.Reason != tc.want || err.Error() != tc.want {
				t.Fatalf("wrong bounded observation: %v", err)
			}
		})
	}
}
