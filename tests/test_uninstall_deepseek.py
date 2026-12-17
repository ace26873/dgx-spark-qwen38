#!/usr/bin/env python3
"""uninstall.sh and the DeepSeek V4.1 Flash 1214 lane's pack (install-deepseek-v41.sh): the model kept as the pack publishes
it, and the command printed to reclaim the space naming the lane's own files.

The lane writes its window in the model's header (install-deepseek-v41.sh, THE WINDOW): uninstall.sh kept the model with
the lane's window, its sha256 no longer the pack's, where the lane's own --uninstall writes it back; and for a folder of
the user's choosing, which may hold more than the lane's files (a disk's own mount point), it printed rm -rf of the whole
folder (found in review, 2026-12-17). The blocks run here as uninstall.sh has them, in throwaway folders."""
import pathlib
import shutil
import struct
import subprocess
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parents[1]
TEXT = (REPO / "uninstall.sh").read_text()
BASE = "DeepSeek-V4.1-Flash-vq8sh14-q4k-mtpnative.gguf"
VISION = "DeepSeek-V4.1-Flash.vision.gguf"


def block(start, end):
    i = TEXT.index(start)
    return TEXT[i:TEXT.index(end, i) + len(end)]


def function(name):
    i = TEXT.index(f"{name}() {{")
    return TEXT[i:TEXT.index("\n}\n", i) + 3]


NAMES = block("# its model's and its vision tower's names", 'install-deepseek-v41.sh" 2>/dev/null || true)"\n')
WINDOW = block("# The DeepSeek V4.1 Flash 1214 lane's model, kept like every other checkpoint", "\n  fi\nfi\n")
RECLAIM = block("# the DeepSeek lane's folder whole when it is the default one", "\nfi\n")
LISTED = block("# the lane's files alone, and their size as du counts it", "\nfi\n")


def gguf(window, filler=b"the model of this test\n"):
    """A GGUF of the test's: version 3, no tensor, its architecture and its window (deepseek4.context_length, a u64)."""
    def kv(key, kind, value):
        return struct.pack("<Q", len(key)) + key + struct.pack("<I", kind) + value
    arch = kv(b"general.architecture", 8, struct.pack("<Q", 9) + b"deepseek4")
    return (b"GGUF" + struct.pack("<IQQ", 3, 0, 2) + arch
            + kv(b"deepseek4.context_length", 10, struct.pack("<Q", window)) + filler)


class Box:
    def __init__(self, test):
        self.t = pathlib.Path(tempfile.mkdtemp(prefix="uninst-deepseek-"))
        test.addCleanup(shutil.rmtree, self.t, True)
        self.home = self.t / "home"
        self.default = self.home / ".local" / "share" / "qwen38-deepseek-v41"

    def run(self, folder, *blocks, priv=0, priv_done=0):
        script = (f'set -euo pipefail\nREPO_DIR="{REPO}"; HOME="{self.home}"; CONFIG_DIR="$HOME/.config/qwen38"\n'
                  f'PRIV={priv}; PRIV_DONE={priv_done}; DEEPSEEK_V41_DIR="{folder}"\n'
                  + function("dir_size") + function("rm_cmd") + NAMES + function("dsv_own") + "".join(blocks)
                  + "echo BLOCKS-END\n")
        r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=60,
                           env={"PATH": "/usr/bin:/bin", "HOME": str(self.home)})
        out = r.stdout + r.stderr
        assert r.returncode == 0 and "BLOCKS-END" in out, out
        return out


