# Universal repository bootstrap

This `devops/bootstrap` directory is the common Algites/Modustro bootstrap
implementation. The implementation is shared by `pub.lib.General`, `pub.tool.General`,
`pub.lib.Security`, `pub.tool.Security`, `pub.pltf.Modustro`, and `pub.frmw.Aac`; common
bootstrap files must remain byte-identical across repositories.

Invoke `bash devops/bootstrap/bootstrap.sh --prepare-only` to build and verify
without uploading. The normal bootstrap discovers source artifacts from their
`modustro-artifact.yml` descriptors. Its Defs and SDO stages are no-ops when
there is no eligible input. It does not require any code generator to be present
in an ordinary library repository. XML Schema documents containing only
built-in scalar global elements (such as an annotation vocabulary's
``xs:element name="title" type="xs:string"``) do not define a DataObject
TYPE and are excluded from Defs source generation. Named or complex types,
unsupported global constructions and malformed XSDs still reach Defs for
normal validation; no invalid input is silently accepted.

Repository-specific generator bootstrap helpers may be added alongside the
common files, but must not change the common algorithm. For example,
`pub.tool.General` additionally provides `promote-canonical-gen-boot.py` and
`generate-canonical-contracts.py`. The shared `generate.sh` checks for the
optional provenance validator before running it.

**Self-hosting:** the optional `generate-canonical-contracts.py` uses the
current qualified Defs CLI. The historical `generators/code/bootstrap-selfhosted.sh`
is now only a compatibility alias of the common descriptor-driven bootstrap;
it cannot invoke `defs.old`. Likewise, `generators/code/regenerate_sources.py`
retains its historical clean/list operations but delegates generation to the
same standard Defs/SDO CLI. Removed legacy Defs implementations are never bootstrap backends.

## Workspace bootstrap (recommended for a full source build)

Place the six product checkouts and `pub.gov.Algites` side by side.
From their common parent:

```bash
python3 pub.gov.Algites/devops/build/modustro/run-bootstrap-session.py --plan-only
python3 pub.gov.Algites/devops/build/modustro/run-bootstrap-session.py --prepare-only
# Instead of --prepare-only, use --upload to publish after successful tests.
```

The session resolves the union of the selected product and develop dependency
closures once. Only product edges dictate production build order. Every final
artifact is selected for one batch; only explicitly declared self-hosting ABI
seeds have an intermediate, non-final publication. Compatible artifacts from
one checkout share a Gradle task graph. Local products are published as they
become available to consumers. After finalization Gradle runs the artifact's
TestNG tests and invokes artifact-local pytest against exact session wheels in
isolated environments. Tests do not recompile production source. A failure
prevents remote publication. Independent verification tasks continue to report
other failures. The session does not reuse success markers from an earlier run.

The new entry point defaults to local preparation. Repeat `--repo /path/to/repo`
to select a subset (its dependency closure is still built and tested; only
explicitly selected owners are uploaded). `--include-governance` additionally
calls the existing governance Builder bootstrap as an independent compatibility
stage; its implementation is unchanged. The regular per-repository commands
remain available and preserve their existing standalone behavior, including
their separate dependency preparation semantics. Do not call each standalone
bootstrap in a loop when a single workspace session is intended.

Prerequisites: Python with PyYAML, packaging, setuptools and wheel, a compatible
JDK/Gradle, and accessible third-party dependency repositories/caches. Session
reports and exact publication manifests are under the first selected checkout's
`build/run/workspace-bootstrap/session-*` (or the specified `--work-directory`).
TestNG XML reports are under each verification project's `build/test-results/test`;
pytest XML reports are in the session verification artifact folders.

## Shared infrastructure configuration

`devops/bootstrap/modustro-bootstrap.yml` defines the common Maven and Python
publication endpoints and remote Maven/Python dependency resolution URLs. It
contains no credentials. The bootstrap accepts the environment overrides
`MODUSTRO_BOOTSTRAP_JAVA_RELEASE` and
`MODUSTRO_BOOTSTRAP_PYTHON_REQUIRES`, with native defaults Java 17 and
Python >=3.11. Run-scoped intermediate files, manifests and diagnostics live
under `build/run/bootstrap/`; published local Java Maven and Python wheel/sdist
artifacts are separate from remote Cloudsmith uploads.

