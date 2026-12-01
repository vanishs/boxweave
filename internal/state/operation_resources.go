package state

import (
	"encoding/json"
	"strconv"
	"strings"
)

type OperationResource struct {
	Type        string `json:"type"`
	ID          string `json:"id"`
	Role        string `json:"role"`
	BoxID       string `json:"box_id,omitempty"`
	Incarnation string `json:"incarnation,omitempty"`
	Path        string `json:"path,omitempty"`
}
type relationSpec struct {
	kind, role, action, path string
	created                  bool
}

var operationRelations = []relationSpec{
	{"box", "source", "box_create", "clone_source_id", false},
	{"box", "source", "image_publish", "source_box_id", false},
	{"box", "source", "box_peer_set", "source_uuid", false},
	{"box", "target", "box_peer_set", "target_uuid", false},
	{"box", "source", "box_file_transfer", "request.source.box_id", false},
	{"box", "target", "box_file_transfer", "request.destination.box_id", false},
	{"image", "source", "box_create", "image_id", false},
	{"image", "source", "box_rebuild", "image_id", false},
	{"image", "affected", "image_alias", "image_id", false},
	{"image", "affected", "image_delete", "image_id", false},
	{"image", "created", "image_publish", "", true},
	{"image", "created", "image_import", "", true},
	{"image", "created", "image_promote", "", true},
	{"snapshot", "source", "box_create", "clone_snapshot_id", false},
	{"snapshot", "source", "image_publish", "snapshot_id", false},
	{"snapshot", "affected", "snapshot_delete", "child_id", false},
	{"snapshot", "source", "snapshot_restore", "child_id", false},
	{"snapshot", "created", "snapshot_create", "", true},
	{"backup", "affected", "backup_delete", "child_id", false},
	{"backup", "source", "backup_export", "child_id", false},
	{"backup", "created", "backup_create", "", true},
	{"volume", "created", "volume_create", "", true},
	{"volume", "created", "volume_copy", "", true},
	{"volume", "source", "volume_copy", "volume_id", false},
	{"volume", "affected", "volume_resize", "volume_id", false},
	{"volume", "affected", "volume_attach", "volume_id", false},
	{"volume", "affected", "volume_detach", "volume_id", false},
	{"volume", "affected", "volume_delete", "volume_id", false},
	{"volume", "source", "volume_snapshot_create", "volume_id", false},
	{"volume", "affected", "volume_snapshot_delete", "volume_id", false},
	{"volume", "affected", "volume_snapshot_restore", "volume_id", false},
	{"volume_snapshot", "created", "volume_snapshot_create", "", true},
	{"volume_snapshot", "affected", "volume_snapshot_delete", "snapshot_id", false},
	{"volume_snapshot", "source", "volume_snapshot_restore", "snapshot_id", false},
	{"artifact", "source", "box_create", "import_artifact_id", false},
	{"artifact", "source", "image_import", "import_artifact_id", false},
	{"artifact", "created", "backup_export", "", true},
	{"artifact", "created", "image_export", "", true},
	{"image", "source", "image_export", "image_id", false},
	{"artifact", "created", "artifact_begin", "", true},
	{"artifact", "created", "artifact_from_file", "", true},
	{"box", "source", "artifact_from_file", "source_box_id", false},
	{"artifact", "affected", "artifact_chunk", "artifact_id", false},
	{"artifact", "affected", "artifact_commit", "artifact_id", false},
	{"artifact", "affected", "artifact_abort", "artifact_id", false},
	{"artifact", "affected", "artifact_delete", "artifact_id", false},
	{"transfer", "affected", "box_file_transfer", "request.transfer_id", false},
	{"artifact", "source", "box_file_transfer", "request.artifact_id", false},
	{"forward", "affected", "port_forward_delete", "forward_id", false},
	{"forward", "created", "port_forward_create", "", true},
}

