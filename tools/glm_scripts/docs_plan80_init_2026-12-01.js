/* Ставится через Page.addScriptToEvaluateOnNewDocument ДО загрузки tag-sphere.js.
   Ловит присваивание window.StrataTagSphere и подменяет create, чтобы записывать
   входные массивы каждой сферы (ключ/подпись/число/-kind) в window.__SPHERE_CAP__.
   Нужно потому, что app.js пересоздаёт сферу только при смене сигнатуры: паттчинг
   после загрузки страницы ничего не перехватывает. */
(function () {
  var cap = {};
  var real = null;
  window.__SPHERE_CAP__ = cap;
  function snap(list) {
    return (list || []).map(function (t) {
      return { key: t.key, label: t.label, count: t.count, kind: t.kind };
    });
  }
  Object.defineProperty(window, "StrataTagSphere", {
    configurable: true,
    get: function () { return real; },
    set: function (v) {
      real = v;
      if (!v || typeof v.create !== "function" || v.__capped) return;
      var orig = v.create;
      v.__capped = true;
      v.create = function (canvas, tags) {
        var id = (canvas && canvas.id) || "canvas";
        cap[id] = snap(tags);
        var ctl = orig.apply(this, arguments);
        if (ctl && typeof ctl.setTags === "function") {
          var st = ctl.setTags;
          ctl.setTags = function (t2) {
            cap[id] = snap(t2);
            return st.apply(this, arguments);
          };
        }
        return ctl;
      };
    }
  });
})();
