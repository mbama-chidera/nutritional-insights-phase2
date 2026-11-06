// Functional browser checks only. Submission screenshots are captured separately.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
async function main() {
  const browser = await chromium.launch({channel:'msedge',headless:true});
  try {
    const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    await page.goto(process.env.TEST_DASHBOARD_URL||'http://127.0.0.1:8080');
    await page.locator('#status').filter({hasText:'7,806 recipes loaded'}).waitFor();
    assert.equal(await page.locator('.chart svg').count(),4);
    assert.equal(await page.locator('#recipes tr').count(),10);
    await page.selectOption('#diet','keto');
    await page.locator('#status').filter({hasText:'1,512 recipes loaded'}).waitFor();
    assert.equal(await page.locator('#dietCount').innerText(),'1');
    await page.click('#next');
    await page.locator('#pageLabel').filter({hasText:'Page 2 of 152'}).waitFor();
    await page.fill('#search','__nonexistent__');await page.click('button[type=submit]');
    await page.locator('#status').filter({hasText:'0 recipes loaded'}).waitFor();
    assert.equal(await page.locator('#barChart').innerText(),'No matching recipes');
    assert.equal(await page.locator('#next').isDisabled(),true);
    await page.fill('#search','');await page.selectOption('#diet','all');
    await page.locator('#status').filter({hasText:'7,806 recipes loaded'}).waitFor();
    await page.click('#refresh');
    await page.locator('#status').filter({hasText:'7,806 recipes loaded'}).waitFor();
    await page.route('**/api/insights?**',route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:'Temporary test failure'})}));
    await page.click('#refresh');await page.locator('#status.error').waitFor();
    assert.match(await page.locator('#status').innerText(),/Previous results are still displayed/);
    assert.equal(await page.locator('.chart svg').count(),4);
    await page.unroute('**/api/insights?**');
    await page.setViewportSize({width:390,height:844});await page.click('#refresh');
    await page.locator('#status').filter({hasText:'7,806 recipes loaded'}).waitFor();
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth),false);
    assert.deepEqual(errors,[]);
    console.log('PASS: four charts, diet filters, pagination, empty results, refresh, failure recovery and mobile overflow checks.');
  } finally {await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
