"""Only imported by the private Stage editor on its game thread."""

import math
import json
import os
from pathlib import Path
import re
import traceback

import unreal as ue
from stage import (
    ARC_FPS,
    ARC_FRAMES,
    RENDER_SIZES,
    SURFACES,
    validate,
    name,
    render_range,
)

root = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir()))
box = root / "Saved" / "Studio" / os.environ["STUDIO_RUN"]
level = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
asset = ue.EditorAssetLibrary
pending = None
busy = False
current = {}
world = "/Game/StudioStage"


def publish(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(path)


def setup():
    if asset.does_asset_exist(world):
        if not level.load_level(world):
            raise RuntimeError("load failed")
        if (root / "stage-state.json").exists():
            current.update(
                validate(json.loads((root / "stage-state.json").read_text()))
            )
    elif not level.new_level(world):
        raise RuntimeError("new level failed")


def finish(label, rgb, emissive=False, *, surface=None):
    path = "/Game/" + label
    if asset.does_asset_exist(path):
        return ue.load_asset(path)
    mat = ue.AssetToolsHelpers.get_asset_tools().create_asset(
        label, "/Game", ue.Material, ue.MaterialFactoryNew()
    )
    edit = ue.MaterialEditingLibrary
    color = edit.create_material_expression(mat, ue.MaterialExpressionConstant3Vector)
    color.set_editor_property("constant", ue.LinearColor(*rgb, 1))
    output = (
        ue.MaterialProperty.MP_EMISSIVE_COLOR
        if emissive
        else ue.MaterialProperty.MP_BASE_COLOR
    )
    if not edit.connect_material_property(color, "", output):
        raise RuntimeError("Could not connect material color")
    if surface is not None:
        metallic, roughness = surface
        for prop, value in (
            (ue.MaterialProperty.MP_METALLIC, metallic),
            (ue.MaterialProperty.MP_ROUGHNESS, roughness),
        ):
            node = edit.create_material_expression(mat, ue.MaterialExpressionConstant)
            node.set_editor_property("r", value)
            if not edit.connect_material_property(node, "", prop):
                raise RuntimeError("Could not connect surface property")
    edit.recompile_material(mat)
    asset.save_loaded_asset(mat)
    return mat


def apply(scene):
    validate(scene)
    owned = {
        a.get_actor_label()[4:]: a
        for a in actors.get_all_level_actors()
        if a.get_actor_label().startswith("AVT_")
    }
    for label, obj in list(owned.items()):
        if (
            label not in scene
            or current.get(label, {}).get("type") != scene[label]["type"]
        ):
            if not actors.destroy_actor(obj):
                raise RuntimeError("Could not clear previous actor")
            del owned[label]
    for label, spec in scene.items():
        kind = spec["type"]
        pos = ue.Vector(*spec["position"])
        cls = {"light": ue.PointLight, "camera": ue.CineCameraActor}.get(
            kind, ue.StaticMeshActor
        )
        obj = owned.get(label)
        if obj is None:
            obj = actors.spawn_actor_from_class(cls, pos)
            obj.set_actor_label("AVT_" + label)
            owned[label] = obj
        obj.root_component.set_mobility(ue.ComponentMobility.MOVABLE)
        obj.set_actor_location(pos, False, True)
        if kind == "light":
            light = obj.get_component_by_class(ue.PointLightComponent)
            # A previous apply can have changed the component before failing
            # on a later actor. Reset from the incoming scene alone.
            light.set_editor_property("source_radius", float(spec.get("source_radius", 0)))
            light.set_intensity(spec["intensity"])
            light.set_light_color(ue.LinearColor(*spec["color"], 1.0), False)
        elif kind == "camera":
            obj.set_actor_rotation(
                ue.MathLibrary.find_look_at_rotation(pos, ue.Vector(*spec["target"])),
                False,
            )
            cine = obj.get_cine_camera_component()
            cine.set_editor_property("current_focal_length", float(spec["lens"]))
            if "exposure_bias" in spec or "exposure_bias" in current.get(label, {}):
                settings = ue.PostProcessSettings()
                if "exposure_bias" in spec:
                    for prop, value in {
                        "auto_exposure_method": ue.AutoExposureMethod.AEM_MANUAL,
                        "auto_exposure_apply_physical_camera_exposure": False,
                        "auto_exposure_bias": float(spec["exposure_bias"]),
                        "bloom_intensity": 0.0,
                        "vignette_intensity": 0.0,
                        "expand_gamut": 0.0,
                        "blue_correction": 0.0,
                        "tone_curve_amount": 0.0,
                    }.items():
                        settings.set_editor_property("override_" + prop, True)
                        settings.set_editor_property(prop, value)
                cine.set_editor_property("post_process_settings", settings)
            focus = ue.CameraFocusSettings()
            focus.set_editor_property(
                "manual_focus_distance", math.dist(spec["position"], spec["target"])
            )
            cine.set_editor_property("focus_settings", focus)
        else:
            path = (
                "/Game/Product/Product"
                if kind == "product"
                else "/Engine/BasicShapes/" + kind.title()
            )
            mesh = ue.load_asset(path)
            if not mesh:
                raise RuntimeError("Missing mesh")
            obj.static_mesh_component.set_static_mesh(mesh)
            comp = obj.static_mesh_component
            if kind == "product":
                for slot in range(comp.get_num_materials()):
                    slot_name = str(comp.get_material_slot_names()[slot])
                    if slot_name.startswith("BrassBand"):
                        material = finish("Brass", (0.94, 0.31, 0.045))
                    elif slot_name.startswith("Grille"):
                        material = finish("GrilleMetal", (0.18, 0.26, 0.29))
                    else:
                        material = finish("Ink", (0.012, 0.037, 0.052))
                    comp.set_material(slot, material)
            elif "surface" in spec:
                surface = spec["surface"]
                comp.set_material(0, finish("Stage_" + surface, *SURFACES[surface]))
            else:
                comp.set_material(
                    0,
                    finish("Slate", (0.06, 0.075, 0.10))
                    if label != "Plinth"
                    else finish("Stone", (0.25, 0.26, 0.27)),
                )
            obj.set_actor_scale3d(ue.Vector(*spec["scale"]))
    current.clear()
    current.update(scene)
    return owned


def inspect():
    return {
        "actors": [
            {
                "label": a.get_actor_label(),
                "class": a.get_class().get_name(),
                "position": list(a.get_actor_location().to_tuple()),
            }
            for a in actors.get_all_level_actors()
        ],
        "assets": list(asset.list_assets("/Game")),
        "scene": current,
        "version": ue.SystemLibrary.get_engine_version(),
        "pid": os.getpid(),
    }


def import_product():
    task = ue.AssetImportTask()
    for k, v in dict(
        filename=str(root / "Product.fbx"),
        automated=True,
        save=True,
        destination_path="/Game/Product",
        replace_existing=True,
    ).items():
        task.set_editor_property(k, v)
    ue.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    paths = list(task.get_editor_property("imported_object_paths"))
    if "/Game/Product/Product.Product" not in paths:
        raise RuntimeError("Import did not return Product mesh")
    mesh = ue.load_asset("/Game/Product/Product")
    return {
        "assets": paths,
        "extent_cm": list(mesh.get_bounds().box_extent.to_tuple()),
        "slots": [
            str(slot.material_slot_name)
            for slot in mesh.get_editor_property("static_materials")
        ],
    }


def sequence(token, degrees=None, reading=None, clip_start=None):
    from stage import camera, selected_view

    if clip_start is not None:
        import performer
        from stage import clip_ticks

        if reading is not None:
            raise ValueError("Choose one action offset")
        _, clip = performer.action(actors, asset)
        clip_ticks(clip_start, clip.get_play_length(), ARC_FPS, 1)
    start = current["Camera"]
    if degrees is not None:
        selected_view(start, 0, degrees)

    cam = next(
        a for a in actors.get_all_level_actors() if a.get_actor_label() == "AVT_Camera"
    )
    seq = ue.AssetToolsHelpers.get_asset_tools().create_asset(
        "Arc_" + token[:10], "/Game", ue.LevelSequence, ue.LevelSequenceFactoryNew()
    )
    seq.set_display_rate(ue.FrameRate(ARC_FPS, 1))
    seq.set_playback_start(0)
    seq.set_playback_end(ARC_FRAMES)
    binding = seq.add_possessable(cam)
    cut = seq.add_track(ue.MovieSceneCameraCutTrack).add_section()
    cut.set_range(0, ARC_FRAMES)
    cut.set_camera_binding_id(seq.get_binding_id(binding))
    section = binding.add_track(ue.MovieScene3DTransformTrack).add_section()
    section.set_range(0, ARC_FRAMES)
    channels = section.get_all_channels()
    previous_yaw = None
    for i in range(ARC_FRAMES):
        t = i / (ARC_FRAMES - 1)
        view = (
            camera(28 + 46 * t * t * (3 - 2 * t), 29, 100 - 20 * t)
            if degrees is None
            else selected_view(start, i, degrees)
        )
        r = ue.MathLibrary.find_look_at_rotation(
            ue.Vector(*view["position"]), ue.Vector(*view["target"])
        )
        yaw = r.yaw
        if previous_yaw is not None:
            yaw = previous_yaw + math.remainder(yaw - previous_yaw, 360)
        previous_yaw = yaw
        for channel, value in zip(
            channels, view["position"] + [r.roll, r.pitch, yaw, 1, 1, 1]
        ):
            channel.add_key(ue.FrameNumber(i), float(value))
    if reading or clip_start is not None:
        import performer

        performer.bind(seq, actors, asset, reading, clip_start)
    if not asset.save_loaded_asset(seq):
        raise RuntimeError("Sequence save failed")
    result = {"sequence": seq.get_path_name(), "frames": ARC_FRAMES}
    if clip_start is not None:
        result["clip_start"] = clip_start
    if degrees is not None:
        result.update(first=start, last=view, degrees=degrees)
    return result


movie = None


def finished(executor, success):
    movie["success"] = bool(success)


def render(token, label, profile, bounds):
    global movie
    first, stop = render_range(profile, bounds)
    if profile == "exr" and "exposure_bias" not in current.get("Camera", {}):
        raise ValueError("EXR requires a fixed exposure camera")
    if not re.fullmatch("Arc_[0-9a-f]{10}", label):
        raise ValueError("Choose a generated Arc sequence")
    seq_path = "/Game/" + label
    if not asset.does_asset_exist(seq_path):
        raise ValueError("Missing sequence")
    service = ue.get_editor_subsystem(ue.MoviePipelineQueueSubsystem)
    queue = service.get_queue()
    if service.is_rendering() or queue.get_jobs():
        raise RuntimeError("The editor queue must be empty")
    dest = box / token
    dest.mkdir()
    job = queue.allocate_new_job(ue.MoviePipelineExecutorJob)
    try:
        job.map = ue.SoftObjectPath(world + ".StudioStage")
        job.sequence = ue.SoftObjectPath(seq_path + "." + label)
        setting = job.get_configuration().find_or_add_setting_by_class
        output = setting(ue.MoviePipelineOutputSetting)
        output.output_directory = ue.DirectoryPath(str(dest))
        output.output_resolution = ue.IntPoint(*RENDER_SIZES[profile])
        if profile in ("hd", "exr"):
            aa = setting(ue.MoviePipelineAntiAliasingSetting)
            aa.spatial_sample_count = 4
            aa.temporal_sample_count = 1
            aa.override_anti_aliasing = True
            aa.anti_aliasing_method = ue.AntiAliasingMethod.AAM_NONE
        output.file_name_format = "shot_{frame_number}"
        output.zero_pad_frame_numbers = 4
        setting(ue.MoviePipelineDeferredPassBase)
        if profile == "exr" or bounds is not None:
            output.use_custom_playback_range = True
            output.custom_start_frame = first
            output.custom_end_frame = stop
        if profile == "exr":
            setting(ue.MoviePipelineColorSetting).disable_tone_curve = True
            setting(ue.MoviePipelineImageSequenceOutput_EXR)
        else:
            setting(ue.MoviePipelineImageSequenceOutput_PNG)
        executor = ue.MoviePipelinePIEExecutor(service)
        executor.on_executor_finished_delegate.add_callable_unique(finished)
        movie = dict(
            executor=executor,
            job=job,
            queue=queue,
            dest=dest,
            count=stop - first,
            ext="exr" if profile == "exr" else "png",
        )
        service.render_queue_with_executor_instance(executor)
    except Exception:
        movie = None
        queue.delete_job(job)
        raise


def dispatch(req):
    global pending
    op = req["op"]
    if op == "render":
        return render(
            req["id"], req["sequence"], req.get("profile", "draft"), req.get("bounds")
        )
    if op == "sequence":
        return sequence(
            req["id"], req.get("degrees"), req.get("reading"), req.get("clip_start")
        )
    if op == "sample":
        import performer

        return performer.sample(actors, asset, req.get('focus', False))
    if op == "cast":
        import performer

        return performer.cast(root, actors, finish)
    if op == "inspect":
        return inspect()
    if op == "import":
        return import_product()
    if op == "save":
        validate(current)
        # A map and its JSON cannot be replaced in one filesystem operation.
        marker = root / ".save-pending"
        marker.touch(exist_ok=False)
        if not level.save_current_level():
            raise RuntimeError("Level save failed")
        publish(root / "stage-state.json", current)
        marker.unlink()
        return {"saved": world}
    if op not in ("apply", "capture"):
        raise ValueError("Unsupported operation")
    scene = validate(req["scene"])
    if op == "capture":
        camera = name(req["camera"])
        if scene[camera]["type"] != "camera":
            raise ValueError("Expected camera")
        w, h = {"inspect": (640, 360), "draft": (960, 540)}[req["mode"]]
    owned = apply(scene)
    if op == "apply":
        return inspect()
    path = box / (req["id"] + ".png")
    task = ue.AutomationLibrary.take_high_res_screenshot(
        w, h, str(path), camera=owned[camera], delay=0.25
    )
    pending = (task, path)


def tick(dt):
    global busy, pending, movie
    if busy:
        return
    busy = True
    try:
        if not (box / "ready.json").exists():
            setup()
            publish(box / "ready.json", inspect())
            return
        path = box / "request.json"
        if not path.exists():
            return
        req = json.loads(path.read_text())
        if not re.fullmatch("[0-9a-f]{32}", req["id"]):
            raise ValueError("Invalid request id")
        if movie:
            if "success" not in movie:
                return
            done, movie = movie, None
            done["queue"].delete_job(done["job"])
            if (
                not done["success"]
                or len(list(done["dest"].glob("shot_*." + done["ext"])))
                != done["count"]
            ):
                raise RuntimeError("Render failed or frames missing")
            result = {"frames": done["count"], "directory": str(done["dest"])}
        elif pending:
            task, png = pending
            if not task.is_task_done() or not png.exists():
                return
            result = {"png": png.name}
            pending = None
        else:
            result = dispatch(req)
            if pending or movie:
                return
        path.unlink()
        publish(box / "reply.json", {"ok": True, "id": req["id"], "result": result})
    except Exception as exc:
        ue.log_error(traceback.format_exc())
        pending = None
        (box / "request.json").unlink(missing_ok=True)
        publish(box / "reply.json", {"ok": False, "error": type(exc).__name__})
        if not (box / "ready.json").exists():
            ue.unregister_slate_post_tick_callback(handle)
    finally:
        busy = False


handle = ue.register_slate_post_tick_callback(tick)
