package eu.algites.lib.security.credentials.core;

import eu.algites.lib.data.dataobject.jsondefs.AIaDataObjectJsonSchema;
import eu.algites.lib.data.dataobject.xmldefs.AIaDataObjectXmlSchema;
import eu.algites.lib.data.dataobject.yamldefs.AIaDataObjectYamlSchema;
import eu.algites.lib.data.smartdataobject.impl.common.AIcSmartDataObjectProxy;
import eu.algites.lib.security.credentials.core.impl.AIcgdCredentialProfiles_1;
import org.testng.Assert;
import org.testng.annotations.Test;

/** Verifies the generated model against the actual schema-annotation and SDO APIs. */
public final class AItcCredentialProfilesGeneratedApiTest {
    @Test
    public void generatedProfilesExposeSchemaMetadataAndAStableReadOnlyProxy() {
        var locProfiles = new AIcgdCredentialProfiles_1();
        var locType = locProfiles.getClass();
        Assert.assertEquals(locType.getAnnotation(AIaDataObjectJsonSchema.class).schemaId(),
                "eu.algites.lib.security.credentials.core.credential-profiles");
        Assert.assertEquals(locType.getAnnotation(AIaDataObjectYamlSchema.class).schemaVersion(), 1);
        Assert.assertNotNull(locType.getAnnotation(AIaDataObjectXmlSchema.class));
        var locProxy = locProfiles.getReadOnlyProxy();
        Assert.assertTrue(locProxy instanceof AIcSmartDataObjectProxy<?>);
        Assert.assertTrue(locProxy instanceof AIigCredentialProfiles_1);
        Assert.assertSame(locProxy, locProfiles.getReadOnlyProxy());
    }
}
