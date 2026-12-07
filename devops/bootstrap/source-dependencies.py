#!/usr/bin/env python3
"""Plan and prepare Modustro source dependencies across sibling checkouts.

This is a standalone, temporary bootstrap resolver. The Modustro Builder will
own this behavior after the Builder migration. Dependencies are discovered from
artifact descriptors, never from hard-coded repository or artifact lists.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
import os
import re
from pathlib import Path
import subprocess
import sys

import yaml
from importlib.util import module_from_spec as _bound_module, spec_from_file_location as _bound_spec
_bound_loader = _bound_spec('modustro_bootstrap_version_bounds', Path(__file__).with_name('version_bounds.py'))
_bounds = _bound_module(_bound_loader)
_bound_loader.loader.exec_module(_bounds)
boundary_expression = _bounds.boundary_expression

SKIP = frozenset({'.git', '.gradle', 'build', 'node_modules', '.venv', '__pycache__', '.pytest_cache', 'devops.orig'})


@dataclass(frozen=True)
class Artifact:
    repository: Path
    relative: Path
    identifier: str
    group: str
    version: str
    technologies: frozenset[str]
    dependencies: tuple[tuple[str, str, dict], ...]


def read(path: Path) -> dict:
    with path.open(encoding='utf-8') as stream:
        return yaml.safe_load(stream) or {}


def repository_version(document: dict) -> str:
    value = document['Version']
    kind = str(value.get('QualifierKind', 'release')).lower()
    if kind not in ('release', 'snapshot'):
        raise ValueError(f'Unsupported version qualifier {kind!r}')
    return f"{value['ReleaseLineVersion']}.{value['Revision']}" + ('-SNAPSHOT' if kind == 'snapshot' else '')


def checkouts(repository: Path) -> list[Path]:
    candidates = [repository]
    for name in ('MODUSTRO_BOOTSTRAP_SOURCE_REPOSITORIES', 'MODUSTRO_BOOTSTRAP_CODEGEN_SOURCE',
                 'MODUSTRO_BOOTSTRAP_NAMING_SOURCE', 'MODUSTRO_BOOTSTRAP_GENERAL_SOURCE_DIR'):
        value = os.environ.get(name)
        if value:
            candidates.extend(Path(part) for part in value.split(os.pathsep) if part)
    for entry in sorted(repository.parent.iterdir()):
        if entry.is_dir() and not entry.is_symlink() and entry.name not in SKIP:
            candidates.append(entry)
    results = []
    seen_ids: dict[str, Path] = {}
    for candidate in candidates:
        candidate = candidate.resolve(strict=True)
        descriptor = candidate / 'modustro-source-repository.yml'
        if not descriptor.is_file():
            continue
        identifier = str(read(descriptor)['SourceRepository']['Id'])
        previous = seen_ids.get(identifier)
        if previous is not None and previous != candidate:
            raise ValueError(f'Ambiguous checkout for {identifier}: {previous} and {candidate}')
        if candidate not in results:
            seen_ids[identifier] = candidate
            results.append(candidate)
    if repository not in results:
        raise ValueError(f'Not a Modustro source repository: {repository}')
    return results


def descriptors(repo: Path):
    """Walk only descriptor directories; exclude generated/build/cache trees."""
    for current, dirs, names in os.walk(repo, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith('.')
                         and not (Path(current) / d).is_symlink())
        if 'modustro-artifact.yml' in names:
            yield Path(current) / 'modustro-artifact.yml'


def group_for(repo: Path, directory: Path, fallback: str) -> str:
    cursor = directory
    while cursor != repo:
        parent = cursor / 'modustro-artifact-set.yml'
        if parent.is_file():
            group = read(parent).get('GroupId')
            if group:
                return str(group)
        cursor = cursor.parent
    return fallback


def technology_kinds(artifact: dict) -> frozenset[str]:
    """Read native kinds from both compact and governed structured declarations.

    ``TechnologyKindIds: [java, python]`` (and legacy compact TechnologyKinds) and the richer
    ``TechnologyKinds: {Items: [{TechnologyKind: java, BuildOutputTypes: ...}]}``
    are equivalent for the limited purpose of discovering native build roots.
    The full BuildOutputTypes declaration remains untouched in the descriptor.
    """
    if 'TechnologyKinds' in artifact and 'TechnologyKindIds' in artifact:
        raise ValueError('TechnologyKinds and TechnologyKindIds are mutually exclusive')
    if 'TechnologyKindIds' in artifact:
        declaration = artifact['TechnologyKindIds']
        if not isinstance(declaration, list) or not all(isinstance(item, str) for item in declaration):
            raise ValueError('TechnologyKindIds must be a list of identifiers')
    else:
        declaration = artifact.get('TechnologyKinds') or []
    if isinstance(declaration, dict):
        declaration = declaration.get('Items') or []
    if not isinstance(declaration, list):
        raise ValueError('Artifact.TechnologyKinds must be a list or mapping with Items list')
    kinds = set()
    for item in declaration:
        if isinstance(item, dict):
            item = item.get('TechnologyKind')
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f'Invalid Artifact.TechnologyKinds item: {item!r}')
        kinds.add(item)
    return frozenset(kinds)


def catalog(repositories: list[Path]) -> dict[str, Artifact]:
    found: dict[str, Artifact] = {}
    for repo in repositories:
        descriptor = read(repo / 'modustro-source-repository.yml')
        owner = str(descriptor['SourceRepository']['Id'])
        fallback_group = str(descriptor['GroupId'])
        version = repository_version(descriptor)
        for filename in descriptors(repo):
            relative = filename.parent.relative_to(repo)
            definition = read(filename)
            technologies = technology_kinds(definition.get('Artifact', {}))
            if not technologies.intersection(('java', 'python')):
                continue
            identifier = owner + '_' + '.'.join(relative.parts)
            required: list[tuple[str, str, dict]] = []
            for block in definition.get('Dependencies') or []:
                if block.get('DependencyKind') != 'modustro':
                    continue
                for item in block.get('Items') or []:
                    if not any(str(u).startswith('product_') for u in item.get('Usages') or []):
                        continue
                    requirement = item.get('VersionRequirement') or {}
                    required.append((str(item['ArtifactId']), str(item.get('GroupId') or ''), requirement))
            artifact = Artifact(repo, relative, identifier,
                                group_for(repo, filename.parent, fallback_group), version,
                                technologies, tuple(required))
            if identifier in found:
                raise ValueError(f'Duplicate source artifact {identifier}: '
                                 f'{found[identifier].repository} and {repo}')
            found[identifier] = artifact
    return found


def compatible_version(actual: str, requirements: dict) -> bool:
    """Enforce descriptor Exact/Minimum/Maximum without invoking a package manager.

    Snapshot versions sort immediately before their corresponding releases.
    Unknown version forms are rejected instead of silently skipping constraints.
    """
    if not requirements:
        return True
    def comparable(value: str) -> tuple[tuple[int, ...], int]:
        match = re.fullmatch(r'(\d+(?:\.\d+)*)(-SNAPSHOT)?', value)
        if not match:
            raise ValueError(f'Unsupported Modustro dependency version {value!r}')
        parts = tuple(map(int, match.group(1).split('.')))
        return (parts + (0,) * max(0, 5 - len(parts)), 0 if match.group(2) else 1)
    version = comparable(actual)
    if requirements.get('Exact') is not None:
        return version == comparable(str(requirements['Exact']))
    for key, default in (('Minimum', '>='), ('Maximum', '<=')):
        if requirements.get(key) is None:
            continue
        value = boundary_expression(requirements[key], key)
        match = re.fullmatch(r'(>=|<=|>|<|==)?\s*(.+)', value)
        if not match:
            raise ValueError(f'Invalid {key} requirement: {value}')
        op, boundary = match.group(1) or default, comparable(match.group(2))
        if key == 'Maximum' and requirements.get('MaximumStrict'):
            op = '<'
        if not {'>=': version >= boundary, '<=': version <= boundary,
                '>': version > boundary, '<': version < boundary,
                '==': version == boundary}[op]:
            return False
    return True


def resolve(repository: Path, root: Path, available: dict[str, Artifact], *, selected_paths: set[str] | None = None) -> tuple[list[Artifact], set[str]]:
    roots = [item for item in available.values()
             if item.repository == repository and (root == repository or
               (item.repository / item.relative).is_relative_to(root))]
    if selected_paths is not None:
        roots = [item for item in roots if item.relative.as_posix() in selected_paths]
        if {item.relative.as_posix() for item in roots} != selected_paths:
            raise ValueError("Unknown session artifact path")
    if not roots:
        raise ValueError(f'No Java/Python source artifacts beneath {root}')
    selected = {item.identifier for item in roots}
    state: dict[str, int] = {}
    path: list[str] = []
    ordered: list[Artifact] = []
    groups: set[str] = set()

    def visit(identifier: str) -> None:
        if state.get(identifier) == 2:
            return
        if state.get(identifier) == 1:
            start = path.index(identifier)
            raise ValueError('Modustro source dependency cycle: ' + ' -> '.join(path[start:] + [identifier]))
        item = available.get(identifier)
        if item is None:
            raise ValueError('Missing source checkout/artifact for Modustro dependency '
                             + identifier + ' (source mode never falls back to published binaries)')
        state[identifier] = 1
        groups.add(item.group)
        path.append(identifier)
        for dep_id, expected_group, version_requirement in item.dependencies:
            other = available.get(dep_id)
            if other is None:
                raise ValueError(f'{item.identifier}: missing Modustro source dependency {dep_id}; '
                                 'supply the owning sibling checkout or set '
                                 'MODUSTRO_BOOTSTRAP_SOURCE_REPOSITORIES')
            if expected_group and other.group != expected_group:
                raise ValueError(f'{item.identifier} -> {dep_id}: GroupId {expected_group!r} '
                                 f'does not match source {other.group!r}')
            if not compatible_version(other.version, version_requirement):
                raise ValueError(f'{item.identifier} -> {dep_id}: required version '
                                 f'{version_requirement!r}, source checkout has {other.version!r}')
            visit(dep_id)
        path.pop()
        state[identifier] = 2
        if identifier not in selected:
            ordered.append(item)

    for item in sorted(roots, key=lambda r: r.identifier):
        visit(item.identifier)
    return ordered, groups


@dataclass(frozen=True)
class SourceCompilerBootstrap:
    """Declarative source-compiler cycle, loaded from artifact-owner policy."""
    cli: Artifact
    seed_ids: frozenset[str]
    trigger_ids: frozenset[str]
    rebuild_ids: tuple[str, ...]


def compiler_bootstraps(available: dict[str, Artifact]) -> tuple[SourceCompilerBootstrap, ...]:
    """Discover special self-hosting cycles without naming any particular repo.

    The optional bootstrap-specializations.yml resides beside the universal
    engine.  Normal repositories have no compiler cycles and need no config.
    The CLI owner declares a cycle; its temporary ABI dependencies may be in
    other source repositories, and must be present in the resolved graph.
    """
    result = []
    seen = set()
    repositories = sorted({artifact.repository for artifact in available.values()})
    for repository in repositories:
        policy = repository / 'devops/bootstrap/bootstrap-specializations.yml'
        if not policy.is_file():
            continue
        document = read(policy)
        for definition in document.get('SourceCompilerBootstraps') or ():
            if not isinstance(definition, dict):
                raise ValueError(f'{policy}: expected mapping in SourceCompilerBootstraps')
            cli_id = definition.get('CliArtifactId')
            if not isinstance(cli_id, str) or not cli_id:
                raise ValueError(f'{policy}: missing CliArtifactId')
            cli = available.get(cli_id)
            if cli is None or cli.repository != repository:
                raise ValueError(f'{policy}: compiler CLI is not owned by this repository: {cli_id}')
            if cli_id in seen:
                raise ValueError(f'{policy}: duplicate source compiler bootstrap for {cli_id}')
            seen.add(cli_id)
            ids = {}
            for key in ('SeedArtifactIds', 'TriggerArtifactIds', 'RebuildAfterCliArtifactIds'):
                raw = definition.get(key)
                if not isinstance(raw, list) or not all(isinstance(x, str) and x for x in raw):
                    raise ValueError(f'{policy}: {key} must be an artifact ID list')
                if len(raw) != len(set(raw)):
                    raise ValueError(f'{policy}: duplicate artifact in {key}')
                for artifact_id in raw:
                    if artifact_id not in available:
                        raise ValueError(f'{policy}: missing configured artifact {artifact_id}')
                ids[key] = raw
            if not ids['TriggerArtifactIds'] or not ids['SeedArtifactIds']:
                raise ValueError(f'{policy}: source compiler needs triggers and ABI seeds')
            if not set(ids['RebuildAfterCliArtifactIds']).issubset(ids['SeedArtifactIds']):
                raise ValueError(f'{policy}: rebuilt artifacts must have an ABI seed')
            result.append(SourceCompilerBootstrap(
                cli=cli,
                seed_ids=frozenset(ids['SeedArtifactIds']),
                trigger_ids=frozenset(ids['TriggerArtifactIds']),
                rebuild_ids=tuple(ids['RebuildAfterCliArtifactIds']),
            ))
    return tuple(result)


def owns_compiler_root(program: SourceCompilerBootstrap,
                       roots: set[str], available: dict[str, Artifact]) -> bool:
    """Detect a self-hosted compiler's subtree from its actual CLI artifact."""
    owner = program.cli.repository
    directory = program.cli.relative.parent
    return any(item.repository == owner and item.relative.is_relative_to(directory)
               for name in roots if (item := available.get(name)) is not None)


