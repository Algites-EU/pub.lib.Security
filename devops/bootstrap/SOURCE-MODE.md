# Source-mode dependency bootstrap

The temporary bootstrap in `devops/bootstrap` is identical across Modustro
source repositories. The eventual Modustro Builder will replace this logic.

Set `MODUSTRO_BOOTSTRAP_DEPENDENCY_MODE=source` to resolve each **product**
`DependencyKind: modustro` from a source checkout. The resolver indexes
`modustro-artifact.yml` files under the selected repository and its sibling
checkouts; it verifies artifact identifiers, `GroupId`, versions and dependency
cycles. It compiles prerequisite artifacts in topological order using the same
repository bootstrap and stages the verified Maven/Python products locally.
Only the originally selected `--root` is eligible for final Cloudsmith upload.

Typical local workflow (with `pub.lib.General` and `pub.tool.General` as
siblings):

```bash
cd pub.tool.General
MODUSTRO_BOOTSTRAP_DEPENDENCY_MODE=source \
  bash devops/bootstrap/bootstrap.sh --root generators/code --plan-only
MODUSTRO_BOOTSTRAP_DEPENDENCY_MODE=source \
  bash devops/bootstrap/bootstrap.sh --root generators/code --prepare-only

cd ../pub.lib.General
MODUSTRO_BOOTSTRAP_DEPENDENCY_MODE=source \
  bash devops/bootstrap/bootstrap.sh --root naming/convention --prepare-only
```

`--plan-only` reports dependency order and never compiles or removes generated
sources. `--prepare-only` verifies and publishes prerequisites to the local
Modustro Maven and Python stores, but does not upload to Cloudsmith.

If repositories are not siblings, define
`MODUSTRO_BOOTSTRAP_SOURCE_REPOSITORIES` as a colon-separated list of checkout
roots, or use the existing explicit source-location environment variables.
The resolver identifies checkouts from `SourceRepository.Id`, not directory
names. Duplicate IDs, missing artifacts, wrong versions and dependency cycles
are fatal. **There is no remote or cached-binary fallback for Modustro source
dependencies.** Gradle is also restricted to the local Maven repository for
Modustro groups found in the source graph, including transitive groups.
External, non-Modustro dependencies continue to follow the normal Gradle
repository policy.

Gradle reuses a persistent daemon by default and uses its normal dependency
resolution policy (no forced refresh). Set
`MODUSTRO_BOOTSTRAP_GRADLE_DAEMON=0` to disable daemon reuse, or
`MODUSTRO_BOOTSTRAP_REFRESH_DEPENDENCIES=1` to force refresh on each invocation.
The local Maven publication checksum verification remains mandatory. Disabling
forced refresh does not imply offline mode.

The standalone command has the following limitations. For all repositories, use
the workspace session documented in README.md; it selects each final artifact
once, batches the build graph, and runs artifact tests against final products.

Limitations of the standalone solution:
- Each prerequisite is bootstrapped separately. Use the workspace session to
  avoid repeating shared dependencies.
- The resolver targets Java/Python product dependencies. Build-source Python
  generators are still discovered by the existing `generate_sources.py` logic.
- External Java libraries, e.g. Jackson, still require the usual Maven cache
  or repository access.
- No Cloudsmith upload occurs when `--prepare-only` is selected.

## Selected Java projects

Within a selected multi-project build, the generated Gradle graph orders each
artifact's SDO preparation before its own product compilation. Declared project
dependencies materialize their classpath variants first, with their own SDO
preparation ordered before compilation. The same source dependency resolver
continues to build prerequisites outside the selected root. The temporary
compiler ABI seed pass is limited to declared self-hosting specializations.
