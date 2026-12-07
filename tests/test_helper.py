"""Tests for omastart-helper against a throwaway HOME. Run: python3 -m unittest discover tests"""

import importlib.machinery
import importlib.util
import os
import tempfile
import unittest

HELPER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "omastart-helper")


def load_helper(root):
    os.environ.update({
        "HOME": root,
        "XDG_CONFIG_HOME": os.path.join(root, "config"),
        "XDG_STATE_HOME": os.path.join(root, "state"),
        "XDG_CACHE_HOME": os.path.join(root, "cache"),
        "XDG_CONFIG_DIRS": os.path.join(root, "etc"),
        "XDG_CURRENT_DESKTOP": "Hyprland",
        "OMARCHY_PATH": os.path.join(root, "omarchy"),
    })
    loader = importlib.machinery.SourceFileLoader("omastart_helper", HELPER)
    spec = importlib.util.spec_from_loader("omastart_helper", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)


def read(path):
    with open(path) as fh:
        return fh.read()


class Base(unittest.TestCase):
    def setUp(self):
        self._env = dict(os.environ)
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.sys_dir = os.path.join(self.root, "etc", "autostart")
        self.user_dir = os.path.join(self.root, "config", "autostart")
        self.lua = os.path.join(self.root, "config", "hypr", "autostart.lua")
        self.h = load_helper(self.root)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)
        self.tmp.cleanup()

    def xdg(self):
        return {i["id"]: i for i in self.h.xdg_items()}


class EscapeTests(Base):
    def test_matches_systemd_escape(self):
        self.assertEqual(self.h.systemd_escape("gnome-keyring-pkcs11"), r"gnome\x2dkeyring\x2dpkcs11")
        self.assertEqual(self.h.systemd_escape("com.onepassword.OnePassword"), "com.onepassword.OnePassword")
        self.assertEqual(self.h.systemd_escape(".hidden"), r"\x2ehidden")

    def test_command_program(self):
        cp = self.h.command_program
        self.assertEqual(cp("uwsm-app -- my-service --flag"), "my-service")
        self.assertEqual(cp("sleep 2 && uwsm-app -- /usr/bin/foo"), "foo")
        self.assertEqual(cp("FOO=1 bar"), "bar")


class XdgTests(Base):
    SYSTEM = "[Desktop Entry]\nName=Thing\nExec=thing --tray\nType=Application\n"

    def test_disable_system_entry_creates_stub_and_enable_removes_it(self):
        write(os.path.join(self.sys_dir, "thing.desktop"), self.SYSTEM)
        self.assertTrue(self.xdg()["xdg:thing"]["enabled"])
        self.h.set_xdg("thing", False)
        self.assertIn("Hidden=true", read(os.path.join(self.user_dir, "thing.desktop")))
        self.assertFalse(self.xdg()["xdg:thing"]["enabled"])
        self.h.set_xdg("thing", True)
        self.assertFalse(os.path.exists(os.path.join(self.user_dir, "thing.desktop")))
        self.assertTrue(self.xdg()["xdg:thing"]["enabled"])
        self.assertEqual(read(os.path.join(self.sys_dir, "thing.desktop")), self.SYSTEM)

    def test_user_entry_round_trip_is_byte_identical(self):
        original = "[Desktop Entry]\nName=Mine\nExec=mine\nX-GNOME-Autostart-enabled=true\n\n[Desktop Action x]\nName=X\n"
        path = os.path.join(self.user_dir, "mine.desktop")
        write(path, original)
        self.h.set_xdg("mine", False)
        self.assertFalse(self.xdg()["xdg:mine"]["enabled"])
        self.assertNotIn("Hidden", read(path).split("[Desktop Action")[1])
        self.h.set_xdg("mine", True)
        self.assertEqual(read(path), original)

    def test_existing_hidden_stub_is_listed_disabled_and_enable_deletes_it(self):
        write(os.path.join(self.sys_dir, "applet.desktop"), self.SYSTEM)
        write(os.path.join(self.user_dir, "applet.desktop"), "[Desktop Entry]\nHidden=true\n")
        self.assertFalse(self.xdg()["xdg:applet"]["enabled"])
        self.h.set_xdg("applet", True)
        self.assertFalse(os.path.exists(os.path.join(self.user_dir, "applet.desktop")))
        backups = os.listdir(os.path.join(self.root, "state", "omastart", "backups"))
        self.assertEqual(len(backups), 1)

    def test_only_show_in_other_desktop_is_skipped(self):
        write(os.path.join(self.sys_dir, "gnomey.desktop"), self.SYSTEM + "OnlyShowIn=GNOME;\n")
        self.assertNotIn("xdg:gnomey", self.xdg())

    def test_locked_names(self):
        write(os.path.join(self.sys_dir, "gnome-keyring-secrets.desktop"), self.SYSTEM)
        self.assertTrue(self.xdg()["xdg:gnome-keyring-secrets"]["locked"])

    def test_unit_name(self):
        write(os.path.join(self.sys_dir, "print-applet.desktop"), self.SYSTEM)
        self.assertEqual(self.xdg()["xdg:print-applet"]["unit"], r"app-print\x2dapplet@autostart.service")


