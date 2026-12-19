  const toolsMenu=byId('tools');
  function localDate() {
    const now=new Date();
    byId('bay-date').textContent=(now.getMonth()+1)+'月'+now.getDate()+'日'+'  ·  星期'+'日一二三四五六'[now.getDay()];
    byId('bay-date').dateTime=[now.getFullYear(),String(now.getMonth()+1).padStart(2,'0'),String(now.getDate()).padStart(2,'0')].join('-');
  }
  localDate();
  window.addEventListener('pageshow',localDate);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)localDate();});
  document.addEventListener('click',event=>{
    if(!event.target.closest('#tools summary')) toolsMenu.open=false;
  });
  document.addEventListener('focusin',event=>{
    if(!toolsMenu.contains(event.target)) toolsMenu.open=false;
  });
  document.addEventListener('keydown',event=>{
    if(event.key==='Escape'&&toolsMenu.open){
      toolsMenu.open=false;toolsMenu.querySelector('summary').focus();
    }
  });
  for(const item of document.querySelectorAll('a[href="#consult"]')) {
    item.addEventListener('click',()=>{
      window.scrollTo(0,0);
      if(!byId('consult-view').hidden && document.body.classList.contains('in-session')) log.scrollTop=log.scrollHeight;
    });
  }