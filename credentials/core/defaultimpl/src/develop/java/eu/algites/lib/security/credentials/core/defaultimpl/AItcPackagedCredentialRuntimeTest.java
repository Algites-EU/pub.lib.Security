package eu.algites.lib.security.credentials.core.defaultimpl;

import java.io.File;
import java.lang.reflect.Method;
import java.net.URL;
import java.net.URLClassLoader;
import java.util.ArrayList;
import java.util.List;
import java.util.ServiceLoader;
import java.util.regex.Pattern;
import org.testng.Assert;
import org.testng.annotations.Test;

/** Counterpart of the two installed-wheel checks: use only packaged dependency JARs. */
public final class AItcPackagedCredentialRuntimeTest {
    private static final String CORE = "eu.algites.lib.security.credentials.core.";

    @Test
    @SuppressWarnings({"rawtypes", "unchecked"})
    public void packagedRuntimeDiscoversProviderAndPreservesBothInputGraphs() throws Exception {
        String locArtifacts = System.getProperty("modustro.test.runtimeArtifacts");
        Assert.assertNotNull(locArtifacts, "The Gradle test task must provide packaged runtime dependencies");
        Assert.assertFalse(locArtifacts.isBlank(), "The aggregate must have packaged runtime dependencies");
        var locUrls = new ArrayList<URL>();
        for (String locPath : locArtifacts.split(Pattern.quote(File.pathSeparator))) {
            var locFile = new File(locPath);
            Assert.assertTrue(locFile.isFile(), "Required runtime JAR is absent: " + locFile);
            Assert.assertTrue(locFile.getName().endsWith(".jar"), "Runtime isolation requires JARs: " + locFile);
            locUrls.add(locFile.toURI().toURL());
        }
        var locOriginalLoader = Thread.currentThread().getContextClassLoader();
        try (var locLoader = new URLClassLoader(locUrls.toArray(URL[]::new), ClassLoader.getPlatformClassLoader())) {
            Thread.currentThread().setContextClassLoader(locLoader);
            Class<?> locContract = locLoader.loadClass("eu.algites.lib.factory.cpdiscovery.AIiCategoryProviderFactory");
            Object locFactory = null;
            for (Object locCandidate : ServiceLoader.load((Class) locContract, locLoader)) {
                if (locCandidate.getClass().getName().equals(CORE
                        + "inheritance.standard.AIcDefaultCredentialProfilesInheritanceResolverFactory"))
                    locFactory = locCandidate;
            }
            Assert.assertNotNull(locFactory, "The packaged inheritance provider's SPI registration is missing");
            Assert.assertTrue(locFactory.getClass().getProtectionDomain().getCodeSource().getLocation()
                    .getPath().endsWith(".jar"), "Provider must come from a built JAR");
            Object locRegistry = locLoader.loadClass("eu.algites.lib.factory.cpdiscovery.AIsCategoryProviderDiscovery")
                    .getMethod("getRegistry").invoke(null);
            Class<?> locResolverFactory = locLoader.loadClass(CORE + "AIiCredentialProfilesInheritanceResolverFactory");
            Assert.assertEquals(call(locRegistry, "getAvailableProviderIds", locResolverFactory, "credential-profiles"),
                    java.util.Set.of("algites-default"));
            Object locResolver = call(locRegistry, "getInstance", locResolverFactory, "credential-profiles", null);
            Assert.assertTrue(locLoader.loadClass(CORE + "AIiCredentialProfilesInheritanceResolver").isInstance(locResolver));
            Object locBase = profiles(locLoader, "base");
            Object locOverriding = profiles(locLoader, "override");
            Object locResult = call(locResolver, "resolve", locBase, locOverriding);
            Assert.assertNotSame(locResult, locBase);
            Assert.assertNotSame(locResult, locOverriding);
            Assert.assertEquals(call(call(firstEntry(locResult), "getChoice"), "getStringValue"), "override");
            call(firstEntry(locResult), "setName", "EffectiveUsername");
            Assert.assertEquals(call(firstEntry(locBase), "getName"), "Username");
            Assert.assertEquals(call(firstEntry(locOverriding), "getName"), "Username");
            Assert.assertEquals(call(call(firstEntry(locBase), "getChoice"), "getStringValue"), "base");
            Assert.assertEquals(call(call(firstEntry(locOverriding), "getChoice"), "getStringValue"), "override");
        } finally {
            Thread.currentThread().setContextClassLoader(locOriginalLoader);
        }
    }

    @SuppressWarnings("unchecked")
    private static Object profiles(ClassLoader aLoader, String aText) throws Exception {
        Object locProfiles = aLoader.loadClass(CORE + "impl.AIcgdCredentialProfiles_1").getConstructor().newInstance();
        Object locProfile = aLoader.loadClass(CORE + "impl.AIcgdCredentialProfileType_1").getConstructor().newInstance();
        call(locProfile, "setId", "publishing");
        call(locProfile, "setType", aLoader.loadClass(CORE + "AIngCredentialType_1").getField("BASIC").get(null));
        Object locConfiguration = aLoader.loadClass(CORE + "impl.AIcgdConfigurationType_1").getConstructor().newInstance();
        Object locEntry = aLoader.loadClass(CORE + "impl.AIcgdConfigurationEntryType_1").getConstructor().newInstance();
        call(locEntry, "setName", "Username");
        Object locChoice = aLoader.loadClass(CORE + "AIigConfigurationValueTypeVariantStringValue1_1")
                .getConstructor(String.class).newInstance(aText);
        call(locEntry, "setChoice", locChoice);
        ((List<Object>) call(locConfiguration, "getEntryList")).add(locEntry);
        call(locProfile, "setConfiguration", locConfiguration);
        ((List<Object>) call(locProfiles, "getProfileList")).add(locProfile);
        return locProfiles;
    }

    private static Object firstEntry(Object aProfiles) throws Exception {
        Object locProfile = ((List<?>) call(aProfiles, "getProfileList")).get(0);
        return ((List<?>) call(call(locProfile, "getConfiguration"), "getEntryList")).get(0);
    }

    private static Object call(Object aTarget, String aName, Object... aArguments) throws Exception {
        for (Method locMethod : aTarget.getClass().getMethods()) {
            if (!locMethod.getName().equals(aName) || locMethod.isBridge()
                    || locMethod.getParameterCount() != aArguments.length) continue;
            boolean locMatches = true;
            for (int locIndex = 0; locIndex < aArguments.length; locIndex++) {
                if (aArguments[locIndex] != null && !locMethod.getParameterTypes()[locIndex].isInstance(aArguments[locIndex]))
                    locMatches = false;
            }
            if (locMatches) return locMethod.invoke(aTarget, aArguments);
        }
        throw new NoSuchMethodException(aTarget.getClass().getName() + "." + aName);
    }
}
