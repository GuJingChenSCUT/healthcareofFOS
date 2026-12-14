// Only start a browser recognition session following a deliberate tap.
export function speech({hint,changed,submit}){
  const Recognition=window.SpeechRecognition||window.webkitSpeechRecognition
  let active=null,timer
  function cancel(message){
    if(!active)return
    const previous=active
    active=null
    clearTimeout(timer)
    try{previous.abort()}catch{}
    hint(message||'')
    changed()
  }
  function start(){
    if(active)return
    if(!Recognition)return hint('此浏览器不支持语音识别。可以用键盘上的语音输入，或直接打字。')
    try{
      const session=new Recognition()
      active=session
      session.lang='zh-CN'
      session.interimResults=true
      session.continuous=false
      session.onstart=()=>{if(session===active)hint('正在听，说完后请核对文字。')}
      session.onresult=event=>{
        if(session!==active)return
        const text=Array.from(event.results).filter(r=>r.isFinal).map(r=>r[0].transcript).join('').trim()
        if(!text)return
        cancel()
        submit(text.slice(0,500))
        if(text.length>500)hint('只填入了前 500 字，请核对后再继续。')
      }
      session.onerror=event=>{
        if(session!==active)return
        const messages={'not-allowed':'没有取得麦克风权限，请检查浏览器设置。','no-speech':'没听到声音，请再说一次。','network':'语音识别连接失败，可改用键盘输入。'}
        cancel(messages[event.error]||'暂时无法识别语音，可以先打字。')
      }
      session.onend=()=>{if(session===active)cancel('没听清这句话，请再说一次。')}
      session.start()
      changed()
      hint('请允许浏览器使用麦克风。')
      timer=setTimeout(()=>cancel('本次收音已结束。'),30000)
    }catch{cancel('暂时无法收音，请先打字。')}
  }
  function finish(){
    if(!active)return
    try{active.stop();hint('正在转写…')}catch{cancel('已停止收音。')}
  }
  return {start,finish,cancel,get phase(){return Boolean(active)}}
}
