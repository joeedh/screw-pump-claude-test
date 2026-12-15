import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { toCreasedNormals } from 'three/addons/utils/BufferGeometryUtils.js'

const $ = id => document.getElementById(id)
const stage = $('stage'), status = $('status')
const base = import.meta.env.BASE_URL

// Parts sliced by the cut plane. Whole fixings above the plane are hidden instead.
const SLICED = new Set(['body', 'end_plate', 'gear_cover', 'far_cap', 'port_fitting', 'seal_follower', 'oring_10x2', 'oring_70x2', 'oring_16x2'])
const FIXINGS = new Set(['rod_M5', 'nut_M5', 'dowel_4x16'])
const COLOURS = {
  rotor_power: 0xd4571f, gear_power: 0xd4571f, rotor_idler: 0xe0a02c, gear_idler: 0xe0a02c, body: 0x4b7897, end_plate: 0x3b6583,
  gear_cover: 0x3a444a, far_cap: 0x3a444a, port_fitting: 0x8fb4bd, oring_10x2: 0x15181a, oring_70x2: 0x15181a, oring_16x2: 0x15181a
}
const PLASTIC = 0xd6d4cb, STEEL = 0xb4babe
const colourOf = p => COLOURS[p.id] ?? (p.printed ? PLASTIC : STEEL)

init().catch(e => { console.error(e); status.textContent = 'The 3D model could not load. This page needs WebGL 2. The build instructions and print files still work.' })

