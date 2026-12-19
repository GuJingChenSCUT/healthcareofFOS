    if(reply.completed) {
      row.classList.add('completed');
      const note=element('div','award');
      const mark=element('span','mark');
      mark.append(icon('check'));
      const words=element('div','award-copy');
      const title=element('h3','','今日打卡完成');
      title.append(element('span','seal','好嘢'));
      words.append(title,element('p','',reply.completed.title));
      note.append(mark,words);
      bubble.replaceChildren(note,element('p','receipt',reply.text));
      const week=element('button','text-btn','查看近七天');
      week.type='button';week.append(icon('arrow'));
      week.onclick=()=>byId('week-open').click();
      bubble.append(week);
    }