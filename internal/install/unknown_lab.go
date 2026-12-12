//go:build boxweave_lab

package install

import (
	"context"
	"errors"
)

// The lab adapter never falls back to an online/no-lock local review.
func EnterOfflineUnknownLab(ctx context.Context, p Plan) (context.Context, func(), error) {
	ctx, release, e := EnterLocalReviewedRecovery(ctx, p)
	if e != nil {
		return ctx, release, e
	}
	if !offlineLocalReview(ctx) {
		release()
		return ctx, func() {}, errors.New("UNKNOWN_LAB_REQUIRES_STOPPED_CONTROLLER")
	}
	return ctx, release, nil
}
