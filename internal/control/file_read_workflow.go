package control

import (
	"context"
	"encoding/base64"
	"path"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

func validReadWorkflow(in fileReadInput) bool {
	if in.BoxID == "" || in.Offset < 0 || in.Offset > 1<<30 ||
		in.Length < 0 || in.Length > native.MaxGuestFileBytes ||
		in.StartLine < 0 || in.StartLine > native.MaxGuestScanBytes ||
		in.LineCount < 0 || in.LineCount > readWindowMaxLines ||
		in.ByteBudget < 0 || in.ByteBudget > native.MaxGuestScanBytes {
		return false
	}
	if in.Mode == "batch_read" {
		if len(in.Paths) < 1 || len(in.Paths) > 16 {
			return false
		}
		for _, p := range in.Paths {
			if !validWorkflowPath(p) {
				return false
			}
		}
		return true
	}
	if !validWorkflowPath(in.Path) {
		return false
	}
	switch in.Mode {
	case "bytes", "text", "lines", "head", "tail", "digest":
		return true
	}
	return false
}

func addReadPageFields(out workflowMap, page native.GuestFilePage, text bool) error {
	out["size"] = page.Size
	out["offset"] = page.Offset
	out["ended"] = page.Ended
	out["whole_file"] = page.WholeFile
	out["page_sha256"] = page.PageSHA256
	out["covered_bytes"] = len(page.Data)
	if text {
		if !readWindowText(string(page.Data)) {
			return state.ErrInvalid
		}
		out["text"] = string(page.Data)
	} else {
		out["data_base64"] = base64.StdEncoding.EncodeToString(page.Data)
	}
	return nil
}

func (q fileWorkflowScope) readLink(p string, size int64) *mcp.ResourceLink {
	return fileResourceLink(fileResourceRef{q.box.UUID, q.box.Incarnation, p}, path.Base(p), size)
}

func (s *Service) readFileWorkflow(ctx context.Context, req *mcp.CallToolRequest, p RequestPrincipal, in fileReadInput) (*mcp.CallToolResult, workflowMap, error) {
	if !validReadWorkflow(in) {
		return nil, nil, state.ErrInvalid
	}
	parent := ctx
	ctx, cancel := context.WithTimeout(ctx, 30*time.Second)
	defer cancel()
	q, err := s.beginFileWorkflow(ctx, p, in.BoxID, "")
	if err != nil {
		return nil, nil, err
	}
	out, err := q.result(in.Path, in.Mode)
	if err != nil {
		return nil, nil, err
	}
	links := []*mcp.ResourceLink{}
	link := func(p string, size int64) {
		if l := q.readLink(p, size); l != nil {
			links = append(links, l)
		}
	}
	switch in.Mode {
	case "bytes", "text":
		length := in.Length
		if length == 0 {
			length = 16384
		}
		page, e := s.Native.ReadGuestFile(ctx, q.box.Name, q.box.UUID, in.Path, in.Offset, length)
		if e != nil {
			return nil, nil, e
		}
		if e = addReadPageFields(out, page, in.Mode == "text"); e != nil {
			return nil, nil, e
		}
		link(in.Path, page.Size)
	case "lines", "head", "tail":
		start, count := in.StartLine, in.LineCount
		if start == 0 {
			start = 1
		}
		if count == 0 {
			count = 20
		}
		w := newReadLineWindow(start, count, in.Mode == "tail")
		meta, covered, eof, reason, e := s.Native.VisitGuestLines(ctx, q.box.Name, q.box.UUID, in.Path, native.MaxGuestScanBytes, w.visit)
		if e != nil {
			return nil, nil, e
		}
		rows, complete, reason := w.finish(eof, reason)
		out["lines"] = rows
		out["size"] = meta.Size
		out["covered_bytes"] = covered
		out["source_complete"] = eof
		out["complete"] = complete
		if reason != "" {
			out["incomplete_reason"] = reason
		}
		link(in.Path, meta.Size)
	case "batch_read":
		delete(out, "path")
		length := in.Length
		if length == 0 {
			length = 16384
		}
		budget := native.MaxGuestFileBytes
		complete := true
		rows := make([]workflowMap, 0, len(in.Paths))
		for _, v := range in.Paths {
			if e := q.verify(ctx); e != nil {
				return nil, nil, e
			}
			row := workflowMap{"path": v, "complete": false}
			if budget == 0 {
				row["incomplete_reason"] = "byte_budget"
			} else {
				page, e := s.Native.ReadGuestFile(ctx, q.box.Name, q.box.UUID, v, 0, min(length, budget))
				if e != nil {
					row["error"] = "FILE_UNAVAILABLE"
				} else {
					if e = addReadPageFields(row, page, false); e != nil {
						return nil, nil, e
					}
					budget -= len(page.Data)
					row["complete"] = page.WholeFile
					if !page.WholeFile {
						row["incomplete_reason"] = "byte_budget"
					}
					link(v, page.Size)
				}
			}
			complete = complete && row["complete"].(bool)
			rows = append(rows, row)
		}
		out["items"] = rows
		out["covered_bytes"] = native.MaxGuestFileBytes - budget
		out["complete"] = complete
	case "digest":
		budget := in.ByteBudget
		if budget == 0 {
			budget = native.MaxGuestScanBytes
		}
		obs, e := s.Native.DigestGuestFile(ctx, q.box.Name, q.box.UUID, in.Path, budget)
		if e != nil {
			return nil, nil, e
		}
		out["size"] = obs.Metadata.Size
		out["covered_bytes"] = obs.CoveredBytes
		out["complete"] = obs.Complete
		if obs.Complete {
			out["sha256"] = obs.SHA256
		} else {
			out["prefix_sha256"] = obs.SHA256
			out["incomplete_reason"] = "byte_budget"
		}
		link(in.Path, obs.Metadata.Size)
	default:
		return nil, nil, state.ErrInvalid
	}
	verifyCtx, stop := context.WithTimeout(parent, 5*time.Second)
	defer stop()
	if err = q.verify(verifyCtx); err != nil {
		return nil, nil, err
	}
	return workflowReply(verifyCtx, s, req, p, out, links)
}
