/* ==========================================================================
   patch-result-card.js · AGKUN 사주·일진 결과 카드 저장/공유
   --------------------------------------------------------------------------
   대상: https://kddo32453245-source.github.io/saju/  (단일 index.html)
   방식: 외부 라이브러리·CDN 없음(html2canvas 미사용). 순수 Canvas 2D로 직접 그림.
         폰트도 외부 요청 없이 시스템 폰트 스택만 사용.
   의존: 기존 앱이 이미 렌더한 DOM만 읽음
         (#birthLabel, #pillars, #elBars, #iljin, #todayLabel, #dmLine, #toast,
          localStorage 'agkun-saju-birth-v1'). 기존 스크립트는 클로저라 내부
         변수에 접근하지 않고, 화면에 그려진 결과에서 값을 가져온다.
         → 기존 계산 로직은 한 줄도 건드리지 않음.
   동작: "결과 카드 저장" 클릭 → 결과 DOM 수집 → 1080x1350 canvas 렌더
         → 모바일(파일 공유 지원)이면 공유 시트, 미지원이면 PNG 다운로드.
   개인정보: 이름은 카드에 넣지 않음. 생년월일은 "1990.05.20 10:00 출생" 형태의
         입력값까지만 표기. 시각을 모르면 "시각 모름" 표기. 서버 전송 없음.
   ========================================================================== */
