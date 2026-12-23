package control

import (
	"encoding/base64"
	"fmt"
	"github.com/google/jsonschema-go/jsonschema"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/resourcepolicy"
	"github.com/vanishs/boxweave/internal/state"
	"unicode/utf8"
)

// catalogByteUnit keeps advertised byte limits exact even if a future limit
// is no longer a whole binary unit.
func catalogByteUnit(n int64, unit int64, name string) string {
	if n%unit == 0 {
		return fmt.Sprintf("%d %s", n/unit, name)
	}
	return fmt.Sprintf("%d bytes", n)
}

func execSpec(in execBoxInput) native.ExecSpec {
	return native.ExecSpec{Argv: in.Argv, Cwd: in.Cwd, UID: in.GuestUID, GID: in.GuestGID, Environment: in.Environment, TimeoutMS: in.TimeoutMS}
}

func configureUXSchema(name string, s *jsonschema.Schema) {
	bounds := func(key string, lo, hi float64) { positiveFileField(s, key, lo, hi) }
	length := func(key string, lo, hi int) {
		p := s.Properties[key]
		p.MinLength = &lo
		p.MaxLength = &hi
	}
	switch name {
	case "box_create", "box_clone", "box_import", "box_update":
		for _, v := range []struct {
			field       string
			lo, hi, def int64
			unit        string
		}{
			{"cpu", resourcepolicy.MinCPU, resourcepolicy.MaxCPU, resourcepolicy.DefaultCPU, "CPU count"},
			{"memory_mib", resourcepolicy.MinMemoryMiB, resourcepolicy.MaxMemoryMiB, resourcepolicy.DefaultMemoryMiB, "MiB"},
			{"disk_gib", resourcepolicy.MinRootGiB, resourcepolicy.MaxRootGiB, resourcepolicy.DefaultRootGiB, "GiB"},
		} {
			if prop := s.Properties[v.field]; prop != nil {
				prop.Description = fmt.Sprintf("%s: %d..%d.", v.unit, v.lo, v.hi)
				if name == "box_update" {
					prop.Description += " Omit to leave unchanged."
					if v.field == "disk_gib" {
						prop.Description += " Grow only."
					}
				} else {
					prop.Description += fmt.Sprintf(" Omitted or 0 uses %d.", v.def)
				}
			}
		}
		switch name {
		case "box_create":
			s.Properties["image"].Description = "Local or supported official catalog image; omit all source fields for the default image."
			s.Properties["image_id"].Description = "Owned Image ID; alternative to image or artifact_id."
			s.Properties["artifact_id"].Description = "Sealed portable archive ID; alternative to image or image_id."
			s.Properties["internet"].Description = "Allows WAN and ordinary LAN access via the reviewed exit. Defaults to true for image creation, false for archive import."
		case "box_clone", "box_import":
			s.Properties["internet"].Description = "WAN and ordinary LAN access defaults to false; not inherited from the source."
		case "box_update":
			s.Properties["internet"].Description = "Omit to preserve. Explicit false disables WAN and ordinary LAN access. A confirmed directional Peer grant does not block this update."
			if p := s.Properties["name"]; p != nil {
				p.Description = "Rename a stopped Box. UUID stays the same. Cannot combine with other update fields."
			}
		}
	case "box_exec":
		one, n, max := 1, native.MaxExecArgs, native.MaxExecArgBytes
		a := s.Properties["argv"]
		a.MinItems = &one
		a.MaxItems = &n
		a.Items.MinLength = &one
		a.Items.MaxLength = &max
		a.Description = fmt.Sprintf("1..%d nonempty arguments; each <=%d UTF-8 bytes, combined <=%d bytes. Byte limits also checked before admission.", native.MaxExecArgs, native.MaxExecArgBytes, native.MaxExecArgvBytes)
		length("cwd", 0, native.MaxExecCwdBytes)
		s.Properties["guest_uid"].Description = "Guest UID; default 0."
		s.Properties["guest_gid"].Description = "Guest GID; default 0."
		maxEnv := native.MaxExecEnvEntries
		e := s.Properties["env"]
		e.MaxProperties = &maxEnv
		maxVal := native.MaxExecEnvValueBytes
		if e.AdditionalProperties != nil {
			e.AdditionalProperties.MaxLength = &maxVal
		}
		zero, minimum, maximum := float64(0), float64(native.MinExecTimeoutMS), float64(native.MaxExecTimeoutMS)
		s.Properties["timeout_ms"].OneOf = []*jsonschema.Schema{{Type: "integer", Minimum: &zero, Maximum: &zero}, {Type: "integer", Minimum: &minimum, Maximum: &maximum}}
		s.Properties["timeout_ms"].Description = fmt.Sprintf("0 uses default; otherwise %d..%d ms.", native.MinExecTimeoutMS, native.MaxExecTimeoutMS)
		if p := s.Properties["mode"]; p != nil {
			p.Enum = []any{"recorded", "attached"}
			p.Description = "Omit or recorded keeps native recorded output. attached holds WaitForWS sockets for live output and cancel; it does not survive controller restart."
		}
	case "box_start":
		if p := s.Properties["mode"]; p != nil {
			p.Description = "Omit or start starts a stopped Box. restart restarts a running Box. resume unfreezes a paused Box."
		}
	case "box_stop":
		if p := s.Properties["timeout_seconds"]; p != nil {
			p.Description = "Graceful stop only: 1..600 seconds; omitted defaults to 30. Forbidden with force=true or mode=pause. A paused Box ignores this timeout and stops immediately."
		}
		if p := s.Properties["force"]; p != nil {
			p.Description = "true forces an immediate native stop. Omit or false keeps graceful shutdown of a running Box. A paused Box is always stopped immediately. Cannot combine with timeout_seconds or mode=pause."
		}
		if p := s.Properties["mode"]; p != nil {
			p.Description = "Omit or stop stops a running or paused Box. pause freezes a running Box. Stopping a paused Box is immediate."
		}
	case "operation_recover":
		s.Properties["operation_id"].Description = "Original Operation ID, not the recovery attempt ID. Pass an empty string only for project_repair_plan/apply."
		s.Properties["stream"].Description = "Original Exec stream: required for gc_release_plan/apply, optional for inspect/reconcile, otherwise omit."
		s.Properties["review_sha256"].Description = "Exact reviewed plan digest for *_apply only; omit otherwise."
		s.Properties["mode"].Description = "inspect and *_plan are read-only: omit idempotency_key, work_ref and agent_ref. unlock, reconcile and *_apply require their own key."
	case "operation_get":
		bounds("wait_ms", 0, 20000)
		s.Properties["wait_ms"].Description = "Shared polling budget in milliseconds. Omit or use 0 for an immediate read. Timeout does not cancel the Operation."
		one, max := 1, operationGetMaxBatch
		s.Properties["operation_ids"].MinItems = &one
		s.Properties["operation_ids"].MaxItems = &max
		s.Properties["operation_ids"].Type = "array"
		s.Properties["operation_ids"].Types = nil
		sectionsMax := 5
		s.Properties["sections"].MaxItems = &sectionsMax
		s.Properties["sections"].Items.Enum = []any{"receipt", "diagnostic", "recovery", "readiness", "transfer"}
		s.OneOf = []*jsonschema.Schema{{Required: []string{"operation_id"}}, {Required: []string{"operation_ids"}}}
	case "operation_output_get":
		bounds("offset", 0, float64(native.MaxRecordedOutputBytes))
		bounds("limit", 0, 65536)
		bounds("stdout_offset", 0, float64(native.MaxRecordedOutputBytes))
		bounds("stderr_offset", 0, float64(native.MaxRecordedOutputBytes))
		s.Properties["stream"].Enum = []any{"stdout", "stderr", "both"}
	case "box_log_read":
		bounds("offset", 0, float64(native.MaxLogOffset))
		bounds("limit", 0, float64(native.MaxLogRead))
		s.Properties["limit"].Description = "0 uses default; list max 128 names, instance/console max 65536 bytes."
	case "box_file_transfer":
		s.Properties["mode"].Description = "copy, copy_tree, from_artifact, begin, chunk, commit or abort."
		s.Properties["transfer_id"].Description = "Original begin Operation ID for chunk, commit or abort."
		s.Properties["chunk_bytes"].Description = fmt.Sprintf("Begin: negotiate up to %d bytes; omitted uses %d.", state.TransferChunkBytes, state.TransferDefaultChunkBytes)
		s.Properties["max_range_attempts"].Description = fmt.Sprintf("Begin: range-attempt budget; omitted uses %d.", state.TransferMaxAttempts)
	case "artifact_read":
		bounds("offset", 0, float64(state.ArtifactMaxBytes))
		bounds("length", 0, float64(artifactReadMaxBytes))
	case "image_list":
		s.Properties["image_id"].Description = "For detail only; choose image_id or alias, not both."
		s.Properties["alias"].Description = "Controller-local alias; detail only."
	case "image_apply":
		s.Properties["catalog_alias"].Description = "promote: exact local catalog alias."
		s.Properties["source_fingerprint"].Description = "promote: complete fingerprint from image_list catalog."
		s.Properties["source_box_id"].Description = "publish: required stopped source Box UUID."
		s.Properties["snapshot_id"].Description = "publish: optional owned snapshot of source Box."
		s.Properties["artifact_id"].Description = "import: required sealed archive ID."
		s.Properties["image_id"].Description = "export, delete or alias: required owned image ID."
		s.Properties["alias"].Description = "alias: required; empty string clears."
	case "volume_apply":
		s.Properties["volume_id"].Description = "Required for every action except create/import; exact owned parent Volume ID."
		s.Properties["name"].Description = "create/copy/import/snapshot_copy: name of new volume."
		s.Properties["size_gib"].Description = fmt.Sprintf("create: %d..%d GiB, omitted or 0 defaults to %d; resize: required larger size in the same range, grow only; import: explicit size in the same range.", resourcepolicy.MinVolumeGiB, resourcepolicy.MaxVolumeGiB, resourcepolicy.DefaultVolumeGiB)
		s.Properties["box_id"].Description = "attach/detach or file_tree_import/export: exact owned Box UUID."
		s.Properties["path"].Description = "attach: absolute guest mount path. file_tree_import: source Box directory. file_tree_export: destination Box directory. file_tree_copy: source Volume directory."
		if p := s.Properties["source_volume_id"]; p != nil {
			p.Description = "file_tree_copy: exact detached source Volume ID."
		}
	case "box_snapshot_apply", "box_backup_apply":
		s.Properties["name"].Description = "Optional create-only display label."
		s.Properties["expires_at"].Description = "Optional create-only RFC3339 expiry."
		if name == "box_snapshot_apply" {
			s.Properties["snapshot_id"].Description = "Required for restore/delete/update; omit for create."
			s.Properties["expires_at"].Description = "Create: optional RFC3339 expiry. Update: required future RFC3339 expiry at whole-second precision."
		} else {
			s.Properties["backup_id"].Description = "Required for export/delete; omit for create."
		}
	case "artifact_apply":
		bounds("offset", 0, float64(state.ArtifactMaxBytes))
		bounds("size", 0, float64(state.ArtifactMaxBytes))
		bounds("chunk_bytes", 1, float64(state.ArtifactChunkBytes))
		bounds("max_range_attempts", 1, state.ArtifactMaxRanges)
		s.Properties["size"].Description = fmt.Sprintf("Begin: 1..%s (bytes); chunk: 1..%d bytes; export_local: reviewed size 0..128 MiB; other actions omit.", catalogByteUnit(state.ArtifactMaxBytes, 1<<30, "GiB"), state.ArtifactChunkBytes)
		s.Properties["sha256"].Description = "Lowercase 64-hex SHA-256; begin, chunk and export_local require it."
		s.Properties["artifact_id"].Description = "Required for chunk/commit/abort/delete/export_local; omit for begin and from_file."
		s.Properties["kind"].Description = "Begin only: instance_backup, image, volume_backup or file (file up to 128 MiB); from_file produces an opaque file artifact."
		s.Properties["content_base64"].Description = "Chunk only: canonical base64 of declared bytes."
		s.Required = nil
		for _, v := range []struct{ action, required, optional string }{
			{"begin", "kind size sha256 idempotency_key", "chunk_bytes max_range_attempts work_ref agent_ref"},
			{"chunk", "artifact_id offset size sha256 content_base64 idempotency_key", "work_ref agent_ref"},
			{"commit", "artifact_id idempotency_key", "work_ref agent_ref"},
			{"abort", "artifact_id idempotency_key", "work_ref agent_ref"},
			{"delete", "artifact_id idempotency_key", "work_ref agent_ref"},
			{"from_file", "source_box_id source_path idempotency_key", "work_ref agent_ref"},
			{"export_local", "artifact_id size sha256 idempotency_key", "delivery_subdir delivery_filename work_ref agent_ref"},
		} {
			b := fileModeSchema(s, "", v.required, v.optional)
			b.Properties["action"] = &jsonschema.Schema{Type: "string", Enum: []any{v.action}}
			if v.action == "export_local" {
				positiveFileField(b, "size", 0, float64(state.TransferMaxBytes))
			}
			b.Required = append(b.Required, "action")
			s.OneOf = append(s.OneOf, b)
		}
		s.Properties["offset"].Description = "Chunk only: exact next verified byte offset."
	case "box_get":
		s.Properties["view"].Description = "Omit for basic state; metrics, snapshots, backups. Do not combine a view with detail=true."
		s.Properties["cursor"].Description = "Only for snapshots/backups pagination."
		s.Properties["limit"].Description = "Only for snapshots/backups pagination."
	}
	if name == "operation_output_get" || name == "box_log_read" {
		s.Properties["format"].Enum = []any{"base64", "text"}
		s.Properties["format"].Description = "Omit for original base64. text returns exact UTF-8 when the byte page is valid; otherwise base64 with an explicit fallback reason."
	}
}

