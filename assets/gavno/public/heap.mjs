import * as T from './three.module.min.js';
import { flyCount, SUMMIT, FOOT, BAIT_MS, feeding, BEETLE_START, ROLL_MS, HAUL_MS } from './catalog.mjs';

const { sin, cos, PI, exp } = Math;
const tau = PI * 2;
const clamp = T.MathUtils.clamp;
const vec = (x,y,z) => new T.Vector3(x,y,z);

// Multiscale grain. The same pores drive both albedo and surface normals.
function grain(random) {
  const size = 512;
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#888';
  ctx.fillRect(0,0,size,size);
  for (let n = 8; n <= size; n *= 2) {
    const field = document.createElement('canvas');
    field.width = field.height = n;
    const c = field.getContext('2d');
    const data = c.createImageData(n,n);
    for (let i=0; i<data.data.length; i+=4) {
      const v = random()*255;
      data.data.set([v,v,v,255],i);
    }
    c.putImageData(data,0,0);
    ctx.globalAlpha = .32;
    ctx.drawImage(field,0,0,size,size);
  }
  // Clotted, fibrous patches and pale inclusions in the base colour.
  const pixels=ctx.getImageData(0,0,size,size);
  for(let i=0;i<pixels.data.length;i+=4) {
    const n=pixels.data[i], v=clamp(122+(n-127)*2.1,19,239);
    pixels.data[i]=v;
    pixels.data[i+1]=v*(.88+.20*sin(n*.08));
    pixels.data[i+2]=v*.75;
  }
  ctx.putImageData(pixels,0,0);
  ctx.globalAlpha=.6;
  ctx.lineWidth=.85;
  for(let j=0;j<800;j++) {
    const x=random()*size,z=random()*size;
    ctx.strokeStyle=random()<.6?'#352819':'#eec882';
    ctx.beginPath();
    ctx.moveTo(x,z);
    ctx.quadraticCurveTo(x+4,z-3,x+random()*14,z+random()*12-6);
    ctx.stroke();
  }
  for (let i=0; i<2800; i++) {
    ctx.fillStyle = random()<.45 ? '#241708' : '#fce8b3';
    ctx.beginPath();
    ctx.ellipse(random()*size,random()*size,random()*4,.8,random()*PI,0,tau);
    ctx.fill();
  }
  const map = new T.CanvasTexture(canvas);
  map.wrapS = map.wrapT = T.RepeatWrapping;
  return map;
}

