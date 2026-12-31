KDIR ?= /lib/modules/$(shell uname -r)/build

all:
	$(MAKE) -C $(KDIR) M=$(CURDIR) KBUILD_EXTRA_SYMBOLS=$(CURDIR)/stock_nvidia.symvers modules

clean:
	$(MAKE) -C $(KDIR) M=$(CURDIR) clean
	rm -f forge_nv_core.o nv-modeset-kernel.o
