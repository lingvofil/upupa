(() => {
  const byId = id => document.getElementById(id);
  function text(id, value) {
    const element = byId(id);
    if (element.textContent !== value) element.textContent = value;
  }

  const canvas = byId('ice-view');
  const helpDialog = byId('help-dialog');
  let telegram;
  const pourButton = byId('pour');
  const harvestButton = byId('harvest');
  const levels = IceDrop.levels;
  const saveKey = 'upupa:sasulka:drop:v1';
  const soundKey = 'upupa:sasulka:sound';
  const fixedStep = IceDrop.step;
  const keys = new Set();
  const scene = createDropScene(canvas, draw);
  let progress = readProgress();
  let level;
  let state;
  let pointer = null;
  let fall = null;
  let celebration = 0;
  let audio;
  let muted = false;
  let frame = 0;
  let previousFrame = 0;
  let accumulator = 0;
  let runCommands;
  const finishLevels = levels.filter(item => !IceDrop.ranksByLength(item));

  const world = byId('world');
  const wardrobe = byId('wardrobe');
  const positions = [[56,389],[180,373],[304,374],[252,265],[98,286],[56,176],[180,174],[304,166],[250,53],[102,65]];
  const marks = [
    'M3 16L20 4L37 16M8 16H32L28 32L24 16L18 37L13 16L10 26Z',
    'M6 28Q11 24 11 16A9 9 0 0 1 29 16Q29 24 34 28ZM17 32Q20 38 23 32M20 5V3',
    'M20 3L10 15H15L6 24H12L3 32H37L28 24H34L25 15H30ZM20 32V38',
    'M3 19L13 9L23 19H20V34H6V19ZM18 13L27 4L38 15H35V32H24M11 33V24H15V33',
    'M14 5L3 35M26 5L37 35M20 9V12M20 18V22M20 29V35',
    'M7 13L20 4L33 13ZM10 13L13 29H27L30 13M20 29V37M20 18V24',
    'M4 35V20A16 16 0 0 1 36 20V35H28V20A8 8 0 0 0 12 20V35ZM20 4V12',
    'M4 5L14 12V28L4 35ZM36 5L26 12V28L36 35ZM14 28H26M9 15V18M31 15V18',
    'M3 20Q16 7 20 13Q24 7 37 20Q20 39 3 20ZM3 20Q20 16 37 20',
    'M2 32L14 9L20 21L27 4L38 32ZM9 19L13 21L17 16M23 15L28 18L32 14'
  ];
  let today=null;
  let nextIndex=0;
  let skin=0;
  const buttons = levels.map((item,i)=>{
    const b=document.createElement('button');
    b.type='button';
    b.style.left=positions[i][0]/3.6+'%';
    b.style.top=positions[i][1]/4.6+'%';
    b.innerHTML='<svg viewBox="0 0 40 40" aria-hidden="true"><path d="'+marks[i]+'"/></svg><span>'+item.name+'</span><small></small>';
    b.onclick=()=>travel(i);
    byId('roofs').append(b);
    return b;
  });

  function travel(i){
    if (!Winter.allowed(progress,i)) {
      text('map-tip',progress.record ? 'Для «'+levels[i].name+'» нужно ❄ '+(i-1)+'. Пройди новую сложность.' : 'Сначала вырасти и сними сасульку на корнизе.');
      return;
    }
    if(i>0 && i<9){
      const option=Object.keys(IceDrop.difficulties).find(d=>!progress.completed.includes(levels[i].id+'-'+d));
      if(option) byId('difficulty').value=option;
    }
    select(levels[i]);
  }
  function updateDaily(){
    text('daily',progress.days.includes(Winter.daily().day)?'Испытание дня ✓':'Испытание дня');
  }
  function showMap(){
    suspend();
    world.hidden=false;
    byId('play').hidden=true;
    byId('home').hidden=true;
    updateTabs();
    const unfinished=levels.findIndex((l,i)=>Winter.allowed(progress,i) && (i===0?!progress.record:i===9?!progress.ravineRecord:
      !progress.completed.some(c=>c.startsWith(l.id+'-'))));
    nextIndex=unfinished>=0?unfinished:levels.findIndex((l,i)=>i>0&&i<9&&progress.completed.filter(c=>c.startsWith(l.id+'-')).length<3);
    if(nextIndex<0) nextIndex=9;
    buttons.forEach((b,i)=>b.setAttribute('aria-pressed',String(i===nextIndex)));
    text('continue',(progress.record?'Продолжить':'Начать')+' · '+levels[nextIndex].name+'  ›');
    text('rank',Winter.rank(progress));
    text('flakes','❄ '+progress.completed.length+' / 24');
    text('drops','Капли · '+progress.drops);
    text('map-tip',progress.completed.length===24?'Вся деревня пройдена. Золотой лёд в коллекции!': !progress.record?'Сними первую сасульку, чтобы открыть «Званок»':progress.completed.length<8?'Новая сложность даёт ❄ и открывает путь дальше':'Собери 24 снежинки для золотого льда');
    updateDaily();
    window.scrollTo(0,0);
  }
  byId('home').onclick=showMap;
  byId('continue').onclick=()=>travel(nextIndex);
  byId('daily').onclick=()=>{
    const d=Winter.daily();
    byId('difficulty').value='easy';
    select(d.item,d.seed,d.day);
  };
  function renderSkins(){
    byId('skins').replaceChildren(...Winter.skins.map(([name,condition,enabled,colors],i)=>{
      const b=document.createElement('button');
      b.disabled=!enabled(progress);
      b.setAttribute('aria-pressed',String(i===progress.skin));
      b.innerHTML='<i style="background:linear-gradient(130deg,'+colors.replaceAll(' ',',')+')"></i><b>'+name+'</b><small>'+(b.disabled?condition:i===progress.skin?'Выбрано':'Выбрать')+'</small>';
      b.onclick=()=>{
        progress.skin=i;
        skin=i;
        save();renderSkins();draw();
      };
      return b;
    }));
    const badges=[
      ['Первая добыча',progress.record>0,'Сними сасульку'],
      ['Мастер трассы',finishLevels.some(l=>Object.keys(IceDrop.difficulties).every(d=>progress.completed.includes(l.id+'-'+d))),'Пройди три сложности одной трассы'],
      ['Покоритель ущелья',progress.ravineRecord>=100,'Достигни 100 см в ущелье'],
      ['Вся деревня',finishLevels.every(l=>progress.completed.some(c=>c.startsWith(l.id+'-'))),'Пройди восемь трасс с целью']
    ];
    byId('badges').replaceChildren(...badges.map(([label,won,hint])=>{
      const li=document.createElement('li');
      li.textContent=(won?'✓ ':'◇ ')+label+(won?'':' · '+hint);
      li.classList.toggle('earned',won);
      return li;
    }));
    text('achievements',Winter.rank(progress)+' · ❄ '+progress.completed.length+'/24 · Капли: '+progress.drops+' · Дней с победой: '+progress.days.length);
  }
  byId('collection').onclick=()=>{suspend();renderSkins();wardrobe.showModal()};
  wardrobe.onclose=resume;

  function finishIds(){
    return levels.filter(l=>!IceDrop.ranksByLength(l)).flatMap(l=>Object.keys(IceDrop.difficulties).map(d=>l.id+'-'+d));
  }
  function readProgress() {
    try {
      const saved = JSON.parse(localStorage.getItem(saveKey));
      const record = Number.isFinite(saved?.record) && saved.record >= 0 ? saved.record : 0;
      const ravineRecord = Number.isFinite(saved?.ravineRecord) && saved.ravineRecord >= 0 ? saved.ravineRecord : 0;
      const won = levels.filter(item => Array.isArray(saved?.won) && saved.won.includes(item.id)).map(item => item.id);
      const completed=finishIds().filter(key=>Array.isArray(saved?.completed)&&saved.completed.includes(key));
      return { record, ravineRecord, won, completed, drops:Number.isSafeInteger(saved?.drops)?saved.drops:0,
        days:Array.isArray(saved?.days)?saved.days.filter(Number.isInteger):[], skin:Number.isInteger(saved?.skin)&&Winter.skins[saved.skin]?saved.skin:0,
        selected: saved?.selected, difficulty: saved?.difficulty };
    } catch {
      return { record: 0, ravineRecord: 0, won: [], completed: [], skin:0, drops:0, days:[] };
    }
  }

  function save() {
    const stored = readProgress();
    progress.days=[...new Set([...progress.days,...stored.days])];
    progress.drops=Math.max(progress.drops,stored.drops);
    progress.record = Math.max(progress.record, stored.record);
    progress.ravineRecord = Math.max(progress.ravineRecord, stored.ravineRecord);
    progress.won = [...new Set([...progress.won, ...stored.won])];
    progress.completed = [...new Set([...progress.completed, ...stored.completed])];
    try {
      localStorage.setItem(saveKey, JSON.stringify(progress));
    } catch {
      // The current session still retains results when storage is unavailable.
    }
  }

  function initTelegram() {
    const webApp = window.Telegram?.WebApp;
    if (!webApp || telegram === webApp) return;
    telegram = webApp;
    webApp.ready();
    webApp.expand();
    webApp.onEvent?.('deactivated', suspend);
    webApp.onEvent?.('activated', resume);
  }

  function setDragLock(locked) {
    if (!telegram?.initData || !telegram.isVersionAtLeast?.('7.7')) return;
    if (locked) telegram.disableVerticalSwipes();
    else telegram.enableVerticalSwipes();
  }

  function releasePointer() {
    if (!pointer) return;
    const { surface, id, touch } = pointer;
    pointer = null;
    if (surface.hasPointerCapture(id)) surface.releasePointerCapture(id);
    if (touch) setDragLock(false);
  }

  function clearInput() {
    releasePointer();
    keys.clear();
  }

  function telegramInactive() {
    return telegram?.initData && telegram.isActive === false;
  }

  function suspend() {
    clearInput();
    previousFrame = 0;
    accumulator = 0;
    if (state) renderHud();
    if(document.hidden || telegramInactive()) audio?.suspend().catch(()=>{});
  }

  function select(item, seed = 0, day = null) {
    today=day;
    world.hidden=true;
    byId('play').hidden=false;
    byId('home').hidden=false;
    if(document.activeElement instanceof HTMLElement)document.activeElement.blur();
    text('location',(day!==null?'Сегодня · ':seed?'Случайная · ':'')+item.name);
    window.scrollTo(0,0);
    level = IceDrop.course(item.id, byId('difficulty').value, seed);
    if(!seed) progress.selected = item.id;
    save();
    byId('challenge-title').textContent = level.title;
    byId('instructions').textContent = level.instruction + (level.gates ? ' Капли — для коллекции, облако лечит трещины.' : '');
    const goal = byId('goal');
    goal.textContent = level.target ?? '';
    goal.parentElement.hidden = IceDrop.ranksByLength(level);
    byId('record-line').hidden = !IceDrop.ranksByLength(level);
    byId('difficulty').closest('label').hidden = Boolean(level.endless || day!==null || level.id==="record");
    byId('keyboard-extra').textContent = level.endless ? '← → — направлять лёд · Enter — завершить' :
      level.id === 'record' ? 'Enter — снять' : '← → — направлять лёд';
    byId('control-hint').textContent = level.id === 'record' ?
      'Палец можно держать прямо на поле.' : 'Удерживай на поле или веди вбок саму кнопку.';
    reset();
  }

  function reset() {
    suspend();
    state = IceDrop.start(level, Math.random() * 22);
    runCommands = level.endless ? null : [];
    DropRanking.clearStatus();
    Winter.prepare(level,state);
    skin=progress.skin;
    fall = null;
    celebration = 0;
    byId('active').hidden = false;
    byId('instructions').hidden=false;
    byId('goal').parentElement.hidden=IceDrop.ranksByLength(level);
    byId('finish').hidden = true;
    byId('cameo').hidden = true;
    byId('share-note').textContent = '';
    byId('share-text').hidden = true;
    updateTabs();
    renderHud();
    draw();
  }

  function updateTabs() {
    const record = level.endless ? progress.ravineRecord : progress.record;
    byId('record').textContent = record ? record + ' см' : '—';
    const options = Object.keys(IceDrop.difficulties);
    const completedCount = id => options.filter(option => progress.completed.includes(id + '-' + option)).length;
    buttons.forEach((button, index) => {
      const item = levels[index];
      button.setAttribute('aria-pressed', String(item.id === level.id && !level.seed));
      const count = completedCount(item.id);
      const done = !IceDrop.ranksByLength(item) && count === options.length;
      button.dataset.done = String(done);
      button.dataset.locked=String(!Winter.allowed(progress,index));
      button.querySelector('small').textContent=button.dataset.locked==='true' ? (index===1?'Сними лёд':'❄ '+(index-1)) :
        IceDrop.ranksByLength(item)? ((index?progress.ravineRecord:progress.record)||0)+' см' : '❄'.repeat(count)+'·'.repeat(3-count);
      button.setAttribute('aria-label', done ? item.name + ', пройдены все сложности' : item.name);
    });
    byId('course-progress').hidden = IceDrop.ranksByLength(level) || Boolean(level.seed);
    text('course-progress', 'Пройдено ' + completedCount(level.id) + ' из ' + options.length + ' сложностей');
  }

  function running() {
    return state.status === 'ready' || state.status === 'playing';
  }

  function input() {
    const keySteer = Number(keys.has('ArrowRight')) - Number(keys.has('ArrowLeft'));
    return {
      pour: Boolean(pointer || keys.has('Space')),
      steer: pointer ? (pointer.aim - state.x) / 38 : keySteer,
    };
  }

  function renderHud() {
    byId('pickup').hidden=!state.items.length;
    text('pickup',state.time<state.frozenUntil?'Мороз · '+Math.ceil(state.frozenUntil-state.time)+' с':'Капли · '+state.drops);
    const critical = state.load >= (level.endless ? 80 : 95) || state.cracks >= 7;
    const watch = state.load >= (level.endless ? 45 : 70) || state.cracks >= 1;
    const strongWind = state.wind.force >= .59;
    const wind = byId('wind');
    text('length', IceDrop.cm(state.length) + ' см');
    const windLabel = strongWind ? 'Шквал' : state.wind.warning ? 'Усиливается' : level.endless ? 'Слабый' : 'Тихо';
    const arrow = state.wind.direction > 0 ? ' →' : ' ←';
    text('wind', windLabel + (level.endless ? arrow : ''));
    wind.parentElement.dataset.gust = String(strongWind || state.wind.warning);
    byId('strain').dataset.risk = critical ? 'critical' : watch ? 'watch' : 'steady';
    text('strain-caption', level.endless ? 'Нагрузка на крепление' : 'Крепление');
    text('strain-label', critical ? (level.endless ? 'Отпусти!' : 'Трещит') : watch ? 'Качается' : 'Держится');
    byId('strain-bar').style.width = Math.min(100, Math.round(state.load)) + '%';
    harvestButton.disabled = !IceDrop.canHarvest(state, level);
    harvestButton.hidden = !IceDrop.ranksByLength(level) || !running();
    const harvestLabel = level.endless ? 'Завершить забег' : 'Снять сасульку';
    text('harvest', harvestLabel + (harvestButton.disabled ? ' · от ' + IceDrop.cm(IceDrop.minHarvestLength) + ' см' : ''));
    byId('reset').hidden = state.status === 'ready';
    const pouring = input().pour;
    pourButton.dataset.pouring = String(pouring);
    text('pour', pouring ? 'Лёд растёт…' : 'Удерживай, чтобы растить');
  }

  function draw() {
    if (!state) return;
    scene.draw(level, state, {
      pouring: running() && input().pour,
      aim: pointer?.aim ?? null, fall, motion: state.time + celebration, skin, celebration,
    });
  }

  function schedule() {
    if (!frame) frame = requestAnimationFrame(tick);
  }

  function tick(time) {
    frame = 0;
    if (document.hidden || !world.hidden || wardrobe.open || helpDialog.open || DropRanking.dialog.open || telegramInactive()) {
      previousFrame = 0;
      return;
    }
    const elapsed = previousFrame ? Math.min((time - previousFrame) / 1000, .1) : 0;
    previousFrame = time;
    if (running()) {
      const command = input();
      const direction = Math.round(Math.max(-1, Math.min(1, command.steer)) * 100);
      const pour = Number(command.pour);
      accumulator += elapsed;
      while (accumulator >= fixedStep && running()) {
        if (runCommands && (pour || state.status === 'playing')) {
          const steering = level.id === 'record' || !pour ? 0 : direction;
          const previous = runCommands.at(-1);
          if (previous?.[0] === pour && previous[1] === steering) previous[2]++;
          else runCommands.push([pour, steering, 1]);
        }
        IceDrop.update(state, level, { pour: Boolean(pour), steer: direction / 100 }, fixedStep);
        Winter.interact(state,fx);
        if(pour && state.time>=state.nextSound){fx(state.wind.force>.59?'wind':'water');state.nextSound=state.time+1.25}
        if(!state.warning && state.cracks>=1)fx('crack');
        state.warning=state.cracks>=1;
        accumulator -= fixedStep;
      }
      if (!running()) endRun();
      else renderHud();
    } else {
      celebration += elapsed;
      if (fall) {
        fall.elapsed += elapsed;
        if (fall.cameo && fall.elapsed >= fall.impactAt) byId('cameo').hidden = false;
      }
    }
    draw();
    if (state.status === 'playing' || (state.status === 'ready' && input().pour) ||
        (fall && fall.elapsed < (fall.duration ?? 1.34)) || (!running() && celebration < 1.05)) {
      schedule();
    } else {
      previousFrame = 0;
    }
  }

  function resume() {
    if(!world.hidden)updateDaily();
    previousFrame = 0;
    if (state && world.hidden) schedule();
  }

  function resultFor() {
    const length = IceDrop.cm(state.length) + ' см';
    if (level.endless) {
      const record = IceDrop.cm(state.length) > progress.ravineRecord;
      const ending = state.reason === 'obstacle' ? 'Лёд задел препятствие.' :
        state.reason === 'wall' ? 'Сасулька разбилась о стену.' :
        state.reason === 'load' ? 'Крепление не выдержало нагрузки.' : 'Забег завершён.';
      return [record ? 'Новый рекорд ущелья' : 'Спуск завершён', ending + ' Длина — ' + length + '.'];
    }
    if (state.status === 'harvested') {
      const record = IceDrop.cm(state.length) > progress.record;
      return [record ? 'Новый рекорд' : 'Сасулька снята', length + ' льда удалось сохранить.'];
    }
    if (state.status === 'broken') {
      return ['Сасулька сорвалась', 'Крепление не выдержало. Перед обрывом было ' + length + '.'];
    }
    if (state.status === 'missed') {
      if (state.reason === 'time') return ['Время вышло', 'Попробуй пройти трассу быстрее.'];
      if (state.reason === 'obstacle') {
        const names = {
          birch: 'ветку берёзы', pine: 'ветку ели', stone: 'каменный уступ', awning: 'навес',
          pipe: 'трубу', beam: 'балку', iron: 'решётку', barrier: 'ограждение',
        };
        return ['Лёд задел ' + names[state.obstacle], 'Попробуй повести кончик через просвет.'];
      }
      return ['Лёд прошёл мимо', 'Начни поворачивать к отметке выше по пути.'];
    }
    const titles = {
      bell: 'Званок звенит', branches: 'Лента достигнута',
      bridge: 'Дома соединены', asphalt: 'Лёд коснулся асфальта', lantern: 'Фанарь достигнут',
      arch: 'Лента достигнута', alley: 'Дома соединены', mouth: 'Сасулька во рту!'
    };
    return [titles[level.id], 'Испытание пройдено. Длина ' + length + '.'];
  }

  function quipFor() {
    const groups = {
      harvested: ['Нихуя себе оглобля.', 'Забирай, пока не спиздили.', 'Заверните, я за этим и пришол.'],
      broken: ['Пиздец креплению. Зато красиво.', 'Ёбнулась. Дворник передаёт привет.', 'Ну и хуле ты держал до последнего?'],
      missed: ['Мимо, бля. Глазомер замёрз?', 'Прямо в хуй знает куда.', 'Палец-то отогрей перед второй попыткой.'],
      won: ['Ебать ты ювелир.', 'Ну всё, лёд ахуел.', 'Вот это, бля, точность.'],
      mouth: ['Пасасал. К зубному сам.', 'Охуеть, попал. Губы прилипли.', 'Вот и всё, теперь губы отморозил.'],
    };
    const quips = groups[state.status === 'won' && level.id === 'mouth' ? 'mouth' : state.status];
    return quips[Math.floor(Math.random() * quips.length)];
  }

  function endRun() {
    clearInput();
    const [title, detail] = resultFor();
    const success = state.status === 'won' || state.status === 'harvested' || Boolean(level.endless);
    if (success && runCommands) {
      DropRanking.submit({ id: level.id, difficulty: level.difficulty, seed: level.seed, trace: runCommands });
    }
    telegram?.HapticFeedback?.notificationOccurred(success ? 'success' : 'warning');
    const awards=[];
    const previous=Winter.skins.filter(a=>a[2](progress));
    const oldRank=Winter.rank(progress);
    const locked=levels.filter((_,i)=>!Winter.allowed(progress,i));
    if(state.status==='won' && today!==null && !progress.days.includes(today)){
      progress.days.push(today);
      awards.push('Испытание дня пройдено');
    }
    if(state.drops){progress.drops+=state.drops;awards.push('Капли +'+state.drops)}
    if (level.endless) progress.ravineRecord = Math.max(progress.ravineRecord, IceDrop.cm(state.length));
    else if (state.status === 'harvested') progress.record = Math.max(progress.record, IceDrop.cm(state.length));
    if(state.status==='won'&&!level.seed&&!progress.completed.includes(level.id+'-'+level.difficulty)){
      progress.completed.push(level.id+'-'+level.difficulty);
      awards.unshift('❄ +1');
    }
    if(success||state.drops)save();
    for(const l of locked)if(Winter.allowed(progress,levels.indexOf(l)))awards.push('Открыто: '+l.name);
    for(const a of Winter.skins)if(!previous.includes(a)&&a[2](progress))awards.push('Новый лёд: '+a[0]);
    if(oldRank!==Winter.rank(progress))awards.push(Winter.rank(progress));
    text('prize',awards.join(' · '));
    fx(['broken','missed'].includes(state.status)?'break':'win');
    if (level.endless && state.status !== 'harvested') fall = scene.fracture(state);
    else if (state.status === 'broken') fall = { ...IceDrop.fallOutcome(state, level), elapsed: 0 };
    if (state.status === 'won' && level.id === 'bell') ring();
    byId('active').hidden = true;
    byId('instructions').hidden=true;
    byId('goal').parentElement.hidden=true;
    byId('finish').hidden = false;
    byId('result-title').textContent = title;
    byId('result-detail').textContent = detail;
    byId('quip').textContent = quipFor();
    byId('next').hidden = !success;
    text('next',today!==null||level.endless?'Карта':'Дальше');
    byId('share').hidden = false;
    renderHud();
    updateTabs();
    byId('result-title').focus({ preventScroll: true });
  }

  function unlockAudio() {
    if (muted) return;
    const Audio = window.AudioContext ?? window.webkitAudioContext;
    if (!Audio) return;
    try {
      audio ??= new Audio();
      if (audio.state === 'suspended') audio.resume().catch(() => {});
    } catch {
      // The bell still moves and marks the win when audio is unavailable.
    }
  }

  // The same Web Audio graph as the bell, with short envelopes for ice and water.
  function fx(kind){
    if(muted || audio?.state!=='running' || document.hidden)return;
    const t=audio.currentTime;
    if(['wind','break','crack'].includes(kind)){
      const gust=kind==='wind';
      const duration=gust?1.1:kind==='break'?.43:.13;
      const buffer=audio.createBuffer(1,Math.floor(audio.sampleRate*duration),audio.sampleRate);
      const samples=buffer.getChannelData(0);
      for(let i=0;i<samples.length;i++){
        const f=i/samples.length;
        samples[i]=(Math.random()*2-1)*(gust?Math.sin(f*Math.PI):Math.exp(-f*6)*(.5+.5*Math.cos(f*64)));
      }
      const source=audio.createBufferSource(),filter=audio.createBiquadFilter(),gain=audio.createGain();
      source.buffer=buffer; filter.type='bandpass';filter.frequency.value=gust?460:3400;
      gain.gain.value=gust?.08:.25;
      source.connect(filter).connect(gain).connect(audio.destination);source.start();
      if(kind!=='break')return;
    }
    const pitch={water:580,win:1040+levels.findIndex(l=>l.id===level.id)*72,drop:1230,frost:1720,break:2260}[kind];
    const tone=audio.createOscillator(),gain=audio.createGain();
    tone.frequency.setValueAtTime(pitch,t);
    tone.frequency.exponentialRampToValueAtTime(pitch*(kind==='break'?.23:kind==='water'?1.65:1.04),t+.09);
    gain.gain.setValueAtTime(.0001,t);
    gain.gain.exponentialRampToValueAtTime(kind==='water'?.014:.055,t+.006);
    gain.gain.exponentialRampToValueAtTime(.0001,t+(kind==='win'?.65:.23));
    tone.connect(gain).connect(audio.destination);tone.start();tone.stop(t+.7);
  }

  function ring() {
    if (muted || audio?.state !== 'running') return;
    const now = audio.currentTime;
    for (const [pitch, delay, volume] of [[784, 0, .10], [1190, .021, .036], [1568, .041, .022]]) {
      const tone = audio.createOscillator();
      const fade = audio.createGain();
      tone.frequency.value = pitch;
      fade.gain.setValueAtTime(volume, now + delay);
      fade.gain.exponentialRampToValueAtTime(.001, now + delay + .55);
      tone.connect(fade).connect(audio.destination);
      tone.start(now + delay);
      tone.stop(now + delay + .56);
    }
  }

  function aimAt(clientX, surface, origin) {
    if (surface === canvas) {
      const rect = canvas.getBoundingClientRect();
      return (clientX - rect.left) / rect.width * IceDrop.width;
    }
    return origin.x + (clientX - origin.clientX) * 2.4;
  }

  function startPointer(event) {
    if (!world.hidden || !running() || pointer || event.button !== 0) return;
    event.preventDefault();
    const surface = event.currentTarget;
    const origin = { x: state.x, clientX: event.clientX };
    const touch = event.pointerType !== 'mouse';
    pointer = { id: event.pointerId, surface, origin, aim: aimAt(event.clientX, surface, origin), touch };
    surface.setPointerCapture(event.pointerId);
    if (touch) setDragLock(true);
    unlockAudio();
    renderHud();
    schedule();
  }

  function movePointer(event) {
    if (event.pointerId !== pointer?.id) return;
    pointer.aim = aimAt(event.clientX, pointer.surface, pointer.origin);
  }

  function stopPointer(event) {
    if (event.pointerId !== pointer?.id) return;
    releasePointer();
    renderHud();
    draw();
  }

  function onKeyDown(event) {
    if (!['Space', 'Enter', 'ArrowLeft', 'ArrowRight'].includes(event.code) ||
        !world.hidden || wardrobe.open || helpDialog.open || DropRanking.dialog.open || telegramInactive() || !running()) return;
    const target = event.target;
    if (target !== pourButton && target instanceof Element && target.closest('button, a, input, textarea, select')) return;
    event.preventDefault();
    if (event.code === 'Enter') {
      if (!event.repeat) harvest();
    } else {
      keys.add(event.code);
      if (event.code === 'Space' && !event.repeat) unlockAudio();
      schedule();
    }
  }

  function harvest() {
    if (!IceDrop.harvest(state, level)) return;
    endRun();
    draw();
    schedule();
  }

  function challengeLink() {
    const configured = document.querySelector('meta[name="telegram-mini-app"]').content.trim();
    const page = new URL(location.href);
    const code = [level.id, level.difficulty, level.seed].join('-');
    if (configured) {
      const link = new URL(configured, page);
      if (link.hostname === 't.me' && link.protocol === 'https:') {
        link.searchParams.set('startapp', 'drop_' + code);
        return link.href;
      }
    }
    if (page.protocol !== 'https:') return '';
    page.hash = '';
    page.search = '';
    page.searchParams.set('view', 'sasulka');
    page.searchParams.set('level', code);
    return page.href;
  }

  async function share() {
    const result = level.endless ? 'В Ледяном ущелье моя сасулька выросла до ' + IceDrop.cm(state.length) + ' см.' :
      state.status === 'harvested' ? 'Я снял сасульку на ' + IceDrop.cm(state.length) + ' см.' :
      state.status === 'won' ? 'Я прошёл «' + level.title + '».' : 'Попробуй «' + level.title + '».';
    const text = result + (level.endless ? ' Попробуешь вырастить длиннее?' : ' Сыграем на той же крыше?');
    const link = challengeLink();
    if (telegram?.initData && link) {
      const params = new URLSearchParams({ url: link, text });
      telegram.openTelegramLink('https://t.me/share/url?' + params);
      return;
    }
    if (navigator.share) {
      try {
        await navigator.share(link ? { title: 'Сасулька', text, url: link } : { title: 'Сасулька', text });
        return;
      } catch (error) {
        if (error.name === 'AbortError') return;
      }
    }
    const message = link ? text + '\n' + link : text;
    try {
      await navigator.clipboard.writeText(message);
      byId('share-note').textContent = 'Вызов скопирован.';
    } catch {
      const field = byId('share-text');
      field.value = message;
      field.hidden = false;
      field.select();
      byId('share-note').textContent = 'Скопируй выделенный текст.';
    }
  }

  [canvas, pourButton].forEach(surface => {
    surface.addEventListener('pointerdown', startPointer);
    surface.addEventListener('pointermove', movePointer);
    surface.addEventListener('pointerup', stopPointer);
    surface.addEventListener('pointercancel', stopPointer);
    surface.addEventListener('lostpointercapture', stopPointer);
    surface.addEventListener('contextmenu', event => event.preventDefault());
  });
  window.addEventListener('keydown', onKeyDown);
  window.addEventListener('keyup', event => keys.delete(event.code));
  window.addEventListener('blur', suspend);
  document.addEventListener('visibilitychange', () => { if (document.hidden) suspend(); else resume(); });
  harvestButton.addEventListener('click', harvest);
  byId('reset').addEventListener('click', reset);
  byId('retry').addEventListener('click', () => { reset(); pourButton.focus({ preventScroll: true }); });
  function randomCourse() {
    const seed = Math.floor(Math.random() * 999999999) + 1;
    select(finishLevels[seed % finishLevels.length], seed);
  }

  byId('next').addEventListener('click', () => {
    if(today!==null || level.endless) return showMap();
    if(level.seed)randomCourse();
    else {
      const i=levels.findIndex(item=>item.id===level.id)+1;
      if(!Winter.allowed(progress,i))return showMap();
      travel(i);
    }
    pourButton.focus({ preventScroll: true });
  });
  byId('random').addEventListener('click', randomCourse);
  byId('difficulty').addEventListener('change', event => {
    progress.difficulty = event.target.value;
    if (level.id === 'record') { save(); updateTabs(); }
    else select(level, level.seed);
  });
  byId('share').addEventListener('click', share);
  const soundButton = byId('sound');
  try { muted = localStorage.getItem(soundKey) === 'off'; } catch { /* Use the current session. */ }
  function showSoundSetting() {
    soundButton.textContent = muted ? 'Звук: выкл.' : 'Звук: вкл.';
    soundButton.setAttribute('aria-pressed', String(!muted));
  }
  soundButton.addEventListener('click', () => {
    muted = !muted;
    if(muted)audio?.suspend().catch(()=>{});
    else unlockAudio();
    showSoundSetting();
    try { localStorage.setItem(soundKey, muted ? 'off' : 'on'); } catch { /* Use the current session. */ }
  });
  showSoundSetting();

  byId('help').addEventListener('click', () => {
    suspend();
    helpDialog.showModal();
  });
  helpDialog.addEventListener('close', resume);
  byId('ranking').addEventListener('click', suspend);
  DropRanking.dialog.addEventListener('close', resume);
  byId('telegram-sdk').addEventListener('load', initTelegram);
  initTelegram();
  byId('practice').addEventListener('click', () => {
    select(levels[0]);
  });

  function openChallenge() {
    const start = telegram?.initDataUnsafe?.start_param || new URLSearchParams(location.search).get('tgWebAppStartParam');
    const query = new URLSearchParams(location.search);
    const [id, difficulty, seedText] = (start?.startsWith('drop_') ? start.slice(5) : query.get('level') || '').split('-');
    const item = levels.find(item => item.id === id);
    const seed = Number(seedText);
    if (!item || !Object.hasOwn(IceDrop.difficulties, difficulty) ||
        !Number.isInteger(seed) || seed < 0 || seed > 999999999) return false;
    byId('difficulty').value = difficulty;
    select(item, seed);
    return true;
  }

  if (!openChallenge()) {
    if (Object.hasOwn(IceDrop.difficulties, progress.difficulty)) byId('difficulty').value = progress.difficulty;
    const selected=levels.find(l=>l.id===progress.selected)??levels[0];
    select(selected);
    showMap();
  }
  byId('game-status').hidden = true;
})();
