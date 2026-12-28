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
  const spring = await dialog.evaluate(() => {
    const sample = document.createElement("div");
    const injection = {path:"shop/Cart.java",line:12,digest:"a".repeat(64)};
    const provider = {path:"shop/Config.java",line:5,digest:"b".repeat(64)};
    sample.innerHTML = springNote({kind:"constructor",injection,provider,origin:"factory",status:"matched",
      reason:"qualifier",implementation:"dynamic",bean:"card"}) +
      springNote({kind:"field",injection,status:"ambiguous"});
    return {text:sample.textContent,files:Array.from(sample.querySelectorAll("[data-file]"), b=>[b.dataset.file,b.dataset.line])};
  });
  assert.match(spring.text,/Spring constructor injection/);
  assert.match(spring.text,/card · @Qualifier/);
  assert.match(spring.text,/at runtime/);
  assert.match(spring.text,/Multiple beans/);
  assert.deepEqual(spring.files,[["shop/Cart.java","12"],["shop/Config.java","5"],["shop/Cart.java","12"]]);
  const framework = await dialog.evaluate(() => {
    const sample = document.createElement("div");
    sample.innerHTML = injectionNote({framework:"dotnet",kind:"AddScoped",
      provider:{path:"shop/Catalog.cs",line:4,digest:"a".repeat(64)},
      registration:{path:"shop/Program.cs",line:9,digest:"b".repeat(64)}});
    return [sample.textContent, ...Array.from(sample.querySelectorAll("[data-file]"), b=>b.dataset.file)];
  });
  assert.match(framework[0],/\.NET · AddScoped/);
  assert.deepEqual(framework.slice(1),["shop/Catalog.cs","shop/Program.cs"]);
  assert.equal(items.length, 4);
  assert.match(items[0], /A\.rate · suggested by local allocation$/);
  assert.match(items[1], /B\.rate · suggested by indexed arguments$/);
  assert.match(items[2], /C\.rate · suggested by array initializer$/);
  assert.match(items[3], /D\.rate$/);
};