`MODUSTRO_BOOTSTRAP_DEPENDENCY_MODE=source` discovers related source
repositories and builds the needed declared Modustro dependencies in
prerequisite order, using the resulting local artifacts. `--prepare-only`
verifies and promotes products locally without uploading. `--upload-prepared`
uploads previously verified complete distributions without rebuilding them.
The normal source-mode dependency graph is not a promise to compile unrelated
external libraries from source or to build every artifact in every checkout.

## Technology-scoped configuration resources

Source trees distinguish configuration by scope and technology. Shared
configuration under `config` is copied into both technology distributions;
only `config.java` is included in a JAR, and only `config.python` in a wheel or
sdist. These roots apply under both `src/product` and `src/develop`, with
`develop` reserved for tests and build-time inputs. The source-mode bootstrap
must use the prepared local dependency artifacts; it must not silently fetch
remote snapshots for an internal dependency explicitly requested from source.

The effective resource roots are:

| Root | Java compile/runtime or test | Python wheel/sdist or development |
| --- | --- | --- |
| `src/product/config` | Product JAR | Product Python distribution |
| `src/product/config.java` | Product JAR only | Excluded |
| `src/product/config.python` | Excluded | Product Python distribution only |
| `src/develop/config` | Development/test resource path | Development/test resource path |
| `src/develop/config.java` | Java test resource path only | Excluded |
| `src/develop/config.python` | Excluded | Python development/build input only |

Generated Gradle projects set `main.resources` from the Java product roots
and `test.resources` from the Java development roots. Python staging includes
only common and Python product roots; development files are never treated as
packaged product resources. Java `META-INF/services` registrations belong in
`config.java` and remain available to `ServiceLoader`.

`src/develop/config.python/pyproject-entry-points.toml` is a **build-time**
input for the native Python bootstrap. Its declared entry points are transferred
into the generated wheel's metadata, but the source TOML file itself is not
packaged. Verifying the wheel must therefore inspect the installed entry points,
not demand the TOML as a product resource. This convention applies to every repository using the shared native bootstrap.

All temporary configuration files and invocation staging directories belong
under the repository's `build/` tree. Disposable invocation state is removed
after use; build artifacts and diagnostic manifests may remain for inspection. Generated
`src/product/{java,python}.gen` sources are the intentional generator outputs,
not temporary bootstrap state. The `*.gen.boot` sources in the Defs generator are
an exceptional, committed self-hosting seed. Only configured self-hosting
artifacts copy complete freshly generated `*.gen` sources into `*.gen.boot` after
successful builds. They can be retired only after the initial compiler build
has another reliable source of the canonical model.

## Output directories and safe regeneration

The bootstrap accepts the unqualified
`--cleanup-output-folder-before-generation=true|false` option. Its default is
specified exclusively by `devops/bootstrap/bootstrap-specializations.yml`
(or `false` when unspecified). Explicit `true`/`false` values are required.

With `false`, Defs/SDO Codegen overwrites only files generated by the current
invocation; other files in the corresponding `*.gen` directories remain,
including outputs for previously selected schemas. This works even after an
archive extraction without a previous `build/` ownership manifest.

```sh
# Standard non-destructive regeneration without publication:
bash devops/bootstrap/bootstrap.sh --cleanup-output-folder-before-generation=false

# Explicit full regeneration of selected generated source trees:
bash devops/bootstrap/bootstrap.sh --cleanup-output-folder-before-generation=true

# Inspect the plan without modifying generated outputs:
bash devops/bootstrap/bootstrap.sh --plan-only --cleanup-output-folder-before-generation=true
```

**Standalone CLI versus bootstrap:** when standalone Defs/SDO CLI cleanup is
`true`, each generator removes only *its own recorded obsolete outputs*.
With bootstrap cleanup set to `true`, the bootstrap empties the **entire
selected** `src/<branch>/{java,python}.gen` directories once, before running
Defs and SDO generation. Hand-maintained files in those trees are therefore
also deleted. `config.gen`, `*.gen.boot` and `*.extgen` are not cleaned by this bootstrap
step. `--root` limits the affected repository subtree; symlinked generated
output roots are rejected. Do not maintain handwritten sources in `*.gen`.

With cleanup set to `false`, writable SDO outputs can coexist with the
read-only Defs interfaces from an earlier bootstrap inside `python.gen`.
The Python SDO bootstrap passes **only read-only DataObject contracts** as
inputs; it does not mistake its own output for input, including through
indirect inheritance or configurable naming prefixes. This is based on
stable generator provenance headers and SmartDataObject markers. The
prepared input is isolated under `build/<artifact-path>/sdocodegen/<UUID>/`.

