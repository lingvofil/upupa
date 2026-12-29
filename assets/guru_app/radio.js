"use strict";

const nightGuests = [
  {
    name: "Ника", role: "ведущая ночного эфира", time: "02:41",
    face: "blogger.capybara",
    intro: "Три года назад мама умерла прямо за микрофоном. Сегодня я впервые веду её передачу. Пять минут назад она позвонила в студию. Велела в 03:17 открыть вторую линию. Вы бы открыли?",
    cues: ["Шум зала", "Звонок из дома"],
    signals: [
      "«Маяк, Маяк, мы ещё здесь». Так мама называла своих бессонных. Голос похож на запись из старого эфира.",
      "Два длинных звонка, короткий. «Ника. Открой вторую линию в три семнадцать». Мы с мамой так звонили в дверь, когда руки заняты пакетами.",
    ],
    cards: ["lighthouse", "well"],
    titles: ["Маяк", "Колодец"],
    readings: [
      ["Маяк зовёт бессонных. Откройте линию для всего города.",
       "Эхо заглушит её голос. Снимите трубку в аппаратной."],
      ["Пусть город услышит ваш тайный стук. Выведите звонок в эфир.",
       "Это звонок домой. Ответьте ей наедине в аппаратной."],
    ],
    replies: [
      "Тогда пусть и они поднимут трубки. Я объявлю номер. Интересно, кто из нас первым узнает её голос?",
      "Я три года делила её с целым городом даже на кладбище. Ладно. На эту минуту она моя.",
    ],
  },
  {
    name: "Лев", role: "звукорежиссёр", time: "02:58",
    face: "conspiracy.morse",
    intro: "Это я ей звонил. Склеил фразу из старых выпусков. Иначе она бы не взяла трубку. А вот то, что сейчас крутится на второй линии, я не монтировал.",
    cues: ["Начало ленты", "Хвост записи"],
    signals: [
      "Щелчок. «Лёва, когда я ошибусь, оставь как есть. Она всё равно узнает монтаж».",
      "На последних витках запись с репетиции. «Мам, опять мимо ноты! Давай ещё раз!»",
    ],
    cards: ["clocks", "porcelain"],
    titles: ["Часы", "Фарфор"],
    readings: [
      ["Её последняя воля всё ещё в силе. Ставьте ленту целиком.",
       "Она боялась, что Ника узнает монтаж. Оставьте одну песню."],
      ["Верните им ту минуту целиком. Даже если кто-то сфальшивил.",
       "Склейте песню из удачных дублей. Пусть в этот раз попадёт в ноту."],
    ],
    replies: [
      "Там в начале я говорю ей, что люблю. Двадцать лет вырезал эти четыре секунды. Руки-то как трясутся.",
      "Признание я срежу. Оставлю ей вдох перед первой нотой. Без него даже родная мать звучит как автоответчик.",
    ],
  },
  {
    name: "Ида", role: "бывшая солистка хора", time: "03:14",
    face: "granny.scam",
    intro: "Я сестра её матери. В детстве мы пели на два голоса. Теперь Ника просит меня допеть мамину партию. А я, грешным делом, хочу услышать, как она сама запоёт.",
    cues: ["Микрофон Ники", "Пустая студия"],
    signals: [
      "«Тётя Ида, я забыла слова». Ника сидит перед микрофоном и не решается запеть.",
      "«Раз, два, три, четыре…» Женский голос отсчитывает такт. У Иды на коленях сами собой начинают отбивать ритм пальцы.",
    ],
    cards: ["crows", "whale"],
    titles: ["Вороны", "Кит"],
    readings: [
      ["Стая подхватит. Начните вместе, подскажите слова.",
       "Она помнит мелодию. Оставьте ей первый куплет."],
      ["Второй стул ждёт вас. Садитесь рядом и пойте вместе.",
       "Кто-то уже дал ей такт. Пусть Ника споёт одна."],
    ],
    replies: [
      "Мы в детстве в таких случаях брались за руки под столом. Чтоб зрители не видели. Пойду сяду рядышком.",
      "Значит, мне сегодня в слушатели. Сто лет не была по эту сторону приёмника. Подвинетесь?",
    ],
  },
];

