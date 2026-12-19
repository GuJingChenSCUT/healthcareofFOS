const fs=require('node:fs'), sharp=require('sharp');
const src='../../healthcareofFOS/', out='../../output/BayCare-v1/', app='preview/prototype/';
const read=file=>fs.readFileSync(file,'utf8').replaceAll('\r\n','\n');
const write=(file,data)=>fs.writeFileSync(file,data);
const template=file=>read(require('node:path').join(__dirname,file));
const doc=read(src+'docs/index.html');
const between=(str,a,b)=>str.slice(str.indexOf(a),str.indexOf(b,str.indexOf(a)));
const entry=doc.slice(0,doc.indexOf('  </svg>')).replace('#126c62','#f6fbf6').replace('床边顾问 · 就做这一件','床边顾问 · 湾区版设计初稿');
const icons=(html)=>html.replace(/@([a-z-]+)@/g,(_,name)=>'<svg class="ico '+name+'" aria-hidden="true"><use href="#i-'+name+'"/></svg>');
const content=icons(template('layout.html')+'\n'+template('consult.html').replace('@RECOVERY@',between(doc,'<section class="mic-rescue"','<form class="composer"')));
const ui=entry+content+'\n'+doc.slice(doc.indexOf('    <section id="workflow-view"'));
const screen=ui.replace('只统计本人确认的小事，不能用来判断健康状况。','只统计本人确认的行动，不代表健康状况。').replace(/<a class="dial-btn".*?<\/a>\s*<small class="dial-note">.*?<\/small>/,'<button type="button" class="dial-btn" disabled>设计预览 · 拨号已停用</button><small class="dial-note">本页不会拨号。紧急情况请使用电话求助。</small>');
write('preview/index.html',screen);
const actions=read(src+'docs/prototype/actions.js');
write(app+'actions.js',actions.replace(between(actions,'    const totals=','    out.replaceChildren'),template('summary.js')+'\n'));
let js=read(src+'docs/prototype/bedside.js');
js=js.replace(between(js,'  const bars =','  const examples='),template('interaction.js')+'\n')
 .replace("draft.placeholder='例如，我今天失眠了…'","draft.placeholder='写下你的感受，或粘贴医嘱原文…'")
 .replace("displayTurn(option.label,result);return;","if (done) result.completed=reply.card;\n            displayTurn(option.label,result);return;")
 .replace('    if (reply.parts) {',template('finish.js')+'\n    if (reply.parts) {')
 .replace("    if (reply.options?.length) {", "    if (reply.options?.length) {")
 .replace("    const panel = document.querySelector('.talk-panel');","    const panel = document.querySelector('.talk-panel');")
 .replace("    addMessage('assistant',reply);\n    draft.placeholder", "    addMessage('assistant',reply);\n    draft.placeholder");
write(app+'bedside.js',require('./home.cjs')(js));
const base=read(src+'docs/prototype/bedside.css');
const css=[between(base,'* { box-sizing','.topbar {'),between(base,'.consult-access {','.chat-log {'),between(base,'.answer-parts {','.composer {'),between(base,'.modal {','.chat-log.reviewing-sleep {'),between(base,'.sleep-review .answer-parts {','#nav-consult {'),between(base,'#trial-dialog p,','#chat-log:has'),template('bay.css')].join('\n');
write(app+'bedside.css',css);
(async()=>{
  let inline=css;
  for(const img of ['river','river-mobile','topics']){
    const file=app+img+'.webp';
    if(!fs.existsSync(file))await sharp(out+'art/'+img+'.png').webp({quality:90,effort:5}).toFile(file);
    inline=inline.replaceAll('url('+img+'.webp)','url(data:image/webp;base64,'+fs.readFileSync(file).toString('base64')+')');
  }
  const scripts=[];
  const page=screen.replace(/<link rel="stylesheet".*?>/,()=>'<style>\n'+inline+'\n</style>')
    .replace(/  <script defer src="\.\/prototype\/([\w-]+\.js).*?<\/script>\n/g,(_,file)=>{
      const s=read(app+file).replaceAll('bedside.activity.v1','baycare.preview.v1.activity').replaceAll('bedside-sleep-trial','baycare-preview-v1-sleep');
      if(/<\/script/i.test(s))throw Error(file);
      scripts.push('<script>\n'+s+'\n</script>');return '';
    }).replace('</body>',()=>scripts.join('\n')+'\n</body>');
  if(scripts.length!==17 || /KE-\d{3}|ke-rules\.json|<script [^>]*src=|window\.BedsideActionApi\s*=|tel:120/.test(page))throw Error('Preview configuration '+scripts.length);
  write(out+'index.html',page+'\n<!--\n'+(read(src+'NOTICE.md')+'\n'+read(src+'LICENSE')).replaceAll('--','—')+'\n-->\n');
  console.log('Saved local preview',Buffer.byteLength(page));
})().catch(e=>{console.error(e);process.exitCode=1});
