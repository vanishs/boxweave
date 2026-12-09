package native

import (
	"strconv"
	"strings"
)

// ProjectTuningValue describes observed configuration, not a benchmark or
// authorization to mutate a Project. An absent server value is not evidence
// of the effective daemon default.
type ProjectTuningValue struct {
	Configured string `json:"configured"`
	Effective  string `json:"effective,omitempty"`
	Source     string `json:"source"`
}

// ObserveProjectTuning is a closed, read-only projection shared by confined
// status and root-local prerequisites. Only the latter supplies server
// configuration; no additional privileged lookup is performed.
func ObserveProjectTuning(project, server map[string]string) map[string]ProjectTuningValue {
	out := make(map[string]ProjectTuningValue, 4)
	for _, key := range []string{
		"backups.compression_algorithm", "images.compression_algorithm",
		"images.remote_cache_expiry", "images.auto_update_cached",
	} {
		value := ProjectTuningValue{Configured: "inherit", Source: "unobserved"}
		if raw := project[key]; raw != "" {
			value.Configured = projectTuningValue(key, raw)
			value.Source = "project"
			if value.Configured != "other" {
				value.Effective = value.Configured
			}
		} else if raw := server[key]; raw != "" {
			value.Source = "server"
			if observed := projectTuningValue(key, raw); observed != "other" {
				value.Effective = observed
			}
		}
		out[key] = value
	}
	return out
}

func projectTuningValue(key, raw string) string {
	switch key {
	case "backups.compression_algorithm", "images.compression_algorithm":
		switch raw {
		case "bzip2", "gzip", "lz4", "lzma", "xz", "zstd", "none":
			return raw
		}
	case "images.remote_cache_expiry":
		if days, err := strconv.ParseInt(raw, 10, 64); err == nil {
			return strconv.FormatInt(days, 10)
		}
	case "images.auto_update_cached":
		switch strings.ToLower(raw) {
		case "true", "1", "yes", "on":
			return "true"
		case "false", "0", "no", "off":
			return "false"
		}
	}
	return "other"
}
