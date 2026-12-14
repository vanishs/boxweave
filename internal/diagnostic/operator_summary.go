package diagnostic

// OperatorSummary is additive presentation only, never recovery authority.
// Existing issue IDs and legacy readiness/exit contracts remain unchanged.
type OperatorSummary struct {
	Status           string   `json:"status"`
	Authority        string   `json:"authority"`
	ConfirmedIssues  int      `json:"confirmed_issues"`
	UnverifiedIssues int      `json:"unverified_issues"`
	PendingIssues    int      `json:"pending_issues"`
	CoverageLimits   int      `json:"coverage_limits"`
	Maintenance      string   `json:"maintenance_readiness"`
	Next             []string `json:"next_actions"`
}

func Summarize(r Report, uid int) *OperatorSummary {
	o := &OperatorSummary{Status: "HEALTHY_OBSERVED", Authority: "LOCAL_ROOT", Maintenance: "SEPARATE_REVIEW_REQUIRED", Next: []string{}}
	if uid != 0 {
		o.Authority = "RESTRICTED_OBSERVER"
	}
	for _, i := range r.Issues {
		switch i.Classification {
		case "HISTORICAL":
			continue
		case "COVERAGE_LIMIT":
			o.CoverageLimits++
		case "IN_PROGRESS":
			o.PendingIssues++
		case "CONFIRMED":
			o.ConfirmedIssues++
		default:
			o.UnverifiedIssues++
		}
	}
	switch {
	case r.Installation.Mode == "CONFLICT" || r.Installation.Mode == "UNSUPPORTED_LEGACY" || r.Installation.ServiceUnit == "FAILED" || r.Installation.ServiceUnit == "INACTIVE":
		o.Status = "BLOCKED"
	case o.ConfirmedIssues > 0:
		o.Status = "DEGRADED"
	case r.Installation.Mode != "SCOPED_V2" || r.RootPolicy.State != "OBSERVED" || o.UnverifiedIssues > 0 || o.CoverageLimits > 0 || r.Database.State != "OBSERVED" || r.Native.State != "OBSERVED" || r.MCP.State != "OBSERVED" || r.ForwardPolicy.State != "OBSERVED" || r.ForwardDevices.State != "OBSERVED":
		o.Status = "UNVERIFIED"
	}
	if uid != 0 && (o.CoverageLimits > 0 || r.RootPolicy.State != "OBSERVED") {
		o.Next = append(o.Next, "Run sudo boxweave doctor --summary for root-only coverage; missing authority is not a fault.")
	}
	if o.Status != "HEALTHY_OBSERVED" {
		o.Next = append(o.Next, "Inspect current issue IDs; use boxweave recover --plan --issue ID or local root --guided for supported originals. Preserve UNKNOWN.")
	}
	if stage := r.Installation.StageRecovery; uid == 0 && stage != nil {
		switch stage.State {
		case "REVIEW_READY":
			o.Next = append(o.Next, "Review interrupted Stage: sudo boxweave recover --install-stage --plan -project "+r.Scope+"; use --guided to restore only the reviewed missing Stage artifacts.")
		case "STAGED":
			o.Next = append(o.Next, "Verified staged installation; activate with the exact installed executable: sudo boxweave install-activate -project "+r.Scope+" -approve-local.")
		default:
			o.Next = append(o.Next, "Inspect stage_recovery.reason and original evidence; do not restart a fresh installation over existing native state.")
		}
	}
	if p := r.ControllerProtection; uid == 0 && p != nil {
		switch {
		case p.Repairable && p.State == "DRIFT":
			o.Next = append(o.Next, "Review controller protection: sudo boxweave install-protection-plan -project PROJECT; restore only through the reviewed local installer procedure.")
		case p.State == "DRIFT" && p.Reason == "CONTROLLER_RESTART_REQUIRED":
			o.Next = append(o.Next, "Controller configuration matches but the running process does not. Review a local maintenance window and verify process protection after a normal service restart.")
		case p.State == "DRIFT" || p.State == "UNVERIFIED":
			o.Next = append(o.Next, "Inspect controller_protection reason and installed configuration locally; do not overwrite unverified policy.")
		}
	}
	if r.SharesObservation != nil && r.SharesObservation.State == "UNVERIFIED" && uid == 0 {
		o.Next = append(o.Next, "Inspect sudo boxweave shares-status -project "+r.Scope+" and the Root lifecycle journal. Do not edit native disk devices or remove Host inputs to repair Shares.")
	}
	if r.ProjectPolicy != nil && r.ProjectPolicy.Repairable {
		o.Next = append(o.Next, "Review exact current Project drift: sudo boxweave recover --project-repair --plan; use --guided for explicit approval.")
	}
	if r.Ledger != nil {
		for _, original := range r.Ledger.Active {
			if original.Action == "box_create" && original.State == "UNKNOWN" {
				o.Next = append(o.Next, "For an explicitly abandoned UNKNOWN Create, inspect sudo boxweave recover --discard-create --plan --operation "+original.ID+"; do not confuse abandonment with normal reconcile.")
			}
		}
	}
	if r.OAuth.State == "OBSERVED" && r.Ledger != nil {
		auth := r.Ledger.OAuth
		switch {
		case auth.Enabled:
			o.Next = append(o.Next, "OAuth configuration is enabled, not an authenticated connection test. Verify metadata and a read in the intended client.")
		case auth.OriginConfigured && !auth.PasswordConfigured:
			o.Next = append(o.Next, "OAuth origin is configured but approval password is missing. Review local oauth-status and the connection guide; do not assume public metadata is available.")
		case auth.PasswordConfigured && !auth.OriginConfigured:
			o.Next = append(o.Next, "OAuth approval password is configured but origin is missing. Review local oauth-status and the intended HTTPS endpoint.")
		default:
			o.Next = append(o.Next, "OAuth is not configured; this can be intentional for local Bearer clients. Remote OAuth readiness has not been checked.")
		}
	}
	if o.PendingIssues > 0 {
		o.Next = append(o.Next, "Pending work or deferred retirement is not itself a fault; inspect original claims and capacity.")
	}
	o.Next = append(o.Next, "For lifecycle readiness use sudo boxweave doctor --maintenance --summary, then the exact uninstall.sh plan or install-status. Purge needs its own verified plan.")
	return o
}
