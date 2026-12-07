import com.sun.source.tree.*;
import com.sun.source.util.JavacTask;
import javax.tools.*;
import java.io.File;
import java.net.URL;
import java.net.URLClassLoader;
import java.nio.file.*;
import java.util.*;
import java.util.stream.Stream;

/** Isolate handwritten DataObject contracts from unrelated product sources.
 * Invoked by the bootstrap using the JDK source launcher, not a product/test entry point.
 */
public final class SdoJavaInputs {
    private static final String READ = "eu.algites.lib.data.dataobject.AIiDataObject";
    private static final String MUTABLE = "eu.algites.lib.data.smartdataobject.AIiSmartDataObject";
    private static final String XML_NAMESPACE = "eu.algites.lib.data.dataobject.xmldefs.AIiXmlDataObjectNamespace";
    private static final String ANNOTATION = "eu.algites.lib.data.dataobject.AIaDataObject";

    private record Contract(Path file, String name, CompilationUnitTree unit, ClassTree tree) {}

    private static List<Path> javaFiles(Path aRoot) throws Exception {
        if (!Files.isDirectory(aRoot)) return List.of();
        try (Stream<Path> locFiles = Files.walk(aRoot)) {
            return locFiles.filter(Files::isRegularFile).filter(locPath -> locPath.toString().endsWith(".java"))
                    .sorted().toList();
        }
    }

    private static String rawName(Tree aTree) {
        if (aTree instanceof ParameterizedTypeTree locType) return rawName(locType.getType());
        if (aTree instanceof AnnotatedTypeTree locType) return rawName(locType.getUnderlyingType());
        return aTree.toString();
    }

    private final Map<String, Contract> contracts = new LinkedHashMap<>();
    private final URLClassLoader loader;
    private final Map<String, Optional<Class<?>>> binary = new HashMap<>();

    private SdoJavaInputs(URLClassLoader aLoader) { loader = aLoader; }

    private Class<?> load(String aName) {
        return binary.computeIfAbsent(aName, locName -> {
            try { return Optional.of(Class.forName(locName, false, loader)); }
            catch (ClassNotFoundException locMissing) { return Optional.empty(); }
        }).orElse(null);
    }

    /** Resolve imported, same-package, qualified and on-demand parent names. */
    private String resolve(Contract aContract, String aName) {
        String locPackage = aContract.unit().getPackageName() == null ? "" : aContract.unit().getPackageName().toString();
        String locSimple = aName.split("\\.", 2)[0];
        String locSuffix = aName.substring(locSimple.length());
        List<String> locCandidates = new ArrayList<>();
        for (ImportTree locImport : aContract.unit().getImports()) {
            if (locImport.isStatic()) continue;
            String locImported = locImport.getQualifiedIdentifier().toString();
            if (locImported.endsWith("." + locSimple)) locCandidates.add(locImported + locSuffix);
        }
        if (!locPackage.isEmpty()) locCandidates.add(locPackage + "." + aName);
        locCandidates.add(aName);
        for (ImportTree locImport : aContract.unit().getImports()) {
            if (locImport.isStatic()) continue;
            String locImported = locImport.getQualifiedIdentifier().toString();
            if (locImported.endsWith(".*")) locCandidates.add(locImported.substring(0, locImported.length()-1) + aName);
        }
        for (String locName : locCandidates) {
            if (contracts.containsKey(locName) || locName.equals(READ) || locName.equals(MUTABLE)
                    || locName.equals(XML_NAMESPACE) || locName.equals(ANNOTATION) || load(locName) != null) return locName;
        }
        return aName;
    }

    private boolean inherits(String aName, String aMarker, Set<String> aVisiting) {
        if (aName.equals(aMarker)) return true;
        if (!aVisiting.add(aName)) return false;
        try {
            Contract locSource = contracts.get(aName);
            if (locSource != null) {
                for (Tree locParent : locSource.tree().getImplementsClause()) {
                    if (inherits(resolve(locSource, rawName(locParent)), aMarker, aVisiting)) return true;
                }
                return false;
            }
            Class<?> locMarker = load(aMarker);
            Class<?> locClass = load(aName);
            return locMarker != null && locClass != null && locMarker.isAssignableFrom(locClass);
        } finally { aVisiting.remove(aName); }
    }

