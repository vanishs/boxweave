package control

import (
	"errors"
	"testing"

	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

func TestTransferNativeErrorKeepsTreeRemainderUnknown(t *testing.T) {
	err := transferNativeError(native.ErrUnverified)
	var denied state.PreDispatchError
	if errors.As(err, &denied) {
		t.Fatalf("partial tree remainder mapped to pre-dispatch failure: %v", err)
	}
	if !errors.As(transferNativeError(native.ErrGuestTreeTooLarge), &denied) || denied.Class != "SFTP_TRANSFER_SIZE_LIMIT" {
		t.Fatal("pre-mkdir tree cap refusal lost")
	}
}
