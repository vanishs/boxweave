package native

import (
	"errors"
	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
	"testing"
)

type c1TuningProjectFake struct {
	incus.InstanceServer
	version string
	reads   int
}

func (f *c1TuningProjectFake) GetServer() (*api.Server, string, error) {
	f.reads++
	s := &api.Server{}
	s.Environment.ServerVersion = f.version
	return s, "", nil
}
func TestC1TuningProjectPermission(t *testing.T) {
	restricted := map[string]string{"restricted": "true"}
	allowed := map[string]string{"restricted": "true", "restricted.containers.lowlevel": "allow"}
	off := false
	delay := int64(0)
	priority := 0
	for _, v := range []string{"7.5", "7.6", "7.7", "8.0"} {
		f := &c1TuningProjectFake{version: v}
		if !errors.Is((InstanceOptions{MemorySwap: &off}).checkTuningProject(f, restricted), ErrProjectLowlevelDenied) || f.reads != 0 {
			t.Fatal(v, "explicit false must respect native policy")
		}
		if err := (InstanceOptions{MemorySwap: &off, BootDelay: &delay}).checkTuningProject(f, allowed); err != nil || f.reads != 0 {
			t.Fatal(v, err)
		}
		if err := (InstanceOptions{CPUPriority: &priority}).checkTuningProject(f, restricted); err != nil || f.reads != 0 {
			t.Fatal(v, err)
		}
		err := (InstanceOptions{BootDelay: &delay}).checkTuningProject(f, restricted)
		want := v == "7.7" || v == "8.0"
		if errors.Is(err, ErrProjectLowlevelDenied) != want || (!want && err != nil) || f.reads != 1 {
			t.Fatal(v, err)
		}
	}
}
