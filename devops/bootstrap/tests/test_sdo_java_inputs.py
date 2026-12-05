"""Regression checks for isolated Java SDO input preparation (requires JDK 17+)."""
from pathlib import Path
import shutil
import subprocess

import pytest

HELPER = Path(__file__).resolve().parents[1] / 'SdoJavaInputs.java'
pytestmark = pytest.mark.skipif(not shutil.which('java') or not shutil.which('javac'), reason='JDK unavailable')


def write_sources(root, sources):
    for name, body in sources.items():
        path = root / (name.replace('.', '/') + '.java')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding='utf-8')
    return sorted(str(p) for p in root.rglob('*.java'))


def run_helper(manual, generated, output, dependencies):
    subprocess.run(['java', str(HELPER), str(manual), str(generated), str(output),
                    str(dependencies), '17'], check=True, capture_output=True, text=True)


def test_prepare_only_read_contracts_not_consumers(tmp_path):
    binary = tmp_path / 'binary'
    binary.mkdir()
    sources = write_sources(tmp_path / 'dependency-src', {
        'eu.algites.lib.data.dataobject.AIiDataObject':
            'package eu.algites.lib.data.dataobject; public interface AIiDataObject {}',
        'eu.algites.lib.data.smartdataobject.AIiSmartDataObject':
            'package eu.algites.lib.data.smartdataobject; public interface AIiSmartDataObject extends eu.algites.lib.data.dataobject.AIiDataObject {}',
        'eu.algites.lib.data.dataobject.xmldefs.AIiXmlDataObjectNamespace':
            'package eu.algites.lib.data.dataobject.xmldefs; public interface AIiXmlDataObjectNamespace extends eu.algites.lib.data.dataobject.AIiDataObject {}',
        'eu.algites.lib.data.dataobject.AIaDataObject':
            'package eu.algites.lib.data.dataobject; public @interface AIaDataObject {}',
        'dependency.Parent':
            'package dependency; public interface Parent<T> extends eu.algites.lib.data.dataobject.AIiDataObject {}',
    })
    subprocess.run(['javac', '--release', '17', '-d', str(binary), *sources], check=True)
    generated = tmp_path / 'java.gen'
    write_sources(generated, {
        'sample.Generated': 'package sample; public interface Generated extends eu.algites.lib.data.dataobject.AIiDataObject {}',
    })
    manual = tmp_path / 'java'
    write_sources(manual, {
        'sample.Read': 'package sample; import dependency.*; public interface Read extends Parent<String> { Helper value(); }',
        'sample.Derived': 'package sample; public interface Derived extends Read, Generated {}',
        'sample.Helper': 'package sample; public record Helper(String value) {}',
        'sample.Mutable': 'package sample; public interface Mutable extends eu.algites.lib.data.smartdataobject.AIiSmartDataObject {}',
        'sample.Namespace': 'package sample; public interface Namespace extends eu.algites.lib.data.dataobject.xmldefs.AIiXmlDataObjectNamespace {}',
        'sample.AnnotatedNamespace': 'package sample; @eu.algites.lib.data.dataobject.AIaDataObject public interface AnnotatedNamespace extends Namespace {}',
        # The central regression: neither a consumer interface nor a concrete
        # consumer is allowed to require a generated SDO before Codegen runs.
        'sample.Resolver': 'package sample; public interface Resolver { MissingSdo resolve(MissingSdo input); }',
        'sample.Consumer': 'package sample; public class Consumer implements Resolver { public MissingSdo resolve(MissingSdo input) { return input; } }',
    })
    output = tmp_path / 'out'
    run_helper(manual, generated, output, binary)
    for name in ['Read', 'Derived', 'Helper', 'Generated', 'AnnotatedNamespace', 'Namespace']:
        assert (output / 'sample' / (name + '.class')).is_file(), name
    for name in ['Mutable', 'Resolver', 'Consumer']:
        assert not (output / 'sample' / (name + '.class')).exists(), name
    # The unannotated namespace is a real source dependency of the annotated
    # contract; the Gradle binary eligibility filter excludes it as an input.


def test_ordinary_interface_without_dataobject_api_does_not_compile(tmp_path):
    manual = tmp_path / 'java'
    write_sources(manual, {'sample.Resolver':
        'package sample; public interface Resolver { MissingSdo resolve(MissingSdo input); }'})
    output = tmp_path / 'out'
    run_helper(manual, tmp_path / 'java.gen', output, tmp_path / 'deps')
    assert not list(output.rglob('*.class'))
