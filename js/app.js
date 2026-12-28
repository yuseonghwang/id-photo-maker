/* ==========================================================================
   증명사진 규격 맞춤기 — 앱 로직
   100% 클라이언트 사이드(HTML5 Canvas). 사진은 어디에도 전송되지 않는다.
   ========================================================================== */
(function () {
  'use strict';

  var P = window.IDPhotoPresets;
  var byId = function (id) { return document.getElementById(id); };

  var els = {
    wrap: byId('canvasWrap'),
    empty: byId('emptyState'),
    canvas: byId('previewCanvas'),
    guide: byId('guideCanvas'),
    guideToggle: byId('guideToggle'),
    outRes: byId('outRes'),
    outCm: byId('outCm'),
    outSize: byId('outSize'),
    outQuality: byId('outQuality'),
    limitBadge: byId('limitBadge'),
    pngWarn: byId('pngWarn'),
    downloadJpg: byId('downloadJpg'),
    downloadPng: byId('downloadPng'),
    downloadNote: byId('downloadNote'),
    fileInput: byId('fileInput'),
    sampleBtn: byId('sampleBtn'),
    fileName: byId('fileName'),
    loadMsg: byId('loadMsg'),
    presetGrid: byId('presetGrid'),
    customBox: byId('customBox'),
    customW: byId('customW'),
    customH: byId('customH'),
    customHint: byId('customHint'),
    customMsg: byId('customMsg'),
    zoom: byId('zoom'),
    zoomOut: byId('zoomOut'),
    panX: byId('panX'),
    panXOut: byId('panXOut'),
    panY: byId('panY'),
    panYOut: byId('panYOut'),
    resetFraming: byId('resetFraming'),
    brightness: byId('brightness'),
    brightOut: byId('brightOut'),
    contrast: byId('contrast'),
    contrastOut: byId('contrastOut'),
    resetAdjust: byId('resetAdjust')
  };

  var presetBtns = Array.prototype.slice.call(els.presetGrid.querySelectorAll('.preset-btn'));
  var bgBtns = Array.prototype.slice.call(document.querySelectorAll('.seg-btn[data-bg]'));
  var limitBtns = Array.prototype.slice.call(document.querySelectorAll('.seg-btn[data-limit]'));

  var state = {
    presetId: 'half',
    customW: 413,
    customH: 531,
    source: null,       // HTMLCanvasElement (최대 변 2400px로 축소해 둔 원본)
    sourceName: '',
    zoom: 1,            // 1.0 ~ 4.0
    panX: 0,            // -100 ~ 100  (100 = 출력 가로의 50% 이동)
    panY: 0,            // -100 ~ 100  (100 = 출력 세로의 50% 이동)
    brightness: 0,      // -50 ~ 50
    contrast: 0,        // -50 ~ 50
    bgTone: 'keep',     // 'keep' | 'white'
    limitKB: 200,       // 0 = 제한 없음
    showGuides: true
  };

  var current = { w: 354, h: 472, cmW: 3, cmH: 4, name: '반명함판 · 이력서용', short: '반명함' };
  var meta = { jpegBytes: 0, jpegQuality: 0, pngBytes: 0, over: false, token: 0, measured: 0 };
  var rafPending = false;
  var measureTimer = null;
  var drag = null;
  var lastDownload = null;

  // ---------------------------------------------------------------- 유틸
  function clamp(v, lo, hi) { return v < lo ? lo : (v > hi ? hi : v); }

  function pxToCm(px) { return px / 300 * 2.54; }

  function fmtCm(v) {
    var r = Math.round(v * 10) / 10;
    return (Math.abs(r - Math.round(r)) < 1e-9) ? String(Math.round(r)) : r.toFixed(1);
  }

  function fmtKB(bytes) {
    return (bytes / 1024).toFixed(1) + ' KB';
  }

  function dimensions() {
    if (state.presetId === 'custom') {
      return {
        w: state.customW, h: state.customH,
        cmW: pxToCm(state.customW), cmH: pxToCm(state.customH),
        name: '사용자 직접 입력', short: '직접입력'
      };
    }
    var list = P.presets;
    for (var i = 0; i < list.length; i++) {
      if (list[i].id === state.presetId) {
        return { w: list[i].wPx, h: list[i].hPx, cmW: list[i].wCm, cmH: list[i].hCm, name: list[i].name, short: list[i].short };
      }
    }
    var p = list[0];
    return { w: p.wPx, h: p.hPx, cmW: p.wCm, cmH: p.hCm, name: p.name, short: p.short };
  }

  // ---------------------------------------------------------------- 렌더
  function scheduleRender() {
    if (rafPending) return;
    rafPending = true;
    window.requestAnimationFrame(function () {
      rafPending = false;
      render();
    });
  }

  function render() {
    var d = dimensions();
    current = d;
    var W = d.w, H = d.h;

    if (els.canvas.width !== W || els.canvas.height !== H) {
      els.canvas.width = W;
      els.canvas.height = H;
      els.guide.width = W;
      els.guide.height = H;
    }
    els.wrap.style.aspectRatio = W + ' / ' + H;

    var ctx = els.canvas.getContext('2d', { willReadFrequently: true });
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, W, H);

    if (state.source) {
      var img = state.source;
      var cover = Math.max(W / img.width, H / img.height);
      var s = cover * state.zoom;
      var sw = img.width * s, sh = img.height * s;
      var maxOffX = Math.max(0, (sw - W) / 2);
      var maxOffY = Math.max(0, (sh - H) / 2);
      var offX = clamp(state.panX / 100 * (W * 0.5), -maxOffX, maxOffX);
      var offY = clamp(state.panY / 100 * (H * 0.5), -maxOffY, maxOffY);

      // 사진이 프레임 밖으로 비지 않도록 실제 이동값을 슬라이더에 되돌려 반영
      var realPanX = Math.round(clamp(offX / (W * 0.5) * 100, -100, 100));
      var realPanY = Math.round(clamp(offY / (H * 0.5) * 100, -100, 100));
      if (realPanX !== state.panX) { state.panX = realPanX; els.panX.value = realPanX; els.panXOut.textContent = String(realPanX); }
      if (realPanY !== state.panY) { state.panY = realPanY; els.panY.value = realPanY; els.panYOut.textContent = String(realPanY); }

      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(img, (W - sw) / 2 + offX, (H - sh) / 2 + offY, sw, sh);

      if (state.brightness !== 0 || state.contrast !== 0 || state.bgTone === 'white') {
        applyPixelAdjustments(ctx, W, H);
      }
    }

    drawGuides(W, H);
    updateSpecText();
    scheduleMeasure();
  }

  // ---------------------------------------------------------------- 픽셀 보정
  function applyPixelAdjustments(ctx, W, H) {
    var imgData = ctx.getImageData(0, 0, W, H);
    var data = imgData.data;

    if (state.brightness !== 0 || state.contrast !== 0) {
      var fb = 1 + state.brightness / 100;
      var fc = 1 + state.contrast / 100;
      for (var i = 0; i < data.length; i += 4) {
        data[i]     = ((data[i]     * fb - 127.5) * fc) + 127.5;
        data[i + 1] = ((data[i + 1] * fb - 127.5) * fc) + 127.5;
        data[i + 2] = ((data[i + 2] * fb - 127.5) * fc) + 127.5;
      }
    }

    if (state.bgTone === 'white') {
      whitenBackground(data, W, H);
    }

    ctx.putImageData(imgData, 0, 0);
  }

  function patchAvg(data, W, x0, y0, pw, ph) {
    var r = 0, g = 0, b = 0, n = 0;
    for (var y = y0; y < y0 + ph; y++) {
      for (var x = x0; x < x0 + pw; x++) {
        var i = (y * W + x) * 4;
        r += data[i]; g += data[i + 1]; b += data[i + 2]; n++;
      }
    }
    return [r / n, g / n, b / n];
  }

  // 테두리와 이어진 배경만 골라 밝은 흰색 톤으로 정리
  // 1) 위·아래 모서리 4곳의 평균색으로 배경 그라데이션 모델을 만들고
  // 2) 모델색과 가까운 픽셀 중 테두리에서 이어진 영역만 플러드 필로 고른 뒤
  // 3) 흰색 톤으로 바꾼다. (얼굴·머리카락·옷처럼 색이 다른 영역은 제외)
  function whitenBackground(data, W, H) {
    var n = W * H;
    var pw = Math.max(4, Math.round(W * 0.05));
    var ph = Math.max(4, Math.round(H * 0.04));
    var TL = patchAvg(data, W, 0, 0, pw, ph);
    var TRp = patchAvg(data, W, W - pw, 0, pw, ph);
    var BL = patchAvg(data, W, 0, H - ph, pw, ph);
    var BR = patchAvg(data, W, W - pw, H - ph, pw, ph);

    function dist3(a, b) {
      var x1 = a[0] - b[0], x2 = a[1] - b[1], x3 = a[2] - b[2];
      return Math.sqrt(x1 * x1 + x2 * x2 + x3 * x3);
    }

    // 아래 모서리가 옷처럼 다른 색이면 위 모서리만으로 모델을 만든다
    var useBottom = dist3(BL, TL) < 80 && dist3(BR, TRp) < 80;
    var denX = W > 1 ? (W - 1) : 1;
    var denY = H > 1 ? (H - 1) : 1;
    var TOL = 44;   // 모델 배경색과의 최대 색 거리

    var mask = new Uint8Array(n);
    var queue = new Int32Array(n);
    var qh = 0, qt = 0;
    var x, y, idx, i4, t, u;

    function modelDistAt(sx, sy, r, g, b) {
      t = sx / denX;
      u = useBottom ? (sy / denY) : 0;
      var r00 = TL[0] + (TRp[0] - TL[0]) * t, r01 = BL[0] + (BR[0] - BL[0]) * t;
      var g00 = TL[1] + (TRp[1] - TL[1]) * t, g01 = BL[1] + (BR[1] - BL[1]) * t;
      var b00 = TL[2] + (TRp[2] - TL[2]) * t, b01 = BL[2] + (BR[2] - BL[2]) * t;
      var mr = r00 + (r01 - r00) * u;
      var mg = g00 + (g01 - g00) * u;
      var mb = b00 + (b01 - b00) * u;
      var d1 = r - mr, d2 = g - mg, d3 = b - mb;
      return Math.sqrt(d1 * d1 + d2 * d2 + d3 * d3);
    }

    function isBgLike(sx, sy, r, g, b) {
      if (modelDistAt(sx, sy, r, g, b) <= TOL) return true;
      // 모델색과 조금 달라도 밝고 채도가 낮은 중성색이면 배경(조명 번짐·비네팅)으로 본다
      var mn = r < g ? (r < b ? r : b) : (g < b ? g : b);
      var mx = r > g ? (r > b ? r : b) : (g > b ? g : b);
      return mn >= 175 && (mx - mn) <= 42;
    }

    function seed(sx, sy) {
      var si = sy * W + sx;
      if (mask[si]) return;
      var s4 = si * 4;
      if (isBgLike(sx, sy, data[s4], data[s4 + 1], data[s4 + 2])) {
        mask[si] = 1;
        queue[qt++] = si;
      }
    }

    for (x = 0; x < W; x++) seed(x, 0);
    for (y = 0; y < H; y++) { seed(0, y); seed(W - 1, y); }
    if (useBottom) {
      for (x = 0; x < W; x++) seed(x, H - 1);
    } else {
      for (x = 0; x < W; x += 2) seed(x, H - 1);
    }

    while (qh < qt) {
      idx = queue[qh++];
      var px = idx % W, py = (idx / W) | 0;
      for (var dir = 0; dir < 4; dir++) {
        var nx = px + (dir === 0 ? -1 : (dir === 1 ? 1 : 0));
        var ny = py + (dir === 2 ? -1 : (dir === 3 ? 1 : 0));
        if (nx < 0 || nx >= W || ny < 0 || ny >= H) continue;
        var nIdx = ny * W + nx;
        if (mask[nIdx]) continue;
        var n4 = nIdx * 4;
        if (isBgLike(nx, ny, data[n4], data[n4 + 1], data[n4 + 2])) {
          mask[nIdx] = 1;
          queue[qt++] = nIdx;
        }
      }
    }

    // 흰색 톤으로 합성
    var WR = 250, WG = 251, WB = 253;
    var orig = new Uint8ClampedArray(data);   // 원본(보정 전) 픽셀 보관
    var solved = new Uint8Array(mask);         // 배경 또는 이미 정리한 테두리

    // 경계 정리: 배경에 맞닿은 안티에일리어싱 테두리(최대 5px 띠)에서
    // '예전 배경색이 섞인 비율'만큼을 흰색으로 바꿔 회색 테두리(헤일로)를 없앤다
    var BAND = 5;
    for (var pass = 0; pass < BAND; pass++) {
      var touched = [];
      for (y = 1; y < H - 1; y++) {
        for (x = 1; x < W - 1; x++) {
          idx = y * W + x;
          if (solved[idx]) continue;
          var nIdxF = -1, stepF = 0;
          if (solved[idx - 1]) { nIdxF = idx - 1; stepF = 1; }
          else if (solved[idx + 1]) { nIdxF = idx + 1; stepF = -1; }
          else if (solved[idx - W]) { nIdxF = idx - W; stepF = W; }
          else if (solved[idx + W]) { nIdxF = idx + W; stepF = -W; }
          if (nIdxF < 0) continue;

          // 안쪽(전경) 색 찾기: solved 영역을 벗어날 때까지 같은 방향으로 이동
          var fgIdx = idx + stepF, hops = 0;
          while (fgIdx >= 0 && fgIdx < n && solved[fgIdx] && hops < 6) { fgIdx += stepF; hops++; }
          if (fgIdx < 0 || fgIdx >= n || solved[fgIdx]) continue;
          if ((stepF === 1 || stepF === -1) && (((fgIdx / W) | 0) !== y)) continue;

          i4 = idx * 4;
          var m4 = nIdxF * 4, f4 = fgIdx * 4;
          var bgR = orig[m4], bgG = orig[m4 + 1], bgB = orig[m4 + 2];
          var vR = orig[f4] - bgR, vG = orig[f4 + 1] - bgG, vB = orig[f4 + 2] - bgB;
          var len2 = vR * vR + vG * vG + vB * vB;
          if (len2 < 900) continue; // 앞쪽 색이 배경과 너무 비슷하면 건너뜀
          var a = ((orig[i4] - bgR) * vR + (orig[i4 + 1] - bgG) * vG + (orig[i4 + 2] - bgB) * vB) / len2;
          a = a < 0 ? 0 : (a > 1 ? 1 : a);
          var bgFrac = 1 - a;
          touched.push(idx);
          if (bgFrac <= 0.03) continue; // 이미 전경색 → 더 안쪽은 건드리지 않는다
          data[i4]     = orig[i4]     + (WR - bgR) * bgFrac;
          data[i4 + 1] = orig[i4 + 1] + (WG - bgG) * bgFrac;
          data[i4 + 2] = orig[i4 + 2] + (WB - bgB) * bgFrac;
        }
      }
      if (touched.length === 0) break;
      for (var k2 = 0; k2 < touched.length; k2++) solved[touched[k2]] = 1;
    }

    for (y = 0; y < H; y++) {
      for (x = 0; x < W; x++) {
        idx = y * W + x;
        if (!mask[idx]) continue;
        i4 = idx * 4;
        data[i4] = WR;
        data[i4 + 1] = WG;
        data[i4 + 2] = WB;
      }
    }
  }

  // ---------------------------------------------------------------- 가이드선 오버레이
  function roundRect(g, x, y, w, h, r) {
    g.beginPath();
    g.moveTo(x + r, y);
    g.arcTo(x + w, y, x + w, y + h, r);
    g.arcTo(x + w, y + h, x, y + h, r);
    g.arcTo(x, y + h, x, y, r);
    g.arcTo(x, y, x + w, y, r);
    g.closePath();
  }

  function drawGuides(W, H) {
    var g = els.guide.getContext('2d', { willReadFrequently: true });
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, W, H);
    if (!state.showGuides || !state.source) return;

    var lw = Math.max(1.5, W / 210);
    var fs = Math.max(11, Math.round(W / 30));
    g.lineWidth = lw;

    // 정수리 가이드 (노랑)
    var crownY = Math.round(H * P.guides.crownY) + 0.5;
    g.strokeStyle = '#f59e0b';
    g.setLineDash([lw * 3.2, lw * 2.4]);
    g.beginPath(); g.moveTo(0, crownY); g.lineTo(W, crownY); g.stroke();

    // 눈높이 가이드 (파랑)
    var eyeY = Math.round(H * P.guides.eyeY) + 0.5;
    g.strokeStyle = '#0ea5d9';
    g.beginPath(); g.moveTo(0, eyeY); g.lineTo(W, eyeY); g.stroke();

    // 세로 중심선
    g.strokeStyle = 'rgba(74, 91, 216, 0.55)';
    g.setLineDash([lw * 2, lw * 3.2]);
    var cxv = Math.round(W / 2) + 0.5;
    g.beginPath(); g.moveTo(cxv, 0); g.lineTo(cxv, H); g.stroke();
    g.setLineDash([]);

    // 라벨
    g.font = '700 ' + fs + 'px "Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans KR", sans-serif';
    g.textBaseline = 'middle';

    function label(text, lineY, color) {
      var padX = Math.round(fs * 0.5);
      var boxH = Math.round(fs * 1.55);
      var tw = g.measureText(text).width;
      var bx = 6;
      var by = lineY - boxH - 2;
      if (by < 2) by = lineY + 2;
      roundRect(g, bx, by, tw + padX * 2, boxH, 5);
      g.fillStyle = color;
      g.fill();
      g.fillStyle = '#ffffff';
      g.fillText(text, bx + padX, by + boxH / 2 + 0.5);
    }
    label('정수리 위치', crownY, '#e08a06');
    label('눈높이', eyeY, '#0b8fc0');
  }

  // ---------------------------------------------------------------- 규격·수치 표시
  function updateSpecText() {
    var d = current;
    els.outRes.textContent = d.w + ' × ' + d.h + ' px';
    els.outCm.textContent = fmtCm(d.cmW) + ' × ' + fmtCm(d.cmH) + ' cm (300dpi 기준)';
    els.zoomOut.textContent = Math.round(state.zoom * 100) + '%';
    els.brightOut.textContent = (state.brightness > 0 ? '+' : '') + state.brightness;
    els.contrastOut.textContent = (state.contrast > 0 ? '+' : '') + state.contrast;
    els.panXOut.textContent = String(state.panX);
    els.panYOut.textContent = String(state.panY);
    if (state.presetId === 'custom') {
      els.customHint.textContent = '300dpi 기준 약 ' + fmtCm(d.cmW) + ' × ' + fmtCm(d.cmH) + ' cm';
    }
  }

  // ---------------------------------------------------------------- 용량 측정·자동 품질
  function canvasToBlob(canvas, type, quality) {
    return new Promise(function (resolve, reject) {
      canvas.toBlob(function (blob) {
        if (blob) resolve(blob); else reject(new Error('인코딩 실패'));
      }, type, quality);
    });
  }

  function encodeJpeg(canvas, limitKB) {
    var J = P.jpeg;
    if (!limitKB) {
      return canvasToBlob(canvas, 'image/jpeg', J.defaultQuality).then(function (blob) {
        return { blob: blob, bytes: blob.size, quality: J.defaultQuality, over: false };
      });
    }
    var maxBytes = limitKB * 1024;
    return canvasToBlob(canvas, 'image/jpeg', J.maxQuality).then(function (top) {
      if (top.size <= maxBytes) {
        return { blob: top, bytes: top.size, quality: J.maxQuality, over: false };
      }
      return new Promise(function (resolve, reject) {
        var lo = J.minQuality, hi = J.maxQuality, iter = 0;
        function step() {
          if (iter++ >= 9) {
            canvasToBlob(canvas, 'image/jpeg', lo).then(function (lowBlob) {
              resolve({ blob: lowBlob, bytes: lowBlob.size, quality: lo, over: lowBlob.size > maxBytes });
            }, reject);
            return;
          }
          var mid = (lo + hi) / 2;
          canvasToBlob(canvas, 'image/jpeg', mid).then(function (blob) {
            if (blob.size <= maxBytes) lo = mid; else hi = mid;
            step();
          }, reject);
        }
        step();
      });
    });
  }

  function scheduleMeasure() {
    window.clearTimeout(measureTimer);
    measureTimer = window.setTimeout(measure, 140);
  }

  function measure() {
    var token = ++meta.token;
    if (!state.source) {
      meta.jpegBytes = 0; meta.pngBytes = 0; meta.over = false;
      els.outSize.textContent = '–';
      els.outQuality.textContent = '사진을 불러오면 계산돼요';
      if (state.limitKB) setBadge('neutral', state.limitKB + 'KB 이하 목표 · 사진을 불러오면 자동 맞춤');
      else setBadge('neutral', '용량 제한 없음');
      els.pngWarn.hidden = true;
      meta.measured++;
      return;
    }
    var canvas = els.canvas;
    var limitKB = state.limitKB;
    Promise.all([
      encodeJpeg(canvas, limitKB),
      canvasToBlob(canvas, 'image/png')
    ]).then(function (res) {
      if (token !== meta.token) return;
      var j = res[0], png = res[1];
      meta.jpegBytes = j.bytes;
      meta.jpegQuality = j.quality;
      meta.over = j.over;
      meta.pngBytes = png.size;

      els.outSize.textContent = fmtKB(j.bytes) + ' (JPG)';
      var qText = 'JPG 품질 ' + j.quality.toFixed(2);
      if (!limitKB) qText += ' · 기본';
      else if (j.over) qText += ' · 최대 감소로도 초과';
      else qText += ' · 자동 맞춤';
      els.outQuality.textContent = qText;

      if (!limitKB) {
        setBadge('neutral', '용량 제한 없음');
        els.pngWarn.hidden = false;
        els.pngWarn.classList.remove('is-warn');
        els.pngWarn.textContent = 'PNG(무손실)로 저장하면 약 ' + fmtKB(png.size) + '예요.';
      } else if (j.over) {
        setBadge('over', limitKB + 'KB 이하 초과 · 최소 ' + fmtKB(j.bytes));
        els.pngWarn.hidden = false;
        els.pngWarn.classList.add('is-warn');
        els.pngWarn.textContent = '품질을 최소(0.10)까지 낮춰도 ' + limitKB + 'KB를 넘어요. 사진을 조금 더 단순하게(배경 정리 등) 하거나 직접 입력에서 픽셀을 줄여 보세요.';
      } else {
        setBadge('ok', limitKB + 'KB 이하 충족');
        els.pngWarn.hidden = false;
        els.pngWarn.classList.add('is-warn');
        els.pngWarn.textContent = 'PNG는 품질 조절이 없어 용량 제한이 적용되지 않아요(현재 PNG 약 ' + fmtKB(png.size) + '). 용량 제한이 필요하면 JPG로 저장하세요.';
      }
      meta.measured++;
    }).catch(function () {
      if (token !== meta.token) return;
      els.outQuality.textContent = '용량을 계산하지 못했어요';
    });
  }

  function setBadge(kind, text) {
    els.limitBadge.className = 'badge ' + kind;
    els.limitBadge.textContent = text;
  }

  // ---------------------------------------------------------------- 사진 불러오기
  function showLoadMsg(text) {
    els.loadMsg.textContent = text;
    els.loadMsg.hidden = false;
  }
  function hideLoadMsg() {
    els.loadMsg.hidden = true;
    els.loadMsg.textContent = '';
  }
  function showCustomMsg(text) {
    if (!text) { els.customMsg.hidden = true; els.customMsg.textContent = ''; return; }
    els.customMsg.textContent = text;
    els.customMsg.hidden = false;
  }

  function setSource(sourceCanvas, name) {
    state.source = sourceCanvas;
    state.sourceName = name;
    state.zoom = 1;
    state.panX = 0; state.panY = 0;
    state.brightness = 0; state.contrast = 0;
    state.bgTone = 'keep';
    syncControls();

    els.fileName.textContent = '불러온 사진: ' + name + ' (' + sourceCanvas.width + ' × ' + sourceCanvas.height + ' px)';
    els.wrap.classList.add('has-photo');
    els.empty.hidden = true;
    els.downloadJpg.disabled = false;
    els.downloadPng.disabled = false;
    hideLoadMsg();
    render();
  }

  function loadFile(file) {
    hideLoadMsg();
    if (!file) return;
    var typeOk = /^image\/(jpeg|png|webp)$/i.test(file.type || '') || /\.(jpe?g|png|webp)$/i.test(file.name || '');
    if (!typeOk) {
      showLoadMsg('JPG, PNG, WEBP 이미지 파일만 불러올 수 있어요.');
      return;
    }
    if (file.size > 30 * 1024 * 1024) {
      showLoadMsg('사진 파일이 너무 커요. 30MB 이하 파일을 불러와 주세요.');
      return;
    }
    var url = URL.createObjectURL(file);
    var img = new Image();
    img.onload = function () {
      URL.revokeObjectURL(url);
      if (!img.naturalWidth || !img.naturalHeight) {
        showLoadMsg('이미지 크기를 읽지 못했어요. 다른 사진으로 시도해 주세요.');
        return;
      }
      var maxSide = 2400;
      var scale = Math.min(1, maxSide / Math.max(img.naturalWidth, img.naturalHeight));
      var c = document.createElement('canvas');
      c.width = Math.max(1, Math.round(img.naturalWidth * scale));
      c.height = Math.max(1, Math.round(img.naturalHeight * scale));
      var cx = c.getContext('2d');
      cx.imageSmoothingQuality = 'high';
      cx.drawImage(img, 0, 0, c.width, c.height);
      setSource(c, file.name);
    };
    img.onerror = function () {
      URL.revokeObjectURL(url);
      showLoadMsg('이미지를 열지 못했어요. 손상된 파일인지 확인해 주세요.');
    };
    img.src = url;
  }

  // ---------------------------------------------------------------- 컨트롤 동기화
  function syncControls() {
    els.zoom.value = Math.round(state.zoom * 100);
    els.panX.value = state.panX;
    els.panY.value = state.panY;
    els.brightness.value = state.brightness;
    els.contrast.value = state.contrast;

    bgBtns.forEach(function (b) {
      b.setAttribute('aria-checked', b.dataset.bg === state.bgTone ? 'true' : 'false');
    });
    limitBtns.forEach(function (b) {
      b.setAttribute('aria-checked', (+b.dataset.limit === state.limitKB) ? 'true' : 'false');
    });
    presetBtns.forEach(function (b) {
      b.setAttribute('aria-pressed', b.dataset.preset === state.presetId ? 'true' : 'false');
    });
    els.customBox.hidden = state.presetId !== 'custom';
    els.customW.value = state.customW;
    els.customH.value = state.customH;
  }

  // ---------------------------------------------------------------- 이벤트
  els.fileInput.addEventListener('change', function () {
    var f = els.fileInput.files && els.fileInput.files[0];
    loadFile(f);
    els.fileInput.value = '';
  });

  els.sampleBtn.addEventListener('click', function () {
    setSource(window.IDPhotoSample.makeSource(), '샘플 인물 (아바타)');
  });

  presetBtns.forEach(function (btn) {
    btn.addEventListener('click', function () {
      var id = btn.dataset.preset;
      state.presetId = id;
      presetBtns.forEach(function (b) {
        b.setAttribute('aria-pressed', b === btn ? 'true' : 'false');
      });
      els.customBox.hidden = id !== 'custom';
      showCustomMsg('');
      render();
    });
  });

  function applyCustomFromInputs(commit) {
    var rawW = parseInt(els.customW.value, 10);
    var rawH = parseInt(els.customH.value, 10);
    if (!isFinite(rawW) || !isFinite(rawH) || rawW <= 0 || rawH <= 0) {
      if (commit) showCustomMsg('가로·세로 픽셀을 숫자로 입력해 주세요. (100 ~ 1200 px)');
      return;
    }
    if (!commit) {
      if (rawW < P.minPx || rawW > P.maxPx || rawH < P.minPx || rawH > P.maxPx) return;
      showCustomMsg('');
      state.customW = rawW;
      state.customH = rawH;
      scheduleRender();
      return;
    }
    var cw = clamp(Math.round(rawW), P.minPx, P.maxPx);
    var ch = clamp(Math.round(rawH), P.minPx, P.maxPx);
    els.customW.value = cw;
    els.customH.value = ch;
    if (cw !== rawW || ch !== rawH) {
      showCustomMsg('직접 입력은 ' + P.minPx + '~' + P.maxPx + 'px 사이만 가능해요. ' + cw + ' × ' + ch + ' px로 맞췄어요.');
    } else {
      showCustomMsg('');
    }
    state.customW = cw;
    state.customH = ch;
    scheduleRender();
  }

  els.customW.addEventListener('input', function () { if (state.presetId === 'custom') applyCustomFromInputs(false); });
  els.customH.addEventListener('input', function () { if (state.presetId === 'custom') applyCustomFromInputs(false); });
  els.customW.addEventListener('change', function () { if (state.presetId === 'custom') applyCustomFromInputs(true); });
  els.customH.addEventListener('change', function () { if (state.presetId === 'custom') applyCustomFromInputs(true); });

  els.zoom.addEventListener('input', function () {
    state.zoom = clamp(parseInt(els.zoom.value, 10) || 100, 100, 400) / 100;
    updateSpecText();
    scheduleRender();
  });

  els.panX.addEventListener('input', function () {
    state.panX = clamp(parseInt(els.panX.value, 10) || 0, -100, 100);
    updateSpecText();
    scheduleRender();
  });
  els.panY.addEventListener('input', function () {
    state.panY = clamp(parseInt(els.panY.value, 10) || 0, -100, 100);
    updateSpecText();
    scheduleRender();
  });

  els.resetFraming.addEventListener('click', function () {
    state.zoom = 1; state.panX = 0; state.panY = 0;
    syncControls();
    render();
  });

  els.brightness.addEventListener('input', function () {
    state.brightness = clamp(parseInt(els.brightness.value, 10) || 0, -50, 50);
    updateSpecText();
    scheduleRender();
  });
  els.contrast.addEventListener('input', function () {
    state.contrast = clamp(parseInt(els.contrast.value, 10) || 0, -50, 50);
    updateSpecText();
    scheduleRender();
  });

  bgBtns.forEach(function (btn) {
    btn.addEventListener('click', function () {
      state.bgTone = btn.dataset.bg;
      bgBtns.forEach(function (b) {
        b.setAttribute('aria-checked', b === btn ? 'true' : 'false');
      });
      render();
    });
  });

  els.resetAdjust.addEventListener('click', function () {
    state.brightness = 0; state.contrast = 0; state.bgTone = 'keep';
    syncControls();
    render();
  });

  limitBtns.forEach(function (btn) {
    btn.addEventListener('click', function () {
      state.limitKB = parseInt(btn.dataset.limit, 10) || 0;
      limitBtns.forEach(function (b) {
        b.setAttribute('aria-checked', b === btn ? 'true' : 'false');
      });
      scheduleMeasure();
    });
  });

  els.guideToggle.addEventListener('change', function () {
    state.showGuides = !!els.guideToggle.checked;
    drawGuides(current.w, current.h);
  });

  // ---- 끌어서 위치 이동 (마우스·터치·펜 공통) ----
  function onPointerDown(e) {
    if (!state.source) return;
    if (e.button !== undefined && e.button !== 0) return;
    drag = { x: e.clientX, y: e.clientY, panX: state.panX, panY: state.panY, id: e.pointerId };
    try { els.wrap.setPointerCapture(e.pointerId); } catch (err) { /* 무시 */ }
    els.wrap.classList.add('dragging');
    e.preventDefault();
  }

  function onPointerMove(e) {
    if (!drag || e.pointerId !== drag.id) return;
    var rect = els.canvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    var W = current.w, H = current.h;
    var dxCanvas = (e.clientX - drag.x) * (W / rect.width);
    var dyCanvas = (e.clientY - drag.y) * (H / rect.height);
    state.panX = Math.round(clamp(drag.panX + dxCanvas * 200 / W, -100, 100));
    state.panY = Math.round(clamp(drag.panY + dyCanvas * 200 / H, -100, 100));
    els.panX.value = state.panX;
    els.panY.value = state.panY;
    els.panXOut.textContent = String(state.panX);
    els.panYOut.textContent = String(state.panY);
    scheduleRender();
  }

  function endDrag(e) {
    if (!drag) return;
    if (e && e.pointerId !== undefined && e.pointerId !== drag.id) return;
    drag = null;
    els.wrap.classList.remove('dragging');
  }

  els.wrap.addEventListener('pointerdown', onPointerDown);
  els.wrap.addEventListener('pointermove', onPointerMove);
  els.wrap.addEventListener('pointerup', endDrag);
  els.wrap.addEventListener('pointercancel', endDrag);
  els.wrap.addEventListener('lostpointercapture', endDrag);

  // ---------------------------------------------------------------- 다운로드
  function triggerDownload(blob, filename) {
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    window.setTimeout(function () {
      URL.revokeObjectURL(url);
      if (a.parentNode) a.parentNode.removeChild(a);
    }, 2000);
    lastDownload = { filename: filename, bytes: blob.size, at: Date.now() };
  }

  function download(format) {
    if (!state.source) return;
    render(); // 저장 직전 최신 상태로 한 번 더 그림
    var d = current;
    var base = '증명사진_' + d.short + '_' + d.w + 'x' + d.h;
    var p;
    if (format === 'jpg') {
      p = encodeJpeg(els.canvas, state.limitKB).then(function (j) {
        triggerDownload(j.blob, base + '.jpg');
        if (state.limitKB && !j.over) {
          els.downloadNote.textContent = 'JPG로 저장했어요 · ' + fmtKB(j.bytes) + ' (품질 ' + j.quality.toFixed(2) + ', ' + state.limitKB + 'KB 이하 맞춤)';
        } else {
          els.downloadNote.textContent = 'JPG로 저장했어요 · ' + fmtKB(j.bytes) + ' (품질 ' + j.quality.toFixed(2) + ')';
        }
      });
    } else {
      p = canvasToBlob(els.canvas, 'image/png').then(function (blob) {
        triggerDownload(blob, base + '.png');
        els.downloadNote.textContent = 'PNG로 저장했어요 · ' + fmtKB(blob.size) + ' (무손실, 용량 제한 미적용)';
      });
    }
    p.catch(function () {
      showLoadMsg('저장하는 중 문제가 생겼어요. 다시 시도해 주세요.');
    });
  }

  els.downloadJpg.addEventListener('click', function () { download('jpg'); });
  els.downloadPng.addEventListener('click', function () { download('png'); });

  // ---------------------------------------------------------------- 시작
  syncControls();
  render();

  // 테스트·디버그용 읽기 전용 핸들
  window.IDPhotoTool = {
    state: state,
    get current() { return current; },
    get meta() { return meta; },
    get lastDownload() { return lastDownload; }
  };
})();
