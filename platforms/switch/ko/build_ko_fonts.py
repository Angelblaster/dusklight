#!/usr/bin/env python3
"""한글 글리프를 Fira Sans 계열 폰트에 넣어 한국어 UI용 폰트를 만든다.

Dusklight 런처/메뉴(RmlUi)는 res/FiraSans-Regular.ttf 를 "폴백 폰트"로 등록한다
(src/dusk/ui/ui.cpp: load_font("FiraSans-Regular.ttf", true)). 따라서 이 파일에 한글
글리프가 들어 있으면, 실행 파일을 다시 빌드하지 않아도 모든 글꼴에서 한글이 표시된다.
굵은 글씨(설정 항목 이름·탭·제목)는 FiraSans-Bold / FiraSansCondensed-Bold 를 쓰므로
이 두 파일에도 굵은 한글을 넣는다.

  - 라틴 글리프·메트릭·힌팅·패밀리 이름은 원본 Fira Sans 그대로 유지한다
    (rcss 의 font-family 매칭과 줄 간격이 바뀌지 않도록).
  - 한글 글리프는 Noto Sans KR(가변 폰트)에서 wght 400 / 700 으로 뽑아 넣는다.

결과물은 이미 platforms/switch/ko/romfs/res/ 에 커밋되어 있으므로, 이 스크립트는
폰트를 다시 만들 때(재현·갱신)만 실행하면 된다.

사용법:
    pip install fonttools
    python3 platforms/switch/ko/build_ko_fonts.py --donor "NotoSansKR[wght].ttf"

donor 폰트 출처 (SIL OFL 1.1):
    https://github.com/google/fonts/tree/main/ofl/notosanskr  (Version 2.004-H2)
"""
import argparse
import io
import os
import sys

from fontTools import subset
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", ".."))

# (원본 파일, 한글 굵기)
TARGETS = [
    ("FiraSans-Regular.ttf", 400),
    ("FiraSans-Bold.ttf", 700),
    ("FiraSansCondensed-Bold.ttf", 700),
]

DONOR_NOTE = "Hangul glyphs: Noto Sans KR 2.004 (c) 2014-2021 Adobe (http://www.adobe.com/), with Reserved Font Name 'Source'."


def wanted_codepoints():
    cps = set()
    cps.update(range(0xAC00, 0xD7A4))  # 한글 음절 11,172자
    cps.update(range(0x3131, 0x318F))  # 호환 자모 (ㄱ, ㅏ ...)
    cps.update(range(0x3000, 0x3020))  # CJK 문장 부호 (　、。〈〉《》「」『』【】〔〕 ...)
    cps.update(range(0xFF01, 0xFF5F))  # 전각 영숫자·기호
    cps.update([0xFFE6, 0x20A9])  # 원화 기호
    cps.update([0x203B, 0x2192, 0x2190, 0x2191, 0x2193])  # ※ → ← ↑ ↓
    cps.update([0x25CB, 0x25CF, 0x25A0, 0x25A1, 0x25B2, 0x25B3, 0x25BC, 0x25BD, 0x25C6, 0x25C7])
    cps.update([0x2605, 0x2606, 0x25B6, 0x25C0, 0x00B7, 0x2026, 0x201C, 0x201D, 0x2018, 0x2019])
    return cps


def load_donor_subset(path, cps):
    """가변 donor 폰트를 필요한 글자만 남긴 가변 폰트로 줄인다(인스턴스 생성 속도용)."""
    font = TTFont(path)
    opts = subset.Options()
    opts.layout_features = []
    opts.notdef_outline = True
    opts.glyph_names = True
    opts.hinting = False
    opts.drop_tables += ["GSUB", "GPOS", "GDEF", "BASE", "vhea", "vmtx", "VORG"]
    sub = subset.Subsetter(opts)
    sub.populate(unicodes=sorted(cps))
    sub.subset(font)
    buf = io.BytesIO()
    font.save(buf)
    return buf.getvalue()


def inject(base_path, donor, cps, out_path):
    base = TTFont(base_path, recalcTimestamp=False)  # 다시 만들어도 같은 파일이 나오도록
    if base["head"].unitsPerEm != donor["head"].unitsPerEm:
        raise SystemExit("unitsPerEm mismatch: %s" % base_path)
    base_cmap = base.getBestCmap()
    donor_cmap = donor.getBestCmap()
    donor_glyphs = donor.getGlyphSet()
    donor_hmtx = donor["hmtx"]

    order = list(base.getGlyphOrder())
    existing = set(order)
    glyf = base["glyf"]
    hmtx = base["hmtx"]
    unicode_tables = [t for t in base["cmap"].tables if t.isUnicode()]

    added = 0
    for cp in sorted(cps):
        if cp in base_cmap or cp not in donor_cmap:
            continue
        src = donor_cmap[cp]
        name = "uni%04X" % cp
        while name in existing:
            name += ".ko"
        rec = DecomposingRecordingPen(donor_glyphs)
        donor_glyphs[src].draw(rec)
        pen = TTGlyphPen(None)
        rec.replay(pen)
        glyph = pen.glyph()
        glyph.recalcBounds(glyf)
        order.append(name)
        existing.add(name)
        glyf[name] = glyph
        advance = donor_hmtx[src][0]
        hmtx[name] = (advance, glyph.xMin if glyph.numberOfContours else 0)
        for table in unicode_tables:
            if cp > 0xFFFF and table.format == 4:
                continue
            table.cmap[cp] = name
        added += 1

    base.setGlyphOrder(order)
    glyf.glyphOrder = order
    # 글리프 이름 표는 실행에 필요 없다 — 용량을 줄이기 위해 post 3.0 으로 저장
    base["post"].formatType = 3.0
    base["post"].extraNames = []
    base["post"].mapping = {}

    os2 = base["OS/2"]
    os2.recalcUnicodeRanges(base)
    os2.ulCodePageRange1 |= 1 << 19  # 949 Korean Wansung

    name_table = base["name"]
    for rec_ in list(name_table.names):
        text = rec_.toUnicode()
        if rec_.nameID == 0 and DONOR_NOTE not in text:
            rec_.string = text.rstrip() + " " + DONOR_NOTE
        elif rec_.nameID == 5 and "ko" not in text:
            rec_.string = text + "; ko-patch (Hangul added)"
        elif rec_.nameID == 3 and "ko-patch" not in text:
            rec_.string = text + ";ko-patch"

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    base.save(out_path)
    return added


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--donor", required=True, help="NotoSansKR[wght].ttf (가변 폰트) 경로")
    ap.add_argument("--res", default=os.path.join(REPO, "res"), help="원본 폰트가 있는 res 폴더")
    ap.add_argument("--out", default=os.path.join(HERE, "romfs", "res"), help="출력 폴더")
    args = ap.parse_args()

    cps = wanted_codepoints()
    print("donor subset 준비 중...", flush=True)
    donor_var = load_donor_subset(args.donor, cps)
    instances = {}
    for filename, weight in TARGETS:
        if weight not in instances:
            print("wght=%d 인스턴스 생성 중..." % weight, flush=True)
            instances[weight] = instancer.instantiateVariableFont(TTFont(io.BytesIO(donor_var)), {"wght": weight})
        out_path = os.path.join(args.out, filename)
        added = inject(os.path.join(args.res, filename), instances[weight], cps, out_path)
        print("%s: 글리프 %d개 추가 -> %s (%.2f MB)" % (filename, added, out_path, os.path.getsize(out_path) / 1048576))
    return 0


if __name__ == "__main__":
    sys.exit(main())