def build_prerequisite(artifact: Artifact, *, seed: bool = False,
                       finalize_seed: bool = False) -> None:
    if seed and finalize_seed:
        raise ValueError("An ABI seed cannot be created and finalized in the same invocation")
    command = ['bash', str(artifact.repository / 'devops/bootstrap/bootstrap.sh'),
               '--root', artifact.relative.as_posix(), '--prepare-only']
    env = dict(os.environ, MODUSTRO_BOOTSTRAP_DEPENDENCY_MODE='source',
               MODUSTRO_BOOTSTRAP_SOURCE_PREREQUISITES_READY='1')
    env.pop('MODUSTRO_BOOTSTRAP_SDO_ABI_SEED', None)
    env.pop('MODUSTRO_BOOTSTRAP_SESSION_FINALIZE_SEED', None)
    if finalize_seed:
        # The newly built compiler needs its own ABI seed at runtime, even
        # while the artifact being generated excludes its old publication
        # from the SDO input classpath. Scope the exception to this artifact.
        env['MODUSTRO_BOOTSTRAP_SESSION_FINALIZE_SEED'] = artifact.identifier
    # An invocation's UUID and cleanup policy must not leak into the next
    # repository's independent self-hosting policy.
    if artifact.repository.resolve() != Path(__file__).resolve().parents[2]:
        env.pop('MODUSTRO_BOOTSTRAP_FRESH_GENERATION', None)
        env.pop('MODUSTRO_BOOTSTRAP_RUN_ID', None)
        # Never reuse a caller's generated-source cleanup setting in another
        # checkout: that checkout owns its default policy.
        env.pop('MODUSTRO_CODEGEN_CLEANUP_OUTPUT_FOLDER_BEFORE_GENERATION', None)
    if seed:
        # Artifact-local seed checking is entirely declarative. An ordinary
        # repository has no configured phase and needs no exception here.
        subprocess.run([sys.executable,
                        str(artifact.repository / 'devops/bootstrap/selfhosting.py'),
                        'phase', '--repository', str(artifact.repository),
                        '--root', str(artifact.repository / artifact.relative),
                        '--phase', 'check-seed'],
                       cwd=artifact.repository, env=env, check=True)
        env['MODUSTRO_BOOTSTRAP_SDO_ABI_SEED'] = '1'
    print(f"Building source prerequisite {artifact.identifier}" +
          (' (Defs-only compiler ABI seed)' if seed else
           ' (finalize compiler ABI seed)' if finalize_seed else ''), flush=True)
    subprocess.run(command, cwd=artifact.repository, env=env, check=True)


