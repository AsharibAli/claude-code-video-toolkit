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
