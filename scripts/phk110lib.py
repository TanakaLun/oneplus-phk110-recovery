"""Shared local build helpers. This module never accesses a connected phone."""
from pathlib import Path, PurePosixPath
import gzip
import hashlib
import json
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / "sources.lock.json").read_text())


def run(command, **kwargs):
    return subprocess.run([str(p) for p in command], check=True, **kwargs)


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_image(path, name):
    expected = LOCK["firmware_images"][name]
    if Path(path).stat().st_size != expected["bytes"] or sha256(path) != expected["sha256"]:
        raise ValueError(f"{name}: expected the exact {LOCK['device']['firmware']} image; see sources.lock.json")


def align(value, page=4096):
    if value < 0 or page <= 0:
        raise ValueError("invalid alignment")
    return (value + page - 1) // page * page


def decompress(data):
    if data.startswith((b"070701", b"070702")):
        return data
    if data.startswith(b"\x1f\x8b"):
        return gzip.decompress(data)
    if data[:4] in (b"\x02\x21\x4c\x18", b"\x04\x22\x4d\x18"):
        return subprocess.check_output(["lz4", "-d", "-c"], input=data)
    raise ValueError("expected newc, gzip or LZ4 ramdisk")


def cpio_entries(data):
    """Read newc archives, including concatenated archives, without extracting."""
    offset = 0
    entries = {}
    while offset < len(data):
        if data[offset:offset + 1] == b"\0":
            offset += 1
            continue
        if data[offset:offset + 6] not in (b"070701", b"070702"):
            raise ValueError(f"invalid newc header at {offset}")
        header = data[offset:offset + 110]
        if len(header) != 110:
            raise ValueError("truncated newc header")
        values = [int(header[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        namesize, size = values[11], values[6]
        start = align(offset + 110 + namesize, 4)
        end = start + size
        name_end = offset + 110 + namesize
        if namesize < 1 or end > len(data) or data[name_end - 1:name_end] != b"\0":
            raise ValueError("truncated newc entry")
        name = data[offset + 110:offset + 110 + namesize - 1].decode()
        if "\0" in name:
            raise ValueError("invalid newc name")
        offset = align(end, 4)
        if name == "TRAILER!!!":
            continue
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("unsafe ramdisk entry")
        if str(path) != ".":
            entries[str(path)] = (values[1], data[start:end])
    return entries


def boot_parts(path):
    data = Path(path).read_bytes()
    if len(data) < 4096 or data[:8] != b"ANDROID!" or struct.unpack_from("<I", data, 40)[0] not in (3, 4):
        raise ValueError("expected Android boot header v3 or v4")
    kernel_size, ramdisk_size = struct.unpack_from("<II", data, 8)
    start = 4096 + align(kernel_size)
    if 4096 + kernel_size > len(data) or start + ramdisk_size > len(data):
        raise ValueError("truncated boot image")
    return data, data[4096:4096 + kernel_size], data[start:start + ramdisk_size]


def recovery_entries(path):
    return cpio_entries(decompress(boot_parts(path)[2]))


def vendor_ramdisks(path):
    data = Path(path).read_bytes()
    if len(data) < 2112 or data[:8] != b"VNDRBOOT":
        raise ValueError("expected vendor_boot image")
    version, page = struct.unpack_from("<II", data, 8)
    if version not in (3, 4):
        raise ValueError("expected vendor boot header v3 or v4")
    size = struct.unpack_from("<I", data, 24)[0]
    header_size, dtb_size = struct.unpack_from("<II", data, 2096)
    if page < 2112 or header_size < 2112:
        raise ValueError("invalid vendor boot header size")
    base = align(header_size, page)
    if base + size > len(data):
        raise ValueError("truncated vendor ramdisk")
    if version == 3:
        return [data[base:base + size]]
    if len(data) < 2128 or header_size < 2128:
        raise ValueError("truncated vendor boot v4 header")
    table_size, count, entry_size = struct.unpack_from("<III", data, 2112)
    table = base + align(size, page) + align(dtb_size, page)
    if entry_size < 108 or count * entry_size > table_size or table + table_size > len(data):
        raise ValueError("invalid vendor ramdisk table")
    fragments = []
    for i in range(count):
        length, offset = struct.unpack_from("<II", data, table + i * entry_size)
        if offset + length > size:
            raise ValueError("vendor ramdisk fragment exceeds ramdisk area")
        if length:
            fragments.append(data[base + offset:base + offset + length])
    return fragments


def apply_patch(source, patch):
    check = subprocess.run(["git", "-C", str(source), "apply", "--check", str(patch)], capture_output=True)
    if check.returncode == 0:
        run(["git", "-C", source, "apply", patch])
        return
    reverse = subprocess.run(["git", "-C", str(source), "apply", "--reverse", "--check", str(patch)], capture_output=True)
    if reverse.returncode:
        raise RuntimeError(f"patch does not apply cleanly: {patch.name}; use the pinned upstream revision")


def checksums(directory):
    directory = Path(directory)
    paths = sorted(p for p in directory.iterdir() if p.is_file() and p.name != "SHA256SUMS")
    (directory / "SHA256SUMS").write_text("".join(f"{sha256(p)}  {p.name}\n" for p in paths))
