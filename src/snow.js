/* Seasonal snow. One canvas, no library. Off by default for reduced motion and data saver. */
(function () {
  var button = document.querySelector("[data-snow-toggle]");
  if (!button) return;

  // Dates are MM-DD and may wrap around new year.
  var now = new Date();
  var today = ("0" + (now.getMonth() + 1)).slice(-2) + "-" + ("0" + now.getDate()).slice(-2);
  var from = button.getAttribute("data-from");
  var to = button.getAttribute("data-to");
  var inSeason = from <= to ? today >= from && today <= to : today >= from || today <= to;
  if (!inSeason) return;
  button.hidden = false;

  var FRAME = 30; // ms between draws: about 30 fps on 60 and 120 Hz screens
  var root = document.documentElement;
  var still = window.matchMedia("(prefers-reduced-motion: reduce)");
  var canvas = null;
  var ctx = null;
  var flakes = [];
  var width = 0;
  var height = 0;
  var raf = 0;
  var last = 0;

  function saved() {
    try {
      return localStorage.getItem("snow");
    } catch (err) {
      return null;
    }
  }

  function wanted() {
    var choice = saved();
    if (choice) return choice === "on";
    return !still.matches && !(navigator.connection && navigator.connection.saveData);
  }

  function flake(anywhere) {
    var soft = Math.random() < 0.08;
    var depth = Math.random();
    return {
      x: Math.random() * width,
      y: anywhere ? Math.random() * height : -10,
      r: soft ? 3 + depth * 3 : 0.6 + depth * 1.3,
      soft: soft,
      alpha: soft ? 0.14 : 0.35 + depth * 0.45,
      fall: 14 + depth * 30,
      sway: 5 + Math.random() * 10,
      phase: Math.random() * 6.28
    };
  }

  function resize() {
    var ratio = Math.min(window.devicePixelRatio || 1, 1.5);
    width = window.innerWidth;
    height = window.innerHeight;
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    var count = Math.min(90, Math.round((width * height) / 11000));
    while (flakes.length < count) flakes.push(flake(true));
    flakes.length = count;
  }

  function draw(time) {
    raf = requestAnimationFrame(draw);
    if (time - last < FRAME) return;
    var step = Math.min((time - last) / 1000, 0.1);
    last = time;
    ctx.clearRect(0, 0, width, height);
    ctx.fillStyle = root.getAttribute("data-theme") === "dark" ? "#ffffff" : "#7f97a8";
    for (var i = 0; i < flakes.length; i++) {
      var f = flakes[i];
      f.y += f.fall * step;
      f.phase += step;
      f.x += Math.sin(f.phase) * f.sway * step;
      if (f.y > height + 10 || f.x < -20 || f.x > width + 20) f = flakes[i] = flake(false);
      ctx.globalAlpha = f.soft ? f.alpha / 3 : f.alpha;
      // out-of-focus flakes are three stacked discs, which fades their edge
      for (var ring = f.soft ? 3 : 1; ring > 0; ring--) {
        ctx.beginPath();
        ctx.arc(f.x, f.y, f.soft ? (f.r * ring) / 3 : f.r, 0, 6.2832);
        ctx.fill();
      }
    }
  }

  function start() {
    if (canvas) return;
    canvas = document.createElement("canvas");
    canvas.className = "snow";
    canvas.setAttribute("aria-hidden", "true");
    ctx = canvas.getContext("2d");
    if (!ctx) {
      canvas = null;
      return;
    }
    document.body.appendChild(canvas);
    resize();
    window.addEventListener("resize", resize);
    raf = requestAnimationFrame(draw);
  }

  function stop() {
    if (!canvas) return;
    cancelAnimationFrame(raf);
    window.removeEventListener("resize", resize);
    canvas.remove();
    canvas = null;
    flakes = [];
  }

  function sync() {
    var on = wanted();
    button.setAttribute("aria-pressed", on ? "true" : "false");
    button.title = on ? "Stop the snow" : "Let it snow";
    if (on) start();
    else stop();
  }

  button.addEventListener("click", function () {
    var next = canvas ? "off" : "on";
    try {
      localStorage.setItem("snow", next);
      sync();
    } catch (err) {
      /* storage is blocked: still switch it for this page view */
      if (next === "on") start();
      else stop();
      button.setAttribute("aria-pressed", next === "on" ? "true" : "false");
    }
  });
  if (still.addEventListener) still.addEventListener("change", sync);

  sync();
})();
