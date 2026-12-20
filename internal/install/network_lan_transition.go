package install

import (
	"context"
	"errors"
	"fmt"
)

// Activation is the only transition from the boot fence to routed traffic.
// The caller owns the writer lock and has checked the Incus and link identities.
// Never replay a batch after a write error or uncertain readback.
func replaceLANFence(ctx context.Context, fence, guard nativeLANRouteGuardPlan, handle uint64,
	witness func(context.Context, nativeLANRouteGuardPlan, bool) (uint64, error),
	write func(context.Context, string) error) error {
	if handle == 0 || fence.Table == "" || guard.Table != fence.Table || guard.DigestSHA256 == fence.DigestSHA256 {
		return errors.New("invalid LAN fence transition")
	}
	if err := ctx.Err(); err != nil {
		return err
	}
	current, err := witness(ctx, fence, false)
	if err != nil {
		return err
	}
	if current != handle {
		return errors.New("LAN boot fence replaced during activation")
	}
	if err = ctx.Err(); err != nil {
		return err
	}
	batch := fmt.Sprintf("delete table inet handle %d\ncreate table inet %s\n%s", handle, guard.Table, guard.Ruleset)
	if err = write(ctx, batch); err != nil {
		return fmt.Errorf("LAN guard outcome uncertain: %w", err)
	}
	after, err := witness(ctx, guard, true)
	if err != nil {
		return fmt.Errorf("LAN guard poststate unverified: %w", err)
	}
	if after == 0 {
		return errors.New("missing active LAN handle")
	}
	return nil
}
