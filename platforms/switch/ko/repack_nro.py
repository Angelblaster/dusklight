#!/usr/bin/env python3
"""공식 Dusklight Switch NRO 에 한국어 리소스를 입혀 한국어판 NRO 를 만든다.

왜 "다시 빌드"가 아니라 "다시 묶기(repack)"인가
------------------------------------------------
Switch 판은 Dawn 포크(HayatoG/dawn-switch, 비공개)와 자체 NVK 드라이버가 있어야 소스에서
빌드할 수 있다. 대신 Dusklight 의 UI 문자열·폰트·스타일은 전부 NRO 안 romfs(res/...)에
파일로 들어 있으므로, 공식 릴리스 NRO 의 실행 코드는 그대로 두고 romfs 만 바꿔 끼우면
한국어판이 된다.

하는 일
-------
1. 공식 NRO 를 읽어 실행부 / 아이콘 / NACP / romfs 를 분리한다.
2. romfs 에 한국어 리소스를 덮어쓴다.
   - res/lang/<slot>.json  <- res/lang/ko.json   (기본 slot = pt : "Portugues" 자리)
   - res/FiraSans-*.ttf    <- 한글이 들어간 폰트 (platforms/switch/ko/romfs/res/)
   - seed/config.json      <- backend.uiLanguage 기본값을 한국어 자리로 (새로 설치할 때만 적용)
3. 설정 화면의 언어 이름("Portugues")을 "한국어"로 바꾼다. 문자열 길이가 정확히 들어맞는
   경우에만 바꾸고, 조건이 맞지 않으면 건너뛴다(이름만 그대로일 뿐 동작은 같다).
4. hbmenu 에 보이는 버전 뒤에 "-ko" 를 붙인다.
5. romfs 를 다시 만들어 NRO 로 조립하고, 결과를 다시 읽어 검증한다.

파이썬 표준 라이브러리만 사용한다.

사용법:
    python3 platforms/switch/ko/repack_nro.py --nro official/dusklight.nro --out out/dusklight.nro
"""
import argparse
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", ".."))

EMPTY = 0xFFFFFFFF
FILE_PARTITION_OFS = 0x200
ASET_HEADER_SIZE = 0x38

# i18n.cpp 의 code_for(): 0=en, 1=pt, 2=es
SLOTS = {"pt": (1, "Portugues"), "es": (2, "Espanol")}


def die(msg):
    print("오류: " + msg, file=sys.stderr)
    sys.exit(1)


def align(n, a):
    return (n + a - 1) & ~(a - 1)


# --------------------------------------------------------------------------- NRO

class Nro:
    def __init__(self, data):
        if len(data) < 0x80 or data[0x10:0x14] != b"NRO0":
            die("NRO 파일이 아닙니다 (NRO0 매직 없음)")
        self.size = struct.unpack_from("<I", data, 0x18)[0]
        if self.size > len(data):
            die("NRO 헤더의 크기가 파일보다 큽니다")
        self.body = bytearray(data[:self.size])
        self.ro_off, self.ro_size = struct.unpack_from("<2I", data, 0x28)
        self.icon = self.nacp = self.romfs = b""
        if data[self.size:self.size + 4] != b"ASET":
            die("에셋 섹션(ASET)이 없는 NRO 입니다 — romfs 가 없어 한국어 리소스를 넣을 수 없습니다")
        version, = struct.unpack_from("<I", data, self.size + 4)
        if version != 0:
            die("알 수 없는 ASET 버전: %d" % version)
        io, isz, no, nsz, ro, rsz = struct.unpack_from("<6Q", data, self.size + 8)

        def part(off, size):
            if size == 0:
                return b""
            if self.size + off + size > len(data):
                die("ASET 항목이 파일 범위를 벗어납니다")
            return bytes(data[self.size + off: self.size + off + size])

        self.icon, self.nacp, self.romfs = part(io, isz), part(no, nsz), part(ro, rsz)
        if not self.romfs:
            die("이 NRO 에는 romfs 가 없습니다")

    def build(self):
        out = bytearray(self.body)
        off = ASET_HEADER_SIZE
        fields = []
        for blob in (self.icon, self.nacp, self.romfs):
            fields += [off if blob else 0, len(blob)]
            off += len(blob)
        out += b"ASET" + struct.pack("<I", 0) + struct.pack("<6Q", *fields)
        out += self.icon + self.nacp + self.romfs
        return bytes(out)


# ------------------------------------------------------------------------- RomFS

