"""Validate source JSONDEFS/YAMLDEFS dialect and logical identity conventions.

These are schema-source contracts, not runtime generated artefacts. The
Defs Codegen dialect is required only when its annotations are present.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = 'https://defs.dev.algites.eu/api/jsonmetadefs/eu/algites/lib/common/defs/2020-12/dialect_1.jsonmetadef.schema.json'
CODEGEN = 'https://defs.dev.algites.eu/api/jsonmetadefs/eu/algites/tool/codegen/defs/jsonmetadef/2020-12/dialect_1.jsonmetadef.schema.json'


def _source_schemas():
    for path in sorted(ROOT.rglob('*.schema.json')):
        if ('jsondefs' in path.parts or 'yamldefs' in path.parts) and 'src' in path.parts:
            yield path, json.loads(path.read_text(encoding='utf-8'))


def _has_codegen_annotation(value):
    if isinstance(value, dict):
        return any(k.startswith('x-algites-defscodegen-') or _has_codegen_annotation(v)
                   for k, v in value.items())
    if isinstance(value, list):
        return any(_has_codegen_annotation(v) for v in value)
    return False


def _no_legacy_annotations(value):
    if isinstance(value, dict):
        return all(not k.startswith('$x-algites-') and _no_legacy_annotations(v)
                   for k, v in value.items())
    if isinstance(value, list):
        return all(_no_legacy_annotations(v) for v in value)
    return True


def test_schema_dialects_follow_codegen_extensions():
    for path, doc in _source_schemas():
        intended = CODEGEN if _has_codegen_annotation(doc) else COMMON
        assert doc.get('$schema') == intended, str(path.relative_to(ROOT))
        assert _no_legacy_annotations(doc), str(path.relative_to(ROOT))


def test_schema_identity_precedes_functional_declarations():
    structural = {'type', 'properties', '$defs', '$ref', 'allOf', 'anyOf', 'oneOf',
                  'enum', 'required', 'additionalProperties', 'unevaluatedProperties'}
    for path, doc in _source_schemas():
        keys = list(doc)
        for key in ('x-algites-schema-id', 'x-algites-schema-version'):
            assert key in doc, str(path.relative_to(ROOT))
            assert all(keys.index(key) < keys.index(k) for k in structural if k in doc), path
        assert isinstance(doc['x-algites-schema-id'], str) and doc['x-algites-schema-id']
        assert isinstance(doc['x-algites-schema-version'], int) and doc['x-algites-schema-version'] > 0
