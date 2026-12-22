"""Default Security inheritance: cross-layer identity, Choice replacement, and independence."""
import pytest
from eu.algites.lib.security.credentials.core.impl.aicgd_credential_profiles_1 import AIcgdCredentialProfiles_1
from eu.algites.lib.security.credentials.core.impl.aicgd_credential_profile_type_1 import AIcgdCredentialProfileType_1
from eu.algites.lib.security.credentials.core.impl.aicgd_configuration_type_1 import AIcgdConfigurationType_1
from eu.algites.lib.security.credentials.core.impl.aicgd_configuration_entry_type_1 import AIcgdConfigurationEntryType_1
from eu.algites.lib.security.credentials.core.aing_credential_type_1 import AIngCredentialType_1
from eu.algites.lib.security.credentials.core.aiig_configuration_value_type_variant_string_value1_1 import AIigConfigurationValueTypeVariantStringValue1_1
from eu.algites.lib.security.credentials.core.aiig_configuration_value_type_variant_integer_value2_1 import AIigConfigurationValueTypeVariantIntegerValue2_1
from eu.algites.lib.security.credentials.core.inheritance.standard.aic_default_credential_profiles_inheritance_resolver import AIcDefaultCredentialProfilesInheritanceResolver
from eu.algites.lib.security.credentials.core.inheritance.standard.aic_default_credential_profiles_inheritance_resolver_factory import AIcDefaultCredentialProfilesInheritanceResolverFactory
from eu.algites.lib.security.credentials.core.aii_credential_profiles_inheritance_resolver import AIiCredentialProfilesInheritanceResolver


def profiles(*items):
    value = AIcgdCredentialProfiles_1()
    for item in items:
        value.getProfileList().append(item)
    return value


def entry(name, choice):
    value = AIcgdConfigurationEntryType_1()
    value.setName(name)
    value.setChoice(choice)
    return value


def profile(name, type=None, entries=()):
    value = AIcgdCredentialProfileType_1()
    value.setId(name)
    if type is not None:
        value.setType(type)
    if entries:
        conf = AIcgdConfigurationType_1()
        for item in entries:
            conf.getEntryList().append(item)
        value.setConfiguration(conf)
    return value


def by_id(root, ident):
    return next(x for x in root.getProfileList() if x.getId() == ident)


def by_name(obj, name):
    return next(x for x in obj.getConfiguration().getEntryList() if x.getName() == name)


def test_factory_contract_and_category():
    factory = AIcDefaultCredentialProfilesInheritanceResolverFactory()
    assert factory.__catprov_provider_id__ == 'algites-default'
    assert factory.__catprov_categories__ == ('credential-profiles',)
    assert factory.get_implementation_interface_type() is AIiCredentialProfilesInheritanceResolver
    assert factory.create_instance('credential-profiles', None) is factory.create_instance('credential-profiles', None)
    with pytest.raises(ValueError):
        factory.create_instance('wrong-category', None)


def test_inheritance_across_three_layers_and_detachment():
    base_profiles = profiles(profile('publishing', AIngCredentialType_1.BASIC, [
        entry('Username', AIigConfigurationValueTypeVariantStringValue1_1('root')),
        entry('Timeout', AIigConfigurationValueTypeVariantIntegerValue2_1(42))]),
        profile('untouched', AIngCredentialType_1.BEARER))
    intermediate = profiles(profile('publishing', entries=[
        entry('Username', AIigConfigurationValueTypeVariantStringValue1_1('set'))]))
    overriding_profiles = profiles(profile('publishing', entries=[
        entry('Timeout', AIigConfigurationValueTypeVariantStringValue1_1('new'))]),
        profile('artifact-only', AIngCredentialType_1.API_KEY))
    resolver = AIcDefaultCredentialProfilesInheritanceResolver()
    stage1 = resolver.resolve(base_profiles, intermediate)
    final = resolver.resolve(stage1, overriding_profiles)
    assert {x.getId() for x in final.getProfileList()} == {'publishing', 'untouched', 'artifact-only'}
    publishing = by_id(final, 'publishing')
    assert publishing.getType() is AIngCredentialType_1.BASIC
    assert len(publishing.getConfiguration().getEntryList()) == 2
    assert by_name(publishing, 'Username').getChoice().getStringValue() == 'set'
    assert by_name(publishing, 'Timeout').getChoice().getStringValue() == 'new'
    assert by_name(base_profiles.getProfileList()[0], 'Timeout').getChoice().getIntegerValue() == 42
    assert by_name(stage1.getProfileList()[0], 'Timeout').getChoice().getIntegerValue() == 42
    assert publishing is not base_profiles.getProfileList()[0]
    assert publishing.getConfiguration() is not base_profiles.getProfileList()[0].getConfiguration()
    assert by_id(final, 'artifact-only') is not overriding_profiles.getProfileList()[1]


def test_explicit_type_change_replaces_entire_profile_and_configuration():
    base_profiles = profiles(profile('shared', AIngCredentialType_1.BASIC, [
        entry('Username', AIigConfigurationValueTypeVariantStringValue1_1('secret'))]))
    overriding_profiles = profiles(profile('shared', AIngCredentialType_1.BEARER, [
        entry('Token', AIigConfigurationValueTypeVariantStringValue1_1('replacement'))]))
    result = AIcDefaultCredentialProfilesInheritanceResolver().resolve(base_profiles, overriding_profiles)
    assert result.getProfileList()[0].getType() is AIngCredentialType_1.BEARER
    assert [x.getName() for x in result.getProfileList()[0].getConfiguration().getEntryList()] == ['Token']
    assert by_id(base_profiles, 'shared').getType() is AIngCredentialType_1.BASIC