def romfs_extract(rom):
    """romfs 이미지 -> {'res/lang/en.json': bytes, ...}"""
    hdr = struct.unpack_from("<10Q", rom, 0)
    if hdr[0] != 0x50:
        die("romfs 헤더 크기가 예상(0x50)과 다릅니다")
    _, _dh_off, _dh_size, dt_off, dt_size, _fh_off, _fh_size, ft_off, ft_size, fd_off = hdr
    dirs = {}
    off = 0
    while off < dt_size:
        parent, _sib, _child, _file, _hn, nlen = struct.unpack_from("<6I", rom, dt_off + off)
        name = rom[dt_off + off + 0x18: dt_off + off + 0x18 + nlen].decode("utf-8")
        dirs[off] = (parent, name)
        off += 0x18 + align(nlen, 4)

    def dir_path(o):
        parts = []
        while o != 0:
            parent, name = dirs[o]
            parts.append(name)
            o = parent
        return "/".join(reversed(parts))

    files = {}
    off = 0
    while off < ft_size:
        parent, _sib, doff, dsize, _hn, nlen = struct.unpack_from("<IIQQII", rom, ft_off + off)
        name = rom[ft_off + off + 0x20: ft_off + off + 0x20 + nlen].decode("utf-8")
        prefix = dir_path(parent)
        files[(prefix + "/" if prefix else "") + name] = bytes(rom[fd_off + doff: fd_off + doff + dsize])
        off += 0x20 + align(nlen, 4)
    return files


def _path_hash(parent, name):
    h = (parent ^ 123456789) & 0xFFFFFFFF
    for c in name:
        h = ((h >> 5) | (h << 27)) & 0xFFFFFFFF
        h ^= c
    return h


def _hash_table_count(n):
    if n < 3:
        return 3
    if n < 19:
        return n | 1
    while any(n % p == 0 for p in (2, 3, 5, 7, 11, 13, 17)):
        n += 1
    return n


def romfs_build(files):
    """{'경로': bytes} -> romfs 이미지. switch-tools(build_romfs / elf2nro)와 같은 배치를 만든다."""
    # 디렉터리·파일 모두 전체 경로("/res/lang/en.json")의 바이트 순으로 정렬한다.
    file_paths = sorted(files, key=lambda p: ("/" + p).encode("utf-8"))
    dir_set = {""}
    for p in file_paths:
        parts = p.split("/")[:-1]
        for i in range(1, len(parts) + 1):
            dir_set.add("/".join(parts[:i]))
    dir_paths = sorted(dir_set, key=lambda p: (("/" + p) if p else "").encode("utf-8"))

    def base(p):
        return p.rsplit("/", 1)[-1].encode("utf-8")

    def parent_of(p):
        return p.rsplit("/", 1)[0] if "/" in p else ""

    dir_off, off = {}, 0
    for d in dir_paths:
        dir_off[d] = off
        off += 0x18 + align(len(base(d)) if d else 0, 4)
    dir_table_size = off

    file_off, data_off, off, pos = {}, {}, 0, 0
    for f in file_paths:
        pos = align(pos, 0x10)
        data_off[f] = pos
        pos += len(files[f])
        file_off[f] = off
        off += 0x20 + align(len(base(f)), 4)
    file_table_size, data_size = off, pos

    child_dirs = {d: [] for d in dir_paths}
    child_files = {d: [] for d in dir_paths}
    for d in dir_paths:
        if d:
            child_dirs[parent_of(d)].append(d)
    for f in file_paths:
        child_files[parent_of(f)].append(f)

    def sibling(seq, item, offsets):
        i = seq.index(item)
        return offsets[seq[i + 1]] if i + 1 < len(seq) else EMPTY

    dh_count, fh_count = _hash_table_count(len(dir_paths)), _hash_table_count(len(file_paths))
    dir_hash, file_hash = [EMPTY] * dh_count, [EMPTY] * fh_count

    dir_table = bytearray()
    for d in dir_paths:
        name = base(d) if d else b""
        parent = dir_off[parent_of(d)] if d else 0
        bucket = _path_hash(parent, name) % dh_count
        dir_table += struct.pack(
            "<6I", parent,
            sibling(child_dirs[parent_of(d)], d, dir_off) if d else EMPTY,
            dir_off[child_dirs[d][0]] if child_dirs[d] else EMPTY,
            file_off[child_files[d][0]] if child_files[d] else EMPTY,
            dir_hash[bucket], len(name))
        dir_table += name + b"\0" * (align(len(name), 4) - len(name))
        dir_hash[bucket] = dir_off[d]

    file_table = bytearray()
    for f in file_paths:
        name = base(f)
        parent = dir_off[parent_of(f)]
        bucket = _path_hash(parent, name) % fh_count
        file_table += struct.pack(
            "<IIQQII", parent, sibling(child_files[parent_of(f)], f, file_off),
            data_off[f], len(files[f]), file_hash[bucket], len(name))
        file_table += name + b"\0" * (align(len(name), 4) - len(name))
        file_hash[bucket] = file_off[f]
    assert len(dir_table) == dir_table_size and len(file_table) == file_table_size

    dh_off = align(FILE_PARTITION_OFS + data_size, 4)
    dt_off = dh_off + 4 * dh_count
    fh_off = dt_off + dir_table_size
    ft_off = fh_off + 4 * fh_count
    rom = bytearray(ft_off + file_table_size)
    struct.pack_into("<10Q", rom, 0, 0x50, dh_off, 4 * dh_count, dt_off, dir_table_size,
                     fh_off, 4 * fh_count, ft_off, file_table_size, FILE_PARTITION_OFS)
    for f in file_paths:
        start = FILE_PARTITION_OFS + data_off[f]
        rom[start:start + len(files[f])] = files[f]
    struct.pack_into("<%dI" % dh_count, rom, dh_off, *dir_hash)
    rom[dt_off:dt_off + dir_table_size] = dir_table
    struct.pack_into("<%dI" % fh_count, rom, fh_off, *file_hash)
    rom[ft_off:ft_off + file_table_size] = file_table
    return bytes(rom)


