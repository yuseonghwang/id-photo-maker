#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""증명사진 규격 맞춤기 — 로컬 E2E 검증 (Playwright · Chromium headless)

실행 (프로젝트 루트 기준):
    python3 projects/id-photo-maker/tests/e2e_test.py

· 정적 검사: 금지 이름·브랜드 0건, 외부 리소스/전송 코드 0건, 필수 파일·요소·메타 확인
· 데스크톱(1440×900): 샘플 불러오기 · 프리셋 4종+직접 입력 · 줌/슬라이더/드래그 ·
  가이드선(저장 파일 미포함) · 밝기/대비 · 배경 흰색 정리 · 용량 제한 자동 품질 ·
  JPG/PNG 다운로드 파일의 실제 매직바이트·픽셀 크기·바이트 크기 검증 · 오류 처리
· 모바일(390×844): 가로 넘침 없음 · 터치 영역 · 탭 동작 · 다운로드
· 콘솔 에러 0 · 페이지 에러 0 · 외부 네트워크 요청 0
"""
import os
import sys
import io
import json
import time
import shutil
import hashlib
import tempfile
import threading
import http.server
import socketserver
import functools

# 이 환경의 headless Chromium은 별도 sysroot의 공유 라이브러리가 필요할 수 있다.
_SYSROOT = "/workspace/.cache/pwtmp/sysroot/usr/lib/x86_64-linux-gnu"
if os.path.isdir(_SYSROOT) and _SYSROOT not in os.environ.get("LD_LIBRARY_PATH", ""):
    os.environ["LD_LIBRARY_PATH"] = _SYSROOT + (":" + os.environ["LD_LIBRARY_PATH"] if os.environ.get("LD_LIBRARY_PATH") else "")

from playwright.sync_api import sync_playwright
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
OUT = os.path.join(HERE, "e2e_result.json")
PREVIEW_MAIN = os.path.join(ROOT, "preview_main.png")
PROMO_DIR = os.path.join(ROOT, "promo")

# 검사용 금지 토큰(개인 이름·브랜드명). 공개 저장소에 글자 그대로 남지 않도록 hex로 적어 둔다.
FORBIDDEN = [bytes.fromhex(h).decode("utf-8") for h in (
    "ed9988ec9ca0ec84b1",   # 개인 이름(성 포함)
    "ec9ca0ec84b1",         # 개인 이름
    "ec9ca0ec84b1eb9ea8",   # 개인 브랜드명
    "797573656f6e676c6162", # 영문 브랜드명
    "797573656f6e67",       # 영문 개인 이름
)]

PRIVACY_TEXT = "모든 사진은 내 브라우저 안에서만 처리되며 외부 서버로 전송되지 않습니다"

# 공개 배포 주소(GitHub Pages)·공개 저장소 주소. canonical·og:url·og:image·README 링크에 들어가는 계정명은 이 주소 안에서만 허용한다.
CANONICAL_URL = "https://yuseonghwang.github.io/id-photo-maker/"
REPO_URL = "https://github.com/yuseonghwang/id-photo-maker"
ALLOWED_URLS = (CANONICAL_URL, REPO_URL)

PRESETS = {
    "half":     {"w": 354, "h": 472, "cm": "3 × 4 cm (300dpi 기준)"},
    "passport": {"w": 413, "h": 531, "cm": "3.5 × 4.5 cm (300dpi 기준)"},
    "driver":   {"w": 413, "h": 531, "cm": "3.5 × 4.5 cm (300dpi 기준)"},
    "visa":     {"w": 600, "h": 600, "cm": "5 × 5 cm (300dpi 기준)"},
}

RESULTS = []


def check(name, cond, detail=""):
    ok = bool(cond)
    RESULTS.append({"name": name, "ok": ok, "detail": "" if ok else str(detail)[:600]})
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  :: %s" % str(detail)[:600]))
    return ok


def section(title):
    print("\n== " + title + " ==")


# ------------------------------------------------------------------
# 정적 검사
# ------------------------------------------------------------------
def scan_static():
    section("정적 검사 (이름 금지 · 외부 리소스 · 메타)")
    hits = []
    ext = []
    exts = {".html", ".css", ".js", ".md", ".txt", ".xml", ".json", ".py"}
    skip_dirs = {".git", "node_modules", "__pycache__"}
    for dp, dn, fn in os.walk(ROOT):
        dn[:] = [d for d in dn if d not in skip_dirs]
        for f in fn:
            if os.path.splitext(f)[1].lower() not in exts:
                continue
            p = os.path.join(dp, f)
            try:
                text = open(p, encoding="utf-8").read()
            except Exception:
                continue
            # 공개 배포 주소·저장소 주소에 들어가는 GitHub 계정명은 허용하고, 나머지 본문만 검사
            low = text
            for u in ALLOWED_URLS:
                low = low.replace(u, "")
            low = low.lower()
            for tok in FORBIDDEN:
                if tok.lower() in low:
                    hits.append((os.path.relpath(p, ROOT), "token"))
            # 검사 스크립트 자신의 패턴 목록과 이전 실행 결과 파일은 제외하고, 배포 대상 파일만 외부 로딩·전송 패턴을 검사한다
            if os.path.abspath(p) == os.path.abspath(__file__) or f == "e2e_result.json":
                continue
            for line_no, line in enumerate(text.splitlines(), 1):
                l = line.replace(CANONICAL_URL, "").strip()
                if l.startswith("//") or l.startswith("*") or l.startswith("/*") or "schema.org" in l:
                    continue
                if any(k in l for k in ("<script src=\"http", "<script src='http", "href=\"http", "href='http",
                                        "<img", "url(http", "fetch(", "XMLHttpRequest", "@import",
                                        "sendBeacon", "new WebSocket", "importScripts", "eval(")):
                    ext.append((os.path.relpath(p, ROOT), line_no, l[:110]))
    check("금지 이름·브랜드 토큰 0건", len(hits) == 0, hits[:10])
    check("외부 리소스 로딩·외부 전송 코드 0건 (script/link/img/fetch/XHR/import/websocket)", len(ext) == 0, ext[:10])

    html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    check("index.html 존재 · lang=ko", 'lang="ko"' in html)
    for need in ["<title>", 'name="description"', 'property="og:image"', 'application/ld+json',
                 'id="privacyBadge"', 'id="fileInput"', 'id="sampleBtn"', 'id="guideToggle"',
                 'id="previewCanvas"', 'id="guideCanvas"', 'id="zoom"', 'id="panX"', 'id="panY"',
                 'id="brightness"', 'id="contrast"', 'id="downloadJpg"', 'id="downloadPng"',
                 'id="outRes"', 'id="outSize"', 'id="limitBadge"',
                 'data-preset="half"', 'data-preset="passport"', 'data-preset="driver"',
                 'data-preset="visa"', 'data-preset="custom"',
                 'data-limit="0"', 'data-limit="500"', 'data-limit="300"', 'data-limit="200"', 'data-limit="100"',
                 'data-bg="keep"', 'data-bg="white"']:
        check("index.html 필수 요소: " + need, need in html)
    check("상단 개인정보 안내 문구 포함(저장 파일 어디에도 외부 전송 없음)", PRIVACY_TEXT in html)
    for f in ["css/style.css", "js/presets.js", "js/sample.js", "js/app.js", "README.md", "og-image.png",
              "tests/e2e_test.py"]:
        check("파일 존재: " + f, os.path.exists(os.path.join(ROOT, f)))
    check("index.html에서 CSS·JS는 모두 상대 경로", 'href="css/style.css"' in html and 'src="js/app.js"' in html and 'src="js/sample.js"' in html)
    check("index.html: canonical 링크 = GitHub Pages 주소", ('<link rel="canonical" href="%s">' % CANONICAL_URL) in html)
    check("index.html: og:url = GitHub Pages 주소", ('<meta property="og:url" content="%s">' % CANONICAL_URL) in html)
    check("index.html: og:image·twitter:image 절대 주소",
          ('<meta property="og:image" content="%sog-image.png">' % CANONICAL_URL) in html
          and ('<meta name="twitter:image" content="%sog-image.png">' % CANONICAL_URL) in html)
    check("index.html: 상대 경로 og:image 잔재 없음", 'content="og-image.png"' not in html)


# ------------------------------------------------------------------
# 서버 · 헬퍼
# ------------------------------------------------------------------
class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def start_server():
    httpd = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=ROOT))
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, port


def attach_logs(page, bucket):
    page.on("console", lambda m: bucket["console"].append(m.type + ": " + m.text) if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: bucket["pageerror"].append(str(e)))
    page.on("request", lambda r: bucket["requests"].append(r.url))
    page.on("requestfailed", lambda r: bucket["failed"].append(r.url + " " + str(r.failure)))


def measured(page):
    return page.evaluate("window.IDPhotoTool.meta.measured || 0")


def act(page, fn, settle_ms=260, wait_measure=True):
    """동작 실행 후 디바운스된 렌더·용량 측정이 끝날 때까지 대기"""
    prev = measured(page)
    fn()
    page.wait_for_timeout(60)
    if wait_measure:
        try:
            page.wait_for_function("(n) => window.IDPhotoTool.meta.measured > n", arg=prev, timeout=15000)
        except Exception:
            pass
    page.wait_for_timeout(settle_ms)


def set_range(page, sel, value):
    page.eval_on_selector(sel, "(el, v) => { el.value = String(v); el.dispatchEvent(new Event('input', {bubbles: true})); el.dispatchEvent(new Event('change', {bubbles: true})); }", value)


def state(page):
    return page.evaluate("""() => {
      const s = window.IDPhotoTool.state, c = window.IDPhotoTool.current, m = window.IDPhotoTool.meta;
      const cv = document.getElementById('previewCanvas');
      const txt = (id) => { const e = document.getElementById(id); return e ? e.textContent.trim() : null; };
      return {
        preset: s.presetId, zoom: s.zoom, panX: s.panX, panY: s.panY,
        brightness: s.brightness, contrast: s.contrast, bgTone: s.bgTone,
        limitKB: s.limitKB, showGuides: s.showGuides, hasSource: !!s.source,
        srcW: s.source ? s.source.width : 0, srcH: s.source ? s.source.height : 0,
        cur: {w: c.w, h: c.h, name: c.name, short: c.short},
        canvasW: cv.width, canvasH: cv.height,
        jpegBytes: m.jpegBytes, jpegQuality: m.jpegQuality, pngBytes: m.pngBytes, over: m.over, measured: m.measured,
        outRes: txt('outRes'), outCm: txt('outCm'), outSize: txt('outSize'), outQuality: txt('outQuality'),
        limitBadge: txt('limitBadge'), pngWarnHidden: document.getElementById('pngWarn').hidden, pngWarn: txt('pngWarn'),
        fileName: txt('fileName'), loadMsgHidden: document.getElementById('loadMsg').hidden, loadMsg: txt('loadMsg'),
        customMsgHidden: document.getElementById('customMsg').hidden, customMsg: txt('customMsg'),
        customBoxHidden: document.getElementById('customBox').hidden, customHint: txt('customHint'),
        zoomOut: txt('zoomOut'), panXOut: txt('panXOut'), panYOut: txt('panYOut'),
        brightOut: txt('brightOut'), contrastOut: txt('contrastOut'),
        emptyHidden: document.getElementById('emptyState').hidden,
        emptyVisible: !!document.getElementById('emptyState').offsetParent,
        jpgDisabled: document.getElementById('downloadJpg').disabled,
        pngDisabled: document.getElementById('downloadPng').disabled,
        downloadNote: txt('downloadNote'),
        guideChecked: document.getElementById('guideToggle').checked,
        wrapAspect: document.getElementById('canvasWrap').style.aspectRatio,
        lastDownload: window.IDPhotoTool.lastDownload
      };
    }""")


def canvas_hash(page, sel="#previewCanvas"):
    return page.evaluate("""(sel) => {
      const u = document.querySelector(sel).toDataURL('image/png');
      let h = 2166136261;
      for (let i = 0; i < u.length; i++) { h ^= u.charCodeAt(i); h = Math.imul(h, 16777619); }
      return (h >>> 0).toString(16) + ':' + u.length;
    }""", sel)


def alpha_count(page, sel):
    return page.evaluate("""(sel) => {
      const c = document.querySelector(sel);
      const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
      let n = 0;
      for (let i = 3; i < d.length; i += 4) if (d[i] > 0) n++;
      return n;
    }""", sel)


def nonwhite_count(page):
    return page.evaluate("""() => {
      const c = document.querySelector('#previewCanvas');
      const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
      let n = 0;
      for (let i = 0; i < d.length; i += 4) if (d[i] < 235 || d[i+1] < 235 || d[i+2] < 235) n++;
      return n;
    }""")


def avg_lum(page):
    return page.evaluate("""() => {
      const c = document.querySelector('#previewCanvas');
      const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
      let s = 0, n = 0;
      for (let i = 0; i < d.length; i += 16) { s += 0.2126*d[i] + 0.7152*d[i+1] + 0.0722*d[i+2]; n++; }
      return s / n;
    }""")


def patch_avg(page, x, y, w=10, h=10):
    return page.evaluate("""([x, y, w, h]) => {
      const c = document.querySelector('#previewCanvas');
      const d = c.getContext('2d').getImageData(x, y, w, h).data;
      let r = 0, g = 0, b = 0, n = 0;
      for (let i = 0; i < d.length; i += 4) { r += d[i]; g += d[i+1]; b += d[i+2]; n++; }
      return [r/n, g/n, b/n];
    }""", [x, y, w, h])


def px_at(page, x, y):
    return page.evaluate("""([x, y]) => {
      const c = document.querySelector('#previewCanvas');
      const d = c.getContext('2d').getImageData(x, y, 1, 1).data;
      return [d[0], d[1], d[2]];
    }""", [x, y])


def do_download(page, sel, tmpdir, name):
    with page.expect_download(timeout=20000) as dl:
        page.click(sel)
    d = dl.value
    path = os.path.join(tmpdir, name)
    d.save_as(path)
    data = open(path, "rb").read()
    return {"path": path, "bytes": data, "size": len(data), "filename": d.suggested_filename}


def pil_size(data):
    im = Image.open(io.BytesIO(data))
    return im.size, im.format


def make_noise_photo(path, size=(1000, 1300), blend=0.55, fmt=None):
    """배경 그라데이션 + 얼굴/옷 실루엣 + 고엔트로피 잡음 → JPEG로도 용량이 큰 테스트 사진"""
    w, h = size
    grad = Image.new("RGB", (1, h))
    top, bot = (170, 186, 208), (220, 228, 238)
    for y in range(h):
        t = y / (h - 1)
        grad.putpixel((0, y), tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    base = grad.resize((w, h))
    d = ImageDraw.Draw(base)
    d.ellipse([w * 0.28, h * 0.18, w * 0.72, h * 0.62], fill=(238, 198, 160))
    d.ellipse([w * 0.36, h * 0.12, w * 0.64, h * 0.34], fill=(60, 48, 40))
    d.pieslice([w * 0.10, h * 0.62, w * 0.90, h * 1.2], 180, 360, fill=(40, 55, 80))
    noise = Image.merge("RGB", [Image.effect_noise((w, h), 70) for _ in range(3)])
    out = Image.blend(base, noise, blend)
    if fmt == "JPEG":
        out.save(path, "JPEG", quality=92)
    elif fmt == "WEBP":
        out.save(path, "WEBP", quality=90)
    else:
        out.save(path, "PNG")
    return path


# ------------------------------------------------------------------
# 데스크톱
# ------------------------------------------------------------------
def run_desktop(browser, base_url, out, tmpdir, shots):
    section("데스크톱 (1440×900)")
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1, locale="ko-KR", accept_downloads=True)
    page = ctx.new_page()
    logs = {"console": [], "pageerror": [], "requests": [], "failed": []}
    attach_logs(page, logs)

    page.goto(base_url + "/index.html", wait_until="load")
    page.wait_for_function("() => window.IDPhotoTool && window.IDPhotoTool.meta.measured >= 1", timeout=15000)
    page.wait_for_timeout(200)

    # ---- 1. 초기 상태 ----
    s = state(page)
    check("초기: 개인정보 안내 배지 표시", page.locator("#privacyBadge").is_visible())
    check("초기: 안내 문구 정확히 일치", PRIVACY_TEXT in (page.locator("#privacyBadge").inner_text() or ""), page.locator("#privacyBadge").inner_text())
    check("초기: 빈 상태 안내 표시", s["emptyVisible"] and not s["emptyHidden"], s)
    check("초기: 다운로드 버튼 비활성", s["jpgDisabled"] and s["pngDisabled"])
    check("초기: 기본 규격 반명함 354×472 · 캔버스 크기 일치", s["canvasW"] == 354 and s["canvasH"] == 472 and s["outRes"] == "354 × 472 px", s)
    check("초기: 기본 용량 제한 200KB 활성 · 배지에 목표 표시", s["limitKB"] == 200 and "200KB 이하" in (s["limitBadge"] or ""), s["limitBadge"])
    check("초기: 반명함 프리셋 aria-pressed=true", page.get_attribute('.preset-btn[data-preset="half"]', "aria-pressed") == "true")
    check("초기: 예상 용량 미계산 표시", s["outSize"] == "–", s["outSize"])
    page.screenshot(path=os.path.join(shots, "desk_initial.png"))

    # ---- 2. 샘플 인물 불러오기 ----
    act(page, lambda: page.click("#sampleBtn"))
    s = state(page)
    check("샘플: 소스 로드(900×1200)", s["hasSource"] and s["srcW"] == 900 and s["srcH"] == 1200, (s["srcW"], s["srcH"]))
    check("샘플: 빈 상태 숨김 · 다운로드 버튼 활성", s["emptyHidden"] and not s["jpgDisabled"] and not s["pngDisabled"])
    check("샘플: 안내 문구에 파일명 표시", "샘플 인물" in (s["fileName"] or ""), s["fileName"])
    check("샘플: 미리보기 캔버스에 그림 존재", nonwhite_count(page) > 40000, nonwhite_count(page))
    check("샘플: 용량 계산됨(JPG 바이트 > 0, 200KB 이하 충족 배지)", s["jpegBytes"] > 2000 and s["over"] is False and "200KB 이하 충족" in (s["limitBadge"] or ""), (s["jpegBytes"], s["limitBadge"]))
    check("샘플: 표시 용량이 실제 인코딩 바이트와 일치(±0.1KB)", s["outSize"] == ("%.1f KB (JPG)" % (s["jpegBytes"] / 1024.0)), (s["outSize"], s["jpegBytes"]))
    check("샘플: 품질 표시 문구(자동 맞춤)", "자동 맞춤" in (s["outQuality"] or "") and "JPG 품질" in (s["outQuality"] or ""), s["outQuality"])
    check("샘플: PNG 용량 안내 표시", (not s["pngWarnHidden"]) and "적용되지 않" in (s["pngWarn"] or ""), s["pngWarn"])
    check("샘플: 가이드 오버레이에 선 그려짐", alpha_count(page, "#guideCanvas") > 400, alpha_count(page, "#guideCanvas"))

    # ---- 3. 규격 프리셋 4종 ----
    for pid in ["passport", "driver", "visa", "half"]:
        exp = PRESETS[pid]
        act(page, lambda pid=pid: page.click('.preset-btn[data-preset="%s"]' % pid))
        s = state(page)
        check("프리셋 %s: 캔버스 %d×%d" % (pid, exp["w"], exp["h"]),
              s["canvasW"] == exp["w"] and s["canvasH"] == exp["h"] and s["cur"]["w"] == exp["w"] and s["cur"]["h"] == exp["h"], s["cur"])
        check("프리셋 %s: 출력 규격·cm 표시 일치" % pid, s["outRes"] == "%d × %d px" % (exp["w"], exp["h"]) and s["outCm"] == exp["cm"], (s["outRes"], s["outCm"]))
        check("프리셋 %s: 선택 버튼 aria-pressed=true(다른 버튼 false)" % pid,
              page.get_attribute('.preset-btn[data-preset="%s"]' % pid, "aria-pressed") == "true"
              and page.locator('.preset-btn[aria-pressed="true"]').count() == 1)
        check("프리셋 %s: 미리보기에 그림 유지" % pid, nonwhite_count(page) > 30000, nonwhite_count(page))

    # ---- 4. 사용자 직접 입력 ----
    act(page, lambda: page.click('.preset-btn[data-preset="custom"]'))
    s = state(page)
    check("직접 입력: 입력 상자 표시 · 기본 413×531 적용", (not s["customBoxHidden"]) and s["canvasW"] == 413 and s["canvasH"] == 531, (s["customBoxHidden"], s["canvasW"], s["canvasH"]))
    check("직접 입력: cm 환산 힌트 표시", "3.5 × 4.5 cm" in (s["customHint"] or ""), s["customHint"])

    page.fill("#customW", "300")
    page.fill("#customH", "400")
    act(page, lambda: (page.dispatch_event("#customW", "change"), page.dispatch_event("#customH", "change")))
    s = state(page)
    check("직접 입력: 300×400 → 캔버스 300×400 · 표시 갱신", s["canvasW"] == 300 and s["canvasH"] == 400 and s["outRes"] == "300 × 400 px", (s["canvasW"], s["canvasH"], s["outRes"]))
    check("직접 입력: cm 힌트 2.5 × 3.4 cm", "2.5 × 3.4 cm" in (s["customHint"] or ""), s["customHint"])
    check("직접 입력: 정상 값이면 오류 메시지 숨김", s["customMsgHidden"], s["customMsg"])

    page.fill("#customW", "5000")
    act(page, lambda: page.dispatch_event("#customW", "change"))
    s = state(page)
    check("직접 입력: 5000 → 1200으로 자동 조정 + 안내 메시지", s["canvasW"] == 1200 and (not s["customMsgHidden"]) and "1200" in (s["customMsg"] or ""), (s["canvasW"], s["customMsg"]))
    check("직접 입력: 입력칸 값도 1200으로 보정", page.input_value("#customW") == "1200", page.input_value("#customW"))

    page.fill("#customW", "50")
    act(page, lambda: page.dispatch_event("#customW", "change"))
    s = state(page)
    check("직접 입력: 50 → 100으로 자동 조정 + 안내 메시지", s["canvasW"] == 100 and (not s["customMsgHidden"]) and "100" in (s["customMsg"] or ""), (s["canvasW"], s["customMsg"]))

    page.fill("#customW", "300")
    page.fill("#customH", "400")
    act(page, lambda: (page.dispatch_event("#customW", "change"), page.dispatch_event("#customH", "change")))
    s = state(page)
    check("직접 입력: 300×400 복귀 · 메시지 숨김", s["canvasW"] == 300 and s["canvasH"] == 400 and s["customMsgHidden"], s["customMsg"])

    # ---- 5. 가이드선 토글 (저장 파일 미포함 확인) ----
    act(page, lambda: page.click('.preset-btn[data-preset="half"]'))
    base_hash = canvas_hash(page)
    guides_on = alpha_count(page, "#guideCanvas")
    act(page, lambda: page.click("label.switch"))
    s = state(page)
    guides_off = alpha_count(page, "#guideCanvas")
    check("가이드 토글: 끄면 오버레이 비움", s["showGuides"] is False and s["guideChecked"] is False and guides_off == 0, (s["showGuides"], guides_off))
    check("가이드선: 켜짐/꺼짐과 무관하게 미리보기(저장 내용) 해시 동일 → 저장 파일 미포함", guides_on > 400 and canvas_hash(page) == base_hash, (guides_on, base_hash, canvas_hash(page)))
    act(page, lambda: page.click("label.switch"))
    check("가이드 토글: 다시 켜면 표시", state(page)["showGuides"] is True and alpha_count(page, "#guideCanvas") > 400)

    # ---- 6. 확대 · 위치(슬라이더 · 드래그) ----
    h0 = canvas_hash(page)
    act(page, lambda: set_range(page, "#zoom", 200))
    s = state(page)
    h1 = canvas_hash(page)
    check("확대 슬라이더 200% → 상태 zoom=2.0 · 표시 200%", s["zoom"] == 2.0 and s["zoomOut"] == "200%", (s["zoom"], s["zoomOut"]))
    check("확대: 미리보기 내용이 실제로 바뀜", h1 != h0, (h0, h1))

    # 가로 위치 슬라이더
    act(page, lambda: set_range(page, "#panX", 40))
    s = state(page)
    h2 = canvas_hash(page)
    check("가로 위치 슬라이더 40 → 상태 panX=40 · 표시 40 · 그림 이동", s["panX"] == 40 and s["panXOut"] == "40" and h2 != h1, (s["panX"], s["panXOut"]))

    # 세로 위치 슬라이더
    act(page, lambda: set_range(page, "#panY", -30))
    s = state(page)
    h3 = canvas_hash(page)
    check("세로 위치 슬라이더 -30 → 상태 panY=-30 · 그림 이동", s["panY"] == -30 and s["panYOut"] == "-30" and h3 != h2, (s["panY"], s["panYOut"]))

    # 드래그: 먼저 초기 위치로 돌리고 확대 200% 상태에서 캔버스 가운데에서 오른쪽 아래로 끌기
    act(page, lambda: page.click("#resetFraming"))
    s = state(page)
    check("처음 위치로: zoom 1 · pan 0 복귀", s["zoom"] == 1.0 and s["panX"] == 0 and s["panY"] == 0 and s["zoomOut"] == "100%", (s["zoom"], s["panX"], s["panY"]))
    act(page, lambda: set_range(page, "#zoom", 200))
    hb = canvas_hash(page)
    box = page.locator("#previewCanvas").bounding_box()
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(cx, cy)
    page.mouse.down()
    page.mouse.move(cx + 30, cy + 20, steps=6)
    page.mouse.move(cx + 45, cy + 30, steps=4)
    page.mouse.up()
    page.wait_for_timeout(320)
    s = state(page)
    ha = canvas_hash(page)
    check("드래그: 오른쪽 아래로 끌면 panX·panY 양수로 증가", s["panX"] > 15 and s["panY"] > 8, (s["panX"], s["panY"]))
    check("드래그: 슬라이더 값·표시도 같이 갱신", page.input_value("#panX") == str(s["panX"]) and s["panXOut"] == str(s["panX"]), (page.input_value("#panX"), s["panXOut"]))
    check("드래그: 미리보기 내용이 실제로 이동", ha != hb, (hb, ha))
    act(page, lambda: page.click("#resetFraming"))
    check("처음 위치로(재): zoom 100% · pan 0", state(page)["zoom"] == 1.0 and state(page)["panX"] == 0 and state(page)["panY"] == 0)

    # ---- 7. 밝기 · 대비 ----
    lum0 = avg_lum(page)
    act(page, lambda: set_range(page, "#brightness", 30))
    s = state(page)
    lum1 = avg_lum(page)
    check("밝기 +30: 상태·표시 반영(+30)", s["brightness"] == 30 and s["brightOut"] == "+30", (s["brightness"], s["brightOut"]))
    check("밝기 +30: 평균 밝기 상승", lum1 > lum0 + 8, (lum0, lum1))
    h_b = canvas_hash(page)
    act(page, lambda: set_range(page, "#contrast", 25))
    s = state(page)
    check("대비 +25: 상태·표시 반영 · 그림 변화", s["contrast"] == 25 and s["contrastOut"] == "+25" and canvas_hash(page) != h_b, (s["contrast"], s["contrastOut"]))
    act(page, lambda: set_range(page, "#brightness", -20))
    check("밝기 -20: 평균 밝기가 원본보다 어두워짐", avg_lum(page) < lum0 - 4, (lum0, avg_lum(page)))
    assert_dummy = None
    act(page, lambda: page.click("#resetAdjust"))
    s = state(page)
    check("보정 초기화: 밝기·대비 0 · 원본 밝기 복귀", s["brightness"] == 0 and s["contrast"] == 0 and abs(avg_lum(page) - lum0) < 0.6, (s["brightness"], s["contrast"], avg_lum(page), lum0))

    # ---- 8. 배경 톤 보정 ----
    bg_keep = patch_avg(page, 5, 5)
    face_keep = px_at(page, 110, 300)
    act(page, lambda: page.click('.seg-btn[data-bg="white"]'))
    s = state(page)
    bg_white = patch_avg(page, 5, 5)
    bg_white_br = patch_avg(page, 344, 460)
    face_white = px_at(page, 110, 300)
    check("배경 흰색 정리: 상태 bgTone=white · aria-checked", s["bgTone"] == "white" and page.get_attribute('.seg-btn[data-bg="white"]', "aria-checked") == "true")
    check("배경 흰색 정리: 왼쪽 위 배경 픽셀이 흰색(≥245)", bg_white[0] >= 245 and bg_white[1] >= 245 and bg_white[2] >= 245, bg_white)
    check("배경 흰색 정리: 오른쪽 아래 배경 픽셀도 흰색(≥245)", bg_white_br[0] >= 245 and bg_white_br[1] >= 245 and bg_white_br[2] >= 245, bg_white_br)
    check("배경 흰색 정리: 원래 배경은 흰색이 아니었음", bg_keep[0] < 220 and bg_keep[2] < 235, bg_keep)
    check("배경 흰색 정리: 얼굴(볼) 색은 그대로 유지(차이 ≤ 3)", max(abs(face_white[i] - face_keep[i]) for i in range(3)) <= 3, (face_keep, face_white))
    act(page, lambda: page.click('.seg-btn[data-bg="keep"]'))
    s = state(page)
    bg_back = patch_avg(page, 5, 5)
    check("배경 원본 유지로 복귀: 배경색 원래대로", s["bgTone"] == "keep" and abs(bg_back[0] - bg_keep[0]) < 1.5 and abs(bg_back[2] - bg_keep[2]) < 1.5, (bg_keep, bg_back))

    # ---- 9. 첫 다운로드: 반명함(354×472) JPG (200KB 이하) ----
    s = state(page)
    prev_meta_bytes = s["jpegBytes"]
    d1 = do_download(page, "#downloadJpg", tmpdir, "half_200.jpg")
    page.wait_for_timeout(250)
    dims, fmt = pil_size(d1["bytes"])
    s = state(page)
    check("JPG 다운로드(반명함): 파일 생성 · JPEG 매직바이트", d1["size"] > 1000 and d1["bytes"][:3] == b"\xff\xd8\xff", d1["size"])
    check("JPG 다운로드(반명함): 실제 픽셀 크기 354×472", dims == (354, 472) and fmt == "JPEG", (dims, fmt))
    check("JPG 다운로드(반명함): 실제 파일 크기 ≤ 200KB", d1["size"] <= 200 * 1024, d1["size"])
    check("JPG 다운로드(반명함): 파일 크기가 UI 예상 용량·직전 측정값과 일치", d1["size"] == s["jpegBytes"] == prev_meta_bytes, (d1["size"], s["jpegBytes"], prev_meta_bytes))
    check("JPG 다운로드(반명함): 파일 이름 규격(증명사진_반명함_354x472.jpg)", d1["filename"].endswith("354x472.jpg") and "반명함" in d1["filename"], d1["filename"])
    check("JPG 다운로드 후 안내 문구 갱신", "JPG로 저장했어요" in (s["downloadNote"] or ""), s["downloadNote"])

    # ---- 10. 여권 규격 + 배경 흰색 + 밝기 보정 저장 → 저장 파일에 보정 반영 확인 ----
    act(page, lambda: page.click('.preset-btn[data-preset="passport"]'))
    act(page, lambda: page.click('.seg-btn[data-bg="white"]'))
    act(page, lambda: set_range(page, "#brightness", 15))
    d2 = do_download(page, "#downloadJpg", tmpdir, "passport_adjusted.jpg")
    dims2, fmt2 = pil_size(d2["bytes"])
    im2 = Image.open(io.BytesIO(d2["bytes"])).convert("RGB")
    corner2 = im2.getpixel((8, 8))
    face2 = im2.getpixel((128, 340))
    check("JPG 다운로드(여권·보정): 픽셀 크기 413×531", dims2 == (413, 531) and fmt2 == "JPEG", dims2)
    check("JPG 다운로드(여권·보정): 저장 파일 배경이 흰색(≥243)", min(corner2) >= 243, corner2)
    check("JPG 다운로드(여권·보정): 저장 파일 얼굴은 흰색으로 날아가지 않음", face2[0] > face2[1] > face2[2] and face2[0] - face2[2] > 30, face2)
    check("JPG 다운로드(여권·보정): 파일 이름 규격(413x531.jpg)", d2["filename"].endswith("413x531.jpg") and "여권" in d2["filename"], d2["filename"])
    check("JPG 다운로드(여권·보정): 실제 크기 ≤ 200KB", d2["size"] <= 200 * 1024, d2["size"])

    # 대표 스크린샷용 상태(여권 + 흰 배경 + 200KB, 밝기 초기화)
    act(page, lambda: set_range(page, "#brightness", 0))
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(250)

    # ---- 11. 파일 업로드: 잡음 사진(JPG) → 100KB 자동 품질 ----
    noise_jpg = make_noise_photo(os.path.join(tmpdir, "noise.jpg"), fmt="JPEG")
    prev = measured(page)
    page.set_input_files("#fileInput", noise_jpg)
    page.wait_for_function("(n) => window.IDPhotoTool.meta.measured > n && window.IDPhotoTool.state.sourceName.indexOf('noise.jpg') >= 0", arg=prev, timeout=20000)
    page.wait_for_timeout(300)
    s = state(page)
    check("업로드(JPG): 파일명·소스 반영", "noise.jpg" in (s["fileName"] or "") and s["hasSource"], s["fileName"])
    check("업로드(JPG): 새 사진 시 확대·위치·보정 초기화", s["zoom"] == 1.0 and s["panX"] == 0 and s["panY"] == 0 and s["brightness"] == 0 and s["contrast"] == 0 and s["bgTone"] == "keep", (s["zoom"], s["bgTone"], s["brightness"]))
    check("업로드(JPG): 소스 최대 변 2400px 이하(1000×1300 유지)", s["srcW"] == 1000 and s["srcH"] == 1300, (s["srcW"], s["srcH"]))

    act(page, lambda: page.click('.preset-btn[data-preset="visa"]'))
    act(page, lambda: page.click('.seg-btn[data-limit="100"]'))
    s = state(page)
    check("100KB 제한(비자 600×600): 배지 '100KB 이하 충족'", "100KB 이하 충족" in (s["limitBadge"] or ""), (s["limitBadge"], s["jpegBytes"], s["jpegQuality"]))
    check("100KB 제한: 실제 인코딩 바이트 ≤ 102,400", 0 < s["jpegBytes"] <= 102400, s["jpegBytes"])
    check("100KB 제한: JPG 품질이 자동으로 낮아짐(0.95 미만, 0.10 이상)", 0.10 <= s["jpegQuality"] < 0.95, s["jpegQuality"])
    check("100KB 제한: 표시 문구 '자동 맞춤'", "자동 맞춤" in (s["outQuality"] or ""), s["outQuality"])
    check("100KB 제한: 표시 용량 = 실제 바이트", s["outSize"] == ("%.1f KB (JPG)" % (s["jpegBytes"] / 1024.0)), (s["outSize"], s["jpegBytes"]))
    check("100KB 제한: PNG 무제한 안내 문구", "적용되지 않" in (s["pngWarn"] or ""), s["pngWarn"])

    d3 = do_download(page, "#downloadJpg", tmpdir, "visa_100.jpg")
    dims3, fmt3 = pil_size(d3["bytes"])
    s = state(page)
    check("JPG 다운로드(비자 100KB): 실제 파일 ≤ 102,400바이트", d3["size"] <= 102400, d3["size"])
    check("JPG 다운로드(비자 100KB): 실제 픽셀 600×600 · JPEG", dims3 == (600, 600) and fmt3 == "JPEG", dims3)
    check("JPG 다운로드(비자 100KB): 파일 크기 = UI 표시 바이트", d3["size"] == s["jpegBytes"], (d3["size"], s["jpegBytes"]))
    check("JPG 다운로드(비자 100KB): 파일 이름(증명사진_비자_600x600.jpg)", d3["filename"].endswith("600x600.jpg") and "비자" in d3["filename"], d3["filename"])
    check("JPG 다운로드(비자 100KB): 품질 안내 문구에 맞춤 결과 표시", "100KB 이하 맞춤" in (s["downloadNote"] or ""), s["downloadNote"])

    # 용량 제한 값별 동작
    for lim in [500, 300, 200]:
        act(page, lambda lim=lim: page.click('.seg-btn[data-limit="%d"]' % lim))
        s = state(page)
        check("%dKB 제한: 인코딩 바이트 ≤ %dKB · 배지 충족" % (lim, lim),
              s["jpegBytes"] <= lim * 1024 and ("%dKB 이하 충족" % lim) in (s["limitBadge"] or ""), (s["jpegBytes"], s["limitBadge"]))
        check("%dKB 제한: 버튼 aria-checked 1개만" % lim,
              page.get_attribute('.seg-btn[data-limit="%d"]' % lim, "aria-checked") == "true" and page.locator('.seg-btn[aria-checked="true"][data-limit]').count() == 1)

    act(page, lambda: page.click('.seg-btn[data-limit="0"]'))
    s = state(page)
    check("제한 없음: 기본 품질 0.92 · 배지 '용량 제한 없음'", abs(s["jpegQuality"] - 0.92) < 1e-9 and s["limitBadge"] == "용량 제한 없음", (s["jpegQuality"], s["limitBadge"]))
    check("제한 없음: PNG 무손실 안내 문구", "PNG(무손실)" in (s["pngWarn"] or ""), s["pngWarn"])
    check("제한 없음: 품질 표시 '기본'", "기본" in (s["outQuality"] or ""), s["outQuality"])

    # PNG 다운로드 (100KB 제한 상태에서도 PNG는 용량 제한 미적용)
    act(page, lambda: page.click('.seg-btn[data-limit="100"]'))
    d4 = do_download(page, "#downloadPng", tmpdir, "visa.png")
    dims4, fmt4 = pil_size(d4["bytes"])
    s = state(page)
    check("PNG 다운로드(비자): PNG 매직바이트·픽셀 600×600", d4["bytes"][:8] == b"\x89PNG\r\n\x1a\n" and dims4 == (600, 600) and fmt4 == "PNG", (dims4, fmt4))
    check("PNG 다운로드: 파일 크기 = UI의 PNG 예상 바이트", d4["size"] == s["pngBytes"], (d4["size"], s["pngBytes"]))
    check("PNG 다운로드: 100KB 제한을 적용하지 않음(PNG 크기 > 100KB)", d4["size"] > 102400, d4["size"])
    check("PNG 다운로드: 파일 이름(.png) · 안내 문구", d4["filename"].endswith("600x600.png") and "PNG로 저장했어요" in (s["downloadNote"] or ""), (d4["filename"], s["downloadNote"]))

    # ---- 12. 직접 입력 규격 저장 (300×400) ----
    act(page, lambda: page.click('.preset-btn[data-preset="custom"]'))
    page.fill("#customW", "300")
    page.fill("#customH", "400")
    act(page, lambda: (page.dispatch_event("#customW", "change"), page.dispatch_event("#customH", "change")))
    s = state(page)
    check("직접 입력(재): 300×400 캔버스", s["canvasW"] == 300 and s["canvasH"] == 400, (s["canvasW"], s["canvasH"]))
    d5 = do_download(page, "#downloadJpg", tmpdir, "custom_300x400.jpg")
    dims5, fmt5 = pil_size(d5["bytes"])
    check("JPG 다운로드(직접 입력 300×400): 실제 픽셀 300×400 · ≤ 100KB", dims5 == (300, 400) and d5["size"] <= 102400, (dims5, d5["size"]))
    check("JPG 다운로드(직접 입력): 파일 이름에 직접입력·300x400", "300x400.jpg" in d5["filename"] and "직접입력" in d5["filename"], d5["filename"])

    # 큰 사용자 규격(1200×1200)에서도 100KB 자동 맞춤 동작
    page.fill("#customW", "1200")
    page.fill("#customH", "1200")
    act(page, lambda: (page.dispatch_event("#customW", "change"), page.dispatch_event("#customH", "change")))
    s = state(page)
    check("직접 입력 1200×1200: 캔버스 1200×1200 · 100KB 맞춤 또는 초과 표시", s["canvasW"] == 1200 and s["canvasH"] == 1200 and (s["jpegBytes"] <= 102400 or s["over"]), (s["canvasW"], s["jpegBytes"], s["over"]))
    if s["over"]:
        check("100KB 초과 시 배지에 '초과' 표시", "초과" in (s["limitBadge"] or ""), s["limitBadge"])

    # ---- 13. 잘못된 파일 · 다른 형식(WEBP, PNG) ----
    bad = os.path.join(tmpdir, "not_image.txt")
    open(bad, "w", encoding="utf-8").write("not an image")
    src_before = page.evaluate("window.IDPhotoTool.state.sourceName")
    page.set_input_files("#fileInput", bad)
    page.wait_for_timeout(500)
    s = state(page)
    check("잘못된 파일(txt): 오류 메시지 표시", (not s["loadMsgHidden"]) and "JPG, PNG, WEBP" in (s["loadMsg"] or ""), s["loadMsg"])
    check("잘못된 파일: 기존 사진 유지", page.evaluate("window.IDPhotoTool.state.sourceName") == src_before)

    noise_webp = make_noise_photo(os.path.join(tmpdir, "noise.webp"), size=(800, 1000), fmt="WEBP")
    prev = measured(page)
    page.set_input_files("#fileInput", noise_webp)
    page.wait_for_function("(n) => window.IDPhotoTool.meta.measured > n && window.IDPhotoTool.state.sourceName.indexOf('noise.webp') >= 0", arg=prev, timeout=20000)
    page.wait_for_timeout(300)
    s = state(page)
    check("업로드(WEBP): 로드 성공 · 오류 메시지 숨김", s["hasSource"] and s["loadMsgHidden"] and "noise.webp" in (s["fileName"] or ""), (s["fileName"], s["loadMsg"]))
    check("업로드(WEBP): 소스 800×1000", s["srcW"] == 800 and s["srcH"] == 1000, (s["srcW"], s["srcH"]))

    noise_png = make_noise_photo(os.path.join(tmpdir, "noise.png"), size=(1200, 1500), fmt="PNG")
    prev = measured(page)
    page.set_input_files("#fileInput", noise_png)
    page.wait_for_function("(n) => window.IDPhotoTool.meta.measured > n && window.IDPhotoTool.state.sourceName.indexOf('noise.png') >= 0", arg=prev, timeout=20000)
    page.wait_for_timeout(300)
    s = state(page)
    check("업로드(PNG): 로드 성공 · 미리보기 그림 표시", s["hasSource"] and "noise.png" in (s["fileName"] or "") and nonwhite_count(page) > 3000, s["fileName"])

    # 큰 원본(8000×10000)은 최대 변 2400px로 축소해 메모리 보호 확인
    big = os.path.join(tmpdir, "big.jpg")
    Image.new("RGB", (4000, 5000), (200, 210, 225)).save(big, "JPEG", quality=80)
    prev = measured(page)
    page.set_input_files("#fileInput", big)
    page.wait_for_function("(n) => window.IDPhotoTool.meta.measured > n && window.IDPhotoTool.state.sourceName.indexOf('big.jpg') >= 0", arg=prev, timeout=20000)
    page.wait_for_timeout(300)
    s = state(page)
    check("큰 원본(4000×5000): 최대 변 2400px로 자동 축소(1920×2400)", max(s["srcW"], s["srcH"]) == 2400 and s["srcW"] == 1920 and s["srcH"] == 2400, (s["srcW"], s["srcH"]))

    # ---- 14. 대표 스크린샷: 샘플 · 여권 · 흰 배경 · 200KB · 가이드선 ----
    act(page, lambda: page.click("#sampleBtn"))
    act(page, lambda: page.click('.preset-btn[data-preset="passport"]'))
    act(page, lambda: page.click('.seg-btn[data-bg="white"]'))
    act(page, lambda: page.click('.seg-btn[data-limit="200"]'))
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(300)
    s = state(page)
    check("대표 상태: 샘플·여권·흰 배경·200KB·보정 초기화", s["preset"] == "passport" and s["bgTone"] == "white" and s["limitKB"] == 200 and s["zoom"] == 1.0 and s["brightness"] == 0 and s["canvasW"] == 413 and s["canvasH"] == 531, s)
    page.screenshot(path=PREVIEW_MAIN)
    shots_out = os.path.join(PROMO_DIR, "01_desktop.png")
    shutil.copyfile(PREVIEW_MAIN, shots_out)
    check("preview_main.png 저장", os.path.exists(PREVIEW_MAIN) and os.path.getsize(PREVIEW_MAIN) > 30000, PREVIEW_MAIN)

    # ---- 15. 전체 로그 확인 ----
    ext = [u for u in logs["requests"] if not (u.startswith(base_url) or u.startswith("blob:") or u.startswith("data:"))]
    check("데스크톱: 콘솔 에러·경고 0건", len(logs["console"]) == 0, logs["console"][:5])
    check("데스크톱: 페이지 에러 0건", len(logs["pageerror"]) == 0, logs["pageerror"][:5])
    check("데스크톱: 외부 네트워크 요청 0건", len(ext) == 0, ext[:5])
    check("데스크톱: 실패한 요청 0건", len(logs["failed"]) == 0, logs["failed"][:5])
    out["desktop"] = {"requests": len(logs["requests"]), "console": len(logs["console"])}
    ctx.close()


# ------------------------------------------------------------------
# 모바일
# ------------------------------------------------------------------
def run_mobile(browser, base_url, out, tmpdir):
    section("모바일 (390×844 · 터치)")
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, locale="ko-KR", accept_downloads=True)
    page = ctx.new_page()
    logs = {"console": [], "pageerror": [], "requests": [], "failed": []}
    attach_logs(page, logs)
    page.goto(base_url + "/index.html", wait_until="load")
    page.wait_for_function("() => window.IDPhotoTool && window.IDPhotoTool.meta.measured >= 1", timeout=15000)
    page.wait_for_timeout(250)

    sw = page.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
    check("모바일: 가로 넘침 없음(scrollWidth ≤ innerWidth)", sw[0] <= sw[1] + 1, sw)
    check("모바일: 개인정보 안내 배지 표시", page.locator("#privacyBadge").is_visible())
    box = page.locator("#privacyBadge").bounding_box()
    check("모바일: 안내 배지가 화면 폭 안에 들어옴", box and box["x"] >= 0 and box["x"] + box["width"] <= 390 + 1, box)
    check("모바일: 프리셋 버튼 5개", page.locator(".preset-btn").count() == 5)

    for sel, name in [("#sampleBtn", "샘플 인물"), ("#downloadJpg", "JPG로 저장"), ("#downloadPng", "PNG로 저장")]:
        box = page.locator(sel).bounding_box()
        check("모바일: 큰 버튼(%s) 높이 ≥ 52px" % name, box and box["height"] >= 52, box)
    for i in range(5):
        box = page.locator(".preset-btn").nth(i).bounding_box()
        check("모바일: 프리셋 버튼 %d 높이 ≥ 64px" % (i + 1), box and box["height"] >= 64, box)
    box = page.locator('.seg-btn[data-limit="200"]').bounding_box()
    check("모바일: 용량 버튼 높이 ≥ 48px", box and box["height"] >= 48, box)

    page.tap("#sampleBtn")
    page.wait_for_function("() => window.IDPhotoTool.state.source && window.IDPhotoTool.meta.measured >= 2", timeout=20000)
    page.wait_for_timeout(300)
    s = state(page)
    check("모바일: 샘플 탭 → 로드 · 다운로드 활성", s["hasSource"] and not s["jpgDisabled"] and not s["pngDisabled"], s["fileName"])

    page.tap('.preset-btn[data-preset="passport"]')
    page.wait_for_timeout(400)
    s = state(page)
    check("모바일: 여권 프리셋 탭 → 413×531", s["preset"] == "passport" and s["canvasW"] == 413 and s["canvasH"] == 531, (s["canvasW"], s["canvasH"]))

    # 미리보기 영역에서 터치 드래그 대신 슬라이더로 확대·이동
    page.tap('.seg-btn[data-bg="white"]')
    page.wait_for_timeout(350)
    page.tap('.seg-btn[data-limit="100"]')
    try:
        page.wait_for_function("() => window.IDPhotoTool.meta.measured >= 4 && window.IDPhotoTool.state.limitKB === 100", timeout=15000)
    except Exception:
        pass
    page.wait_for_timeout(350)
    s = state(page)
    check("모바일: 흰 배경·100KB 탭 반영", s["bgTone"] == "white" and s["limitKB"] == 100 and "100KB 이하 충족" in (s["limitBadge"] or ""), (s["bgTone"], s["limitKB"], s["limitBadge"]))

    with page.expect_download(timeout=20000) as dl:
        page.tap("#downloadJpg")
    d = dl.value
    path = os.path.join(tmpdir, "mobile_passport.jpg")
    d.save_as(path)
    data = open(path, "rb").read()
    dims, fmt = pil_size(data)
    check("모바일: JPG 다운로드 탭 → 413×531 · ≤ 100KB", dims == (413, 531) and fmt == "JPEG" and len(data) <= 102400 and data[:3] == b"\xff\xd8\xff", (dims, len(data)))

    sw2 = page.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
    check("모바일: 로드 후에도 가로 넘침 없음", sw2[0] <= sw2[1] + 1, sw2)

    if not os.path.isdir(PROMO_DIR):
        os.makedirs(PROMO_DIR)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(250)
    page.screenshot(path=os.path.join(PROMO_DIR, "02_mobile.png"))
    page.screenshot(path=os.path.join(PROMO_DIR, "03_mobile_full.png"), full_page=True)

    ext = [u for u in logs["requests"] if not (u.startswith(base_url) or u.startswith("blob:") or u.startswith("data:"))]
    check("모바일: 콘솔 에러·경고 0건", len(logs["console"]) == 0, logs["console"][:5])
    check("모바일: 페이지 에러 0건", len(logs["pageerror"]) == 0, logs["pageerror"][:5])
    check("모바일: 외부 네트워크 요청 0건", len(ext) == 0, ext[:5])
    out["mobile"] = {"requests": len(logs["requests"])}
    ctx.close()


def main():
    httpd, port = start_server()
    base_url = "http://127.0.0.1:%d" % port
    tmpdir = tempfile.mkdtemp(prefix="idphoto_e2e_")
    shots = os.path.join(tmpdir, "shots")
    os.makedirs(shots, exist_ok=True)
    out = {"base_url": base_url, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        scan_static()
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                run_desktop(browser, base_url, out, tmpdir, shots)
                run_mobile(browser, base_url, out, tmpdir)
            finally:
                browser.close()
        # preview_main.png가 없으면 마지막 스크린샷으로 대체하지 않고 실패로 둔다
        check("대표 스크린샷 preview_main.png 존재", os.path.exists(PREVIEW_MAIN))
        check("보조 스크린샷 promo/ 3장 이상", os.path.isdir(PROMO_DIR) and len([f for f in os.listdir(PROMO_DIR) if f.lower().endswith(".png")]) >= 3)
    finally:
        httpd.shutdown()
        shutil.rmtree(tmpdir, ignore_errors=True)

    passed = sum(1 for r in RESULTS if r["ok"])
    failed = [r for r in RESULTS if not r["ok"]]
    out["total"] = len(RESULTS)
    out["passed"] = passed
    out["failed"] = failed
    out["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("\n==============================")
    print("E2E 결과: %d / %d 통과" % (passed, len(RESULTS)))
    if failed:
        print("실패 목록:")
        for r in failed:
            print(" -", r["name"], "::", r["detail"])
    print("저장:", OUT)
    sys.exit(0 if not failed else 1)


if __name__ == "__main__":
    main()
