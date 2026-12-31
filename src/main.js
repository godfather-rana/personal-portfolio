(function () {
  var root = document.documentElement;
  var toggle = document.querySelector("[data-theme-toggle]");
  var menu = document.querySelector("[data-menu-toggle]");
  var nav = document.querySelector("[data-nav]");
  var meta = document.querySelector('meta[name="theme-color"]');

  function current() {
    return root.getAttribute("data-theme") === "dark" ? "dark" : "light";
  }

  function apply(theme) {
    root.setAttribute("data-theme", theme);
    if (meta) {
      var color = theme === "dark" ? meta.getAttribute("data-dark") : meta.getAttribute("data-light");
      if (color) meta.setAttribute("content", color);
    }
    if (toggle) {
      var next = theme === "dark" ? "light" : "dark";
      toggle.setAttribute("aria-label", "Switch to " + next + " theme");
      toggle.setAttribute("aria-pressed", theme === "dark" ? "true" : "false");
    }
  }

  apply(current());

  if (toggle) {
    toggle.addEventListener("click", function () {
      apply(current() === "dark" ? "light" : "dark");
      try {
        localStorage.setItem("theme-choice", current());
      } catch (err) {
        /* storage can be blocked; the switch still works for this view */
      }
    });
  }

  function setMenu(open) {
    if (!nav || !menu) return;
    nav.classList.toggle("is-open", open);
    menu.setAttribute("aria-expanded", open ? "true" : "false");
    menu.setAttribute("aria-label", open ? "Close menu" : "Open menu");
  }

  if (menu && nav) {
    menu.addEventListener("click", function () {
      setMenu(!nav.classList.contains("is-open"));
    });
    nav.addEventListener("click", function (event) {
      if (event.target.closest("a")) setMenu(false);
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") setMenu(false);
    });
    document.addEventListener("click", function (event) {
      if (!nav.classList.contains("is-open")) return;
      if (event.target.closest("[data-nav]") || event.target.closest("[data-menu-toggle]")) return;
      setMenu(false);
    });
  }

  /* The number blocks in the hero: two pointers, one pass, same as the video. */
  var demo = document.querySelector("[data-demo]");
  if (demo) {
    var button = demo.querySelector("[data-demo-run]");
    var status = demo.querySelector("[data-demo-status]");
    var cells = Array.prototype.slice.call(demo.querySelectorAll(".cell"));
    var start = JSON.parse(demo.getAttribute("data-values"));
    var labels = [button.textContent, button.getAttribute("data-reset")];
    var done = false;

    /* order[slot] is the index of the cell now sitting in that slot */
    var place = function (order) {
      order.forEach(function (cell, slot) {
        cells[cell].style.transform =
          "translateX(calc(" + (slot - cell) + " * (var(--cell) + var(--gap))))";
      });
    };

    button.hidden = false;
    button.addEventListener("click", function () {
      var order = start.map(function (_, i) { return i; });
      if (done) {
        place(order);
        done = false;
        button.textContent = labels[0];
        status.textContent = start.join(", ");
        return;
      }
      button.disabled = true;
      var steps = [];
      var write = 0;
      for (var read = 0; read < start.length; read++) {
        if (start[order[read]] === 0) continue;
        if (read !== write) {
          var held = order[write];
          order[write] = order[read];
          order[read] = held;
          steps.push(order.slice());
        }
        write++;
      }
      steps.forEach(function (step, i) {
        setTimeout(function () { place(step); }, i * 480);
      });
      setTimeout(function () {
        done = true;
        button.disabled = false;
        button.textContent = labels[1];
        status.textContent = order.map(function (i) { return start[i]; }).join(", ");
      }, steps.length * 480);
    });
  }
})();
