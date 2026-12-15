# A speaker on a turntable stage

![Three frames from Movie Render Queue](arc.jpg)

These are local Unreal 5.9 frames. The camera moves and the speaker stays put. See the [measurements and failed attempts](../../docs/unreal/discoveries/metal-stage.md). Everything needed to author the geometry is here. Obtain your own licensed editor separately.

## Start a private stage

Run from the toolkit root. Use a disposable folder owned by one trusted user. Never aim this at an existing film. The controller installs its own startup script and owns every actor labelled AVT_ in its map. Keep the editor window and other clients out of the way. Normal commands print JSON. The first terminal stays attached and prints a run identifier when ready.

```sh
uv sync
uv run tools/unreal.py doctor
uv run tools/unreal.py start --idle-timeout 600 --max-seconds 1800
```

If necessary set UNREAL_EDITOR to the full executable path. On Mac this is inside the app under Contents/MacOS. The example pins 5.9, with Python, editor utilities, Sequencer scripting and Movie Render Queue. Check the build before starting. The first shader build may need a higher startup limit. Idle and maximum limits end the editor process only. No provider is contacted by the controller.

In terminal two try the primitive version with no Blender dependency. Keep the reference and the next PNG side by side. Inspect the dial, the shadow and the separation from the wall.

```sh
uv run tools/unreal.py status
uv run tools/unreal.py load
uv run tools/unreal.py inspect
uv run tools/unreal.py capture --mode inspect
uv run tools/unreal.py set Key intensity 5
uv run tools/unreal.py capture
uv run tools/unreal.py create Bounce '{"type":"light","position":[-50,80,40],"color":[1,0.2,0.1],"intensity":3}'
uv run tools/unreal.py checkpoint lowKey
uv run tools/unreal.py save
```

Use a new checkpoint name every time. A checkpoint stores the managed scene JSON, including camera and lights. Save writes the current level and its scene sidecar. Changes to imported assets or materials require a separate project snapshot. Restore a checkpoint with `uv run tools/unreal.py restore lowKey`. A full load replaces managed actors, including Bounce.

## Bring in the speaker

With Blender 5.3 installed, export into the running project. The optional reference is a neutral Cycles view. Only import trusted files. The import operation reads the fixed Product.fbx and can replace assets in /Game/Product.

```sh
blender -b --factory-startup --python-exit-code 1 --python examples/unreal-studio/export.py -- scratch/unreal/Product.fbx --reference
uv run tools/unreal.py import
uv run tools/unreal.py load examples/unreal-studio/product.json
uv run tools/unreal.py capture
uv run tools/unreal_experiment.py cameras --mode draft
uv run tools/unreal_experiment.py variants --file examples/unreal-studio/lighting.json
```

![Six views](cameras.jpg)
![Three light settings](lights.jpg)

Each experiment prints its own directory. Open sheet.png there, inspect the full frames and use the camera report for the next command. The gallery above used view4 and the gold key and fill levels. The custom variant file maps names to absolute property changes on existing actors. Keep the Camera actor. The camera generator orbits this particular product at a fixed radius.

```sh
uv run tools/unreal_experiment.py select --file CAMERA_DIRECTORY/report.json --label view4
uv run tools/unreal.py set Key intensity 42
uv run tools/unreal.py set Fill intensity 3
uv run tools/unreal.py checkpoint goldFour
uv run tools/unreal.py save
uv run tools/qc.py --project scratch/unreal
uv run tools/unreal.py sequence
uv run tools/unreal.py render Arc_REPLACE_WITH_ID
uv run tools/qc.py --render PATH_FROM_VIDEO_FIELD --allow-silent
uv run tools/unreal.py stop
```

Use the short Arc name preceding the dot in the sequence result. The demo keys an independent 28 to 74 degree arc on the saved Camera. It keeps the chosen lens and lighting. Rebuild the sequence after replacing its bound camera. Rendering requires an empty editor queue and writes a new 960 by 540 PNG directory. FFmpeg adds an H.264 MP4 when available. Run QC, inspect first, middle and last and check motion at speed. The optional `uv run tools/unreal_experiment.py preview --mode draft` creates a slower screenshot sequence with its own 29 mm lens. Use the queue for motion.

Wait for the first terminal to exit. Restart with the same folder and inspect before editing. Compare the saved labels, positions, arc, sidecar and new capture against the selected take. To isolate several studios, place `--project scratch/another` before the unreal.py command and pass the same directory to the experiment. Keep separate editor processes within machine limits.