# ------------------------------------------------------------------- 한국어 패치

def patch_label(nro, old, new):
    """.rodata 의 언어 이름 문자열 `old` 를 `new` 로 바꾼다. 안전 조건이 안 맞으면 False."""
    old_b, new_b = old.encode("ascii"), new.encode("utf-8")
    needle = b"\0" + old_b + b"\0"
    ro = bytes(nro.body[nro.ro_off: nro.ro_off + nro.ro_size])
    first = ro.find(needle)
    if first < 0 or ro.find(needle, first + 1) >= 0:
        return False, "문자열 '%s' 을(를) 실행 파일에서 유일하게 찾지 못했습니다" % old
    start = nro.ro_off + first + 1
    if start % 8 != 0:
        return False, "문자열 '%s' 의 위치가 8바이트 정렬이 아닙니다" % old
    room = align(len(old_b) + 1, 8)
    field = bytes(nro.body[start:start + room])
    if field != old_b + b"\0" * (room - len(old_b)):
        return False, "문자열 '%s' 뒤 여백이 예상과 다릅니다" % old
    if len(new_b) + 1 > room:
        return False, "'%s' 은(는) %d바이트라 자리에(%d바이트) 들어가지 않습니다" % (new, len(new_b), room - 1)
    # 이 문자열 안쪽(시작점이 아닌 곳)을 가리키는 포인터가 있으면 건드리지 않는다.
    for inner in range(start + 8, start + room, 8):
        if nro.body.find(struct.pack("<Q", inner)) >= 0:
            return False, "문자열 '%s' 의 중간을 참조하는 포인터가 있습니다" % old
    refs = 0
    ptr = struct.pack("<Q", start)
    pos = nro.body.find(ptr)
    while pos >= 0:
        refs += pos % 8 == 0
        pos = nro.body.find(ptr, pos + 1)
    if refs != 1:
        return False, "문자열 '%s' 을(를) 가리키는 포인터가 %d개입니다(1개여야 함)" % (old, refs)
    nro.body[start:start + room] = new_b + b"\0" * (room - len(new_b))
    return True, "0x%X: '%s' -> '%s'" % (start, old, new)


def patch_nacp_version(nro, suffix):
    if len(nro.nacp) != 0x4000 or not suffix:
        return None
    field = nro.nacp[0x3060:0x3070]
    cur = field.split(b"\0")[0].decode("ascii", "replace")
    if cur.endswith(suffix):
        return cur
    new = (cur + suffix).encode("ascii")
    if len(new) > 15:
        return cur
    nacp = bytearray(nro.nacp)
    nacp[0x3060:0x3070] = new + b"\0" * (16 - len(new))
    nro.nacp = bytes(nacp)
    return new.decode("ascii")


