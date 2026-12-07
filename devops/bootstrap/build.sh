#!/usr/bin/env bash
set -euo pipefail

# Also safe when build.sh is invoked directly rather than through bootstrap.sh.
export PYTHONDONTWRITEBYTECODE=1
export PYTEST_ADDOPTS="${PYTEST_ADDOPTS:+${PYTEST_ADDOPTS} }-p no:cacheprovider"

# Descriptor-driven Maven + Python bootstrap. No Modustro Builder.
# Like the other Algites/Modustro bootstraps, one invocation builds and uploads
# unless MODUSTRO_BOOTSTRAP_PREPARE_ONLY=1 explicitly disables publication.
locRepo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
# Java SDO must receive the source checkout root even for a direct build.sh
# invocation, not the current directory or the selected module directory.
export MODUSTRO_BOOTSTRAP_REPOSITORY="$locRepo"
locBootstrap="$locRepo/devops/bootstrap"
locHelper="$locBootstrap/prepare.py"
locPython="${ALGITES_PYTHON_EXECUTABLE:-python3}"
# Configuration staging belongs to this invocation and must not be placed in
# build/run/bootstrap, which is erased before preparing the module project.
locConfigWork="$locRepo/build/run/bootstrap-invocations"
[[ ! -L "$locRepo/build" && ! -L "$locRepo/build/run" && ! -L "$locConfigWork" ]] || {
    echo 'Refusing symlinked bootstrap configuration work root' >&2; exit 2;
}
mkdir -p -- "$locConfigWork"
locConfig="$(mktemp "$locConfigWork/config-XXXXXXXX")"
trap 'rm -f -- "$locConfig"' EXIT
"$locPython" "$locBootstrap/bootstrap-config.py" --repository "$locRepo" --nul > "$locConfig"
mapfile -d '' -t locSettings < "$locConfig"
# Technology defaults until Modustro Builder provides their metadata.
# These defaults are identical in every repository; explicit environment
# overrides remain available to test another toolchain.
# A top-level bootstrap receives a UUID, so no Gradle or Maven stage is
# reused from another run. Direct build.sh callers retain the legacy path.
if [[ -n "${MODUSTRO_BOOTSTRAP_RUN_ID:-}" ]]; then
    [[ "$MODUSTRO_BOOTSTRAP_RUN_ID" =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]] || {
        echo 'Invalid bootstrap run ID' >&2; exit 2;
    }
    locBuildRoot="$locRepo/build/run/bootstrap/$MODUSTRO_BOOTSTRAP_RUN_ID"
else
    locBuildRoot="$locRepo/build/run/bootstrap"
fi
export MODUSTRO_BOOTSTRAP_JAVA_RELEASE="${MODUSTRO_BOOTSTRAP_JAVA_RELEASE:-17}"
export MODUSTRO_BOOTSTRAP_PYTHON_REQUIRES="${MODUSTRO_BOOTSTRAP_PYTHON_REQUIRES:->=3.11}"
locJavaRepo="${MODUSTRO_BOOTSTRAP_JAVA_CLOUDSMITH_REPO:-${locSettings[0]}}"
locPythonRepo="${MODUSTRO_BOOTSTRAP_PYTHON_CLOUDSMITH_REPO:-${locSettings[1]}}"
export MODUSTRO_BOOTSTRAP_REMOTE_MAVEN_URL="${MODUSTRO_BOOTSTRAP_REMOTE_MAVEN_URL:-${locSettings[2]}}"
export MODUSTRO_BOOTSTRAP_REMOTE_PYTHON_INDEX_URL="${MODUSTRO_BOOTSTRAP_REMOTE_PYTHON_INDEX_URL:-${locSettings[3]}}"
locMode="${1:---upload}"
case "$locMode" in
    --plan-only|--prepare-only|--upload) ;;
    --help|-h)
        printf '%s\n' \
            'Usage: bash devops/bootstrap/bootstrap.sh [--plan-only|--prepare-only|--upload]' \
            'Default: build, verify and upload in one invocation.' \
            'Set MODUSTRO_BOOTSTRAP_PREPARE_ONLY=1 to build and verify without upload.'
        exit 0 ;;
    *) echo "Unknown bootstrap option: $locMode" >&2; exit 2 ;;
