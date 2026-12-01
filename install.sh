#!/usr/bin/env bash
# capeng 설치: 의존성 설치 + GNOME 사용자 지정 단축키 등록
# 사용법: ./install.sh [단축키]   (기본: <Super><Shift>t)
set -euo pipefail

BINDING="${1:-<Super><Shift>t}"
DIR="$(cd "$(dirname "$0")" && pwd)"
CMD="python3 $DIR/capeng.py"

echo "==> 패키지 설치 (tesseract, 한국어 데이터, wl-clipboard)"
sudo apt install -y tesseract-ocr tesseract-ocr-kor tesseract-ocr-eng wl-clipboard

chmod +x "$DIR/capeng.py"

echo "==> GNOME 단축키 등록: $BINDING -> $CMD"
SCHEMA=org.gnome.settings-daemon.plugins.media-keys
KEY_PATH=/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/capeng/
KB_SCHEMA="$SCHEMA.custom-keybinding:$KEY_PATH"

current=$(gsettings get $SCHEMA custom-keybindings)
if [[ "$current" != *"$KEY_PATH"* ]]; then
  if [[ "$current" == "@as []" || "$current" == "[]" ]]; then
    new="['$KEY_PATH']"
  else
    new="${current%]}, '$KEY_PATH']"
  fi
  gsettings set $SCHEMA custom-keybindings "$new"
fi
gsettings set "$KB_SCHEMA" name "capeng (OCR capture)"
gsettings set "$KB_SCHEMA" command "$CMD"
gsettings set "$KB_SCHEMA" binding "$BINDING"

echo "완료. $BINDING 을 눌러 사용하세요."
