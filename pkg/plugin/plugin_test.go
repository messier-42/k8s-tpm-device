package plugin

import (
	"fmt"
	"os"
	"path/filepath"
	"reflect"
	"testing"

	"github.com/intel/intel-device-plugins-for-kubernetes/pkg/deviceplugin"
	"k8s.io/kubelet/pkg/apis/deviceplugin/v1beta1"
)

func TestScanDiscoversResourceManagersWithSharedCapacity(t *testing.T) {
	dir := t.TempDir()
	for _, name := range []string{"tpmrm0", "tpmrm12", "tpm0", "tpmrm", "tpmrm1extra", "other"} {
		if err := os.WriteFile(filepath.Join(dir, name), nil, 0600); err != nil {
			t.Fatal(err)
		}
	}
	for _, capacity := range []int{1, 3} {
		t.Run(fmt.Sprint(capacity), func(t *testing.T) {
			plugin, err := NewTpmDevicePlugin(WithDeviceHostPath(dir), WithDeviceCapacity(capacity))
			if err != nil {
				t.Fatal(err)
			}
			t.Cleanup(plugin.ticker.Stop)
			got, err := plugin.scan()
			if err != nil {
				t.Fatal(err)
			}
			want := deviceplugin.NewDeviceTree()
			for _, name := range []string{"tpmrm0", "tpmrm12"} {
				devPath := filepath.Join(dir, name)
				info := deviceplugin.NewDeviceInfo(v1beta1.Healthy, []v1beta1.DeviceSpec{{
					HostPath: devPath, ContainerPath: devPath, Permissions: "rw",
				}}, nil, nil, nil)
				for i := 0; i < capacity; i++ {
					want.AddDevice("tpmrm", fmt.Sprintf("%s-%d", name, i), info)
				}
			}
			if !reflect.DeepEqual(got, want) {
				t.Fatalf("discovery mismatch:\ngot: %#v\nwant: %#v", got, want)
			}
		})
	}
}

func TestDeviceCapacityRejectsNonPositiveValues(t *testing.T) {
	for _, capacity := range []int{-1, 0} {
		if _, err := NewTpmDevicePlugin(WithDeviceCapacity(capacity)); err == nil {
			t.Fatalf("capacity %d was accepted", capacity)
		}
	}
}

func TestScanEmptyAndMissingDirectories(t *testing.T) {
	dir := t.TempDir()
	plugin, err := NewTpmDevicePlugin(WithDeviceHostPath(dir), WithDeviceCapacity(1))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(plugin.ticker.Stop)
	if devices, err := plugin.scan(); err != nil || len(devices) != 0 {
		t.Fatalf("empty directory: devices=%v error=%v", devices, err)
	}
	plugin.deviceHostPath = filepath.Join(dir, "missing")
	if _, err := plugin.scan(); err == nil {
		t.Fatal("missing directory returned no error")
	}
}
