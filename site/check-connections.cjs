/* Shared expectations for the private dashboard and both offline Commerce views. */
const assert = require("node:assert/strict");

module.exports=async function checkConnections(view, capture) {
  const picker=view.locator("#connection-filter");
  const pairs=view.locator(".connection-pair");
  const shipping=view.locator('[data-peer="team:shop/shipping"]');
  const click=selector=>view.locator(selector).first().click();
  const choose=(name,value)=>picker.locator("[name="+name+"]").selectOption(value);
  const fits=async()=>{
    assert(await view.locator("body").evaluate(b=>b.scrollWidth<=b.clientWidth+1));
    assert(await view.locator("#connection-view").evaluate(b=>[...b.querySelectorAll("summary, .pair-source, .pair-chips, .pair-contract")]
      .every(el=>el.scrollWidth<=el.clientWidth+1)));
  };
  await picker.waitFor();
  if (await picker.locator("[name=first]").inputValue()!=="team:shop/orders" ||
      await picker.locator("[name=second]").inputValue() ||
      await picker.locator("[name=direction]").inputValue()!=="both") {
    await choose("first","team:shop/orders");
    await choose("second","");
    await choose("direction","both");
  }
  await shipping.waitFor();
  assert.equal(await pairs.count(),2);
  assert.equal(await shipping.locator(".pair-chips .pair-chip").count(),2);
  assert.equal(await shipping.locator(".pair-flow").textContent(),"Used by");
  assert.equal(await shipping.locator(".pair-details").isVisible(),false);
  await shipping.locator("summary").press("Enter");
  await shipping.locator(".pair-details").waitFor();
  assert.deepEqual(await shipping.locator(".pair-contract code").allTextContents(),["/v1/orders/cancel","order.cancelled"]);
  assert.equal(await shipping.locator(".pair-method").textContent(),"POST");
  await fits();
  if (capture) await capture();
  await shipping.locator('.pair-api [data-file="shipping/listener.py"]').click();
  await view.locator(".file-review mark").getByText(/requests.post.*orders\/cancel/).waitFor();
  await click("#close");
  await shipping.locator('.pair-event [data-file="orders/api.py"]').click();
  await view.locator(".file-review mark").getByText(/broker.publish/).waitFor();
  await click("#close");
  await shipping.locator("summary").click();
  assert.equal(await shipping.locator(".pair-details").isVisible(),false);
  await click('[data-link-kind="api"]');
  await view.locator('[data-link-kind="api"][aria-pressed=true]').waitFor();
  assert.equal(await pairs.count(),1);
  assert.equal(await shipping.locator(".pair-event").count(),0);
  await click('[data-link-kind=""]');
  await choose("first","team:shop/shipping");
  await view.locator('[data-peer="team:shop/orders"]').waitFor();
  assert.equal(await pairs.locator(".pair-flow").textContent(),"Depends on");
  await choose("second","team:shop/orders");
  await view.locator(".connection-pair[open]").waitFor();
  await click("[data-swap-pair]");
  await shipping.locator(".pair-details").waitFor();
  assert.equal(await picker.locator("[name=first]").inputValue(),"team:shop/orders");
  await choose("direction","calls");
  await view.locator(".pair-empty").waitFor();
  assert.equal(await pairs.count(),0);
  await click("[data-pair-reset]");
  await choose("first","service:orders/");
  await choose("second","team:shop/shipping");
  await choose("direction","called_by");
  await shipping.locator(".pair-details").waitFor();
  assert.equal(await pairs.count(),1);
  assert.equal(await shipping.locator(".pair-link").count(),2);
  await fits();
  await choose("direction","both");
  await choose("second","");
  await choose("first","team:shop/orders");
  await shipping.waitFor();
};
