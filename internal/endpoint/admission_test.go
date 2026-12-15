package endpoint

import "testing"

func TestResolveEndpointRequestAndKey(t *testing.T) {
	p := Pair{Listen: Endpoint{Type: Unix}, Connect: Endpoint{Type: Unix, Path: "@app"}}
	got, e := ResolveRequest(id, p)
	if e != nil {
		t.Fatal(e)
	}
	want, _ := ManagedUnixListener(id)
	if got.Listen != want || got.Connect != p.Connect {
		t.Fatal(got)
	}
	if key, e := got.ListenerKey(id); e != nil || key != "listener:unix:"+id {
		t.Fatal(key, e)
	}
	for _, l := range []Endpoint{{Type: Unix, Path: "/tmp/foreign.sock"}, want, {Type: Unix, Port: 1}, {Type: Unix, Address: "localhost"}} {
		p.Listen = l
		if _, e := ResolveRequest(id, p); e == nil {
			t.Fatal("caller-defined Unix listener accepted", l)
		}
	}
	tcp := NetworkPair("tcp", "::1", 1234, 80)
	if key, e := tcp.ListenerKey(id); e != nil || key != "listener:tcp:::1:1234" {
		t.Fatal(key, e)
	}
	if _, e := ResolveRequest("../outside", tcp); e == nil {
		t.Fatal("bad ID accepted")
	}
}
