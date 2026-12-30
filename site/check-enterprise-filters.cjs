const assert = require("node:assert/strict");

// Exercise the same transitions against a live replica and the static Commerce demo.
module.exports = async function checkEnterpriseFilters(view, demo, browserPage=view) {
  const team = view.getByLabel("Team",{exact:true});
  const route = async id => {
    const menu = view.locator("#sections");
    if (await menu.isVisible()) await menu.selectOption(id);
    else await view.locator(`nav [data-page="${id}"]`).click();
    await view.locator("#view h1").waitFor();
  };
  const card = async title => {
    await route("home");
    await view.locator(".tile").filter({hasText:title}).click();
  };
  await route("files");
  await team.selectOption("");
  const service = view.locator("#files [name=service]");
  await service.selectOption("orders");
  await view.locator("#files .primary").click();
  await view.locator('.file-row[data-file="orders/api.py"]').waitFor();
  assert.equal(await view.locator(".file-row").count(),demo ? 6 : 3);
  await team.selectOption("team:shop/shipping");
  const paths = () => view.locator(".file-row").evaluateAll(rows=>rows.map(r=>r.dataset.file));
  await view.locator('.file-row[data-file="shipping/listener.py"]').waitFor();
  assert.equal(await service.inputValue(),"");
  const shipping = await paths();
  assert.equal(shipping.length,2);
  assert(shipping.every(p=>p.startsWith("shipping/")));
  await view.locator("#files .primary").click();
  await view.locator("#files").waitFor();
  assert.deepEqual(await paths(),shipping);
  if (demo) {
    await route("database");
    await view.getByText("No matches",{exact:true}).waitFor();
    await team.selectOption("team:shop/orders");
    await view.locator(".db-entries").getByText("sales.orders",{exact:true}).click();
    await view.locator(".db-entries").getByText("total_amount",{exact:true}).click();
    await view.locator('[data-db-role="writes_column"]').waitFor();
    await team.selectOption("team:shop/shipping");
    await view.getByText("No matches",{exact:true}).waitFor();
    assert.equal(await view.locator("[data-db-role]").count(),0);
  }
  await card("Sync issues");
  await view.locator("#fresh-filter").waitFor();
  assert.equal(await team.inputValue(),"");
  assert.equal(await view.locator("#fresh-filter").inputValue(),"issues");
  assert.deepEqual(await view.locator("[data-freshness]:visible b").allTextContents(),demo ? ["warehouse"] : []);
  await team.selectOption("team:shop/orders");
  await view.locator("[data-freshness]:visible b").filter({hasText:"orders"}).waitFor();
  assert.equal(await view.locator("[data-freshness]:visible").count(),1);
  await card("Repositories");
  await view.locator("#fresh-filter").waitFor();
  assert.equal(await view.locator("[data-freshness]:visible").count(),4);
  {
    await browserPage.goBack();
    await view.locator(".tile[data-subset=issues]").waitFor();
    await browserPage.goBack();
    await view.locator("#fresh-filter").waitFor();
    assert.equal(await team.inputValue(),"team:shop/orders");
    await team.selectOption("");
    await view.locator("[data-freshness]").nth(3).waitFor();
  }
  for (const [title,pending] of [["Awaiting review",true],["Evidence recorded",false]]) {
    await card(title);
    await view.locator("#onlyPending").waitFor();
    assert.equal(await view.locator("#onlyPending").isChecked(),pending);
    const visible = view.locator("[data-pending]:visible");
    assert.equal(await visible.count(),demo ? 2 : pending ? 4 : 0);
    assert.equal(await view.locator(`[data-pending="${!pending}"]:visible`).count(),0);
    if (demo && pending) assert.deepEqual(await visible.locator("b").allTextContents(),["shipping","warehouse"]);
  }
};
