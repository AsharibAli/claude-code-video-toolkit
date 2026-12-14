# Blender cloud studio

## What success means

Measure the time from asking for a change to opening the new PNG. Hold a checked scene in memory while a director and an agent compare twenty readings of a moment. Keep the shot spec as the source for the film. Desktop streaming, distributed final encoding and automatic artistic judgement can wait.

```
director + agent -> shot spec -> blender_render check -> scene.blend
                                      |                     |
                             cameras, rig, stills           v
CLI -> private session directory -> controller -> local Blender or SSH to Pod
             ^                        |                     |
             +--- PNG, timings, edits, sheet <--- main thread + Cycles
```

## Boundaries and phases

1. Reuse the compiler output. It saves the scene before rendering checks. Existing camera placement, acting verbs, cast files and contact checks remain authoritative. A new process per frame loses that investment. Run a blocking command loop in background Blender, with no Python threads touching bpy. Apply absolute offsets after evaluating animation. Keep render quality temporary. Save named versions and recover from source plus edits.
2. Run independent variants, inspect a labelled sheet, record a choice and repeat. Keep frame and seed fixed to isolate a lighting or pose change. Use frame sweeps for timing. Test neck pitch and turn on Mara, inspect chin, eyes, collar and hand contact. Then try the existing walk, sit, reach, sip and expression beats. Recompile accepted changes and check again. Existing checks catch sliding, penetration, missed touches and sleeve stretch. Next compare evaluated joint angles and velocity between adjacent frames, then add face and finger limits, retargeting and multi-character contact tests.
3. Compare local CPU with one dedicated RunPod Secure GPU over full SSH. Existing tools/cloud_gpu.py sends independent serverless jobs and estimates per call. A Pod needs a wall clock lease that includes setup and idle time. Use [catalog availability](https://docs.runpod.io/api-reference-v2/catalog/get-a-gpu-type), [create](https://docs.runpod.io/api-reference-v2/pods/create-a-pod), immediately [schedule stop](https://docs.runpod.io/api-reference-v2/pods/update-a-pod), check returned rate and GPU, then [terminate](https://docs.runpod.io/api-reference-v2/pods/terminate-a-pod) on exit. A lost create response can leave an orphan before the timer is set. Reconcile by unique name before retrying.
4. Later compare [Modal functions](https://modal.com/docs/guide/gpu) for independent batches (L4, A10, L40S). Measure cold image load, scale down and billed idle time before choosing batch size. Existing Modal HTTP endpoints serve specific models. They cannot own this session without a Blender image and routing to the same worker.

## Session contract and risks

Start, discover dependencies, synchronise a trusted scene, report readiness, accept one operation at a time, expose progress and memory, return results locally, release on idle, deadline or failure. A cancel may sacrifice the worker. Source, accepted edits and results must survive locally. Keep a single active reservation per project, reject unknown rates and over-budget starts. Require explicit financial authorisation even with credentials. Include ephemeral disk in estimates and avoid retained volumes. See [storage charges](https://docs.runpod.io/pods/pricing). Provider billing is authoritative.

Private local files and [key based SSH](https://docs.runpod.io/pods/configuration/use-ssh) carry data. Never publish a Python endpoint, forward cloud credentials or send a project tree to a public transfer service. R2 can hold private immutable assets later. Start with a self-contained blend, hash its contents, diagnose unpacked dependencies and keep the original locally. Trust the scene and renderer as executable inputs even with auto execution disabled.

## Quality and measurement

| Profile | Size | Warm target per frame |
|---|---|---|
| inspect | 640x360 | 1 to 3 s |
| draft | 960x540 | 3 to 10 s |
| preview | 1280x720 | 10 to 30 s |
| review | 1920x1080 | 30 to 120 s |
| production | source | measure per scene |

Compare the first render separately from repeated edits (median and nearest rank p95). Include transfer and image availability, report setup separately, record versions, scene hash, settings, memory and estimated spend. Shader work inside render and simulation inside evaluation need profiler traces to separate. Does persistent data help after deformation? Can headless EEVEE match the local look on a Pod? Does a closer region outweigh a faster GPU? Compare like scenes and settings before recommending hardware.

## Acceptance and knowledge

Require a visible pose change in the same process, a range, an independently restored control, reproducible measurements, malformed request recovery and mocked billing failures before review. Live GPU claims require an authorised run with device evidence and a reconciled receipt.

Read [the Blender index](blender.md) before work. Record a significant finding in docs/blender/discoveries/ or the relevant method page in the same change. Give objective, environment, revision, attempts including failures, explanation, reproduction, evidence, limits and next practice. Mark a single run observed, a repeatable check verified, advice recommended and replaced advice superseded with a link. Promote repeated findings to a test and helper or preset, then teach the skill. Private critique and assets stay with the project. Completion includes this record.