const broadcasts = {
  "000": ["Четыре секунды", "Весь город слышит, как Лев признаётся в любви. Ида с Никой вступают одновременно и обе сбиваются от смеха. Утром Лев впервые за двадцать лет приходит на работу без ножниц."],
  "001": ["Ответный звонок", "После признания Льва Ника поёт одна. На припеве в трубках по всему городу просыпаются голоса. Из сотни записей слушателей она потом собирает хор."],
  "010": ["Две сестры", "Слушатели уверены, что в эфир вернулись сёстры. На поклонах Ида объявляет имя племянницы. Наутро на двери студии новая табличка, написанная от руки. «Ника и Ида»."],
  "011": ["Своя частота", "Ника забывает слова и вместо них перечисляет имена тех, кто дозвонился. С понедельника у неё своя передача. Лев хранит обрезок ленты в спичечном коробке."],
  "100": ["Семейный архив", "На признании Льва Ника зовёт его в аппаратную. Поют уже втроём. В эфир уходит ровно минута дождя. Первую копию записи Лев подписывает «Для наших»."],
  "101": ["Папа, тише", "Услышав первые четыре секунды, Ника одним жестом усаживает Льва рядом. «Папа, тише, я тон потеряю». Ида у вашего приёмника впервые за вечер вытирает глаза."],
  "110": ["Под столом", "В пустой аппаратной две женщины держатся за руки и поют до рассвета. Снаружи Лев приклеивает к двери клочок ленты. Признание достаётся Иде, когда она выходит за чаем."],
  "111": ["Без записи", "Лев выключает магнитофон. Ника поёт один куплет для себя. Ида долго слушает тишину у вас в салоне. На прощание она напевает вам второй."],
};

// Each saved fragment changes what the guests can establish about the call.
const broadcastEvidence = [
  [
    "Ника сравнила «Маяк» со старыми выпусками. Голос и паузы совпали. Источник этой части звонка нашёлся в архиве.",
    "Ника вспомнила семейный сигнал. На записях передачи его никогда не было. Лев не может объяснить, откуда он взялся.",
  ],
  [
    "Лев нашёл на ленте последние слова матери перед монтажным швом. Это была запись с репетиции, которую он никому не давал.",
    "Ника узнала собственный детский голос. Лента записана ещё до её первого эфира, а значит, кто-то пользовался семейным архивом.",
  ],
  [
    "Ида услышала, как племянница боялась начать. Она поняла, зачем ей понадобился материнский голос именно в эту ночь.",
    "Ида прослушала отсчёт такта. В аппаратной в тот момент никого не было. Она попросила Льва оставить эту дорожку как есть.",
  ],
];

function radioLabel() {
  const count = state.radio.moves.length;
  return count === 9 ? "Открыть финал" : count ? "Вернуться в эфир" : "Поймать сигнал";
}

function radioScene(face) {
  const scene = node("section", "", "frequency");
  const art = node("div", "", "frequency-art lamp-surface");
  art.append(img(portraitFile(face), ""), node("div", "", "air-rings"));
  const wave = node("div", "", "air-wave");
  wave.setAttribute("aria-hidden", "true");
  for (let i = 0; i < 72; i++) {
    const bar = node("i");
    bar.style.height = 8 + 88 * Math.pow(Math.sin(i * 5.7) * Math.cos(i * .15), 2) + "%";
    bar.style.animationDelay = -i * .17 + "s";
    wave.append(bar);
  }
  art.append(wave);
  scene.append(art);
  return scene;
}

