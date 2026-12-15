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

## Compare rendered motion

Keep two folders, each with prompt.mp4 and pause.mp4. Use reviewed reference movies first and the new renders second. Run the following from the toolkit root.

```sh
uv run python -m unittest discover -s tests/python -p test_unreal_step_movies.py
uv run examples/unreal-studio/check_step_movies.py "$REFERENCE" "$REPLAY"
```

Exit code 0 means both readings passed, 1 means a motion mismatch and 2 means invalid inputs or an execution error. A reference and its replay must be separate files. Compare digests and keep both render receipts to establish provenance.

The command checks all 150 timestamps at 30 fps, 960 by 540 dimensions and matching pixel formats. It reports full-frame SSIM, the worst frame and file digests. A high average can hide a swapped take. In the local step fixture the wrong performance still scored 0.98259 mean SSIM.

For this fixed camera, decode greyscale at half size. Subtract each preceding frame to suppress the stationary set. Compare the direction and location of changes using cosine similarity, over frames 6 through 73 for the feet and 75 through 139 for the hand. Test the same candidate window against reference shifts from minus four to plus four frames. Positive one means the candidate leads the reference by one frame.

Both regions must score above 0.5 at zero and beat every other tested shift. The hand must also beat all tested shifts of the other reading. Each margin reports the zero-shift score minus its strongest competitor. A small positive margin warrants closer inspection. A missing motion signal scores zero. The threshold is a provisional review aid for the local fixture. Record failures before adjusting it for another renderer. Inspect the original picture for framing, expression, foot sliding and the hand silhouette. The test does not measure isolated missed frames or certify geometric contact.

### Negative controls

The Mac trial used the two reviewed step renders and FFmpeg libx264 at CRF 20 for modified copies. A contrast change to 0.87 with brightness 0.02 kept both regions aligned at zero with scores above 0.994. Swapping the two movies failed the hand comparison. Dropping frame zero and repeating the last frame gave a best shift of plus one. Repeating frame zero and dropping the last gave minus one. Holding the first frame throughout failed both regions. All controls retained the full duration. These are local perturbations. Cross-host agreement still requires actual worker movies.

Use the [face and eye-line check](step-face.md) for the blink, projected eye positions and expression on each reading.
