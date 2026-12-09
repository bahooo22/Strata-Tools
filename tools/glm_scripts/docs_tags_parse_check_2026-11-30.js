const fs = require("node:fs"), vm = require("node:vm");
const D = "C:/Projects/Strata-3060Ti/tmp/docs-article-tags/docs/";
for (const f of ["app.js", "projects.js", "charts.js", "tag-sphere.js", "data.js", "charts-data.js", "manifest.js"]) {
  try { new vm.Script(fs.readFileSync(D + f, "utf8"), { filename: f }); console.log("ok  " + f); }
  catch (e) { console.log("FAIL " + f + ": " + e.message); }
}
