/* SPDX-License-Identifier: GPL-2.0 */
#ifndef FORGE_NV_OS_CORE_IFACE_H
#define FORGE_NV_OS_CORE_IFACE_H

/* Reuse the canonical forge-nv-blood OS core @repr(C) ABI header directly to prevent drift. */
#ifdef __KERNEL__
#include <linux/string.h>
#endif
#include "../nv-core/forge_nv_os_core.h"

/* Global Blood-native telemetry struct defined in nv.c. */
extern struct forge_nv_os_stats g_forge_nv_stats;

/* Helper in nv-msi.c to clear MSI-X affinity hints on teardown. */
struct nv_linux_state_t;
void forge_nv_clear_msix_affinity(void *nvl_ptr);

static inline u32 forge_nv_os_regkey_id_by_name(const char *name)
{
	if (!name)
		return FORGE_NV_REGKEY_UNKNOWN;
	if (strcmp(name, "EnableResizableBar") == 0)
		return FORGE_NV_REGKEY_ENABLE_RESIZABLE_BAR;
	if (strcmp(name, "EnablePCIERelaxedOrderingMode") == 0)
		return FORGE_NV_REGKEY_ENABLE_PCIE_RELAXED_ORDERING;
	if (strcmp(name, "InitializeSystemMemoryAllocations") == 0)
		return FORGE_NV_REGKEY_INIT_SYSMEM_ALLOCATIONS;
	if (strcmp(name, "EnableGpuFirmwareLogs") == 0)
		return FORGE_NV_REGKEY_ENABLE_GPU_FW_LOGS;
	if (strcmp(name, "DynamicPowerManagement") == 0)
		return FORGE_NV_REGKEY_DYNAMIC_POWER_MANAGEMENT;
	if (strcmp(name, "UsePageAttributeTable") == 0)
		return FORGE_NV_REGKEY_USE_PAGE_ATTRIBUTE_TABLE;
	return FORGE_NV_REGKEY_UNKNOWN;
}

#endif /* FORGE_NV_OS_CORE_IFACE_H */
