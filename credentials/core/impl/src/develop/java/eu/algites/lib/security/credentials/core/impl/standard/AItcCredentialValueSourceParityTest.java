package eu.algites.lib.security.credentials.core.impl.standard;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.networknt.schema.JsonMetaSchema;
import com.networknt.schema.JsonSchemaFactory;
import com.networknt.schema.SpecVersion;
import eu.algites.lib.security.credentials.core.AInCredentialField;
import eu.algites.lib.security.credentials.core.AInCredentialType;
import eu.algites.lib.security.credentials.core.AInCredentialValueSource;
import eu.algites.lib.security.credentials.core.AIxCredentialException;
import org.testng.Assert;
import org.testng.annotations.Test;

/** Counterparts of the Python canonical ValueSource/legacy migration checks. */
public final class AItcCredentialValueSourceParityTest {
    @Test
    public void externalValidatorAndReaderAcceptCanonicalProfileList() throws Exception {
        var locMapper = new ObjectMapper();
        try (var locInput = getClass().getResourceAsStream(
                "/eu/algites/lib/security/credentials/core/credential-document_1.jsondef.schema.json")) {
            Assert.assertNotNull(locInput);
            var locSchema = locMapper.readTree(locInput);
            var locDialect = JsonMetaSchema.builder(locSchema.path("$schema").asText(), JsonMetaSchema.getV202012()).build();
            var locValidator = JsonSchemaFactory.getInstance(SpecVersion.VersionFlag.V202012,
                    aBuilder -> aBuilder.addMetaSchema(locDialect)).getSchema(locSchema);
            String locPayload = "{\"Profile\":[{\"Id\":\"example\",\"Bearer\":{\"Token\":{" 
                    + "\"Source\":\"secret_content\",\"Value\":\"EXAMPLE_REFERENCE\"}}}]}";
            Assert.assertTrue(locValidator.validate(locMapper.readTree(locPayload)).isEmpty());
            var locReference = new AIcCredentialDocumentReader().readJson(locPayload)
                    .getCredentialValues("example", AInCredentialType.BEARER).orElseThrow().get(AInCredentialField.TOKEN);
            Assert.assertEquals(locReference.getSource(), AInCredentialValueSource.SECRET_CONTENT);
            Assert.assertEquals(locReference.getSource().getChoiceVariant(), "SecretContent");
            Assert.assertEquals(locReference.getValue(), "EXAMPLE_REFERENCE");
        }
    }

    @Test
    public void choiceTagMustAgreeWithSourceDiscriminator() {
        String locPayload = "{\"example\":{\"Bearer\":{\"Token\":{\"DirectValue\":{" 
                + "\"Source\":\"secret_content\",\"Value\":\"EXAMPLE_REFERENCE\"}}}}}";
        Assert.expectThrows(AIxCredentialException.class,
                () -> new AIcCredentialDocumentReader().readJson(locPayload));
    }

    @Test
    public void legacySourceValueRemainsReadable() {
        var locParsed = new AIcCredentialDocumentReader().readJson(
                "{\"example\":{\"Bearer\":{\"Token\":{\"Source\":\"direct_value\",\"Value\":\"x\"}}}}");
        var locReference = locParsed.getCredentialValues("example", AInCredentialType.BEARER)
                .orElseThrow().get(AInCredentialField.TOKEN);
        Assert.assertEquals(locReference.getSource().getChoiceVariant(), "DirectValue");
        Assert.assertEquals(locReference.getValue(), "x");
    }
}
