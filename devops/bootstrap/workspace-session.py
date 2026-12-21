#!/usr/bin/env python3
"""One source bootstrap session across selected Modustro source repositories.

Every product is selected for its final build exactly once. Explicit self-hosting
ABI seed publications are temporary and are never tested or remotely uploaded.
Product and development verification are separate phases; the latter can use
all finalized product/develop dependencies, including cycles in develop usage.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import fcntl
from contextlib import ExitStack, contextmanager

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


graph = load_module(HERE / 'source-dependencies.py', 'modustro_session_dependencies')


@dataclass(frozen=True)
class Batch:
    repository: Path
    artifacts: tuple[str, ...]
    seed: bool = False


def plan(repositories: list[Path], available: dict) -> list[Batch]:
    """Build one product DAG, with an initial compiler ABI island when declared.

    Select all native artifacts in the requested repositories, plus their
    product/develop prerequisites. Only requested repositories are eligible
    for remote publication. Compiler bootstrap dependencies are declarative.
    """
    wanted = {a.identifier for a in available.values() if a.repository in repositories}
    if not wanted:
        raise ValueError('No native artifacts in the selected repositories')
    # Use the same version/group/cycle checks as the standalone source resolver.
    validated = set()

    def closure(identifier):
        artifact = available.get(identifier)
        if artifact is None:
            raise ValueError(f'Missing bootstrap source artifact: {identifier}')
        deps, _ = graph.resolve(artifact.repository, artifact.repository / artifact.relative, available)
        result = {identifier, *(d.identifier for d in deps)}
        validated.update(result)
        return result

    for identifier in sorted(wanted):
        closure(identifier)
    programs = graph.compiler_bootstraps(available)
    # The self-hosted tool and profile are build-source prerequisites of
    # the workspace session, even when not product dependencies of targets.
    for program in programs:
        closure(program.cli.identifier)
        rule = next(d for d in graph.read(program.cli.repository / 'devops/bootstrap/bootstrap-specializations.yml')
                    ['SourceCompilerBootstraps'] if d['CliArtifactId'] == program.cli.identifier)
        runtime = rule.get('RuntimeArtifactIds') or []
        if not isinstance(runtime, list) or not all(isinstance(i, str) for i in runtime):
            raise ValueError('RuntimeArtifactIds must contain artifact identifiers')
        for identifier in runtime:
            closure(identifier)
    # Develop usage is a later verification dependency, not an ordering edge
    # for product compiles. This preserves legitimate product/develop cycles.
    pending = list(validated)
    checked = set()
    while pending:
        identifier = pending.pop()
        if identifier in checked:
            continue
        checked.add(identifier)
        a = available[identifier]
        for block in graph.read(a.repository / a.relative / 'modustro-artifact.yml').get('Dependencies') or ():
            if block.get('DependencyKind') != 'modustro':
                continue
            for item in block.get('Items') or ():
                if not any(str(u).startswith('develop_') for u in item.get('Usages') or ()):
                    continue
                target = available.get(item['ArtifactId'])
                if target is None:
                    raise ValueError(f'{identifier}: missing develop dependency {item["ArtifactId"]}')
                if item.get('GroupId') and item['GroupId'] != target.group:
                    raise ValueError(f'{identifier}: develop dependency GroupId mismatch for {target.identifier}')
                if not graph.compatible_version(target.version, item.get('VersionRequirement') or {}):
                    raise ValueError(f'{identifier}: develop dependency version mismatch for {target.identifier}')
                pending.extend(closure(target.identifier) - checked)

    batches: list[Batch] = []
    ready = set()
    final = set()

    def append(ids, seed=False):
        ids = tuple(ids)
        if not ids:
            return
        repo = available[ids[0]].repository
        if any(available[i].repository != repo for i in ids):
            raise ValueError('A bootstrap batch cannot span repositories')
        if seed and len(ids) != 1:
            raise ValueError('ABI seed batch must contain one artifact')
        if not seed and set(ids) & final:
            raise ValueError('Duplicate final build selection')
        batches.append(Batch(repo, ids, seed))
        ready.update(ids)
        if not seed:
            final.update(ids)

    # Product DAG topological order within a selected closure. Batching
    # contiguous same-owner artifacts is safe because native Gradle models
    # their internal project dependency edges.
    def build_set(ids, seed_ids=frozenset()):
        remaining = set(ids) - ready
        while remaining:
            # Maximal batch from one owner for which every external product
            # prerequisite is already available. Do not include ABI seeds in
            # a normal batch, since the seed flag is invocation-scoped.
            candidates = []
            for repo in sorted({available[i].repository for i in remaining}):
                group = {i for i in remaining if available[i].repository == repo and i not in seed_ids}
                while True:
                    blocked = {i for i in group if any(dep not in ready and dep not in group
                               for dep, _, _ in available[i].dependencies)}
                    if not blocked:
                        break
                    group -= blocked
                if group:
                    # Preserve dependency order inside the batch. Independent
                    # artifacts retain catalog order, not set iteration order.
                    ordered = []
                    pending_group = set(group)
                    while pending_group:
                        eligible = [i for i in available if i in pending_group and all(
                            dep not in pending_group for dep, _, _ in available[i].dependencies)]
                        if not eligible:
                            raise ValueError(f'Cycle inside bootstrap batch: {pending_group}')
                        ordered.extend(eligible)
                        pending_group.difference_update(eligible)
                    candidates.append((len(group), str(repo), tuple(ordered), False))
            for i in remaining & set(seed_ids):
                if all(dep in ready for dep, _, _ in available[i].dependencies):
                    candidates.append((1, str(available[i].repository), (i,), True))
            if not candidates:
                raise ValueError(f'Unresolved product prerequisites: {sorted(remaining)}')
            _, _, ids, seed = sorted(candidates, key=lambda e: (-e[0], e[1], e[2]))[0]
            append(ids, seed)
            remaining.difference_update(ids)

    # Run the single self-hosting compiler bootstrap before normal consumers.
    # Naming/SDO seeds are then finalized, not silently retained as products.
    for program in programs:
        policy = graph.read(program.cli.repository / 'devops/bootstrap/bootstrap-specializations.yml')
        rule = next(d for d in policy['SourceCompilerBootstraps']
                    if d['CliArtifactId'] == program.cli.identifier)
        runtime = rule.get('RuntimeArtifactIds') or []
        if not isinstance(runtime, list) or not all(isinstance(i, str) for i in runtime):
            raise ValueError('RuntimeArtifactIds must contain artifact identifiers')
        compiler = closure(program.cli.identifier)
        build_set(compiler, program.seed_ids)
        runtime_closure = set().union(*(closure(i) for i in runtime)) if runtime else set()
        build_set(runtime_closure, program.seed_ids)
        remaining_seeds = set(program.seed_ids) & ready - final
        # Replace only seed publications. Their normal product dependencies
        # have been prepared, but prefer finalized seed dependencies first.
        while remaining_seeds:
            eligible = sorted(i for i in remaining_seeds if all(
                dep not in remaining_seeds for dep, _, _ in available[i].dependencies))
            if not eligible:
                raise ValueError('Cycle between compiler ABI seed artifacts')
            for i in eligible:
                append((i,))
                remaining_seeds.remove(i)

    build_set(validated)
    if final != validated:
        raise ValueError(f'Incomplete final artifact selection: {sorted(validated-final)}')
    return batches


def print_plan(batches, available):
    for number, batch in enumerate(batches, 1):
        print(f'{number:02d} {"ABI seed" if batch.seed else "Final"} {batch.repository.name} ({len(batch.artifacts)})')
        for identifier in batch.artifacts:
            print(f'    {identifier}')
    print(f'Bootstrap session: {len(batches)} batches, '
          f'{sum(len(b.artifacts) for b in batches if not b.seed)} unique final artifacts, '
          f'{sum(len(b.artifacts) for b in batches if b.seed)} ABI seeds', flush=True)


def clean_environment():
    env = dict(os.environ)
    for key in ('MODUSTRO_BOOTSTRAP_RUN_ID', 'MODUSTRO_BOOTSTRAP_ROOT', 'MODUSTRO_BOOTSTRAP_ROOT_RELATIVE',
                'MODUSTRO_BOOTSTRAP_SCHEMA_LOCATIONS_PROPERTY_FILE', 'MODUSTRO_BOOTSTRAP_SOURCE_PHASE',
                'MODUSTRO_BOOTSTRAP_SDO_ABI_SEED', 'MODUSTRO_BOOTSTRAP_OUTPUT_DIR',
                'MODUSTRO_BOOTSTRAP_SESSION_ARTIFACT_PATHS', 'MODUSTRO_BOOTSTRAP_PREPARE_ONLY',
                'MODUSTRO_BOOTSTRAP_PREPARED_ARTIFACTS', 'MODUSTRO_CODEGEN_CLEANUP_OUTPUT_FOLDER_BEFORE_GENERATION',
                'MODUSTRO_BOOTSTRAP_VERSION', 'MODUSTRO_BOOTSTRAP_PYTHON_VERSION',
                'MODUSTRO_BOOTSTRAP_SESSION_FINALIZE_SEED'):
        env.pop(key, None)
    return env


def run(command, *, env, cwd):
    subprocess.run([str(x) for x in command], env=env, cwd=cwd, check=True)


def execute(batches, available, repositories, work, upload, governance=None):
    env = clean_environment()
    env.update(MODUSTRO_BOOTSTRAP_DEPENDENCY_MODE='source',
               MODUSTRO_BOOTSTRAP_SOURCE_PREREQUISITES_READY='1',
               MODUSTRO_BOOTSTRAP_SOURCE_GROUPS=','.join(sorted({a.group for a in available.values()})),
               MODUSTRO_BOOTSTRAP_SOURCE_REPOSITORIES=os.pathsep.join(map(str, sorted(
                   {a.repository for a in available.values()}))),
               PYTHONDONTWRITEBYTECODE='1', ALGITES_PYTHON_EXECUTABLE=os.environ.get('ALGITES_PYTHON_EXECUTABLE', sys.executable))
    for program in graph.compiler_bootstraps(available):
        env['MODUSTRO_BOOTSTRAP_SDO_TOOL_VERSION'] = program.cli.version
    final_manifests = []
    candidates = []
    selfhosting = load_module(HERE / 'selfhosting.py', 'modustro_session_selfhosting')
    seed_ids = {i for batch in batches if batch.seed for i in batch.artifacts}
    for number, batch in enumerate(batches, 1):
        output = work / f'{number:03d}-{batch.repository.name}'
        output.mkdir()
        args = dict(env, MODUSTRO_BOOTSTRAP_OUTPUT_DIR=str(output),
                    MODUSTRO_BOOTSTRAP_SESSION_ARTIFACT_PATHS=json.dumps([
                        available[i].relative.as_posix() for i in batch.artifacts]))
        bootstrap = batch.repository / 'devops/bootstrap'
        if not batch.seed and len(batch.artifacts) == 1 and batch.artifacts[0] in seed_ids:
            args['MODUSTRO_BOOTSTRAP_SESSION_FINALIZE_SEED'] = batch.artifacts[0]
        if batch.seed:
            args['MODUSTRO_BOOTSTRAP_SDO_ABI_SEED'] = '1'
            run([sys.executable, bootstrap / 'selfhosting.py', 'phase', '--repository', batch.repository,
                 '--root', batch.repository / available[batch.artifacts[0]].relative, '--phase', 'check-seed'],
                env=args, cwd=batch.repository)
        print(f'=== Session build {number}/{len(batches)}: {batch.repository.name}; '
              f'{len(batch.artifacts)} artifact(s); {"seed" if batch.seed else "final"} ===', flush=True)
        run(['bash', bootstrap / 'bootstrap.sh', '--prepare-only'], env=args, cwd=batch.repository)
        if not batch.seed:
            final_manifests.append((batch, output))
            # Capture only successful final builds, never ABI seed batches.
            for identifier in batch.artifacts:
                artifact = available[identifier]
                for source, target in selfhosting.snapshots(batch.repository,
                        batch.repository / artifact.relative, selection=[artifact.relative.as_posix()]):
                    candidates.append((source, target, selfhosting.tree_digest(source)))
    verification = load_module(HERE / 'workspace-verification.py', 'modustro_session_verification')
    verification.verify(final_manifests, available, work, env)
    # Preserve governance's existing standalone plugin bootstrap as an
    # explicitly selected independent compatibility stage, not a new adapter.
    if governance is not None:
        run(['bash', governance / 'devops/build/modustro/builder/builder-bootstrap.sh',
             '--upload' if upload else '--prepare-only'],
            env=dict(env, MODUSTRO_BOOTSTRAP_SOURCE_PREPARED='1'), cwd=governance)
    if upload:
        # Use exact final manifests from this session, never a guessed latest wheel.
        for repo in repositories:
            output = work / ('upload-' + repo.name)
            output.mkdir()
            for name in ('packages.tsv', 'python-packages.tsv'):
                (output / name).write_text(''.join((folder / name).read_text()
                    for batch, folder in final_manifests if batch.repository == repo), encoding='utf-8')
            settings = load_module(repo / 'devops/bootstrap/bootstrap-config.py', 'modustro_session_config').settings(repo)
            run(['algites-cloudsmith', '--session', '--', 'bash', repo / 'devops/bootstrap/upload-cloudsmith.sh',
                 env.get('MODUSTRO_BOOTSTRAP_JAVA_CLOUDSMITH_REPO', settings['Publication.Maven']),
                 output / 'packages.tsv',
                 env.get('MODUSTRO_BOOTSTRAP_PYTHON_CLOUDSMITH_REPO', settings['Publication.Python']),
                 output / 'python-packages.tsv'], env=env, cwd=repo)

    # Commit once, after all verification and other fallible session stages.
    selfhosting.promote_verified(candidates)


@contextmanager
def session_lock():
    # Concurrent sessions must not overwrite identical Maven snapshot coordinates
    # or reuse the same local Python package repository mid-verification.
    home = Path(os.environ.get('MODUSTRO_HOME') or Path.home() / '.modustro').expanduser()
    stores = {Path(os.environ.get('MODUSTRO_LOCAL_MAVEN_REPOSITORY') or home / 'artifact-repos/java/maven').resolve(),
              Path(os.environ.get('MODUSTRO_LOCAL_PYTHON_REPOSITORY') or home / 'artifact-repos/python').resolve()}
    with ExitStack() as stack:
        for store in sorted(stores):
            store.mkdir(parents=True, exist_ok=True)
            lock = stack.enter_context((store / '.workspace-bootstrap.lock').open('a+b'))
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', action='append', type=Path, required=True)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--plan-only', action='store_true')
    action.add_argument('--prepare-only', action='store_true')
    action.add_argument('--upload', action='store_true')
    parser.add_argument('--governance', type=Path, help='Additionally invoke the existing governance Builder bootstrap unchanged')
    parser.add_argument('--work-directory', type=Path, help='Parent for a fresh, non-reusable session directory')
    args = parser.parse_args()
    repositories = list(dict.fromkeys(p.resolve(strict=True) for p in args.repo))
    # Source siblings are candidates, not implicit remote publication targets.
    candidates = sorted(set(repositories).union(*(graph.checkouts(repo) for repo in repositories)))
    candidates = [p for p in candidates if (p / 'devops/bootstrap/bootstrap.sh').is_file()]
    available = graph.catalog(candidates)
    batches = plan(repositories, available)
    print_plan(batches, available)
    if args.governance:
        print(f'Legacy governance stage: {args.governance.resolve()} (unchanged)')
    if args.plan_only:
        return
    parent = args.work_directory or repositories[0] / 'build/run/workspace-bootstrap'
    parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix='session-', dir=parent.resolve()))
    print(f'Session work: {work}', flush=True)
    with session_lock():
        execute(batches, available, repositories, work, args.upload,
                args.governance.resolve(strict=True) if args.governance else None)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f'Bootstrap session failed: {error}', file=sys.stderr)
        raise SystemExit(2) from error
