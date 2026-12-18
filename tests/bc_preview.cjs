'use strict';
const {chromium}=require('playwright-core');
const fs=require('node:fs');
const {url,device,token,check}=JSON.parse(fs.readFileSync(0,'utf8'));
(async()=>{
 const b=await chromium.launch({channel:process.env.S01_CHANNEL||'msedge',headless:check});
 try {
  const p=await b.newPage({viewport:{width:490,height:850},permissions:[]});
  await p.goto(url+'/');
  await p.evaluate(({token,device})=>{
    document.querySelector('a[href^="tel"]').addEventListener('click',e=>e.preventDefault());
    window.connectBedside(token,device);
  },{token,device});
  await p.locator('#progress').filter({hasText:'0 件'}).waitFor();
  if(check){
    await p.locator('[data-choice]').first().click();
    await p.locator('#review').click();
    await p.locator('#send').click();
    await p.locator('#done').click();
    await p.locator('#receipt .summary').waitFor();
    await p.locator('#progress').filter({hasText:'1 件'}).waitFor();
    await p.locator('#exit').click();
    await p.locator('#status').filter({hasText:'已撤销'}).waitFor();
    console.log('preview: authenticated simulation, receipt and logout OK');
  }else{
    await p.waitForEvent('close',{timeout:0});
  }
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