The bootstrap propagates the flag to Java and Python Defs/SDO generators via
`MODUSTRO_CODEGEN_CLEANUP_OUTPUT_FOLDER_BEFORE_GENERATION` and their CLI
options. Invalid values are rejected. Generator `--check` operations do not
modify outputs and cannot be combined with cleanup.

Generator ownership manifests exist **only under**
`build/<artifact-path>/{defscodegen|sdocodegen}/`. They are not included
in portable `.tgz` archives and are not authoritative schema sources.
Without a manifest, the generator can update known current outputs but
cannot reliably identify obsolete historical files for removal.

See `bootstrap.sh`, `build.sh`, and the generator-specific `*-REFERENCE.md`
documents for implementation details.

### Ordinary Java SDO preparation

After Defs and Python SDO generation, `bootstrapSdoJava` schedules Java SDO
preparation for each selected artifact with Java interface sources. Each
artifact's preparation depends on its declared compile/runtime dependency
artifacts, not on its own `compileJava` or `jar`. During this preparation pass,
any prerequisite project's `compileJava` depends on its own SDO preparation.
Thus a model is generated before being compiled and consumed by dependent
projects, irrespective of repository boundaries. Artifacts without eligible
DataObjects skip the generator without resolving the generator CLI.

Fresh Defs Java sources are direct generator inputs. The JDK source launcher
runs `SdoJavaInputs.java` to identify handwritten read-only DataObject interfaces
by their source/binary inheritance graph and compile just those inputs and
necessary source dependencies into a disposable build directory. Ordinary
handwritten consumers of not-yet-generated SDOs are not compiled in this step.
The generator sees prerequisite classpath entries and source-owned resources,
never the owning artifact's previously compiled product output. Final publication
runs in a separate Gradle invocation after all SDO tasks have completed.

The former initial all-JAR pass is restricted to selected artifacts covered by
explicit compiler self-hosting declarations (`GeneratedSourceSelection`,
`Snapshots`, `SourceCompilerBootstraps`) or a requested compiler ABI seed.
No ordinary repository or artifact name selects that pass.

### Naming SDO bootstrap snapshot (temporary self-hosting)

Only `pub.lib.General/naming/convention/intf` owns this bootstrap workaround.
`promote-naming-gen-boot.py --refresh` atomically copies the complete, already
**generated** Java/Python Defs+SDO trees to the compiler `*.gen.boot` source
snapshots, without writing any persistent manifest. `--check` validates both
language trees directly (roles, required common names, and absence of
obsolete technology-specific projections). It does not manufacture Java SDO sources and refuses missing
interfaces or implementations. Never edit generated source trees by hand.

The source-dependency first-stage naming ABI requires that complete seed;
it cannot silently fall back to a broken Defs-only ABI. Bootstrap source
selection treats the naming ABI seed and real Defs/SDO output as mutually
exclusive roots in both languages. The first compiler
pass (`MODUSTRO_BOOTSTRAP_SDO_ABI_SEED=1`) compiles/packages only `*.gen.boot`;
a later pass with complete generated SDO sources uses only `*.gen`. When full
SDO output is missing, the compiler seed remains available. Python wheel/sdist
staging follows the same rule and never merges conflicting versions of a
naming module from `python.gen.boot` and `python.gen`. The Java SDO phase takes
**fresh read-only contracts from `src/product/java.gen` as source inputs** and
compiles them in memory via the existing SDO CLI.
The Gradle launcher passes only materialized classpath entries to Java SDO:
its `-cp` and `--sdo-dependency-paths:java` lists are derived from the same
existing files. A not-yet-created Gradle output directory (for example an
optional `build/resources/main`) is not a compiler dependency. A missing JAR
is an error rather than a silently skipped required artifact. The SDO CLI
independently validates explicitly provided dependency paths once before
processing input contracts and reports the missing path, not one repeated
source-tree error for every DataObject.
 Although Gradle may still
use `java.gen.boot` to compile temporary ABI dependencies at that point, the
seed classes are only classpath dependencies, never independently scanned SDO
inputs. The final Gradle publish recompiles the finished `java.gen` including
SDO-generated mutable interfaces and concrete classes. Unrelated duplicate
product resources are still rejected. Other modules keep their ordinary source
roots. After a successful non-seed naming build the seed is refreshed.
This is intentionally bootstrap-only, pending the general builder.

**Initial creation of Java naming SDO sources still requires a compatible Java
SDO CLI and its external libraries.** If the bootstrap is attempted before
that initial snapshot has been produced, the `--check` stage fails clearly.

