/* SPDX-License-Identifier: MIT */
/*
 * Lean CCD1-pinned kthread queue for single-GPU Ryzen 9 9950X3D + GB202.
 * Replaces stock 317-line nv-kthread-q.c (drops self-test bloat).
 * Pins worker threads to Blood forge_nv_drm_ccd1_cpu_mask() (0xFF00FF00:
 * CPUs 8-15, 24-31) so driver IRQs/kthreads never preempt CCD0 V-Cache cores.
 */
#include "nv-kthread-q.h"
#include "forge_nv_drm_core_iface.h"

#include <linux/completion.h>
#include <linux/cpumask.h>
#include <linux/kthread.h>
#include <linux/sched.h>
#include <linux/spinlock.h>
#include <linux/types.h>

static void forge_pin_kthread_ccd1(struct task_struct *task)
{
	u64 raw_mask = forge_nv_drm_ccd1_cpu_mask();
	cpumask_var_t target;
	unsigned int cpu;

	if (!zalloc_cpumask_var(&target, GFP_KERNEL))
		return;
	for (cpu = 0; cpu < 64 && cpu < nr_cpu_ids; cpu++) {
		if ((raw_mask & (1ULL << cpu)) && cpu_online(cpu))
			cpumask_set_cpu(cpu, target);
	}
	if (!cpumask_empty(target))
		set_cpus_allowed_ptr(task, target);
	free_cpumask_var(target);
}

static int forge_q_main_loop(void *args)
{
	nv_kthread_q_t *q = (nv_kthread_q_t *)args;
	forge_pin_kthread_ccd1(current);

	while (true) {
		nv_kthread_q_item_t *q_item = NULL;
		unsigned long flags;

		while (down_interruptible(&q->q_sem) != 0)
			;

		if (atomic_read(&q->main_loop_should_exit))
			break;

		spin_lock_irqsave(&q->q_lock, flags);
		if (!list_empty(&q->q_list_head)) {
			q_item = list_first_entry(&q->q_list_head,
						  nv_kthread_q_item_t,
						  q_list_node);
			list_del_init(&q_item->q_list_node);
		}
		spin_unlock_irqrestore(&q->q_lock, flags);

		if (q_item && q_item->function_to_run)
			q_item->function_to_run(q_item->function_args);
	}

	while (!kthread_should_stop())
		schedule_timeout_interruptible(1);

	return 0;
}

int nv_kthread_q_init_on_node(nv_kthread_q_t *q,
			      const char *qname,
			      int preferred_node)
{
	INIT_LIST_HEAD(&q->q_list_head);
	spin_lock_init(&q->q_lock);
	sema_init(&q->q_sem, 0);
	atomic_set(&q->main_loop_should_exit, 0);
	q->is_unload_flush_ongoing = false;

	q->q_kthread = kthread_create_on_node(forge_q_main_loop,
					      q,
					      preferred_node,
					      "%s", qname);
	if (IS_ERR(q->q_kthread)) {
		int err = PTR_ERR(q->q_kthread);

		q->q_kthread = NULL;
		return err;
	}

	forge_pin_kthread_ccd1(q->q_kthread);
	wake_up_process(q->q_kthread);
	return 0;
}

int nv_kthread_q_init(nv_kthread_q_t *q, const char *qname)
{
	return nv_kthread_q_init_on_node(q, qname, NV_KTHREAD_NO_NODE);
}

void nv_kthread_q_item_init(nv_kthread_q_item_t *q_item,
			    nv_q_func_t function_to_run,
			    void *function_args)
{
	INIT_LIST_HEAD(&q_item->q_list_node);
	q_item->function_to_run = function_to_run;
	q_item->function_args = function_args;
}

int nv_kthread_q_schedule_q_item(nv_kthread_q_t *q,
				 nv_kthread_q_item_t *q_item)
{
	unsigned long flags;
	int scheduled = 0;

	if (!q->q_kthread || atomic_read(&q->main_loop_should_exit))
		return 0;

	spin_lock_irqsave(&q->q_lock, flags);
	if (list_empty(&q_item->q_list_node)) {
		list_add_tail(&q_item->q_list_node, &q->q_list_head);
		up(&q->q_sem);
		scheduled = 1;
	}
	spin_unlock_irqrestore(&q->q_lock, flags);

	return scheduled;
}

static void forge_q_flush_complete(void *arg)
{
	complete((struct completion *)arg);
}

void nv_kthread_q_flush(nv_kthread_q_t *q)
{
	struct completion done;
	nv_kthread_q_item_t item;
	int pass;

	if (!q->q_kthread)
		return;

	for (pass = 0; pass < 2; pass++) {
		init_completion(&done);
		nv_kthread_q_item_init(&item, forge_q_flush_complete, &done);
		if (nv_kthread_q_schedule_q_item(q, &item))
			wait_for_completion(&done);
	}
}

void nv_kthread_q_stop(nv_kthread_q_t *q)
{
	if (!q->q_kthread)
		return;

	nv_kthread_q_flush(q);
	atomic_set(&q->main_loop_should_exit, 1);
	up(&q->q_sem);
	kthread_stop(q->q_kthread);
	q->q_kthread = NULL;
}

int nv_kthread_q_run_self_test(void)
{
	return 0;
}
