package control

import (
	"crypto/sha256"
	"encoding/hex"

	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

type volumeFileMutation struct {
	Path          string  `json:"path"`
	ContentText   *string `json:"content_text,omitempty"`
	ContentBase64 string  `json:"content_base64,omitempty"`
	Permissions   *uint32 `json:"permissions,omitempty"`
}

// The persisted intent records only byte count and digest, never payload.
func prepareVolumeFileMutation(in volumeApplyInput, intent *state.VolumeIntent) ([]byte, error) {
	if in.Action != "file_create" && in.Action != "file_mkdir" && in.Action != "file_export" && in.Action != "file_import" &&
		in.Action != "file_tree_import" && in.Action != "file_tree_export" && in.Action != "file_tree_copy" {
		if in.File != nil {
			return nil, state.ErrInvalid
		}
		return nil, nil
	}
	if in.File == nil || !validWorkflowPath(in.File.Path) {
		return nil, state.ErrInvalid
	}
	intent.FilePath = in.File.Path
	if in.Action == "file_tree_import" || in.Action == "file_tree_export" || in.Action == "file_tree_copy" {
		if in.File.ContentText != nil || in.File.ContentBase64 != "" || in.File.Permissions != nil || !validWorkflowPath(in.Path) {
			return nil, state.ErrInvalid
		}
		return nil, nil
	}
	if in.Action != "file_create" {
		if in.File.ContentText != nil || in.File.ContentBase64 != "" || in.File.Permissions != nil {
			return nil, state.ErrInvalid
		}
		return nil, nil
	}
	if in.File.Permissions != nil {
		if *in.File.Permissions > 0777 {
			return nil, state.ErrInvalid
		}
		intent.FilePermissions = int(*in.File.Permissions) + 1
	}
	data, err := decodeFileContent(in.File.ContentBase64, in.File.ContentText, native.MaxGuestFileBytes)
	if err != nil {
		return nil, err
	}
	sum := sha256.Sum256(data)
	intent.FileBytes, intent.FileSHA256 = int64(len(data)), hex.EncodeToString(sum[:])
	return data, nil
}
