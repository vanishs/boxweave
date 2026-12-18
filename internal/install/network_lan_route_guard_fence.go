package install

import (
	"errors"
	"fmt"
	"strings"
)

// nativeLANRouteGuardFenceCompile produces a restrictive same-table plan with
// no reviewed uplink accepts. It is the deny-first preimage before the full
// topology guard may be installed. Not a production activation caller.
func nativeLANRouteGuardFenceCompile(target NativePrepareTarget, w nativeLANWorkloadInventory,
	host nativeLANHostInventory) (nativeLANRouteGuardPlan, error) {
	// Explicit empty uplink review: ordinary LAN remains fenced until the
	// separately reviewed full guard replaces this plan under the journal.
	return nativeLANRouteGuardCompile(target, w, host, nil)
}

func nativeLANRouteGuardFenceCompileAllowPortDrift(target NativePrepareTarget, w nativeLANWorkloadInventory,
	host nativeLANHostInventory) (nativeLANRouteGuardPlan, error) {
	return nativeLANRouteGuardCompileAllowPortDrift(target, w, host, nil)
}

func nativeLANRouteGuardInstallBatch(plan nativeLANRouteGuardPlan) (string, error) {
	if err := nativeLANRouteGuardPlanValid(plan); err != nil {
		return "", err
	}
	// nft family syntax uses ';' inside the owned table. Reject shell/control
	// characters and any second table declaration.
	if strings.ContainsAny(plan.Ruleset, "\r`$") ||
		!strings.HasPrefix(plan.Ruleset, "table inet "+plan.Table+" {") ||
		strings.Count(plan.Ruleset, "table inet ") != 1 {
		return "", errors.New("LAN route guard ruleset is not one bounded owned table")
	}
	return plan.Ruleset, nil
}

func nativeLANRouteGuardReplaceBatch(before, after nativeLANRouteGuardPlan) (string, error) {
	if err := nativeLANRouteGuardPlanValid(before); err != nil {
		return "", err
	}
	if err := nativeLANRouteGuardPlanValid(after); err != nil {
		return "", err
	}
	if before.Table != after.Table || before.DigestSHA256 == after.DigestSHA256 {
		return "", errors.New("LAN route guard replace requires same table and exact digest delta")
	}
	install, err := nativeLANRouteGuardInstallBatch(after)
	if err != nil {
		return "", err
	}
	// One bounded nft batch: delete the owned table then recreate it. Do not
	// flush foreign tables or accept shell/metacharacter expansion.
	return fmt.Sprintf("delete table inet %s\n%s", after.Table, install), nil
}

// nativeLANRouteGuardReclaimBatch atomically deletes a same-name table and
// installs the restrictive fence in one nft batch. Used only after durable
// installed policy proves the owned table name; bare delete is never used.
func nativeLANRouteGuardReclaimBatch(fence nativeLANRouteGuardPlan) (string, error) {
	install, err := nativeLANRouteGuardInstallBatch(fence)
	if err != nil {
		return "", err
	}
	return fmt.Sprintf("delete table inet %s\n%s", fence.Table, install), nil
}

func nativeLANRouteGuardPlanValid(plan nativeLANRouteGuardPlan) error {
	if !nativeLANRouteGuardTable.MatchString(plan.Table) ||
		plan.DigestSHA256 == "" || plan.DigestSHA256 != nativeLANRouteGuardDigest(plan) ||
		plan.Ruleset == "" || plan.ExpectedKernelJSON == "" ||
		len(plan.Ruleset) > 256*8192 || len(plan.ExpectedKernelJSON) > 1<<20 {
		return errors.New("untrusted LAN route guard plan")
	}
	if strings.Contains(plan.Ruleset, "table inet ") &&
		!strings.Contains(plan.Ruleset, "table inet "+plan.Table+" {") {
		return errors.New("LAN route guard plan references a foreign table")
	}
	return nil
}
