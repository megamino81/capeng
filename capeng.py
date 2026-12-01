#!/usr/bin/env python3
"""capeng - 화면 영역을 캡처해서 텍스트를 추출(OCR)하고 클립보드로 복사한다.

캡처는 XDG Desktop Portal(Screenshot, interactive)을 사용하므로
GNOME에서는 Print Screen 키와 동일한 스크린샷 UI가 뜬다.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import uuid

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

APP_NAME = "capeng"


# ---------------------------------------------------------------- capture
def capture_via_portal(timeout_s: int = 300) -> str | None:
    """포털로 interactive 스크린샷을 요청하고 결과 이미지 경로를 반환한다.
    사용자가 취소하면 None."""
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    token = "capeng_" + uuid.uuid4().hex
    sender = bus.get_unique_name().lstrip(":").replace(".", "_")
    request_path = f"/org/freedesktop/portal/desktop/request/{sender}/{token}"

    loop = GLib.MainLoop()
    result = {"code": None, "uri": None}

    def on_response(_conn, _sender, _path, _iface, _signal, params):
        code, results = params.unpack()
        result["code"] = code
        result["uri"] = results.get("uri")
        loop.quit()

    # 경쟁 상태를 피하기 위해 호출 전에 Response 시그널을 구독한다.
    sub_id = bus.signal_subscribe(
        "org.freedesktop.portal.Desktop",
        "org.freedesktop.portal.Request",
        "Response",
        request_path,
        None,
        Gio.DBusSignalFlags.NO_MATCH_RULE,
        on_response,
    )

    options = {
        "handle_token": GLib.Variant("s", token),
        "interactive": GLib.Variant("b", True),
        "modal": GLib.Variant("b", True),
    }
    try:
        bus.call_sync(
            "org.freedesktop.portal.Desktop",
            "/org/freedesktop/portal/desktop",
            "org.freedesktop.portal.Screenshot",
            "Screenshot",
            GLib.Variant("(sa{sv})", ("", options)),
            GLib.VariantType("(o)"),
            Gio.DBusCallFlags.NONE,
            -1,
            None,
        )
        GLib.timeout_add_seconds(timeout_s, loop.quit)
        loop.run()
    finally:
        bus.signal_unsubscribe(sub_id)

    if result["code"] != 0 or not result["uri"]:
        return None  # 0=성공, 1=사용자 취소, 2=기타 오류
    return urllib.parse.unquote(urllib.parse.urlparse(result["uri"]).path)


def capture_via_grim_slurp() -> str | None:
    """포털이 없는 wlroots 계열(Sway 등)용 대체 경로."""
    if not (shutil.which("grim") and shutil.which("slurp")):
        return None
    sel = subprocess.run(["slurp"], capture_output=True, text=True)
    if sel.returncode != 0:
        return None
    out = os.path.join(tempfile.gettempdir(), f"capeng-{uuid.uuid4().hex}.png")
    subprocess.run(["grim", "-g", sel.stdout.strip(), out], check=True)
    return out


def capture() -> str | None:
    try:
        return capture_via_portal()
    except GLib.Error as e:
        print(f"[capeng] portal 사용 불가: {e.message}", file=sys.stderr)
        return capture_via_grim_slurp()


# -------------------------------------------------------------------- OCR
def pick_lang(requested: str | None) -> str:
    if requested:
        return requested
    try:
        out = subprocess.run(
            ["tesseract", "--list-langs"], capture_output=True, text=True
        ).stdout.split()
    except FileNotFoundError:
        return "eng"
    langs = [l for l in ("kor", "eng") if l in out]
    return "+".join(langs) or "eng"


def preprocess(path: str, scale: float) -> str:
    """화면 글자는 작아서 확대 + 그레이스케일 하면 인식률이 크게 오른다."""
    try:
        from PIL import Image
    except ImportError:
        return path
    img = Image.open(path).convert("L")
    if scale != 1:
        img = img.resize(
            (int(img.width * scale), int(img.height * scale)), Image.LANCZOS
        )
    out = os.path.join(tempfile.gettempdir(), f"capeng-ocr-{uuid.uuid4().hex}.png")
    img.save(out)
    return out


def ocr(path: str, lang: str, scale: float) -> str:
    src = preprocess(path, scale)
    try:
        # --psm 6: 한 블록의 균일한 텍스트로 간주 (화면 일부 캡처에 적합)
        proc = subprocess.run(
            ["tesseract", src, "stdout", "-l", lang, "--psm", "6"],
            capture_output=True,
            text=True,
        )
    finally:
        if src != path:
            os.unlink(src)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip())
    lines = [l.rstrip() for l in proc.stdout.replace("\f", "").splitlines()]
    return "\n".join(lines).strip()


# -------------------------------------------------------------- clipboard
def copy_to_clipboard(text: str) -> None:
    if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy"):
        cmd = ["wl-copy"]
    elif shutil.which("xclip"):
        # GNOME(mutter)는 X11 <-> Wayland 클립보드를 동기화한다.
        cmd = ["xclip", "-selection", "clipboard"]
    elif shutil.which("xsel"):
        cmd = ["xsel", "--clipboard", "--input"]
    else:
        raise RuntimeError("wl-clipboard 또는 xclip 을 설치하세요.")
    # wl-copy/xclip 은 백그라운드로 남아 클립보드 내용을 계속 제공한다.
    subprocess.run(cmd, input=text, text=True, check=True)


# ---------------------------------------------------------- notification
def notify(summary: str, body: str = "") -> None:
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        bus.call_sync(
            "org.freedesktop.Notifications",
            "/org/freedesktop/Notifications",
            "org.freedesktop.Notifications",
            "Notify",
            GLib.Variant(
                "(susssasa{sv}i)",
                (APP_NAME, 0, "edit-paste", summary, body, [], {}, 3000),
            ),
            None,
            Gio.DBusCallFlags.NONE,
            -1,
            None,
        )
    except GLib.Error:
        print(f"{summary}\n{body}", file=sys.stderr)


# ------------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser(description="화면 캡처 → OCR → 클립보드")
    ap.add_argument("-l", "--lang", help="tesseract 언어 (기본: 설치된 kor+eng)")
    ap.add_argument("-s", "--scale", type=float, default=2.0, help="OCR 전 확대 배율")
    ap.add_argument("-i", "--image", help="캡처 대신 이 이미지 파일을 OCR")
    ap.add_argument("--keep", action="store_true", help="캡처 이미지를 삭제하지 않음")
    ap.add_argument("--print", action="store_true", help="결과를 stdout 으로도 출력")
    args = ap.parse_args()

    if not shutil.which("tesseract"):
        notify("capeng: tesseract 가 없습니다", "sudo apt install tesseract-ocr tesseract-ocr-kor")
        return 1

    path = args.image or capture()
    if not path:
        return 0  # 사용자가 취소

    try:
        text = ocr(path, pick_lang(args.lang), args.scale)
    except Exception as e:  # noqa: BLE001
        notify("capeng: OCR 실패", str(e))
        return 1
    finally:
        if not args.image and not args.keep and os.path.exists(path):
            os.unlink(path)

    if not text:
        notify("capeng", "텍스트를 찾지 못했습니다.")
        return 0

    copy_to_clipboard(text)
    if args.print:
        print(text)
    preview = text if len(text) <= 120 else text[:120] + "…"
    notify(f"클립보드에 복사됨 ({len(text)}자)", preview)
    return 0


if __name__ == "__main__":
    sys.exit(main())
