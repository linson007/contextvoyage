// SVG labels overlap their background shapes, so an automated accessibility
// scan often cannot tell which colors to compare. Use the rendered node pairs.
const assert = require("node:assert/strict");

function luminance(rgb) {
  const channels = rgb.match(/[\d.]+/g)?.map(Number);
  assert.match(rgb, /^rgb\(/, "Expect an opaque sRGB map color");
  assert.equal(channels.length, 3);
  const [r, g, b] = channels.map(value => {
    const v = value / 255;
    return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

module.exports = async function checkMap(canvas) {
  const {labels, links, legend} = await canvas.evaluate(el => {
    const style = node => getComputedStyle(node);
    const base = style(el).backgroundColor;
    const labels = [...el.querySelectorAll("[data-node] text")].map(text => [
      style(text).fill, style(text.parentNode.querySelector("rect")).fill,
    ]);
    const links = [...el.querySelectorAll("path")].map(path => [
      style(path)[path.closest("marker") ? "fill" : "stroke"], base,
    ]);
    const legend = [...el.nextElementSibling.querySelectorAll("i")].map(i => style(i).backgroundColor);
    return {labels, links, legend};
  });
  assert.ok(labels.length && links.length > 1, "Require labeled nodes and arrows");
  assert.equal(new Set(legend).size, 4);
  for (const color of legend) {
    assert.ok(labels.some(([fill]) => fill === color), "Commerce must exercise each legend color");
  }
  for (const [pairs, minimum] of [[labels, 4.5], [links, 3]]) {
    for (const [fg, bg] of pairs) {
      const a = luminance(fg), b = luminance(bg);
      const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
      assert.ok(ratio >= minimum, `Map contrast ${fg} on ${bg} is ${ratio}, need ${minimum}`);
    }
  }
};
