# A first Secure Cloud comparison

**Observed, 14 December 2026.** A self-contained animated character scene on a MacBook Air M4,
macOS 27.0.1, four CPU render threads, and one Runpod Secure RTX 4090 in EU-RO-1, driver
595.112.13. Blender 5.3.0 build 02f0899d78e3 on both, Cycles inspect at 640 × 360,
two samples, denoising, seed 24, persistent data. The local baseline uses CPU.
Apple Metal and production resolutions remain unmeasured.

## What to repeat

Use [the studio procedure](../../blender-cloud-studio.md#runpod-rehearsal-and-limits)
with an approved lease and the same packed scene on both systems. Compare revision,
Blender build and per-frame settings. Record the first frame separately. Sample a range
and several poses across cuts. Include the returned PNG on the controller in latency.
Inspect matched frames and measure mean absolute RGB differences. Keep the private
scene, images and full receipts with the production. These measurements describe one
run. The kitchen example is a public workload for repeating the method.

## What happened during setup

The tested launcher used a temporary SSH identity and a pinned Linux amd64 Ubuntu 24.04
image. It installed the libraries in the Pod recipe, verified the official Blender
archive against the same SHA256 and waited for Blender and the GPU before upload.
This avoided publishing a registry image. This private trial launcher also multiplexed
SSH connections. The stock CLI expects the prebuilt image and account keys.

* The GPU appeared in the catalog with low availability. Verify the price and capacity
  immediately before each lease. This run used $0.89 per GPU hour.
* A direct SSH address arrived before the container accepted exec requests. The exec
  endpoint returned HTTP 409, then the host key file was absent while packages installed.
  Wait for the key through the provider API before pinning it. Keep strict host verification.
* Runpod accepted stopAt on the initial POST. Send it there as well as verifying the
  schedule after allocation. A scheduled stop still requires cleanup.
* The Pod took 152.51 s through software installation and the readiness check.
  Sync took 3.26 s and remote Blender startup took 2.67 s. Total readiness including
  local preflight and API calls was 166.99 s. Local readiness took 4.18 s.
* The first returned frame took 4.86 s on the Pod and 8.93 s locally after readiness.
  Confirm the actual device. The worker enabled only OptiX, returned Blender compute
  contexts and a separate nvidia-smi pmon sample showed nonzero SM activity on the
  worker PID. This does not isolate time in individual kernels.

## Reusing the environment

**Recommended.** Bake Blender and its shared libraries into a versioned image and
reference its digest from a [Pod template](https://docs.runpod.io/pods/templates/overview).
Image pull time still matters. Measure it on a fresh machine. Keep credentials and
production data out of the image. Keep the process running within a bounded lease
to retain in-memory scene data. On a new lease restore the base scene and edits.

The [container disk](https://docs.runpod.io/pods/storage/types) is disposable.
A volume disk survives stops but is lost on termination and costs more while stopped.
A network volume survives Pod deletion. For large immutable assets, compare a
[global volume](https://docs.runpod.io/storage/globalvolume/overview) with private
object storage. Check operation charges and read consistency at mount time. Keep
working files local to the worker and copy durable checkpoints off the Pod.

## Matched timings

The local worker produced 300 frames. The lease allowed 120 matching frames plus
seven extra spot checks, including three later poses. Use frame 1 as cold and the
sequential results for frames 2 through 120 as warm. The extra checks ran between
frame 1 and the sequence on the Pod. Each side used one process. No retries.
[Paired frame timings](secure-pod.csv) are seconds, rounded to six decimal places.

| Measurement | M4 CPU | RTX 4090 |
|---|---:|---:|
| Warm request median | 5.379 | 2.759 |
| Warm request p95, nearest rank | 8.385 | 2.890 |
| Median render call | 5.232 | 2.333 |
| Median frame evaluation | 0.060 | 0.065 |
| Median remaining time including transfer and local write | 0.075 | 0.355 |
| Sum of 120 matched requests | 681.70 | 333.31 |
| Readiness plus matched requests | 685.88 | 500.31 |

The last row adds measured components. It excludes the extra checks and time between
requests. Cumulative request savings first covered the extra setup time at frame 37
in this sequence. That point is workload specific. The first 120 frames were slower
locally than the whole film's warm median of 4.60 s. Local load varied and we did
not control thermals. The full remote film was never timed.

Across 123 distinct matched frames, mean absolute RGB error was 0.33 on a 0 to 255
scale. The largest frame mean was 0.48 or less. Four side-by-side poses showed the
same composition. Low sampling leaves little GPU work per frame. Profile scene
updates, denoising and transfer before selecting a faster card.

The measured lease including all checks lasted 516 s. The controller estimated
$0.128 including its disk allowance. Termination succeeded and listing returned
no studio Pods. The bill had not posted at the first check. No persistent volume
was created. Recheck prices and reconcile billing before repeating.