    private boolean eligible(Contract aContract) {
        String locName = aContract.name();
        return !locName.startsWith("eu.algites.lib.data.dataobject")
                && !locName.equals("eu.algites.lib.data.smartdataobject.AIiSdoValueSource")
                && inherits(locName, READ, new HashSet<>())
                && !inherits(locName, MUTABLE, new HashSet<>())
                && (!inherits(locName, XML_NAMESPACE, new HashSet<>())
                    || aContract.tree().getModifiers().getAnnotations().stream()
                        .anyMatch(locAnnotation -> resolve(aContract, rawName(locAnnotation.getAnnotationType())).equals(ANNOTATION)));
    }

    private void index(JavaCompiler aCompiler, StandardJavaFileManager aFiles, List<Path> aPaths) throws Exception {
        if (aPaths.isEmpty()) return;
        DiagnosticCollector<JavaFileObject> locDiagnostics = new DiagnosticCollector<>();
        JavacTask locParser = (JavacTask) aCompiler.getTask(null, aFiles, locDiagnostics,
                List.of("-proc:none"), null, aFiles.getJavaFileObjectsFromPaths(aPaths));
        for (CompilationUnitTree locUnit : locParser.parse()) {
            String locPackage = locUnit.getPackageName() == null ? "" : locUnit.getPackageName() + ".";
            for (Tree locDeclaration : locUnit.getTypeDecls()) {
                if (locDeclaration instanceof ClassTree locTree && locTree.getKind() == Tree.Kind.INTERFACE) {
                    String locName = locPackage + locTree.getSimpleName();
                    contracts.putIfAbsent(locName, new Contract(Path.of(locUnit.getSourceFile().toUri()), locName, locUnit, locTree));
                }
            }
        }
        // Syntax errors in unrelated sources will be reported by regular compileJava.
    }

    public static void main(String[] aArgs) throws Exception {
        if (aArgs.length != 5) throw new IllegalArgumentException("manual-root generated-root output classpath release");
        Path locManual = Path.of(aArgs[0]).toAbsolutePath().normalize();
        Path locGenerated = Path.of(aArgs[1]).toAbsolutePath().normalize();
        Path locOutput = Path.of(aArgs[2]);
        List<Path> locManualFiles = javaFiles(locManual);
        if (locManualFiles.isEmpty()) return;
        List<Path> locAll = new ArrayList<>(locManualFiles);
        locAll.addAll(javaFiles(locGenerated));
        List<URL> locUrls = new ArrayList<>();
        for (String locPath : aArgs[3].split(java.util.regex.Pattern.quote(File.pathSeparator))) {
            if (!locPath.isBlank()) locUrls.add(Path.of(locPath).toUri().toURL());
        }
        JavaCompiler locCompiler = ToolProvider.getSystemJavaCompiler();
        if (locCompiler == null) throw new IllegalStateException("A JDK is required for Java SDO inputs");
        try (URLClassLoader locLoader = new URLClassLoader(locUrls.toArray(URL[]::new), ClassLoader.getPlatformClassLoader());
             StandardJavaFileManager locFiles = locCompiler.getStandardFileManager(null, Locale.ROOT, java.nio.charset.StandardCharsets.UTF_8)) {
            SdoJavaInputs locInputs = new SdoJavaInputs(locLoader);
            locInputs.index(locCompiler, locFiles, locAll);
            // Without the read-only marker in the source or dependency graph,
            // none of these interfaces can be a DataObject contract.
            if (!locInputs.contracts.containsKey(READ) && locInputs.load(READ) == null) return;
            List<Path> locSelected = locInputs.contracts.values().stream()
                    .filter(locContract -> locContract.file().startsWith(locManual)).filter(locInputs::eligible)
                    .map(Contract::file).distinct().sorted().toList();
            if (locSelected.isEmpty()) return;
            Files.createDirectories(locOutput);
            List<String> locOptions = List.of("-proc:none", "-encoding", "UTF-8", "--release", aArgs[4],
                    "-classpath", aArgs[3], "-sourcepath", locManual + File.pathSeparator + locGenerated,
                    "-d", locOutput.toString());
            if (!locCompiler.getTask(null, locFiles, null, locOptions, null,
                    locFiles.getJavaFileObjectsFromPaths(locSelected)).call()) {
                throw new IllegalStateException("Cannot compile isolated handwritten DataObject contracts: " + locSelected);
            }
            System.out.println("Prepared " + locSelected.size() + " handwritten DataObject source file(s)");
        }
    }
}
