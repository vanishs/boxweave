package native

import (
	"context"
	"errors"
	"reflect"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/endpoint"
	"github.com/vanishs/boxweave/internal/hostlayout"
)

const endpointTestID = "0123456789abcdef0123456789abcdef"
const endpointTestDevice = "bwpf-0123456789abcdef"

func endpointTestSpec(listen, connect endpoint.Endpoint, ack bool) ForwardSpec {
	f := NewEndpointForwardSpec(endpointTestID, endpointTestDevice, endpoint.Pair{Listen: listen, Connect: connect}, ack)
	if listen.Type == endpoint.Unix {
		f.unixOwner = hostlayout.EndpointOwner{UID: 1234, GID: 2345}
	}
	return f
}

func TestEndpointNativeExactProtocolMatrix(t *testing.T) {
	unix, _ := endpoint.ManagedUnixListener(endpointTestID)
	listeners := []struct {
		e      endpoint.Endpoint
		native string
	}{
		{endpoint.Endpoint{Type: endpoint.TCP, Address: "127.0.0.1", Port: 1234}, "tcp:127.0.0.1:1234"},
		{endpoint.Endpoint{Type: endpoint.UDP, Address: "::1", Port: 1234}, "udp:[::1]:1234"},
		{unix, "unix:" + unix.Path},
	}
	targets := []struct {
		e      endpoint.Endpoint
		native string
	}{
		{endpoint.Endpoint{Type: endpoint.TCP, Address: "127.0.0.1", Port: 4567}, "tcp:127.0.0.1:4567"},
		{endpoint.Endpoint{Type: endpoint.UDP, Address: "127.0.0.1", Port: 4567}, "udp:127.0.0.1:4567"},
		{endpoint.Endpoint{Type: endpoint.Unix, Path: "/run/app.sock"}, "unix:/run/app.sock"},
		{endpoint.Endpoint{Type: endpoint.Unix, Path: "@app"}, "unix:@app"},
	}
	for _, l := range listeners {
		for _, c := range targets {
			t.Run(l.native+"->"+c.native, func(t *testing.T) {
				f := endpointTestSpec(l.e, c.e, false)
				if l.e.Type == endpoint.UDP && c.e.Type != endpoint.UDP {
					if f.Validate() == nil || f.nativeDevice() != nil || f.MatchesDevice(nil) {
						t.Fatal("unsupported pair compiled")
					}
					return
				}
				if err := f.Validate(); err != nil {
					t.Fatal(err)
				}
				want := map[string]string{"type": "proxy", "bind": "host", "listen": l.native, "connect": c.native}
				if l.e.Type == endpoint.Unix {
					want["mode"] = "0660"
					want["uid"] = "1234"
					want["gid"] = "2345"
				}
				if got := f.nativeDevice(); !reflect.DeepEqual(got, want) || !f.MatchesDevice(want) {
					t.Fatal(got, want)
				}
				original := api.DevicesMap{"root": {"type": "disk", "path": "/", "pool": "test"}}
				added, err := forwardInstanceDeviceChange(original, original, f, true)
				if err != nil || !f.MatchesDevice(added[f.Device]) || len(original) != 1 {
					t.Fatal(added, err)
				}
				removed, err := forwardInstanceDeviceChange(added, added, f, false)
				if err != nil || !reflect.DeepEqual(removed, original) {
					t.Fatal(removed, err)
				}
				if _, err = forwardInstanceDeviceChange(original, added, f, true); !errors.Is(err, ErrNativeDependents) {
					t.Fatal("inherited device overwritten", err)
				}
				if _, err = forwardInstanceDeviceChange(added, original, f, false); !errors.Is(err, ErrNativeDependents) {
					t.Fatal("missing expanded proxy deleted", err)
				}
				for key, value := range map[string]string{"bind": "instance", "nat": "true", "proxy_protocol": "true", "connect": "tcp:10.1.2.3:80", "listen": "tcp:0.0.0.0:80", "uid": "123", "gid": "123", "mode": "0777"} {
					drift := copyInstanceDevices(added)
					drift[f.Device][key] = value
					if f.MatchesDevice(drift[f.Device]) {
						t.Fatal("accepted native drift", key)
					}
					if _, err = forwardInstanceDeviceChange(added, drift, f, false); !errors.Is(err, ErrNativeDependents) {
						t.Fatal("deleted drifted expanded proxy", key, err)
					}
					if _, err = forwardInstanceDeviceChange(drift, added, f, false); !errors.Is(err, ErrNativeDependents) {
						t.Fatal("deleted drifted local proxy", key, err)
					}
				}
			})
		}
	}
}

