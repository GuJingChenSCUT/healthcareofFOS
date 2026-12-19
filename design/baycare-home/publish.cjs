const {chromium}=require('playwright'),{pathToFileURL}=require('node:url'),fs=require('node:fs'),assert=require('node:assert/strict');
const out='../../output/BayCare-v1/',file=pathToFileURL(out+'index.html').href;
(async()=>{
 const b=await chromium.launch({channel:'msedge',headless:true});
 try{
 const page=async(width,height,scale=1)=>{
   const p=await b.newPage({viewport:{width,height},deviceScaleFactor:scale,locale:'zh-CN',isMobile:width<760,hasTouch:width<760});
   p.on('pageerror',e=>console.log('ERROR',e.message));
   p.setDefaultTimeout(5000);
   return p;
 };
 const screen=async(p,path,fullPage=false)=>{await p.evaluate(()=>document.fonts.ready);return p.screenshot({path,animations:'disabled',fullPage})};
 const d=await page(1440,970,1.5);
 await d.goto(file);await screen(d,out+'desktop.png',true);
 const m=await page(390,844,2);
 await m.goto(file);
 const images=[];
 const snap=async(name)=>images.push((await screen(m,'checks/'+name+'@2.png')).toString('base64'));
 await snap('home');await m.click('[data-topic=water]');await m.waitForSelector('.one-card');await snap('action');
 await m.click('[data-choice=activity-done]');await snap('success');
 await m.click('.completed .text-btn');await m.waitForSelector('.days .lit');await screen(m,out+'week.png');
 const board=await page(1370,1000,1.5);
 const labels=['说说今天的状态','看看行动卡','完成打卡'];
 const html='<html lang="zh-CN"><meta charset="utf-8"><style>body{margin:0;background:linear-gradient(120deg,#e4f0e7,#f6f8ee 60%,#e3f1e9);display:flex;justify-content:space-evenly;color:#194d40;font-family:"Noto Serif SC",serif}article{width:390px}header{height:101px;display:flex;gap:14px;align-items:center;justify-content:center;font-size:24px;font-weight:700;letter-spacing:.06em}b{color:#996423;font-size:18px;font-weight:600}img{width:390px;border-radius:26px;box-shadow:0 0 0 5px #fffefb,0 0 0 6px #204c3a12,0 20px 38px #0e4f3512}</style><body>'+images.map((img,i)=>'<article><header><b>0'+(i+1)+'</b>'+labels[i]+'</header><img src="data:image/png;base64,'+img+'"></article>').join('')+'</body></html>';
 await board.setContent(html);await screen(board,out+'mobile-flow.png');
 await board.screenshot({path:'checks/flow.png',scale:'css'});
 const demo=await page(1320,850);
 await demo.goto(pathToFileURL(out+'mobile.html').href);
 await screen(demo,'checks/demo.png');
 const f=demo.frameLocator('iframe');
 await f.locator('[data-topic=water]').click();await f.locator('[data-choice=activity-done]').click();await f.locator('.completed .text-btn').click();await f.locator('.days .lit').waitFor({state:'visible'});console.log('PASS mobile demo');
 const plain=await page(350,740);
 await plain.addInitScript(()=>{Object.defineProperty(window,'webkitSpeechRecognition',{value:undefined});Object.defineProperty(window,'SpeechRecognition',{value:undefined})});
 await plain.goto(file);await screen(plain,'checks/nomic.png');
 assert(await plain.locator('#main-action').isDisabled());
 await plain.fill('#draft','我今天坐得太久了');await plain.click('#main-action');
 await plain.waitForSelector('.one-card.mov');assert.equal(await plain.locator('#audio-dialog[open]').count(),0);
 console.log('PASS home text send without speech recognition');
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})