FROM --platform=${BUILDPLATFORM} oci.messier42.com/go:1.27.1-pq1@sha256:2585a9b2f73b17a5d8b1e094fd64ac5cf31635280dd46b99f7f0af025a42a7b6 AS build
WORKDIR /src
ENV CGO_ENABLED=0 GOWORK=off GOTOOLCHAIN=local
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