func validOperationResource(kind, id string) bool {
	switch kind {
	case "box":
		return validActivityBoxID(id)
	case "image", "snapshot", "backup", "volume", "volume_snapshot", "artifact", "transfer", "forward":
		return validHexID(id)
	}
	return false
}
func operationResourcePredicate(kind, id, layer string) (string, []any) {
	var parts []string
	var args []any
	if kind == "box" {
		parts = append(parts, "SELECT id FROM operations WHERE layer=? AND box_uuid=?")
		args = append(args, layer, id)
	}
	for _, rel := range operationRelations {
		if rel.kind != kind {
			continue
		}
		if rel.created {
			parts = append(parts, "SELECT id FROM operations WHERE layer=? AND action=? AND state='SUCCEEDED' AND id=?")
		} else {
			parts = append(parts, "SELECT id FROM operations WHERE layer=? AND action=? AND json_extract(CASE WHEN json_valid(safe_intent) THEN safe_intent ELSE '{}' END, '$."+rel.path+"')=?")
		}
		args = append(args, layer, rel.action, id)
	}
	if kind == "transfer" {
		parts = append(parts, "SELECT id FROM operations WHERE layer=? AND action='box_file_transfer' AND state='SUCCEEDED' AND id=? AND json_extract(CASE WHEN json_valid(safe_intent) THEN safe_intent ELSE '{}' END,'$.request.mode')='begin'")
		args = append(args, layer, id)
	}
	return "id IN (" + strings.Join(parts, " UNION ") + ")", args
}
func decorateOperationResources(r *Receipt, raw []byte) {
	if r.CreatedAt != 0 {
		r.CreatedAtNS = strconv.FormatInt(r.CreatedAt, 10)
	}
	if r.UpdatedAt != 0 {
		r.UpdatedAtNS = strconv.FormatInt(r.UpdatedAt, 10)
	}
	add := func(kind, id, role string) {
		if !validOperationResource(kind, id) {
			return
		}
		for _, ref := range r.Resources {
			if ref.Type == kind && ref.ID == id && ref.Role == role {
				return
			}
		}
		r.Resources = append(r.Resources, OperationResource{Type: kind, ID: id, Role: role})
	}
	if r.BoxUUID != "" {
		role := "affected"
		if r.Action == "box_create" && r.State == "SUCCEEDED" {
			role = "created"
		}
		add("box", r.BoxUUID, role)
	}
	var intent map[string]any
	if json.Unmarshal(raw, &intent) != nil {
		return
	}
	value := func(path string) string {
		var v any = intent
		for _, part := range strings.Split(path, ".") {
			m, ok := v.(map[string]any)
			if !ok {
				return ""
			}
			v = m[part]
		}
		str, _ := v.(string)
		return str
	}
	for _, rel := range operationRelations {
		if r.Action != rel.action {
			continue
		}
		if rel.created {
			if r.State == "SUCCEEDED" {
				add(rel.kind, r.ID, rel.role)
			}
		} else {
			add(rel.kind, value(rel.path), rel.role)
		}
	}
	if r.Action == "box_file_transfer" {
		for _, side := range []struct{ path, role, box string }{{"request.source.path", "source", "source_box"}, {"request.destination.path", "target", "destination_box"}} {
			path := value(side.path)
			uuid := value(side.box + ".box_id")
			incarnation := value(side.box + ".incarnation")
			if uuid == value(strings.TrimSuffix(side.path, ".path")+".box_id") && validActivityBoxID(uuid) && validActivityBoxID(incarnation) && len(path) > 1 && len(path) <= 512 && strings.HasPrefix(path, "/") {
				r.Resources = append(r.Resources, OperationResource{Type: "file", ID: uuid + ":" + path, Role: side.role, BoxID: uuid, Incarnation: incarnation, Path: path})
			}
		}
	}
	if r.Action == "box_file_transfer" && r.State == "SUCCEEDED" && value("request.mode") == "begin" {
		add("transfer", r.ID, "created")
	}
}
