package eu.algites.lib.security.credentials.store.impl.windows;

import com.sun.jna.Memory;
import com.sun.jna.Pointer;
import com.sun.jna.ptr.PointerByReference;
import eu.algites.lib.security.credentials.core.AInCredentialStoreAvailabilityStatus;
import eu.algites.lib.security.credentials.core.AIxCredentialException;
import java.util.HashMap;
import java.util.Map;
import org.testng.Assert;
import org.testng.annotations.DataProvider;
import org.testng.annotations.Test;

/** WinCred boundary tests; no Windows library or user credential store is opened. */
public final class AItcWindowsCredentialStoreTest {
    @DataProvider(name = "binaryValues")
    public Object[][] binaryValues() {
        return new Object[][] {{new byte[0]}, {new byte[] {0, (byte) 255, (byte) 128, 65, 0}}};
    }

    @Test(dataProvider = "binaryValues")
    public void binaryRoundTripReplacementAndIdempotentDelete(byte[] aValue) {
        var locApi = new AIcFakeApi();
        var locStore = new AIcWindowsCredentialStore("Windows 11", () -> locApi, () -> locApi.error);
        Assert.assertEquals(locStore.getId(), "windows-credential-manager");
        Assert.assertEquals(locStore.getPriority(), 100);
        Assert.assertTrue(locStore.read("secret/test").isEmpty());
        locStore.write("secret/test", new byte[] {42});
        locStore.write("secret/test", aValue);
        byte[] locResult = locStore.read("secret/test").orElseThrow();
        Assert.assertEquals(locResult, aValue);
        Assert.assertEquals(locApi.values.get("Algites/credential/secret/test"), aValue);
        Assert.assertEquals(locApi.freed, 1);
        Assert.assertNotSame(locResult, locApi.values.get("Algites/credential/secret/test"));
        locStore.delete("secret/test");
        locStore.delete("secret/test");
        Assert.assertTrue(locStore.read("secret/test").isEmpty());
    }

    @Test
    public void failedWriteScrubsNativeBuffer() {
        var locApi = new AIcFakeApi();
        locApi.failWrite = true;
        locApi.error = 5;
        var locStore = new AIcWindowsCredentialStore("Windows", () -> locApi, () -> locApi.error);
        var locError = Assert.expectThrows(AIxCredentialException.class,
                () -> locStore.write("secret/test", new byte[] {1, 2, 3}));
        Assert.assertTrue(locError.getMessage().contains("error 5"));
        Assert.assertEquals(locApi.writeBuffer.getByteArray(0, 3), new byte[3]);
        Assert.assertTrue(locApi.values.isEmpty());
    }

    @Test
    public void readAndDeleteErrorsAreNotMissingCredentials() {
        var locApi = new AIcFakeApi();
        locApi.error = 5;
        var locStore = new AIcWindowsCredentialStore("Windows", () -> locApi, () -> locApi.error);
        Assert.assertTrue(Assert.expectThrows(AIxCredentialException.class,
                () -> locStore.read("secret/test")).getMessage().contains("CredRead"));
        Assert.assertTrue(Assert.expectThrows(AIxCredentialException.class,
                () -> locStore.delete("secret/test")).getMessage().contains("CredDelete"));
    }

    @Test
    public void foreignPlatformDoesNotLoadAdvapi32() {
        var locStore = new AIcWindowsCredentialStore("Linux", () -> {
            throw new AssertionError("Advapi32 must not be loaded on a foreign platform");
        }, () -> 0);
        Assert.assertEquals(locStore.getAvailability().getStatus(), AInCredentialStoreAvailabilityStatus.UNSUPPORTED_PLATFORM);
        Assert.expectThrows(AIxCredentialException.class, () -> locStore.read("secret/test"));
    }

    private static final class AIcFakeApi implements AIcWindowsCredentialStore.AIiAdvapi32 {
        private final Map<String, byte[]> values = new HashMap<>();
        private int error = 1168;
        private boolean failWrite;
        private int freed;
        private Pointer writeBuffer;
        private Memory readBuffer;
        private AIcWindowsCredentialStore.AIcNativeCredential readCredential;

        @Override public boolean CredRead(String aTargetName, int aType, int aFlags, PointerByReference aCredential) {
            Assert.assertEquals(aType, 1);
            Assert.assertEquals(aFlags, 0);
            byte[] locValue = values.get(aTargetName);
            if (locValue == null) return false;
            readBuffer = new Memory(Math.max(1, locValue.length));
            if (locValue.length > 0) readBuffer.write(0, locValue, 0, locValue.length);
            readCredential = new AIcWindowsCredentialStore.AIcNativeCredential();
            readCredential.CredentialBlobSize = locValue.length;
            readCredential.CredentialBlob = readBuffer;
            readCredential.write();
            aCredential.setValue(readCredential.getPointer());
            return true;
        }

        @Override public boolean CredWrite(AIcWindowsCredentialStore.AIcNativeCredential aCredential, int aFlags) {
            Assert.assertEquals(aCredential.Type, 1);
            Assert.assertEquals(aCredential.Persist, 2);
            Assert.assertEquals(aFlags, 0);
            Assert.assertEquals(aCredential.TargetName, "Algites/credential/" + aCredential.UserName);
            writeBuffer = aCredential.CredentialBlob;
            if (failWrite) return false;
            values.put(aCredential.TargetName, aCredential.CredentialBlob.getByteArray(0, aCredential.CredentialBlobSize));
            return true;
        }

        @Override public boolean CredDelete(String aTargetName, int aType, int aFlags) {
            Assert.assertEquals(aType, 1);
            Assert.assertEquals(aFlags, 0);
            return values.remove(aTargetName) != null;
        }

        @Override public void CredFree(Pointer aCredential) {
            Assert.assertEquals(aCredential, readCredential.getPointer());
            readBuffer.clear();
            freed++;
        }
    }
}