def prepare_compiler(program: SourceCompilerBootstrap,
                     available: dict[str, Artifact]) -> tuple[set[str], set[str]]:
    """Build one self-hosted CLI from seed contracts and regenerate its own API.

    Bootstrap seed selection comes exclusively from the owning repository's
    declarative policy. All real compilation is still delegated to the same
    universal bootstrap entry point; no alternate generator is involved.
    """
    cli = program.cli
    prerequisites, _ = resolve(cli.repository, cli.repository / cli.relative, available)
    final: set[str] = set()
    seeds: set[str] = set()
    for artifact in prerequisites:
        is_seed = artifact.identifier in program.seed_ids
        build_prerequisite(artifact, seed=is_seed)
        (seeds if is_seed else final).add(artifact.identifier)
    build_prerequisite(cli)
    final.add(cli.identifier)
    # Once the new generator CLI exists, replace explicitly declared ABI-only
    # publications with their complete freshly generated interface artifacts.
    required = {artifact.identifier for artifact in prerequisites}
    for identifier in program.rebuild_ids:
        if identifier in required:
            build_prerequisite(available[identifier], finalize_seed=True)
            seeds.discard(identifier)
            final.add(identifier)
    return final, seeds


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('plan', 'prepare', 'groups', 'identifiers'))
    parser.add_argument('--repository', type=Path, required=True)
    parser.add_argument('--root', type=Path, required=True)
    args = parser.parse_args()
    repository = args.repository.resolve(strict=True)
    root = args.root.resolve(strict=True)
    if not root.is_relative_to(repository):
        raise ValueError(f'Source root must be inside its repository: {root}')
    available = catalog(checkouts(repository))
    explicit = os.environ.get('MODUSTRO_BOOTSTRAP_SESSION_ARTIFACT_PATHS')
    selected_paths = set(json.loads(explicit)) if explicit is not None else None
    todo, groups = resolve(repository, root, available, selected_paths=selected_paths)
    if args.action == 'groups':
        print(','.join(sorted(groups)))
        return
    if args.action == 'identifiers':
        selected = [item.identifier for item in available.values()
                    if item.repository == repository and (root == repository or
                        (item.repository / item.relative).is_relative_to(root))
                    and (selected_paths is None or item.relative.as_posix() in selected_paths)]
        print(','.join(sorted(set(selected) | {item.identifier for item in todo})))
        return
    print(f'Source prerequisites: {len(todo)} artifact(s) for {root.relative_to(repository)}', flush=True)
    for artifact in todo:
        print(f'  {artifact.identifier} [{artifact.group}:{artifact.version}] '
              f'from {artifact.repository.name}/{artifact.relative}', flush=True)
    if args.action == 'prepare':
        identifiers = {item.identifier for item in todo}
        roots = {item.identifier for item in available.values()
                 if item.repository == repository and (root == repository or
                     (item.repository / item.relative).is_relative_to(root))}
        programs = compiler_bootstraps(available)
        seeded_for_this_root: set[str] = set()
        prepared_final: set[str] = set()
        prepared_seeds: set[str] = set()
        for program in programs:
            generator_root = owns_compiler_root(program, roots, available)
            if not generator_root and program.trigger_ids.intersection(identifiers | roots):
                # Build the source compiler before generating its consumers.
                final, seeds = prepare_compiler(program, available)
                prepared_final.update(final)
                prepared_seeds.update(seeds)
                prepared_seeds.difference_update(prepared_final)
                # A selected API interface already received its complete
                # publication after the compiler came online.
                if any(identifier in roots for identifier in program.rebuild_ids):
                    return
            if generator_root:
                seeded_for_this_root.update(program.seed_ids)
        for artifact in todo:
            if artifact.identifier in prepared_final:
                print(f"Reusing prepared source prerequisite {artifact.identifier}", flush=True)
                continue
            if artifact.identifier in prepared_seeds:
                build_prerequisite(artifact, finalize_seed=True)
            else:
                build_prerequisite(artifact, seed=artifact.identifier in seeded_for_this_root)



if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, yaml.YAMLError) as exc:
        print(f'Source dependency resolution failed: {exc}', file=sys.stderr)
        raise SystemExit(2) from exc
