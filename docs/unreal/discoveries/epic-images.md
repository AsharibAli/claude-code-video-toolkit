# Checking Epic images before a GPU lease

15 December 2026. **Verified metadata only.** From macOS arm64 with GitHub CLI access, identify an editor image for the 5.9.0 speaker stage without downloading the layers. [Epic's guide](https://dev.epicgames.com/documentation/unreal-engine/quick-start-guide-for-using-container-images-in-unreal-engine) illustrates 4.27. Check actual versions for the project.

| Official GHCR tag | Layers | Sum of compressed layer bytes |
|---|---:|---:|
| [dev-slim-5.9.0](https://github.com/orgs/EpicGames/packages/container/unreal-engine/1741399288) | 30 | 25,225,243,413 |
| [dev-5.9.0](https://github.com/orgs/EpicGames/packages/container/unreal-engine/1741398194) | 32 | 34,975,624,327 |

**Observed.** The source repository became readable after account linking. GitHub Packages listed both versions, while Docker still attempted anonymous access and got HTTP 401. Authenticated read-only requests to GHCR returned both Docker V2 manifests. A failed anonymous request cannot establish that a tag is absent. A successful metadata read does not configure a Pod to pull private layers.

**Reproduce.** Check repository access and package availability. With a separately authenticated Docker client following Epic's instructions, inspect the manifest without pulling. The commands require jq.

```sh
gh repo view EpicGames/UnrealEngine --json viewerPermission
gh api 'orgs/epicgames/packages/container/unreal-engine/versions?per_page=100' --jq '.[] | select(.metadata.container.tags | index("dev-slim-5.9.0")) | .name'
docker buildx imagetools inspect --raw ghcr.io/epicgames/unreal-engine:dev-slim-5.9.0 | jq -e '.layers | {count:length,bytes:map(.size)|add}'
```

**Recommendation.** First investigate ghcr.io/epicgames/unreal-engine@sha256:24aec43b98e8adce5608901e80f7ae69c1374ff897cc9be93110b8117f49211d on a private GPU host. Confirm the digest again before deployment. [Epic's overview](https://dev.epicgames.com/documentation/unreal-engine/overview-of-containers-in-unreal-engine) describes the slim development image. Compressed sizes do not establish expanded disk requirements, cache hits or startup time. Keep the local editor until a remote restore, edit, capture, queue render and second restore work and the source assets have a separate backup. No engine layer download, cloud startup or plugin validation was part of this check.

## What the pinned slim image requests

**Verified configuration, 15 December 2026.** The SHA256 of the manifest and its small config blob matched their supplied digests. The config declares linux/amd64, user ue4, working directory /home/ue4/UnrealEngine, no entrypoint and command /bin/bash. NVIDIA_DRIVER_CAPABILITIES includes graphics, compat32, utility, compute, display and video. Inspect these fields with an authenticated client without pulling filesystem layers.

```sh
docker buildx imagetools inspect --format '{{json .Image}}' ghcr.io/epicgames/unreal-engine@sha256:24aec43b98e8adce5608901e80f7ae69c1374ff897cc9be93110b8117f49211d | jq '{os, architecture, user:.config.User, cwd:.config.WorkingDir, cmd:.config.Cmd, entrypoint:.config.Entrypoint}'
```

**Deployment plan.** Use a bounded foreground command because an unattached shell can exit. Confirm the effective UID, available disk, actual editor executable, Python and Pillow before testing. The controller now checks the candidate path /home/ue4/UnrealEngine/Engine/Binaries/Linux/UnrealEditor. The config alone cannot verify its presence. Check mounted driver libraries and the selected Vulkan device in the private logs. Run the [two-frame check](../../../examples/unreal-studio/README.md#one-command-editor-check). Leave all ports closed for a provider command session.

Use a separate short-lived [read:packages credential](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry) in [Runpod Container Registry Auth](https://docs.runpod.io/get-started/credentials). Scope applies across readable packages. Keep it out of the Pod environment, build arguments and toolkit. Remove the credential and revoke the token after the trial. A local GitHub CLI login does not authenticate the provider.

## Two Runpod pulls stopped at the registry

**Observed 15 December 2026, 10:11 to 10:17 UTC, toolkit 3af00bc.** Runpod v2 registry creation accepts a name, username and password. The Pod takes the credential ID and a fully qualified image separately. The [console guide](https://docs.runpod.io/get-started/credentials) also mentioned a URL field, absent in the operator's form. Use the ghcr.io prefix on the image. No default registry assumption is needed.

Both attempts used one Secure RTX 4090 at $0.89 per GPU hour, 120 GB ephemeral container disk, no mounts or ports, a 25 minute provider deadline and a sleep command limited to 1390 seconds with restart policy NEVER and termination on exit. Verified the provider settings after creation. Two earlier capacity rejections produced no Pod. A RUNNING allocation can still return HTTP 409 for a command while its image downloads.

| Placement | Private pull result | Creation request through confirmed cleanup |
|---|---|---|
| US-IL-1 | Digest pull downloaded and extracted layers, then repeated TOOMANYREQUESTS | 123 seconds |
| EU-RO-1 | Same error. Checked that dev-slim-5.9.0 matched the digest, then changed to that tag on the same Pod. More layers verified before the rate limit recurred. | 221 seconds |

Both deletes returned 204 and each subsequent list was empty. These intervals include API time. At the quoted rate plus [temporary disk](https://docs.runpod.io/pods/pricing), charging every second would cost about $0.087 combined. Neither Pod had a posted billing row on the initial checks. Reconcile by ID in the private ledger. No editor process, toolkit payload, GPU rendering or full image pull was verified. The logs do not establish which quota fired.

**Proposed next experiment.** Avoid more direct GPU pulls until the staging path changes. On a private authorised Linux host, test a single concurrent layer transfer with bounded backoff and digest verification. [Skopeo copy](https://github.com/podman-container-tools/skopeo/blob/main/docs/skopeo-copy.1.md) supports --image-parallel-copies and --retry-times. [Docker](https://docs.docker.com/reference/cli/docker/image/pull/) exposes download concurrency on the daemon. The Runpod Pod request did not expose a daemon setting. A private staging destination needs separate approval, a storage and transfer quote, a retention limit and a plan for getting the image onto the final worker. Never publish the engine to a public registry. This recovery path is untested.

## Checking a private cache

**Verified locally with metadata and test blobs.** The pinned slim manifest contains 30 layers and one config, 25,225,261,528 bytes combined. The largest single blob is 13,397,860,863 bytes. With just the original manifest present, the following check returned zero verified objects and exit status 1. Offline tests cover a complete synthetic directory and a modified layer of unchanged length. A complete Epic cache has yet to pass.

```sh
uv run tools/unreal_benchmark.py image-cache /private/staging/slim-5.9.0
```

The verifier expects Skopeo's [directory layout](https://github.com/containers/image/blob/main/directory/directory_transport.go) with the original manifest.json and unprefixed SHA256 filenames. Pin the source by digest and preserve digests during copy. Only a successful exit verifies all payloads. A matching image says nothing about runtime graphics. The [global volume test](stage-restore.md#replicating-across-data-centres) proved small file retention. A Pod must boot a separate lightweight image before it can read that volume. An archive there cannot replace the provider's initial container pull. Stage into private storage and materialise the editor on a local filesystem with executable permissions before launch. The provider registry credential is for pulls and is unavailable to a staging tool inside a running Pod.
