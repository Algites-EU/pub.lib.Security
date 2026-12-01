"""Technology-scoped configuration staging for Java and Python distributions."""
from __future__ import annotations
import importlib.util
import subprocess
import sys
import zipfile
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _bootstrap():
    path = ROOT / 'devops/bootstrap/prepare.py'
    spec = importlib.util.spec_from_file_location('scoped_bootstrap', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tree(tmp_path):
    artifact = tmp_path / 'demo'
    files = {
        'src/product/python/eu/example/__init__.py': 'VALUE = 1\n',
        'src/product/config/eu/example/shared.properties': 'shared=yes\n',
        'src/product/config.java/META-INF/services/com.example.Service': 'com.example.Factory\n',
        'src/product/config.python/eu/example/python.properties': 'python=yes\n',
        'src/develop/config/eu/example/test-shared.properties': 'test=yes\n',
        'src/develop/config.java/META-INF/services/com.example.TestService': 'java=test\n',
        'src/develop/config.python/eu/example/test-python.properties': 'python=test\n',
    }
    for name, content in files.items():
        file = artifact / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content)
    return artifact


def test_resource_root_selection_is_technology_scoped(tmp_path):
    module = _bootstrap()
    artifact = _tree(tmp_path)
    assert set(module.product_resource_dirs(artifact, 'java')) == {
        'src/product/config', 'src/product/config.java'}
    assert set(module.product_resource_dirs(artifact, 'python')) == {
        'src/product/config', 'src/product/config.python'}
    assert set(module.develop_resource_dirs(artifact, 'java')) == {
        'src/develop/config', 'src/develop/config.java'}
    assert set(module.develop_resource_dirs(artifact, 'python')) == {
        'src/develop/config', 'src/develop/config.python'}
    for scope in ('product', 'develop'):
        with pytest.raises(ValueError):
            module.source_config_dirs(artifact, scope, 'unsupported')


def test_generated_gradle_has_product_and_develop_sets(tmp_path):
    module = _bootstrap()
    artifact = _tree(tmp_path)
    record = dict(path='demo', artifactId='demo', groupId='eu.example', java=True,
                  dependencies=[], resourceDirs=module.product_resource_dirs(artifact, 'java'),
                  developResourceDirs=module.develop_resource_dirs(artifact, 'java'),
                  javaGeneratedCompletionPatterns=[])
    module.stage_gradle(tmp_path, tmp_path / 'out', [record], '1.1-SNAPSHOT')
    gradle = (tmp_path / 'out/gradle/build.gradle').read_text()
    assert 'resources.srcDirs = config.resourceDirs' in gradle
    assert 'resources.srcDirs = config.developResourceDirs' in gradle
    assert "java.srcDirs = ['src/develop/java', 'src/develop/java.extgen', 'src/develop/java.gen']" in gradle
    assert 'tasks.withType(Test).configureEach { useTestNG() }' in gradle


def test_staged_python_wheel_and_sdist_exclude_java_and_develop(tmp_path, monkeypatch):
    module = _bootstrap()
    artifact = _tree(tmp_path)
    monkeypatch.setenv('MODUSTRO_BOOTSTRAP_REPOSITORY', str(tmp_path))
    record = dict(path='demo', artifactId='eu.example.demo', pythonName='eu-example-demo',
                  pythonRequires='>=3.11', description='Test scoped config', pythonDependencies=[])
    project = module.stage_one_python(tmp_path, tmp_path / 'out', record, '1.1.dev20261120')
    source = project / 'src'
    assert (source / 'eu/example/shared.properties').exists()
    assert (source / 'eu/example/python.properties').exists()
    assert not (source / 'META-INF').exists()
    assert not list(source.rglob('test-*.properties'))
    dist = tmp_path / 'dist'
    dist.mkdir()
    script = 'import setuptools.build_meta as b; b.build_sdist(' + repr(str(dist)) + '); b.build_wheel(' + repr(str(dist)) + ')'
    process = subprocess.run([sys.executable, '-c', script], cwd=project,
                             capture_output=True, text=True)
    assert process.returncode == 0, process.stdout[-2000:] + process.stderr[-2000:]
    wheel, = dist.glob('*.whl')
    sdist, = dist.glob('*.tar.gz')
    module.verify_python_distribution(record, '1.1.dev20261120', wheel, sdist, source)
    with zipfile.ZipFile(wheel) as archive:
        contents = archive.namelist()
        assert 'eu/example/shared.properties' in contents
        assert 'eu/example/python.properties' in contents
        assert not any('META-INF/services' in name for name in contents)
        assert not any('test-shared' in name or 'test-python' in name for name in contents)
