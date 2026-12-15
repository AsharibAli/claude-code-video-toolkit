# Choosing a Blender worker by time to delivery

For a single expression change, start on the local machine. For a sequence, compare the whole session through the last returned image and shutdown. A warm GPU frame alone omits the largest risk we saw on the portrait job. Two attempts returned no images and accounted for two thirds of the bill.

These are results from 14 and 15 December 2026 on one MacBook Air M4 and temporary Secure Cloud workers. Prices are historical. The calculations use saved timings and posted receipts. Recompute the landscape and portrait totals offline with `python3 docs/blender/benchmarks/costs.py`. It reads only the adjacent CSVs. No provider account or Blender installation is needed.

## A quick change at 640 by 360

The [local kitchen test](kitchen.md) took 0.971 s to get ready and 0.991 s for the first image. The next 17 requests had a median of 0.861 s. Keep the scene loaded for adjacent poses and check a short range before spending time on a full render.

A [different animated scene](secure-pod.md#matched-timings) had enough work per frame to recover a cold RTX 4090 start after 37 frames. Across 120 matched requests, readiness plus requests took 685.88 s locally and 500.31 s remotely. That crossover belongs to that scene, image and host. It excludes seven extra remote checks. Do not apply it to the kitchen.

## A matched 1920 by 1080 review

We matched the closed session records to the [individual requests](cycles-1080.csv) by run and scene revision. Each sample requested the same 16 images, including frame 1 twice, at up to 32 adaptive Cycles samples with denoising. The local worker used four CPU threads. The [session totals](sessions.csv) include preflight, startup, all returned images and cleanup. First image includes readiness. Its request is also part of the render and other request totals, so do not add it again. Times are seconds.

| Worker | Ready | First image | Render calls | Other request time | Complete session | Billed | Posted USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| M4 CPU | 0.79 | 65.65 | 1,356.52 | 2.33 | 1,359.92 | n/a | n/a |
| RTX 4090 | 60.52 | 70.22 | 110.13 | 14.20 | 186.13 | 182.746 | 0.045526 |
| RTX 5090 | 48.97 | 57.18 | 83.61 | 14.89 | 148.74 | 145.845 | 0.056312 |

Readiness includes provisioning and input sync. Those took 47.82 and 6.88 s on the 4090, and 28.03 and 14.96 s on the 5090. Other request time includes evaluation, edits, transfers and local file handling. The remaining 0.28 to 1.28 s per session includes work between calls and cleanup. The lease starts after local preflight. Compare sessions using the same clock, from entry into the session loop to the closed status after cleanup. The provider bills on a separate clock. Local energy and labour are outside these prices.

For this sample, the 4090 cost less and the 5090 saved 37.39 s for about one cent more. Even the CPU delivered the first image sooner than the 4090. Local load varied and we have no matched Metal run for this scene. Inspect returned images before changing devices. The [image check](secure-pod.md#full-sequence-and-cost) found a peak CPU to GPU difference of 163 RGB levels.

The **168-frame batch** used a fresh 5090 session. It took 1,063.69 s from session start to close, including 25.10 s to get ready. The outer command took 1,063.87 s. The render calls used 869.65 s. The remaining request time was 167.16 s for 508.22 MB of PNGs and other work. All frames arrived without retries. Frame 162 took 21.73 s to return despite a 5.24 s render call. The extra time was not isolated to a single cause. The provider billed 1,059.903 s and posted $0.410629, about $0.00244 per delivered frame. There is no matching 168-frame local run.

## Two 1080 by 1920 portrait scenes

On the [14 matched poses](portrait.csv), use the source resolution. The review preset changes the width to 1920. The [run clocks](portrait-runs.csv) use the saved timestamps before rounding to hundredths of a second. Each local Metal process recorded elapsed time through its last saved PNG, 181.193 s for nine poses and 93.595 s for five. Together that is **274.79 s** including startup and loading, compared with 272.68 s inside the requests. This sum excludes process exit and the interval between launches.

The successful 5090 lease lasted **244.56 s**. It took 137.21 s to connect and 12.49 s to sync. Rendering used 72.53 s and the rest of the requests used 14.53 s. About 7.8 s remained for worker startup, shutdown and other overhead. A single lease served both scenes. Its duration excludes local preflight. All 14 images arrived without a frame retry. The minimum paired structural similarity was 0.999449. The 30.22 s difference between those two clocks is small enough that another cold start could erase it.

The [two failed starts and one success](portrait.md#what-runpod-charged) used **730.58 lease seconds** in all, excluding time between attempts. The provider billed 727.661 s. The final charges were $0.187553 for failures plus $0.094447 for success, or **$0.02014 per delivered image** across all attempts. Early receipts understated this total. Check the billed duration again after posting.

For a short portrait set on a similar Mac, use Metal first. If a batch justifies a remote trial, measure the current local baseline and include a failed start in the time and cost estimate. Keep the first frame of each new process separate. Use the same delivery resolution, settings and seed on both devices. Follow the [session limits](../../blender-cloud-studio.md#runpod-rehearsal-and-limits) before any lease or transfer.