esac
if [[ $# -gt 1 ]]; then
    echo 'Only one optional bootstrap action is permitted' >&2
    exit 2
fi

locPrepareOnly="${MODUSTRO_BOOTSTRAP_PREPARE_ONLY:-0}"
case "$locPrepareOnly" in
    0|1) ;;
    *) echo "Invalid MODUSTRO_BOOTSTRAP_PREPARE_ONLY='$locPrepareOnly' (0|1)" >&2; exit 2 ;;
esac
if [[ "$locMode" == --prepare-only ]]; then
    locPrepareOnly=1
fi

# Dependency resolution follows the common bootstrap precedence policy.
# Artifacts within the selected tree are built from this checkout.
# Source-mode prerequisites are staged first by source-dependencies.py.
locDependencyMode="${MODUSTRO_BOOTSTRAP_DEPENDENCY_MODE:-remote}"
case "$locDependencyMode" in
    remote|local|source) ;;
    *) echo "Invalid MODUSTRO_BOOTSTRAP_DEPENDENCY_MODE='$locDependencyMode' (remote|local|source)" >&2; exit 2 ;;
esac
export MODUSTRO_BOOTSTRAP_DEPENDENCY_MODE="$locDependencyMode"
locRefreshDependencies="${MODUSTRO_BOOTSTRAP_REFRESH_DEPENDENCIES:-0}"
locGradleDaemon="${MODUSTRO_BOOTSTRAP_GRADLE_DAEMON:-1}"
case "$locGradleDaemon" in
    0|1) ;;
    *) echo "Invalid MODUSTRO_BOOTSTRAP_GRADLE_DAEMON='$locGradleDaemon' (0|1)" >&2; exit 2 ;;
esac
export MODUSTRO_BOOTSTRAP_GRADLE_DAEMON="$locGradleDaemon"
case "$locRefreshDependencies" in
    0|1) ;;
    *) echo "Invalid MODUSTRO_BOOTSTRAP_REFRESH_DEPENDENCIES='$locRefreshDependencies' (0|1)" >&2; exit 2 ;;
esac
export MODUSTRO_BOOTSTRAP_REFRESH_DEPENDENCIES="$locRefreshDependencies"
echo "Bootstrap dependency mode: $locDependencyMode; refresh published dependencies: $locRefreshDependencies; Gradle daemon: $locGradleDaemon"
if [[ "$locMode" == --plan-only ]]; then
    echo 'Bootstrap action: plan only (no build, no upload)'
elif [[ "$locPrepareOnly" == 1 ]]; then
    echo 'Bootstrap action: build and prepare only (no upload)'
else
    echo 'Bootstrap action: build, verify and upload to Cloudsmith'
fi

if ! command -v "$locPython" >/dev/null 2>&1; then
    echo "Missing Python interpreter: $locPython" >&2; exit 2
fi
if ! "$locPython" -c 'import yaml' >/dev/null 2>&1; then
    echo 'PyYAML is required to interpret modustro-artifact.yml (python -m pip install pyyaml)' >&2; exit 2
fi
locDetectedVersion="$("$locPython" - "$locRepo/modustro-source-repository.yml" <<'PY_VERSION'
import sys
import yaml
release = yaml.safe_load(open(sys.argv[1], encoding='utf-8'))['Version']
base = str(release['ReleaseLineVersion']) + '.' + str(release['Revision'])
kind = str(release.get('QualifierKind', 'release')).lower()
if kind not in ('snapshot', 'release'):
    raise SystemExit('Unsupported repository version qualifier: ' + kind)
print(base + ('-SNAPSHOT' if kind == 'snapshot' else ''))
PY_VERSION
)"
locVersion="${MODUSTRO_BOOTSTRAP_VERSION:-$locDetectedVersion}"
if [[ "$locMode" != --plan-only ]] && ! "$locPython" -c 'import setuptools, wheel' >/dev/null 2>&1; then
    echo 'Python build backends are required (python -m pip install setuptools wheel)' >&2; exit 2
