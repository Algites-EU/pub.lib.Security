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
`pub.tool.General` additionally provides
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

Complete bootstrap regeneration empties all selected `src/product/*.gen` and
`src/develop/*.gen` directories once, including `config.gen`. Empty roots are
retained as generation opt-in markers. Seed (`*.gen.boot`), external (`*.extgen`)
and handwritten sources are preserved. `--root` and workspace batch selection
limit cleanup; symlinked generated roots are rejected. Plan-only and
upload-prepared do not clean. ABI seed invocations that run generation follow
the same rule; seed sources themselves remain untouched.

Standalone generator CLI cleanup remains optional. Bootstrap passes `false`
explicitly to each generator because the shared output roots were already
cleaned before the complete Defs/SDO pipeline. No generator may erase another
producer's outputs between stages. Do not maintain handwritten files in `*.gen`.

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

The initial all-JAR pass is restricted to artifacts with a Java bootstrap
snapshot, a declared compiler CLI, or an explicit compiler ABI seed.

### Generated bootstrap snapshots

An existing `src/product/<technology>.gen.boot` declares a persistent seed.
The seed phase selects it exclusively; final compilation selects `.gen`.
After successful generation, compilation, packaging and local publication
verification, the bootstrap stages complete generated trees and replaces
existing snapshots, rolling back on exceptions. Seed-only builds never
promote. Root and session artifact selection restrict promotion. No snapshot
is created implicitly, no generated names are interpreted, and no files are
transferred between artifacts. Generator semantic regressions belong to
artifact-local tests.

### Generator self-hosting and schema closure (shared engine)

The same scripts and bootstrap commands are used by all participating repositories. The
optional `devops/bootstrap/bootstrap-specializations.yml` is the **only
repository-specific bootstrap policy**: it contains the naming and generator
ABI seed snapshot phases, the source-compiler dependency cycle, generated
source selection. An ordinary
repository may omit this file. A self-hosting source compiler is selected by
`CliArtifactId`, `SeedArtifactIds`, `TriggerArtifactIds` and
`RebuildAfterCliArtifactIds`; no naming/SDO artifact IDs are embedded in the
universal `source-dependencies.py`.
During ABI seed preparation, the generated Gradle project derives its allowed
seed IDs from the same validated compiler policies across source checkouts.
The Java SDO task accepts exactly one declared seed artifact in source mode;
no separate allowlist is maintained.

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

## Java SDO runtime isolation

The Java generator runtime is resolved independently from the product's
compiled dependencies. Only the latter are passed as `--sdo-dependency-paths:java`.
Source contracts are explicit inputs, never runtime classpath entries. Naming
profiles and default settings are supplied by the resolved generator artifacts;
source-mode bootstrap must prepare compatible tool publications or ABI seeds.
The selected generated roots are cleaned once before generation.

## Python code generation dependency scope

Source-mode generator imports are selected from the product dependency closure
of the CLI and the two explicit bootstrap naming profiles. Compiler artifacts
prefer their persistent generated bootstrap sources. SDO contract dependencies
are selected from the target artifact's product dependency closure, excluding
artifacts already supplied by the compiler. This deliberately shares the
compiler ABI rather than supporting two versions of a Python package. Concrete
modules with differing contents in the selected roots are rejected.

Each invocation runs in a fresh isolated-mode Python process. The worker sets
`ALGITES_CODEGEN_PROVIDER_PATHS` to its startup runtime roots; CPDiscovery's
entry-point registration and distribution defaults use only these roots.
Explicit provider registration is unchanged. This is not a security sandbox:
host system site-packages remain available and product imports execute code.
The source dependency resolver requires the corresponding source checkouts;
standalone published-only product dependency resolution is not covered by this
source-mode change.
