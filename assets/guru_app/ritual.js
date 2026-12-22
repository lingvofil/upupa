"use strict";

// Coordinates in the original paintings, in the order of the casebook symbols.
const imageDetails = {
  asteroids:[[60,50],[17,72]], beetle:[[32,31],[60,12]], bricks:[[34,44],[74,17]],
  cactus:[[22,24],[57,63]], clocks:[[31,35],[62,76]], crows:[[58,23],[44,78]],
  elephant:[[43,20],[77,78]], fishes:[[45,24],[68,66]], fox:[[24,42],[54,59]],
  fruits:[[30,35],[64,56]], globe:[[49,62],[38,15]], heads:[[48,24],[66,78]],
  lemon:[[48,25],[28,69]], lighthouse:[[60,23],[23,58]], mechanic:[[30,63],[86,68]],
  porcelain:[[38,62],[66,34]], sandfish:[[48,28],[72,55]], snail:[[36,26],[80,29]],
  sunflowers:[[38,70],[80,69]], well:[[77,33],[33,66]], whale:[[55,27],[39,50]],
};
const ludmilaDetails = {
  fox:[[24,42],[13,80],[55,56]],
  lighthouse:[[60,22],[74,49],[22,57],[42,83]],
  porcelain:[[39,62],[66,34],[15,26]],
};

function practiceTile(action) {
  const name = action.id.split(":")[1];
  const art = {tarot:"display-deck.webp", palm:"display-loupe.webp",
    horoscope:"display-orrery.webp", natal:"display-astrolabe.webp"};
  const tile = button("", () => move(action.id), "instrument");
  tile.append(img(art[name], ""), node("span", action.label));
  return tile;
}

function spreadTable(s) {
  const table = node("div", "", "fan");
  const revising = s.phase === "tone";
  table.append(node("strong", revising ? "Ваши три карты" : "Переверните карту"));
  s.table.forEach((card, i) => {
    const id = (revising ? "revise:" : "turn:") + i;
    const slot = button("", () => move(id), "slot");
    const face = node("span", "", "silk-card");
    if (card.art) face.append(img("card-" + card.art + ".jpg", card.title));
    else face.append(node("i", "✴"));
    slot.append(face, node("strong", card.place));
    if (card.reading) slot.append(node("small", card.reading));
    slot.disabled = !s.actions.some(a => a.id === id);
    slot.setAttribute("aria-label", (revising ? "Изменить" : card.art ? "Прочитано" : "Перевернуть") + " · " + card.place);
    table.append(slot);
  });
  return table;
}

// The lens previews the painting. Only an explicit tap spends an inspection.
function magnify(surface, picture, points, preview) {
  const lens = node("div", "", "glass");
  lens.style.backgroundImage = 'url("' + picture.src + '")';
  surface.append(lens);
  let pointer, start, dragged = false;
  surface.onpointerdown = e => {
    if (!e.isPrimary || e.button !== 0) return;
    pointer = e.pointerId;
    start = [e.clientX, e.clientY];
    dragged = false;
  };
  surface.onpointermove = e => {
    if (pointer !== e.pointerId) return;
    if (!dragged && Math.hypot(e.clientX-start[0], e.clientY-start[1]) < 6) return;
    surface.setPointerCapture(pointer);
    dragged = true;
    const rect = picture.getBoundingClientRect();
    const x = Math.max(0, Math.min(1, (e.clientX-rect.left)/rect.width));
    const y = Math.max(0, Math.min(1, (e.clientY-rect.top)/rect.height));
    lens.hidden = false;
    // Keep the enlarged detail clear of the finger and inside the frame.
    const inset = lens.offsetWidth / (2 * picture.offsetWidth);
    const focusY = e.pointerType === "touch" ? y + (y < .42 ? .32 : -.32) : y;
    lens.style.left = Math.max(inset, Math.min(1-inset, x))*100 + "%";
    lens.style.top = Math.max(inset, Math.min(1-inset, focusY))*100 + "%";
    lens.style.backgroundSize = picture.offsetWidth*2 + "px " + picture.offsetHeight*2 + "px";
    lens.style.backgroundPosition = (lens.clientWidth/2-x*picture.offsetWidth*2) + "px " +
      (lens.clientHeight/2-y*picture.offsetHeight*2) + "px";
    const distances = points.map(([px,py]) => Math.hypot(px-x*100,py-y*100));
    preview(distances.indexOf(Math.min(...distances)));
  };
  surface.onpointerup = surface.onpointercancel = () => {
    lens.hidden = true;
    pointer = undefined;
  };
  lens.hidden = true;
  surface.addEventListener("click", e => {
    if (dragged && e.detail) e.stopPropagation();
  }, true);
}

function palmLens(surface, picture, markers, select) {
  const name = node("span", "Ведите лупу или коснитесь метки", "inspection-label");
  surface.parentElement.append(name);
  magnify(surface, picture, markers.map(m => m.zone.point), i => {
    const zone = markers[i].zone;
    name.textContent = zone.title;
    if (palmFocus !== zone.id && !palmZoom) select(zone.id);
  });
}

