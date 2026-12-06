package control

import (
	"strings"
	"testing"

	"github.com/vanishs/boxweave/internal/recovery"
	"github.com/vanishs/boxweave/internal/state"
)

func TestP3AdmittedResponseLocatorNeverSubstitutesTarget(t *testing.T) {
	id, target := strings.Repeat("a", 32), strings.Repeat("b", 32)
	r := state.Receipt{ID: id}
	rec := state.RecoveryRecord{Receipt: r, OriginalID: target}
	for _, tc := range []struct {
		out  any
		want string
	}{
		{r, id},
		{cancelOperationResult{OperationID: id, TargetOperationID: target, CancelOperation: r}, id},
		{cancelOperationResult{OperationID: target, TargetOperationID: target, CancelOperation: r}, ""},
		{cancelOperationResult{OperationID: id, TargetOperationID: id, CancelOperation: r}, ""},
		{operationRecoverResult{OperationID: id, Result: recovery.Result{View: recovery.View{OriginalID: target}, Recovery: &rec}}, id},
		{operationRecoverResult{OperationID: target, Result: recovery.Result{View: recovery.View{OriginalID: target}, Recovery: &rec}}, ""},
		{operationRecoverResult{OperationID: id, ReviewedAttempt: &r, Result: recovery.Result{View: recovery.View{OriginalID: target}}}, id},
		{operationRecoverResult{OperationID: id, ReviewedAttempt: &r, Result: recovery.Result{View: recovery.View{OriginalID: id}}}, ""},
		{operationRecoverResult{OperationID: id, ReviewedAttempt: &r, Result: recovery.Result{Recovery: &rec}}, ""},
		{operationRecoverResult{Result: recovery.Result{View: recovery.View{OriginalID: target}}}, ""},
		{map[string]any{"operation_id": id}, ""},
	} {
		if got := admittedResponseID(tc.out); got != tc.want {
			t.Fatalf("%T locator=%q want=%q", tc.out, got, tc.want)
		}
	}
}