function radioDoor() {
  const scene = radioScene(nightGuests[0].face);
  scene.classList.add("air-cover");
  const copy = node("article", "", "air-copy");
  const title = node("h1", "Частота");
  title.append(node("span", "03:17"));
  copy.append(
    node("div", "●  Ночной эфир   /   История в трёх приёмах", "air-label"),
    title,
    node("p", "«Мне только что позвонила мама. Я три года как похоронила её. И она просит вывести звонок в эфир».", "air-quote"),
    node("p", "Поймайте три записи и решите, что сделать с ночной передачей. Ваши предсказания изменят её финал."),
    button(radioLabel() + "  →", radioNight, "air-gold"),
  );
  const modes = node("div", "", "air-modes");
  modes.append(
    button(state.current ? "Продолжить · " + state.current.client : "Открыть дверь →", start),
    button("Живой приём", liveIndex),
  );
  const dreamLink = button("", dreamRoom, "dream-link");
  dreamLink.append(img("display-moth.webp", ""), node("strong", "Ловец снов"), node("span", "Играть →"));
  copy.append(dreamLink, modes, button("Моя империя · Карта города", businessPage, "city-link"), button("Лавка артефактов  ·  " + rubles(state.salon.balance), shop));
  scene.append(copy);
  mount("door", scene);
}

async function radioMove(action) {
  state.radio = await call("radio", { action, rev: state.radio.rev });
  feel(action === "next" ? "light" : "medium");
  radioNight();
}

function airLog() {
  const { moves, endings } = state.radio;
  const entries = [];
  nightGuests.forEach((g, i) => {
    const [channel, choice] = moves.slice(i * 3);
    if (!channel) return;
    const clip = new Audio(asset(radioClips[i][channel]));
    clip.controls = true;
    clip.preload = "none";
    clip.className = "radio-recording";
    clip.setAttribute("aria-label", g.cues[channel]);
    clip.addEventListener("play", () => {
      currentRecording?.pause();
      modalBody.querySelectorAll("audio").forEach(other => { if (other !== clip) other.pause(); });
    });
    entries.push(node("h3", g.name), clip, node("p", g.signals[channel]));
    if (choice) entries.push(node("p", g.readings[channel][choice]), node("p", g.replies[choice]));
  });
  if (!entries.length) entries.push(node("p", "Здесь останутся пойманные голоса и ваши предсказания."));
  for (const id of endings) entries.push(node("h3", broadcasts[id][0]), node("p", broadcasts[id][1]));
  modal("Записи · " + endings.length + " из 8 финалов", ...entries);
}
dialog.addEventListener("close", () => modalBody.querySelectorAll("audio").forEach(clip => clip.pause()));

function radioNight() {
  const { moves, endings } = state.radio;
  const chapter = Math.floor(moves.length / 3);
  const guest = nightGuests[chapter];
  const scene = radioScene(guest?.face || nightGuests[0].face);
  scene.dataset.chapter = chapter;
  const copy = node("article", "", "air-copy");
  scene.append(copy);
  if (!guest) {
    const [title, ending] = broadcasts[moves[1] + moves[4] + moves[7]];
    copy.append(
      node("div", "03:17   /   Эфир окончен", "air-label"),
      node("h2", title), node("p", ending, "air-quote"),
      node("p", (moves[1] === "0" ? "Звонок слышал весь город." : "Звонок остался в семье.") +
        " " + (moves[4] === "0" ? "Четыре секунды признания сохранены." : "Лев оставил на плёнке песню.") +
        " " + (moves[7] === "0" ? "Ида пела вместе с Никой." : "Ника впервые пела сама.") , "air-aside"),
      node("h3", "Что удалось выяснить"),
      ...[0, 3, 6].map((pos, chapter) => node("p", broadcastEvidence[chapter][moves[pos]])),
      button("Прожить ночь иначе  ↻", () => radioMove("replay"), "air-gold"),
    );
  } else {
    const [channel, choice] = moves.slice(chapter * 3);
    copy.append(
      node("div", guest.time + "   /   Приём 0" + (chapter + 1) + " из 03", "air-label"),
      node("h2", guest.name), node("small", guest.role),
    );
    if (!channel) {
      if (chapter === 1) copy.append(node("p", moves[1] === "0"
        ? "На коммутаторе горят все лампочки. Лев выдёргивает шнур из розетки."
        : "Ника заперлась в аппаратной. Лев протягивает вам запасной ключ.", "air-aside"));
      if (chapter === 2) copy.append(node("p", (moves[1] === "0" ? "Город слушает. " : "В эфире только дождь. ") +
        (moves[4] === "0" ? "Ида узнала голос Льва на плёнке." : "Ида вертит в пальцах обрезок ленты."), "air-aside"));
      copy.append(node("p", guest.intro, "air-quote"), receiver(guest, chapter));
    } else if (!choice) {
      copy.append(recording(chapter, Number(channel)),
        node("p", guest.signals[channel], "air-quote"),
        node("p", ["Что сделать со звонком?", "Как поступить с плёнкой?", "Кто должен спеть первый куплет?"][chapter], "air-label"));
      const cards = node("div", "", "air-cards");
      guest.cards.forEach((art, i) => {
        const card = button("", () => radioMove(i ? "right" : "left"));
        card.append(img("card-" + art + ".jpg", ""), node("strong", guest.titles[i]), node("span", guest.readings[channel][i]));
        cards.append(card);
      });
      copy.append(cards);
    } else {
      copy.append(node("p", guest.readings[channel][choice], "air-aside"),
        node("p", guest.replies[choice], "air-quote"),
        node("p", nightEchoes[chapter][channel][choice], "air-aside"),
        button(chapter === 2 ? "Слушать эфир  →" : "Впустить следующего  →", () => radioMove("next"), "air-gold"));
    }
  }
  const nav = node("div", "", "air-modes");
  nav.append(button("← На порог", door), button("Записи · " + endings.length + "/8", airLog));
  copy.append(nav);
  mount("radio", scene);
}

