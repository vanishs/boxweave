package native

import (
	"errors"
	"syscall"
	"testing"
)

func TestHostInUserNSMatchesInitInode(t *testing.T) {
	initNS := hostInUserNS(func(_ string, st *syscall.Stat_t) error {
		st.Ino = procUserInitIno
		return nil
	})
	if initNS {
		t.Fatal("init user namespace treated as nested")
	}
	nested := hostInUserNS(func(_ string, st *syscall.Stat_t) error {
		st.Ino = 7935
		return nil
	})
	if !nested {
		t.Fatal("nested user namespace missed")
	}
	if hostInUserNS(func(string, *syscall.Stat_t) error { return errors.New("missing") }) {
		t.Fatal("observation failure treated as nested")
	}
}
