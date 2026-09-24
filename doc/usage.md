# Installation and usage

M42 TPM Device Plugin runs as a DaemonSet and registers TPM resource managers
with the kubelet. Nodes must have a TPM resource manager at `/dev/tpmrm0`.
The chart mounts that device and `/var/lib/kubelet/device-plugins` from the host.

## Install

Once release `1.0.0` has been published:

```sh
helm upgrade --install k8s-tpm-device \
  oci://oci.messier42.com/qhx/charts/k8s-tpm-device \
  --version 1.0.0 --namespace tpm-device --create-namespace
```

For a local chart checkout:

```sh
helm upgrade --install k8s-tpm-device ./chart/k8s-tpm-device \
  --namespace tpm-device --create-namespace
```

The default image is `oci.messier42.com/qhx/k8s-tpm-device:1.0.0`.
Override `image.registry`, `image.repository`, and `image.tag` when necessary.
The image runs a static binary in a scratch filesystem. Its CLI remains:

```sh
k8s-tpm-device --version
k8s-tpm-device run --namespace tpm.boxboat.io --capacity 1
```

## Request a TPM

Add this resource limit to a container to request access to `/dev/tpmrm0`:

```yaml
resources:
  limits:
    tpm.boxboat.io/tpmrm: '1'
```

`device.capacity` sets how many pods can share each discovered TPM resource
manager; it must be greater than zero. The default is one. Increasing this value
advertises additional logical allocations of the same physical device.

The default resource name is deliberately retained for compatibility with
existing workloads. If you override `device.namespace`, update workload resource
requests to match. Renaming the project does not rename the resource.

## Chart configuration

| Value | Default | Purpose |
| --- | --- | --- |
| `image.registry` | `oci.messier42.com` | Image registry |
| `image.repository` | `qhx/k8s-tpm-device` | Image repository |
| `image.tag` | `""` (chart appVersion: `1.0.0`) | Image version override |
| `imagePullPolicy` | `IfNotPresent` | Container image pull policy |
| `imagePullSecrets` | `{}` | Optional image pull secret list |
| `device.namespace` | `tpm.boxboat.io` | Kubernetes resource namespace |
| `device.capacity` | `1` | Shared allocations per device |
| `device.debug` | unset | Enable debug logging when true |
| `nameOverride`, `fullnameOverride` | `""` | Chart naming overrides |
| `priorityClassName` | `""` | Pod priority class |
| `podAnnotations` | `{}` | Pod annotations |
| `securityContext` | `{}` | Override container security settings |
| `resources` | `{}` | Plugin container CPU/memory resources |
| `tolerations` | `{}` | Optional pod toleration list |
| `extraVolumes`, `extraVolumeMounts` | `[]` | Additional volumes and mounts |
| `initContainers` | `[]` | Init containers |

By default the chart uses a read-only root filesystem and disables privilege
escalation. The top-level `debug` and `extraContainers` values inherited from
upstream are not consumed by the current template; use `device.debug` for logging.

## Verify on a TPM node

Check that the DaemonSet pod is running, then inspect the node's allocatable
resources for `tpm.boxboat.io/tpmrm`. Run a workload requesting that resource and
verify it can access `/dev/tpmrm0`. CLI smoke tests and Helm rendering do not
replace this hardware integration check.
