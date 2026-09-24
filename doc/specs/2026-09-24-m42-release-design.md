# M42 TPM Device Plugin release and QHx Core adoption

Status: approved on 2026-09-24, with RELENG_TEST explicitly excluded by the maintainer.

## Objective and scope

Maintain this fork as M42 TPM Device Plugin and publish independently versioned
images at `oci.messier42.com/qhx/k8s-tpm-device`. The first intended release is
Git tag `v1.0.0`, with OCI image tag `1.0.0`. Subsequent versions use ordinary
semantic versioning; there is no upstream-version offset or SPIRE-style mapping.

This work establishes CI, packaging, automated release creation, and QHx Core
adoption first. Dependency vulnerability remediation follows as a separate change
using the new pipeline. Initial release notes must accurately state that scope;
establishing a maintained release does not establish that it is vulnerability-free.

## Existing implementation and reference patterns

The local origin is already `messier-42/k8s-tpm-device`. At inspected commit
`69eeae1`, both existing workflows retain upstream publication behavior. The
image workflow publishes BoxBoat images on branch and tag pushes; the chart
workflow uses GitHub Pages chart publishing. The Dockerfile builds with Go
1.20.4 and uses an unpinned distroless runtime. There are no Go tests in this tree.

Reference implementations inspected:

- `../spiffe-csi/.github/workflows/release_build.yaml`: multi-architecture OCI
  archives, validation before publication, staging-to-QHx promotion, signing,
  and image tags without the Git tag's `v` prefix.
- `../spire-controller-manager/.github/workflows/release_build.yaml`: the
  `release` environment, `gha-releng` registry account, and
  `OCI_GHA_RELENG_PASSWORD` secret.
- `~/work/m42/qhx-core/.github/workflows/build.yml`, `scripts/trigger-release`,
  and `doc/arch/release-automation.md`: manually selected release versions,
  CI before release tag creation, and distinct LIVE/RELENG_TEST destinations.

## Alternatives and recommendation

1. **Recommended: independent, manually dispatched releases.** A maintainer
   selects a version and source revision; the workflow validates and tests the
   artifacts, publishes them, and creates the tag and release. This satisfies
   automated tagging and follows QHx Core's release initiation model.
2. **Tag-triggered publication.** This is closer to SPIFFE CSI's workflow but
   requires creating a release tag before knowing whether the release passes.
3. **Build only inside QHx Core.** This avoids a separate release workflow but
   couples plugin maintenance and versioning to the consumer. It does not meet
   the independent component release objective as well.

## Branding and compatibility

Use M42 TPM Device Plugin in CLI descriptions and documentation, and change the
Go module and internal imports to `github.com/messier-42/k8s-tpm-device`.
Preserve upstream copyright and Apache licensing, with upstream attribution.
Retain the executable, chart, and OCI repository basename `k8s-tpm-device`.

Preserve the existing `run`, `--namespace`, and `--capacity` interface and the
`tpm.boxboat.io/tpmrm` default resource name. QHx Core explicitly requests that
namespace today. The resource name is a scheduling interface, so its migration
must be a separate coordinated change rather than an incidental branding edit.

## Build and CI

Provide local targets to test, build a versioned binary, and export a Linux
amd64/arm64 OCI image archive. Embed the selected version in `--version` and
record the source revision in OCI metadata. Use a pinned supported Go builder
selected consistently for CI and image builds, and a minimal runtime suitable
for this static binary. Keep dependency upgrades separate unless a build change
requires one, in which case document it explicitly.

Run CI on pull requests and the maintenance branch. Test device discovery and
capacity behavior, compile both architectures, execute image CLI smoke checks,
and lint/render the standalone chart. Validate release scripts with behavioral
tests for invalid versions, mismatched revisions, existing releases, and failed
checks. Publishing credentials must be confined to trusted publication jobs.

Package the standalone Helm chart with matching chart/app versions and an M42
image default. Replace the upstream chart publisher with OCI chart publication
at `oci.messier42.com/qhx/charts/k8s-tpm-device:1.0.0`. QHx Core continues to
render its own DaemonSet; it does not acquire a new chart dependency.

## Release flow

The dispatch accepts `target_version` and `source_ref`. Resolve the source once to an immutable commit and use that
commit throughout. Strictly validate the version and refuse to overwrite an
existing Git release tag or a conflicting published version. Serialize releases
to the same destination/version.

1. Validate inputs, resolve the source, and check destination availability.
2. Build the versioned binaries, image archive, and chart from that commit.
3. Test those artifacts and retain the test results and checksums.
4. Import the tested image archive into staging and verify its manifest,
   architectures, embedded version, and source metadata.
5. Promote the same image digest and publish the chart to the selected
   destination. Sign the published image digest and retain an SBOM.
6. Verify destination artifacts, then create the Git tag at the resolved
   commit and the GitHub release with artifact references and checksums.

Publication uses `qhx/k8s-tpm-device` and `qhx/charts/k8s-tpm-device`. Staging
uses `staging-qhx/k8s-tpm-device`. There is no RELENG_TEST mode. Verify registry
permissions and GitHub environment configuration during implementation. The
fork currently has no repository-level secrets or environments configured;
organization secret availability still needs verification.

Publication across OCI and GitHub cannot be atomic. On partial failure, retain
the artifact digest and failing step, do not silently move an existing tag, and
allow recovery only after confirming existing artifacts match the same source
and build. Document the exact recovery procedure with the implemented flow.

## QHx Core adoption

Update these consumer paths together after the M42 image is available:

- `config/images.nix`: replace the BoxBoat source override and `master` tag
  with the M42 repository and `1.0.0` component version.
- `Makefile`: fetch the M42 image for `k8s-tpm-device.oci` and ensure validation
  uses a fresh archive, since an existing archive can mask a changed source.
- `.github/workflows/build.yml`: update the air-gap export source and image
  naming so it agrees with the image catalog.
- `scripts/mkzarf`: update both the image list and Helm value override.
- `doc/site/src/content/docs/reference/helm.mdx`: document the new default.

Keep `tpmDevicePluginImage` overrides and TPM enable/disable behavior intact.
Inspect other active references when implementing; historical security reports
remain evidence of the old image rather than deployment configuration to edit.
Respect pre-existing untracked files in the QHx Core checkout, including
`config/test-tpm-device-plugin-image`.

## Verification and acceptance

- Local tests and both architecture builds pass; the built image reports the
  requested version and retains the expected CLI.
- Workflow and shell validation pass. The first release run proves actual
  artifact publication, retrieval, and signing rather than only a dry run.
- The published LIVE index contains amd64 and arm64 images and its source
  revision matches the release tag. The published chart selects that image.
- QHx Core chart rendering selects the M42 image, honors an explicit image
  override, and omits the DaemonSet when TPM support is disabled.
- QHx Core retrieves a fresh plugin OCI archive from M42 and its air-gap image
  catalog and packaging paths no longer use the BoxBoat image reference.
- A node with a hardware or virtual TPM runs the plugin, advertises the expected
  resource, and allows a pod requesting that resource to access `/dev/tpmrm0`.
  Use the existing QHx VM testbench when available. This development host has
  no `/dev/tpm*` device, so chart rendering and CLI checks alone cannot establish
  that final hardware integration result.

## Commit boundaries

Commit the reviewed design, then separate changes for M42 build/branding,
CI/release automation and its documentation, and QHx Core adoption in its own
repository. Record validation evidence with the relevant change. Follow with
dependency vulnerability remediation after the release capability is established.
