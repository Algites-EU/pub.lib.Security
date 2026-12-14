"""Regression tests for the shared bootstrap, independent of Codegen installation."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from generate_sources import _applicable_artifacts, generate
from clean_generated import clean


def _artifact(root, name, seed=True):
    artifact = root / name
    source = artifact / 'src/product'
    (source / 'jsondefs').mkdir(parents=True)
    (source / 'jsondefs/test.json').write_text('{}')
    (artifact / 'modustro-artifact.yml').write_text(
        'Artifact:\n  TechnologyKinds:\n    Items:\n    - TechnologyKind: java\n    - TechnologyKind: python\n')
    if seed:
        (source / 'java.gen.boot').mkdir()
        (source / 'java.gen.boot/Seed.java').write_text('seed')
    return artifact


def test_clean_checkout(tmp_path, monkeypatch):
    monkeypatch.delenv('MODUSTRO_BOOTSTRAP_SESSION_ARTIFACT_PATHS', raising=False)
    artifact = _artifact(tmp_path, 'model')
    _artifact(tmp_path, 'validation', False)
    assert _applicable_artifacts(tmp_path, tmp_path) == {
        (artifact, 'product'): (['java', 'python'], ['jsondefs'])}
    source = artifact / 'src/product'
    assert (source / 'java.gen').is_dir()
    assert (source / 'python.gen').is_dir()
    clean(tmp_path, tmp_path)
    assert (source / 'java.gen.boot/Seed.java').read_text() == 'seed'


def test_session_selection(tmp_path, monkeypatch):
    artifact = _artifact(tmp_path, 'selected')
    other = _artifact(tmp_path, 'other')
    monkeypatch.setenv('MODUSTRO_BOOTSTRAP_SESSION_ARTIFACT_PATHS', json.dumps(['selected']))
    assert set(_applicable_artifacts(tmp_path, tmp_path)) == {(artifact, 'product')}
    assert not (other / 'src/product/java.gen').exists()


def test_missing_seeded_output_fails(tmp_path, monkeypatch):
    import generate_sources as module
    monkeypatch.delenv('MODUSTRO_BOOTSTRAP_SESSION_ARTIFACT_PATHS', raising=False)
    _artifact(tmp_path, 'model')
    monkeypatch.setattr(module, '_load_codegen', lambda *args: lambda args: 0)
    monkeypatch.setattr(module, '_native_settings_owner', lambda *args: tmp_path)
    monkeypatch.setattr(module, '_qualified_defs_arguments', lambda *args: [])
    with pytest.raises(RuntimeError, match='seeded output'):
        generate(tmp_path, tmp_path, tmp_path / 'output')


def test_sdo_discovery_after_clean_generation(tmp_path, monkeypatch):
    from generate_sources import _sdo_python_artifacts
    monkeypatch.delenv('MODUSTRO_BOOTSTRAP_SESSION_ARTIFACT_PATHS', raising=False)
    locArtifact = _artifact(tmp_path, 'model')
    locGenerated = locArtifact / 'src/product/python.gen'
    locGenerated.mkdir()
    assert not _sdo_python_artifacts(tmp_path, tmp_path)
    (locGenerated / 'contract.py').write_text('@AIcdDataObject()\nclass Contract(AIiDataObject): pass\n')
    assert _sdo_python_artifacts(tmp_path, tmp_path)
    (locGenerated / 'contract.py').unlink()
    (locGenerated / 'mutable.py').write_text('"""Generated mutable contract for Contract"""\n@AIcdDataObject()\nclass Mutable(Contract): pass\n')
    assert not _sdo_python_artifacts(tmp_path, tmp_path)
