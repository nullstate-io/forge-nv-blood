/*
 * SPDX-FileCopyrightText: Copyright (c) 2018 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
 * SPDX-License-Identifier: MIT
 *
 * Permission is hereby granted, free of charge, to any person obtaining a
 * copy of this software and associated documentation files (the "Software"),
 * to deal in the Software without restriction, including without limitation
 * the rights to use, copy, modify, merge, publish, distribute, sublicense,
 * and/or sell copies of the Software, and to permit persons to whom the
 * Software is furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in
 * all copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL
 * THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
 * FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
 * DEALINGS IN THE SOFTWARE.
 */

#include "nv-msi.h"
#include "nv-proto.h"
#include <linux/cpumask.h>
#include <linux/interrupt.h>
#include "forge_nv_os_core_iface.h"

#if defined(NV_LINUX_PCIE_MSI_SUPPORTED)
void NV_API_CALL nv_init_msi(nv_state_t *nv)
{
    nv_linux_state_t *nvl = NV_GET_NVL_FROM_NV_STATE(nv);
    int rc = 0;

    rc = pci_enable_msi(nvl->pci_dev);
    if (rc == 0)
    {
        nv->interrupt_line = nvl->pci_dev->irq;
        nv->flags |= NV_FLAG_USES_MSI;
        nvl->num_intr = 1;
        NV_KZALLOC(nvl->irq_count, sizeof(nv_irq_count_info_t) * nvl->num_intr);

        if (nvl->irq_count == NULL)
        {
            nv->flags &= ~NV_FLAG_USES_MSI;
            NV_DEV_PRINTF(NV_DBG_ERRORS, nv,
                      "Failed to allocate counter for MSI entry; "
                      "falling back to PCIe virtual-wire interrupts.\n");
        }
        else
        {
            nvl->current_num_irq_tracked = 0;
        }
    }
    else
    {
        nv->flags &= ~NV_FLAG_USES_MSI;
        if (nvl->pci_dev->irq != 0)
        {
            NV_DEV_PRINTF(NV_DBG_ERRORS, nv,
                      "Failed to enable MSI; "
                      "falling back to PCIe virtual-wire interrupts.\n");
        }
    }

    return;
}

