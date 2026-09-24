#!/usr/bin/env python3
"""Publish tested release artifacts without replacing existing versions."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

IMAGE = "oci.messier42.com/qhx/k8s-tpm-device"
CHART = "oci.messier42.com/qhx/charts/k8s-tpm-device"
REPO = "messier-42/k8s-tpm-device"


def version(tag):
    match = re.fullmatch(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?", tag)
    if not match or len(tag) > 128:
        raise ValueError("expected vMAJOR.MINOR.PATCH with optional SemVer prerelease")
    if match[4] and any(part.isdigit() and len(part) > 1 and part[0] == "0" for part in match[4].split(".")):
        raise ValueError("numeric prerelease identifiers cannot have leading zeroes")
    return tag[1:]


def run(*args):
    return subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE).stdout.strip()


def manifest_digest(reference):
    result = subprocess.run(["regctl", "manifest", "head", reference], text=True, capture_output=True)
    if result.returncode == 0:
        digest = result.stdout.strip()
        if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
            raise RuntimeError(f"invalid digest for {reference}: {digest}")
        return digest
    # Only an explicit registry NOT_FOUND response means absence. Authentication
    # and transport failures must not allow the overwrite check to be bypassed.
    if re.search(r"manifest unknown|name unknown|HTTP (?:status )?404|status code 404", result.stderr, re.I):
        return None
    raise RuntimeError(f"cannot inspect {reference}: {result.stderr.strip()}")


def needs_publish(reference, expected):
    actual = manifest_digest(reference)
    if actual is None:
        return True
    if actual != expected:
        raise RuntimeError(f"refusing to overwrite {reference}: {actual} != {expected}")
    return False


def check_git_tag(tag, revision):
    # ls-remote succeeds with empty output for an absent ref but fails on network
    # and authorization errors. Dereference annotated tags before comparison.
    output = run("git", "ls-remote", "origin", f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}")
    if not output:
        return False
    existing = output.splitlines()[-1].split()[0]
    if existing != revision:
        raise RuntimeError(f"{tag} already names a different commit: {existing}")
    return True


def verify_image(reference, release_version, revision):
    manifest = json.loads(run("regctl", "manifest", "get", reference, "--format", "raw-body"))
    platforms = {(m.get("platform", {}).get("os"), m.get("platform", {}).get("architecture")) for m in manifest.get("manifests", [])}
    if platforms != {("linux", "amd64"), ("linux", "arm64")}:
        raise RuntimeError(f"unexpected release platforms: {platforms}")
    for arch in ("amd64", "arm64"):
        config = json.loads(run("regctl", "image", "inspect", reference, "--platform", f"linux/{arch}"))
        labels = config["config"]["Labels"]
        if labels.get("org.opencontainers.image.version") != release_version or labels.get("org.opencontainers.image.revision") != revision:
            raise RuntimeError(f"{arch} image metadata does not match release source/version")


def release_state(tag):
    result = subprocess.run(["gh", "release", "view", tag, "--repo", REPO,
                             "--json", "isDraft,databaseId"], text=True, capture_output=True)
    if result.returncode == 0:
        return json.loads(result.stdout)
    if result.stderr.strip() == "release not found":
        return None
    raise RuntimeError(f"cannot inspect GitHub release: {result.stderr.strip()}")


def finish_release(tag, revision, assets, notes):
    state = release_state(tag)
    if state and not state["isDraft"]:
        remote = json.loads(run("gh", "api", f"repos/{REPO}/releases/{state['databaseId']}/assets"))
        digests = {asset["name"]: asset.get("digest") for asset in remote}
        for asset in assets:
            expected = "sha256:" + hashlib.sha256(asset.read_bytes()).hexdigest()
            if digests.get(asset.name) != expected:
                raise RuntimeError(f"published release asset differs or lacks a digest: {asset.name}")
        return
    if state is None:
        command = ["gh", "release", "create", tag, "--repo", REPO, "--verify-tag",
                   "--target", revision, "--draft", "--title", f"M42 TPM Device Plugin {tag}",
                   "--notes-file", str(notes)]
        if "-" in version(tag):
            command.append("--prerelease")
        run(*command)
    # A failed upload leaves a draft; retry only that job with the same artifacts.
    run("gh", "release", "upload", tag, "--repo", REPO, "--clobber", *(str(asset) for asset in assets))
    run("gh", "release", "edit", tag, "--repo", REPO, "--draft=false")


def publish(tag, revision, artifacts):
    release_version = version(tag)
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("source revision must be a full Git commit SHA")
    if run("git", "rev-parse", "HEAD") != revision:
        raise RuntimeError("checked-out source does not match release revision")
    tag_exists = check_git_tag(tag, revision)
    artifacts = artifacts.resolve()
    # Checksums are generated in the build job; reject altered/missing artifacts.
    subprocess.run(["sha256sum", "--check", "SHA256SUMS"], cwd=artifacts, check=True)
    metadata = json.loads((artifacts / "release.json").read_text())
    if metadata != {"version": release_version, "revision": revision}:
        raise RuntimeError("artifact metadata does not match requested release")
    artifact_names = ("k8s-tpm-device.oci", f"k8s-tpm-device-{release_version}.tgz",
                      "sbom-amd64.spdx.json", "sbom-arm64.spdx.json", "release.json")
    checksums = [re.fullmatch(r"[a-f0-9]{64}  (.+)", line)
                 for line in (artifacts / "SHA256SUMS").read_text().splitlines()]
    if (any(match is None for match in checksums)
            or sorted(match[1] for match in checksums) != sorted(artifact_names)
            or any(not (artifacts / name).is_file() for name in artifact_names)):
        raise RuntimeError("incomplete or unexpected release artifact set")
    chart_file = artifacts / f"k8s-tpm-device-{release_version}.tgz"
    chart_layer = "sha256:" + hashlib.sha256(chart_file.read_bytes()).hexdigest()
    image = f"{IMAGE}:{release_version}"
    chart = f"{CHART}:{release_version}"
    with tempfile.TemporaryDirectory() as temporary:
        local = f"ocidir://{temporary}/image:release"
        run("regctl", "image", "import", local, str(artifacts / "k8s-tpm-device.oci"))
        digest = manifest_digest(local)
        if digest is None:
            raise RuntimeError("image archive has no manifest")
        verify_image(local, release_version, revision)
        publish_image = needs_publish(image, digest)
        chart_digest = manifest_digest(chart)
        if chart_digest:
            existing = json.loads(run("regctl", "manifest", "get", f"{CHART}@{chart_digest}", "--format", "raw-body"))
            chart_layers = [layer["digest"] for layer in existing.get("layers", []) if layer["mediaType"] == "application/vnd.cncf.helm.chart.content.v1.tar+gzip"]
            if chart_layers != [chart_layer]:
                raise RuntimeError(f"refusing to overwrite different chart {chart}")
        # Check both destinations before any publication. Staging is unique to
        # this CI run, allowing recovery without replacing a production version.
        staging = f"oci.messier42.com/staging-qhx/k8s-tpm-device:run-{os.environ['GITHUB_RUN_ID']}"
        if needs_publish(staging, digest):
            run("regctl", "image", "copy", local, staging)
        if manifest_digest(staging) != digest:
            raise RuntimeError("staging image digest changed during import")
        if publish_image:
            run("regctl", "image", "copy", f"{staging.split(':')[0]}@{digest}", image)
        if not chart_digest:
            run("helm", "push", str(chart_file), "oci://oci.messier42.com/qhx/charts")
        if manifest_digest(image) != digest:
            raise RuntimeError("published image digest differs from tested archive")
        verify_image(f"{IMAGE}@{digest}", release_version, revision)
        published_chart = json.loads(run("regctl", "manifest", "get", chart, "--format", "raw-body"))
        if chart_layer not in [layer["digest"] for layer in published_chart.get("layers", [])]:
            raise RuntimeError("published chart differs from tested chart")
        run("cosign", "sign", "--yes", f"{IMAGE}@{digest}")
        identity = f"https://github.com/{REPO}/.github/workflows/release.yml@refs/heads/master"
        verification = ["--certificate-identity", identity, "--certificate-oidc-issuer", "https://token.actions.githubusercontent.com"]
        run("cosign", "verify", *verification, f"{IMAGE}@{digest}")
        for arch in ("amd64", "arm64"):
            platform_digest = run("regctl", "manifest", "head", f"{IMAGE}@{digest}", "--platform", f"linux/{arch}")
            run("cosign", "attest", "--yes", "--type", "spdxjson", "--predicate", str(artifacts / f"sbom-{arch}.spdx.json"), f"{IMAGE}@{platform_digest}")
            run("cosign", "verify-attestation", "--type", "spdxjson", *verification, f"{IMAGE}@{platform_digest}")
        notes = artifacts / "release-notes.md"
        notes.write_text(
            f"M42 TPM Device Plugin {tag}\n\nSource: `{revision}`\n\n"
            f"Image: `{image}@{digest}` (linux/amd64, linux/arm64)\n\n"
            f"Helm: `oci://{CHART}` version `{release_version}`\n\n"
            "The Kubernetes resource remains `tpm.boxboat.io/tpmrm` for compatibility.\n\n"
            "This release establishes M42 build and release ownership. Application dependency "
            "vulnerability remediation is a separate follow-up. See the attached SBOM.\n"
        )
        if not tag_exists:
            run("gh", "api", f"repos/{REPO}/git/refs", "--method", "POST", "-f", f"ref=refs/tags/{tag}", "-f", f"sha={revision}")
        assets = [artifacts / name for name in (*artifact_names, "SHA256SUMS")]
        finish_release(tag, revision, assets, notes)
        print(f"Published {image}@{digest}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("version")
    validate.add_argument("tag")
    publish_parser = sub.add_parser("publish")
    publish_parser.add_argument("tag")
    publish_parser.add_argument("revision")
    publish_parser.add_argument("artifacts", type=Path)
    args = parser.parse_args()
    if args.command == "version":
        print(version(args.tag))
    else:
        publish(args.tag, args.revision, args.artifacts)


if __name__ == "__main__":
    main()