### Generator self-hosting and schema closure (shared engine)

The same scripts and bootstrap commands are used by all participating repositories. The
optional `devops/bootstrap/bootstrap-specializations.yml` is the **only
repository-specific bootstrap policy**: it contains the naming and generator
ABI seed snapshot phases, the source-compiler dependency cycle, generated
source selection, and the default cleanup/freshness settings. An ordinary
repository may omit this file. A self-hosting source compiler is selected by
`CliArtifactId`, `SeedArtifactIds`, `TriggerArtifactIds` and
`RebuildAfterCliArtifactIds`; no naming/SDO artifact IDs are embedded in the
universal `source-dependencies.py`.
During ABI seed preparation, the generated Gradle project derives its allowed
seed IDs from the same validated compiler policies across source checkouts.
The Java SDO task accepts exactly one declared seed artifact in source mode;
no separate allowlist is maintained.

`pub.tool.General` declares the complete Defs canonical-model seed at
`generators/code/defscodegen/intf`, the artifact owning the source schemas.
The configured `promote-canonical-gen-boot.py --prune-seed` validates the
compiler ABI before generation. Defs and SDO generate all model contracts,
enums, mutable contracts and implementations in that artifact's `*.gen` roots.
The final compile and package steps use the fresh `*.gen` sources; only after
artifact verification and local publication verification does `--refresh`
atomically replace the two corresponding `*.gen.boot` trees byte for byte.
The bootstrap never transfers generated files between artifacts or decides
ownership from type names or naming conventions. Seed-mode and partial-root
bootstrap do not promote the complete canonical seed.

A bootstrap invocation pre-resolves schema identities from the selected
`--root` artifacts and their transitive Modustro product and schema-only
development dependencies. Each `src/product/{xmldefs,jsondefs,yamldefs}` schema
uses its publication `.meta.yml` identity. The resulting
`build/run/schema-locations/<UUID>.properties` maps each public schema URL to
its local absolute filename and is passed as
`--schema-locations-property-file` to Defs Codegen. Missing declarations are
errors rather than silently downloading different remote content. A
`develop_implementation` dependency used only to locate an XSD annotation
vocabulary does not become an unrelated Python runtime dependency.

For documentation labels, XMLDEFS uses the imported `algdoc:title` vocabulary
from `documentation/intf`; JSONDEFS and YAMLDEFS already have the standardized
JSON Schema `title` and `description` keywords and need no analogous external
documentation schemas. The XML Schema built-in `xs:documentation` supplies its
standard description.

`--upload-prepared` is separate from normal `--upload`: it skips generation
and building, verifies the complete prepared Maven snapshot and newest
matching Python wheel and sdist for the selected root before uploading, and
then uses the existing Cloudsmith publication adapter.


## Java test inputs

Java tests receive the outgoing Gradle API and runtime dependency names through
`modustro.test.apiDependencies` and `modustro.test.runtimeDependencies`
(comma-separated), and packaged product runtime dependencies through
`modustro.test.runtimeArtifacts` (separated by the platform path separator).
The common generated Gradle build provides these inputs. The Modustro repository
plugin provides the same convention for normal builds. Artifact-local build
scripts are not required. Test-only dependencies are excluded from the product
runtime inputs. Running tests does not depend on generating a POM or publishing.

### Source root isolation

`*.extgen` remains an additive, externally generated source root. `*.gen.boot` is a tracked, exclusive alternative to `*.gen` for the explicit bootstrap compiler ABI phase only. Standard builds and source-root discovery never include `*.gen.boot`. A final build uses fresh `*.gen`; promotion occurs only after successful artifact and local repository verification.


### Gradle execution policy

`MODUSTRO_BOOTSTRAP_GRADLE_DAEMON` defaults to `1` (persistent daemon;
`0` selects a disposable execution). The bootstrap never stops a shared daemon.
`MODUSTRO_BOOTSTRAP_REFRESH_DEPENDENCIES` defaults to `0` (ordinary Gradle
resolution); `1` forces refresh. These options are inherited by prerequisite
builds and workspace verification. Publication checksum checks remain enabled.

### Explicit Defs generation inputs

An optional `DefsInputPaths` mapping in `bootstrap-specializations.yml` selects
schema files or subdirectories for a repository-relative artifact source branch
(e.g. `some/artifact/src/product`). Entries are paths relative to that branch
and start with a schema technology directory. Absent a mapping, all applicable
schema roots are selected. Validation-only compatibility schemas can remain in
the published resources and reference catalog without generating obsolete APIs.
