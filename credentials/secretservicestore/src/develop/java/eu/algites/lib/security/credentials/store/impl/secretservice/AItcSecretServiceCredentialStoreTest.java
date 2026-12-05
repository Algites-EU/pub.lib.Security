package eu.algites.lib.security.credentials.store.impl.secretservice;

import de.swiesend.secretservice.functional.interfaces.CollectionInterface;
import de.swiesend.secretservice.functional.interfaces.ServiceInterface;
import eu.algites.lib.security.credentials.core.AInCredentialStoreAvailabilityStatus;
import eu.algites.lib.security.credentials.core.AIxCredentialException;
import java.lang.reflect.Proxy;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.function.Function;
import org.testng.Assert;
import org.testng.annotations.DataProvider;
import org.testng.annotations.Test;

/** Secret Service boundary tests with controlled service/collection objects, never a desktop bus. */
public final class AItcSecretServiceCredentialStoreTest {
    @DataProvider(name = "binaryValues")
    public Object[][] binaryValues() {
        return new Object[][] {{new byte[0]}, {new byte[] {0, (byte) 255, (byte) 128, 65, 0}}};
    }

    @Test(dataProvider = "binaryValues")
    public void binaryRoundTripUsesJavaCompatibleAttributesAndBase64(byte[] aValue) {
        var locFixture = new AIcFixture();
        Assert.assertEquals(locFixture.store.getId(), "freedesktop-secret-service");
        Assert.assertEquals(locFixture.store.getPriority(), 100);
        Assert.assertTrue(locFixture.store.read("secret/test").isEmpty());
        locFixture.store.write("secret/test", new byte[] {42});
        locFixture.store.write("secret/test", aValue);
        Assert.assertEquals(locFixture.items.size(), 1);
        var locItem = locFixture.items.values().iterator().next();
        Assert.assertEquals(locItem.attributes, Map.of("application", "Algites", "storage-key", "secret/test"));
        Assert.assertEquals(locItem.secret, Base64.getEncoder().encodeToString(aValue).toCharArray());
        Assert.assertEquals(locFixture.store.read("secret/test").orElseThrow(), aValue);
        for (int locIndex = 0; locIndex < locFixture.lastWrite.length(); locIndex++)
            Assert.assertEquals(locFixture.lastWrite.charAt(locIndex), '\0');
        locFixture.store.delete("secret/test");
        locFixture.store.delete("secret/test");
        Assert.assertTrue(locFixture.store.read("secret/test").isEmpty());
        Assert.assertEquals(locFixture.closedCollections, 7);
    }

    @Test
    public void invalidBase64IsRejectedAndCollectionIsClosed() {
        var locFixture = new AIcFixture();
        locFixture.store.write("secret/test", new byte[] {42});
        locFixture.items.values().iterator().next().secret = "!!invalid!!".toCharArray();
        var locError = Assert.expectThrows(AIxCredentialException.class,
                () -> locFixture.store.read("secret/test"));
        Assert.assertTrue(locError.getMessage().contains("Base64"));
        Assert.assertEquals(locFixture.closedCollections, 2);
    }

    @Test
    public void missingCollectionIsNotCreatedByReadOrDelete() {
        var locFixture = new AIcFixture();
        locFixture.present = false;
        Assert.assertTrue(locFixture.store.read("secret/test").isEmpty());
        locFixture.store.delete("secret/test");
        Assert.assertEquals(locFixture.created, 0);
        Assert.assertEquals(locFixture.openRequests, List.of(false, false));
        locFixture.store.write("secret/test", new byte[] {42});
        Assert.assertEquals(locFixture.created, 1);
        Assert.assertEquals(locFixture.openRequests, List.of(false, false, true));
    }

    @Test
    public void dismissedUnlockRemainsLockedAndClosesCollection() {
        var locFixture = new AIcFixture();
        locFixture.locked = locFixture.dismissUnlock = true;
        Assert.assertTrue(Assert.expectThrows(AIxCredentialException.class,
                () -> locFixture.store.read("secret/test")).getMessage().contains("remains locked"));
        Assert.assertEquals(locFixture.unlocks, 1);
        Assert.assertEquals(locFixture.closedCollections, 1);
    }