void NV_API_CALL nv_init_msix(nv_state_t *nv)
{
    nv_linux_state_t *nvl = NV_GET_NVL_FROM_NV_STATE(nv);
    int num_intr = 0;
    struct msix_entry *msix_entries;
    int rc = 0;
    int i;

    NV_SPIN_LOCK_INIT(&nvl->msix_isr_lock);

    rc = os_alloc_mutex(&nvl->msix_bh_mutex);
    if (rc != 0)
        goto failed;

    num_intr = nv_get_max_irq(nvl->pci_dev);
    if (num_intr <= 0)
    {
        NV_DEV_PRINTF(NV_DBG_ERRORS, nv, "Invalid MSI-X vector count %d.\n", num_intr);
        goto failed;
    }

    if (num_intr > NV_RM_MAX_MSIX_LINES)
    {
        NV_DEV_PRINTF(NV_DBG_INFO, nv, "Reducing MSI-X count from %d to the "
                               "driver-supported maximum %d.\n", num_intr, NV_RM_MAX_MSIX_LINES);
        num_intr = NV_RM_MAX_MSIX_LINES;
    }

    NV_KMALLOC(nvl->msix_entries, sizeof(struct msix_entry) * num_intr);
    if (nvl->msix_entries == NULL)
    {
        NV_DEV_PRINTF(NV_DBG_ERRORS, nv, "Failed to allocate MSI-X entries.\n");
        goto failed;
    }

    for (i = 0, msix_entries = nvl->msix_entries; i < num_intr; i++, msix_entries++)
    {
        msix_entries->entry = i;
    }

    NV_KZALLOC(nvl->irq_count, sizeof(nv_irq_count_info_t) * num_intr);

    if (nvl->irq_count == NULL)
    {
        NV_DEV_PRINTF(NV_DBG_ERRORS, nv, "Failed to allocate counter for MSI-X entries.\n");
        goto failed;
    }
    else
    {
        nvl->current_num_irq_tracked = 0;
    }
    rc = nv_pci_enable_msix(nvl, num_intr);
    if (rc != NV_OK)
        goto failed;

    /*
     * Opt-in (forge_affinity_cpus): spread MSI-X vectors round-robin over the
     * online CPUs of the user's cpulist. Unset keeps upstream behavior (no
     * affinity hints).
     */
    if (nvl->num_intr > 0 && forge_nv_affinity_cpus() != NULL)
    {
        u32 n_intr = (nvl->num_intr > NV_RM_MAX_MSIX_LINES) ? (u32)NV_RM_MAX_MSIX_LINES : (u32)nvl->num_intr;
        u32 pinned = 0U;
        unsigned int n_cpus;
        cpumask_var_t pin_mask;

        if (zalloc_cpumask_var(&pin_mask, GFP_KERNEL))
        {
            cpumask_and(pin_mask, forge_nv_affinity_cpus(), cpu_online_mask);
            n_cpus = cpumask_weight(pin_mask);
            for (i = 0; n_cpus > 0 && i < (int)n_intr; i++)
            {
                unsigned int target_cpu = cpumask_nth((unsigned int)i % n_cpus, pin_mask);

                if (target_cpu < nr_cpu_ids &&
                    irq_set_affinity_hint(nvl->msix_entries[i].vector,
                                          cpumask_of(target_cpu)) == 0)
                {
                    pinned++;
                }
            }
            free_cpumask_var(pin_mask);
        }
        atomic_set(&forge_nv_msix_vectors_pinned, (int)pinned);
    }

    nv->flags |= NV_FLAG_USES_MSIX;
    return;

failed:
    nv->flags &= ~NV_FLAG_USES_MSIX;

    if (nvl->msix_entries)
    {
        NV_KFREE(nvl->msix_entries, sizeof(struct msix_entry) * num_intr);
        nvl->msix_entries = NULL;
    }

    if (nvl->irq_count)
    {
        NV_KFREE(nvl->irq_count, sizeof(nv_irq_count_info_t) * num_intr);
        nvl->irq_count = NULL;
    }

    if (nvl->msix_bh_mutex)
    {
        os_free_mutex(nvl->msix_bh_mutex);
        nvl->msix_bh_mutex = NULL;
    }
    NV_DEV_PRINTF(NV_DBG_ERRORS, nv, "Failed to enable MSI-X.\n");
}

void forge_nv_clear_msix_affinity(void *nvl_ptr)
{
    nv_linux_state_t *nvl = (nv_linux_state_t *)nvl_ptr;
    u32 max_pin;
    u32 i;

    /* forge_affinity_cpus is read-only (0444): unset means no hints were set. */
    if (forge_nv_affinity_cpus() == NULL)
        return;
    if (!nvl || !nvl->msix_entries || nvl->num_intr <= 0)
        return;

    max_pin = (nvl->num_intr > NV_RM_MAX_MSIX_LINES) ? (u32)NV_RM_MAX_MSIX_LINES : (u32)nvl->num_intr;
    for (i = 0; i < max_pin; i++)
    {
        irq_set_affinity_hint(nvl->msix_entries[i].vector, NULL);
    }
    atomic_set(&forge_nv_msix_vectors_pinned, 0);
}

NvS32 NV_API_CALL nv_request_msix_irq(nv_linux_state_t *nvl)
{
    int i;
    int j;
    struct msix_entry *msix_entries;
    int rc = NV_ERR_INVALID_ARGUMENT;
    nv_state_t *nv = NV_STATE_PTR(nvl);

    for (i = 0, msix_entries = nvl->msix_entries; i < nvl->num_intr;
         i++, msix_entries++)
    {
        rc = request_threaded_irq(msix_entries->vector, nvidia_isr_msix,
                                  nvidia_isr_msix_kthread_bh, nv_default_irq_flags(nv),
                                  nv_device_name, (void *)nvl);
        if (rc)
        {
            forge_nv_clear_msix_affinity(nvl);
            for( j = 0; j < i; j++)
            {
                free_irq(nvl->msix_entries[j].vector, (void *)nvl);
            }
            break;
        }
    }

    return rc;
}
#endif
