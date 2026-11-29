const byId = id => document.getElementById(id);
const status = byId("status"), notice = byId("notice"), stage = byId("stage");
const tg = window.Telegram?.WebApp;
const report = message => { notice.textContent = message; };
const fail = message => { status.hidden = false; status.textContent = message; };
let raw, root, renderer, controls, scene, camera, grid, keyLight, THREE, GLTFExporter;
let materials = new Set(), frame = 0, visible = true;
let originalCamera, originalTarget;
const save = (bytes, type, filename) => {
  const blob = new Blob([bytes], {type});
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = filename;
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
};
function resize() {
  if (!renderer) return;
  const w = Math.max(1, stage.clientWidth), h = Math.max(1, stage.clientHeight);
  renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
}
function render() {
  frame = 0;
  if (!visible || !renderer) return;
  controls.update(); renderer.render(scene, camera);
  frame = requestAnimationFrame(render);
}
function resume() {
  visible = !document.hidden;
  if (visible && !frame && renderer) frame = requestAnimationFrame(render);
}
function suspend() { visible = false; if (frame) cancelAnimationFrame(frame); frame = 0; }
function toggle(id, value) { byId(id).setAttribute("aria-pressed", String(value)); }

async function init() {
  tg?.ready(); tg?.expand();
  if (!tg?.initData) return fail("Открой эту модель по кнопке в Telegram.");
  status.textContent = "Получаю модель…";
  const response = await fetch("?view=model3d", {
    method: "POST", headers: {"X-Telegram-Init-Data": tg.initData}, cache: "no-store"
  });
  if (!response.ok) {
    return fail(response.status === 404 ? "Модель удалена или срок хранения истёк."
      : response.status === 403 ? "Модель доступна автору и участникам исходного чата."
      : "Не удалось открыть модель. Открой ссылку заново через Telegram.");
  }
  raw = await response.arrayBuffer();
  if (!raw.byteLength || raw.byteLength > 45 * 1024 * 1024) return fail("Некорректный размер файла.");
  byId("fbx").disabled = false;
  byId("fbx").onclick = () => save(raw, "application/octet-stream", "upupa-model.fbx");
  status.textContent = "Подготавливаю 3D-сцену…";
  const [three, orbit, fbx, gltf] = await Promise.all([
    import("three"), import("three/addons/controls/OrbitControls.js"),
    import("three/addons/loaders/FBXLoader.js"), import("three/addons/exporters/GLTFExporter.js")
  ]);
  THREE = three; GLTFExporter = gltf.GLTFExporter;
  // Do not fetch texture URLs embedded in untrusted FBX from arbitrary hosts.
  // Embedded textures work; missing external textures remain unavailable.
  const manager = new THREE.LoadingManager();
  manager.setURLModifier(url => /^(blob:|data:image\/)/i.test(url) ? url : "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jH1sAAAAASUVORK5CYII=");
  root = new fbx.FBXLoader(manager).parse(raw, "");
  const bounds = new THREE.Box3().setFromObject(root);
  const size = bounds.getSize(new THREE.Vector3()), center = bounds.getCenter(new THREE.Vector3());
  const extent = Math.max(size.x, size.y, size.z);
  if (!Number.isFinite(extent) || extent <= 0) throw new Error("empty model");
  // Viewer normalization is on a wrapper, so the GLB retains original units.
  const wrapper = new THREE.Group();
  wrapper.add(root);
  wrapper.scale.setScalar(2 / extent);
  wrapper.position.copy(center).multiplyScalar(-2 / extent);
  root.traverse(obj => {
    if (obj.isMesh) for (const mat of Array.isArray(obj.material) ? obj.material : [obj.material]) if (mat) materials.add(mat);
  });
  renderer = new THREE.WebGLRenderer({antialias:true, preserveDrawingBuffer:false});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  stage.append(renderer.domElement);
  scene = new THREE.Scene(); scene.background = new THREE.Color("#1a2535");
  scene.add(wrapper);
  scene.add(new THREE.HemisphereLight(0xf1f6ff,0x444444,1.8));
  keyLight = new THREE.DirectionalLight(0xffffff,1.5); keyLight.position.set(3,5,4); scene.add(keyLight);
  const fill = new THREE.DirectionalLight(0xa6c6ff,0.9); fill.position.set(-4,2,-3); scene.add(fill);
  grid = new THREE.GridHelper(8,16,0x52667c,0x344354); grid.position.y = -size.y / extent; scene.add(grid);
  camera = new THREE.PerspectiveCamera(42,1,0.01,100);
  camera.position.set(3,2,4);
  controls = new orbit.OrbitControls(camera,renderer.domElement);
  controls.enableDamping = true; controls.minDistance = .3; controls.maxDistance = 25;
  originalCamera = camera.position.clone(); originalTarget = controls.target.clone();
  resize(); new ResizeObserver(resize).observe(stage);
  byId("reset").onclick = () => { camera.position.copy(originalCamera); controls.target.copy(originalTarget); controls.update(); };
  byId("rotate").onclick = () => { controls.autoRotate = !controls.autoRotate; toggle("rotate",controls.autoRotate); };
  byId("wire").onclick = () => {
    const next = byId("wire").getAttribute("aria-pressed") !== "true";
    for (const mat of materials) { if ("wireframe" in mat) mat.wireframe = next; }
    toggle("wire",next);
  };
  byId("grid").onclick = () => { grid.visible = !grid.visible; toggle("grid",grid.visible); };
  byId("background").onchange = e => { scene.background.set({dark:"#1a2535",light:"#e1e6ed",studio:"#53565e"}[e.target.value]); };
  byId("light").oninput = e => { keyLight.intensity = Number(e.target.value); };
  byId("png").onclick = () => {
    renderer.render(scene,camera);
    renderer.domElement.toBlob(blob => blob ? save(blob,"image/png","upupa-model.png") : report("Не удалось сохранить кадр."),"image/png");
  };
  byId("glb").onclick = async () => {
    const button = byId("glb"); button.disabled = true; report("Экспортирую GLB на твоём устройстве…");
    const previous = [...materials].map(mat => [mat,mat.wireframe]);
    try {
      for (const [mat] of previous) if ("wireframe" in mat) mat.wireframe = false;
      const data = await new GLTFExporter().parseAsync(root,{binary:true,animations:root.animations || [],maxTextureSize:2048});
      save(data,"model/gltf-binary","upupa-model.glb");
      report("GLB подготовлен. Если Telegram не сохранил файл, скачай исходный FBX из сообщения.");
    } catch { report("Экспорт GLB не поддерживается для этой модели. Исходный FBX доступен."); }
    finally { for (const [mat,value] of previous) if ("wireframe" in mat) mat.wireframe = value; button.disabled = false; }
  };
  for (const id of ["reset","rotate","wire","grid","background","light","glb","png"]) byId(id).disabled = false;
  status.hidden = true;
  tg?.onEvent?.("deactivated", suspend); tg?.onEvent?.("activated", resume);
  document.addEventListener("visibilitychange", () => document.hidden ? suspend() : resume());
  window.addEventListener("pagehide", suspend);
  resume();
}
init().catch(error => {
  console.warn("3D viewer failed",error?.name);
  fail("Не удалось отобразить FBX. Возможно, устройство не поддерживает WebGL или недоступна библиотека. Оригинал можно скачать из сообщения.");
});
