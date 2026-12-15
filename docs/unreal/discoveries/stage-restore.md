# Recovering a speaker take from saved packages

15 December 2026. **Local observation.** Toolkit 2c2c508 plus the snapshot change, MacBook Air M4, Metal, UE 5.9.0 build 61469031. Goal was to open a saved shot under a new path without reimporting, applying a scene or rebuilding the sequence. Follow the [restore instructions](../../../examples/unreal-studio/README.md#restore-the-speaker-in-a-fresh-project) with the same editor and checkout.

## What went wrong

The sandboxed launch exited with an empty editor log. A normal local launch worked. The cause of the first exit is unknown. The default stage had eight actors and a valid movie but the speaker was all blue. The approved MP4 came from a second project with [named material slots](metal-stage.md). Its saved MP4 matched the reference by SHA256. Use the accepted Arc name with --expect-sequence and check the returned sequence list. A passing video QC check cannot identify the take.

## What the store contains

A generated Config file contained a device service token. Keep raw configuration private. The snapshot takes a supervisor lock, filters the inventory to stage inputs and publishes the manifest by digest after verifying the objects. It regenerates the descriptor and editor bridge from the trusted checkout. Repeated saves still read the inputs. A failed save may leave unreferenced objects. A failed restore discards the staging directory. Offline tests cover lock contention, changed packages, corrupt objects, a missing sequence and an occupied destination.

The store requires a trusted local filesystem. It does not encrypt data or guarantee durability after power loss. Save and stop normally first. A map and its sidecar can disagree after a crash. Check the actual actors and rendered frames before accepting recovery.

## Accepted take

The named-slot stage stored 22 files. Repeating the save added zero asset bytes. Restoring to a fresh directory took 0.011 seconds on the same disk. Editor readiness took 51.30 seconds. The scene matched goldFour, with eight actors and 18 listed assets. First capture took 9.01 seconds. The saved Arc produced 150 frames in 34.14 seconds of queue request time excluding encoding. The silent five-second movie passed QC. Inspected frames 0, 75 and 149 for the brass ring, plinth shadow and moving dial. FFmpeg reported overall SSIM 0.996142 against the original MP4.

These timings describe one local run with a shared machine cache. No cloud transfer or cold host was involved. Editor map checks warned about missing Nanite usage on GrilleMetal, Ink and Brass. Recheck and save material usage before testing a packaged build. An analytics session start appeared in the log despite the startup flag. This observation does not establish whether requests left the host. Verify egress separately before handling confidential work. See [Epic's asset migration guidance](https://dev.epicgames.com/documentation/en-us/unreal-engine/migrating-assets-in-unreal-engine) for dependency handling in general projects.
