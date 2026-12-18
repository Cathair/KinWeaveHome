from __future__ import annotations

import sys
import unittest
from pathlib import Path

ADDON_DIR = Path(__file__).resolve().parents[1] / "kinweave_haos"
sys.path.insert(0, str(ADDON_DIR))

from app.capabilities import derive_capabilities  # noqa: E402


class CapabilityTests(unittest.TestCase):
    def test_light_capabilities_come_from_attributes(self):
        caps = derive_capabilities(
            "light",
            {
                "supported_color_modes": ["color_temp", "hs"],
                "brightness": 120,
                "effect_list": ["rainbow"],
                "supported_features": 0,
            },
        )
        self.assertIn("turn_on", caps)
        self.assertIn("turn_off", caps)
        self.assertIn("toggle", caps)
        self.assertIn("set_brightness", caps)
        self.assertIn("set_color_temp", caps)
        self.assertIn("set_color", caps)
        self.assertIn("set_effect", caps)

    def test_simple_onoff_light_has_no_dim_capability(self):
        caps = derive_capabilities(
            "light", {"brightness": None, "supported_features": 0}
        )
        self.assertEqual(caps, ["turn_on", "turn_off", "toggle"])

    def test_switch_and_cover(self):
        switch_caps = derive_capabilities("switch", {})
        self.assertEqual(
            switch_caps, ["turn_on", "turn_off", "toggle"]
        )
        cover_caps = derive_capabilities(
            "cover", {"current_position": 40, "supported_features": 4}
        )
        self.assertEqual(
            cover_caps, ["open", "close", "stop", "set_position"]
        )

    def test_climate_and_lock(self):
        caps = derive_capabilities(
            "climate",
            {
                "temperature": 23,
                "hvac_modes": ["off", "heat"],
                "fan_modes": ["auto"],
                "target_temp_step": 0.5,
            },
        )
        for expected in ("set_temperature", "set_hvac_mode", "set_fan_mode"):
            self.assertIn(expected, caps)
        self.assertEqual(
            derive_capabilities("lock", {"supported_features": 1}),
            ["lock", "unlock", "open"],
        )

    def test_media_player_and_vacuum(self):
        media_caps = derive_capabilities(
            "media_player",
            {
                "volume_level": 0.4,
                "source_list": ["HDMI1"],
                "supported_features": 1 | 4 | 8 | 2048 | 16384,
            },
        )
        for expected in ("play_pause", "set_volume", "mute", "select_source", "play"):
            self.assertIn(expected, media_caps)
        vacuum_caps = derive_capabilities(
            "vacuum", {"supported_features": 4096 | 4 | 16, "fan_speed_list": ["max"]}
        )
        for expected in ("start", "pause", "return_home", "set_fan_speed"):
            self.assertIn(expected, vacuum_caps)

    def test_unknown_domain_is_read_only_but_present(self):
        self.assertEqual(derive_capabilities("my_new_thing", {"foo": "bar"}), [])
        self.assertEqual(derive_capabilities("sensor", {}), [])

    def test_automation_button_scene(self):
        self.assertIn("trigger", derive_capabilities("automation", {}))
        self.assertEqual(derive_capabilities("button", {}), ["press"])
        self.assertEqual(derive_capabilities("scene", {}), ["activate"])


if __name__ == "__main__":
    unittest.main()
