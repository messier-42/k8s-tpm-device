# Local builds

Use Go 1.27.1, Make, and Docker with Buildx. The container builder is pinned to
`golang:1.27.1-alpine` by its multi-platform digest in `Dockerfile`. The runtime
contains only the statically linked executable. Dependency upgrades are separate
from the initial M42 build and release changes.

```sh
make test
make build VERSION=1.0.0
./bin/k8s-tpm-device --version
make docker-build VERSION=1.0.0 REVISION="$(git rev-parse HEAD)"
```

`make test` runs Go tests and vet. `make build` writes `bin/k8s-tpm-device`;
`GOOS` defaults to `linux` and `GOARCH` to the Go toolchain's host architecture.
Use `GO=/path/to/go` to select a local toolchain. Go commands set `GOWORK=off`
so an enclosing workspace does not change the module graph.

`make docker-build` exports `build/k8s-tpm-device.oci` for `linux/amd64` and
`linux/arm64`. It records `VERSION` and `REVISION` in OCI labels and embeds
`VERSION` in the CLI. Overrides include `PLATFORMS`, `IMAGE`, `OCI_ARCHIVE`,
`DOCKER`, and `PROGRESS`. It does not publish the image.

An OCI exporter needs a compatible Buildx builder. To create one locally:

```sh
docker buildx create --name tpm-device-builder --driver docker-container --use
```

For a native CLI smoke test on an amd64 host:

```sh
docker buildx build --platform linux/amd64 --load \
  --build-arg VERSION=1.0.0 --build-arg REVISION="$(git rev-parse HEAD)" \
  --tag k8s-tpm-device:smoke .
docker run --rm k8s-tpm-device:smoke --version
docker run --rm k8s-tpm-device:smoke run --help
```

Check the standalone chart before installation:

```sh
helm lint chart/k8s-tpm-device
helm template k8s-tpm-device chart/k8s-tpm-device
```