(function () {
  'use strict';

  /* ---------- 설정 ---------- */
  var W = 1080, H = 1350;
  var SAJU_URL = 'kddo32453245-source.github.io/saju/';
  var FONT_FAMILY = '"Noto Sans KR", "Apple SD Gothic Neo", "Malgun Gothic", system-ui, sans-serif';
  var FONT_SERIF = '"Nanum Myeongjo", "Noto Serif KR", "Songti SC", serif';
  var NAVY_TOP = '#0E1626', NAVY_BOTTOM = '#131E33', NAVY_CARD = '#1B2942';
  var GOLD = '#C9A227', GOLD_SOFT = '#D9B25F', INK = '#F5F0E6', MUTED = '#A9B0C2';
  var LINE = 'rgba(201,162,39,0.35)';

  var EL_COLOR = { '목': '#48C98A', '화': '#F07167', '토': '#E0AE55', '금': '#AAB3C0', '수': '#78A8FF' };
  var EL_ORDER = ['목', '화', '토', '금', '수'];
  var BTN_IDLE = '결과 카드 저장', BTN_BUSY = '카드 만드는 중…';

  /* ---------- 작은 도구 ---------- */
  function $(id) { return document.getElementById(id); }
  function text(el) { return el ? (el.textContent || '').replace(/\s+/g, ' ').trim() : ''; }
  function pad2(n) { n = parseInt(n, 10); return isNaN(n) ? '00' : (n < 10 ? '0' + n : '' + n); }

  var toastTimer = null;
  function showToast(msg) {
    var t = $('toast');
    if (!t) { return; }
    t.textContent = msg;
    t.classList.add('on');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.classList.remove('on'); }, 2000);
  }

  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  /* 긴 문장을 maxWidth 안에 줄바꿈. 최대 maxLines줄, 넘치면 … */
  function wrapText(ctx, str, maxWidth, maxLines) {
    var chars = String(str || '').split('');
    var lines = [], line = '', i, test;
    for (i = 0; i < chars.length; i++) {
      test = line + chars[i];
      if (ctx.measureText(test).width > maxWidth && line) { lines.push(line); line = chars[i]; }
      else { line = test; }
    }
    if (line) { lines.push(line); }
    if (lines.length > maxLines) { lines = lines.slice(0, maxLines); lines[maxLines - 1] += ' …'; }
    return lines;
  }

  /* 한 줄 텍스트를 maxWidth에 맞추기: 폰트를 줄이고, 그래도 넘치면 말줄임 */
  function fitText(ctx, str, maxWidth, size, weight, minSize) {
    var s = size, w;
    minSize = minSize || 15;
    str = String(str || '');
    while (s >= minSize) {
      ctx.font = weight + ' ' + s + 'px ' + FONT_FAMILY;
      w = ctx.measureText(str).width;
      if (w <= maxWidth) { return { text: str, size: s }; }
      s -= 1;
    }
    ctx.font = weight + ' ' + minSize + 'px ' + FONT_FAMILY;
    var out = str;
    while (out.length > 1 && ctx.measureText(out + '…').width > maxWidth) { out = out.slice(0, -1); }
    return { text: out + '…', size: minSize };
  }

  /* 한 줄 안에 들어가는 완전한 문장만 최대 n개 골라낸다(중간에서 자르지 않음) */
  function sentenceLines(ctx, str, maxWidth, n) {
    var re = /[^.!?]+[.!?]+/g, m, out = [], i = 0;
    while ((m = re.exec(str)) && i < n) {
      var s = m[0].replace(/\s+$/, '');
      if (ctx.measureText(s).width > maxWidth) { break; }
      out.push(s); i++;
    }
    if (!out.length) { out = wrapText(ctx, str, maxWidth, n); }
    return out;
  }

  /* ---------- 1) 화면 DOM에서 결과 데이터 수집 ---------- */
  function collectData() {
    var now = new Date();
    var data = {
      dateLabel: now.getFullYear() + '.' + pad2(now.getMonth() + 1) + '.' + pad2(now.getDate()),
      birthLine: '', pillars: [], dmLine: '',
      elements: [], iljin: null, lucky: [], oneLine: ''
    };

    /* 생년월일시: #birthLabel은 "1990.5.20 10:00" 또는 "1990.5.20 시각 모름" 형태 */
    var bl = text($('birthLabel'));
    var m = bl.match(/(\d{4})\.(\d{1,2})\.(\d{1,2})(?:\s+(\d{1,2}):(\d{1,2}))?/);
    if (m) {
      data.birthLine = m[1] + '.' + pad2(m[2]) + '.' + pad2(m[3]) +
        ((m[4] !== undefined) ? ' ' + pad2(m[4]) + ':' + pad2(m[5]) + ' 출생' : ' 출생 (시각 모름)');
    } else {
      /* 폴백: 브라우저에 저장된 생일(localStorage 'agkun-saju-birth-v1') */
      try {
        var raw = localStorage.getItem('agkun-saju-birth-v1');
        if (raw) {
          var b = JSON.parse(raw);
          data.birthLine = b.y + '.' + pad2(b.m) + '.' + pad2(b.d) +
            ((b.h !== null && b.h !== undefined) ? ' ' + pad2(b.h) + ':' + pad2(b.min || 0) + ' 출생' : ' 출생 (시각 모름)');
        }
      } catch (e) { /* 무시하고 빈 값으로 둠 */ }
    }

    /* 사주 원국: #pillars .pbox 4개(연·월·일·시). .han 2개(천간·지지), .kor, .phead */
    var boxes = document.querySelectorAll('#pillars .pbox');
    Array.prototype.forEach.call(boxes, function (box) {
      var hans = box.querySelectorAll('.han');
      var han = '';
      Array.prototype.forEach.call(hans, function (h) { han += text(h); });
      data.pillars.push({
        label: text(box.querySelector('.phead')),
        han: han || '??',
        kor: text(box.querySelector('.kor')),
        unknown: han.indexOf('?') >= 0
      });
    });

    data.dmLine = text($('dmLine'));

    /* 오행 분포: #elBars .elbar → .nm("목 木"), .num("3 · 38%") */
    var bars = document.querySelectorAll('#elBars .elbar');
    Array.prototype.forEach.call(bars, function (bar) {
      var nm = text(bar.querySelector('.nm')).charAt(0);
      var num = text(bar.querySelector('.num'));
      var hit = num.match(/(\d+)\s*·\s*(\d+)%/);
      data.elements.push({ el: nm, count: hit ? parseInt(hit[1], 10) : 0, pct: hit ? parseInt(hit[2], 10) : 0 });
    });
    data.elements.sort(function (a, b) { return EL_ORDER.indexOf(a.el) - EL_ORDER.indexOf(b.el); });

    /* 일진: .iljin .big(한자), .meta 2개(간지·오행 / 오늘의 결), .score b, .core(한 줄),
       .luck 3칸(행운 색·숫자·방향), #todayLabel(12.16 (화)), #tabs button.on(오늘/내일/모레) */
    var iljinEl = $('iljin');
    if (iljinEl) {
      var scoreEl = iljinEl.querySelector('.score b');
      var bigEl = iljinEl.querySelector('.iljin .big');
      var metaEls = iljinEl.querySelectorAll('.iljin .meta');
      var onTab = document.querySelector('#tabs button.on');
      var headEl = metaEls.length > 1 ? metaEls[1] : null;
      var headB = headEl ? headEl.querySelector('b') : null;
      var headMain = headB ? text(headB) : '';
      var headRest = '';
      if (headEl) {
        var clone = headEl.cloneNode(true);
        var bInClone = clone.querySelector('b');
        if (bInClone) { bInClone.parentNode.removeChild(bInClone); }
        headRest = text(clone);
      }
      data.iljin = {
        label: onTab ? text(onTab) : '오늘',
        date: text($('todayLabel')),
        han: bigEl ? text(bigEl) : '',
        meta: metaEls.length ? text(metaEls[0]) : '',
        head: [headMain, headRest].filter(Boolean).join(' · '),
        score: scoreEl ? text(scoreEl) : ''
      };

      /* .core는 "…날이에요. 아래 글자 정인은 …" 형태 → 첫 문장만 오늘의 한 줄로 */
      var core = text(iljinEl.querySelector('.core'));
      var first = core.split(/(?:요\.|다\.|요!|다!)/)[0];
      data.oneLine = first ? first.replace(/[요다]$/, '') + '요.' : core;
    }
    var luckEls = document.querySelectorAll('#iljin .luck > div');
    Array.prototype.forEach.call(luckEls, function (d) {
      data.lucky.push({ k: text(d.querySelector('.k')), v: text(d.querySelector('.v')) });
    });
    return data;
  }

  /* ---------- 2) 시스템 폰트 준비 ---------- */
  function fontsReady() {
    if (!document.fonts || !document.fonts.ready) { return Promise.resolve(); }
    var timeout = new Promise(function (res) { setTimeout(res, 800); });
    return Promise.race([document.fonts.ready.catch(function () {}), timeout]);
  }

  /* ---------- 3) 1080x1350 카드 그리기 ---------- */
  function drawCard(d) {
    var canvas = document.createElement('canvas');
    canvas.width = W; canvas.height = H;
    var ctx = canvas.getContext('2d');
    ctx.textBaseline = 'alphabetic';

    /* 배경: 남색 그라데이션 + 은은한 금색 원 */
    var bg = ctx.createLinearGradient(0, 0, 0, H);
    bg.addColorStop(0, NAVY_TOP); bg.addColorStop(1, NAVY_BOTTOM);
    ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = 'rgba(201,162,39,0.14)'; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.arc(540, 110, 300, 0, Math.PI * 2); ctx.stroke();
    ctx.beginPath(); ctx.arc(540, 110, 220, 0, Math.PI * 2); ctx.stroke();
    ctx.beginPath(); ctx.arc(1000, 1290, 190, 0, Math.PI * 2); ctx.stroke();

    /* 상단 브랜드 */
    ctx.textAlign = 'center';
    ctx.fillStyle = GOLD; ctx.font = '700 30px ' + FONT_FAMILY;
    ctx.fillText('A G K U N', 540, 84);
    ctx.fillStyle = MUTED; ctx.font = '400 21px ' + FONT_FAMILY;
    ctx.fillText('사주 · 일진', 540, 118);
    ctx.strokeStyle = GOLD; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(474, 144); ctx.lineTo(606, 144); ctx.stroke();

    /* 날짜 + 출생 (이름 없음) */
    ctx.fillStyle = MUTED; ctx.font = '400 25px ' + FONT_FAMILY;
    ctx.fillText(d.dateLabel + (d.iljin ? ' · ' + d.iljin.label + '의 일진' : ''), 540, 194);
    ctx.fillStyle = INK; ctx.font = '700 33px ' + FONT_FAMILY;
    var birth = fitText(ctx, d.birthLine || '생년월일시 미입력', 860, 33, '700', 22);
    ctx.font = '700 ' + birth.size + 'px ' + FONT_FAMILY;
    ctx.fillText(birth.text, 540, 240);
    ctx.strokeStyle = LINE; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(90, 264); ctx.lineTo(990, 264); ctx.stroke();

    /* 사주 원국 4기둥 */
    ctx.textAlign = 'left';
    ctx.fillStyle = GOLD; ctx.font = '700 23px ' + FONT_FAMILY;
    ctx.fillText('사주 원국', 90, 302);
    var top = 316, bh = 196, bw = 210, gap = 20;
    d.pillars.forEach(function (p, i) {
      var x = 90 + i * (bw + gap);
      ctx.fillStyle = NAVY_CARD;
      roundRect(ctx, x, top, bw, bh, 18); ctx.fill();
      ctx.strokeStyle = (p.label === '일주') ? GOLD : 'rgba(255,255,255,0.10)';
      ctx.lineWidth = (p.label === '일주') ? 2 : 1; ctx.stroke();
      ctx.textAlign = 'center';
      ctx.fillStyle = MUTED; ctx.font = '700 20px ' + FONT_FAMILY;
      ctx.fillText(p.label || '', x + bw / 2, top + 34);
      ctx.fillStyle = p.unknown ? MUTED : INK;
      ctx.font = '700 52px ' + FONT_SERIF;
      ctx.fillText(p.han, x + bw / 2, top + 110);
      ctx.fillStyle = MUTED; ctx.font = '400 21px ' + FONT_FAMILY;
      ctx.fillText(p.kor || '', x + bw / 2, top + 152);
      ctx.fillStyle = GOLD; ctx.font = '700 18px ' + FONT_FAMILY;
      ctx.fillText(p.label === '일주' ? '일간(나)' : '', x + bw / 2, top + 178);
    });

    /* 일간 한 줄 (문장 단위, 최대 2줄) */
    var y = top + bh + 42;
    if (d.dmLine) {
      ctx.textAlign = 'left';
      ctx.fillStyle = INK; ctx.font = '400 25px ' + FONT_FAMILY;
      var dmLines = sentenceLines(ctx, d.dmLine, 900, 2);
      dmLines.forEach(function (line, i) {
        ctx.fillText(line, 90, y + i * 34);
      });
      y += dmLines.length > 1 ? 74 : 42;
    }

    /* 일진 박스 */
    if (d.iljin) {
      /* 오늘의 한 줄을 먼저 측정해 박스 높이를 정한다 */
      ctx.font = '400 26px ' + FONT_FAMILY;
      var oneLines = wrapText(ctx, d.oneLine, 836, 2);
      var boxH = oneLines.length > 1 ? 268 : 234;
      ctx.fillStyle = 'rgba(201,162,39,0.10)';
      roundRect(ctx, 90, y, 900, boxH, 20); ctx.fill();
      ctx.strokeStyle = LINE; ctx.lineWidth = 1; ctx.stroke();
      ctx.textAlign = 'left';
      ctx.fillStyle = GOLD; ctx.font = '700 23px ' + FONT_FAMILY;
      ctx.fillText(d.iljin.label + '의 일진' + (d.iljin.date ? '  ·  ' + d.iljin.date : ''), 122, y + 42);
      ctx.fillStyle = GOLD_SOFT; ctx.font = '700 74px ' + FONT_SERIF;
      ctx.fillText(d.iljin.han, 122, y + 140);
      /* 간지·오행 + 오늘의 결 (점수 왼쪽 영역 안에서 줄여 그림) */
      var metaFit = fitText(ctx, d.iljin.meta, 430, 27, '700', 19);
      ctx.fillStyle = INK; ctx.font = '700 ' + metaFit.size + 'px ' + FONT_FAMILY;
      ctx.fillText(metaFit.text, 322, y + 104);
      var headFit = fitText(ctx, d.iljin.head, 430, 22, '400', 16);
      ctx.fillStyle = MUTED; ctx.font = '400 ' + headFit.size + 'px ' + FONT_FAMILY;
      ctx.fillText(headFit.text, 322, y + 144);
      ctx.textAlign = 'right';
      ctx.fillStyle = INK; ctx.font = '900 58px ' + FONT_FAMILY;
      ctx.fillText(d.iljin.score, 958, y + 122);
      ctx.fillStyle = MUTED; ctx.font = '400 20px ' + FONT_FAMILY;
      ctx.fillText('참고 지수', 958, y + 154);
      /* 오늘의 한 줄 */
      ctx.textAlign = 'left';
      ctx.fillStyle = INK; ctx.font = '400 26px ' + FONT_FAMILY;
      oneLines.forEach(function (line, i) {
        ctx.fillText(line, 122, y + 206 + i * 34);
      });
      y += boxH + 34;
    }

    /* 오행 분포 */
    if (d.elements.length) {
      ctx.textAlign = 'left';
      ctx.fillStyle = GOLD; ctx.font = '700 23px ' + FONT_FAMILY;
      ctx.fillText('오행 분포', 90, y);
      y += 34;
      var maxCount = 1;
      d.elements.forEach(function (e) { if (e.count > maxCount) { maxCount = e.count; } });
      d.elements.forEach(function (e) {
        ctx.fillStyle = INK; ctx.font = '700 24px ' + FONT_FAMILY;
        ctx.fillText(e.el, 90, y + 6);
        ctx.fillStyle = 'rgba(255,255,255,0.12)';
        roundRect(ctx, 140, y - 8, 660, 14, 7); ctx.fill();
        ctx.fillStyle = EL_COLOR[e.el] || '#888';
        if (e.count > 0) {
          var wBar = Math.max(20, Math.round(660 * e.count / maxCount));
          roundRect(ctx, 140, y - 8, wBar, 14, 7); ctx.fill();
        }
        ctx.fillStyle = MUTED; ctx.font = '400 22px ' + FONT_FAMILY;
        ctx.textAlign = 'right';
        ctx.fillText(e.count + ' · ' + e.pct + '%', 900, y + 6);
        ctx.textAlign = 'left';
        y += 38;
      });
      y += 10;
    }

    /* 행운 3칸 */
    if (d.lucky.length) {
      var lw = (900 - 2 * 16) / 3;
      var lh = 86;
      d.lucky.forEach(function (l, i) {
        var x = 90 + i * (lw + 16);
        ctx.fillStyle = NAVY_CARD;
        roundRect(ctx, x, y, lw, lh, 14); ctx.fill();
        ctx.textAlign = 'center';
        ctx.fillStyle = MUTED; ctx.font = '700 18px ' + FONT_FAMILY;
        ctx.fillText(l.k, x + lw / 2, y + 30);
        var vFit = fitText(ctx, l.v, lw - 24, 24, '700', 15);
        ctx.fillStyle = INK; ctx.font = '700 ' + vFit.size + 'px ' + FONT_FAMILY;
        ctx.fillText(vFit.text, x + lw / 2, y + 62);
        ctx.textAlign = 'left';
      });
    }

    /* 하단: 출처 + 참고 문구 (바닥 고정) */
    ctx.textAlign = 'center';
    ctx.fillStyle = MUTED; ctx.font = '400 20px ' + FONT_FAMILY;
    ctx.fillText('무료 사주 · 일진 — 가입 없이', 540, H - 88);
    ctx.fillStyle = GOLD; ctx.font = '400 21px ' + FONT_FAMILY;
    ctx.fillText(SAJU_URL, 540, H - 58);
    ctx.fillStyle = 'rgba(169,176,194,0.75)'; ctx.font = '400 19px ' + FONT_FAMILY;
    ctx.fillText('참고용으로 가볍게 봐 주세요 · AGKUN', 540, H - 28);

    return canvas;
  }

  /* ---------- 4) 공유 또는 다운로드 ---------- */
  function resetBtn(btn) {
    if (!btn) { return; }
    btn.classList.remove('busy');
    btn.textContent = BTN_IDLE;
  }

  function saveOrShare(canvas, btn) {
    var stamp = new Date();
    var fname = 'agkun-saju-' + stamp.getFullYear() + pad2(stamp.getMonth() + 1) + pad2(stamp.getDate()) + '.png';

    function download(blob) {
      var url = URL.createObjectURL(blob);
      var a = document.createElement('a');
      a.href = url; a.download = fname;
      document.body.appendChild(a);
      a.click();
      setTimeout(function () {
        if (a.parentNode) { a.parentNode.removeChild(a); }
        URL.revokeObjectURL(url);
      }, 800);
      showToast('카드를 저장했어요');
    }

    try {
      canvas.toBlob(function (blob) {
        if (!blob) { showToast('이미지 만들기에 실패했어요'); resetBtn(btn); return; }
        var file = null;
        try { file = new File([blob], fname, { type: 'image/png' }); } catch (e) { file = null; }
        var can = false;
        try { can = !!(file && navigator.canShare && navigator.share && navigator.canShare({ files: [file] })); } catch (e) { can = false; }
        if (can) {
          navigator.share({ files: [file], title: '오늘의 사주 · 일진' })
            .then(function () { showToast('공유했어요'); })
            .catch(function (err) {
              /* 사용자가 공유 시트를 닫은 것은 실패가 아님 */
              if (err && err.name === 'AbortError') { return; }
              download(blob);
            })
            .then(function () { resetBtn(btn); });
          return;
        }
        download(blob);
        resetBtn(btn);
      }, 'image/png');
    } catch (e) {
      showToast('이미지 만들기에 실패했어요');
      resetBtn(btn);
    }
  }

  /* ---------- 5) 버튼 연결 ---------- */
  function init() {
    var btn = $('saveCardBtn');
    if (!btn) { return; }
    btn.addEventListener('click', function (e) {
      e.preventDefault();
      if (btn.classList.contains('busy')) { return; }
      var data = collectData();
      if (!data.pillars.length || !data.iljin) {
        showToast('먼저 사주를 계산해 주세요');
        return;
      }
      btn.classList.add('busy');
      btn.textContent = BTN_BUSY;
      fontsReady().then(function () {
        var canvas;
        try { canvas = drawCard(data); }
        catch (err) { showToast('이미지 만들기에 실패했어요'); resetBtn(btn); return; }
        saveOrShare(canvas, btn);
      });
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else { init(); }
})();
