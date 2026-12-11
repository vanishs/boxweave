package state

import (
	"context"
	"database/sql"
	"sync"
)

// BeginVolumeFileRead holds a request-local read gate for an exact detached
// owned Volume. Admission checks the same gate before committing fresh work;
// existing durable claims (including UNKNOWN) are checked before registering.
// This is scoped to the single active controller Store, not a native lock
// against concurrent administrative changes outside BoxWeave.
func (s *Store) BeginVolumeFileRead(ctx context.Context, project, id string) (OwnedVolume, func(), error) {
	s.volumeReadMu.Lock()
	defer s.volumeReadMu.Unlock()
	tx, err := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return OwnedVolume{}, nil, err
	}
	defer tx.Rollback()
	v, err := readOwnedVolume(ctx, tx, project, id)
	if err != nil {
		return OwnedVolume{}, nil, err
	}
	if v.Attachment != nil {
		return OwnedVolume{}, nil, ErrDependencyReview
	}
	released, err := effectiveClaimReleasedPredicate(ctx, tx)
	if err != nil {
		return OwnedVolume{}, nil, err
	}
	key := volumeClaim(id)
	err = admissionBlock(ctx, tx, `SELECT o.id,o.state FROM operation_resource_claims c
 JOIN operations o ON o.id=c.operation_id WHERE c.layer=? AND c.resource_key=?
 AND o.state IN ('ADMITTED','DISPATCHING','RUNNING','VERIFYING','UNKNOWN')
 AND NOT (`+released+`)`, project, key)
	if err != nil {
		return OwnedVolume{}, nil, err
	}
	if err = tx.Commit(); err != nil {
		return OwnedVolume{}, nil, err
	}
	if s.volumeReaders == nil {
		s.volumeReaders = make(map[string]int)
	}
	key = project + "\x00" + key
	s.volumeReaders[key]++
	var once sync.Once
	return v, func() {
		once.Do(func() {
			s.volumeReadMu.Lock()
			defer s.volumeReadMu.Unlock()
			if s.volumeReaders[key] == 1 {
				delete(s.volumeReaders, key)
			} else {
				s.volumeReaders[key]--
			}
		})
	}, nil
}
