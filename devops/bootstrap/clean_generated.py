#!/usr/bin/env python3
"""Repository-scoped cleanup of native generated sources for all bootstraps.

All immediate `src/<source-branch>/*.gen` directories are managed.
Keep empty roots as generation opt-in markers; preserve seed and external roots.
No repository-relative path or symlink may escape the selected source root.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil

IGNORED = frozenset({'.git', 'build', '.gradle', '.venv', 'node_modules', '__pycache__', '.pytest_cache'})


def resolve_root(repository: Path, root: str) -> Path:
    repository = repository.resolve(strict=True)
    candidate = Path(root).expanduser()
    if not candidate.is_absolute():
        candidate = repository / candidate
    candidate = candidate.resolve(strict=True)
    if not candidate.is_dir() or not candidate.is_relative_to(repository):
        raise ValueError(f'Bootstrap root must be a directory in {repository}: {candidate}')
    if candidate != repository and not any(candidate.rglob('modustro-artifact.yml')):
        raise ValueError(f'No declared artifacts below bootstrap root: {candidate}')
    return candidate


def session_paths(repository: Path, selected: Path) -> frozenset[Path] | None:
    """Explicit artifact selection for a single workspace-session batch."""
    raw = os.environ.get('MODUSTRO_BOOTSTRAP_SESSION_ARTIFACT_PATHS')
    if raw is None:
        return None
    names = json.loads(raw)
    if not isinstance(names, list) or not names or not all(isinstance(x, str) for x in names):
        raise ValueError('Invalid bootstrap session artifact selection')
    result = set()
    for name in names:
        path = repository / name
        if (Path(name).is_absolute() or '..' in Path(name).parts
                or path.resolve() != path or not path.is_relative_to(selected)
                or not (path / 'modustro-artifact.yml').is_file()):
            raise ValueError(f'Invalid session artifact path: {name}')
        result.add(path)
    if len(result) != len(names):
        raise ValueError('Duplicate session artifact path')
    return frozenset(result)


def generated_directories(repository: Path, selected: Path) -> list[Path]:
    """Discover only source-branch generated roots; never traverse build output."""
    chosen = session_paths(repository, selected)
    roots: list[Path] = []
    for current, directories, _ in os.walk(selected, followlinks=False):
        directory = Path(current)
        if directory.name == 'src' and (chosen is None or directory.parent in chosen):
            for branch in directory.iterdir():
                if branch.name not in ('product', 'develop') or not branch.is_dir() or branch.is_symlink():
                    continue
                for candidate in branch.iterdir():
                    if not candidate.name.endswith('.gen'):
                        continue
                    if candidate.is_symlink():
                        raise ValueError(f'Refusing symlinked generated directory: {candidate}')
                    if candidate.is_dir():
                        if not candidate.resolve().is_relative_to(selected):
                            raise ValueError(f'Generated directory escapes bootstrap root: {candidate}')
                        roots.append(candidate)
        directories[:] = [name for name in directories
                          if name not in IGNORED and not name.endswith(('.gen', '.gen.boot', '.extgen'))
                          and not (directory / name).is_symlink()]
    return sorted(set(roots))


def clean(repository: Path, selected: Path) -> None:
    for directory in generated_directories(repository, selected):
        for item in directory.iterdir():
            if item.is_dir() and not item.is_symlink():
                shutil.rmtree(item)
            else:
                item.unlink()
        print(f'Emptied {directory.relative_to(repository)}', flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('validate', 'list', 'clean'))
    parser.add_argument('--repository', required=True, type=Path)
    parser.add_argument('--root', required=True)
    args = parser.parse_args()
    repository = args.repository.resolve(strict=True)
    selected = resolve_root(repository, args.root)
    if args.operation == 'validate':
        session_paths(repository, selected)
        print(selected)
    elif args.operation == 'list':
        for directory in generated_directories(repository, selected):
            print(directory.relative_to(repository))
    else:
        clean(repository, selected)


if __name__ == '__main__':
    main()
