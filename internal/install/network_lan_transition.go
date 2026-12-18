package install

import (
	"context"
	"errors"
	"fmt"
)

// Probe must authenticate the current installation's ownership separately
// from the live rule comparison. Zero handle means proven absence. Uncertain
// observations must return an error. The caller holds the writer lock and
// journals intent before invoking install. There is no automatic retry.
type nativeLANProbe func(context.Context, string) (handle uint64, owned bool, err error)
type nativeLANWitness func(context.Context, nativeLANRouteGuardPlan) error
type nativeLANWrite func(context.Context, string) error

func (b nativeLANBoundary) install(ctx context.Context, probe nativeLANProbe, verify nativeLANWitness, write nativeLANWrite) error {
	if probe == nil || verify == nil || write == nil {
		return errors.New("missing LAN transition adapter")
	}
	fence, err := b.compileGuard(true)
	if err != nil {
		return err
	}
	guard, err := b.compileGuard(false)
	if err != nil {
		return err
	}
	if err = ctx.Err(); err != nil {
		return err
	}
	handle, owned, err := probe(ctx, fence.Table)
	if err != nil {
		return err
	}
	if handle == 0 {
		if owned {
			return errors.New("inconsistent absent LAN table")
		}
		// Exclusive creation prevents attaching our rules to a racing table.
		if err = write(ctx, "create table inet "+fence.Table+"\n"+fence.Ruleset); err != nil {
			return fmt.Errorf("LAN fence outcome uncertain: %w", err)
		}
		handle, owned, err = probe(ctx, fence.Table)
		if err != nil {
			return err
		}
	} else if owned && verify(ctx, guard) == nil {
		return nil
	}
	if !owned || handle == 0 {
		return errors.New("LAN table ownership unverified")
	}
	if err = verify(ctx, fence); err != nil {
		return fmt.Errorf("LAN fence mismatch: %w", err)
	}
	if err = ctx.Err(); err != nil {
		return err
	}
	// Bind deletion to the witnessed kernel object. Both operations commit
	// in one batch. Concurrent name reuse must fail rather than overwrite.
	batch := fmt.Sprintf("delete table inet handle %d\ncreate table inet %s\n%s", handle, guard.Table, guard.Ruleset)
	if err = write(ctx, batch); err != nil {
		return fmt.Errorf("LAN guard outcome uncertain: %w", err)
	}
	if err = verify(ctx, guard); err != nil {
		return fmt.Errorf("LAN guard poststate unverified: %w", err)
	}
	return nil
}