    @Test
    public void availabilityDoesNotOpenOrUnlockCollections() {
        var locFixture = new AIcFixture();
        Assert.assertTrue(locFixture.store.getAvailability().isAvailable());
        Assert.assertTrue(locFixture.openRequests.isEmpty());
        Assert.assertEquals(locFixture.unlocks, 0);
        Assert.assertEquals(locFixture.closedServices, 1);
    }

    @Test
    public void foreignPlatformDoesNotOpenSecretService() {
        var locStore = new AIcSecretServiceCredentialStore("Windows", () -> {
            throw new AssertionError("Session must not be inspected on Windows");
        }, () -> { throw new AssertionError("D-Bus service must not be opened on Windows"); },
                (aLabel, aCreate) -> { throw new AssertionError("Collection must not be opened on Windows"); });
        Assert.assertEquals(locStore.getAvailability().getStatus(), AInCredentialStoreAvailabilityStatus.UNSUPPORTED_PLATFORM);
        Assert.expectThrows(AIxCredentialException.class, () -> locStore.read("secret/test"));
    }

    private static final class AIcItem {
        private final Map<String, String> attributes;
        private char[] secret;
        private AIcItem(Map<String, String> aAttributes, char[] aSecret) {
            attributes = Map.copyOf(aAttributes);
            secret = aSecret;
        }
    }

    private static final class AIcFixture {
        private final Map<String, AIcItem> items = new LinkedHashMap<>();
        private final List<Boolean> openRequests = new ArrayList<>();
        private boolean present = true;
        private boolean locked;
        private boolean dismissUnlock;
        private int created;
        private int closedServices;
        private int closedCollections;
        private int unlocks;
        private int nextId;
        private CharSequence lastWrite;
        private final AIcSecretServiceCredentialStore store;

        private AIcFixture() {
            var locService = (ServiceInterface) Proxy.newProxyInstance(ServiceInterface.class.getClassLoader(),
                    new Class<?>[] {ServiceInterface.class}, (aProxy, aMethod, aArguments) -> {
                        if (aMethod.getName().equals("getProvider")) return "test-provider";
                        if (aMethod.getName().equals("close")) { closedServices++; return null; }
                        throw new AssertionError("Unexpected service operation: " + aMethod.getName());
                    });
            var locCollection = (CollectionInterface) Proxy.newProxyInstance(CollectionInterface.class.getClassLoader(),
                    new Class<?>[] {CollectionInterface.class}, (aProxy, aMethod, aArguments) -> {
                        switch (aMethod.getName()) {
                            case "isLocked": return locked;
                            case "unlockWithUserPermission": unlocks++; locked = dismissUnlock; return !locked;
                            case "close": closedCollections++; return null;
                            case "getItems":
                                var locIds = new ArrayList<String>();
                                items.forEach((aId, aItem) -> {
                                    if (aItem.attributes.equals(aArguments[0])) locIds.add(aId);
                                });
                                return Optional.of(locIds);
                            case "deleteItem": return items.remove((String) aArguments[0]) != null;
                            case "createItem":
                                Assert.assertEquals(aArguments[0], "Algites credential secret/test");
                                lastWrite = (CharSequence) aArguments[1];
                                char[] locSecret = new char[lastWrite.length()];
                                for (int locIndex = 0; locIndex < locSecret.length; locIndex++)
                                    locSecret[locIndex] = lastWrite.charAt(locIndex);
                                @SuppressWarnings("unchecked")
                                var locAttributes = (Map<String, String>) aArguments[2];
                                String locId = "item-" + nextId++;
                                items.put(locId, new AIcItem(locAttributes, locSecret));
                                return Optional.of(locId);
                            case "withSecret":
                                char[] locRead = items.get((String) aArguments[0]).secret.clone();
                                @SuppressWarnings("unchecked")
                                var locReader = (Function<char[], Object>) aArguments[1];
                                try { return Optional.ofNullable(locReader.apply(locRead)); }
                                finally { Arrays.fill(locRead, '\0'); }
                            default: throw new AssertionError("Unexpected collection operation: " + aMethod.getName());
                        }
                    });
            store = new AIcSecretServiceCredentialStore("Linux", () -> true,
                    () -> Optional.of(locService), (aLabel, aCreate) -> {
                        Assert.assertEquals(aLabel, "Algites Credentials");
                        openRequests.add(aCreate);
                        if (!present && aCreate) { present = true; created++; }
                        return present ? Optional.of(locCollection) : Optional.empty();
                    });
        }
    }
}