func TestEndpointNativeIdentityAndExposure(t *testing.T) {
	l := endpoint.Endpoint{Type: endpoint.TCP, Address: "0.0.0.0", Port: 1234}
	c := endpoint.Endpoint{Type: endpoint.Unix, Path: "/run/app.sock"}
	f := endpointTestSpec(l, c, false)
	if f.Validate() == nil {
		t.Fatal("unacknowledged external listener")
	}
	f.ExternalAcknowledged = true
	if (Reader{}).AuthorizeForwardCreate(f) == nil {
		t.Fatal("missing host exposure policy")
	}
	if err := (Reader{ExternalForwardAllow: "all"}).AuthorizeForwardCreate(f); err != nil {
		t.Fatal(err)
	}
	for _, change := range []func(*ForwardSpec){
		func(f *ForwardSpec) { f.ForwardID = "" },
		func(f *ForwardSpec) { f.Device = "bwpf-ffffffffffffffff" },
		func(f *ForwardSpec) { f.ForwardID = "0123456789abcdef0123456789abcdeg" },
		func(f *ForwardSpec) { f.Protocol = "tcp" },
		func(f *ForwardSpec) { f.HostBind = "127.0.0.1" },
		func(f *ForwardSpec) { f.HostPort = 1234 },
		func(f *ForwardSpec) { f.GuestPort = 80 },
		func(f *ForwardSpec) { f.Endpoints.Connect.Path = "/run/../foreign.sock" },
	} {
		bad := f
		change(&bad)
		if bad.Validate() == nil || bad.nativeDevice() != nil {
			t.Fatal("invalid typed identity accepted", bad)
		}
	}
	// Policy follows listener, never target protocol or path.
	f.Endpoints.Listen.Address = "127.0.0.1"
	f.ExternalAcknowledged = false
	if err := (Reader{}).AuthorizeForwardCreate(f); err != nil {
		t.Fatal(err)
	}
	unix, _ := endpoint.ManagedUnixListener(endpointTestID)
	f = endpointTestSpec(unix, c, false)
	if f.Validate() != nil || (Reader{ExternalForwardAllow: "all"}).AuthorizeForwardCreate(f) == nil {
		t.Fatal("UDS filesystem policy gate missing")
	}
	// Both mutation directions must refuse before contacting Incus.
	for _, create := range []bool{true, false} {
		if id, err := (Reader{}).UpdateOwnedForward(context.Background(), "not-contacted", "not-contacted", f, create); id != "" || (!errors.Is(err, ErrNativeUnsupported) && !errors.Is(err, ErrNativeDependents)) {
			t.Fatal(id, err)
		}
	}
	f.Endpoints.Listen.Path = "/tmp/foreign.sock"
	if f.Validate() == nil {
		t.Fatal("arbitrary Host path accepted")
	}
}

func TestEndpointNativeNetworkDefaultParity(t *testing.T) {
	for _, protocol := range []string{"tcp", "udp"} {
		for _, addr := range []string{"127.0.0.1", "::1", "0.0.0.0", "::"} {
			old := ForwardSpec{Device: endpointTestDevice, Protocol: protocol, HostBind: addr, HostPort: 1234, GuestPort: 80, ExternalAcknowledged: true}
			typed := NewEndpointForwardSpec(endpointTestID, endpointTestDevice, endpoint.NetworkPair(protocol, addr, 1234, 80), true)
			if !reflect.DeepEqual(old.nativeDevice(), typed.nativeDevice()) || !typed.MatchesDevice(old.nativeDevice()) {
				t.Fatal(old, typed)
			}
		}
	}
}

func TestEndpointCompetingNativeListener(t *testing.T) {
	l, _ := endpoint.ManagedUnixListener(endpointTestID)
	addr := nativeEndpoint(l)
	for _, devices := range []api.DevicesMap{
		{"foreign": {"type": "proxy", "bind": "host", "listen": addr}},
		{"foreign": {"type": "proxy", "listen": addr}},
	} {
		for _, instance := range []api.Instance{
			{InstancePut: api.InstancePut{Devices: devices}},
			{ExpandedDevices: devices},
		} {
			if err := rejectCompetingUnixListener([]api.Instance{instance}, addr); !errors.Is(err, ErrEndpointPathOccupied) {
				t.Fatal("competing local/expanded listener not refused", err)
			}
		}
	}
	if err := rejectCompetingUnixListener(nil, addr); err != nil {
		t.Fatal(err)
	}
}

