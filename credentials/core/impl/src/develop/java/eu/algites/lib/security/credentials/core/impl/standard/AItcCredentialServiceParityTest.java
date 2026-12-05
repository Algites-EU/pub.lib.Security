package eu.algites.lib.security.credentials.core.impl.standard;

import com.fasterxml.jackson.databind.ObjectMapper;
import eu.algites.lib.security.credentials.core.AIcCredential;
import eu.algites.lib.security.credentials.core.AIcCredentialProfile;
import eu.algites.lib.security.credentials.core.AIcCredentialStoreAvailability;
import eu.algites.lib.security.credentials.core.AIiCredentialStore;
import eu.algites.lib.security.credentials.core.AInCredentialField;
import eu.algites.lib.security.credentials.core.AInCredentialType;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import org.testng.Assert;
import org.testng.annotations.Test;

/** Counterparts of the Python credential service's canonical persistence checks. */
public final class AItcCredentialServiceParityTest {
    @Test
    public void storingCredentialPreservesCanonicalFieldIds() throws Exception {
        var locStore = new AIcMemoryDocumentStore();
        var locService = new AIcCredentialService(new AIcCredentialStoreProvider(List.of(locStore)));
        try (var locCredential = new AIcCredential(Map.of(
                AInCredentialField.USERNAME, "u".toCharArray(), AInCredentialField.PASSWORD, "p".toCharArray()))) {
            locService.store(new AIcCredentialProfile("example", AInCredentialType.BASIC), locCredential);
        }
        var locMapper = new ObjectMapper();
        Assert.assertEquals(locMapper.readTree(locStore.document), locMapper.readTree(
                "{\"Profile\":[{\"Id\":\"example\",\"Basic\":{"
                + "\"Username\":{\"Source\":\"direct_value\",\"Value\":\"u\"},"
                + "\"Password\":{\"Source\":\"direct_value\",\"Value\":\"p\"}}}]}"));
    }

    @Test
    public void storingDocumentPreservesValueSourceIds() throws Exception {
        var locStore = new AIcMemoryDocumentStore();
        var locService = new AIcCredentialService(new AIcCredentialStoreProvider(List.of(locStore)));
        locService.storeCredentialDocument(("{\"example\":{\"Bearer\":{\"Token\":{" 
                + "\"Source\":\"secret_content\",\"Value\":\"TOKEN_SECRET\"}}}}").toCharArray());
        var locMapper = new ObjectMapper();
        Assert.assertEquals(locMapper.readTree(locStore.document), locMapper.readTree(
                "{\"Profile\":[{\"Id\":\"example\",\"Bearer\":{\"Token\":{" 
                + "\"Source\":\"secret_content\",\"Value\":\"TOKEN_SECRET\"}}}]}"));
    }

    private static final class AIcMemoryDocumentStore implements AIiCredentialStore {
        private byte[] document;
        @Override public String getId() { return "memory"; }
        @Override public int getPriority() { return 100; }
        @Override public AIcCredentialStoreAvailability getAvailability() {
            return AIcCredentialStoreAvailability.available("test memory store");
        }
        @Override public Optional<byte[]> read(String aStorageKey) {
            Assert.assertEquals(aStorageKey, AIcCredentialStoreProvider.CREDENTIAL_DOCUMENT_STORAGE_KEY);
            return Optional.ofNullable(document).map(byte[]::clone);
        }
        @Override public void write(String aStorageKey, byte[] aValue) {
            Assert.assertEquals(aStorageKey, AIcCredentialStoreProvider.CREDENTIAL_DOCUMENT_STORAGE_KEY);
            document = aValue.clone();
        }
        @Override public void delete(String aStorageKey) { document = null; }
    }
}
