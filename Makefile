GO ?= $(abspath ../go/bin/go)
DOCKER ?= docker
VERSION ?= develop
REVISION ?= $(shell git rev-parse HEAD)
GOOS ?= linux
GOARCH ?= $(shell $(GO) env GOARCH)
PLATFORMS ?= linux/amd64,linux/arm64
IMAGE ?= oci.messier42.com/qhx/k8s-tpm-device
OCI_ARCHIVE ?= build/k8s-tpm-device.oci
PROGRESS ?= plain

export GOWORK := off
export GOTOOLCHAIN := local

.DEFAULT_GOAL := build
.PHONY: build test docker-build clean

build:
	mkdir -p bin
	CGO_ENABLED=0 GOOS=$(GOOS) GOARCH=$(GOARCH) $(GO) build \
		-trimpath -buildvcs=false -ldflags="-w -s -X main.Version=$(VERSION)" \
		-o bin/k8s-tpm-device .

test:
	CGO_ENABLED=0 $(GO) test ./...
	CGO_ENABLED=0 $(GO) vet ./...

docker-build:
	mkdir -p $(dir $(OCI_ARCHIVE))
	$(DOCKER) buildx build --platform $(PLATFORMS) --progress $(PROGRESS) \
		--build-arg VERSION=$(VERSION) --build-arg REVISION=$(REVISION) \
		--tag $(IMAGE):$(VERSION) --provenance=false --sbom=false \
		--output type=oci,dest=$(OCI_ARCHIVE) .

clean:
	rm -rf bin build
