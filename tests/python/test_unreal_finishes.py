"""Offline material graph wiring and reuse. No editor or GPU required."""

import importlib.util
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, call, patch

STUDIO = Path(__file__).resolve().parents[2] / "lib/unreal_studio"
sys.path.insert(0, str(STUDIO))
import stage


def load(name):
    spec = importlib.util.spec_from_file_location(name, STUDIO / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Finishes(unittest.TestCase):
    def setUp(self):
        ue = self.ue = MagicMock()
        ue.Paths.convert_relative_path_to_full.return_value = "."
        ue.EditorAssetLibrary.does_asset_exist.return_value = False
        with patch.dict(sys.modules, unreal=ue), patch.dict(os.environ, STUDIO_RUN="test"):
            self.editor = load("editor")
            self.performer = load("performer")

    def test_separate_material_names(self):
        p = self.performer
        self.assertFalse(set(p.FINISHES) & (set(p.COLORS) | set(p.EMISSION)))
        self.assertFalse(set(p.COLORS) & set(p.EMISSION))
        for key, (rgb, metallic, roughness) in p.FINISHES.items():
            self.assertEqual(len(rgb), 3)
            for value in (*rgb, metallic, roughness):
                with self.subTest(slot=key):
                    stage.number(value, 0, 1)

    def test_graph(self):
        edit = self.ue.MaterialEditingLibrary
        prop = self.ue.MaterialProperty
        color, metal, rough = MagicMock(), MagicMock(), MagicMock()
        edit.create_material_expression.side_effect = [color, metal, rough]
        mat = self.editor.finish("Test", (1, 0, 0), surface=(0.8, 0.26))
        metal.set_editor_property.assert_called_once_with("r", 0.8)
        rough.set_editor_property.assert_called_once_with("r", 0.26)
        self.assertEqual(
            edit.connect_material_property.call_args_list,
            [
                call(color, "", prop.MP_BASE_COLOR),
                call(metal, "", prop.MP_METALLIC),
                call(rough, "", prop.MP_ROUGHNESS),
            ],
        )
        self.ue.EditorAssetLibrary.save_loaded_asset.assert_called_once_with(mat)

    def test_legacy_and_emissive(self):
        edit = self.ue.MaterialEditingLibrary
        for emissive in (False, True):
            edit.reset_mock()
            self.editor.finish("Test", (1, 0, 0), emissive)
            self.assertEqual(edit.create_material_expression.call_count, 1)
            prop = self.ue.MaterialProperty
            self.assertEqual(
                edit.connect_material_property.call_args.args[-1],
                prop.MP_EMISSIVE_COLOR if emissive else prop.MP_BASE_COLOR,
            )

    def test_graph_failure(self):
        edit = self.ue.MaterialEditingLibrary
        edit.connect_material_property.side_effect = [True, False]
        with self.assertRaisesRegex(RuntimeError, "surface"):
            self.editor.finish("Test", (1, 0, 0), surface=(0, 0.3))
        self.ue.EditorAssetLibrary.save_loaded_asset.assert_not_called()

    def test_radius_validation_and_reset(self):
        spec = dict(type="light", position=[0, 0, 20], intensity=3, color=[1, 1, 1])
        for bad in (-1, 1001, "1", True, float("nan")):
            with self.assertRaises(ValueError):
                stage.validate({"Key": dict(spec, source_radius=bad)})
        with self.assertRaises(ValueError):
            stage.validate({"Camera": dict(stage.camera(0), source_radius=1)})
        obj = MagicMock()
        obj.get_actor_label.return_value = "AVT_Key"
        self.editor.actors.get_all_level_actors.return_value = [obj]
        self.editor.current.update(Key=spec)
        self.editor.apply({"Key": dict(spec, source_radius=12)})
        # Simulate the stale scene record after a failure on a later actor.
        self.editor.current.update(Key=spec)
        self.editor.apply({"Key": spec})
        light = obj.get_component_by_class.return_value
        self.assertEqual(
            light.set_editor_property.call_args_list,
            [call("source_radius", 12.0), call("source_radius", 0.0)],
        )
