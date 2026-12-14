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

## Prebuilt worker rehearsal

**Verified on loopback, 14 December 2026.** The same animated scene and a
61 mm camera checkpoint gave identical decoded RGB pixels at frame 202
in two fresh amd64 containers on the M4. Both used the prebuilt 5.3.0
image, the CPU device and seed 24. The first container was destroyed
before the second started. A separate native test using
`restore lens --restart` also matched across Blender processes.

| Seconds | First container | Fresh container |
|---|---:|---:|
| Ready including SSH and sync | 13.97 | 8.94 |
| Sync within readiness | 4.07 | 3.32 |
| Blender startup within readiness | 5.20 | 4.53 |
| First returned frame | 9.98 | 12.18 |
| Next returned frame | 9.19 | 11.94 |
| Sync on worker restart in same container | 2.19 | 2.75 |

Run [the Docker check](../../../examples/blender-studio/README.md)
with a checked scene, frame and edit map. Timings exclude local preflight
and image pull. The image was already present and other renders shared the
machine. Cached sync still opens multiple SSH connections. A registry
upload timed out on the largest layer. Retrying reused the other layers.
Check the Linux amd64 manifest digest anonymously before leasing.

## Review quality

**Observed.** Native M4 CPU, four threads, same scene and build, 1920 × 1080,
32 adaptive samples, seed 24. After two inspect frames, run the following
pairs in order. Change only the mode between requests for each frame.

| Frame | Mode | Evaluation s | Render s | Remaining s | Returned s |
|---|---|---:|---:|---:|---:|
| 202 | review | 0.032 | 86.857 | 0.130 | 87.020 |
| 202 | review-raw | 0.046 | 124.873 | 0.167 | 125.086 |
| 266 | review-raw | 0.039 | 105.214 | 0.123 | 105.376 |
| 266 | review | 0.056 | 115.761 | 0.123 | 115.939 |

The faster mode reversed with order. CPU load varied during the experiment,
including the container test. These pairs do not isolate denoiser cost.
Remaining time includes PNG transport and local writes. Cycles writes the
PNG inside the render call. Repeat pairs with controlled load before using
them to route work. For a packed scene of this size the observed sync time
gives little reason to retain storage. [Global volumes](https://docs.runpod.io/storage/globalvolume/overview)
charge for requests even inside the free storage allowance.

## Prebuilt Secure Cloud trial

**Observed, 14 December 2026, revision f289ad2.** One Secure RTX 4090 in
EU-RO-1, same packed scene, Cycles seed 24 and Blender 5.3.0 build
02f0899d78e3. The worker used the Pod recipe, a public image pinned by
digest and a temporary SSH identity. It provisioned in 48.04 s. Sync
took 7.43 s and Blender startup took 1.97 s. Total readiness including
local preflight and API calls fell from 166.99 to 61.36 s. The previous
launcher installed Blender at startup and reused SSH connections. The
new launcher opened separate SSH connections on a fresh lease.
The difference includes placement, caching and network conditions.

The first inspect frame took 2.335 s. Frames 2 to 5 returned in a median
1.422 s. This short sequence cannot establish a new steady state. The
same process then handled the four review requests below, in order.
Match the frames and modes in the native table. Error is the mean absolute
difference over every RGB channel in the decoded PNG, on a 0 to 255 scale.

| Frame | Mode | Evaluation s | Render s | Remaining s | Returned s | RGB error |
|---|---|---:|---:|---:|---:|---:|
| 202 | review | 0.022 | 3.955 | 0.507 | 4.485 | 0.041 |
| 202 | review-raw | 0.022 | 1.464 | 0.727 | 2.213 | 0.215 |
| 266 | review-raw | 0.023 | 1.431 | 0.639 | 2.093 | 0.426 |
| 266 | review | 0.021 | 3.908 | 0.560 | 4.489 | 0.183 |

The denoised render calls took about 2.5 s longer on both poses. The
raw images showed noise on the cup and shirt and had larger transfer
overheads. The worker enabled only OptiX. During the review sequence
`nvidia-smi pmon -s u -c 10` showed the Blender process in eight samples,
with SM activity from 0 to 39 percent. Two samples had no process row.
This confirms some GPU work. It cannot attribute time to individual
kernels, CPU denoising or scene updates inside Cycles. The controller's
remaining time includes device queries, encoding, transport and writes.
Prefer this GPU for a batch of review frames on this scene. Measure
before routing individual edits or other scenes automatically.

**Recovery.** Render an inspect frame with a 61 mm lens, checkpoint it,
reset, restore with `--restart` and render the same frame and seed with
no extra edits. The controller reported a new process and the same edits.
The new Blender process started in 1.35 s after cache sync. Exact RGB
equality failed. Of 230400 pixels, 30 differed by one level in one channel.
Mean absolute error was 0.0000434. Record both peak error and changed
pixel count alongside the edit map. Do not promise bitwise GPU replay.

The controller deleted the Pod after 89.36 s. A separate list returned
no Pods. At the quoted $0.89 per GPU hour the lease estimate including
disk was $0.0222. Both trial charges were still pending at cleanup.
No persistent storage was requested.

### Reading the receipt

**Observed.** The first billing query returned no records. Later the
bootstrap lease showed 335.932 billed seconds and $0.083397. A subsequent
read showed 515.147 billed seconds and $0.127703. The prebuilt lease
initially showed 50.353 billed seconds, then 88.466 billed seconds and
$0.022218 including disk. An empty bucket and an early
partial total both understate the cost. Run `blender_session.py reconcile`
again after billing catches up. The controller keeps the larger of the
reservation and posted charges in its project budget calculation.
