#!/usr/bin/env python3
"""Replace canonical compiler snapshots with exact freshly generated sources.

All schema-generated types belong to the schema-owning interface artifact.
Promotion copies each complete generated tree to its own persistent snapshot.
No role-based filtering or transfer between artifacts is performed.

A complete set is checked and staged *before* any existing snapshot changes.
There is no namespace relocation, normalization, compatibility substitution,
or persistent manifest.  Failed validation or staging leaves all snapshots
unchanged.  --check and --prune-seed only inspect existing snapshots.

@author linhart1
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import os
from pathlib import Path
import re
import shutil
import uuid

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'generators/code/defscodegen/intf/src/product'
SCHEMA = SOURCE / 'jsondefs/eu/algites/tool/codegen/defs/model/canonical-model_1.jsondef.schema.json'
# Each tuple is (language, complete disposable generated tree, owning snapshot).
# SDO outputs live under model/impl in the same disposable tree as Defs.
OUTPUTS = (
    ('java', SOURCE / 'java.gen', SOURCE / 'java.gen.boot'),
    ('python', SOURCE / 'python.gen', SOURCE / 'python.gen.boot'),
)


def _source_files(root: Path, language: str) -> dict[str, Path]:
    """Collect the complete tree, without interpreting generated names."""
    if root.is_symlink() or not root.is_dir():
        raise RuntimeError('Missing or symlinked generated source root: ' + str(root))
    suffix = '.java' if language == 'java' else '.py'
    result = {}
    for source in sorted(root.rglob('*')):
        if source.is_symlink():
            raise RuntimeError('Symlinked generated source: ' + str(source))
        if not source.is_file():
            continue
        if source.suffix != suffix:
            raise RuntimeError('Unexpected file in generated source tree: ' + str(source))
        result[source.relative_to(root).as_posix()] = source
    if not result:
        raise RuntimeError('Missing generated ' + language + ' sources under ' + str(root))
    return result


def _symbol(data: bytes, language: str) -> str:
    """Identify a generated type for coverage and cross-language parity checks."""
    source = data.decode('utf-8')
    if language == 'python':
        # Enum code containers are module-local helper classes, attached to
        # the public enum after its declaration (Enum.CONST = CONST).
        # Identify the actual contract independently of the helper's name.
        tree = ast.parse(source)
        classes = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
        helpers = set()
        for node in tree.body:
            if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Name):
                continue
            for target in node.targets:
                if (isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name)
                        and target.value.id in classes and node.value.id in classes
                        and target.value.id != node.value.id and target.attr == node.value.id):
                    helpers.add(node.value.id)
        contracts = classes - helpers
        if len(contracts) != 1:
            raise RuntimeError('Cannot identify a unique generated Python declaration: '
                               + str(sorted(contracts)))
        return next(iter(contracts))
    pattern = (r'(?m)^public\s+(?:(?:sealed|non-sealed|abstract|final)\s+)*'
               r'(?:interface|class|enum|record)\s+(\w+)\b')
    match = re.search(pattern, source)
    if not match:
        raise RuntimeError('Cannot identify a generated ' + language + ' declaration')
    return match.group(1)


def _validate(sources: dict[str, bytes]) -> int:
    """Check canonical ABI parity and reject obsolete runtime contracts.

    Compare declared qualified names, not naming prefixes or role directories.
    Concrete canonical ABI checks are specific to this self-hosting model.
    The build verification, not a guessed type prefix, establishes completeness.
    """
    declarations = {}
    for language, _, output in OUTPUTS:
        prefix = output.relative_to(ROOT).as_posix() + '/'
        files = {k: v for k, v in sources.items() if k.startswith(prefix)}
        if not files:
            raise RuntimeError('Missing ' + language + ' canonical sources')
        symbols = {}
        for filename, data in files.items():
            source = data.decode('utf-8')
            if 'eu.algites.tool.codegen.defs.bootstrap.model' in source:
                raise RuntimeError('Obsolete bootstrap package in ' + filename)
            if re.search(r'\b(?:AIi(?:Json|Yaml|Xml)(?:Smart)?DataObject|'
                         r'AIa(?:Json|Yaml|Xml)DataObject(?:Field)?|AIiMultiMappedListForwarding)\b', source):
                raise RuntimeError('Obsolete DataObject or list type in ' + filename)
            if ('.jsonschema.AIaDataObjectJsonSchema' in source or
                    '.xmlschema.AIaDataObjectXmlSchema' in source):
                raise RuntimeError('Obsolete schema annotation in ' + filename)
            if language == 'java' and re.search(
                    r'\bextends\s+(?:eu\.algites\.lib\.data\.smartdataobject\.impl\.common\.)?'
                    r'AIcSmartDataObject\s*(?=implements\b|\{)', source):
                raise RuntimeError('Raw AIcSmartDataObject inheritance in compiler ABI seed: ' + filename)
            relative = Path(filename[len(prefix):])
            key = (relative.parent.as_posix(), _symbol(data, language))
            if key in symbols:
                raise RuntimeError('Duplicate generated type: ' + str(key))
            symbols[key] = source
        declarations[language] = symbols
        if language == 'java':
            # Specific public ABI regression checks, not source ownership rules.
            by_name = {name: body for (_, name), body in symbols.items()}
            read = by_name.get('AIigCanonicalModel_1', '')
            if 'AIiBoundedList' in read and any('AIiBoundedList' not in by_name.get(name, '')
                    for name in ('AIigdCanonicalModel_1', 'AIcgdCanonicalModel_1')):
                raise RuntimeError('SDO erased AIiBoundedList from canonical TypesList getter')
            element = by_name.get('AIigElement_1', '')
            if element and not all(annotation in element for annotation in (
                    'AIaDataObjectJsonSchema', 'AIaDataObjectYamlSchema', 'AIaDataObjectXmlSchema')):
                raise RuntimeError('Merged canonical Element missing XML/JSON/YAML schema annotations')
    if declarations['java'].keys() != declarations['python'].keys():
        raise RuntimeError('Java/Python canonical model declaration parity mismatch')
    return sum(len(items) for items in declarations.values())


def _existing() -> dict[str, bytes]:
    """Read all sources in the two persistent roots, rejecting unsafe paths."""
    files = {}
    for language, _, output in OUTPUTS:
        if not output.is_dir() or output.is_symlink():
            raise RuntimeError('Missing canonical snapshot directory: ' + str(output))
        suffix = '.java' if language == 'java' else '.py'
        for file in output.rglob('*'):
            if file.is_symlink() or (file.is_file() and file.suffix != suffix):
                raise RuntimeError('Invalid snapshot path: ' + str(file))
            if file.is_file():
                files[file.relative_to(ROOT).as_posix()] = file.read_bytes()
    return files


def collect_existing() -> dict[str, str]:
    """Return SHA-256 checksums for all persistent generated sources."""
    return {k: hashlib.sha256(v).hexdigest() for k, v in _existing().items()}


def check() -> None:
    """Validate the existing seed without requiring a disposable *.gen tree."""
    total = _validate(_existing())
    print(f'Canonical *.gen.boot validated from {total} sources')


def refresh() -> None:
    """Atomically replace both complete snapshots without altering gen."""
    if not SCHEMA.is_file():
        raise RuntimeError('Missing canonical source schema: ' + str(SCHEMA))
    selected = {}
    prospective = {}
    for language, source_root, output in OUTPUTS:
        if output.is_symlink():
            raise RuntimeError('Symlinked canonical snapshot destination: ' + str(output))
        files = _source_files(source_root, language)
        selected[output] = files
        for relative, source in files.items():
            dest = output / relative
            key = dest.relative_to(ROOT).as_posix()
            if key in prospective:
                raise RuntimeError('Duplicate generated canonical source: ' + key)
            prospective[key] = source.read_bytes()
    total = _validate(prospective)

    token = uuid.uuid4().hex
    staged = []
    completed = []
    success = False
    try:
        for output, files in selected.items():
            output.parent.mkdir(parents=True, exist_ok=True)
            stage = output.with_name(output.name + '.stage-' + token)
            backup = output.with_name(output.name + '.backup-' + token)
            stage.mkdir(mode=0o700)
            staged.append((output, stage, backup))
            for relative, source in files.items():
                target = stage / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
                if target.read_bytes() != source.read_bytes():
                    raise RuntimeError('Generated byte mismatch during staging: ' + str(target))
        for output, stage, backup in staged:
            existed = output.exists()
            if existed:
                os.replace(output, backup)
            try:
                os.replace(stage, output)
            except BaseException:
                if existed:
                    os.replace(backup, output)
                raise
            completed.append((output, backup, existed))
        success = True
    except BaseException:
        for output, backup, existed in reversed(completed):
            if output.exists():
                shutil.rmtree(output)
            if existed:
                os.replace(backup, output)
        raise
    finally:
        for _, stage, backup in staged:
            if stage.exists():
                shutil.rmtree(stage)
            if success and backup.exists():
                shutil.rmtree(backup)
    print(f'Copied {total} generated canonical sources byte-for-byte '
          f'into fresh *.gen.boot roots')


def main() -> None:
    """Check existing snapshots or promote one complete generated compiler ABI."""
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--check', action='store_true')
    modes.add_argument('--refresh', action='store_true')
    modes.add_argument('--prune-seed', action='store_true',
                       help='Validate existing ABI seed only; do not rewrite source')
    args = parser.parse_args()
    if args.refresh:
        refresh()
    else:
        check()


if __name__ == '__main__':
    main()
