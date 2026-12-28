/* ==========================================================================
   샘플 인물(아바타) 이미지 생성기
   외부 이미지 파일 없이 HTML5 Canvas로 900×1200 인물 일러스트를 그린다.
   (규격·자르기·보정·용량 기능을 눌러 보며 바로 체험하기 위한 샘플)
   ========================================================================== */
(function () {
  'use strict';

  function ellipse(g, x, y, rx, ry, rot) {
    g.beginPath();
    g.ellipse(x, y, rx, ry, rot || 0, 0, Math.PI * 2);
  }

  function drawBackground(g, W, H) {
    var grad = g.createLinearGradient(0, 0, 0, H);
    grad.addColorStop(0, '#bfcbdc');
    grad.addColorStop(0.55, '#d3ddea');
    grad.addColorStop(1, '#e1e8f1');
    g.fillStyle = grad;
    g.fillRect(0, 0, W, H);

    // 머리 뒤 은은한 조명
    var glow = g.createRadialGradient(W / 2, H * 0.36, 30, W / 2, H * 0.4, W * 0.72);
    glow.addColorStop(0, 'rgba(255,255,255,0.5)');
    glow.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = glow;
    g.fillRect(0, 0, W, H);

    // 가장자리 비네팅
    var vig = g.createRadialGradient(W / 2, H * 0.42, W * 0.36, W / 2, H * 0.42, W * 0.85);
    vig.addColorStop(0, 'rgba(110,130,165,0)');
    vig.addColorStop(1, 'rgba(110,130,165,0.18)');
    g.fillStyle = vig;
    g.fillRect(0, 0, W, H);
  }

  function drawPerson(g, W, H) {
    var cx = W / 2;

    // ---- 정장 어깨 ----
    var suit = g.createLinearGradient(0, 960, 0, H);
    suit.addColorStop(0, '#36465f');
    suit.addColorStop(1, '#222e43');
    g.fillStyle = suit;
    g.beginPath();
    g.moveTo(48, H + 10);
    g.bezierCurveTo(96, 1084, 244, 1010, 356, 966);
    g.lineTo(544, 966);
    g.bezierCurveTo(656, 1010, 804, 1084, 852, H + 10);
    g.closePath();
    g.fill();

    // ---- 목 ----
    var neck = g.createLinearGradient(0, 850, 0, 1010);
    neck.addColorStop(0, '#cf9a6c');
    neck.addColorStop(1, '#e3b587');
    g.fillStyle = neck;
    g.beginPath();
    g.moveTo(392, 840);
    g.lineTo(392, 960);
    g.quadraticCurveTo(cx, 1012, 508, 960);
    g.lineTo(508, 840);
    g.closePath();
    g.fill();

    // ---- 셔츠 V ----
    g.fillStyle = '#f5f6f9';
    g.beginPath();
    g.moveTo(366, 958);
    g.lineTo(cx, 1132);
    g.lineTo(534, 958);
    g.closePath();
    g.fill();

    // ---- 라펠 ----
    g.fillStyle = '#2a3950';
    g.beginPath();
    g.moveTo(366, 958);
    g.lineTo(424, 992);
    g.lineTo(452, 1122);
    g.lineTo(392, 1046);
    g.closePath();
    g.fill();
    g.beginPath();
    g.moveTo(534, 958);
    g.lineTo(476, 992);
    g.lineTo(448, 1122);
    g.lineTo(508, 1046);
    g.closePath();
    g.fill();

    // ---- 셔츠 깃 ----
    g.fillStyle = '#ffffff';
    g.beginPath();
    g.moveTo(384, 952);
    g.lineTo(cx, 1044);
    g.lineTo(424, 976);
    g.closePath();
    g.fill();
    g.beginPath();
    g.moveTo(516, 952);
    g.lineTo(cx, 1044);
    g.lineTo(476, 976);
    g.closePath();
    g.fill();

    // ---- 옷깃 그림자 ----
    g.strokeStyle = 'rgba(15,22,35,0.22)';
    g.lineWidth = 4;
    g.beginPath();
    g.moveTo(368, 958);
    g.lineTo(cx, 1128);
    g.lineTo(532, 958);
    g.stroke();

    // ---- 귀 ----
    g.fillStyle = '#dca97c';
    ellipse(g, cx - 198, 650, 34, 62, -0.05);
    g.fill();
    ellipse(g, cx + 198, 650, 34, 62, 0.05);
    g.fill();
    g.fillStyle = 'rgba(170,110,75,0.35)';
    ellipse(g, cx - 200, 655, 14, 30, -0.05);
    g.fill();
    ellipse(g, cx + 200, 655, 14, 30, 0.05);
    g.fill();

    // ---- 얼굴 ----
    var face = g.createRadialGradient(cx - 70, 500, 40, cx, 660, 400);
    face.addColorStop(0, '#f8d6b4');
    face.addColorStop(0.72, '#efc59c');
    face.addColorStop(1, '#dfae83');
    g.fillStyle = face;
    ellipse(g, cx, 640, 198, 352, 0);
    g.fill();

    // 턱선 음영
    var jaw = g.createLinearGradient(0, 800, 0, 1004);
    jaw.addColorStop(0, 'rgba(155,95,60,0)');
    jaw.addColorStop(1, 'rgba(155,95,60,0.18)');
    g.fillStyle = jaw;
    ellipse(g, cx, 640, 198, 352, 0);
    g.fill();

    // ---- 머리카락 ----
    var hair = g.createLinearGradient(0, 80, 0, 600);
    hair.addColorStop(0, '#3a2e25');
    hair.addColorStop(1, '#211913');
    g.fillStyle = hair;
    g.beginPath();
    g.moveTo(cx - 208, 600);
    g.bezierCurveTo(cx - 226, 400, cx - 186, 130, cx, 98);
    g.bezierCurveTo(cx + 186, 130, cx + 226, 400, cx + 208, 600);
    g.bezierCurveTo(cx + 192, 470, cx + 158, 352, cx + 52, 306);
    g.bezierCurveTo(cx - 20, 286, cx - 118, 316, cx - 154, 424);
    g.bezierCurveTo(cx - 176, 482, cx - 196, 540, cx - 208, 600);
    g.closePath();
    g.fill();

    // 머리 윤기
    g.fillStyle = 'rgba(255,255,255,0.07)';
    ellipse(g, cx - 66, 200, 110, 40, -0.28);
    g.fill();

    // 앞머리 결
    g.strokeStyle = 'rgba(255,255,255,0.06)';
    g.lineWidth = 8;
    g.lineCap = 'round';
    g.beginPath();
    g.moveTo(cx - 120, 190);
    g.quadraticCurveTo(cx - 40, 150, cx + 70, 190);
    g.stroke();
    g.beginPath();
    g.moveTo(cx - 150, 300);
    g.quadraticCurveTo(cx - 40, 250, cx + 120, 270);
    g.stroke();

    // ---- 볼 홍조 ----
    g.save();
    var blushL = g.createRadialGradient(cx - 126, 706, 6, cx - 126, 706, 74);
    blushL.addColorStop(0, 'rgba(238,128,108,0.26)');
    blushL.addColorStop(1, 'rgba(238,128,108,0)');
    g.fillStyle = blushL;
    g.fillRect(cx - 210, 630, 170, 150);
    var blushR = g.createRadialGradient(cx + 126, 706, 6, cx + 126, 706, 74);
    blushR.addColorStop(0, 'rgba(238,128,108,0.26)');
    blushR.addColorStop(1, 'rgba(238,128,108,0)');
    g.fillStyle = blushR;
    g.fillRect(cx + 40, 630, 170, 150);
    g.restore();

    // ---- 눈썹 ----
    g.strokeStyle = '#2c221b';
    g.lineWidth = 17;
    g.lineCap = 'round';
    g.beginPath();
    g.moveTo(cx - 142, 512);
    g.quadraticCurveTo(cx - 88, 482, cx - 30, 500);
    g.stroke();
    g.beginPath();
    g.moveTo(cx + 142, 512);
    g.quadraticCurveTo(cx + 88, 482, cx + 30, 500);
    g.stroke();

    // ---- 눈 ----
    function eye(ex) {
      g.fillStyle = '#ffffff';
      ellipse(g, ex, 562, 50, 25, 0);
      g.fill();
      g.fillStyle = '#3d2c20';
      ellipse(g, ex, 561, 22, 22, 0);
      g.fill();
      g.fillStyle = '#150f0b';
      ellipse(g, ex, 561, 11, 11, 0);
      g.fill();
      g.fillStyle = '#ffffff';
      ellipse(g, ex - 7, 553, 6, 6, 0);
      g.fill();
      // 윗 눈꺼풀 선
      g.strokeStyle = '#2c221b';
      g.lineWidth = 7;
      g.beginPath();
      g.moveTo(ex - 52, 560);
      g.quadraticCurveTo(ex, 532, ex + 52, 560);
      g.stroke();
    }
    eye(cx - 80);
    eye(cx + 80);

    // ---- 코 ----
    g.strokeStyle = 'rgba(150,95,62,0.6)';
    g.lineWidth = 8;
    g.lineCap = 'round';
    g.beginPath();
    g.moveTo(cx, 588);
    g.quadraticCurveTo(cx - 12, 668, cx - 22, 700);
    g.quadraticCurveTo(cx - 4, 716, cx + 16, 706);
    g.stroke();
    g.fillStyle = 'rgba(120,70,45,0.5)';
    ellipse(g, cx - 14, 710, 6, 4, 0);
    g.fill();
    ellipse(g, cx + 16, 710, 6, 4, 0);
    g.fill();

    // ---- 입 ----
    g.strokeStyle = '#b25a50';
    g.lineWidth = 13;
    g.lineCap = 'round';
    g.beginPath();
    g.moveTo(cx - 74, 792);
    g.quadraticCurveTo(cx, 842, cx + 74, 792);
    g.stroke();
    g.strokeStyle = 'rgba(190,105,95,0.45)';
    g.lineWidth = 8;
    g.beginPath();
    g.moveTo(cx - 34, 824);
    g.quadraticCurveTo(cx, 842, cx + 34, 824);
    g.stroke();
  }

  function makeSource() {
    var W = 900, H = 1200;
    var c = document.createElement('canvas');
    c.width = W;
    c.height = H;
    var g = c.getContext('2d');
    drawBackground(g, W, H);
    drawPerson(g, W, H);
    return c;
  }

  window.IDPhotoSample = {
    makeSource: makeSource,
    width: 900,
    height: 1200
  };
})();
