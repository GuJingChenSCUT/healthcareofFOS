// Disposable browser profile only. Run with a local Playwright and Edge.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const path=require('node:path')
const fs=require('node:fs')
const output=path.resolve(__dirname,'../测试报告/页面验证')
fs.mkdirSync(output,{recursive:true})
async function main(){
 const browser=await chromium.launch({channel:'msedge',headless:true})
 try{
   const p=await browser.newPage({viewport:{width:412,height:870}})
   p.setDefaultTimeout(12000)
   const errors=[]
   p.on('pageerror',e=>errors.push(e))
   const shot=async n=>p.screenshot({path:path.join(output,n+'.png'),animations:'disabled'})
   const click=(op,v)=>p.locator('[data-op="'+op+'"]'+(v!==undefined?'[data-v="'+v+'"]':'')).first().click()
   await p.goto('http://127.0.0.1:8786/')
   await p.locator('#sharing').waitFor()
   await shot('home')
   await click('library')
   await shot('library')
   await click('home')
await click('triple');await click('interpret')
await p.locator('[data-op="lock"]').waitFor({timeout:35000});await shot('confirm');
for (const [j,value] of [1,2,1].entries()){
 const button=p.locator('[data-op="before"][data-v="'+j+':'+value+'"]')
 if((await button.getAttribute('aria-pressed'))!=='true')await button.click()
}
await click('lock')
for(let j=0;j<3;j++){
 await p.locator('[data-v="accept"]').waitFor();await shot('action'+j)
 if(!j){await click('event','swap');await p.getByText('记下想吃的菜',{exact:true}).first().waitFor();await click('event','swap');await p.getByText('选一份带菜的餐',{exact:true}).first().waitFor()}
 await click('event','accept')
 await click('event','finish')
 await p.locator('[data-op="rate"]').waitFor();await shot('done'+j)
 if(!j){await click('hold');await click('resume');await p.locator('[data-op="rate"]').waitFor()}
 await click('after','0:2');await click('rate')
 if(j<2){await click('event','next')}
}
await p.locator('#planTime').waitFor()
await shot('result')
assert.match(await p.locator('.final').innerText(),/6 \/ 9/)
await p.selectOption('#planItem','1'); await p.locator('#planTime').scrollIntoViewIfNeeded()
await shot('plan')
await click('savePlan')
await p.locator('#sharing').waitFor();await p.reload();await p.locator('[data-op="repeat"]').waitFor()
await click('repeat');await click('unscored');await p.getByText('走一小段',{exact:true}).waitFor()
await click('event','accept');await click('event','finish');await click('after','0:2');await click('rate');await p.getByText('这一轮，做完了。').waitFor()
await click('week');await shot('week');await click('moveWeek','-1');await click('thisWeek')
await click('library');await p.locator('#search').fill('燕麦');await click('story','3')
await shot('article')
await click('choose');await click('unscored');await click('event','accept');await click('event','finish')
await click('after','0:2');await click('rate'); await p.getByText('这一轮，做完了。').waitFor()
await click('home');await click('family');await shot('profile')
await p.locator('#member input').fill('访客');await p.locator('#member button').click()
await p.locator('.avatar').filter({hasText:'访'}).waitFor()
await click('week');assert.match(await p.locator('.stats').innerText(),/完成 0 件/)
await click('family');await click('profile','0')
await p.locator('.avatar').filter({hasText:'我'}).waitFor()
await p.locator('[data-op="repeat"]').waitFor()
await click('unplan');await p.locator('[data-op="repeat"]').waitFor({state:'hidden'})
await click('family');await click('clearAsk');await click('clear')
await p.locator('#sheet').waitFor({state:'hidden'})
assert.equal(errors.length,0)
console.log('journey ok')
await p.setViewportSize({width:1270,height:890});await p.goto('http://127.0.0.1:8786/web/review.html');assert.equal(await p.locator('#list button').count(),100)
await p.selectOption('#filter','diff');assert.equal(await p.locator('#list button').count(),4);await shot('report')
await p.selectOption('#filter','safety');assert.equal(await p.locator('#list button').count(),8)
await p.selectOption('#filter','');await p.locator('#q').fill('065');await p.locator('#annotation').fill('复评原话');await p.selectOption('#status','需修改');await p.reload();await p.selectOption('#filter','revise');assert.equal(await p.locator('#annotation').inputValue(),'复评原话');await p.setViewportSize({width:375,height:800});await shot('reportMobile')
const download=p.waitForEvent('download');await p.locator('#export').click(); const d=await download;console.log(d.suggestedFilename(),fs.statSync(await d.path()).size);console.log(errors)
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