const nightEchoes = [
  [
    ["Ника записывает номер для «бессонных» прямо на ладони.", "Ника просит вас передать «бессонным», что сегодня она тоже не спит."],
    ["Перед объявлением номера Ника стучит в микрофон. Два длинных, короткий.", "Уходя, Ника дважды медленно и раз коротко нажимает на ваш звонок."],
  ],
  [
    ["Лев ставит на коробке пометку её почерком. «Как есть».", "Лев шепчет в пустую катушку. «Узнает, говоришь?»"],
    ["Среди детского смеха вы различаете второй, взрослый. Лев смеётся и сейчас.", "Он всё-таки оставляет на плёнке один короткий детский смешок."],
  ],
  [
    ["Ида торопливо пишет слова на манжете блузки.", "Ида складывает ладони рупором. Будет подсказывать отсюда."],
    ["Скрип второго стула стихает, когда Ида садится к микрофону.", "Второй стул скрипит снова. Ида рядом с вами сидит неподвижно."],
  ],
];

const radioClips = [
  ["radio-nika-crowd.wav", "radio-nika-home.wav"],
  ["radio-lev-start.wav", "radio-lev-end.wav"],
  ["radio-ida-nika.wav", "radio-ida-room.wav"],
];
const radioBands = [[91.4, 103.6], [94.1, 106.3], [89.7, 101.8]];
let airAudio, currentRecording, lastNoise = 0;
let radioMuted = false;

function stopRadioSound() {
  currentRecording?.pause();
  currentRecording = undefined;
  if (airAudio?.state === "running") airAudio.suspend().catch(() => {});
}

function recording(chapter, channel) {
  const url = new URL(asset(radioClips[chapter][channel]), location.href).href;
  if (currentRecording?.src !== url) {
    currentRecording?.pause();
    currentRecording = new Audio(url);
  }
  currentRecording.controls = true;
  currentRecording.preload = "metadata";
  currentRecording.className = "radio-recording";
  currentRecording.setAttribute("aria-label", "Пойманная радиозапись");
  const frame = node("div", "", "recorded-signal");
  frame.append(node("strong", "● Запись с приёмника"), currentRecording,
    node("small", "Расшифровка ниже"));
  return frame;
}

async function captureSignal(chapter, channel) {
  recording(chapter, channel);
  if (!radioMuted) currentRecording.play().catch(() => {});
  try {
    await radioMove(channel ? "high" : "low");
  } catch (error) {
    stopRadioSound();
    throw error;
  }
}

