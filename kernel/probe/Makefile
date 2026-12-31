KDIR ?= /lib/modules/$(shell uname -r)/build
BLOOD_KBUILD ?= $(CURDIR)/../../tools/blood-kbuild/build/blood-kbuild
CORE_PKG ?= $(CURDIR)/../core
IR_DIR ?= $(CURDIR)/../core/build/ir

all: forge_nv_core.o_shipped
	$(MAKE) -C $(KDIR) M=$(CURDIR) modules

forge_nv_core.o_shipped:
	$(BLOOD_KBUILD) --target x86_64-unknown-linux-kernel $(CORE_PKG) -o $@ --keep-ir $(IR_DIR)

clean:
	$(MAKE) -C $(KDIR) M=$(CURDIR) clean
	rm -f forge_nv_core.o_shipped forge_nv_core.o
