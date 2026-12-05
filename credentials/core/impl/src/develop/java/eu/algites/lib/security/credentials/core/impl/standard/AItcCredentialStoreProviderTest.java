package eu.algites.lib.security.credentials.core.impl.standard;

import eu.algites.lib.security.credentials.core.AIcCredentialStoreAvailability;
import eu.algites.lib.security.credentials.core.AIiCredentialStore;
import eu.algites.lib.security.credentials.core.AInCredentialStoreAvailabilityStatus;
import org.testng.Assert;
import org.testng.annotations.Test;

import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

public final class AItcCredentialStoreProviderTest {
    @Test
    public void testUsesHighestPriorityAvailableStoreForUniversalDocument() {
        AIcMemoryStore locLow = new AIcMemoryStore("low", 10, true);
        AIcMemoryStore locHigh = new AIcMemoryStore("high", 20, true);
        AIcCredentialStoreProvider locProvider = new AIcCredentialStoreProvider(List.of(locLow, locHigh));

        byte[] locInput = "{\"profile\":{}}".getBytes(StandardCharsets.UTF_8);
        try {
            locProvider.writeCredentialDocument(locInput);
        } finally {
            Arrays.fill(locInput, (byte) 0);
        }

        Assert.assertFalse(locLow.values.containsKey(AIcCredentialStoreProvider.CREDENTIAL_DOCUMENT_STORAGE_KEY));
        Assert.assertTrue(locHigh.values.containsKey(AIcCredentialStoreProvider.CREDENTIAL_DOCUMENT_STORAGE_KEY));
        Optional<byte[]> locStored = locProvider.readCredentialDocument();
        Assert.assertTrue(locStored.isPresent());
        byte[] locValue = locStored.orElseThrow();
        try {
            Assert.assertEquals(new String(locValue, StandardCharsets.UTF_8), "{\"profile\":{}}");
        } finally {
            Arrays.fill(locValue, (byte) 0);
        }
    }

    @Test
    public void testNamedSecretUsesSeparateNamespace() {
        AIcMemoryStore locStore = new AIcMemoryStore("store", 10, true);
        AIcCredentialStoreProvider locProvider = new AIcCredentialStoreProvider(List.of(locStore));
        byte[] locInput = "secret".getBytes(StandardCharsets.UTF_8);
        try {
            locProvider.writeNamedSecret("PASSWORD_SECRET", locInput);
        } finally {
            Arrays.fill(locInput, (byte) 0);
        }

        Assert.assertTrue(locStore.values.containsKey("secret/PASSWORD_SECRET"));
        Assert.assertFalse(locStore.values.containsKey(AIcCredentialStoreProvider.CREDENTIAL_DOCUMENT_STORAGE_KEY));
    }

    @Test
    public void defaultConstructorDiscoversRegisteredStoreAndExplicitEmptyListDisablesDiscovery() throws Exception {
        var locMetadata = java.nio.file.Files.createTempFile("algites-store-spi-", ".txt");
        java.nio.file.Files.writeString(locMetadata, AIcDiscoveredStore.class.getName() + "\n");
        var locOriginalLoader = Thread.currentThread().getContextClassLoader();
        var locLoader = new ClassLoader(getClass().getClassLoader()) {
            @Override public java.util.Enumeration<java.net.URL> getResources(String aName) throws java.io.IOException {
                if (aName.equals("META-INF/services/" + AIiCredentialStore.class.getName()))
                    return java.util.Collections.enumeration(List.of(locMetadata.toUri().toURL()));
                return super.getResources(aName);
            }
        };
        try {
            Thread.currentThread().setContextClassLoader(locLoader);
            Assert.assertEquals(new AIcCredentialStoreProvider().requireAvailableStore().getId(), "discovered");
            Assert.assertTrue(new AIcCredentialStoreProvider(List.of()).getAvailableStore().isEmpty());
        } finally {
            Thread.currentThread().setContextClassLoader(locOriginalLoader);
            java.nio.file.Files.deleteIfExists(locMetadata);
        }
    }

    public static final class AIcDiscoveredStore implements AIiCredentialStore {
        public AIcDiscoveredStore() { }
        @Override public String getId() { return "discovered"; }
        @Override public int getPriority() { return 100; }
        @Override public AIcCredentialStoreAvailability getAvailability() {
            return AIcCredentialStoreAvailability.available("test discovery store");
        }
        @Override public Optional<byte[]> read(String aStorageKey) { return Optional.empty(); }
        @Override public void write(String aStorageKey, byte[] aValue) { throw new AssertionError("Unexpected write"); }
        @Override public void delete(String aStorageKey) { throw new AssertionError("Unexpected delete"); }
    }

    private static final class AIcMemoryStore implements AIiCredentialStore {
        private final String id;
        private final int priority;
        private final boolean available;
        private final Map<String, byte[]> values = new HashMap<>();

        private AIcMemoryStore(String aId, int aPriority, boolean aAvailable) {
            id = aId;
            priority = aPriority;
            available = aAvailable;
        }

        @Override
        public String getId() {
            return id;
        }

        @Override
        public int getPriority() {
            return priority;
        }

        @Override
        public AIcCredentialStoreAvailability getAvailability() {
            return available
                ? AIcCredentialStoreAvailability.available("available")
                : new AIcCredentialStoreAvailability(
                    AInCredentialStoreAvailabilityStatus.SERVICE_UNAVAILABLE,
                    "unavailable",
                    List.of("test remediation")
                );
        }

        @Override
        public Optional<byte[]> read(String aStorageKey) {
            byte[] locValue = values.get(aStorageKey);
            return locValue == null ? Optional.empty() : Optional.of(Arrays.copyOf(locValue, locValue.length));
        }

        @Override
        public void write(String aStorageKey, byte[] aValue) {
            values.put(aStorageKey, Arrays.copyOf(aValue, aValue.length));
        }

        @Override
        public void delete(String aStorageKey) {
            byte[] locRemoved = values.remove(aStorageKey);
            if (locRemoved != null) {
                Arrays.fill(locRemoved, (byte) 0);
            }
        }
    }
}