async function init () {
  const data = await fetch(base + 'pump.json').then(r => { if (!r.ok) throw new Error('pump.json ' + r.status); return r.json() })
  const mats = {}
  const select = buildLists(data.parts, mats)

  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, stencil: true })
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
  renderer.localClippingEnabled = true
  renderer.shadowMap.enabled = true
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  stage.prepend(renderer.domElement)

  const scene = new THREE.Scene()
  scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture
  scene.environmentIntensity = 0.42
  const sun = new THREE.DirectionalLight(0xffffff, 1.9)
  sun.position.set(-160, 420, 260); sun.castShadow = true
  sun.shadow.mapSize.set(2048, 2048); sun.shadow.bias = -0.0005; sun.shadow.normalBias = 0.6; sun.shadow.radius = 5
  Object.assign(sun.shadow.camera, { left: -460, right: 460, top: 260, bottom: -260, near: 50, far: 1200 })
  scene.add(sun)
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(4000, 4000), new THREE.ShadowMaterial({ opacity: 0.28 }))
  floor.rotation.x = -Math.PI / 2; floor.position.y = data.footY - 0.2; floor.receiveShadow = true
  scene.add(floor)

  const camera = new THREE.PerspectiveCamera(32, 1, 5, 6000)
  const controls = new OrbitControls(camera, renderer.domElement)
  controls.enableDamping = true; controls.minDistance = 120; controls.maxDistance = 2600; controls.maxPolarAngle = Math.PI * 0.56

  const gltf = await new GLTFLoader().loadAsync(base + 'model.glb')
  const geo = {}
  gltf.scene.updateMatrixWorld(true)
  gltf.scene.traverse(o => {
    if (!o.isMesh) return
    const g = o.geometry.clone(); g.deleteAttribute('normal')
    geo[o.name] = toCreasedNormals(g, THREE.MathUtils.degToRad(28)); geo[o.name].computeBoundingBox()
  })

  // --- pump assembly: pump z -> screen x, y up ---
  const root = new THREE.Group(); root.rotation.y = Math.PI / 2; scene.add(root)
  const cutPlane = new THREE.Plane(new THREE.Vector3(0, -1, 0), 1000)
  for (const p of data.parts) {
    const steel = !p.printed && !p.id.startsWith('oring')
    mats[p.id] = new THREE.MeshStandardMaterial({
      color: colourOf(p), metalness: steel ? 0.9 : 0, roughness: steel ? 0.32 : 0.55,
      clippingPlanes: SLICED.has(p.id) ? [cutPlane] : [], clipShadows: true
    })
  }
  const spinners = {}
  for (const x of [0, data.centre, -data.centre]) { const g = new THREE.Group(); g.position.x = x; root.add(g); spinners[x] = g }

  const stencil = (side, op) => new THREE.MeshBasicMaterial({
    side, depthWrite: false, depthTest: false, colorWrite: false, clippingPlanes: [cutPlane],
    stencilWrite: true, stencilFunc: THREE.AlwaysStencilFunc, stencilFail: op, stencilZFail: op, stencilZPass: op
  })
  const backPass = stencil(THREE.BackSide, THREE.IncrementWrapStencilOp), frontPass = stencil(THREE.FrontSide, THREE.DecrementWrapStencilOp)

  const items = [], caps = []
  for (const it of data.instances) {
    const M = new THREE.Matrix4().set(...it.M.flat())
    const mesh = new THREE.Mesh(geo[it.part], mats[it.part])
    const holder = new THREE.Group(); holder.add(mesh)
    if (it.spin) { const x = Math.round(it.M[0][3]); M.setPosition(0, it.M[1][3], it.M[2][3]); spinners[x].add(holder) } else root.add(holder)
    mesh.applyMatrix4(M); mesh.castShadow = mesh.receiveShadow = true; mesh.userData.part = it.part
    const item = { it, holder, mesh }; items.push(item)
    if (SLICED.has(it.part)) {
      // Fill the cut face: count surfaces in the stencil buffer, then paint where the count is not zero.
      const n = caps.length * 3 + 1
      for (const [m, o] of [[backPass, n], [frontPass, n + 1]]) { const s = new THREE.Mesh(geo[it.part], m); s.applyMatrix4(M); s.renderOrder = o; s.raycast = () => {}; holder.add(s) }
      const b = geo[it.part].boundingBox.clone().applyMatrix4(M), w = b.max.x - b.min.x + 2, d = b.max.z - b.min.z + 2
      const cm = new THREE.MeshStandardMaterial({
        color: new THREE.Color(colourOf({ id: it.part, printed: true })).lerp(new THREE.Color(0xffffff), it.part.startsWith('oring') ? 0.1 : 0.22), roughness: 0.8,
        stencilWrite: true, stencilRef: 0, stencilFunc: THREE.NotEqualStencilFunc, stencilFail: THREE.ReplaceStencilOp, stencilZFail: THREE.ReplaceStencilOp, stencilZPass: THREE.ReplaceStencilOp
      })
      const cap = new THREE.Mesh(new THREE.PlaneGeometry(w, d), cm)
      cap.rotation.x = -Math.PI / 2; cap.position.set((b.min.x + b.max.x) / 2, 0, (b.min.z + b.max.z) / 2)
      cap.renderOrder = n + 2; cap.receiveShadow = true; cap.raycast = () => {}; cap.onAfterRender = r => r.clearStencil()
      const ch = new THREE.Group(); ch.add(cap); root.add(ch); caps.push({ cap, ch, it, yMin: b.min.y, yMax: b.max.y })
    }
  }
  // Solid parts draw after every stencil pass.
  for (const i of items) i.mesh.renderOrder = caps.length * 3 + 5

  // --- liquid pockets: rotating the screws is the same as sliding the pockets along the axis ---
  const ends = [new THREE.Plane(new THREE.Vector3(1, 0, 0)), new THREE.Plane(new THREE.Vector3(-1, 0, 0))]
  const liquid = new THREE.Group(); root.add(liquid)
  const liquidMats = [0x0a5fc4, 0x16b4e8].map(c => new THREE.MeshStandardMaterial({ color: c, transparent: true, opacity: 0.8, roughness: 0.2, depthWrite: false, clippingPlanes: ends }))
  const pitch = data.lead / 2, pockets = []
  for (let i = 0; i < 9; i++) { const m = new THREE.Mesh(geo.chamber, liquidMats[0]); m.raycast = () => {}; m.renderOrder = 9999; liquid.add(m); pockets.push(m) }

  // --- state ---
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches
  const S = { play: !still, angle: 0, explode: 0, cut: 0.5, dirty: true }
  const labels = [['Liquid in', 0, 73, data.body - 15, 1], ['Liquid out', 0, 73, 15, 1], ['Drive', 0, 0, 280, 0]].map(([t, x, y, z, port]) => {
    const el = document.createElement('span'); el.textContent = t; $('labels').append(el); return { el, p: new THREE.Vector3(x, y, z), port }
  })

  function pose () {
    const q = -S.angle                                   // clockwise seen from the drive end
    for (const x in spinners) spinners[x].rotation.z = +x === 0 ? q : -q
    const shift = data.rotor[0] + q * data.lead / (2 * Math.PI)
    const first = Math.ceil((data.rotor[0] - shift - data.chamber.z1) / pitch)
    pockets.forEach((m, i) => {
      const k = first + i, z = shift + k * pitch
      m.visible = z + data.chamber.z0 < data.rotor[1]
      m.position.z = z; m.material = liquidMats[((k % 2) + 2) % 2]
    })
  }
  function layout () {
    const e = S.explode, y = S.cut === 0 ? 1000 : THREE.MathUtils.lerp(33, -33, S.cut)
    cutPlane.constant = y
    root.position.x = -98 - 34 * e
    for (const { it, holder } of items) {
      holder.position.set(0, it.explode[0] * e, it.explode[1] * e)
      if (FIXINGS.has(it.part)) holder.visible = it.M[1][3] <= y + 0.5
    }
    for (const { cap, ch, it, yMin, yMax } of caps) {
      const dy = it.explode[0] * e
      ch.position.z = it.explode[1] * e; cap.position.y = y - 0.01
      cap.visible = y > yMin + dy && y < yMax + dy
    }
    ends[0].constant = -(root.position.x + data.rotor[0]); ends[1].constant = root.position.x + data.rotor[1]
    S.dirty = true
  }
  function frame () {
    const { clientWidth: w, clientHeight: h } = stage
    const fit = Math.max(1, 1.45 / (w / h))
    controls.target.set(0, 0, 0)
    camera.position.set(-190, 430, 520).multiplyScalar(0.74 * fit * (1 + 1.3 * S.explode)); controls.update(); S.dirty = true
  }
  function resize () {
    const { clientWidth: w, clientHeight: h } = stage
    if (!w || !h) return
    renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); S.dirty = true
  }
  const text = () => {
    const rpm = +$('rpm').value
    $('rpmOut').textContent = `${rpm} rpm, ${(rpm * data.mlPerRev / 1000).toFixed(1)} L/min ideal`
    $('cutOut').textContent = S.cut === 0 ? 'Closed' : `${Math.round(S.cut * 100)}%`
    $('explodeOut').textContent = S.explode === 0 ? 'Assembled' : `${Math.round(S.explode * 100)}%`
    $('play').textContent = S.play ? 'Pause' : 'Play'
  }

  $('play').onclick = () => { S.play = !S.play; if (S.play && +$('rpm').value === 0) $('rpm').value = 20; text() }
  $('rpm').oninput = text
  $('cut').oninput = e => { S.cut = +e.target.value; layout(); text() }
  $('explode').oninput = e => {
    const next = +e.target.value, k = (1 + 1.3 * next) / (1 + 1.3 * S.explode)
    camera.position.sub(controls.target).multiplyScalar(k).add(controls.target)
    S.explode = next; layout(); text()
  }
  $('liquid').onchange = e => { liquid.visible = e.target.checked; S.dirty = true }
  $('reset').onclick = () => {
    S.cut = 0.5; S.explode = 0; $('cut').value = 0.5; $('explode').value = 0; layout(); frame(); text(); select(null)
  }
  controls.addEventListener('change', () => { S.dirty = true })
  new ResizeObserver(resize).observe(stage)

  // --- picking ---
  const ray = new THREE.Raycaster(), ptr = new THREE.Vector2(); let down = null
  const pick = ev => {
    const r = renderer.domElement.getBoundingClientRect()
    ptr.set((ev.clientX - r.left) / r.width * 2 - 1, 1 - (ev.clientY - r.top) / r.height * 2); ray.setFromCamera(ptr, camera)
    const hit = ray.intersectObjects(items.filter(i => i.holder.visible).map(i => i.mesh), false)
      .find(h => !SLICED.has(h.object.userData.part) || h.point.y <= cutPlane.constant)
    return hit ? hit.object.userData.part : null
  }
  renderer.domElement.addEventListener('pointerdown', e => { down = [e.clientX, e.clientY] })
  renderer.domElement.addEventListener('pointerup', e => { if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 5) select(pick(e), true); down = null })
  document.addEventListener('part-change', () => { S.dirty = true })

  resize(); layout(); pose(); frame(); text(); select(null); status.textContent = ''
  const v = new THREE.Vector3(); let last = performance.now()
  renderer.setAnimationLoop(now => {
    const dt = Math.min((now - last) / 1000, 0.1); last = now
    const rpm = +$('rpm').value
    if (S.play && rpm > 0) { S.angle = (S.angle + rpm / 60 * 2 * Math.PI * dt) % (Math.PI * 2000); pose(); S.dirty = true }
    controls.update()
    if (!S.dirty) return
    S.dirty = false
    renderer.render(scene, camera)
    for (const { el, p, port } of labels) {
      el.hidden = !port && S.explode > 0.04
      v.copy(p); if (port) v.y = (S.cut > 0 ? 40 : 73) + 75 * S.explode * (S.cut > 0 ? 0 : 1)
      root.localToWorld(v).project(camera)
      el.style.transform = `translate(${(v.x + 1) / 2 * stage.clientWidth}px, ${(1 - v.y) / 2 * stage.clientHeight}px) translate(-50%, -100%)`
    }
  })
}