## Automated smoke test

Only run this on a **disposable** editor. The test replaces the managed scene and checks that changing the key from orange to green shifts the actual pixel colours in one PID. It needs no production assets.

```sh
uv run tools/unreal.py --project scratch/verification start
# In another terminal
RUN_UNREAL_STAGE_TEST=1 UNREAL_TEST_PROJECT=scratch/verification uv run python -m unittest discover -s tests/python -p test_unreal.py
uv run tools/unreal.py --project scratch/verification stop
```

If a command times out, check the last editor.log in Saved/Studio under the project and run inspect. A late operation can still finish. Stop the supervisor before restarting. Never post raw logs or project state to a public issue.

## Linux graphics prerequisite

Before transferring an editor, follow the [Runpod Vulkan test](../../docs/unreal/discoveries/runpod-vulkan.md). The optional script runs independently of the editor. It requires wgpu only on the probe host.

## Restore the speaker in a fresh project

Save the map and build the sequence first. Record the Arc name, toolkit revision and editor build. Stop the supervisor and wait for exit. Use a private local store on a filesystem that supports hard links. Keep a second private copy of the store and snapshot ID outside the worker before retiring it.

```sh
uv run tools/unreal_snapshot.py --store scratch/stage-store save --project scratch/unreal --expect-sequence Arc_REPLACE_WITH_ID
# Repeat to check new_asset_bytes is zero. Substitute the returned snapshot ID below.
uv run tools/unreal_snapshot.py --store scratch/stage-store restore SNAPSHOT_ID --project scratch/ue-restored
uv run tools/unreal.py --project scratch/ue-restored start
# From another terminal
uv run tools/unreal.py --project scratch/ue-restored inspect
uv run tools/unreal.py --project scratch/ue-restored capture
uv run tools/unreal.py --project scratch/ue-restored render Arc_REPLACE_WITH_ID
uv run tools/unreal.py --project scratch/ue-restored stop
```

Choose a new project path under an existing directory. Inspect before loading anything. Compare the actors, imported speaker, lighting and movie against the accepted take. Only restore trusted snapshots. Hashes detect corruption and cannot establish authorship. Restore copies the data so editing a recovered asset leaves the store intact.

This example preserves StudioStage.umap, simple named asset packages and bulk data, Product.fbx when present, scene JSON and checkpoints. The controller supplies the project descriptor and Python from your checkout. Custom configuration, source, plugins, other maps, logs, caches and renders need separate handling. No network transfer occurs. See the [restore evidence](../../docs/unreal/discoveries/stage-restore.md).

## One command editor check

Run on the actual editor host with the checked out toolkit, Python and Pillow. Use an unprivileged user on Linux. Use a new directory each time. This test needs no private assets or Blender. The check command reads the editor build and controller dependencies without launching. The second command opens the editor and owns the test project.

```sh
uv run tools/unreal_smoke.py --check
uv run tools/unreal_smoke.py --out scratch/first-editor --max-seconds 600
```

Inspect reference.png and green.png alongside report.json in the output directory. Confirm a change in the key light on the same object. The report records both image hashes, mean green minus red change, startup, capture and total times. A shift above ten code values and one editor PID are required. The supervisor stops on completion or error. Its runtime limit only covers the editor. Set a separate provider deadline before any lease. On failure keep supervisor.log and stage/Saved/Studio private. Check the actual graphics adapter separately. Read the [image investigation](../../docs/unreal/discoveries/epic-images.md) before attempting a remote run.

To prepare the test without transferring a checkout, use a clean trusted revision and a new ZIP path. The eight explicit inputs include the primitive scene and controller. Review the files before transfer. Verify the printed SHA256 at the destination before extracting into a new private directory. The host still needs Python, Pillow and its own licensed editor.

```sh
uv run tools/unreal_smoke.py --bundle scratch/editor-check.zip
# On the authorised host after transfer and verification
python3 -m zipfile -e editor-check.zip editor-check
python3 editor-check/tools/unreal_smoke.py --check
python3 editor-check/tools/unreal_smoke.py --out result
```

## Copy a saved take to private storage

Use a verified private mount and an existing destination directory with one writer. Keep the ID and an independent copy outside the worker. Use the local store for save. After copying, restore from the replica into a new local project on the next host.

```sh
uv run tools/unreal_snapshot.py --store scratch/stage-store replicate SNAPSHOT_ID --to /vault/takes
uv run tools/unreal_snapshot.py --store /vault/takes restore SNAPSHOT_ID --project scratch/recovered
```

