package install

import (
	"context"
	"errors"
	"fmt"
	"strings"
)

type nativeLANRouteGuardPresence string

const (
	nativeLANRouteGuardAbsent    nativeLANRouteGuardPresence = "ABSENT"
	nativeLANRouteGuardPresent   nativeLANRouteGuardPresence = "PRESENT"
	nativeLANRouteGuardForeign   nativeLANRouteGuardPresence = "FOREIGN"
	nativeLANRouteGuardUncertain nativeLANRouteGuardPresence = "UNCERTAIN"
)

// errLANRouteGuardForeignTable is returned when an nft table occupies the
// owned LAN guard name but does not match the approved fence or guard
// digests. Callers must not delete on string match; unproven tables stay.
var errLANRouteGuardForeignTable = errors.New("foreign or unexpected nft table occupies LAN route guard name")

type nativeLANRouteGuardWitness func(context.Context, nativeLANRouteGuardPlan) error
type nativeLANRouteGuardObserve func(context.Context, string) (nativeLANRouteGuardPresence, string, error)
type nativeLANRouteGuardBatch func(context.Context, string) error

// nativeLANRouteGuardInstallOnce is the package-private fence-first kernel
// transition. It is not MCP-reachable. On any post-fence failure the
// restrictive fence must remain; the caller records UNKNOWN and must not
// replay or relax ACLs.
func nativeLANRouteGuardInstallOnce(ctx context.Context,
	fence, guard nativeLANRouteGuardPlan,
	observe nativeLANRouteGuardObserve,
	witness nativeLANRouteGuardWitness,
	write nativeLANRouteGuardBatch) (nativeLANRouteGuardWriteOutcome, error) {
	out := nativeLANRouteGuardWriteOutcome{
		FencePlanSHA: fence.DigestSHA256, GuardPlanSHA: guard.DigestSHA256,
	}
	if observe == nil || witness == nil || write == nil {
		return out, errors.New("missing LAN route guard observe, witness or batch executor")
	}
	if err := nativeLANRouteGuardPlanValid(fence); err != nil {
		return out, err
	}
	if err := nativeLANRouteGuardPlanValid(guard); err != nil {
		return out, err
	}
	if fence.Table != guard.Table || fence.DigestSHA256 == guard.DigestSHA256 {
		return out, errors.New("LAN route guard install requires owned fence-to-guard delta")
	}
	if strings.Contains(guard.Ruleset, "ct direction original") &&
		!strings.Contains(fence.Ruleset, "ct direction original") {
		// Expected: fence has no uplink accepts; guard may.
	} else if strings.Contains(fence.Ruleset, "ct direction original") {
		return out, errors.New("LAN route guard fence must not authorize reviewed uplinks")
	}
	if err := ctx.Err(); err != nil {
		return out, err
	}
	presence, digest, err := observe(ctx, fence.Table)
	if err != nil {
		return out, fmt.Errorf("LAN route guard preimage observation refused: %w", err)
	}
	switch presence {
	case nativeLANRouteGuardAbsent:
		if digest != "" {
			return out, errors.New("absent LAN route guard reported a digest")
		}
	case nativeLANRouteGuardPresent:
		if digest != fence.DigestSHA256 && digest != guard.DigestSHA256 {
			return out, errors.New("installed LAN route guard digest drifted from approved fence/guard")
		}
		if digest == guard.DigestSHA256 {
			// Exact completed guard already present: independently witness
			// and refuse a second native rewrite. Attempted marks that the
			// kernel was inspected under this original.
			if err := witness(ctx, guard); err != nil {
				return out, fmt.Errorf("existing LAN route guard witness refused: %w", err)
			}
			out.Attempted = true
			out.FenceVerified = true
			out.GuardVerified = true
			return out, nil
		}
	case nativeLANRouteGuardForeign:
		return out, errLANRouteGuardForeignTable
	default:
		return out, errors.New("LAN route guard preimage uncertain; refuse write")
	}

	// Deny-first: ensure restrictive fence before full guard.
	if presence == nativeLANRouteGuardAbsent {
		install, err := nativeLANRouteGuardInstallBatch(fence)
		if err != nil {
			return out, err
		}
		out.Attempted = true
		if err := write(ctx, install); err != nil {
			return out, fmt.Errorf("LAN fence nft batch UNKNOWN, do not retry: %w", err)
		}
		if err := witness(ctx, fence); err != nil {
			return out, fmt.Errorf("LAN fence post-ACK kernel UNKNOWN, do not retry: %w", err)
		}
		out.FenceVerified = true
	} else {
		if err := witness(ctx, fence); err != nil {
			return out, fmt.Errorf("existing LAN fence witness refused: %w", err)
		}
		out.FenceVerified = true
	}
	if err := ctx.Err(); err != nil {
		return out, err
	}
	replace, err := nativeLANRouteGuardReplaceBatch(fence, guard)
	if err != nil {
		return out, err
	}
	out.Attempted = true
	if err := write(ctx, replace); err != nil {
		// Fence remains installed; never roll back here.
		return out, fmt.Errorf("LAN guard replace UNKNOWN after fence; leave fence: %w", err)
	}
	if err := witness(ctx, guard); err != nil {
		return out, fmt.Errorf("LAN guard post-ACK kernel UNKNOWN after fence; leave restrictive state: %w", err)
	}
	out.GuardVerified = true
	return out, nil
}

// nativeLANRouteGuardJournaledInstallOnce composes durable intent, fence-first
// kernel mutation and completion. Not wired to production dispatch.
func nativeLANRouteGuardJournaledInstallOnce(ctx context.Context, dir string, uid uint32,
	scope nativeLANRouteGuardJournalScope, fence, guard nativeLANRouteGuardPlan,
	observe nativeLANRouteGuardObserve, witness nativeLANRouteGuardWitness,
	write nativeLANRouteGuardBatch, beforeCommit func() error) (nativeLANRouteGuardJournalReceipt, error) {
	none := nativeLANRouteGuardJournalReceipt{
		Status: "NOT_DISPATCHED", OriginalID: scope.OriginalID,
		FenceSHA256: scope.FenceSHA256, GuardSHA256: scope.GuardSHA256,
	}
	if scope.FenceSHA256 != fence.DigestSHA256 || scope.GuardSHA256 != guard.DigestSHA256 {
		return none, errors.New("durable LAN route guard journal cannot authorize unverified plan digests")
	}
	if scope.PolicyIdentity != nativeEgressPolicyTopologyLANV1 {
		return none, errors.New("LAN route guard writer requires topology-lan-v1 identity")
	}
	if observe == nil || witness == nil || write == nil {
		return none, errors.New("missing independent LAN route guard observe/witness/batch")
	}
	return nativeLANRouteGuardJournalOnce(ctx, dir, uid, scope,
		func(ctx context.Context) (nativeLANRouteGuardWriteOutcome, error) {
			return nativeLANRouteGuardInstallOnce(ctx, fence, guard, observe, witness, write)
		}, beforeCommit)
}

func nativeLANRouteGuardFixedNftBatch(ctx context.Context, script string) error {
	return nativePeerGuardFixedNftBatch(ctx, script)
}