function buildLists (parts, mats) {
  const rows = {}; let current = null
  const hot = id => {
    for (const k in mats) mats[k].emissive.setHex(k === id ? 0x5a2a00 : 0)
    document.dispatchEvent(new Event('part-change'))
  }
  const select = (id, scroll) => {
    current = id === current ? null : id
    for (const k in rows) { rows[k].classList.toggle('on', k === current); rows[k].firstChild.setAttribute('aria-expanded', k === current) }
    hot(current)
    if (scroll && current && innerWidth > 800) rows[current].scrollIntoView({ block: 'nearest' })
  }
  for (const p of parts) {
    const li = document.createElement('li'), b = document.createElement('button'), d = document.createElement('div')
    b.type = 'button'
    const sw = document.createElement('i'); sw.style.background = '#' + colourOf(p).toString(16).padStart(6, '0')
    const name = document.createElement('span'); name.textContent = p.label
    const qty = document.createElement('b'); qty.textContent = '×' + p.qty
    b.append(sw, name, qty); d.append(p.note)
    if (p.printed) {
      const a = document.createElement('a'); a.href = `${base}stl/${p.id}.stl`; a.download = ''; a.textContent = 'Download STL'
      d.append(document.createElement('br'), a)
    }
    b.onclick = () => select(p.id)
    b.onpointerenter = () => hot(p.id); b.onpointerleave = () => hot(current)
    li.append(b, d); rows[p.id] = li; $(p.printed ? 'printed' : 'bought').append(li)
  }
  return select
}
