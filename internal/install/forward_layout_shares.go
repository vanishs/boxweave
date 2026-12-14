package install

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"reflect"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/hostlayout"
	"github.com/vanishs/boxweave/internal/hostshares"
)

// A supplementary, root-owned immutable review is retained separately
// from the original installation preimage. The legacy state/scoped file
// seals therefore remain unchanged. This is installation lineage, not a
// general opt-in marker or a caller-controlled flag.
const layoutSharesDefaultReceiptPath = hostlayout.V2SharesDir + "/default-policy-v1.json"

func reviewForwardLayoutSharesDefault(ctx context.Context, p Plan) (*ForwardLayoutSharesDefault, error) {
	r, _, err := nativePeerFreshVerifiedPlanAt(hostlayout.V1ScopedDir)
	if err != nil || r.Project != p.Project || nativePeerFreshQuarantineReceiptAt(hostlayout.V1ScopedDir, r) != nil {
		return nil, errors.New("UPGRADE_SHARES_HISTORICAL_ORIGIN_UNVERIFIED")
	}
	pre, err := scopedForwardPreimageReadAt(hostlayout.V1ScopedDir, r)
	if err != nil {
		return nil, err
	}
	c, err := prepareClient(ctx)
	if err != nil {
		return nil, err
	}
	pr, tag, err := c.UseProject(p.Project).GetProject(p.Project)
	if err != nil || pr == nil || pr.Name != p.Project || tag == "" {
		return nil, errors.New("UPGRADE_SHARES_HISTORICAL_PROJECT_UNVERIFIED")
	}
	return planLayoutSharesDefault(pre, pr.Writable())
}

// Validate the permanent review from its original, not the live Project.
// During migration a matching target can be observed before the supplemental
// record exists; after activation the record is mandatory for this lineage.
func validateLayoutSharesDefaultReview(review ForwardUpgradeReview, pre scopedRetirementPreimage) error {
	if !validForwardLayoutReview(review) || review.ReviewSHA256 != forwardReviewDigest(review) ||
		review.Baseline != ForwardBaseline || !validRetirementReviewSHA(review.HostSHA256) ||
		!validRetirementReviewSHA(review.ManifestSHA) ||
		review.Project != pre.Origin.Project || review.LayoutUpgrade.SharesDefault == nil {
		return errors.New("UPGRADE_SHARES_DEFAULT_RECEIPT_INVALID")
	}
	_, target, err := layoutSharesDefaultEndpoints(pre)
	if err != nil {
		return err
	}
	_, source, err := review.LayoutUpgrade.SharesDefault.endpoint(pre, target, "target")
	if err != nil || source {
		return errors.New("UPGRADE_SHARES_DEFAULT_RECEIPT_CHANGED")
	}
	return nil
}

func readLayoutSharesDefaultReview(pre scopedRetirementPreimage) (*ForwardUpgradeReview, error) {
	raw, _, err := diagnosticReadFile(layoutSharesDefaultReceiptPath, 0, true, 65536)
	if errors.Is(err, os.ErrNotExist) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	if err = hostshares.VerifyNamespace(); err != nil {
		return nil, err
	}
	var review ForwardUpgradeReview
	if json.Unmarshal(raw, &review) != nil || validateLayoutSharesDefaultReview(review, pre) != nil {
		return nil, errors.New("UPGRADE_SHARES_DEFAULT_RECEIPT_UNVERIFIED")
	}
	host, err := migrationHostDigest()
	if err != nil || host != review.HostSHA256 {
		return nil, errors.New("UPGRADE_SHARES_DEFAULT_RECEIPT_HOST_CHANGED")
	}
	return &review, nil
}

