package main

import (
	"bytes"
	"encoding/json"
	"github.com/vanishs/boxweave/internal/diagnostic"
	"github.com/vanishs/boxweave/internal/install"
	"github.com/vanishs/boxweave/internal/recovery"
	"github.com/vanishs/boxweave/internal/state"
	"strings"
	"testing"
	"time"
)

func TestPR177D4ReviewEnvelope(t *testing.T) {
	now := time.Now()
	project := "user-1001"
	id := strings.Repeat("a", 32)
	box := "12345678-1234-4abc-8def-123456789abc"
	report := diagnostic.NewReport(project)
	report.Installation = install.DiagnosticInstallation{Mode: "SCOPED_V2", IdentitySHA256: strings.Repeat("b", 64)}
	report.AddRoutedIssue("operations", "UNRESOLVED_OPERATION", id+"/opaque", "UNVERIFIED", "HOST_REVIEW_REQUIRED")
	report.Issues[0].OriginalID = id
	report.Issues[0].BoxID = box
	makePlan := func(now time.Time, uid int) diagnostic.RecoverPlan {
		p := diagnostic.NewRecoverPlan(report, report.Issues[0].ID, uid, now)
		if !p.SetOriginal(state.DiagnosticOriginal{Target: state.RecoveryTarget{ID: id, Layer: project, Action: "box_start", State: "UNKNOWN", UUID: box, Incarnation: box, UpdatedAt: 77}, Digest: strings.Repeat("c", 64), CredentialActive: true}) {
			t.Fatal(p)
		}
		p.LedgerSHA256 = strings.Repeat("d", 64)
		p.EvidenceEpochNS = now.UnixNano()
		p.SetWitness(recovery.PlanWitness{OriginalID: id, Kind: state.RecoverySettle, Reason: "ORIGINAL_TERMINAL_POSTSTATE_VERIFIED", ProofSHA256: strings.Repeat("e", 64)})
		return p
	}
	p := makePlan(now, 0)
	q := reviewedApplyRequest{Plan: p, Reviewer: "d4-operator", Key: "d4-exact-review-key-01"}
	if !validReviewedEnvelope(q) || !p.MatchesFresh(makePlan(now.Add(time.Second), 0), now.Add(time.Second)) {
		t.Fatal(p)
	}
	if p.MatchesFresh(makePlan(now.Add(time.Minute), 0), now.Add(3*time.Minute)) {
		t.Fatal("expired review renewed")
	}
	q.Plan = makePlan(now, 1001)
	if validReviewedEnvelope(q) {
		t.Fatal("nonroot plan became local approval")
	}
	q.Plan = p
	q.Plan.Scope = "user-1002"
	if validReviewedEnvelope(q) {
		t.Fatal("tampered scope")
	}
	q.Plan = p
	q.Plan.Witness.ProofSHA256 = strings.Repeat("f", 64)
	if validReviewedEnvelope(q) {
		t.Fatal("tampered witness")
	}
	p = makePlan(now, 0)
	q.Plan = p
	raw, e := json.Marshal(q)
	if e != nil {
		t.Fatal(e)
	}
	var decoded reviewedApplyRequest
	if e = decodeReviewedInput(bytes.NewReader(raw), &decoded); e != nil || !validReviewedEnvelope(decoded) {
		t.Fatal(e)
	}
	for _, raw := range []string{string(raw) + "{}", `{"unknown":true}`, strings.Repeat("x", reviewedInputMax+1)} {
		if decodeReviewedInput(strings.NewReader(raw), &decoded) == nil {
			t.Fatal("ambiguous/oversize input accepted")
		}
	}
	t.Log("D4_EXACT_LOCAL_REVIEW_ENVELOPE_AND_FRESHNESS_PASS")
}

func TestPR255ReviewedInputDiagnostics(t *testing.T) {
	issue := "d1-" + strings.Repeat("a", 64)
	sha := strings.Repeat("b", 64)
	for _, tc := range []struct {
		name, issue, project, confirm, reviewer, key, want string
		apply, approved, root                              bool
		extra                                              int
	}{
		{"valid", issue, "user-1001", sha, "reviewer", "review-key-00001", "", true, true, true, 0},
		{"approval", issue, "user-1001", sha, "reviewer", "review-key-00001", "OPERATOR_APPROVAL_REQUIRED", true, false, true, 0},
		{"root", issue, "user-1001", sha, "reviewer", "review-key-00001", "LOCAL_ROOT_REQUIRED", true, true, false, 0},
		{"issue", "", "user-1001", sha, "reviewer", "review-key-00001", "--issue", true, true, true, 0},
		{"project", issue, "", sha, "reviewer", "review-key-00001", "--project", true, true, true, 0},
		{"digest", issue, "user-1001", "private-invalid", "reviewer", "review-key-00001", "--confirm-review-sha256", true, true, true, 0},
		{"reviewer", issue, "user-1001", sha, "", "review-key-00001", "--reviewer", true, true, true, 0},
		{"key", issue, "user-1001", sha, "reviewer", "", "--recovery-key", true, true, true, 0},
		{"extra", issue, "user-1001", sha, "reviewer", "review-key-00001", "positional", true, true, true, 1},
	} {
		t.Run(tc.name, func(t *testing.T) {
			err := reviewedApplyArgumentError(tc.apply, tc.approved, tc.root, tc.extra, tc.issue, tc.project, tc.confirm, tc.reviewer, tc.key)
			if tc.want == "" {
				if err != nil {
					t.Fatal(err)
				}
			} else if err == nil || !strings.Contains(err.Error(), tc.want) || strings.Contains(err.Error(), "private-invalid") {
				t.Fatal(err)
			}
		})
	}
	if reviewedPlanInputError(false) != nil || reviewedPlanInputError(true) == nil {
		t.Fatal("TTY input did not fail closed")
	}
}

func TestPR255GuidedSummaryPreservesExactApproval(t *testing.T) {
	sha := strings.Repeat("a", 64)
	p := diagnostic.RecoverPlan{Status: "REVIEW_READY", ApplyAvailable: true, Scope: "user-1001", OriginalID: strings.Repeat("b", 32), OriginalAction: "box_update", OriginalState: "UNKNOWN", Authority: "LOCAL_ROOT_REVIEW", Effects: []string{"PRESERVE_ORIGINAL_UNKNOWN"}, ExpiresNS: time.Unix(100, 0).UnixNano()}
	var out bytes.Buffer
	if err := writeGuidedReviewSummary(&out, p); err != nil || !strings.Contains(out.String(), "PRESERVE_ORIGINAL_UNKNOWN") || !strings.Contains(out.String(), "LOCAL_ROOT_REVIEW") || !strings.Contains(out.String(), p.OriginalID) {
		t.Fatal(out.String(), err)
	}
	p.Status = "OPERATOR_REVIEW_REQUIRED"
	p.ApplyAvailable = false
	out.Reset()
	if err := writeGuidedReviewSummary(&out, p); err != nil || !strings.Contains(out.String(), "No supported apply") {
		t.Fatal(out.String(), err)
	}
	for _, v := range []string{"", "yes\n", "RECOVER " + strings.Repeat("f", 64) + "\n", "RECOVER " + sha} {
		if readGuidedApproval(strings.NewReader(v), sha) == nil {
			t.Fatal("ambiguous or incomplete approval accepted")
		}
	}
	if err := readGuidedApproval(strings.NewReader("RECOVER "+sha+"\n"), sha); err != nil {
		t.Fatal(err)
	}
}
