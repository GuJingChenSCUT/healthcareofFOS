import { createApp } from 'vue'
import App from './App.vue'
import 'vant/es/style/base.css'
import 'vant/es/button/index.css'
import './style.css'

let connected
document.getElementById('sos').onclick=()=>{
  document.getElementById('help').hidden=false
  document.getElementById('urgent').focus()
  connected?.help()
}
window.connectBedside=(token, device)=>{
  if (connected || typeof token!=='string' || !token || !device) return false
  connected=createApp(App,{session:()=>[token,device]}).mount('#app')
  token=device=''
  return true
}
