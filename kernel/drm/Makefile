# SPDX-License-Identifier: MIT
KDIR ?= /lib/modules/$(shell uname -r)/build
NV_SRC ?= /usr/src/nvidia-620.70.10
DRM_CORE_OBJ ?= $(CURDIR)/../drm-core/build/forge_nv_drm_core.o_shipped
SYMVERS ?= $(CURDIR)/stock_modeset.symvers

all:
	$(MAKE) -C $(KDIR) M=$(CURDIR) \
		KBUILD_EXTRA_SYMBOLS=$(SYMVERS) \
		NV_SRC=$(NV_SRC) \
		DRM_CORE_OBJ=$(DRM_CORE_OBJ) \
		modules

clean:
	$(MAKE) -C $(KDIR) M=$(CURDIR) clean
	rm -f forge_nv_drm_core.o
