package control

import "github.com/google/jsonschema-go/jsonschema"

func endpointClosed(props map[string]*jsonschema.Schema, required ...string) *jsonschema.Schema {
	return &jsonschema.Schema{Type: "object", Properties: props, Required: required, AdditionalProperties: &jsonschema.Schema{Not: &jsonschema.Schema{}}}
}

func endpointBranch(kind string, listen bool) *jsonschema.Schema {
	props := map[string]*jsonschema.Schema{"type": {Type: "string", Enum: []any{kind}}}
	required := []string{"type"}
	if kind == "unix" {
		if !listen {
			min, max := 2, 107
			props["path"] = &jsonschema.Schema{Type: "string", MinLength: &min, MaxLength: &max, Description: "Canonical absolute guest socket path or @abstract name (Linux byte limit also checked)."}
			required = append(required, "path")
		}
	} else {
		min, max := float64(1), float64(65535)
		props["port"] = &jsonschema.Schema{Type: "integer", Minimum: &min, Maximum: &max}
		address := &jsonschema.Schema{Type: "string", Description: "Omit for 127.0.0.1; canonical IP only."}
		if !listen {
			address.Enum = []any{"127.0.0.1"}
		} else {
			one := 1
			address.MinLength = &one
		}
		props["address"] = address
		required = append(required, "port")
	}
	return endpointClosed(props, required...)
}

func configureEndpointForwardSchema(name string, s *jsonschema.Schema) {
	if name != "endpoint_forward_create" {
		return
	}
	kinds := []string{"tcp", "udp", "unix"}
	branches := []*jsonschema.Schema{}
	for _, l := range kinds {
		for _, c := range kinds {
			if l == "udp" && c != "udp" {
				continue
			}
			branches = append(branches, endpointClosed(map[string]*jsonschema.Schema{"listen": endpointBranch(l, true), "connect": endpointBranch(c, false)}, "listen", "connect"))
		}
	}
	s.Properties["endpoints"] = &jsonschema.Schema{Type: "object", OneOf: branches, Description: "Independent Host listen and Box connect. Host Unix path is allocated by BW."}
}
