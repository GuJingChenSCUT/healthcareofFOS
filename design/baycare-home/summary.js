    const totals=document.createElement('div');
    totals.className='week-totals';
    for(const k of ['rec','nut','mov']){
      const total=document.createElement('div');
      total.className=k;
      const image=document.createElement('i');
      image.className='spot';
      const label=document.createElement('span'), number=document.createElement('b');
      label.textContent=labels[k];
      number.textContent=events.filter(e=>e.engine===k).length+' 件';
      total.append(image,label,number);
      totals.append(total);
    }
