/* AGKUN blog — small progressive enhancements */
(function () {
  "use strict";

  /* release countdown — recalculated from the visitor's current date (KST calendar days) */
  var day = 86400000;
  var KST = 9 * 3600000;
  function kstMidnight(date) {
    var shifted = new Date(date.getTime() + KST);
    var utcMidnight = Date.UTC(shifted.getUTCFullYear(), shifted.getUTCMonth(), shifted.getUTCDate());
    return utcMidnight - KST;
  }
  document.querySelectorAll("[data-dday]").forEach(function (el) {
    var iso = el.getAttribute("data-dday");
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || "");
    if (!m) return;
    var target = Date.UTC(+m[1], +m[2] - 1, +m[3]) - KST;
    if (isNaN(target)) return;
    var diff = Math.round((target - kstMidnight(new Date())) / day);
    el.textContent = diff > 0 ? "D-" + diff : diff === 0 ? "D-DAY" : "발매됨";
    el.title = m[1] + "." + m[2] + "." + m[3] + " 발매";
  });

  /* reading progress on article pages */
  var bar = document.querySelector(".progress");
  if (bar) {
    var raf = 0;
    var update = function () {
      raf = 0;
      var h = document.documentElement.scrollHeight - window.innerHeight;
      var p = h > 0 ? window.scrollY / h : 0;
      bar.style.transform = "scaleX(" + Math.min(1, Math.max(0, p)).toFixed(4) + ")";
    };
    window.addEventListener("scroll", function () {
      if (!raf) raf = window.requestAnimationFrame(update);
    }, { passive: true });
    update();
  }

  /* copy link */
  document.querySelectorAll("[data-copy]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var text = btn.getAttribute("data-copy") || window.location.href;
      var done = function () {
        var old = btn.textContent;
        btn.textContent = "복사했어요";
        window.setTimeout(function () { btn.textContent = old; }, 1600);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done, function () {});
      }
    });
  });

  /* footer year */
  document.querySelectorAll("[data-year]").forEach(function (el) {
    el.textContent = String(new Date().getFullYear());
  });
})();
