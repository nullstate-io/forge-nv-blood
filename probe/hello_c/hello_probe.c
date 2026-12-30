#include <linux/module.h>
#include <linux/kernel.h>
static int __init hp_init(void) { return 0; }
static void __exit hp_exit(void) {}
module_init(hp_init);
module_exit(hp_exit);
MODULE_LICENSE("Dual MIT/GPL");
