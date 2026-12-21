"""Exercise the actual bootstrap process boundary and Gradle path resolver."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from generate_sources import _run_codegen_process


def test_python_process_does_not_inherit_product_imports(tmp_path, monkeypatch):
    runtime = tmp_path / 'runtime'
    runtime.mkdir()
    product = tmp_path / 'product'
    product.mkdir()
    (product / 'product_only.py').write_text('raise RuntimeError("product imported")\n')
    (runtime / 'worker.py').write_text(
        'import importlib.util\n'
        'def main(args):\n'
        '    assert importlib.util.find_spec("product_only") is None\n'
        '    return 0\n')
    monkeypatch.setenv('PYTHONPATH', str(product))
    monkeypatch.chdir(product)
    assert _run_codegen_process([str(runtime)], 'worker', []) == 0


def test_gradle_classpath_service_discovery(tmp_path):
    gradle = shutil.which('gradle')
    javac = shutil.which('javac')
    if not gradle or not javac:
        pytest.skip('Gradle and JDK required for the functional classpath test')
    runtime = tmp_path / 'runtime'
    product = tmp_path / 'product'
    runtime.mkdir()
    product.mkdir()
    source = tmp_path / 'Probe.java'
    source.write_text('''import java.util.ServiceLoader;
public class Probe {
 public interface Service {}
 public static class Good implements Service {}
 public static void main(String[] args) throws Exception {
   if (ServiceLoader.load(Service.class).stream().count() != 1)
     throw new AssertionError("Expected exactly the generator provider");
   try { Class.forName("ProductOnly"); throw new AssertionError("Product leaked"); }
   catch (ClassNotFoundException expected) {}
 }
}''')
    subprocess.run([javac, '-d', str(runtime), str(source)], check=True)
    source = tmp_path / 'ProductOnly.java'
    source.write_text('public class ProductOnly {}')
    subprocess.run([javac, '-d', str(product), str(source)], check=True)
    for root, provider in ((runtime, 'Probe$Good'), (product, 'MissingProvider')):
        services = root / 'META-INF/services'
        services.mkdir(parents=True)
        (services / 'Probe$Service').write_text(provider + '\n')
    helper = Path(__file__).resolve().parents[1] / 'sdo-classpaths.gradle'
    (tmp_path / 'settings.gradle').write_text("rootProject.name = 'isolation-test'\n")
    (tmp_path / 'build.gradle').write_text(f'''apply from: '{helper.as_posix()}'
tasks.register('probe', JavaExec) {{
    def resolved = resolveSdoClasspaths(files('runtime'), files('product'))
    assert resolved.contracts.toSet() == ([file('product')] as Set)
    classpath = files(resolved.generator)
    mainClass = 'Probe'
}}
''')
    subprocess.run([gradle, '--offline', '--no-daemon', '-p', str(tmp_path), 'probe'], check=True)


def test_conflicting_modules_are_rejected(tmp_path):
    from generate_sources import _check_module_conflicts
    a, b = tmp_path / 'a', tmp_path / 'b'
    a.mkdir(); b.mkdir()
    (a / 'contract.py').write_text('value = 1\n')
    (b / 'contract.py').write_text('value = 1\n')
    _check_module_conflicts([str(a), str(b)])
    (b / 'contract.py').write_text('value = 2\n')
    with pytest.raises(RuntimeError, match='Conflicting Python module'):
        _check_module_conflicts([str(a), str(b)])


def test_declared_dependency_closure(tmp_path):
    from generate_sources import _dependency_catalog, _closure, _artifact_paths
    repo = tmp_path / 'repo'
    repo.mkdir()
    (repo / 'modustro-source-repository.yml').write_text(
        'SourceRepository: {Id: test}\nGroupId: test\nVersion: {ReleaseLineVersion: 1, Revision: 0}\n')
    for name, dependency in [('root', 'dep'), ('dep', 'leaf'), ('leaf', None), ('unrelated', None)]:
        artifact = repo / name
        source = artifact / 'src/product/python'
        source.mkdir(parents=True)
        (source / (name + '.py')).write_text('value = 1\n')
        descriptor = 'Artifact: {TechnologyKindIds: [python]}\n'
        if dependency:
            descriptor += ('Dependencies:\n- DependencyKind: modustro\n  Items:\n'
                           f'  - ArtifactId: test_{dependency}\n    Usages: [product_api]\n')
        (artifact / 'modustro-artifact.yml').write_text(descriptor)
    graph, catalog = _dependency_catalog(repo)
    selected = _closure(graph, catalog, [catalog['test_root']])
    paths = [path for artifact in selected for path in _artifact_paths(artifact)]
    worker = tmp_path / 'worker'; worker.mkdir()
    (worker / 'probe.py').write_text('import root, dep, leaf, importlib.util\n'
        'def main(args):\n    assert importlib.util.find_spec("unrelated") is None\n    return 0\n')
    assert _run_codegen_process([str(worker), *paths], 'probe', []) == 0
