package install

import (
	"net/url"
	"sort"
	"strings"

	"github.com/lxc/incus/v7/shared/api"
)

// ForwardNativeOperationSummary is a local, advisory observation of the
// inventory that blocks replacement. Incus can return global operations even
// for a Project query. Never expose their IDs or raw native operation fields.
type ForwardNativeOperationSummary struct {
	Active    int                            `json:"active_count"`
	Scoped    int                            `json:"scope_verified_count"`
	Withheld  int                            `json:"scope_or_identity_unverified_count"`
	Truncated bool                           `json:"sample_truncated"`
	Sample    []ForwardNativeOperationSample `json:"sample"`
}

type ForwardNativeOperationSample struct {
	ID         string `json:"native_operation_id"`
	Class      string `json:"class"`
	StatusCode int    `json:"status_code"`
	MayCancel  bool   `json:"may_cancel"`
}

// The v7.7 Operation representation lacks a Project field. Accept an ID
// only with nonempty resources explicitly bound to the exact Project. Do not
// copy resource names, descriptions, errors, location or metadata.
func forwardOperationScopeVerified(op api.Operation, project string) bool {
	if !forwardBootIDPattern.MatchString(op.ID) || project == "" || (op.Class != api.OperationClassTask && op.Class != api.OperationClassWebsocket) {
		return false
	}
	count := 0
	for _, resources := range op.Resources {
		for _, resource := range resources {
			count++
			if count > 64 || len(resource) > 4096 {
				return false
			}
			u, err := url.Parse(resource)
			if err != nil || u.Scheme != "" || u.Host != "" || u.User != nil || u.Opaque != "" || u.Fragment != "" || !strings.HasPrefix(u.Path, "/1.0/") {
				return false
			}
			q, err := url.ParseQuery(u.RawQuery)
			if err != nil || len(q["project"]) != 1 || q.Get("project") != project {
				return false
			}
		}
	}
	return count != 0
}

func forwardNativeOperationSummary(ops []api.Operation, project string) *ForwardNativeOperationSummary {
	if len(ops) > 8192 {
		return nil
	}
	out := ForwardNativeOperationSummary{Sample: []ForwardNativeOperationSample{}}
	for _, op := range ops {
		if op.StatusCode.IsFinal() {
			continue
		}
		out.Active++
		if !forwardOperationScopeVerified(op, project) {
			out.Withheld++
			continue
		}
		out.Scoped++
		status := int(op.StatusCode)
		if status < 100 || status > 199 {
			status = 0
		}
		out.Sample = append(out.Sample, ForwardNativeOperationSample{ID: op.ID, Class: op.Class, StatusCode: status, MayCancel: op.MayCancel})
	}
	if out.Active == 0 {
		return nil
	}
	sort.Slice(out.Sample, func(i, j int) bool { return out.Sample[i].ID < out.Sample[j].ID })
	if len(out.Sample) > 16 {
		out.Truncated = true
		out.Sample = out.Sample[:16]
	}
	return &out
}