class HyprTests(Base):
    LUA = (
        "-- Extra autostart processes.\n"
        "-- o.launch_on_start(\"my-service\")\n"
        "o.launch_on_start(\"foot --server\")\n"
        "  o.exec_on_start('swaybg -i x.png') -- wallpaper\n"
        "o.launch_on_start(\"foot --server\")\n"
    )

    def test_parses_active_lines_and_ignores_plain_comments(self):
        write(self.lua, self.LUA)
        items = self.h.hypr_items()
        self.assertEqual([i["name"] for i in items], ["foot", "swaybg", "foot"])
        self.assertEqual(len({i["id"] for i in items}), 3)
        self.assertTrue(all(i["enabled"] for i in items))
        self.assertEqual(items[0]["unitPrefix"], "app-Hyprland-foot-")
        self.assertIsNone(items[1]["unitPrefix"])  # exec_on_start has no scope

    def test_toggle_round_trip_is_byte_identical(self):
        write(self.lua, self.LUA)
        second = self.h.hypr_items()[1]["id"]
        self.h.set_hypr(second, False)
        text = read(self.lua)
        self.assertIn("  -- [omastart-off] o.exec_on_start('swaybg -i x.png') -- wallpaper\n", text)
        self.assertFalse(self.h.hypr_items()[1]["enabled"])
        self.h.set_hypr(second, True)
        self.assertEqual(read(self.lua), self.LUA)

    def test_duplicate_commands_toggle_independently(self):
        write(self.lua, self.LUA)
        ids = [i["id"] for i in self.h.hypr_items()]
        self.h.set_hypr(ids[2], False)
        enabled = [i["enabled"] for i in self.h.hypr_items()]
        self.assertEqual(enabled, [True, True, False])

    def test_unknown_id(self):
        write(self.lua, self.LUA)
        with self.assertRaises(LookupError):
            self.h.set_hypr("hypr:nope:0", False)


class OmarchyTests(Base):
    def test_defaults_are_locked(self):
        write(os.path.join(self.root, "omarchy", "default", "hypr", "autostart.lua"),
              'hl.on("hyprland.start", function()\n'
              '  hl.exec_cmd("omarchy-launch-shell")\n'
              '  hl.exec_cmd(o.launch("omarchy-hyprland-monitor-watch"))\n'
              '  hl.exec_cmd("sleep 2 && " .. o.launch("omarchy-drive-automount"))\n'
              'end)\n')
        items = self.h.omarchy_items()
        self.assertEqual([i["name"] for i in items],
                         ["omarchy-launch-shell", "omarchy-hyprland-monitor-watch", "omarchy-drive-automount"])
        self.assertTrue(all(i["locked"] for i in items))
        self.assertEqual(items[1]["unitPrefix"], r"app-Hyprland-omarchy\x2dhyprland\x2dmonitor\x2dwatch-")


class ImpactTests(Base):
    def test_levels(self):
        self.assertEqual(self.h.level(1500), "high")
        self.assertEqual(self.h.level(300), "medium")
        self.assertEqual(self.h.level(10), "low")
        self.assertEqual(self.h.level(None), "unknown")


if __name__ == "__main__":
    unittest.main()