// Keep byte offsets and original data lossless, including UTF-8 sequences
// split at a page boundary. Never substitute replacement characters.
func outputEncoding(data []byte, requested string) (encoded string, plain *string, format, reason string) {
	if requested == "text" {
		if utf8.Valid(data) {
			value := string(data)
			return "", &value, "text", ""
		}
		reason = "PAGE_NOT_VALID_UTF8"
	}
	if requested != "" {
		format = "base64"
	}
	return base64.StdEncoding.EncodeToString(data), nil, format, reason
}

// These are historical identifiers from a successful creation receipt, not
// current availability assertions. Never derive IDs from a pending or UNKNOWN.
func withResourceIDs(r state.Receipt) state.Receipt {
	for i := range r.Resources {
		ref := &r.Resources[i]
		if ref.Type == "file" {
			if uri, ok := (fileResourceRef{ref.BoxID, ref.Incarnation, ref.Path}).uri(); ok {
				ref.ID = uri
			}
		}
	}
	if r.State != "SUCCEEDED" || !validPrincipalID(r.ID) {
		return r
	}
	switch r.Action {
	case "box_create":
		if r.BoxUUID != "" {
			r.BoxID = r.BoxUUID
		}
	case "image_publish", "image_import", "image_promote":
		r.ImageID = r.ID
	case "volume_create", "volume_copy", "volume_import", "volume_snapshot_copy":
		r.VolumeID = r.ID
	case "snapshot_create", "volume_snapshot_create":
		r.SnapshotID = r.ID
	case "backup_create", "volume_backup_create":
		r.BackupID = r.ID
	case "backup_export", "artifact_begin", "artifact_from_file", "image_export", "volume_export", "volume_file_export":
		r.ArtifactID = r.ID
	}
	return r
}
