//go:build !boxweave_lab

package state

import (
	"context"
	"database/sql"
)

type LabFixtureScope struct{}

func (p *unknownFixturePermit) checkLabScope(context.Context, *sql.Tx) error {
	if p.labScope != nil {
		return ErrInvalid
	}
	return nil
}
