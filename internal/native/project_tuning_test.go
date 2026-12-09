package native

import (
	"reflect"
	"testing"
)

func TestObserveProjectTuningPrecedence(t *testing.T) {
	project := map[string]string{"backups.compression_algorithm": "gzip", "images.auto_update_cached": "OFF", "user.secret": "private"}
	server := map[string]string{"backups.compression_algorithm": "zstd", "images.compression_algorithm": "xz", "images.remote_cache_expiry": "30", "images.auto_update_cached": "true"}
	want := map[string]ProjectTuningValue{
		"backups.compression_algorithm": {Configured: "gzip", Effective: "gzip", Source: "project"},
		"images.compression_algorithm":  {Configured: "inherit", Effective: "xz", Source: "server"},
		"images.remote_cache_expiry":    {Configured: "inherit", Effective: "30", Source: "server"},
		"images.auto_update_cached":     {Configured: "false", Effective: "false", Source: "project"},
	}
	if got := ObserveProjectTuning(project, server); !reflect.DeepEqual(got, want) {
		t.Fatalf("got %+v, want %+v", got, want)
	}
	if len(project) != 3 || len(server) != 4 || project["images.auto_update_cached"] != "OFF" {
		t.Fatal("observation mutated configuration")
	}
}

func TestObserveProjectTuningUnknownAndBounded(t *testing.T) {
	got := ObserveProjectTuning(map[string]string{
		"images.compression_algorithm": "private raw value",
		"images.remote_cache_expiry":   "9223372036854775808",
	}, map[string]string{"images.compression_algorithm": "gzip", "images.auto_update_cached": "invalid"})
	want := map[string]ProjectTuningValue{
		"backups.compression_algorithm": {Configured: "inherit", Source: "unobserved"},
		"images.compression_algorithm":  {Configured: "other", Source: "project"},
		"images.remote_cache_expiry":    {Configured: "other", Source: "project"},
		"images.auto_update_cached":     {Configured: "inherit", Source: "server"},
	}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("got %+v, want %+v", got, want)
	}
	for key, value := range ObserveProjectTuning(nil, nil) {
		if value.Configured != "inherit" || value.Effective != "" || value.Source != "unobserved" {
			t.Fatalf("%s: guessed daemon default: %+v", key, value)
		}
	}
}
