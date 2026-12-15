package state

import (
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"fmt"
	"hash"
)

type unknownSchemaContract uint8

const (
	unknownContractUnspecified unknownSchemaContract = iota
	unknownContractLegacy
	unknownContractTypedV1
)

type schemaDefinition struct {
	version         int
	ddl, indexes    []string
	unknownContract unknownSchemaContract
}

func schemaDefinitionFor(version int) (schemaDefinition, error) {
	var d schemaDefinition
	var expected string
	d.version = version
	switch version {
	case 8:
		d.unknownContract = unknownContractLegacy
		d.ddl, d.indexes = schemaV8()
		expected = "733d917c7bdb9a71ba101872c78dc84da9b2f39c2b603b4a57c2dd746780bb4e"
	case 9:
		d.unknownContract = unknownContractTypedV1
		d.ddl, d.indexes = schemaUnknownV9()
		expected = unknownSchemaV9Fingerprint
	case endpointSchemaVersion:
		d.unknownContract = unknownContractTypedV1
		d.ddl, d.indexes = schemaEndpointV10()
		expected = endpointSchemaV10Fingerprint
	default:
		return schemaDefinition{}, fmt.Errorf("unsupported schema version %d", version)
	}
	if d.fingerprint() != expected {
		return schemaDefinition{}, fmt.Errorf("schema %d declaration differs from frozen fingerprint", version)
	}
	return d, nil
}

// Length-framed SQL strings bind the exact ordered declaration, including
// distinction between tables and indexes. This is not a database row digest.
func schemaFrame(h hash.Hash, b []byte) {
	var n [8]byte
	binary.BigEndian.PutUint64(n[:], uint64(len(b)))
	h.Write(n[:])
	h.Write(b)
}

func (d schemaDefinition) fingerprint() string {
	h := sha256.New()
	schemaFrame(h, []byte(fmt.Sprintf("boxweave-schema-v1:%d", d.version)))
	for _, group := range [][]string{d.ddl, d.indexes} {
		schemaFrame(h, []byte(fmt.Sprint(len(group))))
		for _, q := range group {
			schemaFrame(h, []byte(q))
		}
	}
	return hex.EncodeToString(h.Sum(nil))
}

// IDs are durable, versioned identities, not names supplied by callers.
type schemaMigrationEdge struct {
	from, to int
	id       string
}

type schemaMigrationStep struct {
	Edge                                 schemaMigrationEdge
	SourceFingerprint, TargetFingerprint string
}

// The catalog is compiled, private, and never populated by runtime inputs.
// New adjacent pairs must explicitly add both a definition and directions.
type schemaMigrationCatalog struct {
	definition func(int) (schemaDefinition, error)
	pairs      []schemaMigrationPair
}

func productionSchemaCatalog() schemaMigrationCatalog {
	return schemaMigrationCatalog{definition: func(version int) (schemaDefinition, error) {
		// The fresh evolution lineage starts at the frozen Schema 10.
		// Historical definitions remain useful for source-only fixtures.
		if version < 10 {
			return schemaDefinition{}, ErrInvalid
		}
		return schemaDefinitionFor(version)
	}}
}

func planSchemaMigration(from, to int) ([]schemaMigrationStep, error) {
	return productionSchemaCatalog().plan(from, to)
}

func (c schemaMigrationCatalog) plan(from, to int) ([]schemaMigrationStep, error) {
	edges := make([]schemaMigrationEdge, 0, len(c.pairs))
	for _, pair := range c.pairs {
		edges = append(edges, pair.edge)
	}
	route, err := planSchemaRoute(from, to, edges, c.definition)
	if err != nil {
		return nil, err
	}
	for _, step := range route {
		if _, err := migrationDirectionFor(step, c.pairs); err != nil {
			return nil, err
		}
	}
	return route, nil
}

// The generic route planner is private and uses a closed registry. Its
// parameters also permit isolated tests of future multi-edge routes.
func planSchemaRoute(from, to int, edges []schemaMigrationEdge, lookup func(int) (schemaDefinition, error)) ([]schemaMigrationStep, error) {
	if from <= 0 || to <= 0 {
		return nil, ErrInvalid
	}
	src, err := lookup(from)
	if err != nil {
		return nil, err
	}
	dst, err := lookup(to)
	if err != nil {
		return nil, err
	}
	if src.version != from || dst.version != to {
		return nil, ErrInvalid
	}
	bySource := make(map[int]schemaMigrationEdge, len(edges))
	ids := make(map[string]bool, len(edges))
	for _, edge := range edges {
		if edge.from <= 0 || edge.to != edge.from+1 || edge.id == "" || ids[edge.id] {
			return nil, ErrInvalid
		}
		if _, exists := bySource[edge.from]; exists {
			return nil, ErrInvalid
		}
		a, err := lookup(edge.from)
		if err != nil || a.version != edge.from {
			return nil, ErrInvalid
		}
		b, err := lookup(edge.to)
		if err != nil || b.version != edge.to {
			return nil, ErrInvalid
		}
		bySource[edge.from] = edge
		ids[edge.id] = true
	}
	steps := make([]schemaMigrationStep, 0)
	direction := 1
	if to < from {
		direction = -1
	}
	for current := from; current != to; current += direction {
		next := current + direction
		lower := current
		if direction < 0 {
			lower = next
		}
		edge, ok := bySource[lower]
		if !ok {
			return nil, fmt.Errorf("no registered schema migration from %d", current)
		}
		a, err := lookup(current)
		if err != nil {
			return nil, err
		}
		b, err := lookup(next)
		if err != nil {
			return nil, err
		}
		edge.from, edge.to = current, next
		steps = append(steps, schemaMigrationStep{edge, a.fingerprint(), b.fingerprint()})
	}
	return steps, nil
}