def test_type_change_without_configuration_drops_base_configuration():
    base_profiles = profiles(profile('shared', AIngCredentialType_1.BASIC, [
        entry('Username', AIigConfigurationValueTypeVariantStringValue1_1('secret'))]))
    overriding_profiles = profiles(profile('shared', AIngCredentialType_1.BEARER))
    result = AIcDefaultCredentialProfilesInheritanceResolver().resolve(base_profiles, overriding_profiles)
    assert by_id(result, 'shared').getConfiguration() is None


def test_absent_overriding_fields_do_not_remove_base_values():
    base_profiles = profiles(profile('one', AIngCredentialType_1.BASIC, [
        entry('X', AIigConfigurationValueTypeVariantStringValue1_1('A'))]))
    overriding_profiles = profiles(profile('one'))
    result = AIcDefaultCredentialProfilesInheritanceResolver().resolve(base_profiles, overriding_profiles)
    assert by_id(result, 'one').getType() is AIngCredentialType_1.BASIC
    assert by_name(by_id(result, 'one'), 'X').getChoice().getStringValue() == 'A'


@pytest.mark.parametrize('missing_argument', ['aProfilesToBeOverridden', 'aOverridingProfiles'])
def test_missing_layer_is_rejected_without_mutating_the_other_layer(missing_argument):
    valid_profiles = profiles(profile('one', AIngCredentialType_1.BASIC))
    arguments = dict(aProfilesToBeOverridden=valid_profiles, aOverridingProfiles=valid_profiles)
    arguments[missing_argument] = None
    with pytest.raises(ValueError, match=missing_argument):
        AIcDefaultCredentialProfilesInheritanceResolver().resolve(**arguments)
    assert len(valid_profiles.getProfileList()) == 1
    assert by_id(valid_profiles, 'one').getType() is AIngCredentialType_1.BASIC


def test_named_overriding_layer_takes_precedence():
    base_profiles = profiles(profile('publishing', AIngCredentialType_1.BASIC, [
        entry('Username', AIigConfigurationValueTypeVariantStringValue1_1('base'))]))
    overriding_profiles = profiles(profile('publishing', entries=[
        entry('Username', AIigConfigurationValueTypeVariantStringValue1_1('override'))]))
    result = AIcDefaultCredentialProfilesInheritanceResolver().resolve(
        aOverridingProfiles=overriding_profiles, aProfilesToBeOverridden=base_profiles)
    assert by_name(by_id(result, 'publishing'), 'Username').getChoice().getStringValue() == 'override'
    # Changes to the result cannot leak into either source layer.
    by_name(by_id(result, 'publishing'), 'Username').setName('EffectiveUsername')
    assert by_name(by_id(base_profiles, 'publishing'), 'Username').getChoice().getStringValue() == 'base'
    assert by_name(by_id(overriding_profiles, 'publishing'), 'Username').getChoice().getStringValue() == 'override'


def test_cpdiscovery_registry_selects_replaceable_default_provider():
    from eu.algites.lib.factory.cpdiscovery.impl.standard.aic_category_provider_registry import AIcCategoryProviderRegistry
    from eu.algites.lib.security.credentials.core.aii_credential_profiles_inheritance_resolver_factory import AIiCredentialProfilesInheritanceResolverFactory
    from eu.algites.lib.factory.cpdiscovery.aix_category_provider_unavailable_exception import AIxCategoryProviderUnavailableException
    registry = AIcCategoryProviderRegistry()
    factory = AIcDefaultCredentialProfilesInheritanceResolverFactory()
    registry.register_factories('security-default', (factory,))
    assert registry.get_available_provider_ids(AIiCredentialProfilesInheritanceResolverFactory,
                                               'credential-profiles') == frozenset({'algites-default'})
    selected = registry.get_instance(AIiCredentialProfilesInheritanceResolverFactory,
                                     'credential-profiles', None)
    assert isinstance(selected, AIiCredentialProfilesInheritanceResolver)
    assert selected is factory.create_instance('credential-profiles', None)
    registry.unregister_factories('security-default')
    with pytest.raises(AIxCategoryProviderUnavailableException):
        registry.get_instance(AIiCredentialProfilesInheritanceResolverFactory, 'credential-profiles', None)


def test_duplicate_entry_name_is_rejected_even_without_generated_index_metadata():
    overriding_profiles = profiles(profile('publishing'))
    conf = AIcgdConfigurationType_1()
    conf.getEntryList().append(entry('Token', AIigConfigurationValueTypeVariantStringValue1_1('first')))
    conf.getEntryList().append(entry('Token', AIigConfigurationValueTypeVariantStringValue1_1('second')))
    overriding_profiles.getProfileList()[0].setConfiguration(conf)
    from eu.algites.lib.data.smartdataobject.aix_sdo_merge_key_conflict_exception import AIxSdoMergeKeyConflictException
    with pytest.raises(AIxSdoMergeKeyConflictException) as error:
        AIcDefaultCredentialProfilesInheritanceResolver().resolve(profiles(), overriding_profiles)
    assert error.value.key_id == 'Name'
    assert error.value.key_value == 'Token'