class TheModelGoesBackAsThePackPublishesIt(unittest.TestCase):
    def test_its_window_is_written_back_and_its_check_goes_with_it(self):
        box = Box(self)
        box.default.mkdir(parents=True)
        (box.default / BASE).write_bytes(gguf(524288))
        (box.default / ".checked").mkdir()
        (box.default / ".checked" / BASE).write_text("its record\n")
        (box.default / ".checked" / "pins-0123456789abcdef").write_text("")
        box.run(box.default, WINDOW)
        self.assertEqual((box.default / BASE).read_bytes(), gguf(1048576))
        self.assertFalse((box.default / ".checked" / BASE).exists(), "the next install checks it again")
        # the marks of the pins its files were checked against go too: they say the model is the one the lane serves,
        # which it no longer is (found in review, 2026-12-17)
        self.assertEqual(list((box.default / ".checked").glob("pins-*")), [])

    def test_through_a_link_the_file_it_leads_to_and_the_link_kept(self):
        box = Box(self)
        other = box.t / "nvme"
        other.mkdir()
        (other / BASE).write_bytes(gguf(524288))
        box.default.mkdir(parents=True)
        (box.default / BASE).symlink_to(other / BASE)
        box.run(box.default, WINDOW)
        self.assertEqual((other / BASE).read_bytes(), gguf(1048576))
        self.assertTrue((box.default / BASE).is_symlink())

    def test_nothing_moves_while_sudo_was_refused_or_the_file_is_not_this_users(self):
        box = Box(self)
        box.default.mkdir(parents=True)
        model = box.default / BASE
        model.write_bytes(gguf(524288))
        (box.default / ".checked").mkdir()
        (box.default / ".checked" / BASE).write_text("its record\n")
        (box.default / ".checked" / "pins-0123456789abcdef").write_text("")
        # the units were not taken away: the lane may still serve from it
        box.run(box.default, WINDOW, priv=1, priv_done=0)
        self.assertEqual(model.read_bytes(), gguf(524288))
        model.chmod(0o444)
        try:
            box.run(box.default, WINDOW, priv=1, priv_done=1)
            self.assertEqual(model.read_bytes(), gguf(524288))
        finally:
            model.chmod(0o644)
        self.assertTrue((box.default / ".checked" / BASE).exists())
        self.assertTrue((box.default / ".checked" / "pins-0123456789abcdef").exists())
        # a model the window tool does not read stays as it is, its record too
        model.write_bytes(b"not a GGUF")
        box.run(box.default, WINDOW, priv=1, priv_done=1)
        self.assertEqual(model.read_bytes(), b"not a GGUF")
        self.assertTrue((box.default / ".checked" / BASE).exists())


class TheReclaimCommandNamesTheLanesOwn(unittest.TestCase):
    def test_the_default_folder_goes_whole(self):
        box = Box(self)
        (box.default / "kv").mkdir(parents=True)
        (box.default / BASE).write_bytes(gguf(1048576))
        out = box.run(box.default, RECLAIM)
        self.assertIn(f"  rm -rf '{box.default}'    # ", out)
        self.assertIn("DeepSeek V4.1 Flash 1214 lane pack", out)

    def test_a_folder_of_the_users_own_keeps_what_is_not_the_lanes(self):
        box = Box(self)
        mine = box.t / "disk"
        for d in ("deepseek-engram", "kv", ".checked", "photos"):
            (mine / d).mkdir(parents=True)
        (mine / BASE).write_bytes(gguf(1048576))
        (mine / VISION).write_bytes(b"its vision tower")
        out = box.run(mine, RECLAIM)
        own = " ".join(f"'{mine / f}'" for f in (BASE, VISION, "deepseek-engram", "kv", ".checked"))
        self.assertIn(f"  rm -rf {own}    # DeepSeek V4.1 Flash 1214 lane pack, in {mine}\n", out)
        self.assertNotIn("photos", out)
        self.assertNotIn(f"'{mine}'", out)

    def test_its_listing_counts_the_lanes_files_alone(self):
        """The listing of what stays said the size of a whole folder of the user's choosing (a disk's own mount point) as
        the lane's pack (found in review, 2026-12-17)."""
        box = Box(self)
        mine = box.t / "disk"
        (mine / "photos").mkdir(parents=True)
        (mine / "photos" / "big.bin").write_bytes(b"\1" * (3 << 20))
        (mine / BASE).write_bytes(gguf(1048576))
        (mine / VISION).write_bytes(b"its vision tower")
        out = box.run(mine, LISTED)
        size = subprocess.run(["du", "-sch", "--", str(mine / BASE), str(mine / VISION)], capture_output=True,
                              text=True, env={"PATH": "/usr/bin:/bin"}).stdout.splitlines()[-1].split()[0]
        self.assertIn(f"  weights   {mine} ({size}, DeepSeek V4.1 Flash 1214 lane: its pack and its Engram tables)", out)
        self.assertNotIn("M,", out.split("weights", 1)[1].split("\n", 1)[0])
        (mine / BASE).unlink()
        (mine / VISION).unlink()
        self.assertEqual(box.run(mine, LISTED).strip(), "BLOCKS-END")

    def test_a_folder_with_none_of_its_files_left_prints_nothing(self):
        box = Box(self)
        mine = box.t / "disk"
        (mine / "photos").mkdir(parents=True)
        out = box.run(mine, RECLAIM)
        self.assertEqual(out.strip(), "BLOCKS-END")


if __name__ == "__main__":
    unittest.main()
