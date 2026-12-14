// Disposable browser profile only. Run with a local Playwright and Edge.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const path=require('node:path')
const fs=require('node:fs')
const offline=process.argv.includes('--offline')
const entry=offline?require('node:url').pathToFileURL(path.join(__dirname,'../docs/one-thing/index.html')).href:'http://127.0.0.1:18943/'
const output=path.resolve(process.env.PARTNER_DIST||path.join(__dirname,'dist'),'sites-qa')
fs.mkdirSync(output,{recursive:true})
async function main(){
 const server=require('node:http').createServer((req,res)=>{
   const name=req.url==='/'?'index.html':req.url.slice(1)
   if(!/^(?:index\.html|web\/[a-z]+\.(?:js|css))$/.test(name)){res.writeHead(404);res.end();return}
   const file=path.join(__dirname,'../三引擎/static',name)
   if(!fs.existsSync(file)){res.writeHead(404);res.end();return}
   res.setHeader('Content-Type',({'.css':'text/css','.js':'text/javascript','.html':'text/html'})[path.extname(name)]+'; charset=utf-8')
   res.end(fs.readFileSync(file))
 })
 if(!offline){
   await new Promise(resolve=>server.listen(18943,'127.0.0.1',resolve))
   server.unref()
 }
 const browser=await chromium.launch({channel:'msedge',headless:true})
 try{
   const p=await browser.newPage({viewport:{width:412,height:870}})
   p.setDefaultTimeout(12000)
   const errors=[]
   p.on('pageerror',e=>{errors.push(e);console.log(e.message)})
   const requests=[]
   p.on('request',r=>requests.push(r))
   p.on('response',r=>{if(!r.ok() && r.status()!==304)errors.push(r.status()+' '+r.url())})
   const shot=async n=>p.screenshot({path:path.join(output,n+'.png'),animations:'disabled'})
   const click=(op,v)=>p.locator('[data-op="'+op+'"]'+(v!==undefined?'[data-v="'+v+'"]':'')).first().click()
   await p.goto(entry)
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

   await p.setViewportSize({width:1280,height:880})
   await p.locator('#sharing').fill('现在突然一侧手脚无力，我想打卡。')
   await click('interpret')
   await p.getByText('请立即求助',{exact:true}).waitFor()
   await click('fresh')
   await p.locator('#sharing').fill('我只是想说说，别给我任务')
   await click('interpret')
   await p.getByText('我在听',{exact:true}).waitFor()
   await click('fresh')
   await p.locator('#sharing').fill('我昨天买了一双新鞋。')
   await click('interpret')
   await p.getByText('再说一点就好',{exact:true}).waitFor()
   await click('fresh')
   await click('example','mov')
   await click('interpret')
   await p.getByText('我听到的是…',{exact:true}).waitFor()
   await click('unscored')
   await click('event','accept')
   await click('event','finish')
   await click('after','0:1');await click('rate')
   await p.locator('.ledger').waitFor()
   assert.equal(await p.locator('#planTime').count(),0)
   await click('home');await shot('desktop')
   assert.deepEqual(errors,[])
   assert.ok(requests.every(r=>r.method()==='GET'&&(offline?r.url()===entry:new URL(r.url()).origin==='http://127.0.0.1:18943')&&['document','script','stylesheet'].includes(r.resourceType())))
   console.log('PASS: full local journey, 3 engines, 6/9, repeat, week, family, delete, interruption. Static GETs only:',requests.length)
 }finally{await browser.close();if(!offline)server.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