// Only the exact layout Forward coordinator calls this, after the move
// sequence, with the original MIGRATING receipt and exclusive locks.
// All previous native/ledger/file continuity checks remain in force.
func applyForwardLayoutSharesDefault(ctx context.Context, p Plan, receipt ForwardUpgradeReceipt) error {
	if receipt.Review.LayoutUpgrade == nil {
		return errors.New("UPGRADE_SHARES_MIGRATION_PHASE_UNVERIFIED")
	}
	e := receipt.Review.LayoutUpgrade.SharesDefault
	if e == nil {
		return nil // A retained pre-extension layout original.
	}
	if receipt.Phase != "MIGRATING" || validateForwardLayoutReceipt(receipt) != nil ||
		receipt.LayoutMove.Step != forwardLayoutSequenceDone {
		return errors.New("UPGRADE_SHARES_MIGRATION_PHASE_UNVERIFIED")
	}
	if err := scopedRetirementInactive(ctx, serviceName, scopedLifecycleUnitName); err != nil {
		return err
	}
	r, _, err := nativePeerFreshVerifiedPlan()
	if err != nil || r.Project != p.Project || nativePeerFreshQuarantineReceipt(r) != nil {
		return errors.New("UPGRADE_SHARES_HISTORICAL_ORIGIN_UNVERIFIED")
	}
	pre, err := scopedForwardPreimageRead(r)
	if err != nil {
		return err
	}
	c, err := prepareClient(ctx)
	if err != nil {
		return err
	}
	own := c.UseProject(p.Project)
	pr, tag, err := own.GetProject(p.Project)
	if err != nil || pr == nil || pr.Name != p.Project || tag == "" {
		return errors.New("UPGRADE_SHARES_HISTORICAL_PROJECT_UNVERIFIED")
	}
	target, source, err := e.endpoint(pre, pr.Writable(), "either")
	if err != nil {
		return err
	}
	recorded, err := readLayoutSharesDefaultReview(pre)
	if err != nil || (recorded != nil && (source || !reflect.DeepEqual(*recorded, receipt.Review))) {
		return errors.New("UPGRADE_SHARES_DEFAULT_RECEIPT_CHANGED")
	}
	if source {
		if err = hostshares.VerifyFreshNamespacePrefix(); err != nil {
			return err
		}
		if err = hostshares.PrepareFreshNamespace(); err != nil {
			return err
		}
	} else if err = hostshares.VerifyFreshNamespace(); err != nil {
		return err
	}
	// No existing Box is enrolled. The new empty namespace and every
	// historical owned Create receipt must independently agree.
	if err = hostshares.VerifyRegisteredViews(shareLineageObserver(ctx, r)); err != nil {
		return err
	}
	if err = forwardOperationInventoryErrorFromClient(own); err != nil {
		return err
	}
	if source {
		// Reuse the existing ETag-bound native endpoint under the reviewed
		// Forward transaction. Do not alter any instance or profile.
		if err = own.UpdateProject(p.Project, target, tag); err != nil {
			return errors.New("UPGRADE_SHARES_PROJECT_EFFECT_UNCERTAIN: inspect original upgrade status")
		}
	}
	verify := func() error {
		next, etag, err := own.GetProject(p.Project)
		if err != nil || next == nil || next.Name != p.Project || etag == "" {
			return errors.New("UPGRADE_SHARES_TARGET_POLICY_UNVERIFIED")
		}
		_, old, err := e.endpoint(pre, next.Writable(), "target")
		if err != nil || old {
			return errors.New("UPGRADE_SHARES_TARGET_POLICY_UNVERIFIED")
		}
		return nil
	}
	for i := 0; i < 2; i++ {
		if err = verify(); err != nil {
			return err
		}
	}
	if err = hostshares.VerifyFreshNamespace(); err != nil {
		return err
	}
	if recorded == nil {
		if err = validateLayoutSharesDefaultReview(receipt.Review, pre); err != nil {
			return err
		}
		raw, err := json.Marshal(receipt.Review)
		if err != nil || len(raw) >= 65536 {
			return errors.New("UPGRADE_SHARES_DEFAULT_RECEIPT_INVALID")
		}
		if err = forwardAtomicWrite(layoutSharesDefaultReceiptPath, append(raw, '\n'), 0600, 0, 0); err != nil {
			return fmt.Errorf("UPGRADE_SHARES_DEFAULT_RECEIPT_WRITE: %w", err)
		}
	}
	after, err := readLayoutSharesDefaultReview(pre)
	if err != nil || after == nil || !reflect.DeepEqual(*after, receipt.Review) {
		return errors.New("UPGRADE_SHARES_DEFAULT_RECEIPT_UNVERIFIED")
	}
	return verify()
}

// These functions share the same pure endpoint classifier with the normal
// Forward witness. A target is never accepted on the old filesystem layout.
func layoutSharesDefaultObservation(pre scopedRetirementPreimage, e *ForwardLayoutSharesDefault, actual api.ProjectPut, required string, layout int) (api.ProjectPut, error) {
	target, source, err := e.endpoint(pre, actual, required)
	if err != nil {
		return api.ProjectPut{}, err
	}
	if layout == hostlayout.LayoutV1 {
		if !source {
			return api.ProjectPut{}, errors.New("UPGRADE_SHARES_PREMATURE_TARGET")
		}
		return target, nil
	}
	if layout != hostlayout.LayoutV2 {
		return api.ProjectPut{}, errors.New("UPGRADE_SHARES_LAYOUT_UNVERIFIED")
	}
	if source {
		if pre.layoutSharesApplied {
			return api.ProjectPut{}, errors.New("UPGRADE_SHARES_DEFAULT_POLICY_MISSING")
		}
		err = hostshares.VerifyFreshNamespacePrefix()
	} else {
		err = hostshares.VerifyFreshNamespace()
		if err == nil && required == "target" && !pre.layoutSharesApplied {
			err = errors.New("UPGRADE_SHARES_DEFAULT_RECEIPT_MISSING")
		}
	}
	return target, err
}