fi

# Never mix artifacts from different source snapshots or versions.
mkdir -p "$(dirname -- "$locBuildRoot")"
if [[ -e "$locBuildRoot" && ! -d "$locBuildRoot" ]]; then
    echo "Build output path is not a directory: $locBuildRoot" >&2; exit 2
fi
rm -rf -- "$locBuildRoot"
mkdir -p "$locBuildRoot"
locArgs=(--repository "$locRepo" --output "$locBuildRoot" --version "$locVersion"
         --root "${MODUSTRO_BOOTSTRAP_ROOT:-$locRepo}")
if [[ -n "${MODUSTRO_BOOTSTRAP_PYTHON_VERSION:-}" ]]; then
    locArgs+=(--python-version "$MODUSTRO_BOOTSTRAP_PYTHON_VERSION")
fi
"$locPython" "$locHelper" plan "${locArgs[@]}"
if [[ "$locMode" == --plan-only ]]; then
    echo "Bootstrap plan generated in $locBuildRoot; no build and no upload performed."
    exit 0
fi

locGradle=(bash "$locRepo/gradlew")
if [[ -n "${MODUSTRO_GRADLE_EXECUTABLE:-}" ]]; then
    locGradle=("${MODUSTRO_GRADLE_EXECUTABLE}")
fi
locGradleArgs=(--project-dir "$locBuildRoot/gradle")
if [[ "$locGradleDaemon" == 1 ]]; then
    locGradleArgs+=(--daemon)
else
    locGradleArgs+=(--no-daemon)
fi
if [[ "$locRefreshDependencies" == 1 ]]; then
    locGradleArgs+=(--refresh-dependencies)
fi
# The standalone build publishes only to local staging; never to Maven Local or
# Cloudsmith as a Gradle side effect.
if [[ "$(cat "$locBuildRoot/gradle/modules.json")" == "[]" ]]; then
    echo "No Java modules selected; skipping Java generation and publication."
elif [[ -n "${MODUSTRO_BOOTSTRAP_SESSION_ARTIFACT_PATHS:-}" && "$(cat "$locBuildRoot/gradle/sdo-legacy.txt")" == false ]]; then
    # Artifact-local generation already has the correct Gradle dependency edges.
    # One task graph prevents a second compile of the prerequisites.
    MODUSTRO_BOOTSTRAP_NATIVE_OUTPUT="$locBuildRoot" MODUSTRO_BOOTSTRAP_NATIVE_VERSION="$locVersion" \
        MODUSTRO_BOOTSTRAP_SOURCE_PHASE=generated "${locGradle[@]}" "${locGradleArgs[@]}" \
        bootstrapSdoJava publishAllPublicationsToBootstrapRepository
else
    MODUSTRO_BOOTSTRAP_NATIVE_OUTPUT="$locBuildRoot" MODUSTRO_BOOTSTRAP_NATIVE_VERSION="$locVersion" \
        MODUSTRO_BOOTSTRAP_SOURCE_PHASE=seed "${locGradle[@]}" "${locGradleArgs[@]}" bootstrapSdoJava

    if [[ "${MODUSTRO_BOOTSTRAP_SDO_ABI_SEED:-0}" == 1 ]]; then
        export MODUSTRO_BOOTSTRAP_SOURCE_PHASE=seed
    else
        export MODUSTRO_BOOTSTRAP_SOURCE_PHASE=generated
    fi

    MODUSTRO_BOOTSTRAP_NATIVE_OUTPUT="$locBuildRoot" MODUSTRO_BOOTSTRAP_NATIVE_VERSION="$locVersion" \
        "${locGradle[@]}" "${locGradleArgs[@]}" publishAllPublicationsToBootstrapRepository
fi

"$locPython" "$locHelper" verify-maven "${locArgs[@]}"
"$locPython" "$locHelper" package-python "${locArgs[@]}" --python-executable "$locPython"
# The descriptor-driven verification helpers have checked every selected
# publication. Count the resulting manifests instead of comparing to constants.
locJavaCount="$(wc -l < "$locBuildRoot/packages.tsv")"
locPythonCount="$(wc -l < "$locBuildRoot/python-packages.tsv")"