def load_overlay(root):
    out = {}
    for base_dir, _dirs, names in os.walk(root):
        for name in names:
            full = os.path.join(base_dir, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            with open(full, "rb") as fh:
                out[rel] = fh.read()
    return out


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def main():
    ap = argparse.ArgumentParser(description="공식 Dusklight Switch NRO 를 한국어판으로 다시 묶는다.")
    ap.add_argument("--nro", required=True, help="공식 릴리스 dusklight.nro")
    ap.add_argument("--out", required=True, help="만들 한국어판 NRO 경로")
    ap.add_argument("--ko-json", default=os.path.join(REPO, "res", "lang", "ko.json"))
    ap.add_argument("--overlay", default=os.path.join(HERE, "romfs"), help="romfs 에 덮어쓸 파일 폴더")
    ap.add_argument("--slot", choices=sorted(SLOTS), default="pt", help="한국어를 넣을 언어 자리 (기본: pt)")
    ap.add_argument("--label", default="한국어", help="설정 화면에 보일 언어 이름")
    ap.add_argument("--no-label-patch", action="store_true", help="언어 이름을 바꾸지 않는다")
    ap.add_argument("--no-seed-default", action="store_true", help="새 설치 기본 언어를 바꾸지 않는다")
    ap.add_argument("--version-suffix", default="-ko", help="NACP 버전 뒤에 붙일 표시 (빈 문자열이면 생략)")
    ap.add_argument("--skip-roundtrip-check", action="store_true",
                    help="원본 romfs 를 그대로 재현할 수 있는지 확인하는 단계를 건너뛴다")
    args = ap.parse_args()

    with open(args.nro, "rb") as fh:
        src = fh.read()
    nro = Nro(src)
    print("입력 NRO   : %s (%d bytes, sha256 %s)" % (args.nro, len(src), sha256(src)[:16]))
    files = romfs_extract(nro.romfs)
    print("romfs      : 파일 %d개, %d bytes" % (len(files), len(nro.romfs)))

    # 1) 우리 romfs 빌더가 공식 romfs 를 바이트 단위로 똑같이 재현하는지 먼저 확인한다.
    if not args.skip_roundtrip_check:
        if romfs_build(files) != nro.romfs:
            die("원본 romfs 를 똑같이 재현하지 못했습니다. romfs 형식이 바뀌었을 수 있습니다 "
                "(--skip-roundtrip-check 로 건너뛸 수 있지만 권장하지 않습니다)")
        print("자가 검증  : 원본 romfs 바이트 단위 재현 OK")

    slot_index, slot_label = SLOTS[args.slot]
    lang_path = "res/lang/%s.json" % args.slot
    for required in ("res/lang/en.json", lang_path, "res/FiraSans-Regular.ttf"):
        if required not in files:
            die("공식 romfs 에 %s 이(가) 없습니다 — 이 버전은 구조가 달라 지원하지 않습니다" % required)

    # 2) 번역 표
    with open(args.ko_json, "rb") as fh:
        ko_raw = fh.read()
    try:
        ko = json.loads(ko_raw.decode("utf-8"))
        en = json.loads(files["res/lang/en.json"].decode("utf-8"))
    except ValueError as exc:
        die("JSON 을 읽지 못했습니다: %s" % exc)
    missing = [k for k in en if k not in ko]
    stale = [k for k in ko if k not in en]
    print("번역       : %d개 키 (공식 영어 %d개 / 미번역 %d개 / 이 버전에 없는 키 %d개)"
          % (len(ko), len(en), len(missing), len(stale)))
    for k in missing[:20]:
        print("   미번역(영어로 표시됨): %s" % k)
    files[lang_path] = ko_raw

    # 3) 폰트 등 덮어쓸 파일
    if os.path.isdir(args.overlay):
        for rel, blob in sorted(load_overlay(args.overlay).items()):
            state = "교체" if rel in files else "추가"
            files[rel] = blob
            print("덮어쓰기   : %s (%s, %d bytes)" % (rel, state, len(blob)))

    # 4) 새로 설치할 때의 기본 UI 언어
    if not args.no_seed_default and "seed/config.json" in files:
        try:
            cfg = json.loads(files["seed/config.json"].decode("utf-8"))
            cfg["backend.uiLanguage"] = slot_index
            files["seed/config.json"] = json.dumps(cfg, indent=4, ensure_ascii=False, sort_keys=True).encode("utf-8")
            print("기본 언어  : seed/config.json backend.uiLanguage = %d" % slot_index)
        except ValueError:
            print("경고: seed/config.json 을 해석하지 못해 기본 언어는 그대로 둡니다")

    # 5) 언어 이름
    if not args.no_label_patch:
        ok, msg = patch_label(nro, slot_label, args.label)
        print(("언어 이름  : " if ok else "경고: 언어 이름을 바꾸지 않았습니다 — ") + msg)
        if not ok:
            print("      (설정 화면에 '%s' 로 보이지만 선택하면 한국어가 나옵니다)" % slot_label)

    version = patch_nacp_version(nro, args.version_suffix)
    if version:
        print("NACP 버전  : %s" % version)

    nro.romfs = romfs_build(files)
    out = nro.build()

    # 6) 결과 검증: 다시 읽어서 내용이 같은지 본다.
    check = Nro(out)
    if romfs_extract(check.romfs) != files or check.icon != nro.icon or check.nacp != nro.nacp:
        die("만든 NRO 를 다시 읽었을 때 내용이 일치하지 않습니다")
    if bytes(check.body[:0x80]) != src[:0x80]:
        die("NRO 헤더가 바뀌었습니다")
    json.loads(romfs_extract(check.romfs)[lang_path].decode("utf-8"))

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "wb") as fh:
        fh.write(out)
    print("출력 NRO   : %s (%d bytes, sha256 %s)" % (args.out, len(out), sha256(out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
