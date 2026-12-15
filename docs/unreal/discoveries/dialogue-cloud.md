# HD dialogue intervals on a managed stage

A local Mac test on Unreal 5.9.0 build 61469031 used a 30 second action with 46 joints and 14 material slots. The 4.9 MiB export exceeded the two MiB limit for the original ten second performer comparison. That comparison also expects a specific skeleton. Keep it as a control. Use the separate dialogue command for short HD selections from a longer action.

## Before renting

Use trusted exports and approved scene files. Test the import and choose framing first. The example recognises Brass and Midnight as base colours. NightSky, DeepWater, Haze, MoonTrail, Window, RunningLight and HarbourGlass emit light. The first local pass produced clearly visible distant windows and moving reflections. Nearby key and lamp lights also obscured detail on the polished faces. Check close shots as well as the wide view.

Read the [lease procedure](../../../examples/unreal-studio/README.md#operate-a-saved-take-from-the-laptop). Quote again before starting. A price can be returned with no eligible stock. Obtain an explicit budget and separate permission for the FBX and stage data. Use a new blank worker. Keep the approved SHA256 values on the laptop. The first request transfers one binary Beacon.fbx of at most 8 MiB and the validated stage settings. Set the environment variables below to the approved paths and hashes.

```sh
uv run tools/unreal_cloud.py dialogue "$STAGE" --stage-sha256 "$STAGE_SHA" \
  --cast "$DIR/Beacon.fbx" --sha256 "$FBX_SHA" --allow-upload \
  --clip-start 150 --bounds 5 65 --degrees 0
```

For another angle on the same worker omit the cast argument and its path. Supply the next stage and its digest, retain the FBX digest and request the desired interval. Each call checks the FBX on the worker. Use a stage with a Camera and primitive scenery. Leave imported product assets out. The command modifies the live stage and saves it. It does not publish a snapshot.

The editor needs a complete 150 frame window starting at the zero-based clip offset. Bounds are relative to that window and exclude the stop frame. The example delivers source frames 155 through 214. Check the returned movie, interval, camera and cast receipt before accepting a shot. The transfer limit is 16 MiB per movie. Use shorter intervals if needed. Stop, verify deletion and reconcile even after errors.

Offline tests cover size limits, changed digests, rejected intervals and reuse with simulated transport. A successful local render alone says nothing about Vulkan parity, transfer time or live capacity.
