package eu.algites.lib.security.credentials.store.impl.macos;

import com.sun.jna.Memory;
import com.sun.jna.Pointer;
import com.sun.jna.ptr.IntByReference;
import com.sun.jna.ptr.PointerByReference;
import eu.algites.lib.security.credentials.core.AInCredentialStoreAvailabilityStatus;
import eu.algites.lib.security.credentials.core.AIxCredentialException;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;
import org.testng.Assert;
import org.testng.annotations.DataProvider;
import org.testng.annotations.Test;

/** Keychain API boundary tests that run without macOS or access to a user's keychain. */
public final class AItcMacCredentialStoreTest {
    @DataProvider(name = "binaryValues")
    public Object[][] binaryValues() {
        return new Object[][] {{new byte[0]}, {new byte[] {0, (byte) 255, (byte) 128, 65, 0}}};
    }

    @Test(dataProvider = "binaryValues")
    public void binaryCreateUpdateReadAndDeleteReleaseNativeObjects(byte[] aValue) {
        var locApi = new AIcFakeApi();
        var locStore = new AIcMacCredentialStore("Darwin", () -> locApi, () -> locApi);
        String locKey = "secret/příliš";
        Assert.assertEquals(locStore.getId(), "macos-keychain");
        Assert.assertEquals(locStore.getPriority(), 100);
        Assert.assertTrue(locStore.read(locKey).isEmpty());
        locStore.write(locKey, new byte[] {42});
        locStore.write(locKey, aValue);
        Assert.assertEquals(locStore.read(locKey).orElseThrow(), aValue);
        Assert.assertEquals(locApi.freed, 2); // previous update value and returned read value
        Assert.assertEquals(locApi.released, 1);
        locStore.delete(locKey);
        locStore.delete(locKey);
        Assert.assertEquals(locApi.released, 2);
        Assert.assertTrue(locStore.read(locKey).isEmpty());
    }

    @Test
    public void updateFailureScrubsBufferAndReleasesItem() {
        var locApi = new AIcFakeApi();
        var locStore = new AIcMacCredentialStore("Mac OS X", () -> locApi, () -> locApi);
        locStore.write("secret/test", new byte[] {42});
        locApi.writeStatus = -25293;
        var locError = Assert.expectThrows(AIxCredentialException.class,
                () -> locStore.write("secret/test", new byte[] {1, 2, 3}));
        Assert.assertTrue(locError.getMessage().contains("OSStatus -25293"));
        Assert.assertEquals(locApi.writeBuffer.getByteArray(0, 3), new byte[3]);
        Assert.assertEquals(locApi.released, 1);
        Assert.assertEquals(locApi.values.get("secret/test"), new byte[] {42});
    }

    @Test
    public void foreignPlatformDoesNotLoadSecurityFramework() {
        var locStore = new AIcMacCredentialStore("Linux", () -> {
            throw new AssertionError("Security framework must not load on Linux");
        }, () -> { throw new AssertionError("CoreFoundation must not load on Linux"); });
        Assert.assertEquals(locStore.getAvailability().getStatus(), AInCredentialStoreAvailabilityStatus.UNSUPPORTED_PLATFORM);
        Assert.expectThrows(AIxCredentialException.class, () -> locStore.read("secret/test"));
    }

    private static final class AIcFakeApi
            implements AIcMacCredentialStore.AIiSecurity, AIcMacCredentialStore.AIiCoreFoundation {
        private final Map<String, byte[]> values = new HashMap<>();
        private String selected;
        private int writeStatus;
        private int freed;
        private int released;
        private Pointer writeBuffer;
        private Memory readBuffer;

        @Override public int SecKeychainFindGenericPassword(Pointer aKeychain, int aServiceLength,
                byte[] aService, int aAccountLength, byte[] aAccount, IntByReference aLength,
                PointerByReference aData, PointerByReference aItem) {
            Assert.assertNull(aKeychain);
            Assert.assertEquals(new String(aService, StandardCharsets.UTF_8), "eu.algites.credentials");
            Assert.assertEquals(aServiceLength, aService.length);
            Assert.assertEquals(aAccountLength, aAccount.length);
            selected = new String(aAccount, StandardCharsets.UTF_8);
            byte[] locValue = values.get(selected);
            if (locValue == null) return -25300;
            if (aLength != null) {
                readBuffer = new Memory(Math.max(1, locValue.length));
                if (locValue.length > 0) readBuffer.write(0, locValue, 0, locValue.length);
                aLength.setValue(locValue.length);
                aData.setValue(readBuffer);
            }
            if (aItem != null) aItem.setValue(Pointer.createConstant(123));
            return 0;
        }

        @Override public int SecKeychainAddGenericPassword(Pointer aKeychain, int aServiceLength,
                byte[] aService, int aAccountLength, byte[] aAccount, int aLength,
                Pointer aData, PointerByReference aItem) {
            Assert.assertEquals(new String(aService, StandardCharsets.UTF_8), "eu.algites.credentials");
            writeBuffer = aData;
            if (writeStatus == 0)
                values.put(new String(aAccount, StandardCharsets.UTF_8), aData.getByteArray(0, aLength));
            return writeStatus;
        }

        @Override public int SecKeychainItemModifyAttributesAndData(Pointer aItem, Pointer aAttributes,
                int aLength, Pointer aData) {
            Assert.assertEquals(Pointer.nativeValue(aItem), 123L);
            Assert.assertNull(aAttributes);
            writeBuffer = aData;
            if (writeStatus == 0) values.put(selected, aData.getByteArray(0, aLength));
            return writeStatus;
        }

        @Override public int SecKeychainItemDelete(Pointer aItem) {
            Assert.assertEquals(Pointer.nativeValue(aItem), 123L);
            values.remove(selected);
            return 0;
        }

        @Override public int SecKeychainItemFreeContent(Pointer aAttributes, Pointer aData) {
            Assert.assertNull(aAttributes);
            Assert.assertEquals(aData, readBuffer);
            readBuffer.clear();
            freed++;
            return 0;
        }

        @Override public void CFRelease(Pointer aObject) {
            Assert.assertEquals(Pointer.nativeValue(aObject), 123L);
            released++;
        }
    }
}
