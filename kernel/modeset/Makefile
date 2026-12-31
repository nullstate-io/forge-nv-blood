KDIR ?= /lib/modules/$(shell uname -r)/build
PRUNED_NVKMS_O ?= /tmp/modeset-src2b-work/ogkm-pruned/src/nvidia-modeset/_out_pruned/nv-modeset-kernel.o
SRC2B_SCRIPT ?= $(CURDIR)/../../scripts/build-modeset-src2b.sh

all: nv-modeset-kernel.o_shipped
	$(MAKE) -C $(KDIR) M=$(CURDIR) KBUILD_EXTRA_SYMBOLS=$(CURDIR)/stock_nvidia.symvers modules

nv-modeset-kernel.o_shipped:
	@if [ ! -f "$(PRUNED_NVKMS_O)" ]; then \
		"$(SRC2B_SCRIPT)"; \
	fi
	cp "$(PRUNED_NVKMS_O)" "$@"

clean:
	$(MAKE) -C $(KDIR) M=$(CURDIR) clean
	rm -f forge_nv_core.o forge_nv_modeset_core.o nv-modeset-kernel.o nv-modeset-kernel.o_shipped
