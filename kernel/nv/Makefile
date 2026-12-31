# SPDX-License-Identifier: GPL-2.0
KDIR ?= /lib/modules/7.0.0-44-generic/build
NV_STOCK_SRC ?= /usr/src/nvidia-620.70.10
PWD := $(CURDIR)

.PHONY: all compile-check conftest nv-kernel modules clean

all: modules

conftest:
	./gen_conftest.sh $(PWD)/conftest

nv-kernel:
	@if [ ! -f $(PWD)/nv-kernel.o_shipped ]; then \
		$(PWD)/../../scripts/build-nv-src2b.sh --nv-kernel-only; \
	fi

# Compile-verify all live .c files without requiring Blood shipped objects.
LIVE_OBJS := \
	nv.o nv-pci.o nv-dmabuf.o nv-nano-timer.o nv-acpi.o nv-dma.o nv-i2c.o \
	nv-mmap.o nv-p2p.o nv-procfs.o nv-usermap.o nv-vm.o nv-vtophys.o \
	os-interface.o os-mlock.o os-pci.o os-registry.o os-usermap.o \
	nv-modeset-interface.o nv-pci-table.o nv-kthread-q.o nv-memdbg.o \
	nv-report-err.o nv-report-gpu-op-event.o nv-msi.o nv-caps.o \
	nv_uvm_interface.o forge_gsp_rpc_bridge.o forge_vram_fifo_bridge.o

modules: conftest nv-kernel
	$(MAKE) -C $(KDIR) M=$(PWD) NV_STOCK_SRC=$(NV_STOCK_SRC) modules

clean:
	$(MAKE) -C $(KDIR) M=$(PWD) clean
	rm -f nv-kernel.o forge_nv_os_core.o forge_nv_dead_stubs.o \
		forge_nv_rm_stubs_2b.o forge_gsp_rpc.o forge_vram_fifo.o nv_compiler.h
