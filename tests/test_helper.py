"""Tests for omastart-helper against a throwaway HOME. Run: python3 -m unittest discover tests"""

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import stat
import time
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


class BoundedReadTests(Base):
    def test_reads_a_regular_file_and_a_symlink_to_one(self):
        path = os.path.join(self.root, "a.txt")
        write(path, "hello")
        link = os.path.join(self.root, "b.txt")
        os.symlink(path, link)
        self.assertEqual(self.h.read_text(path), "hello")
        self.assertEqual(self.h.read_text(link), "hello")

    def test_fifo_is_rejected_without_blocking(self):
        fifo = os.path.join(self.root, "fifo")
        os.mkfifo(fifo)
        started = time.monotonic()
        self.assertIsNone(self.h.read_text(fifo))
        self.assertLess(time.monotonic() - started, 1)

    def test_directory_and_missing_file_are_rejected(self):
        self.assertIsNone(self.h.read_text(self.root))
        self.assertIsNone(self.h.read_text(os.path.join(self.root, "missing")))

    def test_oversized_file_is_rejected(self):
        path = os.path.join(self.root, "big")
        write(path, "x" * (self.h.MAX_FILE_BYTES + 1))
        self.assertIsNone(self.h.read_text(path))
        self.assertEqual(self.h.read_text(path, limit=self.h.MAX_FILE_BYTES + 1), "x" * (self.h.MAX_FILE_BYTES + 1))

    def test_fifo_in_autostart_is_skipped(self):
        os.makedirs(self.user_dir)
        os.mkfifo(os.path.join(self.user_dir, "trap.desktop"))
        write(os.path.join(self.user_dir, "ok.desktop"), "[Desktop Entry]\nName=Ok\nExec=ok\n")
        self.assertEqual(sorted(self.xdg()), ["xdg:ok"])

    def test_toggle_refuses_a_non_regular_user_file(self):
        write(os.path.join(self.sys_dir, "app.desktop"), "[Desktop Entry]\nName=App\nExec=app\n")
        os.makedirs(self.user_dir)
        fifo = os.path.join(self.user_dir, "app.desktop")
        os.mkfifo(fifo)
        with self.assertRaises(ValueError):
            self.h.set_xdg("app", False)
        self.assertTrue(stat.S_ISFIFO(os.lstat(fifo).st_mode))


class SnapshotRetentionTests(Base):
    BOOT = "0123abcd-0123-4abc-8def-0123456789ab"

    def snapshot(self, start, age):
        path = os.path.join(self.h.SNAPSHOT_DIR, "session-%s-%d.json" % (self.BOOT, start))
        write(path, "{}")
        stamp = time.time() - age
        os.utime(path, (stamp, stamp))
        return path

    def test_keeps_the_newest_snapshots_and_nothing_else_is_touched(self):
        paths = [self.snapshot(start, age=100 - start) for start in range(8)]
        unrelated = os.path.join(self.h.SNAPSHOT_DIR, "notes.txt")
        write(unrelated, "keep me")
        os.utime(unrelated, (0, 0))
        os.makedirs(os.path.join(self.h.SNAPSHOT_DIR, "sub"))
        target = os.path.join(self.root, "outside.json")
        write(target, "{}")
        link = os.path.join(self.h.SNAPSHOT_DIR, "session-%s-99.json" % self.BOOT)
        os.symlink(target, link)
        os.utime(link, (0, 0), follow_symlinks=False)

        self.h.prune_snapshots()

        remaining = sorted(p for p in paths if os.path.exists(p))
        self.assertEqual(remaining, sorted(paths[3:]))
        self.assertTrue(os.path.exists(unrelated))
        self.assertTrue(os.path.isdir(os.path.join(self.h.SNAPSHOT_DIR, "sub")))
        self.assertTrue(os.path.lexists(link))
        self.assertTrue(os.path.exists(target))

    def test_name_pattern(self):
        match = self.h.SNAPSHOT_NAME.match
        self.assertTrue(match("session-%s-123.json" % self.BOOT))
        self.assertTrue(match("session-unknown-0.json"))
        self.assertFalse(match("session-%s-123.json.tmp" % self.BOOT))
        self.assertFalse(match("session-evil-1.json"))
        self.assertFalse(match("other.json"))


class DeadlineTests(Base):
    def test_slow_command_reports_an_error_instead_of_hanging(self):
        self.h.DEADLINE_S = 1
        self.h.cmd_list = lambda: time.sleep(5)
        out = io.StringIO()
        started = time.monotonic()
        with contextlib.redirect_stdout(out):
            code = self.h.main(["list"])
        self.assertLess(time.monotonic() - started, 3)
        self.assertEqual(code, 1)
        result = json.loads(out.getvalue())
        self.assertFalse(result["ok"])
        self.assertIn("longer than", result["error"])


if __name__ == "__main__":
    unittest.main()
