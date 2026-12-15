# Check step timing before comparing two readings

The [local step trial](step-contact.md) used the same five markers across 300 samples. The managed wave command originally expected eight joints and the wave stage. The optional step mode uses the fourteen-joint export and the sensor stage. The original wave remains the default.

## Start offline

Run `uv run python -m unittest discover -s tests/python -p test_unreal_cloud.py` from the repository root. The fixture checks the local reference before a provider call. A mocked import then exercises the new rig, sample, contact and journal path. Moving the first pad contact of the second reading away from the sensor by 0.01 cm must reject it before sequence creation.

A replay used the saved local Mac export, cast, sample and sequence responses with simulated transport and final inspection. It matched the previous contact report. The largest marker error was 0.0112 cm. All 40 contact frames were within 0.00022 cm of the sensor plane. The closest adjacent frames were about 0.010 cm away. The older 0.1 cm gap allowance alone would miss a timing error there.

For this fixture the stricter check uses a 0.005 cm band around the plane. Reject any deeper penetration or contact outside frames 92 through 111 and 254 through 273 of the combined action. Check the source first and then the compressed clip. The bound is specific to the measured export. It may expose differences on another platform. Check the source, pose compression and actual frames before changing it.

## Private worker trial still needed

Obtain separate transfer permission for the step FBX and follow the [private worker procedure](../../../examples/unreal-studio/README.md#compare-two-beacon-performances). Use an empty disposable lease. Keep source.json from the same export next to Beacon.fbx on the laptop. For the perform step use this command with the approved digest.

```sh
uv run tools/unreal_cloud.py perform "$P/Beacon.fbx" --step --sha256 "$SHA" --allow-upload
```

Only the FBX is sent from the private export folder. The source markers stay local. Keep the returned evidence directory and both journals. Check the sensor report, render both returned Arc names and run silent QC. Compare the locked camera, four steps, raised arm and the timing of the hand against the local movies. The stationary wave pixel test assumes different framing. Stop the worker and verify deletion and billing even if the trial fails.

If the timing check fails, inspect imported.json and stage.json in the reported local evidence folder. The stage record includes the FBX digest. The reference file is chosen by location, so keep the FBX and source.json together from the same export. A failure after import leaves the stage populated. Stop that lease and diagnose offline before considering a new blank worker.

This offline replay cannot establish Linux import fidelity, remote sample transport, full-surface collision or the final rendered pose.
