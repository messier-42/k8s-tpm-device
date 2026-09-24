# M42 TPM Device Plugin

A Kubernetes device plugin that exposes TPM resource managers to pods. This is
an independently maintained fork of [BoxBoat k8s-tpm-device](https://github.com/boxboat/k8s-tpm-device),
based on Intel's Kubernetes device plugin framework and licensed under Apache 2.0.

The executable and Helm chart remain `k8s-tpm-device`. The default Kubernetes
resource remains `tpm.boxboat.io/tpmrm` for compatibility.

See [installation and usage](doc/usage.md), [local builds](doc/building.md),
and [release automation](doc/releasing.md).
