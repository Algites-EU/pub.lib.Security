"""Default credential-profile inheritance powered by staged generic SDO merge."""
from __future__ import annotations
from typing import TYPE_CHECKING
from eu.algites.lib.security.credentials.core.aii_credential_profiles_inheritance_resolver import AIiCredentialProfilesInheritanceResolver
from eu.algites.lib.data.smartdataobject.aix_sdo_merge_key_conflict_exception import AIxSdoMergeKeyConflictException
from eu.algites.lib.data.smartdataobject.aix_sdo_merge_missing_key_value_exception import AIxSdoMergeMissingKeyValueException
from eu.algites.lib.data.smartdataobject.aii_sdo_merge_policy import (
    AIiSdoMergePolicy, AIngListMergeStrategy_1, AIngValueMergeStrategy_1)

if TYPE_CHECKING:
    from eu.algites.lib.security.credentials.core.impl.aicgd_credential_profiles_1 import AIcgdCredentialProfiles_1


class _CredentialProfilesPolicy(AIiSdoMergePolicy):
    def listStrategy(self, aPath: str, aMapped: bool) -> AIngListMergeStrategy_1:
        if aPath.endswith('EntryList'):
            return AIngListMergeStrategy_1.REPLACE_REFERENCE
        return AIngListMergeStrategy_1.MERGE_ITEMS_MATCHING_KEY_PRESERVE_MISSING if aMapped else AIngListMergeStrategy_1.APPEND_DISTINCT_ITEMS

    def valueStrategy(self, aPath: str) -> AIngValueMergeStrategy_1:
        from eu.algites.lib.data.smartdataobject.aii_sdo_merge_policy import AIngValueMergeStrategy_1
        return (AIngValueMergeStrategy_1.REPLACE_VALUE if aPath.endswith('.Configuration')
                else AIngValueMergeStrategy_1.MERGE_VALUE)

    def mergeKeyId(self, aPath: str) -> str | None:
        if aPath == 'ProfileList':
            return 'UniqueProfileId'
        if aPath.endswith('EntryList'):
            return 'ConfigurationEntryByName'
        return None

    def matchedItemValueStrategy(self, aPath: str) -> AIngValueMergeStrategy_1:
        return (AIngValueMergeStrategy_1.REPLACE_VALUE if aPath.endswith('EntryList')
                else AIngValueMergeStrategy_1.MERGE_VALUE)


_POLICY = _CredentialProfilesPolicy()


class AIcDefaultCredentialProfilesInheritanceResolver(AIiCredentialProfilesInheritanceResolver):
    """Independent result, profile Type replacement, whole Entry replacement."""
    def resolve(self, aProfilesToBeOverridden: AIcgdCredentialProfiles_1,
                aOverridingProfiles: AIcgdCredentialProfiles_1) -> AIcgdCredentialProfiles_1:
        """Apply aOverridingProfiles to aProfilesToBeOverridden, preserving both inputs."""
        if aProfilesToBeOverridden is None:
            raise ValueError('aProfilesToBeOverridden is required')
        if aOverridingProfiles is None:
            raise ValueError('aOverridingProfiles is required')
        locResult = aProfilesToBeOverridden.deepClone()
        for locInherited in locResult.getProfileList():
            _validate_entry_names(locInherited.getConfiguration(), locInherited.getId())
        locLayer = aOverridingProfiles.deepClone()
        for locOverride in locLayer.getProfileList():
            locIdent = locOverride.getId()
            if locIdent is None:
                raise AIxSdoMergeMissingKeyValueException('ProfileList', 'Id', 'Credential profile Id is required')
            _validate_entry_names(locOverride.getConfiguration(), locIdent)
            locExisting = next((locP for locP in locResult.getProfileList() if locP.getId() == locIdent), None)
            if locExisting is None:
                continue
            if locOverride._isPresent_Type() and locExisting.getType() != locOverride.getType():
                locResult.getProfileList().remove(locExisting)
            elif (locOverride._isPresent_Configuration() and locOverride.getConfiguration() is not None
                  and locExisting.getConfiguration() is not None):
                locConf = locExisting.getConfiguration().deepClone()
                _merge_entries_by_name(locConf, locOverride.getConfiguration(), locIdent)
                locOverride.setConfiguration(locConf)
        locResult.mergeReferencesFrom(locLayer, _POLICY)
        return locResult


def _validate_entry_names(aConfig, aProfileId: str) -> None:
    if aConfig is None:
        return
    locNames: set[str] = set()
    for locEntry in aConfig.getEntryList():
        locName = locEntry.getName()
        locPath = f'ProfileList[{aProfileId}].Configuration.EntryList'
        if locName is None:
            raise AIxSdoMergeMissingKeyValueException(locPath, 'Name', 'Missing Configuration Entry.Name')
        if locName in locNames:
            raise AIxSdoMergeKeyConflictException(locPath, 'Name', locName,
                                                  f'duplicate Configuration Entry.Name: {locName}')
        locNames.add(locName)


def _merge_entries_by_name(aTarget, aSource, aProfileId: str) -> None:
    _validate_entry_names(aTarget, aProfileId)
    locItems = aTarget.getEntryList()
    for locIncoming in aSource.getEntryList():
        locIndex = next((locI for locI, locCurrent in enumerate(locItems)
                      if locCurrent.getName() == locIncoming.getName()), None)
        if locIndex is None:
            locItems.append(locIncoming)
        else:
            locItems[locIndex] = locIncoming
