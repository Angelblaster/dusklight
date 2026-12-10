# Dusklight Switch 한국어 패치

Dusklight(황혼의 공주 재구현) Switch 판의 **런처·메뉴 UI를 한국어로** 표시하는 패치입니다.
설정, 컨트롤러 설정, 업적 화면, 알림, 첫 실행 안내 등 `res/lang/*.json`으로 번역되는 모든 문자열
(457개)을 번역했습니다. 게임 본편의 대사는 디스크 이미지(영어판)의 것이 그대로 나옵니다.

## 어떻게 동작하나요

Switch 판을 소스에서 빌드하려면 Dawn 포크(`HayatoG/dawn-switch`, 비공개)와 자체 NVK 드라이버가
필요해서, 지금은 포크에서 통째로 다시 빌드할 수 없습니다. 대신 Dusklight는 UI 문자열·폰트·스타일을
전부 NRO 안의 romfs(`res/...`)에서 파일로 읽습니다. 그래서 이 패치는 **공식 릴리스 NRO의 실행
코드는 그대로 두고 romfs만 바꿔서** 한국어판을 만듭니다.

| 무엇을 | 어떻게 |
|---|---|
| 번역 | `res/lang/ko.json`을 romfs의 `res/lang/pt.json` 자리에 넣습니다. 실행 파일이 아는 언어 코드가 `en`/`pt`/`es`뿐이라 포르투갈어 자리를 빌립니다. 번역에 없는 키는 자동으로 영어가 나옵니다. |
| 한글 폰트 | 실행 파일은 `FiraSans-Regular.ttf`를 폴백 폰트로 등록합니다. 여기에 한글 글리프를 넣어 두면 모든 글꼴에서 한글이 나옵니다. 굵은 글씨용으로 `FiraSans-Bold.ttf`, `FiraSansCondensed-Bold.ttf`에도 굵은 한글을 넣었습니다. 라틴 글자·줄 간격은 원본과 같습니다. |
| 언어 이름 | 설정 화면의 `Portugues` 표기를 `한국어`로 바꿉니다(같은 자리에 딱 맞게 들어가는 문자열 하나만 교체). 조건이 맞지 않으면 건너뛰고, 그 경우 이름만 `Portugues`로 보일 뿐 동작은 같습니다. |
| 켬/끔 | 토글 값 `On` / `Off`는 번역 표가 아니라 실행 파일에 들어 있어서, 같은 방식으로 `켬` / `끔`으로 바꿉니다. 두 문자열이 토글 버튼 한 곳에서만 쓰이고 길이를 실행 중에 재는 코드일 때만 바꾸며, 아니면 건너뜁니다(영어로 남음). 코드 영역은 건드리지 않고 문자열 데이터만 바뀝니다. |
| 기본 언어 | romfs의 `seed/config.json`에 `backend.uiLanguage = 1`을 넣어, **새로 설치하면 처음부터 한국어**로 나옵니다. 이미 쓰던 설정 파일은 건드리지 않습니다. |
| 버전 표시 | hbmenu에 보이는 버전 뒤에 `-ko`를 붙입니다. |

## 파일 구성

```
res/lang/ko.json                         번역 (원본 en.json 과 같은 키·순서)
platforms/switch/ko/repack_nro.py        공식 NRO -> 한국어판 NRO (파이썬 표준 라이브러리만 사용)
platforms/switch/ko/romfs/res/*.ttf      한글이 들어간 Fira Sans (romfs 에 덮어쓸 파일)
platforms/switch/ko/build_ko_fonts.py    위 폰트를 다시 만들 때 쓰는 스크립트
platforms/switch/ko/licenses/            한글 글리프 출처(Noto Sans KR)의 OFL 라이선스
platforms/switch/release/INSTALLATION-ko-KR.md   설치 안내
.github/workflows/switch-ko.yml          GitHub Actions 워크플로
```

## 만드는 방법

### GitHub Actions (권장)
저장소의 **Actions → "Switch 한국어판 NRO" → Run workflow** 를 누르면 공식 릴리스에서
`dusklight.nro`를 받아 한국어판을 만들고, 결과를 Artifacts 에 올립니다.

- `release_tag`를 비워 두면 공식 저장소의 최신 릴리스를 씁니다.
- `publish_release`를 켜면 이 저장소의 릴리스로도 게시합니다(기본은 꺼짐).
- `res/lang/ko.json`이나 이 폴더의 파일을 고쳐서 푸시해도 자동으로 다시 만들어집니다.

### 직접 실행
```bash
# 공식 릴리스의 dusklight.nro 를 받아 둔 뒤
python3 platforms/switch/ko/repack_nro.py --nro official/dusklight.nro --out out/switch/dusklight.nro
```
도구는 먼저 공식 romfs를 바이트 단위로 똑같이 다시 만들 수 있는지 확인하고, 결과물도 다시 읽어서
검증합니다. 조건이 맞지 않으면 파일을 만들지 않고 멈춥니다.

## 공식 새 버전이 나오면
워크플로를 다시 실행하면 됩니다. 새로 생긴 문자열은 번역할 때까지 영어로 나오며, 워크플로 로그에
"미번역" 키 목록이 찍힙니다. `res/lang/ko.json`에 그 키를 추가하면 됩니다.

## 번역을 고치려면
`res/lang/ko.json`만 고치면 됩니다. 지켜야 할 것:
- `{}`, `{:.0f}` 같은 자리 표시자는 개수와 순서를 그대로 둡니다.
- `<br/>`, `<b>…</b>`, `<span class="tip">…</span>`, `<icon class="warning"/>` 태그는 그대로 둡니다.

## 알아 둘 점
- 한국어가 포르투갈어 자리를 쓰므로 이 빌드에서는 포르투갈어를 고를 수 없습니다
  (`English / 한국어 / Espanol`).
- 에디터, 워프 메뉴, 업적 이름처럼 원본 소스에 영어로 박혀 있는 화면은 영어 그대로입니다
  (공식 포르투갈어·스페인어도 같습니다).
- 실행 코드는 공식 릴리스와 같으므로 성능과 호환성은 공식 빌드와 동일합니다. 실행 파일에서 바뀌는
  것은 표시용 문자열 세 개(`Portugues`, `On`, `Off`)의 15바이트뿐입니다.
- `res/lang/ko.json`의 `prelaunch.version` 끝에 있는 ` `은 "버전"과 버전 번호 사이를 띄우기
  위한 줄 바꿈 없는 공백입니다(일반 공백은 화면에서 사라집니다). 지우지 마세요.

## 폰트 라이선스
- Fira Sans — © The Mozilla Foundation and Telefonica S.A., SIL Open Font License 1.1
- 한글 글리프: Noto Sans KR 2.004 — © 2014-2021 Adobe, SIL Open Font License 1.1
  (`licenses/OFL-NotoSansKR.txt`). 합친 폰트도 같은 OFL 1.1을 따릅니다.
