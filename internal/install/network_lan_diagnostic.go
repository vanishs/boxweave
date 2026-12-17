package install

import (
	"context"
	"errors"
	"os"
)

// DiagnosticLANEgress is a redacted, read-only observation of the durable
// topology LAN installed-policy identity. It grants no repair authority and
// never invents topology from live ACL shape alone.
type DiagnosticLANEgress struct {
	Identity string `json:"identity,omitempty"`
	State    string `json:"state"`
	Kernel   string `json:"kernel,omitempty"`
	Reason   string `json:"reason,omitempty"`
}

// ObserveDiagnosticLANEgress reports the stored LAN egress policy identity.
// Absent installed policy is legacy (NOT_APPLICABLE for topology). Present
// topology policy is OBSERVED only after durable load; kernel witness is
// optional and never repairs. Doctor must not treat this as migration proof.
func ObserveDiagnosticLANEgress(ctx context.Context) DiagnosticLANEgress {
	return observeDiagnosticLANEgressAt(ctx, nativeLANRouteGuardRootJournalDir, 0)
}

func observeDiagnosticLANEgressAt(ctx context.Context, dir string, uid uint32) DiagnosticLANEgress {
	out := DiagnosticLANEgress{State: "UNVERIFIED", Kernel: "NOT_CHECKED"}
	if ctx != nil && ctx.Err() != nil {
		out.Reason = "CONTEXT_CANCELLED"
		return out
	}
	p, err := nativeLANInstalledPolicyLoadAt(dir, uid)
	if errors.Is(err, os.ErrNotExist) {
		return DiagnosticLANEgress{
			Identity: string(nativeEgressPolicyLegacyBlockedRangesV1),
			State:    "ABSENT",
			Kernel:   "NOT_CHECKED",
			Reason:   "NO_TOPOLOGY_INSTALLED_POLICY",
		}
	}
	if err != nil {
		out.State = "UNSAFE"
		out.Reason = "INSTALLED_POLICY_UNTRUSTED"
		return out
	}
	out.Identity = string(p.Identity)
	out.State = "OBSERVED"
	if os.Geteuid() != 0 {
		out.Kernel = "ROOT_AUTHORITY_REQUIRED"
		return out
	}
	if ctx == nil {
		out.Kernel = "NOT_CHECKED"
		return out
	}
	fence, guard, err := nativeLANReconstructPlans(ctx, p)
	if err != nil {
		out.Kernel = "UNVERIFIED"
		out.Reason = "RECONSTRUCTION_REFUSED"
		return out
	}
	_ = fence
	if err := nativeLANRouteGuardKernelReadback(ctx, guard); err != nil {
		out.Kernel = "UNVERIFIED"
		out.Reason = "LIVE_GUARD_UNVERIFIED"
		return out
	}
	out.Kernel = "OBSERVED"
	return out
}

// nativeLANEgressSelectVerifier returns the verifier identity implied by the
// durable installed policy alone. Missing policy selects legacy. Tampered or
// unsupported records refuse rather than guessing from live ACL text.
func nativeLANEgressSelectVerifier(dir string, uid uint32) (nativeEgressPolicyIdentity, error) {
	p, err := nativeLANInstalledPolicyLoadAt(dir, uid)
	if errors.Is(err, os.ErrNotExist) {
		return nativeEgressPolicyLegacyBlockedRangesV1, nil
	}
	if err != nil {
		return "", err
	}
	if p.Identity != nativeEgressPolicyTopologyLANV1 {
		return "", errors.New("unsupported stored LAN egress identity")
	}
	return nativeEgressPolicyTopologyLANV1, nil
}