func TestEndpointDispatchRequiresOriginalObservation(t *testing.T) {
	dir := hostlayout.EndpointIdentity{Device: 1, Inode: 2}
	before := hostlayout.EndpointObservation{Directory: dir}
	present := before
	present.Present = true
	present.Socket = hostlayout.EndpointIdentity{Device: 1, Inode: 3, ChangeSec: 4}
	if err := compareEndpointDispatch(before, before, true); err != nil {
		t.Fatal(err)
	}
	if err := compareEndpointDispatch(present, present, false); err != nil {
		t.Fatal(err)
	}
	for _, pair := range []struct {
		recorded, current hostlayout.EndpointObservation
		create            bool
	}{
		{before, present, true}, {present, before, false}, {before, before, false},
		{present, hostlayout.EndpointObservation{Directory: dir, Present: true, Socket: hostlayout.EndpointIdentity{Device: 1, Inode: 9}}, false},
		{before, hostlayout.EndpointObservation{Directory: hostlayout.EndpointIdentity{Device: 1, Inode: 99}}, true},
	} {
		if err := compareEndpointDispatch(pair.recorded, pair.current, pair.create); !errors.Is(err, ErrEndpointPathUnverified) {
			t.Fatal("invalid original evidence accepted", pair, err)
		}
	}
}

func TestEndpointLifecycleObservationAndArchiveProxyRefusal(t *testing.T) {
	l, _ := endpoint.ManagedUnixListener(endpointTestID)
	f := endpointTestSpec(l, endpoint.Endpoint{Type: endpoint.Unix, Path: "@app"}, false)
	for _, status := range []string{"Stopped", "Frozen", "Error", ""} {
		if forwardListenerRuntimeObserved(f, status) {
			t.Fatal("inactive Unix proxy verified", status)
		}
	}
	for _, status := range []string{"Running", "Ready"} {
		if !forwardListenerRuntimeObserved(f, status) {
			t.Fatal("active status refused", status)
		}
	}
	d := api.DevicesMap{f.Device: f.nativeDevice()}
	if !hasInstanceProxy(&api.Instance{InstancePut: api.InstancePut{Devices: d}}) || !hasInstanceProxy(&api.Instance{ExpandedDevices: d}) || hasInstanceProxy(&api.Instance{}) {
		t.Fatal("proxy metadata classification failed")
	}
}

func TestPowerForwardExactInventory(t *testing.T) {
	for _, kind := range []endpoint.Kind{endpoint.TCP, endpoint.UDP} {
		f := endpointTestSpec(endpoint.Endpoint{Type: kind, Address: "127.0.0.1", Port: 2345},
			endpoint.Endpoint{Type: kind, Address: "127.0.0.1", Port: 80}, false)
		i := &api.Instance{}
		i.Devices = api.DevicesMap{f.Device: f.nativeDevice()}
		i.ExpandedDevices = api.DevicesMap{f.Device: f.nativeDevice()}
		if err := exactPowerForwards(i, []ForwardSpec{f}); err != nil {
			t.Fatal(err)
		}
		for _, devices := range []api.DevicesMap{i.Devices, i.ExpandedDevices} {
			devices["foreign"] = api.ConfigMap{"type": "proxy"}
			if exactPowerForwards(i, []ForwardSpec{f}) == nil {
				t.Fatal("extra proxy accepted")
			}
			delete(devices, "foreign")
			devices[f.Device]["nat"] = "true"
			if exactPowerForwards(i, []ForwardSpec{f}) == nil {
				t.Fatal("changed proxy accepted")
			}
			delete(devices[f.Device], "nat")
		}
		f.Endpoints.Listen.Address = "0.0.0.0"
		f.ExternalAcknowledged = true
		i.Devices[f.Device], i.ExpandedDevices[f.Device] = f.nativeDevice(), f.nativeDevice()
		if exactPowerForwards(i, []ForwardSpec{f}) == nil {
			t.Fatal("public listener authorized by power")
		}
	}
}

func TestPowerWithoutClaimsChecksBothProxyViews(t *testing.T) {
	for _, action := range []string{"start", "restart", "stop"} {
		inst := &api.Instance{}
		if checkPowerInventory(inst, action, nil) != nil {
			t.Fatal(action, "clean inventory rejected")
		}
		for _, expanded := range []bool{false, true} {
			inst.Devices, inst.ExpandedDevices = nil, nil
			devices := api.DevicesMap{"unexpected": api.ConfigMap{"type": "proxy"}}
			if expanded {
				inst.ExpandedDevices = devices
			} else {
				inst.Devices = devices
			}
			if !observedBoxState("lab", "owned", "uuid", inst).HasProxy {
				t.Fatal("proxy missing from internal observation")
			}
			for _, empty := range [][]ForwardSpec{nil, {}} {
				if (checkPowerInventory(inst, action, empty) == nil) != (action == "stop") {
					t.Fatal(action, expanded, "unexpected unclaimed proxy decision")
				}
			}
		}
	}
}