function studyCard(s) {
  const slot = s.table.find(c => c.active);
  const points = (s.story === "jealous.vocal" && ludmilaDetails[s.art]) || imageDetails[s.art];
  const wrap = node("div", "", "card-study");
  const frame = node("div", "", "painting");
  if (!slot.symbols.some(symbol => symbol.look) && !s.answering) frame.classList.add("opening");
  const picture = img("card-" + s.art + ".jpg", s.artTitle);
  picture.draggable = false;
  frame.append(picture);
  const label = node("span", "Проведите лупой по рисунку", "inspection-label");
  const pins = slot.symbols.map((symbol,i) => {
    const pin = button(symbol.look ? "✓" : String(i+1), () => {
      if (symbol.look) document.getElementById("detail-"+i).scrollIntoView({block:"center"});
      else return move("st:"+i);
    }, "detail-pin");
    pin.disabled = !symbol.look && !s.actions.some(a => a.id === "st:"+i);
    pin.hidden = pin.disabled;
    pin.setAttribute("aria-label", symbol.title);
    pin.style.left = points[i][0]+"%";
    pin.style.top = points[i][1]+"%";
    pin.onfocus = pin.onpointerenter = () => { label.textContent = symbol.title; };
    frame.append(pin);
    return pin;
  });
  magnify(frame, picture, points, i => {
    label.textContent = slot.symbols[i].title;
    pins.forEach((pin,j) => pin.classList.toggle("near", i === j));
  });
  const zoom = button(slot.place + "  ⤢", () =>
    modal(s.artTitle, tarotFace(s.art, s.artTitle, "zoom-art"), node("p", ritualNotes.tarot[s.art])), "enlarge");
  wrap.append(zoom, frame, label);
  return wrap;
}

function symbolReadings(s) {
  const box = node("div", "", "interpret");
  const slot = s.table.find(c => c.active);
  const count = slot.symbols.filter(symbol => symbol.look).length;
  box.append(node("p", slot.hint), node("strong", "Изучено деталей · " + count + " из " + slot.limit));
  slot.symbols.forEach((symbol,i) => {
    if (!symbol.look) return;
    const section = node("section");
    section.id = "detail-"+i;
    section.append(node("h3",symbol.title), node("p",symbol.look));
    for (const a of s.actions.filter(action => action.id.startsWith("rd:"+i+":")))
      section.append(button(a.label, () => move(a.id), "meaning"));
    box.append(section);
  });
  for (const a of s.actions.filter(action => action.kind === "look")) {
    const i = Number(a.id.split(":")[1]);
    box.append(button((i+1) + "   " + slot.symbols[i].title, () => move(a.id), "study-option"));
  }
  return box;
}

function enableOrbit(wheel, art, s) {
  const orbit = s.natal || s.horoscope;
  const rotor = wheel.querySelector(".wheel-rotor");
  const bodies = [...rotor.querySelectorAll(".planet")];
  const step = 360 / bodies.length;
  const hint = node("div", "Вращайте круг или нажмите на планету", "orbit-label");
  art.append(hint);
  const angle = e => {
    const r = wheel.getBoundingClientRect();
    return Math.atan2(e.clientY-r.top-r.height/2, e.clientX-r.left-r.width/2)*180/Math.PI;
  };
  let pointer, start, previous, rotation, dragging = false;
  const paint = value => {
    rotor.style.transform = "rotate("+value+"deg)";
    bodies.forEach(b => b.style.transform = "translate(-50%, -50%) rotate("+(-value)+"deg)");
  };
  wheel.onpointerdown = e => {
    if (!e.isPrimary || e.button !== 0) return;
    pointer = e.pointerId;
    previous = angle(e);
    start = [e.clientX,e.clientY];
    rotation = wheelAngle;
    dragging = false;
  };
  function nearest() {
    return ((Math.round(-rotation/step) % bodies.length) + bodies.length) % bodies.length;
  }
  wheel.onpointermove = e => {
    if (e.pointerId !== pointer) return;
    if (!dragging && Math.hypot(e.clientX-start[0], e.clientY-start[1]) < 8) return;
    wheel.setPointerCapture(pointer);
    dragging = true;
    const current = angle(e);
    rotation += (current-previous+540)%360-180;
    previous = current;
    paint(rotation);
    const planet = orbit.planets[nearest()];
    hint.textContent = planet.name + (planet.theme ? " · " + planet.theme : "");
  };
  wheel.onpointerup = wheel.onpointercancel = e => {
    if (e.pointerId !== pointer) return;
    pointer = undefined;
    if (!dragging) return;
    const id = orbit.planets[nearest()].id;
    if (e.type === "pointerup" && s.actions.some(a => a.id === id)) {
      wheelAngle = rotation;
      run(() => move(id));
    } else {
      paint(wheelAngle);
      hint.textContent = "Вращайте круг или нажмите на планету";
    }
  };
  wheel.addEventListener("click", e => {
    if (dragging && e.detail) e.stopPropagation();
  }, true);
}
