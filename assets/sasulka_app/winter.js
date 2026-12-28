const Winter = (() => {
  const skins = [
    ['Хрустальная','С начала игры',()=>true,'#ecfeff #b0f6ff #4f9cbd #dcfbff'],
    ['Снежная','Сними лёд на корнизе',p=>p.record>0,'#fff #f3fbff #a6b8ee #fff'],
    ['Изумрудная','Собери 3 снежинки',p=>p.completed.length>=3,'#ecfff7 #60ffc9 #009876 #baffdf'],
    ['Северное сияние','Собери 12 капель',p=>p.drops>=12,'#bcfffa #64ffc9 #9062f5 #daabff'],
    ['Радужная','Пройди 3 испытания дня',p=>p.days.length>=3,'#ffb3cf #ffde72 #65e9ce #aba3ff'],
    ['Космическая','Собери 12 снежинок',p=>p.completed.length>=12,'#fff #c6a9ff #6242c8 #f092ea'],
    ['Золотая','Собери все 24 снежинки',p=>p.completed.length>=24,'#fff8d7 #ffe29c #a96e3e #fff1be']
  ];
  const ranks = ['Первая капля','Ледяной мастер','Хранитель метели','Повелитель зимы'];
  const rank = p => ranks[Number(p.completed.length>=3)+Number(p.completed.length>=8)+Number(p.completed.length>=24)];
  function allowed(p,i){
    return i===0 || (p.record>0 && p.completed.length>=i-1) || p.completed.some(s=>s.startsWith(IceDrop.levels[i].id+'-')) ||
      p.won.includes(IceDrop.levels[i].id) || (i===9 && p.ravineRecord>0);
  }
  function daily(date = new Date()){
    const day = Math.floor(Date.UTC(date.getFullYear(),date.getMonth(),date.getDate())/86400000);
    return {day,seed:1+(day*48271)%999999998,item:IceDrop.levels[1+(day*5)%8]};
  }
  // Decorations and interactions are confined to the client campaign.
  function prepare(level,state){
    state.drops=0;
    state.items=(level.gates||[]).map(({x,y},i)=>({x,y,kind:i===1?'frost':'drop'}));
    state.nextSound=0;
    state.warning=false;
  }
  function interact(s,fx){
    for(const item of s.items){
      if(item.at!==undefined || Math.hypot(s.x-item.x,s.y-item.y)>13) continue;
      item.at=s.time;
      if(item.kind==='drop') s.drops++;
      else s.frozenUntil=s.time+3;
      fx(item.kind);
    }
    if(s.time<s.frozenUntil) s.cracks=0;
  }
  return {skins,rank,allowed,daily,prepare,interact};
})();
