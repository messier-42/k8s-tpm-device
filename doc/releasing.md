# Releasing M42 TPM Device Plugin

M42 owns the version sequence. The first intended release is `v1.0.0`; Git
tags retain `v`, while the image and chart use `1.0.0`. Normal SemVer prereleases
such as `v1.1.0-rc.1` are supported. Build metadata (`+...`) is not supported
because it cannot be used directly in an OCI tag. There is no upstream offset
and no RELENG_TEST mode.

## Repository setup

Merge the build and release workflows into `master`. GitHub only enables manual
dispatch once the workflow exists on the default branch. The release workflow
only accepts dispatches on `master` and only releases source commits reachable
from that branch. A pull-request build never receives registry credentials.

Create the `release` GitHub environment and configure
`OCI_GHA_RELENG_PASSWORD` there (or as a repository/organization secret available
to this repository). It is the registry password for `gha-releng`, following
the other QHx dependency components. It needs read/write access to:

- `oci.messier42.com/staging-qhx/k8s-tpm-device`
- `oci.messier42.com/qhx/k8s-tpm-device`
- `oci.messier42.com/qhx/charts/k8s-tpm-device`

The image repositories must also allow Cosign signature and attestation
publication. Give the release environment a deployment branch policy limited
to `master`. The workflow declares `contents: write` for GitHub tags/releases
and `id-token: write` for keyless signing. No cross-repository PAT is needed.

As an administrator, set the password interactively, without putting it in a
command line or shell history:

```sh
gh secret set OCI_GHA_RELENG_PASSWORD \
  --repo messier-42/k8s-tpm-device --env release
```

The initial inspection found no repository or organization Actions secrets
available to this fork. A release cannot publish until that configuration is
complete.

## Cut a release

Fetch the final source and select a commit that has passed the Build and test
workflow. Then run:

```sh
git fetch origin master
./scripts/trigger-release v1.0.0 origin/master
gh run list --repo messier-42/k8s-tpm-device --workflow release.yml
gh run watch RUN_ID --repo messier-42/k8s-tpm-device --exit-status
```

The helper resolves the supplied ref locally to a commit SHA. The workflow
validates the version, checks that commit is on `master`, and builds it again
with the requested version. No release tag is created by the helper.

CI tests Go behavior, compiles Linux amd64 and arm64 into one OCI archive, runs
both images from that archive (QEMU for arm64), packages and renders the chart,
and records an SPDX SBOM for each platform and SHA-256 checksums. GitHub Actions retain these
artifacts for 30 days. The publishing job consumes those artifacts without
rebuilding. It checks source metadata, checksums, both architectures, and both
destination versions before importing the image into staging and promoting it.

It publishes and verifies the chart and image, signs the image index digest,
attaches each SBOM to its platform digest, and verifies signatures against this
workflow's GitHub OIDC identity.
Only then does it create the Git tag. GitHub release assets are uploaded to a
draft; the release becomes published after uploads succeed.

Outputs for `v1.0.0`:

- Image: `oci.messier42.com/qhx/k8s-tpm-device:1.0.0`
- Chart: `oci://oci.messier42.com/qhx/charts/k8s-tpm-device`, version `1.0.0`
- GitHub release: `messier-42/k8s-tpm-device`, tag `v1.0.0`
- Assets: OCI archive, Helm chart, two SPDX SBOMs, source/version JSON, checksums

Use exact versions in consumers. The workflow does not publish `latest` or
mutable branch tags. It preserves `tpm.boxboat.io/tpmrm` as the Kubernetes
resource name for existing workload compatibility.

## Verify a release

Authenticate to the registry using your normal QHx credentials, then inspect:

```sh
regctl manifest get oci.messier42.com/qhx/k8s-tpm-device:1.0.0
docker run --rm oci.messier42.com/qhx/k8s-tpm-device:1.0.0 --version
helm pull oci://oci.messier42.com/qhx/charts/k8s-tpm-device --version 1.0.0
gh release view v1.0.0 --repo messier-42/k8s-tpm-device
```

The manifest must include `linux/amd64` and `linux/arm64`; the CLI must print
`k8s-tpm-device version 1.0.0`. Check the recorded digest and source revision
in the release notes and `release.json`. Verify the image signature using:

```sh
cosign verify \
  --certificate-identity 'https://github.com/messier-42/k8s-tpm-device/.github/workflows/release.yml@refs/heads/master' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  oci.messier42.com/qhx/k8s-tpm-device:1.0.0
```

QHx Core adoption must update its image catalog, local OCI archive fetch,
air-gap CI export, Zarf image list/values, and Helm reference documentation.
Render with TPM enabled, disabled, and an image override. Pull into a fresh
archive location: an existing `k8s-tpm-device.oci` can hide a source change.
Finally exercise kubelet registration and allocation on a node with a hardware
or virtual TPM. Chart and CLI tests cannot establish hardware functionality.

## Recover a partial publication

OCI publication and GitHub release creation are not an atomic transaction.
Inspect the failed job before retrying:

```sh
gh run view RUN_ID --repo messier-42/k8s-tpm-device --log-failed
gh run rerun RUN_ID --repo messier-42/k8s-tpm-device --failed
```

Rerun only failed jobs, preserving the successful build's original artifacts.
A full rerun or new dispatch can produce different archive timestamps and
digests; it is intentionally not allowed to overwrite an existing version.
The publisher accepts an already-present image only if its digest matches,
and an existing chart only if its chart layer matches the original package.
It accepts an existing Git tag only if it points to the selected commit.

If an upload fails, the next attempt reuses the matching Git tag and repairs
the draft release's assets before publishing. If GitHub published the release
but the final response was lost, retry verifies published asset digests instead
of replacing them. Authentication, network, or unexpected registry errors stop
the workflow; only an explicit not-found response permits a new version.

If original artifacts have expired, a digest conflicts, or a source tag differs,
investigate the recorded source and registry state. Do not move tags or delete
published versions to force a retry. Cut a new version when a rebuild is needed.

## Security maintenance after bootstrap

The initial release work establishes M42 ownership, modernizes the build
toolchain/runtime, and preserves the application dependency set. It does not
claim that the old application dependencies are vulnerability-free. Update
dependencies in this source repository, run the new checks and vulnerability
scans, then release the next M42 patch version and advance QHx Core's reference.