export function createHeap(onSwat) {
  let seed = 937;
  const rand = () => (seed = seed*16807 % 2147483647) / 2147483647;
  const renderer = new T.WebGLRenderer({ alpha: true, antialias: true });
  const canvas = renderer.domElement;
  canvas.tabIndex = 0;
  canvas.setAttribute('aria-label','Куча в 3D. Вращай мышью или пальцем, масштабируй щипком или клавишами плюс и минус.');
  const scene = new T.Scene();
  const camera = new T.PerspectiveCamera(36,1,.1,40);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFSoftShadowMap;
  const map = grain(rand);
  // The porous crust has rough, nonmetallic highlights. Only free liquid
  // and insect shells get a sharp reflection.
  const roughCanvas=document.createElement('canvas');
  roughCanvas.width=roughCanvas.height=512;
  const roughCtx=roughCanvas.getContext('2d');
  roughCtx.drawImage(map.image,0,0);
  const pores=roughCtx.getImageData(0,0,512,512);
  for(let k=1;k<pores.data.length;k+=4) pores.data[k]=clamp(280-pores.data[k]*.48,155,255);
  roughCtx.putImageData(pores,0,0);
  const roughMap=new T.CanvasTexture(roughCanvas);
  roughMap.wrapS=roughMap.wrapT=T.RepeatWrapping;
  const material = (color, shine=24, bump=0) => bump
    ? new T.MeshStandardMaterial({color,map,bumpMap:map,bumpScale:bump*19,
        roughness:shine>80?.57:shine>60?.76:.96,roughnessMap:roughMap,metalness:0})
    : new T.MeshPhongMaterial({color,shininess:shine,specular:shine>40?0x64584d:0x342c28});
  const group = parent => {
    const g = new T.Group();
    parent.add(g);
    return g;
  };
  const mesh = (parent, geo, mat, x=0,y=0,z=0) => {
    const obj = new T.Mesh(geo,mat);
    obj.position.set(x,y,z);
    obj.castShadow = obj.receiveShadow = true;
    parent.add(obj);
    return obj;
  };
  const sphere = new T.SphereGeometry(1,12,9);
  const oval = (parent,mat,x,y,z,w,h=w,d=w) => {
    const obj = mesh(parent,sphere,mat,x,y,z);
    obj.scale.set(w,h,d);
    return obj;
  };
  const sun = new T.DirectionalLight(0xfff3d9,2.7);
  sun.position.set(-4,7,3);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024,1024);
  Object.assign(sun.shadow.camera,{left:-3,right:3,bottom:-3,top:3});
  sun.shadow.normalBias = .018;
  sun.shadow.bias = -.00035;
  const rim = new T.DirectionalLight(0xd3e6ee,1.95);
  rim.position.set(1,2,-4);
  scene.add(sun,rim,new T.HemisphereLight(0xe0e7dc,0x977659,1.64));
  const root = group(scene);
  const mud = material(0x624024,38,.079);
  const black = material(0x151613,76);
  const pellet = material(0x382a18,35,.059);
  const slime = material(0x706327,102,.009);
  const chalk = material(0xfde5b6,33,.026);
  const straw = material(0xc09746,14,.034);
  const wet = material(0x604521,84,.024);
  const water = material(0x87bbbd,86);
  const shell = material(0x16483d,90), carapace=shell.clone();
  const wing = material(0xd8ddac,80);
  wing.transparent = true;
  wing.opacity = .62;
  const eyes = material(0xb8300c);
  const grub = material(0xffe6ac,52);
  // Dirt and leachate extend beyond the mound, with no circular pedestal.
  const dirt=material(0x39372b,10,.095);
  const soil=new T.PlaneGeometry(60,60,1,1);
  soil.attributes.uv.array.forEach((v,k)=>soil.attributes.uv.array[k]=v*18);
  const floor=mesh(root,soil,dirt,0,-.08);
  floor.rotation.x=-PI/2;
  floor.castShadow=false;
  scene.background=new T.Color(0x25281d);
  scene.fog=new T.Fog(0x25281d,9,16);
  const ooze = new T.MeshPhongMaterial({
    color:0x716126, specular:0x827c61, shininess:66, map, bumpMap:map,bumpScale:.42,
  });
  const slick = ooze.clone();
  slick.color.setHex(0x40341e);
  slick.specular.setScalar(.095);
  const surfaces=[material(0x66522f,39,.069),material(0x4f3d29,21,.092),material(0x443718,83,.034)];
  const radii=[1.81,2.03,2.21];
  function edge(i,a) {
    return radii[i]*(1+.066*sin(3*a+i)+.046*sin(7*a+i)+.029*cos(13*a));
  }
  // Sample a fixed grid so deformation cost is independent of throw count.
  // Lower layers displace the ones above them, even with the cutaway closed.
  const N=49, spacing=5/(N-1);
  const smooth = value => {
    const u=clamp(value,0,1);
    return u*u*(3-2*u);
  };
  // First build up the bank, then release the unsupported material.
  function slideProgress(elapsed,flow) {
    return flow.collapse ? smooth((elapsed-1250)/1270) : smooth((elapsed-1070)/5450);
  }
  const fields=radii.map(()=>({
    current:new Float32Array(N*N), start:new Float32Array(N*N), end:new Float32Array(N*N),
    scars:new Float32Array(N*N), meshes:[], batches:[], begin:0, duration:0, key:'',
  }));
  function lift(i,x,z) {
    const grid=fields[i].current;
    const a=clamp((x+2.5)/spacing,0,N-1.001), b=clamp((z+2.5)/spacing,0,N-1.001);
    const col=Math.floor(a),row=Math.floor(b),k=row*N+col, u=a-col,v=b-row;
    return (grid[k]*(1-u)+grid[k+1]*u)*(1-v)+(grid[k+N]*(1-u)+grid[k+N+1]*u)*v;
  }
  function writeField(i,weights,grid) {
    grid.fill(0);
    for(const [depth,mass] of weights.entries()) {
      for(const [spot,g] of mass.entries()) {
        if(!g) continue;
        const foot=spot>=FOOT;
        const a=(foot?spot-FOOT:spot)*tau/SUMMIT;
        const r=spot===SUMMIT?0:foot?radii[i]*.84:1.02;
        const x=r*sin(a), z=r*cos(a);
        const volume=Math.log1p(g/520);
        const width=(foot?.24:.38)+.14*volume+.09*depth;
        for(let k=0;k<N*N;k++) {
          const X=k%N*spacing-2.5, Z=Math.floor(k/N)*spacing-2.5;
          const d=(X-x)**2+(Z-z)**2;
          const taper=clamp((radii[i]-Math.hypot(X,Z))/(foot?.21:.45),0,1);
          grid[k]+=(foot?.48:.57)*volume*exp(-d/(2*width*width))*taper/(1+.38*depth);
        }
      }
    }
    for(let k=0;k<grid.length;k++) grid[k]=1.4*Math.log1p(grid[k]/1.4);
  }
  function reshape(next,instant,throwing,settling) {
    for(const [i,f] of fields.entries()) {
      const weights=next.terrain.slice(i).map(p=>p.resting);
      const key=JSON.stringify(weights);
      if(!instant && f.key===key) continue;
      // Do not interrupt a freshly animated slide with an intermediate poll.
      if(!instant && !throwing && f.dirty && f.flow && f.flow.id===next.terrain[i].flow?.id) continue;
      f.key=key;
      f.start.set(f.current);
      f.scars.fill(0);
      f.biteKey=null;
      writeField(i,weights,f.end);
      f.flow=throwing && !instant && i<=focus ? next.terrain[focus].flow : null;
      if(f.flow) {
        const {spot,moved,transfers}=f.flow;
        const before=weights[focus-i].slice();
        before[spot]+=moved;
        for(const [to,g] of transfers) before[to]-=g;
        weights[focus-i]=before;
        f.loaded??=new Float32Array(N*N);
        writeField(i,weights,f.loaded);
      }
      f.begin=performance.now()+(f.flow?680:0);
      f.duration=instant?0:settling?2150:f.flow?480:840;
      f.dirty=true;
    }
  }
  // These depressions sit on the same height field as the crust, fluids
  // and scattered debris. Coarse loss of mass is reconciled by the server.
  const dinners=[null,null,null];
  function mealSite(patch) {
    const flow=patch.flow;
    const a=(flow?.route??patch.spot)*tau/SUMMIT;
    const r=patch.spot===SUMMIT?.39:flow?.collapse?1.50:1.26;
    return {x:r*sin(a),z:r*cos(a),a};
  }
  function workAt(i,ms) {
    const dinner=dinners[i];
    if(!dinner) return null;
    const elapsed=Math.max(0,ms-dinner.start);
    return {...feeding(dinner.scrap,elapsed),elapsed};
  }
  function updateScars(i,f,ms) {
    const job=workAt(i,ms);
    if(!job || ms<f.begin) return false;
    const signature=job.total;
    if(f.biteKey===signature) return false;
    f.biteKey=signature;
    f.scars.fill(0);
    if(!signature) return false;
    const {x,z,a}=mealSite(view.terrain[i]);
    function hollow(side,along,width,depth) {
      const px=x+side*cos(a)+along*sin(a),pz=z-side*sin(a)+along*cos(a);
      for(let k=0;k<N*N;k++) {
        const d=(k%N*spacing-2.5-px)**2+(Math.floor(k/N)*spacing-2.5-pz)**2;
        if(d<width*width*9) f.scars[k]+=depth*exp(-d/(width*width));
      }
    }
    const chewing=Math.sqrt(job.eaten/133);
    hollow(0,0,.29,.34*chewing);
    for(let j=0;j<2;j++) {
      const size=Math.sqrt(job.loads[j]/57);
      hollow(j===0?-.32:.32,-.05,.19,.32*size);
    }
    return true;
  }
  function moveTerrain(ms) {
    let changed=false;
    for(const [i,f] of fields.entries()) {
      const scarsChanged=updateScars(i,f,ms);
      if(!f.dirty && !scarsChanged) continue;
      if(ms<f.begin) continue;
      const t=f.duration?Math.min(1,(ms-f.begin)/f.duration):1;
      const ease=t*t*(3-2*t);
      const progress=f.flow?slideProgress(ms-f.begin+680,f.flow):1;
      f.dirty=t<1 || progress<1;
      changed=true;
      for(let k=0;k<f.current.length;k++) {
        const target=f.flow?f.loaded[k]+(f.end[k]-f.loaded[k])*progress:f.end[k];
        f.current[k]=f.start[k]+(target-f.scars[k]-f.start[k])*ease;
      }
      for(const [geo,rest] of f.meshes) {
        const pos=geo.attributes.position;
        for(let k=0;k<pos.count;k++) pos.setY(k,rest[k*3+1]+lift(i,rest[k*3],rest[k*3+2]));
        pos.needsUpdate=true;
        geo.computeVertexNormals();
      }
      for(const [batch,rest] of f.batches) {
        const matrix=batch.instanceMatrix;
        for(let k=12;k<rest.length;k+=16) matrix.array[k+1]=rest[k+1]+lift(i,rest[k],rest[k+2]);
        matrix.needsUpdate=true;
      }
    }
    return changed;
  }
  function bindSurface(i,obj) {
    obj.frustumCulled=false;
    fields[i].meshes.push([obj.geometry,obj.geometry.attributes.position.array.slice()]);
  }
  function height(i,x,z) {
    const r=Math.hypot(x,z)/edge(i,Math.atan2(z,x));
    const lumps=sin(x*4.6+sin(z*4))*cos(z*5)+.46*sin(x*11-z*12)+.19*cos(23*x+17*z);
    const crest=1-r*r+.13*sin(3*x+z)-.13*z;
    return lift(i,x,z)+[.06,.045,.02][i]+[1.04,.67,.34][i]*crest+[.128,.104,.052][i]*lumps;
  }
  // Crooked cylinders with pinched breaks, lobes and blunt ends.
  function stool(points, thickness) {
    const path=new T.CatmullRomCurve3(points.map(([x,y,z])=>vec(x,y,z)));
    const geo=new T.TubeGeometry(path,72,thickness,24,false);
    const pos=geo.attributes.position, uv=geo.attributes.uv;
    for(let j=0;j<=72;j++) {
      const t=j/72, center=path.getPointAt(t);
      const taper=Math.sqrt(Math.min(1,12*t,7*(1-t)));
      for(let k=0;k<=24;k++) {
        const a=tau*k/24, n=j*25+k;
        const w=taper*(.96+.12*sin(24*t)+.06*sin(91*t+4*a)*cos(13*a-73*t)+.06*cos(3*a+9*t)+.052*sin(5*a+44*t)
          -.20*exp(-((t-.53)**2)*650)+.035*sin(a*8+t*87));
        const v=vec().fromBufferAttribute(pos,n).sub(center).multiplyScalar(w);
        pos.setXYZ(n,center.x+v.x,center.y+v.y*.87,center.z+v.z);
        uv.setXY(n,t*1.6,k/24);
      }
    }
    geo.computeVertexNormals();
    return geo;
  }
  const curl=stool([[-.8,0,.24],[-.58,.1,.07],[-.23,.11,-.04],[.06,.02,.1],[.36,.1,.19],[.67,.04,.05]],.245);
  const bent=stool([[-.46,0,.22],[-.4,.1,-.13],[-.19,.18,-.34],[.04,.05,-.38],[.43,.04,-.23],[.55,.02,.05]],.2);
  // Radial surface with a skirt and real volume under each exposed layer.
  function earth(i) {
    const geo = new T.CylinderGeometry(radii[i],radii[i]*.94,1,128,64);
    const p = geo.attributes.position, uv = geo.attributes.uv;
    for (let k=0;k<p.count;k++) {
      const u = Math.min(1, (k%129)/128), v = Math.floor(k/129)/64;
      if (v>1) { p.setXYZ(k,0,-.085,0); continue; }
      const a = u*tau, r = Math.min(1,v*1.1)*edge(i,a);
      const x = r*cos(a), z = r*sin(a);
      const y = height(i,x,z) - Math.max(0,v*11-10)**2*.56;
      p.setXYZ(k,x,y,z);
      uv.setXY(k,x*.87,z*.87+y*.28);
    }
    geo.setIndex(Array.from({length:64*128},(_,n)=>{
      const k=n+Math.floor(n/128);
      return [k,k+1,k+129,k+129,k+1,k+130];
    }).flat());
    geo.computeVertexNormals();
    return mesh(bands[i],geo,surfaces[i]);
  }
  const bands = radii.map(()=>group(root));
  const clod = new T.IcosahedronGeometry(1,2);
  const vertex = clod.attributes.position;
  for (let i=0;i<vertex.count;i++) {
    const v = vec().fromBufferAttribute(vertex,i);
    v.multiplyScalar(1+.12*sin(v.x*6+v.z)*cos(v.y*7)+.075*sin(v.z*13+v.y*8));
    vertex.setXYZ(i,v.x,v.y,v.z);
  }
  // Blend normals at coincident vertices, including both sides of the UV seam.
  clod.computeVertexNormals();
  const normals=clod.attributes.normal;
  const shared=new Map();
  const keys=[];
  for(let i=0;i<vertex.count;i++) {
    const key=vec().fromBufferAttribute(vertex,i).toArray().map(n=>n.toFixed(4)).join(',');
    keys.push(key);
    if(!shared.has(key)) shared.set(key,vec());
    shared.get(key).add(vec().fromBufferAttribute(normals,i));
  }
  for(const [i,key] of keys.entries()) {
    const n=shared.get(key).normalize();
    normals.setXYZ(i,n.x,n.y,n.z);
  }
  // Batch hundreds of crumbs, pellets and glistening folds into a few draws.
  const crumb = new T.IcosahedronGeometry(1,1);
  function scatter(i,count,mat,size,flat,geo=clod) {
    const batch = new T.InstancedMesh(geo,mat,count);
    const obj = new T.Object3D();
    for (let j=0;j<count;j++) {
      const a=rand()*tau, r=Math.sqrt(rand())*radii[i]*.99;
      const x=r*cos(a),z=r*sin(a), w=size*(.18+.82*rand()**2);
      obj.position.set(x,height(i,x,z)+(geo.type==='CylinderGeometry'?.039:-w*.10),z);
      obj.scale.set(w,w*flat,w*(.5+rand()*.65));
      obj.rotation.set(rand()*.32,rand()*tau,rand()*.24);
      obj.updateMatrix();
      batch.setMatrixAt(j,obj.matrix);
      batch.setColorAt(j,new T.Color().setRGB(.45+rand()*.74,.56+rand()*.52,.42+rand()*.46));
    }
    batch.castShadow = batch.receiveShadow = true;
    bands[i].add(batch);
    batch.frustumCulled=false;
    fields[i].batches.push([batch,batch.instanceMatrix.array.slice()]);
  }
  for (let i=0;i<3;i++) {
    bindSurface(i,earth(i));
    scatter(i,190,surfaces[i],[.25,.31,.23][i],[.43,.69,.32][i]);
    scatter(i,430,pellet,.086,.76,crumb);
    scatter(i,160,i===2?slime:straw,.054,.59,crumb);
    scatter(i,28,i===2?wet:mud,.19,.53,clod);
    // Broken straw and darker plant fibres protruding from the crust.
    const fibre=new T.CylinderGeometry(.045,.11,1.9,4);
    fibre.rotateZ(PI/2);
    scatter(i,430,straw,.125,.86,fibre);
    scatter(i,380,pellet,.16,1.05,fibre);
  }
  for(const [x,z,a,size,geo,mat] of [
    [-.18,-.13,.37,1.08,curl,mud],[.13,.17,-.41,.93,bent,wet],
    [-.78,.41,1.1,.84,curl,pellet],[.85,-.37,1.4,.89,bent,mud],
    [-.42,-.8,2.54,.79,bent,pellet],[.59,.66,2.76,.66,curl,wet]
  ]) {
    const log=mesh(bands[0],geo.clone(),mat,x,height(0,x,z)+.02,z);
    log.rotation.order='YXZ';
    log.rotation.y=a;
    log.rotation.z=.51*(z*sin(a)-x*cos(a));
    log.scale.setScalar(size);
    log.updateMatrix();
    log.geometry.applyMatrix4(log.matrix);
    log.position.set(0,0,0);
    log.rotation.set(0,0,0);
    log.scale.setScalar(1);
    bindSurface(0,log);
  }
  // Straw, grit and muddy puddles on the ground.
  for(const [mat,count] of [[dirt,1200],[straw,220],[slick,52]]) {
    const batch=new T.InstancedMesh(crumb,mat,count);
    const obj=new T.Object3D();
    for(let j=0;j<count;j++) {
      const a=rand()*tau,r=mat===slick?1.7+rand()*.94:1.75+rand()*5;
      const w=rand()**2;
      obj.position.set(sin(a)*r,-.076,cos(a)*r);
      if(mat===slick) obj.scale.set(.24+.44*w,.021,.12+.38*w);
      else if(mat===straw) obj.scale.set(.011,.012,.16*w+.022);
      else obj.scale.set(.027+.12*w,.014+.058*w,.04+.08*w);
      obj.rotation.y=rand()*tau;
      obj.updateMatrix();
      batch.setMatrixAt(j,obj.matrix);
      batch.setColorAt(j,new T.Color().setScalar(.3+rand()*.92));
    }
    batch.receiveShadow=true;
    root.add(batch);
  }
  const pools=bands.map((band,i)=>oval(band,i===2?slime:slick,0,0,0,radii[i]*.86,.058,radii[i]*.84));
  // The airborne portion compresses into a persistent, terrain-following stain.
  // Keep the last three landings per layer until decomposition.
  const drops=bands.map(b=>group(b));
  const stains=bands.map(b=>Array.from({length:3},()=>{
    const geo=new T.PlaneGeometry(1,1,64,18);
    const stain=mesh(b,geo,wet);
    stain.frustumCulled=false;
    stain.visible=false;
    return stain;
  }));
  // The supporting surface changes at the lip of each layer.
  function groundAt(i,x,z) {
    const r=Math.hypot(x,z);
    let floor=-.072;
    for(let n=2;n>=i;n--) {
      if(n!==2) floor-=[0,.31,.215][n+1];
      if(r<edge(n,Math.atan2(z,x))) floor=Math.max(floor,height(n,x,z));
      if(r<radii[n]*.84) floor=Math.max(floor,pools[n].position.y+.052);
    }
    return floor;
  }
  // Expose dark, ragged interiors at the edges of each feeding pocket.
  function biteDepth(i,x,z) {
    const f=fields[i];
    const col=clamp(Math.round((x+2.5)/spacing),0,N-1);
    const row=clamp(Math.round((z+2.5)/spacing),0,N-1);
    return clamp(f.scars[row*N+col]*3.7,0,1);
  }
  function spread(i,drop,elapsed,stain=drop?.userData.stain) {
    if(!stain || elapsed<0) return;
    const {key,heading}=stain.userData;
    const soft=key==='pig'||key==='cow';
    const remaining=view.terrain[i].mass[stain.userData.spot] ?? 0;
    const radius=(soft?.77:key==='dog'?.57:.44)*Math.min(1,Math.cbrt(remaining/320));
    if(!radius) { stain.visible=false; return; }
    const fast=1-exp(-elapsed*10), slow=1-exp(-elapsed*1.07);
    const reach=radius*(.29+.48*fast+.23*slow);
    stain.visible=true;
    const geo=stain.geometry,pos=geo.attributes.position;
    for(let k=0;k<=18;k++) for(let j=0;j<=64;j++) {
      const u=k/18,a=tau*j/64;
      const r=u*reach*(1+u*(.14*sin(a*5)+.095*cos(a*7)+.09*sin(13*a)));
      const across=r*sin(a);
      const along=r*cos(a)+slow*(soft?.35:.23)*u**2*(1+.58*sin(a*5));
      const x=stain.userData.x+across*cos(heading)+along*sin(heading);
      const z=stain.userData.z-across*sin(heading)+along*cos(heading);
      const h=groundAt(i,x,z);
      const thickness=(1-u*u)*(.13+.09*(1-slow)+.027*sin(17*x+12*z));
      pos.setXYZ(65*k+j,x,h+.037+thickness*(1-biteDepth(i,x,z)),z);
    }
    pos.needsUpdate=true;
    geo.computeVertexNormals();
  }
  function land(i,key,spot,falling) {
    const drop=drops[i];
    const heading=spot*tau/SUMMIT, radius=spot===SUMMIT?0:1.02;
    const x=sin(heading)*radius,z=cos(heading)*radius;
    portion(drop,key);
    // Bake local piece transforms only once. Every vertex then has its own
    // contact height, so the downhill edge cannot hang in midair.
    for(const obj of drop.children) {
      obj.updateMatrix();
      obj.geometry=obj.geometry.clone().applyMatrix4(obj.matrix);
      obj.position.set(0,0,0);
      obj.scale.setScalar(1);
      obj.rotation.set(0,0,0);
      obj.userData.rest=obj.geometry.attributes.position.array.slice();
      obj.geometry.setAttribute('color',new T.BufferAttribute(new Float32Array(obj.userData.rest.length).fill(1),3));
      obj.material=obj.material.clone();
      obj.material.vertexColors=true;
      obj.frustumCulled=false;
    }
    drop.position.set(x,height(i,x,z)+.1,z);
    const solid=key==='goat'||key==='leaves';
    drop.userData.solid=solid;
    drop.userData.shape=null;
    drop.userData.settled=!falling;
    drop.userData.stain=null;
    if(!solid) {
      const stain=stains[i].shift();
      stains[i].push(stain);
      stain.visible=false;
      stain.material=key==='pig'?ooze:key==='chicken'||key==='pigeon'?chalk:key==='dog'?mud:wet;
      stain.userData={heading,key,x,z,spot};
      drop.userData.stain=stain;
      if(!falling) spread(i,drop,9);
    }
  }
  function clearPortion(parent) {
    for(const piece of parent.children) { piece.geometry.dispose(); piece.material.dispose(); }
    parent.clear();
  }
  const bolus=new T.SphereGeometry(1,36,22);
  function portion(parent,key) {
    clearPortion(parent);
    if (key==='dog') mesh(parent,curl,mud).scale.setScalar(.81);
    else if (key==='goat' || key==='leaves') {
      for (let j=0;j<16;j++) {
        const leaf = key==='leaves';
        oval(parent,leaf?straw:pellet,rand()-.5,rand()*.26,rand()-.5,.112,leaf?.015:.105,leaf?.23:.14).rotation.y=rand()*tau;
      }
    } else {
      const bird = key==='pigeon'||key==='chicken';
      const mat = key==='pig'?slime:bird?chalk:wet;
      for(let j=0;j<7;j++) {
        const piece=mesh(parent,bolus,bird && j%3===0?slime:mat,.57*(rand()-.5),j*.033,.57*(rand()-.5));
        piece.scale.set(.48-j*.028,key==='cow'?.18:.11,.42-j*.024);
      }
    }
  }

  const loadMaterial=material(0x986638,48,.072);
  function insect(fly) {
    const body = group(root), legs=[], wings=[];
    oval(body,fly?shell:black,0,0,0,.135,.097,.083);
    oval(body,black,.128,0,0,.066,.069,.075);
    for(const side of [-1,1]) {
      oval(body,fly?eyes:shell,.16,.028,side*.048,.032);
      if(fly) wings.push(oval(body,wing,-.04,.086,side*.093,.16,.008,.068));
      else oval(body,carapace,-.034,.046,side*.043,.118,.069,.051);
      for(let j=-1;j<=1;j++) {
        const leg = group(body);
        leg.position.set(j*.077,0,side*.046);
        oval(leg,black,0,0,.052*side,.012,.014,.078).rotation.x=-side*.33;
        oval(leg,black,0,-.045,.139*side,.012,.012,.084).rotation.x=side*1.12;
        legs.push(leg);
      }
    }
    const ball=fly?null:mesh(root,clod,loadMaterial);
    if(ball) {
      ball.visible=false;
      for(let j=0;j<9;j++) {
        const a=tau*j/9,b=.65*sin(j*2.7);
        oval(ball,j%2?pellet:straw,cos(a)*cos(b),b,sin(a)*cos(b),.088,.044,.063);
      }
    }
    return {body,legs,wings,ball};
  }
  const beetles = [insect(false),insect(false)];
  // A beetle backs down the bank, pushing the piece with its hind legs.
  // Position the load independently so it follows the actual slope.
  function haul(bug,j,job,site,level,t) {
    const {body,ball,legs}=bug;
    const age=job.elapsed-BEETLE_START[j];
    if(age < -3000 || age > ROLL_MS+HAUL_MS+450) return false;
    const side=j===0?-1:1;
    const approach=smooth((age+3000)/3000);
    const form=smooth(age/ROLL_MS);
    const run=smooth((age-ROLL_MS)/HAUL_MS);
    const fade=1-smooth((age-ROLL_MS-HAUL_MS)/450);
    const a=site.a;
    const dx=cos(a)*side, dz=-sin(a)*side;
    const startX=site.x+dx*.32-.05*sin(a),startZ=site.z+dz*.32-.05*cos(a);
    const destination=a+side*1.14;
    const endX=2.58*sin(destination), endZ=2.58*cos(destination);
    const heading=Math.atan2(endZ-startZ,endX-startX);
    const nx=cos(heading),nz=sin(heading);
    const sway=.04*sin(t*9)*sin(form*PI);
    const x=startX+(endX-startX)*run+sway*dx;
    const z=startZ+(endZ-startZ)*run+sway*dz;
    const radius=(.11+.133*form)*fade;
    ball.visible=age>0;
    ball.position.set(x,level(x,z)+radius*(.54+.52*form),z);
    ball.scale.set(radius*(1.46-.46*form),radius*(.48+.52*form),radius);
    ball.rotation.order='YXZ';
    ball.rotation.y=-heading;
    ball.rotation.z=-form*4-run*Math.hypot(endX-startX,endZ-startZ)/.21;
    const gap=.25+.18*form+.036*sin(t*10)*(1-run);
    const bx=x-nx*gap+dx*(1-approach)*1.76,bz=z-nz*gap+dz*(1-approach)*1.76;
    body.visible=true;
    body.position.set(bx,level(bx,bz)+.145+.024*sin(t*9),bz);
    body.rotation.order='YXZ';
    body.rotation.y=-heading+PI*smooth((age-450)/1750);
    body.rotation.z=clamp(Math.atan2(level(x,z)-level(bx,bz),gap),-.75,.75)*cos(PI*form);
    body.scale.setScalar(1.43*fade*smooth((age+3000)/600));
    legs.forEach((leg,k)=>leg.rotation.y=(k%3-1)*.66+.53*sin(t*17+k*PI));
    return true;
  }
  const flies = Array.from({length:8},()=>insect(true));
  // The liquid and insects share a height sampler with the heap. Each ring
  // is a section of a deformable tube, all bodies share one draw per batch.
  function tubes(count,steps,sides,mat) {
    const geo=new T.BufferGeometry();
    const pos=new T.BufferAttribute(new Float32Array(count*(steps+1)*sides*3),3);
    const colors=[],indices=[],uv=[];
    for(let j=0;j<count;j++) for(let k=0;k<=steps;k++) for(let l=0;l<sides;l++) {
      const n=(j*(steps+1)+k)*sides+l, next=l===sides-1?n-sides+1:n+1;
      if(k<steps) indices.push(n,next,n+sides,next,next+sides,n+sides);
      const c=mat===grub ? (k===steps-1?.16:k%3===0?.73:1) : .59+.4*sin(j*13)**2;
      colors.push(c,c,c);
      uv.push(l/sides,k/steps);
    }
    geo.setIndex(indices);
    geo.setAttribute('position',pos);
    geo.setAttribute('color',new T.Float32BufferAttribute(colors,3));
    geo.setAttribute('uv',new T.Float32BufferAttribute(uv,2));
    const skin=mat.clone();
    skin.vertexColors=true;
    skin.side=T.DoubleSide;
    const body=mesh(root,geo,skin);
    body.frustumCulled=false;
    const circle=Array.from({length:sides},(_,j)=>[cos(j*tau/sides),sin(j*tau/sides)]);
    return (amount,point)=>{
      for(let j=0;j<amount;j++) {
        let prev=point(j,0), cur=prev;
        for(let k=0;k<=steps;k++) {
          const next=k===steps?cur:point(j,(k+1)/steps);
          const tangent=vec(next.x-prev.x,next.y-prev.y,next.z-prev.z).normalize();
          const side=vec(-tangent.z,0,tangent.x).normalize();
          const up=vec().crossVectors(tangent,side);
          for(let l=0;l<sides;l++) {
            const [a,b]=circle[l],w=a*cur.w,h=b*cur.h;
            pos.setXYZ((j*(steps+1)+k)*sides+l,cur.x+w*side.x+h*up.x,cur.y+h*up.y,cur.z+w*side.z+h*up.z);
          }
          prev=cur;
          cur=next;
        }
      }
      geo.setDrawRange(0,amount*steps*sides*6);
      pos.needsUpdate=true;
      geo.computeVertexNormals();
    };
  }
  const wriggle=tubes(39,30,8,grub);
  const runoff=tubes(12,48,10,ooze);
  const trails=Array.from({length:12},(_,j)=>({
    angle:j*2.4+.12, speed:.15+rand()*.16, width:.044+rand()*.053, phase:rand(),
  }));
  const blobs=trails.map(()=>oval(root,ooze,0,0,0,.05));
  function livingSurface(t,base,ground,species,impact,meal,seconds) {
    const band=bands[focus];
    const surface=(x,z)=>base+band.scale.y*groundAt(focus,x,z);
    const wetness=ground.wet/100;
    const count=Math.min(12,3+Math.round(wetness*10));
    const surge=impact>0 && ['water','feed'].includes(kind)?exp(-impact*1.35):0;
    blobs.forEach((blob,j)=>blob.visible=j<count);
    runoff(count,(j,u)=>{
      const tr=trails[j], phase=(t*tr.speed+tr.phase)%1;
      const a=tr.angle+.052*sin(u*8+j)+.024*sin(u*14+t*1.6);
      const r=edge(focus,PI/2-a)*(.38+.606*u);
      const x=r*sin(a),z=r*cos(a);
      const y=surface(x,z);
      const bulb=exp(-((u-phase)**2)*180);
      const w=tr.width*(.54+.7*wetness+surge)*(.7+.24*sin(u*23+j-t*3)+bulb)*Math.min(1,10*u,12*(1-u));
      if(u===1) {
        const blob=blobs[j], fall=phase**6;
        blob.position.set(x*(1+.11*fall),y+.035-(y+.07)*fall,z*(1+.11*fall));
        blob.scale.setScalar(tr.width*(.25+phase));
        blob.scale.y*=1+2*fall;
      }
      return {x,y:y+.022,z,w,h:w*.65};
    });
    const usual=species==='larvae'||ground.brood?39:focus===0?22:focus===1?10:6;
    const brood=meal && seconds>0?Math.max(usual,26):usual;
    wriggle(brood,(j,u)=>{
      const a=j*2.4+.095*sin(t*.71+j*6)+.22*(u-.5)*cos(3*j)+.027*sin(6*u+t*4+j);
      const crawl=t*(4+j%4)+j*17;
      const r=1.09+.36*sin(j*9.1)+.31*(u-.5)*sin(j*3)+.043*sin(crawl-5*u);
      let x=r*sin(a),z=r*cos(a);
      let rise=0;
      if(meal && j%4!==0) {
        const approach=smooth((seconds-.17*(j%7))/(2.2+.49*(j%6)))*meal.strength;
        const bearing=j*2.4+.22*sin(t+j);
        const ring=.26+.058*(j%6)+.19*(u-.5)+.034*sin(crawl-5*u);
        const bend=.046*cos(5*u+crawl);
        x+=(meal.x+ring*sin(bearing)+bend*cos(bearing)-x)*approach;
        z+=(meal.z+ring*cos(bearing)-bend*sin(bearing)-z)*approach;
        rise=approach*(.225-.18*ring-.055*u*u*(1+sin(crawl)));
        const bite=approach*u*u*(.25+.09*sin(crawl));
        x+=(meal.x-x)*bite;
        z+=(meal.z-z)*bite;
      }
      const w=(.041+.008*sin(j*4))*(.99-.34*u+.12*cos(20*PI*u))*
        Math.sqrt(Math.min(1,8*u,5*(1-u)))*(1+.12*sin(8*u-crawl));
      const y=surface(x,z)+rise+.055+.026*sin(crawl-u*6)+.075*u**4*(1+sin(crawl*.54));
      return {x,y,z,w,h:w};
    });
  }
  // Clods follow the falling face and fan out as the lip gives way.
  const rubble=new T.InstancedMesh(clod,wet,26);
  rubble.frustumCulled=false;
  rubble.castShadow=rubble.receiveShadow=true;
  root.add(rubble);
  const stone=new T.Object3D();
  function tumble(progress,flow,level) {
    rubble.visible=!!flow && progress>0 && progress<1;
    if(!rubble.visible) return;
    rubble.count=flow.collapse?26:9;
    for(let j=0;j<rubble.count;j++) {
      const v=clamp(progress*1.35-(j%7)*.053,0,1);
      const heading=flow.route*tau/SUMMIT+sin(j*3.71)*(.085+v*(flow.collapse?.46:.14));
      const radius=flow.spot===SUMMIT?.1:1;
      const r=radius+v*((flow.spot===SUMMIT?1.09:radii[focus]+.16)-radius)+.095*cos(5*j);
      const x=r*sin(heading),z=r*cos(heading);
      const size=(flow.collapse?.168:.09)*(.76+.35*sin(j*12.3))*Math.sqrt(sin(PI*v));
      stone.scale.set(size*1.21,size*.9,size);
      stone.rotation.set(v*9+j,heading,v*5);
      stone.position.set(x,level(x,z)+size*(1+.8*Math.abs(sin(v*6+j))),z);
      stone.updateMatrix();
      rubble.setMatrixAt(j,stone.matrix);
    }
    rubble.instanceMatrix.needsUpdate=true;
  }
  const meals=[null,null,null];
  function mealAt(index,ms) {
    const meal=meals[index];
    return meal && ms<meal.end ? meal : null;
  }
  const bubbles = Array.from({length:14},()=>oval(root,slime,0,0,0,.1));
  const splash = Array.from({length:28},()=>oval(root,wet,0,0,0,.05));
  let view, focus=0, yaw=0, pitch=.48, zoom=1, velocity=0, last=0;
  let hitLayer=0;
  let kind='', started=-10, angle=0, previousWorld;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const pointers = new Map();
  const distance = () => {
    const [a,b]=pointers.values();
    return Math.hypot(a.x-b.x,a.y-b.y);
  };
  let tap;
  canvas.onpointerdown = e => {
    tap=pointers.size ? null : {x:e.clientX,y:e.clientY};
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});
    velocity=0;
  };
  canvas.onpointermove = e => {
    const p=pointers.get(e.pointerId);
    if(!p) return;
    if(tap && Math.hypot(e.clientX-tap.x,e.clientY-tap.y)>8) tap=null;
    const d=pointers.size===2?distance():0;
    const dx=e.clientX-p.x,dy=e.clientY-p.y;
    p.x=e.clientX; p.y=e.clientY;
    if(d) zoom=clamp(zoom*distance()/d,.78,2.1);
    else {
      velocity=clamp(dx*.009,-.09,.09);
      yaw+=dx*.012;
      pitch=clamp(pitch+dy*.007,.13,1.44);
    }
  };
  canvas.onpointerup = e => {
    if(!tap || !(mealAt(focus,performance.now())?.flies || flyCount(focus,view.layers[focus].odor))) return;
    const rect=canvas.getBoundingClientRect();
    for(const bug of flies) {
      if(!bug.body.visible) continue;
      const pt=bug.body.getWorldPosition(vec()).project(camera);
      const x=rect.left+(1+pt.x)*rect.width/2, y=rect.top+(1-pt.y)*rect.height/2;
      if(Math.hypot(x-e.clientX,y-e.clientY)<32) {
        bug.gone=performance.now()+2400;
        onSwat(focus);
        break;
      }
    }
  };
  canvas.onlostpointercapture = e => pointers.delete(e.pointerId);
  canvas.onwheel = e => {
    e.preventDefault();
    zoom=clamp(zoom*Math.exp(-e.deltaY*.001),.78,2.1);
  };
  canvas.onkeydown = e => {
    if(e.key==='ArrowRight') yaw+=.23;
    else if(e.key==='ArrowLeft') yaw-=.23;
    else if(e.key==='ArrowUp') pitch=clamp(pitch+.13,.13,1.44);
    else if(e.key==='ArrowDown') pitch=clamp(pitch-.13,.13,1.44);
    else if(['+','=','-'].includes(e.key)) zoom=clamp(zoom+(e.key==='-'?-.15:.15),.78,2.1);
    else return;
    e.preventDefault();
  };
  let visible=true;
  new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;}).observe(canvas);
  new ResizeObserver(()=>{
    if(!canvas.clientWidth) return;
    renderer.setPixelRatio(Math.min(1.65,devicePixelRatio));
    renderer.setSize(canvas.clientWidth,canvas.clientHeight,false);
    camera.aspect=canvas.clientWidth/canvas.clientHeight;
    camera.updateProjectionMatrix();
  }).observe(canvas);

  const red=material(0xac2911,50);
  const mites=Array.from({length:10},()=>{
    const mite=group(root);
    oval(mite,red,0,0,0,.082,.059,.064);
    oval(mite,black,.069,0,0,.035);
    for(const side of [-1,1]) for(let j=-1;j<2;j++)
      oval(mite,black,.042*j,-.024,.063*side,.009,.009,.04);
    return mite;
  });
  function update(next,index,event) {
    const leader=next.colony.find(b=>b.id===next.leader);
    carapace.color.set(leader?.color??0x16483d);
    carapace.emissive.set(leader?.rare?0x764300:0);
    const reset=previousWorld!==next.key;
    const fresh=event && performance.now()-event.at<1850 && event!==update.lastEvent;
    const settling=view?.tick!==next.tick;
    if(reset) {
      stains.flat().forEach(stain=>stain.visible=false);
      for(const drop of drops) {clearPortion(drop);drop.userData={};}
      previousWorld=next.key;
      started=-10;
      kind='';
    }
    const now=performance.now();
    for(const [i,bait] of next.bait.entries()) {
      const patch=next.terrain[i];
      if(!patch.work) dinners[i]=null;
      else if(reset || dinners[i]?.id!==patch.flow?.id) {
        dinners[i]={id:patch.flow.id,scrap:patch.last,start:now-(next.now-patch.work.at)};
      }
      // Swatting the last fly must not interrupt the larvae.
      if(!bait) {
        if(patch.work && next.now-patch.work.at<BAIT_MS) {
          const site=mealSite(patch);
          const start=now-(next.now-patch.work.at);
          meals[i]={id:patch.flow.id,x:site.x,z:site.z,flies:0,start,end:start+BAIT_MS};
        } else meals[i]=null;
        continue;
      }
      if(!reset && meals[i]?.id===bait.id) {
        meals[i].flies=bait.flies;
        continue;
      }
      const elapsed=fresh && event.kind==='feed' && i===index ? 0 : BAIT_MS-(bait.until-next.now);
      const angle=bait.spot*tau/SUMMIT, r=bait.spot===SUMMIT?0:1.02;
      const prior=reset?null:mealAt(i,now);
      meals[i]={...bait,x:r*sin(angle),z:r*cos(angle),start:now-elapsed+680,end:now-elapsed+BAIT_MS};
      if(prior && now>prior.start) {
        meals[i].from={x:prior.x,z:prior.z,age:(now-prior.start)/1000};
      }
    }
    view=next;
    if(focus!==index || (event!==update.lastEvent && event?.kind!=='swat')) {
      const falling=drops[hitLayer];
      if(kind==='feed') {
        spread(hitLayer,falling,9);
        falling.position.y=height(hitLayer,falling.position.x,falling.position.z)+.1;
      }
    }
    if (focus!==index) {
      started=-10;
      zoom=1;
    }
    focus=index;
    reshape(next,reset || reduced,fresh && event.kind==='feed',settling);
    for(const [i,ground] of view.layers.entries()) {
      const drop=drops[i];
      pools[i].position.y=[-.24,-.18,-.069][i]+ground.wet*.00157+(view.disaster?.kind==='flood' && view.disaster.layer===i?.19:0);
      const patch=view.terrain[i];
      if(drop.userData.tick!==view.tick || drop.userData.deposit!==patch.last || drop.userData.spot!==patch.spot) {
        drop.userData.mass=patch.mass[patch.spot];
        drop.userData.deposit=patch.last;
        drop.userData.spot=patch.spot;
        drop.userData.tick=view.tick;
        if(!(fresh && event.kind==='feed' && i===index)) stains[i].forEach(stain=>stain.visible=false);
        drop.userData.stain=null;
        if(patch.last && patch.mass[patch.spot]>0 && !(fresh && event.kind==='feed' && i===index)) land(i,patch.last,patch.spot,false);
        else clearPortion(drop);
      }
      surfaces[i].roughness=clamp(1.12-ground.wet*.0038,.72,1);
    }
    if(fresh && event.kind!=='swat') {
      update.lastEvent=event;
      hitLayer=index;
      kind=event.kind;
      started=performance.now()/1000;
      angle=-yaw;
      if(kind==='feed') {
        angle=(event.spot??0)*tau/SUMMIT;
        land(focus,event.scrap || 'cow',event.spot??0,true);
      }
    }
  }

  function animate(ms) {
    requestAnimationFrame(animate);
    if (!view || !visible || document.hidden || !canvas.isConnected || ms-last<30) return;
    const dt=Math.min(.08,(ms-last)/1000);
    last=ms;
    const t=reduced ? 0 : ms/1000;
    const age=reduced ? 10 : ms/1000-started;
    const ground=view.layers[focus], species=view.fauna[focus];
    const job=workAt(focus,ms);
    const site=mealSite(view.terrain[focus]);
    if(!pointers.size && !reduced) {
      yaw+=velocity*dt*60;
      velocity*=exp(-dt*6);
    }
    root.rotation.y=yaw;
    const reshaped=moveTerrain(ms);
    if(reshaped) {
      for(const [i,drop] of drops.entries()) {
        drop.userData.shape=null;
        for(const stain of stains[i]) {
          if(stain.visible && (stain!==drop.userData.stain || drop.userData.settled)) spread(i,null,9,stain);
        }
      }
    }
    const flow=view.terrain[focus].flow;
    const field=fields[focus];
    const progress=flow && field.flow?.id===flow.id && !reduced ? slideProgress(ms-field.begin+680,flow) : 1;
    const meal=mealAt(focus,ms);
    const sinceImpact=meal?(ms-meal.start)/1000:0;
    const seconds=meal ? reduced?8:sinceImpact+(meal.from?meal.from.age+.68:0) : 0;
    let base=0;
    const impact=age-(kind==='feed'?.68:0);
    const pulse=impact>=0 ? sin(impact*13)*exp(-impact*2.7) : 0;
    for(let i=2;i>=0;i--) {
      const band=bands[i], g=view.layers[i];
      band.visible=i>=focus;
      band.position.y=base;
      if(!band.visible) continue;
      const hit=i===focus?pulse:0;
      const breath=sin(t*(1.9+g.temp*.018)+i)*(.013+g.life*.00022);
      band.scale.y=1+breath+(g.air-50)*.0024-hit*(kind==='press'?.43:.23);
      band.scale.x=1-breath*.4+hit*.091;
      band.scale.z=1+breath*.29+hit*.068;
      band.rotation.y=kind==='loosen'?hit*.88:0;
      band.rotation.z=sin(t*2+i)*.014+hit*.06;
      const drop=drops[i];
      const active=i===hitLayer && kind==='feed' && age<6;
      const landed=active?impact:10;
      const squash=1-exp(-Math.max(0,landed)*16);
      const creep=1-exp(-Math.max(0,landed)*1.3);
      const solid=drop.userData.solid;
      const patch=view.terrain[i];
      const bites=workAt(i,ms);
      const nibbled=bites?Math.sqrt(bites.total/247):0;
      const residual=(active?1:Math.min(1,Math.cbrt(patch.mass[patch.spot]/360)))*(1-.32*nibbled);
      const width=(1+squash*(solid?.17:.14)+creep*.08)*Math.max(.15,residual);
      drop.scale.set(width,(1-(solid?.17:.63)*squash-.12*creep)*(1-.42*nibbled),width);
      drop.rotation.y=landed<0?-landed*5:0;
      const motion=view.terrain[i].flow;
      if(motion && drop.children.length) {
        const shift=motion.collapse?.48:motion.spot===SUMMIT?.39:.24;
        const a=motion.route*tau/SUMMIT;
        const fraction=fields[i].flow?.id===motion.id && !reduced?slideProgress(ms-fields[i].begin+680,motion):1;
        const radius=(motion.spot===SUMMIT?0:1.02)+fraction*shift;
        drop.position.x=sin(a)*radius;
        drop.position.z=cos(a)*radius;
        if(drop.userData.stain) {
          const stain=drop.userData.stain;
          const moved=stain.userData.x!==drop.position.x || stain.userData.z!==drop.position.z;
          Object.assign(stain.userData,{x:drop.position.x,z:drop.position.z,heading:a});
          if(moved && drop.userData.settled) spread(i,drop,9);
        }
      }
      const {x,z}=drop.position;
      const contact=groundAt(i,x,z)+.1;
      drop.position.y=contact+(landed<0?1.84*(1-(age/.68)**2):0);
      if(landed>=0 && drop.userData.shape!==Math.min(landed,6)) {
        drop.userData.shape=Math.min(landed,6);
        for(const piece of drop.children) {
          const pos=piece.geometry.attributes.position,rest=piece.userData.rest;
          const thickness=solid?.06:.084;
          for(let k=0;k<pos.count;k++) {
            const h=groundAt(i,x+rest[3*k]*width,z+rest[3*k+2]*width);
            const bitten=biteDepth(i,x+rest[3*k]*width,z+rest[3*k+2]*width);
            const shade=1-.86*bitten;
            piece.geometry.attributes.color.setXYZ(k,shade,shade,shade);
            pos.setY(k,rest[3*k+1]*(1-.72*bitten)+(h+thickness*(1-bitten)-contact)*squash/drop.scale.y);
          }
          pos.needsUpdate=true;
          piece.geometry.attributes.color.needsUpdate=true;
          piece.geometry.computeVertexNormals();
        }
      }
      if(active && !drop.userData.settled) {
        spread(i,drop,landed);
        if(landed>4) drop.userData.settled=true;
      }
      if(i!==focus) base+=[0,.31,.215][i]*band.scale.y;
    }
    const level=(x,z)=>base+groundAt(focus,x,z)*bands[focus].scale.y;
    if(!reduced && progress===1 && view.disaster?.kind==='slide' && view.disaster.layer===focus) {
      const cycle=t/4;
      tumble(Math.min(1,(cycle%1)*2),{collapse:true,spot:0,route:(Math.floor(cycle)*5)%SUMMIT},level);
    } else tumble(progress,flow,level);
    if(meal) {
      meal.strength=reduced?1:smooth((meal.end-ms)/4200);
      if(meal.id===flow?.id) {
        const portion=drops[focus].position;
        const origin=meal.from??portion;
        const travel=reduced?1:smooth(sinceImpact/1.45);
        meal.x=origin.x+(portion.x-origin.x)*travel;
        meal.z=origin.z+(portion.z-origin.z)*travel;
      }
    }
    let peak=0;
    for(const h of fields[focus].current) peak=Math.max(peak,h);
    const extra=Math.max(0,peak-.92);
    const center=[.95,.46,.18][focus]+.21*peak+.31*extra;
    const distance=(Math.max(6.6,7.63/camera.aspect)+.12*peak+.89*extra)/zoom;
    camera.position.set(0,center+distance*sin(pitch),distance*cos(pitch));
    camera.lookAt(0,center-.061*distance,0);
    for (const [j,bug] of [...beetles,...flies].entries()) {
      const fly=j>=2;
      const {body,legs,wings,ball}=bug;
      if(!fly) {
        ball.visible=false;
        body.rotation.z=0;
        if(job && !reduced && haul(bug,j,job,site,level,t)) continue;
      }
      const visitors=meal && seconds>0 ? meal.flies : 0;
      const population=Math.max(view.disaster?.kind==="swarm" && view.disaster.layer===focus?10:0,visitors,flyCount(focus,ground.odor),species==='drainFlies'?5:0);
      body.visible=fly ? ms>=(bug.gone??0) && j-2<population : species==='beetles' || (focus===1 && !!view.leader);
      if(!body.visible) continue;
      const a=j*2.4+t*(fly?.82:.32), r=fly?1.39+.42*sin(t*3+j):1.34+.16*sin(a*3);
      let x=r*sin(a), z=r*cos(a), liftOff=fly?.66+.17*sin(t*5+j):.19;
      body.rotation.y=a;
      if(fly && meal) {
        const approach=smooth((seconds-.1*(j-2))/(1+.13*(j%4)))*meal.strength;
        const orbit=(j-2)*tau/Math.max(1,population)+t*.91+.18*sin(j+t*2), radius=.42+.102*sin(t*4+j);
        x+=(meal.x+sin(orbit)*radius-x)*approach;
        z+=(meal.z+cos(orbit)*radius-z)*approach;
        const hover=.26+.26*Math.max(0,sin(t*3+j))+.07*(j%3);
        liftOff+=(hover-liftOff)*approach;
        body.rotation.y=a+Math.atan2(sin(orbit-a),cos(orbit-a))*approach;
      }
      body.position.set(x,level(x,z)+liftOff,z);
      body.scale.setScalar(fly?.76:1.28);

      legs.forEach((leg,k)=>leg.rotation.y=(k%3-1)*.66+.39*sin(t*17+k*PI));
      wings.forEach((w,k)=>w.rotation.x=(k?1:-1)*(.64+.55*sin(t*43)));
    }
    mites.forEach((mite,j)=>{
      mite.visible=!!view.war?.infested;
      if(!mite.visible) return;
      const a=j*2.4+t*.6, r=.85+.55*sin(j+t);
      const x=r*sin(a),z=r*cos(a);
      mite.position.set(x,level(x,z)+.066+.012*sin(t*25+j),z);
      mite.rotation.y=a+.6*sin(t*7+j);
    });
    livingSurface(t,base,ground,species,impact,meal,seconds);
    bubbles.forEach((bubble,j)=>{
      bubble.visible=j<(ground.wet+ground.odor-85)/6 || (kind==='ferment' && age<2);
      if(!bubble.visible) return;
      const a=j*2.4,r=.78+.68*sin(j*6.9),x=r*sin(a),z=r*cos(a);
      bubble.position.set(x,level(x,z)+.11,z);
      bubble.scale.setScalar(.16*((t*.58+j*.62)%1));
    });
    splash.forEach((drop,j)=>{
      const u=(impact-j*.003)/(.36+.07*(j%6));
      drop.visible=kind!=='swat' && u>0 && u<1;
      if(!drop.visible)return;
      const reach=.54+.15*(j%6);
      const origin=kind==='feed'?drops[focus].position:null;
      const x=(origin?.x??sin(angle))+cos(j*8)*u*reach,z=(origin?.z??cos(angle))+sin(j*8)*u*reach;
      const rain=kind==='water';
      drop.material=rain?water:kind==='ferment'?slime:drops[focus].userData.stain?.material??wet;
      drop.position.set(x,level(x,z)+(rain?2.45*(1-u*u):u*(1-u)*(1.55+j%4)),z);
      const size=(.023+.013*(j%5))*(1-u*.48);
      drop.scale.set(size,rain?.17:size*(1+Math.abs(1-2*u)),size);
      drop.rotation.z=cos(j*8)*(u-.5)*2;
    });
    renderer.render(scene,camera);
  }
  requestAnimationFrame(animate);
  return {canvas,update,aim() {
    velocity=0;
    return ((Math.round(-yaw*SUMMIT/tau)%SUMMIT)+SUMMIT)%SUMMIT;
  }};
}
