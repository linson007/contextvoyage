/* Exercise the shared renderer with synthetic data, without changing a workspace. */
const assert = require("node:assert/strict");

module.exports = async function checkReceivers(dialog) {
  const items = await dialog.evaluate(() => {
    const candidates = ["A", "B", "C", "D"].map(name => "java:shop/Rate.java."+name+".rate");
    const sample = document.createElement("div");
    sample.innerHTML = confidenceNote({
      confidence:{score:4, reason:"Compiler declaration"},
      dispatch_confidence:{score:2},
      dispatch_candidates:candidates,
      receiver_candidates:{[candidates[0]]:"local",[candidates[1]]:"argument",[candidates[2]]:"array"}
    });
    return Array.from(sample.querySelectorAll("li"), li => li.textContent);
  });
  assert.equal(items.length, 4);
  assert.match(items[0], /A\.rate · suggested by local allocation$/);
  assert.match(items[1], /B\.rate · suggested by indexed arguments$/);
  assert.match(items[2], /C\.rate · suggested by array initializer$/);
  assert.match(items[3], /D\.rate$/);
};
