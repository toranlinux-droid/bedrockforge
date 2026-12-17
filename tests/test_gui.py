import os
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

sys.argv.append("--headless")
import gui


class ResolveDirTests(unittest.TestCase):
    def test_default_instance_returns_home(self):
        self.assertEqual(gui.resolve_dir("default"), gui.HOME_DIR)

    def test_rejects_parent_and_absolute_names(self):
        self.assertEqual(gui.resolve_dir(".."), gui.HOME_DIR)
        self.assertEqual(gui.resolve_dir("../escape"), gui.HOME_DIR)
        self.assertEqual(gui.resolve_dir("/tmp/escape"), gui.HOME_DIR)

    def test_rejects_symlinked_instance(self):
        with tempfile.TemporaryDirectory() as d:
            outside = tempfile.mkdtemp()
            link = os.path.join(d, "linked")
            os.symlink(outside, link)
            with patch.object(gui, "SERVERS_DIR", d):
                self.assertEqual(gui.resolve_dir("linked"), gui.HOME_DIR)


class PropertyTests(unittest.TestCase):
    def test_numeric_property_validation(self):
        self.assertIsNone(gui.validate_prop("server-port", "19132"))
        self.assertIsNotNone(gui.validate_prop("server-port", "70000"))
        self.assertIsNotNone(gui.validate_prop("tick-distance", "four"))

    def test_set_and_get_property(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "server.properties"), "w", encoding="utf-8") as f:
                f.write("server-name=Test\n")
            self.assertTrue(gui.set_prop(d, "server-port", "19132"))
            self.assertEqual(gui.get_prop(d, "server-port"), "19132")


class ArchiveTests(unittest.TestCase):
    def test_safe_extract_rejects_zip_slip(self):
        with tempfile.TemporaryDirectory() as d:
            archive = os.path.join(d, "bad.zip")
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("../escape.txt", "bad")
            dest = os.path.join(d, "dest")
            os.makedirs(dest)
            with self.assertRaises(ValueError):
                gui.safe_extract(archive, dest)


class ServerParserTests(unittest.TestCase):
    def test_parse_file_list(self):
        self.assertEqual(
            gui.ServerCore._parse_file_list("worlds/level.dat: 12, worlds/level.dat_old: 7"),
            {"worlds/level.dat": 12, "worlds/level.dat_old": 7},
        )

    def test_parse_file_list_rejects_invalid_line(self):
        self.assertIsNone(gui.ServerCore._parse_file_list("worlds/level.dat"))

    def test_engine_update_stops_if_existing_world_cannot_be_backed_up(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "worlds"))
            core = gui.ServerCore(d)
            with patch.object(core, "backup", return_value=(None, "Backup failed: disk full")), \
                 patch.object(gui.urllib.request, "urlopen") as urlopen:
                ok, message = core.update_engine()
            self.assertFalse(ok)
            self.assertIn("Backup failed", message)
            urlopen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
