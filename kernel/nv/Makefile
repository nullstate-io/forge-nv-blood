# SPDX-License-Identifier: GPL-2.0
KDIR ?= /lib/modules/7.0.0-44-generic/build
NV_STOCK_SRC ?= /usr/src/nvidia-620.70.10
PWD := $(CURDIR)

.PHONY: all compile-check conftest modules clean

all: modules

conftest:
	./gen_conftest.sh $(PWD)/conftest

# Compile-verify all 27 live .c files without requiring nv-stubs to be ready.
LIVE_OBJS := \
	nv.o nv-pci.o nv-dmabuf.o nv-nano-timer.o nv-acpi.o nv-dma.o nv-i2c.o \
	nv-mmap.o nv-p2p.o nv-procfs.o nv-usermap.o nv-vm.o nv-vtophys.o \
	os-interface.o os-mlock.o os-pci.o os-registry.o os-usermap.o \
	nv-modeset-interface.o nv-pci-table.o nv-kthread-q.o nv-memdbg.o \
	nv-report-err.o nv-report-gpu-op-event.o nv-msi.o nv-caps.o nv_uvm_interface.o

modules: conftest
	$(MAKE) -C $(KDIR) M=$(PWD) NV_STOCK_SRC=$(NV_STOCK_SRC) modules

clean:
	$(MAKE) -C $(KDIR) M=$(PWD) clean
	rm -f nv-kernel.o forge_nv_os_core.o forge_nv_dead_stubs.o nv_compiler.h
