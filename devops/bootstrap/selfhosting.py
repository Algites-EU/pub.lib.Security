#!/usr/bin/env python3
"""Repository-neutral bootstrap self-hosting policy and seed promotion.

Only bootstrap-specializations.yml differs between repositories.  An absent
configuration means an ordinary repository without compiler-ABI exceptions.
Generated sources are never modified by hand: promotion copies only generated
output after the prescribed generation/build stages have completed.
"""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import shutil
import uuid
import json
import sys

import yaml

CONFIGURATION = 'bootstrap-specializations.yml'


def policies(repository: Path) -> dict:
    """Load and validate the repository-specific bootstrap exceptions."""
    path = repository / 'devops/bootstrap' / CONFIGURATION
    if not path.is_file():
        return {}
    document = yaml.safe_load(path.read_text(encoding='utf-8')) or {}
    if not isinstance(document, dict):
        raise ValueError(f'Bootstrap specializations must be a mapping: {path}')
    for key in ('CleanGeneratedDefault', 'RequireFreshGenerated'):
        if key in document and not isinstance(document[key], bool):
            raise ValueError(f'{path}: {key} must be a boolean')
    return document


def tree_files(root: Path) -> dict[str, bytes]:
    """Validate a complete regular-file tree without interpreting source names."""
    if root.resolve() != root.absolute() or not root.is_dir():
        raise ValueError(f'Missing or unsafe source root: {root}')
    result = {}
    for path in root.rglob('*'):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError(f'Unsafe source path: {path}')
        if path.is_file():
            result[path.relative_to(root).as_posix()] = path.read_bytes()
    if not result:
        raise ValueError(f'Empty source root: {root}')
    return result


def source_directories(artifact: Path, artifact_id: str, language: str, repository: Path) -> tuple[str, ...]:
    base = 'src/product/' + language
    snapshot = artifact / (base + '.gen.boot')
    seed = (os.environ.get('MODUSTRO_BOOTSTRAP_SOURCE_PHASE') == 'seed'
            or os.environ.get('MODUSTRO_BOOTSTRAP_SDO_ABI_SEED') == '1')
    if seed and (snapshot.exists() or snapshot.is_symlink()):
        tree_files(snapshot)
        return base, base + '.extgen', base + '.gen.boot'
    if snapshot.exists() or snapshot.is_symlink():
        tree_files(artifact / (base + '.gen'))
    return base, base + '.extgen', base + '.gen'


def snapshots(repository: Path, root: Path, *, selection=None):
    raw = (json.dumps(selection) if selection is not None else
           os.environ.get('MODUSTRO_BOOTSTRAP_SESSION_ARTIFACT_PATHS'))
    chosen = None
    if raw is not None:
        names = json.loads(raw)
        if not isinstance(names, list) or not names or not all(isinstance(n, str) for n in names):
            raise ValueError('Invalid session artifact selection')
        chosen = set()
        for name in names:
            path = repository / name
            if (Path(name).is_absolute() or '..' in Path(name).parts or path.resolve() != path
                    or not path.is_relative_to(root) or not (path / 'modustro-artifact.yml').is_file()):
                raise ValueError(f'Invalid session artifact path: {name}')
            chosen.add(path)
        if len(chosen) != len(names):
            raise ValueError('Duplicate session artifact path')
    ignored = {'.git', 'build', '.gradle', '.venv', 'node_modules', '__pycache__', '.pytest_cache'}
    for current, dirs, files in os.walk(root, followlinks=False):
        artifact = Path(current)
        dirs[:] = [d for d in dirs if d not in ignored and d != 'src'
                   and not (artifact / d).is_symlink()]
        if 'modustro-artifact.yml' not in files or (chosen is not None and artifact not in chosen):
            continue
        product = artifact / 'src/product'
        if not product.is_dir():
            continue
        for snapshot in sorted(product.glob('*.gen.boot')):
            yield snapshot.with_name(snapshot.name[:-5]), snapshot


def refresh(pairs):
    """Stage all selected trees before replacing any; roll back on exceptions."""
    token = uuid.uuid4().hex
    staged, completed = [], []
    success = False
    try:
        for source, target in pairs:
            tree_files(target)
            expected = tree_files(source)
            stage = target.with_name(target.name + '.stage-' + token)
            backup = target.with_name(target.name + '.backup-' + token)
            staged.append((target, stage, backup))
            shutil.copytree(source, stage)
            if tree_files(stage) != expected or tree_files(source) != expected:
                raise ValueError(f'Source changed during snapshot staging: {source}')
        for target, stage, backup in staged:
            os.replace(target, backup)
            try:
                os.replace(stage, target)
            except BaseException:
                os.replace(backup, target)
                raise
            completed.append((target, backup))
        success = True
    except BaseException:
        for target, backup in reversed(completed):
            shutil.rmtree(target)
            os.replace(backup, target)
        raise
    finally:
        for _, stage, backup in staged:
            if stage.exists():
                shutil.rmtree(stage)
            if success and backup.exists():
                shutil.rmtree(backup)


def tree_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for name, data in sorted(tree_files(root).items()):
        digest.update(json.dumps([name, hashlib.sha256(data).hexdigest()]).encode('utf-8'))
    return digest.hexdigest()


def promote_verified(candidates):
    """Promote only unchanged outputs of successful final batches, as one transaction."""
    pairs = []
    targets = set()
    for source, target, expected in candidates:
        if target in targets or tree_digest(source) != expected:
            raise ValueError(f'Duplicate or changed verified seed candidate: {source}')
        targets.add(target)
        pairs.append((source, target))
    refresh(pairs)


def run_phase(repository: Path, root: Path, phase: str) -> None:
    if not root.is_relative_to(repository):
        raise ValueError(f'Selected root is outside repository: {root}')
    if phase in ('check-seed', 'before-generation'):
        for _, target in snapshots(repository, root):
            tree_files(target)
    # Batch and standalone builds are not authorized to replace persistent seeds.
    # The workspace coordinator promotes all verified final batches together.


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('clean-default', 'require-fresh', 'phase'))
    parser.add_argument('--repository', type=Path, required=True)
    parser.add_argument('--root', type=Path)
    parser.add_argument('--phase', choices=('check-seed', 'before-generation', 'after-sdo-java', 'after-build', 'after-bootstrap', 'after-session'))
    args = parser.parse_args()
    repo = args.repository.resolve(strict=True)
    if args.command == 'clean-default':
        print(str(policies(repo).get('CleanGeneratedDefault', False)).lower())
    elif args.command == 'require-fresh':
        print(str(policies(repo).get('RequireFreshGenerated', False)).lower())
    else:
        if args.root is None or not args.phase:
            parser.error('phase requires --root and --phase')
        run_phase(repo, args.root.resolve(strict=True), args.phase)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, yaml.YAMLError, subprocess.CalledProcessError) as error:
        print(f'Bootstrap specialization failed: {error}', file=sys.stderr)
        raise SystemExit(2) from error
