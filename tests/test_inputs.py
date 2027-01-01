"""Synthetic tests: no device, firmware, private libraries or network needed."""
import gzip
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from phk110lib import LOCK, align, boot_parts, cpio_entries, decompress, vendor_ramdisks


def newc(name, content=b"", mode=0o100644):
    encoded = name.encode() + b"\0"
    fields = [1, mode, 0, 0, 1, 0, len(content), 0, 0, 0, 0, len(encoded), 0]
    result = b"070701" + b"".join(f"{v:08x}".encode() for v in fields) + encoded
    result += b"\0" * (align(len(result), 4) - len(result))
    result += content
    return result + b"\0" * (align(len(result), 4) - len(result))


class RamdiskTests(unittest.TestCase):
    def test_concatenated_archives_and_gzip(self):
        data = newc("./system/bin/tool", b"synthetic", 0o100755) + newc("TRAILER!!!")
        data += b"\0" * (align(len(data), 512) - len(data))
        data += newc("vendor/etc/example", b"config") + newc("TRAILER!!!")
        entries = cpio_entries(decompress(gzip.compress(data)))
        self.assertEqual(entries["system/bin/tool"], (0o100755, b"synthetic"))
        self.assertEqual(entries["vendor/etc/example"][1], b"config")
        self.assertEqual(len(entries), 2)

    def test_rejects_traversal_and_absolute_names(self):
        for name in ("../outside", "/absolute", "lib/modules/../../outside"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                cpio_entries(newc(name, b"x"))

    def test_rejects_truncation_and_unknown_compression(self):
        for data in (b"070701", newc("file", b"0123456789")[:-8], b"not-an-archive"):
            with self.subTest(data=data[:6]), self.assertRaises(ValueError):
                cpio_entries(data)
        with self.assertRaises(ValueError):
            decompress(b"not-compressed")

    def test_rejects_embedded_nul_in_name(self):
        with self.assertRaises(ValueError):
            cpio_entries(newc("prefix\0suffix", b"x"))


class BootTests(unittest.TestCase):
    def read_boot(self, data):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.img"
            path.write_bytes(data)
            return boot_parts(path)

    def test_kernel_and_ramdisk_alignment(self):
        header = bytearray(4096)
        header[:8] = b"ANDROID!"
        struct.pack_into("<II", header, 8, 3, 4)
        struct.pack_into("<I", header, 40, 4)
        data = bytes(header) + b"abc" + b"\0" * 4093 + b"disk"
        _, kernel, ramdisk = self.read_boot(data)
        self.assertEqual((kernel, ramdisk), (b"abc", b"disk"))
        with self.assertRaises(ValueError):
            self.read_boot(data[:-1])

    def test_rejects_short_or_wrong_headers(self):
        for data in (b"ANDROID!", bytes(4096)):
            with self.assertRaises(ValueError):
                self.read_boot(data)

    def test_vendor_v4_fragment_bounds(self):
        data = bytearray(3 * 4096)
        data[:8] = b"VNDRBOOT"
        struct.pack_into("<II", data, 8, 4, 4096)
        struct.pack_into("<I", data, 24, 8)
        struct.pack_into("<II", data, 2096, 2128, 0)
        struct.pack_into("<III", data, 2112, 108, 1, 108)
        data[4096:4104] = b"ramdisk!"
        struct.pack_into("<II", data, 8192, 8, 0)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.img"
            path.write_bytes(data)
            self.assertEqual(vendor_ramdisks(path), [b"ramdisk!"])
            struct.pack_into("<II", data, 8192, 9, 0)
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                vendor_ramdisks(path)


class LockTests(unittest.TestCase):
    def test_manifest_checksum_and_immutable_projects(self):
        path = ROOT / "manifests/yarp-pinned.xml"
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),
                         LOCK["yarp"]["manifest_file_sha256"])
        projects = ET.parse(path).getroot().findall("project")
        self.assertGreater(len(projects), 100)
        paths = set()
        for project in projects:
            self.assertRegex(project.attrib["revision"], r"^[0-9a-f]{40}$")
            name = project.get("path", project.attrib["name"])
            self.assertNotIn(name, paths)
            self.assertFalse(Path(name).is_absolute())
            self.assertNotIn("..", Path(name).parts)
            paths.add(name)

    def test_private_payload_manifest_is_metadata_only(self):
        path = ROOT / "devices/yarp/expected-proprietary-files.json"
        records = json.loads(path.read_text())
        self.assertEqual(len(records), 110)
        for name, record in records.items():
            self.assertEqual(set(record), {"source", "sha256"})
            self.assertIsNotNone(re.fullmatch(r"[0-9a-f]{64}", record["sha256"]))
            self.assertNotIn("..", Path(name).parts)
            self.assertFalse(Path(name).is_absolute())


if __name__ == "__main__":
    unittest.main()
