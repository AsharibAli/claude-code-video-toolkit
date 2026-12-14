# Which way does Mara look?

Mara hears something as she reaches for her tea. Can we read the glance and still see the cup? Compare the fitted kitchen character in one live Blender process. No service credentials needed. Run from the toolkit root on macOS or Linux with Blender on PATH.

## Build the original

Use a fresh scratch directory to leave any existing kitchen output alone. The fit needs its output directory to exist. Check the original EEVEE stills and the solver report before continuing.

```bash
mkdir -p scratch/studio-kitchen/out
cp examples/blender-kitchen/spec.json examples/blender-kitchen/mara.json scratch/studio-kitchen/
uv run tools/blender_render.py fit --model tests/fixtures/blender-fitted/mara.glb \
  --fit tests/fixtures/blender-fitted/fit.json --out scratch/studio-kitchen/out/mara-fitted.blend
uv run tools/blender_render.py check scratch/studio-kitchen/spec.json
uv run tools/blender_session.py --session kitchen start scratch/studio-kitchen/out/scene.blend
```

For an automated local benchmark after check, replace the start command with the following.

```bash
uv run examples/blender-studio/benchmark.py scratch/studio-kitchen/out/scene.blend
```

It creates its own session, runs both sheets, replays the pick, checks the changed pixels and restored image, then shuts down. Its elapsed time includes startup and shutdown. It excludes fitting and check.

## Direct the session yourself

Leave the start terminal open. Wait for ready. In a second terminal run the following. The first request on a fresh process measures a cold frame. The next 17 measure repeated edits.

```bash
uv run tools/blender_session.py --session kitchen status
uv run tools/blender_experiment.py --session kitchen examples/blender-studio/looks.json --repeat 3
```

![Control, two turns, pitch, a closer lens and changed light](looks.jpg)

The tighter framing makes the face larger. The laptop still hides the cup in all six. Try the other direction of turn and change when we catch her.

```bash
uv run tools/blender_experiment.py --session kitchen examples/blender-studio/refine.json
```

![Two readings at frame 480, then frames 495 and 470](refine.jpg)

**Pick Later.** At 495 both eyes read and the cup clears the screen. The bright fingers lose detail. Review exposure and lip contact in motion before using it. To save that choice pass the second command's printed directory in REPORT, for example `REPORT=scratch/blender-sessions/kitchen/<id>` with the actual id.

```bash
uv run tools/blender_experiment.py "$REPORT/report.json" --select Later \
  --critique "Both eyes and the cup read. Check the bright fingers and lip contact in motion."
uv run tools/blender_experiment.py --session kitchen "$REPORT/selection.json"
uv run tools/blender_session.py --session kitchen checkpoint glance-v1
uv run tools/blender_session.py --session kitchen reset
uv run tools/blender_session.py --session kitchen restore glance-v1
uv run tools/blender_session.py --session kitchen render --frames 495-496 --seed 17
uv run tools/blender_session.py --session kitchen stop
```

Choose a new checkpoint name on a repeat. The selection records frame, mode and seed. The checkpoint stores offsets for any frame of the exact scene. Keep the scene and its dependencies. See [measurements](../../docs/blender/benchmarks/kitchen.md) and [operating notes](../../docs/blender-cloud-studio.md).

## Exercise the Pod image without renting a Pod

For Docker with Linux amd64 support, OpenSSH and the checked kitchen above, use

```bash
docker buildx build --platform linux/amd64 --load -t toolkit-blender-studio:5.3.0-test \
  -f examples/blender-studio/Pod.Dockerfile examples/blender-studio
uv run examples/blender-studio/container_check.py scratch/studio-kitchen/out/scene.blend
```

The check generates a temporary SSH identity and binds the test container to loopback. Docker exec stands in for the Pod host key API and CPU stands in for OptiX. It uses the real SSH transport to send the scene, fitted file and worker, opens the returned PNG, restarts Blender against the same cache and stops the container. This publishes nothing. It leaves the image in Docker.
