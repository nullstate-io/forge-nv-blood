# We Rebuilt the Linux RTX 5090 Driver Layer for One PC

By Ian Miles and Antigravity.

If you build a Linux gaming rig around an RTX 5090 and a Ryzen 9 9950X3D, the stock NVIDIA driver treats it like a server rack. It hauls around code for multi-GPU racks, NVLink switches, Tegra boards, and old chips you do not own. Worse, it spreads GPU interrupt traffic across the 3D V-Cache cores your games want to themselves. And stock Sunshine streaming on X11 flat-out rejects ten-bit HDR, kicking you back to eight-bit SDR.

I wanted a driver built for one desktop PC instead of a whole hardware catalog. Working with Antigravity, we wrote `forge-nv-blood`: a lean RTX 5090 Linux driver layer and zero-copy ten-bit HDR streaming engine in Blood. We skipped porting NVIDIA's C driver line by line and started from the hardware sitting in this box.

## Where the Gains Landed

The biggest jump hit when playing and streaming together. Live-streaming Cyberpunk 2077 at 4K 120 over Moonlight pushed average frame rate from 153.13 to 171.54 FPS. That is twelve percent faster while doing the exact same work. The worst stutters climbed by 12.3%, p99.9 frametime fell from 10.594 to 9.178 ms, and network dropped frames went from 0.33% to zero. On the receiving Mac, decode time dropped from 5.74 to 3.36 ms.

Standalone games moved the right way too. We pinned all eight GPU interrupt vectors and driver threads to the frequency CCD, keeping the V-Cache cores free for games. In Cyberpunk 2077 1080p Low, 0.1% lows jumped from 83.42 to 108.58 FPS. In DOOM: The Dark Ages on `Hebeth`, average frame rate climbed from 94.85 to 96.30 FPS, with 0.1% lows up from 64.86 to 66.69. In Clair Obscur: Expedition 33, 0.1% lows hit 72.78 FPS, edging past both Stock and Tuned Stock.

## Ten-Bit HDR Without the X11 Bottleneck

Stock Sunshine on X11 fails inside its CUDA converter whenever ten-bit frames show up. So we bypassed X11 and NvFBC completely. Our Blood Vulkan layer exports frames straight out of GPU memory over a file descriptor into our Blood NVENC encoder.

On Blackwell silicon, 4K ten-bit HDR AV1 encodes in 1.580 ms with spatial AQ off at preset P1. HEVC Main 10 finishes in 1.589 ms. A 240 Hz frame lasts 4.17 ms, so the encoder finishes with more than half a frame left over. Running live inside Cyberpunk 2077, the bridge captured 6,100 consecutive 4K ten-bit HDR AV1 frames directly from the game's Vulkan swapchain. During our 3,000-frame benchmark run, it averaged 2.264 ms per frame while holding 157.76 FPS. That beats Stock Sunshine's eight-bit SDR NvFBC capture by three percent.

## How Small We Made It

We wrote a custom compiler path called `tools/blood-kbuild` so Blood runs inside Linux Ring-0 kernel space with no red zone, no floating-point registers, and no libc. Then we deleted 34 dead C files and replaced 14,732 lines of unused code with 169 small Blood stubs. The resident `nvidia.ko` kernel module dropped by 106,496 bytes compared to stock. Every binary check matched: all 79 UVM symbols and all 8 modeset symbols line up cleanly, so Proton, DXVK, VKD3D-Proton, CUDA, and Vulkan run out of the box.

The two userspace streaming binaries are tiny. The Vulkan layer weighs 119 KB and links only `libc.so.6`. The NVENC encoder weighs 219 KB and links only `libc.so.6`. Nothing else is bundled inside them. The custom kernel modules never overwrite `/lib/modules` or your boot image, and a hardware watchdog recovered from a controlled kernel panic back to stock in 26 seconds.

## The Honest Catch

This project does not replace every byte of NVIDIA's stack. Blackwell still checks cryptographic signatures on NVIDIA's GSP firmware inside silicon, so that signed firmware stays. Our live kernel layer also keeps the prebuilt `620.70.10` RM core binary for now. Clean-room Blood replacements for the GSP RPC ring and VRAM allocator already pass simulation tests, yet they have not booted live silicon.

There are two rough edges left on the streaming side. Uncapped game splash screens push frames faster than the encoder drains them, filling the socket queue and bloating capture latency until the game settles. A single-slot mailbox fixes that cleanly. Meanwhile, stock X11 Sunshine still logs seven `setpriority` warnings and refuses ten-bit HDR until our zero-copy Blood pipeline replaces its capture path.

## Why It Matters

People treat Linux GPU drivers as untouchable vendor monoliths. They are not. One RTX 5090 workstation ran faster, stuttered less, dropped zero network frames at 4K 120, and unlocked real 4K ten-bit HDR AV1 capture using a pair of tiny binaries. Every script, test, raw JSON trace, and crash-recovery guard sits out in the open. Pull the repo and check the numbers yourself at https://github.com/nullstate-io/forge-nv-blood.
