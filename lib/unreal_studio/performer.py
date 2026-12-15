"""Private Stage example. Import the original Beacon skeletal mesh and baked action."""

import unreal as ue

COLORS = {
    "Porcelain": (0.84, 0.74, 0.54),
    "Graphite": (0.009, 0.021, 0.04),
    "Lagoon": (0.008, 0.27, 0.27),
    "Marigold": (0.99, 0.26, 0.025),
    "Ice": (0.32, 0.95, 1),
}


def cast(root, actors, finish):
    if ue.EditorAssetLibrary.list_assets("/Game/Beacon") or any(
        a.get_actor_label() == "Beacon" for a in actors.get_all_level_actors()
    ):
        raise ValueError("Use a fresh stage for the Beacon import")
    task = ue.AssetImportTask()
    for key, value in dict(
        filename=str(root / "Beacon.fbx"),
        automated=True,
        save=True,
        destination_path="/Game/Beacon",
        replace_existing=False,
    ).items():
        task.set_editor_property(key, value)
    ue.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    paths = list(task.get_editor_property("imported_object_paths"))
    assets = [ue.load_asset(p) for p in paths]
    meshes = [a for a in assets if isinstance(a, ue.SkeletalMesh)]
    clips = [a for a in assets if isinstance(a, ue.AnimSequence)]
    if len(meshes) != 1 or len(clips) != 1:
        raise RuntimeError(f"Expected a mesh and clip. Found {paths}")
    mesh = meshes[0]
    clip = clips[0]
    actor = actors.spawn_actor_from_class(ue.SkeletalMeshActor, ue.Vector(0, 0, 0))
    actor.set_actor_label("Beacon")
    actor.set_actor_rotation(ue.Rotator(yaw=90.0), False)
    comp = actor.skeletal_mesh_component
    comp.set_skeletal_mesh_asset(mesh)
    slots = list(map(str, comp.get_material_slot_names()))
    for index, key in enumerate(slots):
        comp.set_material(index, finish("Beacon" + key, COLORS[key]))
    return dict(
        assets=paths,
        slots=slots,
        clip=clip.get_path_name(),
        seconds=clip.get_play_length(),
        joints=[str(comp.get_bone_name(i)) for i in range(comp.get_num_bones())],
        bounds=list(actor.get_actor_bounds(False)[1].to_tuple()),
    )


def bind(seq, actors, asset, reading):
    actor = next(
        a for a in actors.get_all_level_actors() if a.get_actor_label() == "Beacon"
    )
    clips = [
        a
        for a in map(ue.load_asset, asset.list_assets("/Game/Beacon"))
        if isinstance(a, ue.AnimSequence)
    ]
    if len(clips) != 1:
        raise RuntimeError("Expected one Beacon action")
    binding = seq.add_possessable(actor)
    track = binding.add_track(ue.MovieSceneSkeletalAnimationTrack)
    section = track.add_section()
    section.set_range(0, 150)
    settings = section.get_editor_property("params")
    settings.set_editor_property("animation", clips[0])
    rate = seq.get_tick_resolution()
    offset = {"prompt": 0, "pause": 5}[reading]
    settings.set_editor_property(
        "start_frame_offset",
        ue.FrameNumber(round(offset * rate.numerator / rate.denominator)),
    )
    section.set_editor_property("params", settings)
