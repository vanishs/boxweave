package native

import (
	"context"
	"net/http"

	"github.com/lxc/incus/v7/shared/api"
)

// RenameBox changes a stopped owned instance name. UUID and incarnation stay
// the same; the caller updates the owned ledger only after this postread.
func (r Reader) RenameBox(ctx context.Context, name, uuid, next string) (string, error) {
	if !safeName.MatchString(name) || !safeName.MatchString(next) || name == next || uuid == "" {
		return "", ErrNativeUnsupported
	}
	c, inst, _, err := r.confinedExactBox(ctx, name, uuid)
	if err != nil {
		return "", err
	}
	if inst.Status != "Stopped" {
		return "", ErrNativeUnsupported
	}
	if _, _, err = c.GetInstance(next); err == nil {
		return "", ErrNotOwned
	} else if !api.StatusErrorCheck(err, http.StatusNotFound) {
		return "", err
	}
	op, err := c.RenameInstance(name, api.InstancePost{Name: next})
	if err != nil {
		return "", err
	}
	id := op.Get().ID
	if id == "" {
		return "", ErrUnverified
	}
	return id, nil
}

func (r Reader) VerifyRenamedBox(ctx context.Context, from, next, uuid, nativeID string) error {
	if nativeID == "" {
		return ErrUnverified
	}
	final, err := r.ObserveUntilFinal(ctx, nativeID)
	if err != nil {
		return err
	}
	if final == nil || final.ID != nativeID || final.StatusCode != api.Success {
		return ErrUnverified
	}
	current, _, err := r.GetExactBox(ctx, next, uuid)
	if err != nil || current.UUID != uuid || current.NativeState != "Stopped" {
		return ErrUnverified
	}
	c, err := r.confined(ctx)
	if err != nil {
		return err
	}
	_, _, err = c.GetInstance(from)
	if api.StatusErrorCheck(err, http.StatusNotFound) {
		return nil
	}
	if err != nil {
		return err
	}
	return ErrUnverified
}
