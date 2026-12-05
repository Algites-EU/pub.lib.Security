"""Regression: native dependency planning follows the consuming technology."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest
import yaml

BOOTSTRAP = Path(__file__).resolve().parents[1]


def planner():
    locSpec = spec_from_file_location('native_prepare', BOOTSTRAP / 'prepare.py')
    locModule = module_from_spec(locSpec)
    locSpec.loader.exec_module(locModule)
    return locModule


def write_descriptor(aPath, aDocument):
    aPath.parent.mkdir(parents=True, exist_ok=True)
    aPath.write_text(yaml.safe_dump(aDocument), encoding='utf-8')


def repository(aRoot, aKinds, aTargetKinds):
    write_descriptor(aRoot / 'modustro-source-repository.yml', {
        'SourceRepository': {'Id': 'example.repo'}, 'GroupId': 'eu.example'})
    for locName, locKinds in [('consumer', aKinds), ('provider', aTargetKinds)]:
        locDocument = {'Artifact': {'TechnologyKinds': {'Items': [
            {'TechnologyKind': locKind} for locKind in locKinds]}}}
        if locName == 'consumer':
            locDocument['Dependencies'] = [{'DependencyKind': 'modustro', 'Items': [
                {'ArtifactId': 'example.repo_provider', 'GroupId': 'eu.example',
                 'Usages': ['product_api', 'develop_implementation']},
                {'ArtifactId': 'external.repo_provider', 'GroupId': 'eu.external',
                 'Usages': ['product_implementation'],
                 'VersionRequirement': {'Exact': '1.0-SNAPSHOT'}}]}]
        write_descriptor(aRoot / locName / 'modustro-artifact.yml', locDocument)
    return aRoot


@pytest.mark.parametrize('kinds', [('python',), ('java',), ('java', 'python')])
def test_native_dependency_plan(tmp_path, kinds):
    locModule = planner()
    locRecords = locModule.module_records(repository(tmp_path, kinds, kinds),
                                          '1.0-SNAPSHOT', '1.0.dev1')
    locConsumer = next(locRecord for locRecord in locRecords if locRecord['path'] == 'consumer')
    if 'java' in kinds:
        assert [(d['kind'], d['configuration']) for d in locConsumer['dependencies']] == [
            ('project', 'testImplementation'), ('project', 'api'), ('external', 'implementation')]
        assert locConsumer['dependencies'][-1]['coordinate'] == 'eu.external:external.repo_provider:1.0-SNAPSHOT'
    else:
        assert locConsumer['dependencies'] == []
    if 'python' in kinds:
        assert locConsumer['pythonDependencies'] == [
            'eu-example-example-repo-provider==1.0.dev1',
            'eu-example-external-repo-provider>=1.0.dev0,<1.0a0']
    else:
        assert locConsumer['pythonDependencies'] == []


@pytest.mark.parametrize('kinds,target,diagnostic', [
    (('java',), ('python',), 'Missing Java dependency'),
    (('java', 'python'), ('python',), 'Missing Java dependency'),
    (('python',), ('java',), 'Invalid Python dependency'),
    (('java', 'python'), ('java',), 'Invalid Python dependency')])
def test_missing_native_variant_remains_an_error(tmp_path, kinds, target, diagnostic):
    with pytest.raises(ValueError, match=diagnostic):
        planner().module_records(repository(tmp_path, kinds, target), '1.0-SNAPSHOT', '1.0.dev1')