# Promote the entire verified staging publication set to Maven Local only after
# Python distributions are also ready. The upload reads Maven Local bytes.
locStagedManifest="$locBuildRoot/packages.tsv"
locStagedJson="$locBuildRoot/staged-publications.json"
if [[ "$locJavaCount" != 0 ]]; then
    "$locPython" "$locRepo/devops/bootstrap/bootstrap-maven-stage.py" collect-tsv --tsv "$locStagedManifest" --output "$locStagedJson"
    "$locPython" "$locRepo/devops/bootstrap/bootstrap-maven-stage.py" promote --manifest "$locStagedJson" --output "$locBuildRoot/local-packages.tsv"
    locVerifyGradle="${MODUSTRO_GRADLE_EXECUTABLE:-$locRepo/gradlew}"
    "$locPython" "$locRepo/devops/bootstrap/bootstrap-maven-stage.py" verify-gradle --manifest "$locBuildRoot/local-packages.tsv" --gradle "$locVerifyGradle" --work "$locBuildRoot/local-gradle-verification"
else
    # Empty manifests are valid for a Python-only artifact batch; the Maven
    # staging helper correctly rejects them when called as a Java publisher.
    : > "$locBuildRoot/local-packages.tsv"
fi
# Publish verified Python distributions to the shared Modustro local Simple index.
"${ALGITES_PYTHON_EXECUTABLE:-python3}" "$locRepo/devops/bootstrap/modustro-local-python-repo.py" publish --manifest "$locBuildRoot/python-packages.tsv"
# Refresh configured compiler ABI snapshots only after the source artifact's
# Gradle/Python generation and verification have completed successfully.
"$locPython" "$locBootstrap/selfhosting.py" phase \
    --repository "$locRepo" --root "${MODUSTRO_BOOTSTRAP_ROOT:-$locRepo}" \
    --phase after-build

locCloudsmithManifest="$locBuildRoot/local-packages.tsv"

# Same manifest-output override as the other Modustro bootstraps; do not move
# the real staging area or rebuild for a later --upload invocation.
locManifestOutput="${MODUSTRO_BOOTSTRAP_OUTPUT_DIR:-$locBuildRoot}"
mkdir -p "$locManifestOutput"
printf '%s\n' "$locBuildRoot" > "$locManifestOutput/native-build-root.txt"
if [[ "$locManifestOutput/packages.tsv" != "$locCloudsmithManifest" ]]; then
    cp "$locCloudsmithManifest" "$locManifestOutput/packages.tsv"
fi
if [[ "$locManifestOutput/python-packages.tsv" != "$locBuildRoot/python-packages.tsv" ]]; then
    cp "$locBuildRoot/python-packages.tsv" "$locManifestOutput/python-packages.tsv"
fi
if [[ "$locManifestOutput/python-release.txt" != "$locBuildRoot/python-release.txt" ]]; then
    cp "$locBuildRoot/python-release.txt" "$locManifestOutput/python-release.txt"
fi

echo "Prepared $locJavaCount Maven artifacts and $locPythonCount Python wheels with their sdists (discovered from product descriptors)."
echo "Java manifest: $locManifestOutput/packages.tsv"
echo "Python manifest: $locManifestOutput/python-packages.tsv"
if [[ "$locPrepareOnly" == 1 ]]; then
    echo 'Preparation complete. No Cloudsmith upload performed.'
    exit 0
fi

# Authentication happens exactly once for the whole batch. The wrapper never
# exposes a key through the repository or its staged manifests.
command -v algites-cloudsmith >/dev/null || { echo 'algites-cloudsmith is required for upload' >&2; exit 2; }
algites-cloudsmith --session -- bash "$locBootstrap/upload-cloudsmith.sh" \
    "$locJavaRepo" "$locCloudsmithManifest" "$locPythonRepo" "$locBuildRoot/python-packages.tsv"

echo 'Cloudsmith upload finished.'
