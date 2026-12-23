package control

import (
	"context"
	"regexp"
	"strings"
	"unicode/utf8"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

type volumeFileQuery struct {
	Mode       string   `json:"mode"`
	Path       string   `json:"path"`
	Cursor     string   `json:"cursor,omitempty"`
	Limit      int      `json:"limit,omitempty"`
	Depth      int      `json:"depth,omitempty"`
	Offset     int64    `json:"offset,omitempty"`
	Length     int      `json:"length,omitempty"`
	ByteBudget int64    `json:"byte_budget,omitempty"`
	Format     string   `json:"format,omitempty"`
	SearchMode string   `json:"search_mode,omitempty"`
	Query      string   `json:"query,omitempty"`
	Include    []string `json:"include,omitempty"`
	Exclude    []string `json:"exclude,omitempty"`
	Type       string   `json:"type,omitempty"`
	MinSize    *int64   `json:"min_size,omitempty"`
	MaxSize    *int64   `json:"max_size,omitempty"`
}

func (in volumeFileQuery) valid() bool {
	if in.Path != "/" && !validWorkflowPath(in.Path) || in.Limit < 0 || in.Limit > 50 || in.Depth < 0 || in.Depth > 16 ||
		in.Offset < 0 || in.Offset > native.MaxGuestFileOffset || in.Length < 0 || in.Length > native.MaxGuestFileBytes ||
		in.ByteBudget < 0 || in.ByteBudget > native.MaxGuestScanBytes || len(in.Cursor) > 255 ||
		strings.ContainsAny(in.Cursor, "/\\\x00\r\n") || in.Cursor == "." || in.Cursor == ".." {
		return false
	}
	if in.Mode != "search" && (in.SearchMode != "" || in.Query != "" || len(in.Include) != 0 || len(in.Exclude) != 0 || in.Type != "" || in.MinSize != nil || in.MaxSize != nil) ||
		in.Mode != "read" && (in.Offset != 0 || in.Length != 0 || in.Format != "") ||
		in.Mode != "digest" && in.ByteBudget != 0 || in.Mode != "list" && in.Cursor != "" ||
		in.Mode != "tree" && in.Mode != "search" && in.Depth != 0 ||
		in.Mode != "list" && in.Mode != "tree" && in.Mode != "search" && in.Limit != 0 {
		return false
	}
	switch in.Mode {
	case "list", "stat", "tree":
		return true
	case "read":
		return in.Path != "/" && (in.Format == "" || in.Format == "text" || in.Format == "base64")
	case "digest":
		return in.Path != "/"
	case "search":
		return in.Query != "" && len(in.Query) <= 512 && utf8.ValidString(in.Query) && in.searchInput().validFilters() &&
			(in.SearchMode == "filename" || in.SearchMode == "text" || in.SearchMode == "regex")
	}
	return false
}

func (in volumeFileQuery) searchInput() fileSearchInput {
	return fileSearchInput{Mode: in.SearchMode, Path: in.Path, Query: in.Query, Depth: in.Depth, Limit: in.Limit, Include: in.Include, Exclude: in.Exclude, Type: in.Type, MinSize: in.MinSize, MaxSize: in.MaxSize}
}

func (s *Service) observeVolumeFiles(ctx context.Context, p RequestPrincipal, id string, in volumeFileQuery) (workflowMap, error) {
	if !in.valid() {
		return nil, state.ErrInvalid
	}
	var match func(string) bool
	if in.Mode == "search" {
		match = func(v string) bool { return strings.Contains(v, in.Query) }
		if in.SearchMode == "regex" {
			re, err := regexp.Compile(in.Query)
			if err != nil {
				return nil, state.ErrInvalid
			}
			match = re.MatchString
		}
	}
	if err := s.Store.RequireActiveTokenID(ctx, p.TokenID); err != nil {
		return nil, err
	}
	v, release, err := s.Store.BeginVolumeFileRead(ctx, p.Layer, id)
	if err != nil {
		return nil, err
	}
	defer release()
	engine := s.Native.VolumeFiles(volumeIdentity(v))
	if _, err = s.Native.ObserveVolume(ctx, volumeIdentity(v), nil, false); err != nil {
		return nil, err
	}
	out := workflowMap{"volume_id": id, "mode": in.Mode, "path": in.Path, "consistent_snapshot": false}
	switch in.Mode {
	case "stat":
		m, err := engine.Stat(ctx, in.Path)
		if err != nil {
			return nil, err
		}
		out["metadata"], out["complete"] = metadataMapOwner(m), true
	case "list":
		obs, err := engine.ScanDirectory(ctx, in.Path, native.MaxGuestFileEntries)
		if err != nil {
			return nil, err
		}
		limit := in.Limit
		if limit == 0 {
			limit = 20
		}
		rows := []workflowMap{}
		next := ""
		for _, m := range obs.Entries {
			if m.Name <= in.Cursor {
				continue
			}
			if len(rows) == limit {
				if obs.Complete {
					next = rows[len(rows)-1]["name"].(string)
				}
				break
			}
			row := metadataMap(m)
			row["name"] = m.Name
			rows = append(rows, row)
		}
		out["entries"], out["covered_entries"], out["complete"] = rows, obs.CoveredEntries, obs.Complete && next == ""
		if next != "" {
			out["next_cursor"], out["incomplete_reason"] = next, "result_budget"
		} else if !obs.Complete {
			out["incomplete_reason"] = obs.IncompleteReason
		}
	case "read":
		length := in.Length
		if length == 0 {
			length = native.MaxGuestFileBytes
		}
		page, err := engine.Read(ctx, in.Path, in.Offset, length)
		if err != nil {
			return nil, err
		}
		if err = addReadPageFields(out, page, in.Format == "text"); err != nil {
			return nil, err
		}
	case "digest":
		budget := in.ByteBudget
		if budget == 0 {
			budget = native.MaxGuestScanBytes
		}
		obs, err := engine.Digest(ctx, in.Path, budget)
		if err != nil {
			return nil, err
		}
		out["metadata"], out["covered_bytes"], out["sha256"], out["complete"] = metadataMap(obs.Metadata), obs.CoveredBytes, obs.SHA256, obs.Complete
		if !obs.Complete {
			out["incomplete_reason"] = "byte_budget"
		}
	case "tree", "search":
		depth, limit := in.Depth, in.Limit
		if depth == 0 {
			depth = 3
			if in.Mode == "search" {
				depth = 16
			}
		}
		if limit == 0 {
			limit = 50
			if in.Mode == "search" {
				limit = 20
			}
		}
		w := fileWalk{engine: &engine, ctx: ctx, root: in.Path, depth: depth, limit: limit, rows: []workflowMap{}}
		if in.Mode == "tree" {
			w.walk(in.Path, 1, func(_, rel string, m native.GuestFileMetadata) bool {
				return w.appendRow(workflowMap{"path": rel, "metadata": metadataMapOwner(m)}, nil)
			})
			w.finish(out, "entries")
		} else {
			searchFileWalk(&w, engine, in.searchInput(), match, func(string, native.GuestFileMetadata) *mcp.ResourceLink { return nil })
			w.finish(out, "matches")
		}
	}
	current, err := s.Store.OwnedVolume(ctx, p.Layer, id)
	if err != nil {
		return nil, err
	}
	if current != v || current.Attachment != nil {
		return nil, state.ErrResourceLocked
	}
	if _, err = s.Native.ObserveVolume(ctx, volumeIdentity(v), nil, false); err != nil {
		return nil, err
	}
	if err = s.Store.RequireActiveTokenID(ctx, p.TokenID); err != nil {
		return nil, err
	}
	return out, nil
}