function airStatic(strength) {
  if (!airAudio || airAudio.state !== "running" || radioMuted) return;
  const time = airAudio.currentTime;
  if (time - lastNoise < .07) return;
  lastNoise = time;
  const sample = airAudio.createBuffer(1, Math.round(airAudio.sampleRate * .16), airAudio.sampleRate);
  const buffer = sample.getChannelData(0);
  for (let i=0; i<buffer.length; i++) buffer[i] = (Math.random()*2-1) * (1-i/buffer.length);
  const noise = airAudio.createBufferSource();
  const filter = airAudio.createBiquadFilter();
  const gain = airAudio.createGain();
  filter.type = "bandpass";
  filter.frequency.value = 1300;
  gain.gain.value = .10 * (1-strength*.93);
  noise.buffer = sample;
  noise.connect(filter).connect(gain).connect(airAudio.destination);
  noise.start();
  if (strength > .82) {
    const tone = airAudio.createOscillator(), envelope = airAudio.createGain();
    tone.frequency.value = 720;
    envelope.gain.setValueAtTime(.035, time);
    envelope.gain.exponentialRampToValueAtTime(.001, time+.13);
    tone.connect(envelope).connect(airAudio.destination);
    tone.start();
    tone.stop(time+.15);
  }
}

async function enableRadioSound() {
  const Context = window.AudioContext || window.webkitAudioContext;
  if (!Context || radioMuted) return;
  try {
    airAudio ??= new Context();
    await airAudio.resume();
  } catch {
    // The recorded clip can still be played with the native audio controls.
  }
}

function receiver(guest, chapter) {
  const frequencies = radioBands[chapter];
  const box = node("div", "", "air-radio");
  const dial = node("input");
  dial.type = "range";
  dial.min = 88;
  dial.max = 108;
  dial.step = .1;
  dial.value = 98;
  dial.setAttribute("aria-label", "Частота в мегагерцах");
  const readout = node("output");
  const meter = node("meter");
  meter.min = 0;
  meter.max = 100;
  meter.high = 80;
  meter.optimum = 100;
  meter.setAttribute("aria-label", "Сила сигнала");
  const hint = node("p", "", "radio-hint");
  const listen = button("Установите частоту", () => captureSignal(chapter, nearest), "air-gold");
  let nearest = 0;
  const tune = (sound = false) => {
    const value = Number(dial.value);
    const distances = frequencies.map(frequency => Math.abs(frequency - value));
    nearest = distances[0] <= distances[1] ? 0 : 1;
    const distance = distances[nearest];
    const strength = Math.max(0, 1-distance/3);
    const locked = distance <= .31;
    readout.textContent = value.toFixed(1) + " МГц  ·  " + (locked ? "Сигнал" : "Поиск");
    meter.value = strength*100;
    hint.textContent = locked ? guest.cues[nearest] + " · Можно записать" :
      strength > .5 ? "Сигнал близко. Двигайте ручку плавно." : "Помехи. Ищите сигнал по шкале.";
    listen.disabled = !locked;
    listen.textContent = locked ? "Записать и послушать →" : "Найдите сигнал";
    if (sound) airStatic(strength);
  };
  dial.oninput = () => tune(true);
  dial.onpointerdown = enableRadioSound;
  dial.onkeydown = enableRadioSound;
  const top = node("div", "", "air-top");
  const sound = button("", async () => {
    radioMuted = !radioMuted;
    if (radioMuted) airAudio?.suspend().catch(() => {});
    else {
      await enableRadioSound();
      tune(true);
    }
    soundLabel();
  });
  function soundLabel() {
    sound.setAttribute("aria-pressed", String(!radioMuted));
    sound.textContent = radioMuted ? "Звук выкл." : "Звук вкл.";
  }
  soundLabel();
  top.append(readout, sound);
  const scale = node("div", "", "radio-scale");
  for (const mark of ["88", "93", "98", "103", "108"]) scale.append(node("span", mark));
  box.append(node("p", "На ленте осталось место для одной записи. Найдите одну из двух волн и решите, какую сохранить."),
    top, dial, scale, meter, hint, listen);
  tune();
  return box;
}