A repeat checks existing hashes and skips unchanged writes. The manifest is written last. See the [two-host test](../../docs/unreal/discoveries/stage-restore.md#replicating-across-data-centres). Store finished MP4s and review sheets separately.

## Stage the pinned private editor

These commands are for an authorised operator on **separate disposable Linux hosts**. Do not run staging on the laptop. Both hosts need an independently enforced provider deadline, a private volume mounted at /vault and no public ports. The examples require the matching 5.9.0 image. Requalify layer layout and tests before changing the pin.

### Set up a private transfer

Link the operator's GitHub and Epic accounts using [Epic's guide](https://www.unrealengine.com/en-US/ue-on-github). Accept the invitation and confirm that the operator can open EpicGames/UnrealEngine. Review the [licence notes](../../docs/unreal-cloud-studio.md) and [Runpod storage costs](https://docs.runpod.io/storage/globalvolume/overview). Never use a public or team-wide mount for restricted files.

In the Runpod console, create a private global volume or use an existing approved one. Mount it at /vault. The first 100 GB allowance is shared across the account. Allow at least 25.23 GB for this image plus request charges and any other data. Keep the Pod container disk separate. The volume survives Pod deletion and storage and request charges can continue. Agree when to remove it.

1. For the one-time transfer, start a small trusted Python 3.12 worker with enough local space for the largest compressed layer plus overhead. We used 32 GB. Expose a short-lived GHCR read:packages credential to that worker alone as EPIC_PULL_TOKEN through provider secret injection. The Runpod Secrets name omits the RUNPOD prefix. The template reference adds it. In [Runpod Credentials](https://console.runpod.io/user/credentials) use Secrets, name it UNREAL_GHCR and enter a [short-lived classic GitHub token](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry) with only read:packages. In the Pod template set EPIC_PULL_TOKEN to `{{ RUNPOD_SECRET_UNREAL_GHCR }}`. Keep the token out of commands, shell tracing and project data. This differs from Container Registry Auth, which covers provider image pulls.
2. Supply only stage_image.py from this checkout, or run the public checkout on the private worker. Use one writer. For a provider command session, keep the Pod alive with a bounded foreground command and check that /vault really mounted before launch. The worker downloads one blob at a time onto disposable storage. It checks size and hash, copies to the mounted cache, checks the copy and publishes manifest.json last. A retry rereads existing objects and skips verified downloads. On a short read in the same process, it can resume if the server returns the exact requested byte range. Restarting the process loses any unfinished local layer. A partial write on the volume fails closed. Inspect privately before any repair. The script does not delete or replace damaged objects.
3. Require the complete record before shutting down the transfer worker. Terminate it and verify deletion. Revoke the temporary credential when the cache is confirmed. Never give the editor worker a registry token.

```sh
python3 examples/unreal-studio/stage_image.py --mount /vault --username YOUR_GITHUB_LOGIN
```

If a transfer failed on a large file, wait for the registry cooldown, then rerun the same command with `--largest-first` on the same volume. This changes download order only. It leaves the original manifest order intact. A 429 is a reason to wait. Never start multiple writers to force progress.

### Restore on a graphics worker

On a fresh Linux amd64 graphics worker, use local executable storage and mount the same volume. The second command below verifies each selected layer locally before extracting just the editor tree. It requires GNU tar and an unprivileged user. The host supplies its own drivers, Vulkan loader, runtime libraries, Python and Pillow. No system libraries from the registry are installed by this helper. Leave space for the expanded editor, one temporary layer, shader cache, project and outputs. The optional full image check reads every blob and incurs storage requests.

```sh
cache=/vault/epic-24aec43b98e8adce5608901e80f7ae69c1374ff897cc9be93110b8117f49211d
python3 tools/unreal_benchmark.py image-cache "$cache"
python3 examples/unreal-studio/restore_engine.py --cache "$cache" --out "$HOME/UnrealEngine"
export UNREAL_EDITOR="$HOME/UnrealEngine/Engine/Binaries/Linux/UnrealEditor"
python3 tools/unreal_smoke.py --check
python3 tools/unreal_smoke.py --out "$HOME/test-result"
```

Review both PNGs and the selected graphics adapter. Keep an independent project snapshot. Stop and terminate the worker before the deadline. The [image delivery log](../../docs/unreal/discoveries/epic-images.md) distinguishes measured results from open checks.
