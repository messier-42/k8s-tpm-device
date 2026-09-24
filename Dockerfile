# syntax=docker/dockerfile:1
FROM --platform=$BUILDPLATFORM golang:1.27.1-alpine@sha256:8a5910f31396cd4d89662f56c68b3ae31d374308270a1c3bd96672ee5ed43414 AS build
WORKDIR /src
ENV CGO_ENABLED=0 GOWORK=off
COPY go.mod go.sum ./
RUN go mod download
COPY . .
ARG TARGETOS
ARG TARGETARCH
ARG VERSION=develop
RUN GOOS=$TARGETOS GOARCH=$TARGETARCH go build \
    -trimpath -buildvcs=false -ldflags="-w -s -X main.Version=${VERSION}" \
    -o /k8s-tpm-device .

FROM scratch AS release
ARG VERSION=develop
ARG REVISION=unknown
LABEL org.opencontainers.image.title="M42 TPM Device Plugin" \
      org.opencontainers.image.source="https://github.com/messier-42/k8s-tpm-device" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}" \
      org.opencontainers.image.licenses="Apache-2.0"
COPY --from=build /k8s-tpm-device /bin/k8s-tpm-device
ENTRYPOINT ["/bin/k8s-tpm-device"]
