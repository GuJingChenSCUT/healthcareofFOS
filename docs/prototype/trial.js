/* Public web version. Recordkeeping stays in the browser. No model keys or private mappings. */
window.BedsideTrial = (() => {
  const $ = id => document.getElementById(id);
  const examples = {
  "summary": "我想和您聊聊这段时间的睡眠。出现的频率是「{frequency}」，最困扰我的是「{pattern}」，白天的情况是「{impact}」。",
  "night": "是偶尔一晚没睡好，还是最近好几晚都这样？",
  "impact": "白天精神怎么样？有没有影响日常活动？",
  "repeat": "这段时间没睡好，白天做事受影响吗？",
  "order": "刚才的医嘱可以接着看。要先说说这次睡眠的事吗？",
  "nut": "说到平时的饮食，先看看今天做这一件合不合适。",
  "rec": "说到休息，先从一个小细节说起吧。",
  "mov": "关于日常活动，先看一件自己方便做的小事。",
  "clarify": "我还没弄清您最在意的事。您想从吃饭、活动还是休息聊起？"
};
  const staticOnly = document.documentElement.dataset.demo==='1'||new URLSearchParams(location.search).get('demo')==='1';
  const development = Boolean(window.BedsideActionApi);
  let root = '';
  if(!staticOnly && !development && window.BedsidePublicOrigin){
    try {
      const u=new URL(window.BedsidePublicOrigin);
      if(u.origin===window.BedsidePublicOrigin && (u.protocol==='https:' ||
         (location.hostname==='127.0.0.1' && u.hostname==='127.0.0.1' && u.origin===location.origin)))
        root=u.origin+'/bedside-api';
    }catch{}
  }
  let active=false, ready={}, spoken=false, changing=false, onChange=()=>{}, statusAbort;
  const trial=$('trial-dialog'), audio=$('audio-dialog');
  const privacy=()=>{
    $('trial-info').textContent=development?'当前使用本机开发服务。':root?
      '可选服务位于 '+new URL(root).host+'。授权仅在本页有效，可随时切回本机示例。':
      '当前为本机示例。文字和点选在浏览器处理，AI 示例已预先生成。';
    $('trial-data').textContent=development?'已确认的睡眠记录保存在试用服务中。删除记录后再清理浏览器数据。':
      root?'开启后，本次提问会发送到试用服务器匹配行动。仅将通用措辞选项交给模型，原话、语音、已存记录和规则均不发给模型。回访在本机完成。':
      '未连接在线规则服务，不向模型发送本次问询。';
    $('trial-voice').textContent='使用语音需另行允许。浏览器识别可能使用厂商服务。在线转写仅处理主动录制或选取的音频。';
    $('trial-storage').hidden=development;
    $('trial-enable').hidden=!root||active;
    $('trial-disable').hidden=!root;
    trial.showModal();
  };
  function label(){
    $('trial-mode').textContent=active?'在线试用 · 已开启':root?'开启在线试用':development?'本机服务':'本机示例';
    $('trial-mode').classList.toggle('online',active);
  }
  const closeTrial=()=>{statusAbort?.abort();trial.close()};
  $('trial-mode').onclick=$('privacy-open').onclick=privacy;
  $('trial-close').onclick=closeTrial;
  trial.onclose=()=>statusAbort?.abort();
  $('trial-enable').onclick=async()=>{
    if(!root||changing)return;
    changing=true;
    const req=statusAbort=new AbortController();
    const timer=setTimeout(()=>req.abort(),7500);
    $('trial-info').textContent='正在检查连接…';
    try {
      const r=await fetch(root+'/status',{signal:req.signal,cache:'no-store',credentials:'omit',redirect:'error'});
      if(!r.ok)throw Error();
      const s=await r.json();
      if(s.mode!=='online'||s.release!=='1.1.0')throw Error();
      if(req.signal.aborted||!trial.open)return;
      ready=s;active=true;spoken=false;label();closeTrial();onChange();
    }catch{
      $('trial-info').textContent='暂时无法连接完整服务。可继续使用本机示例。';
    }finally{clearTimeout(timer);changing=false;}
  };
  $('trial-disable').onclick=()=>{active=false;ready={};spoken=false;label();closeTrial();onChange()};
  label();

  function audioAccess(start,mode){
    if(spoken||development||mode==='unavailable'){start();return;}
    $('audio-notice').textContent=active&&ready.voice?
      '本次录音会发给试用服务器进行中文转写，不保存录音。最多 30 秒。':
      '将使用浏览器语音识别，声音可能由浏览器厂商处理。'+(active?'识别的文字还会送往试用服务器。':'');
    $('audio-ok').onclick=()=>{audio.close();spoken=true;start()};
    $('audio-skip').onclick=()=>audio.close();
    audio.showModal();
  }

  function recovery(reason,canCheck,canPick){
    const ua=navigator.userAgent;
    const apple=/iPhone|iPad|iPod/.test(ua)||(/Macintosh/.test(ua)&&navigator.maxTouchPoints>1);
    const embedded=/MicroMessenger|QQ\/|DingTalk|Weibo|AlipayClient|\bwv\b/i.test(ua)||window.self!==window.top;
    const open=apple?'Safari':'Chrome';
    let headline='麦克风没有开启', message='';
    if(!window.isSecureContext)message='当前地址不支持网页直接收音。请复制下方试用链接，在系统浏览器中用 HTTPS 打开。';
    else if(embedded)message='当前应用内的浏览器可能限制收音。请点右上角菜单，选择在 '+open+' 中打开，或复制链接。';
    else if(reason==='NotReadableError')message='麦克风可能正被通话或其他应用使用。请先结束占用，再试一次。';
    else if(reason==='NotFoundError'||reason==='audio-capture')message='未找到可用的麦克风。请检查耳机连接和系统输入设备。';
    else if(['network','service-not-allowed','unavailable','transcription'].includes(reason)){
      headline='语音识别暂不可用';
      message=reason==='transcription'?'没能转写录音。请检查网络，或试一段较短的清晰录音。':
        '语音服务未开放或连接失败。可换用 '+open+'，或直接点选下方问题。';
    }else if(apple)message='在 Safari 的页面菜单里打开网站设置，允许本网站使用麦克风。若仍未开启，再检查系统设置中浏览器的麦克风权限。';
    else if(/Android/i.test(ua))message='在 Chrome 地址栏旁打开网站权限，允许麦克风。再到手机设置的应用权限中，允许浏览器使用麦克风。';
    else message='请检查地址栏中的网站麦克风权限和系统的麦克风权限。若都已开启，浏览器的语音识别服务也可能受限。';
    $('mic-title').textContent=headline;
    $('mic-steps').textContent=message;
    $('mic-pick').hidden=!canPick;
    $('mic-retry').hidden=!canCheck;
    $('mic-rescue').hidden=false;
    $('mic-rescue').scrollIntoView({block:'nearest'});
  }
  $('mic-copy').onclick=async()=>{
    const link='https://gujingchenscut.github.io/healthcareofFOS/';
    try{await navigator.clipboard.writeText(link);$('mic-steps').textContent='链接已复制。请在系统浏览器中粘贴打开。'}
    catch{$('mic-steps').textContent='请长按复制 '+link}
  };
  $('mic-type').onclick=()=>{$('mic-rescue').hidden=true;$('draft').focus()};

  async function request(path,body,signal,binary=false){
    if(!active)throw Error('offline');
    return fetch(root+path,{method:'POST',signal,cache:'no-store',credentials:'omit',redirect:'error',
      headers:{'X-Bedside-Consent':binary?'audio-v1':'trial-v1',
        'Content-Type':binary?'application/octet-stream':'application/json'},
      body:binary?body:JSON.stringify(body)});
  }

  function sceneFor(reply,session){
    if(reply.urgent||reply.pause||reply.source||reply.saveSleep)return '';
    if(reply.sleepReview && session.sleep?.action && session.sleep.action!=='wake_time')return 'summary';
    if(session.sleep?.step==='invite' && session.orderReply)return 'order';
    if(session.sleep?.step==='frequency')return 'night';
    if(session.sleep?.step==='daytime')return /反复|经常|连续|多晚/.test(session.sleep.frequency)?'repeat':'impact';
    if(reply.card?.status==='fallback')return 'clarify';
    if(reply.card?.status==='card')return reply.card.engine;
    return '';
  }
  function present(reply,scene,line,tag){
    if(!line)return reply;
    if(scene==='summary'){
      const values={pattern:reply.parts[3][1].replace(/^标记「|」$/g,''),frequency:reply.parts[1][1],impact:reply.parts[2][1]};
      return {...reply,ai:tag,summary:line.replace(/\{(pattern|frequency|impact)\}/g,(_,key)=>values[key])};
    }
    if(scene==='clarify')return {text:line,ai:tag,options:[
      {label:'忙忘了喝水',value:'我忙起来总忘喝水'},{label:'坐得太久了',value:'我坐得太久了'},
      {label:'我今天失眠了',value:'我今天失眠了'}]};
    return {...reply,text:line,ai:tag};
  }
  async function phrase(scene,style,signal){
    if(!active||!ready.expression)return '';
    try{
      const r=await request('/express',{scene,style},signal);
      if(!r.ok)return '';
      const data=await r.json();
      return data.ai===true&&typeof data.text==='string'&&data.text.length<=128?data.text:'';
    }catch{return ''}
  }
  return {get online(){return active}, get voice(){return active&&ready.voice===true},
    get expression(){return active&&ready.expression===true},set changed(fn){onChange=fn},
    get modal(){return trial.open||audio.open},close(){if(trial.open)closeTrial();if(audio.open)audio.close();$('mic-rescue').hidden=true},
    reset(){spoken=false},request,audioAccess,recovery,sceneFor,present,phrase,
    sample(reply,scene){return present(reply,scene,examples[scene],'AI 预生成示例')}};
})();
