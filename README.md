# capeng

화면 영역을 캡처해서 텍스트를 추출(OCR)하고 클립보드로 복사하는 간단한 앱.

GNOME에서는 XDG Desktop Portal을 통해 **Print Screen 키와 같은 스크린샷 UI**가 뜬다.
영역을 선택하고 캡처하면 인식된 텍스트가 클립보드에 들어가고 알림이 표시된다.

## 설치

```bash
./install.sh                 # 기본 단축키: Super+Shift+T
./install.sh '<Ctrl>Print'   # 다른 단축키를 쓰려면
```

## 사용

```bash
./capeng.py                  # 캡처 → OCR → 클립보드
./capeng.py --print          # 결과를 터미널에도 출력
./capeng.py -l eng           # 언어 지정 (기본: 설치된 kor+eng)
./capeng.py -i shot.png      # 기존 이미지 파일을 OCR
./capeng.py --keep           # 캡처 이미지를 지우지 않음
```

## 구성

| 단계 | 방법 |
|------|------|
| 캡처 | `org.freedesktop.portal.Screenshot` (interactive). 포털이 없으면 `grim` + `slurp` 사용 |
| 전처리 | Pillow로 그레이스케일 변환 + 2배 확대 (`-s`로 배율 조정) |
| OCR | `tesseract --psm 6` |
| 클립보드 | `wl-copy`, 없으면 `xclip` / `xsel` |
| 알림 | `org.freedesktop.Notifications` (D-Bus) |
