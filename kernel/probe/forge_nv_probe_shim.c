// SPDX-License-Identifier: GPL-2.0
#include <linux/dma-mapping.h>
#include <linux/fs.h>
#include <linux/io.h>
#include <linux/miscdevice.h>
#include <linux/module.h>
#include <linux/pci.h>
#include <linux/spinlock.h>
#include <linux/uaccess.h>
#include "forge_nv_probe_uapi.h"
#define FORGE_NV_VENDOR_ID 0x10de
#define FORGE_NV_DEVICE_GB202 0x2b85
#define FORGE_NV_BAR0_MAP_LEN 4096U
#define FORGE_NV_DMA_PAGE_LEN 4096U
/* Blood Ring-0 core entry points (forge_nv_core.o_shipped). */
extern u32 forge_nv_core_abi_version(void);
extern int forge_nv_core_boot_info(struct forge_nv_boot0_decoded *out);
extern int forge_nv_core_state_step(struct forge_nv_state_snapshot *snap, u32 event);
extern int forge_nv_core_dma_selftest(u32 ring_bytes, struct forge_nv_dma_result *out);
extern int forge_nv_core_slab_selftest(struct forge_nv_slab_result *out);
extern int forge_nv_core_timeline_selftest(struct forge_nv_timeline_result *out);
u32 forge_nv_mmio_r32(u32 offset);
void forge_nv_mmio_w32(u32 offset, u32 val);
void forge_nv_fence_mb(void);
u32 forge_nv_dma_r32(u32 word_idx);
void forge_nv_dma_w32(u32 word_idx, u32 val);
void forge_nv_kernel_trap(s32 code);
static struct {
	struct pci_dev *pdev;
	void __iomem *bar0;
	u64 bar0_phys, bar1_phys, bar1_size;
	void *dma_cpu;
	dma_addr_t dma_handle;
	spinlock_t lock;
} g_dev;
u32 forge_nv_mmio_r32(u32 offset)
{
	if (!g_dev.bar0 || (offset & 3U) || offset > (FORGE_NV_BAR0_MAP_LEN - 4U))
		return 0xFFFFFFFFU;
	return readl(g_dev.bar0 + offset);
}
void forge_nv_mmio_w32(u32 offset, u32 val)
{
	pr_warn_ratelimited("forge_nv_probe: blocked BAR0 write off=0x%x val=0x%x\n", offset, val);
}
void forge_nv_fence_mb(void) { mb(); }
u32 forge_nv_dma_r32(u32 word_idx)
{
	u32 *w = g_dev.dma_cpu;
	return (!w || word_idx >= (FORGE_NV_DMA_PAGE_LEN / 4U)) ? 0U : READ_ONCE(w[word_idx]);
}
void forge_nv_dma_w32(u32 word_idx, u32 val)
{
	u32 *w = g_dev.dma_cpu;
	if (w && word_idx < (FORGE_NV_DMA_PAGE_LEN / 4U))
		WRITE_ONCE(w[word_idx], val);
}
void forge_nv_kernel_trap(s32 code)
{
	pr_err("forge_nv_probe: Blood kernel trap code=%d\n", code);
	BUG();
}
static long forge_nv_probe_ioctl(struct file *filp, unsigned int cmd, unsigned long arg)
{
	void __user *uarg = (void __user *)arg;
	unsigned long flags;
	int ret;
	switch (cmd) {
	case FORGE_NV_IOC_INFO: {
		struct forge_nv_probe_info info = {
			.abi_version = forge_nv_core_abi_version(),
			.bar0_map_bytes = FORGE_NV_BAR0_MAP_LEN,
			.bar0_phys = g_dev.bar0_phys,
			.bar1_phys = g_dev.bar1_phys,
			.bar1_size = g_dev.bar1_size,
			.dma_addr = (u64)g_dev.dma_handle,
		};
		spin_lock_irqsave(&g_dev.lock, flags);
		ret = forge_nv_core_boot_info(&info.boot);
		spin_unlock_irqrestore(&g_dev.lock, flags);
		if (ret)
			return ret;
		return copy_to_user(uarg, &info, sizeof(info)) ? -EFAULT : 0;
	}
	case FORGE_NV_IOC_STATE_STEP: {
		struct forge_nv_state_req req;
		if (copy_from_user(&req, uarg, sizeof(req)))
			return -EFAULT;
		spin_lock_irqsave(&g_dev.lock, flags);
		ret = forge_nv_core_state_step(&req.snap, req.event);
		spin_unlock_irqrestore(&g_dev.lock, flags);
		return ret ? ret : (copy_to_user(uarg, &req, sizeof(req)) ? -EFAULT : 0);
	}
	case FORGE_NV_IOC_DMA_TEST: {
		struct forge_nv_dma_req req;
		if (copy_from_user(&req, uarg, sizeof(req)))
			return -EFAULT;
		spin_lock_irqsave(&g_dev.lock, flags);
		memset(g_dev.dma_cpu, 0, FORGE_NV_DMA_PAGE_LEN);
		ret = forge_nv_core_dma_selftest(req.ring_bytes, &req.result);
		spin_unlock_irqrestore(&g_dev.lock, flags);
		return copy_to_user(uarg, &req, sizeof(req)) ? -EFAULT : ret;
	}
	case FORGE_NV_IOC_SLAB_TEST: {
		struct forge_nv_slab_result res;
		ret = forge_nv_core_slab_selftest(&res);
		return copy_to_user(uarg, &res, sizeof(res)) ? -EFAULT : ret;
	}
	case FORGE_NV_IOC_TIMELINE_TEST: {
		struct forge_nv_timeline_result res;
		ret = forge_nv_core_timeline_selftest(&res);
		return copy_to_user(uarg, &res, sizeof(res)) ? -EFAULT : ret;
	}
	default:
		return -ENOTTY;
	}
}
static const struct file_operations forge_nv_probe_fops = {
	.owner = THIS_MODULE,
	.unlocked_ioctl = forge_nv_probe_ioctl,
};
static struct miscdevice forge_nv_probe_misc = {
	.minor = MISC_DYNAMIC_MINOR,
	.name = "forge_nv_probe",
	.fops = &forge_nv_probe_fops,
	.mode = 0600,
};
static int __init forge_nv_probe_init(void)
{
	int ret;
	spin_lock_init(&g_dev.lock);
	g_dev.pdev = pci_get_device(FORGE_NV_VENDOR_ID, FORGE_NV_DEVICE_GB202, NULL);
	if (!g_dev.pdev)
		return -ENODEV;
	g_dev.bar0_phys = pci_resource_start(g_dev.pdev, 0);
	g_dev.bar1_phys = pci_resource_start(g_dev.pdev, 1);
	g_dev.bar1_size = pci_resource_len(g_dev.pdev, 1);
	g_dev.bar0 = ioremap(g_dev.bar0_phys, FORGE_NV_BAR0_MAP_LEN);
	if (!g_dev.bar0) { ret = -ENOMEM; goto err_put; }
	g_dev.dma_cpu = dma_alloc_coherent(&g_dev.pdev->dev, FORGE_NV_DMA_PAGE_LEN,
					   &g_dev.dma_handle, GFP_KERNEL);
	if (!g_dev.dma_cpu) { ret = -ENOMEM; goto err_unmap; }
	ret = misc_register(&forge_nv_probe_misc);
	if (ret)
		goto err_dma;
	pr_info("forge_nv_probe: loaded abi=%u bar0=0x%llx bar1=%llu MiB dma=0x%llx\n",
		forge_nv_core_abi_version(), g_dev.bar0_phys, g_dev.bar1_size >> 20, (u64)g_dev.dma_handle);
	return 0;
err_dma:
	dma_free_coherent(&g_dev.pdev->dev, FORGE_NV_DMA_PAGE_LEN, g_dev.dma_cpu, g_dev.dma_handle);
err_unmap:
	iounmap(g_dev.bar0);
err_put:
	pci_dev_put(g_dev.pdev);
	return ret;
}
static void __exit forge_nv_probe_exit(void)
{
	misc_deregister(&forge_nv_probe_misc);
	dma_free_coherent(&g_dev.pdev->dev, FORGE_NV_DMA_PAGE_LEN, g_dev.dma_cpu, g_dev.dma_handle);
	iounmap(g_dev.bar0);
	pci_dev_put(g_dev.pdev);
	pr_info("forge_nv_probe: unloaded cleanly\n");
}
module_init(forge_nv_probe_init);
module_exit(forge_nv_probe_exit);
MODULE_LICENSE("GPL");
MODULE_AUTHOR("Ian Miles");
MODULE_DESCRIPTION("Forge Stage 1 Ring-0 Blood GB202 probe module");
