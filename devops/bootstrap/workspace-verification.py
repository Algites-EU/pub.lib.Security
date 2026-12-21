#!/usr/bin/env python3
"""Gradle verification of finalized session products, with artifact-local pytest.

No production compilation or generation occurs here. Tests see the session's
published Maven products and exact wheel files. Every artifact owns its test
classpath and Python environment; unrelated providers cannot leak between tests.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from email.parser import BytesParser
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import venv
from zipfile import ZipFile

import yaml
from importlib.util import module_from_spec as _bound_module, spec_from_file_location as _bound_spec
_bound_loader = _bound_spec('modustro_bootstrap_version_bounds', Path(__file__).with_name('version_bounds.py'))
_bounds = _bound_module(_bound_loader)
_bound_loader.loader.exec_module(_bounds)
boundary_expression = _bounds.boundary_expression

HERE = Path(__file__).resolve().parent


def gradle_flags(env) -> list[str]:
    """Select daemon and refresh policy without disabling ordinary resolution."""
    daemon = env.get('MODUSTRO_BOOTSTRAP_GRADLE_DAEMON') or '1'
    refresh = env.get('MODUSTRO_BOOTSTRAP_REFRESH_DEPENDENCIES') or '0'
    if daemon not in ('0', '1') or refresh not in ('0', '1'):
        raise ValueError('Gradle daemon and refresh settings must be 0 or 1')
    return (['--daemon' if daemon == '1' else '--no-daemon'] +
            (['--refresh-dependencies'] if refresh == '1' else []))


def normalized(value):
    return re.sub(r'[-_.]+', '-', value).lower()


def wheel_metadata(wheel):
    with ZipFile(wheel) as archive:
        entries = [name for name in archive.namelist() if name.endswith('.dist-info/METADATA')]
        if len(entries) != 1:
            raise ValueError(f'Expected one wheel metadata: {wheel}')
        return BytesParser().parsebytes(archive.read(entries[0]))


def python_plan(record, artifact, wheels, available, names):
    """Resolve the installed-wheel closure using only current session wheels."""
    from packaging.requirements import Requirement
    from packaging.version import Version

    selected = {}
    externals = []
    prefix = record['pythonOwnerPrefix'].removesuffix(normalized(record['artifactId'].split('_', 1)[0]) + '-')
    descriptor = yaml.safe_load((artifact / 'modustro-artifact.yml').read_text())
    pending = [record['pythonName']]
    constraints = []
    for block in descriptor.get('Dependencies') or ():
        for item in block.get('Items') or ():
            if not any(str(u).startswith('develop_') for u in item.get('Usages') or ()):
                continue
            if block.get('DependencyKind') == 'modustro':
                other = available.get(item['ArtifactId'])
                if other is None:
                    raise ValueError(f'Missing test dependency: {item["ArtifactId"]}')
                if 'python' in other.technologies:
                    pending.append(names[other.identifier])
            elif block.get('DependencyKind') == 'python':
                # Native version requirements are interpreted using the same
                # compact descriptor operators as normal build preparation.
                req = item.get('VersionRequirement') or {}
                bounds = []
                if 'Exact' in req:
                    bounds.append('==' + str(req['Exact']))
                else:
                    for key, op in (('Minimum', '>='), ('Maximum', '<' if req.get('MaximumStrict') else '<=')):
                        if req.get(key) is not None:
                            val = boundary_expression(req[key], key)
                            bounds.append(val if val.startswith(('>', '<', '=', '!', '~')) else op + val)
                externals.append(item['ArtifactId'] + ','.join(bounds))
    while pending:
        name = normalized(pending.pop())
        if name in selected:
            continue
        wheel = wheels.get(name)
        if wheel is None:
            raise ValueError(f'Missing current session wheel for {name} (required by {artifact})')
        metadata = wheel_metadata(wheel)
        selected[name] = (wheel, Version(metadata['Version']))
        for value in metadata.get_all('Requires-Dist', []):
            req = Requirement(value)
            if req.marker and not req.marker.evaluate():
                continue
            dependency = normalized(req.name)
            if dependency in wheels or dependency.startswith(prefix) or dependency in names.values():
                if req.url:
                    raise ValueError(f'URL Modustro wheel dependency is unsupported: {req}')
                constraints.append((name, dependency, req.specifier))
                pending.append(dependency)
            else:
                externals.append(str(req))
    for owner, name, specifier in constraints:
        if selected[name][1] not in specifier:
            raise ValueError(f'{owner} requires {name}{specifier}, but session has {selected[name][1]}')
    return {'wheels': [str(path) for path, _ in selected.values()],
            'external': list(dict.fromkeys(['pytest>=8,<10', *externals]))}


def executable(directory):
    return directory / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def clean_python_env():
    env = dict(os.environ)
    env.pop('PYTHONPATH', None)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    env['PYTHONNOUSERSITE'] = '1'
    return env


def prepare_python(config):
    directory = Path(config['environment'])
    venv.create(directory, with_pip=True)
    python = executable(directory)
    env = clean_python_env()
    pip = [str(python), '-m', 'pip', 'install', '--disable-pip-version-check', '--no-input', '--pre']
    # All Modustro wheels are taken from exact manifests. Only third-party
    # requirements are resolved from the normal Python dependency indexes.
    subprocess.run([*pip, *config['pythonPlan']['external']], env=env, check=True)
    subprocess.run([*pip, '--no-deps', *config['pythonPlan']['wheels']], env=env, check=True)
    subprocess.run([str(python), '-m', 'pip', 'check'], env=env, check=True)


def run_python(config):
    python = executable(Path(config['environment']))
    env = clean_python_env()
    env['MODUSTRO_ARTIFACT_DIRECTORY'] = config['directory']
    env['MODUSTRO_PYTHON_TEST_EXECUTABLE'] = str(python)
    env['MODUSTRO_PYTHON_TEST_ENVIRONMENT'] = config['environment']
    env['MYPYPATH'] = os.pathsep.join(config['pythonRoots'])
    if config['pythonResources']:
        env['PYTHONPATH'] = os.pathsep.join(config['pythonResources'])
    subprocess.run([str(python), '-m', 'pytest', '-p', 'no:cacheprovider',
                    '--junitxml', config['report'], *config['pythonRoots']],
                   cwd=config['directory'], env=env, check=True)


# No native main sources in this separate Gradle verification build. Maven
# dependency resolution tests the current published product as consumers see it.
GRADLE = r'''
import groovy.json.JsonSlurper
def manifest = new JsonSlurper().parse(file('verification.json'))
def byName = manifest.collectEntries { [(it.project): it] }
def python = System.getenv('ALGITES_PYTHON_EXECUTABLE') ?: 'python3'
def helper = rootProject.file('workspace-verification.py').absolutePath
def localMaven = System.getenv('MODUSTRO_LOCAL_MAVEN_REPOSITORY') ?:
    new File(System.getenv('MODUSTRO_HOME') ?: new File(System.getProperty('user.home'), '.modustro').path,
             'artifact-repos/java/maven')
subprojects { project ->
    def config = byName[project.name]
    apply plugin: 'base'
    if (config.java) {
        apply plugin: 'java'
        tasks.withType(JavaCompile).configureEach { options.release = Integer.parseInt(System.getenv('MODUSTRO_BOOTSTRAP_JAVA_RELEASE') ?: '17') }
        repositories {
            exclusiveContent {
                forRepository { maven { url = uri(localMaven) } }
                filter { (System.getenv('MODUSTRO_BOOTSTRAP_SOURCE_GROUPS') ?: '').split(',').findAll { it }.each { includeGroup(it) } }
            }
            mavenCentral()
        }
        sourceSets {
            main { java.srcDirs = []; resources.srcDirs = [] }
            test { java.srcDirs = config.javaRoots; resources.srcDirs = config.javaResources }
        }
        dependencies {
            testImplementation config.gav
            testImplementation 'org.testng:testng:7.10.2'
            config.javaDependencies.each { dependency -> add(dependency.configuration, dependency.coordinate) }
        }
        def productRuntime = configurations.detachedConfiguration(*config.productRuntime.collect { dependencies.create(it) })
        tasks.named('test', Test).configure {
            useTestNG()
            doFirst {
                systemProperty 'modustro.test.apiDependencies', config.productApi.join(',')
                systemProperty 'modustro.test.runtimeDependencies', config.productRuntimeNames.join(',')
                systemProperty 'modustro.test.runtimeArtifacts', productRuntime.files.collect { it.absolutePath }.sort().join(File.pathSeparator)
            }
            workingDir config.directory
            environment 'MODUSTRO_ARTIFACT_DIRECTORY', config.directory
            environment 'PYTHONDONTWRITEBYTECODE', '1'
            environment 'PYTHONPATH', ''
            if (config.pythonPlan != null) {
                environment 'MODUSTRO_PYTHON_TEST_EXECUTABLE', config.pythonExecutable
                environment 'MODUSTRO_PYTHON_TEST_ENVIRONMENT', config.environment
                environment 'ALGITES_PYTHON_EXECUTABLE', config.pythonExecutable
                environment 'PATH', new File(config.pythonExecutable).parent + File.pathSeparator + System.getenv('PATH')
            }
        }
    }
    if (config.pythonPlan != null) {
        def setup = tasks.register('prepareModustroPythonTestEnvironment', Exec) {
            group = 'verification'
            commandLine python, helper, 'prepare', config.configFile
        }
        if (config.java) tasks.named('test').configure { dependsOn setup }
        if (config.pytest) {
            def verifyPython = tasks.register('testModustroPython', Exec) {
                group = 'verification'
                dependsOn setup
                commandLine python, helper, 'test', config.configFile
            }
            tasks.named('check').configure { dependsOn verifyPython }
        }
    }
}
'''


def verify(final_manifests, available, work, env):
    """Create one Gradle test build per repository using only final manifests."""
    records = {}
    wheels = {}
    names = {}
    for batch, output in final_manifests:
        native = Path((output / 'native-build-root.txt').read_text().strip())
        batch_records = json.loads((native / 'artifacts.json').read_text())
        if {r['artifactId'] for r in batch_records} != set(batch.artifacts):
            raise ValueError(f'Final manifest does not match selected batch: {output}')
        for record in batch_records:
            identifier = record['artifactId']
            if identifier in records:
                raise ValueError(f'Duplicate final artifact: {identifier}')
            records[identifier] = record
            names[identifier] = normalized(record['pythonName'])
        for line in (output / 'python-packages.tsv').read_text().splitlines():
            wheel, _ = map(Path, line.split('\t'))
            name = normalized(wheel_metadata(wheel)['Name'])
            if name in wheels:
                raise ValueError(f'Duplicate final wheel: {name}')
            wheels[name] = wheel
    by_repo = defaultdict(list)
    for identifier, record in sorted(records.items()):
        owner = available[identifier]
        root = owner.repository / owner.relative
        java_roots = [root / 'src/develop' / name for name in ('java', 'java.gen', 'java.extgen')]
        python_roots = [root / 'src/develop' / name for name in ('python', 'python.gen', 'python.extgen')]
        python_roots = [p for p in python_roots if p.is_dir() and any(p.rglob('*.py'))]
        java = record['java'] and any(r.is_dir() and any(r.rglob('*.java')) for r in java_roots)
        pytest = record['python'] and any(any(p.name.startswith('test_') or p.name.endswith('_test.py')
                                       for p in r.rglob('*.py')) for r in python_roots)
        if not java and not pytest:
            continue
        module = f'verify{len(by_repo[owner.repository])+1:03d}'
        test_root = work / 'verification' / owner.repository.name / module
        test_root.mkdir(parents=True)
        python_directory = test_root / 'venv'
        dep_records = []
        product_api, product_runtime, product_runtime_names = [], [], []
        for dep in record['dependencies']:
            original = config = dep['configuration']
            if config in ('compileOnly', 'compileOnlyApi'):
                config = 'testCompileOnly'
            elif config in ('api', 'implementation'):
                config = 'testImplementation'
            elif config == 'runtimeOnly':
                config = 'testRuntimeOnly'
            elif not config.startswith('test'):
                continue
            if dep['kind'] == 'project':
                target = available[dep['artifactId']]
                coordinate = f'{target.group}:{target.identifier}:{target.version}'
            else:
                coordinate = dep['coordinate']
            dep_records.append({'configuration': config, 'coordinate': coordinate})
            name = coordinate.split(':')[1]
            if original in ('api', 'compileOnlyApi'):
                product_api.append(name)
            if original in ('api', 'implementation', 'runtimeOnly'):
                product_runtime.append(coordinate)
                product_runtime_names.append(name)
        # Python may also be required by a cross-technology Java test with a
        # helper module but without a conventional pytest test filename.
        pyplan = python_plan(record, root, wheels, available, names) if (
            record['python'] and python_roots and (pytest or java)) else None
        python_resources = []
        develop = root / 'src/develop'
        if develop.is_dir():
            python_resources = [str(p) for p in develop.iterdir()
                                if p.is_dir() and p.name in ('config', 'config.python', 'resources')]
        config = dict(project=module, directory=str(root), java=java, pytest=pytest,
                      gav=f'{owner.group}:{identifier}:{owner.version}',
                      javaDependencies=dep_records, productApi=sorted(set(product_api)),
                      productRuntime=sorted(set(product_runtime)), productRuntimeNames=sorted(set(product_runtime_names)), javaRoots=list(map(str, java_roots)),
                      javaResources=[str(root / p) for p in record['developResourceDirs']],
                      pythonRoots=list(map(str, python_roots)), pythonResources=python_resources,
                      pythonPlan=pyplan, environment=str(python_directory),
                      pythonExecutable=str(executable(python_directory)),
                      report=str(test_root / 'python-test-results.xml'),
                      configFile=str(test_root / 'config.json'))
        (test_root / 'config.json').write_text(json.dumps(config, indent=2))
        by_repo[owner.repository].append(config)
    # Plan everything before the first test task. A missing wheel or dependency
    # is a failure, not an excuse to import sources or stale binaries.
    failures = []
    for repo, configs in sorted(by_repo.items()):
        import shutil
        stage = work / 'verification' / repo.name
        (stage / 'settings.gradle').write_text("rootProject.name = 'modustro-session-verification'\n" +
            ''.join(f"include ':{c['project']}'\n" for c in configs))
        (stage / 'build.gradle').write_text(GRADLE)
        (stage / 'verification.json').write_text(json.dumps(configs, indent=2))
        shutil.copy2(Path(__file__), stage / 'workspace-verification.py')
        shutil.copy2(Path(__file__).with_name('version_bounds.py'), stage / 'version_bounds.py')
        gradle = [env['MODUSTRO_GRADLE_EXECUTABLE']] if env.get('MODUSTRO_GRADLE_EXECUTABLE') else [
            'bash', str(repo / 'gradlew')]
        print(f'=== Verify {repo.name}: {sum(c["java"] for c in configs)} TestNG and '
              f'{sum(c["pytest"] for c in configs)} pytest artifacts ===', flush=True)
        result = subprocess.run([*gradle, *gradle_flags(env), '--continue',
                                 '--project-dir', str(stage), 'check'], cwd=repo, env=env)
        if result.returncode:
            failures.append(repo.name)
    if failures:
        raise ValueError('Artifact verification failed in: ' + ', '.join(failures))
    print('Session artifact verification completed.', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'test'))
    parser.add_argument('config', type=Path)
    args = parser.parse_args()
    config = json.loads(args.config.read_text())
    (prepare_python if args.action == 'prepare' else run_python)(config)
