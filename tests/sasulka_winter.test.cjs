const test = require('node:test');
const assert = require('node:assert/strict');
const IceDrop = require('../assets/sasulka_app/drop-engine.js');
const Winter = require('node:vm').runInNewContext(
  require('node:fs').readFileSync(require.resolve('../assets/sasulka_app/winter.js'),'utf8')+'\nWinter', {IceDrop}
);

test('harvest and eight snowflakes open the village, old results remain available',()=>{
  const p={record:0,completed:[],won:[],days:[],drops:0};
  assert.equal(Winter.allowed(p,1),false);
  p.record=25;
  for(let i=1;i<=8;i++){
    assert.ok(Winter.allowed(p,i));
    assert.equal(Winter.allowed(p,i+1),false);
    p.completed.push(IceDrop.levels[i].id+'-easy');
  }
  assert.ok(Winter.allowed(p,9));
  assert.equal(Winter.skins[6][2](p),false);
  p.completed=IceDrop.levels.slice(1,9).flatMap(l=>Object.keys(IceDrop.difficulties).map(d=>l.id+'-'+d));
  assert.equal(Winter.rank(p),'Повелитель зимы');
  p.drops=12;p.days=[1,2,3];
  assert.ok(Winter.skins.every(s=>s[2](p)));
  p.completed=['mouth-hard'];
  assert.ok(Winter.allowed(p,8));
});

test('same local day gives the same seeded course and tomorrow gives a new one',()=>{
  const a=Winter.daily(new Date(2026,11,31,0,1));
  assert.equal(a.seed,Winter.daily(new Date(2026,11,31,23,59)).seed);
  assert.notEqual(a.seed,Winter.daily(new Date(2027,0,1)).seed);
  assert.ok(IceDrop.course(a.item.id,'easy',a.seed).gates);
});

test('all 24 campaign courses have single-use drops and temporary frost',()=>{
  for(const l of IceDrop.levels.slice(1,9))for(const d of Object.keys(IceDrop.difficulties)){
    const course=IceDrop.course(l.id,d);
    const s=IceDrop.start(course,0);
    Winter.prepare(course,s);
    for(const item of s.items){
      s.x=item.x;s.y=item.y;s.cracks=2;
      Winter.interact(s,()=>{});
      Winter.interact(s,()=>assert.fail('duplicate pickup'));
      if(item.kind==='frost'){assert.equal(s.cracks,0);assert.equal(s.frozenUntil,3)}
    }
    assert.equal(s.drops,course.gates.length-1);
    s.time=4;s.cracks=1;
    Winter.interact(s,()=>{});
    assert.equal(s.cracks,1);
  }
});

test('ravine keeps swaying on release and ends on harvest or collision', () => {
  const level = IceDrop.course('ravine');
  const state = IceDrop.start(level);
  for (let i = 0; i < 60; i++) {
    IceDrop.update(state, level, { pour: true, steer: 0 }, IceDrop.step);
  }
  const { length, sway } = state;
  IceDrop.update(state, level, { pour: false, steer: 0 }, IceDrop.step);
  assert.equal(state.length, length);
  assert.notEqual(state.sway, sway);
  assert.ok(IceDrop.harvest(state, level));
  assert.equal(state.status, 'harvested');

  const straight = IceDrop.start(level);
  for (let i = 0; i < 420; i++) {
    IceDrop.update(straight, level, { pour: true, steer: 0 }, IceDrop.step);
  }
  assert.equal(straight.status, 'missed');
  assert.equal(straight.reason, 'obstacle');
});
