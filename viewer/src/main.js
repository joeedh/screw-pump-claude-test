/*
 * Interactive view of the pump.
 *
 * Reads two files made by pump/export_web.py:
 *   model.glb   one mesh per part, plus one liquid pocket called "chamber"
 *   pump.json   where every copy of a part goes, how it spins and explodes, and its description
 *
 * Inside the pump group the axes match the CAD source: z along the shafts (drive end at +z),
 * y up, x across the three screws, all in mm. The group is turned so that z runs left to right.
 */
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { toCreasedNormals } from 'three/addons/utils/BufferGeometryUtils.js'

const $ = id => document.getElementById(id)
const stage = $('stage')
const status = $('status')
const base = import.meta.env.BASE_URL

// Housing parts that the cut plane slices through.
const SLICED = new Set([
  'body',
  'end_plate',
  'gear_cover',
  'far_cap',
  'port_fitting',
  'seal_follower',
  'oring_10x2',
  'oring_70x2',
  'oring_16x2'
])
// Fixings are never sliced. They are hidden once the plane drops below them.
const FIXINGS = new Set(['rod_M5', 'nut_M5', 'dowel_4x16'])

const ORANGE = 0xd4571f
const YELLOW = 0xe0a02c
const CHARCOAL = 0x3a444a
const RUBBER = 0x15181a
const PLASTIC = 0xd6d4cb
const STEEL = 0xb4babe
const COLOURS = {
  rotor_power: ORANGE,
  gear_power: ORANGE,
  rotor_idler: YELLOW,
  gear_idler: YELLOW,
  body: 0x4b7897,
  end_plate: 0x3b6583,
  gear_cover: CHARCOAL,
  far_cap: CHARCOAL,
  port_fitting: 0x8fb4bd,
  oring_10x2: RUBBER,
  oring_70x2: RUBBER,
  oring_16x2: RUBBER
}
const HIGHLIGHT = 0x5a2a00
const LIQUID = [0x0a5fc4, 0x16b4e8] // alternating, so that movement is easy to see

const CUT_TOP = 33 // height of the body's flat top: half the travel of the cut plane
const NO_CUT = 1000 // plane parked above everything
const START = { cut: 0.5, explode: 0, rpm: 20 }

const isRubber = id => id.startsWith('oring')
const colourOf = part => COLOURS[part.id] ?? (part.printed ? PLASTIC : STEEL)

init().catch(error => {
  console.error(error)
  status.textContent =
    'The 3D model could not load. This page needs WebGL 2. The build instructions and print files still work.'
})

async function init() {
  const data = await loadJson('pump.json')
  // Build the list first, so the downloads work even if WebGL does not.
  const materials = {} // by part id, filled in below
  const select = buildLists(data.parts, materials)

  const { renderer, scene, camera, controls } = createStage(data.footY)
  const geometry = await loadGeometry()

  const cutPlane = new THREE.Plane(new THREE.Vector3(0, -1, 0), NO_CUT) // keeps what is below it
  Object.assign(materials, partMaterials(data.parts, cutPlane))

  const root = new THREE.Group()
  root.rotation.y = Math.PI / 2
  scene.add(root)
  const { items, caps, spinners } = buildPump(root, data, geometry, materials, cutPlane)
  const liquid = buildLiquid(root, data, geometry.chamber)
  const labels = buildLabels(data.body)

  const state = {
    playing: !matchMedia('(prefers-reduced-motion: reduce)').matches,
    angle: 0, // of the power screw, radians
    cut: START.cut, // 0 closed, 1 cut down to the bottom
    explode: START.explode, // 0 assembled, 1 fully apart
    dirty: true // draw only when something changed
  }
  const redraw = () => {
    state.dirty = true
  }

  /** Turn the screws, and slide the liquid along with them. */
  function turn() {
    const angle = -state.angle // clockwise, seen from the drive end
    for (const [x, spinner] of spinners) spinner.rotation.z = x === 0 ? angle : -angle
    liquid.update(angle)
    redraw()
  }

  /** Apply the cut and explode sliders. */
  function layout() {
    const { cut, explode } = state
    const height = cut === 0 ? NO_CUT : THREE.MathUtils.lerp(CUT_TOP, -CUT_TOP, cut)
    cutPlane.constant = height
    // Keep the model centred. It grows more towards the drive end when it comes apart.
    root.position.x = -98 - 34 * explode

    for (const { instance, holder } of items) {
      const [shiftY, shiftZ] = instance.explode
      holder.position.set(0, shiftY * explode, shiftZ * explode)
      if (FIXINGS.has(instance.part)) holder.visible = instance.M[1][3] <= height + 0.5
    }
    for (const { cap, group, instance, bottom, top } of caps) {
      const [shiftY, shiftZ] = instance.explode
      group.position.z = shiftZ * explode
      cap.position.y = height - 0.01
      cap.visible = height > bottom + shiftY * explode && height < top + shiftY * explode
    }
    liquid.clip(root.position.x)
    redraw()
  }

  // Distance factor that keeps the exploded pump in view.
  const spread = explode => 1 + 1.3 * explode

  function resetCamera() {
    const aspect = stage.clientWidth / stage.clientHeight
    const fit = Math.max(1, 1.45 / aspect) // move back on narrow screens
    controls.target.set(0, 0, 0)
    camera.position.set(-190, 430, 520).multiplyScalar(0.74 * fit * spread(state.explode))
    controls.update()
    redraw()
  }

  function resize() {
    const { clientWidth: width, clientHeight: height } = stage
    if (!width || !height) return
    renderer.setSize(width, height)
    camera.aspect = width / height
    camera.updateProjectionMatrix()
    redraw()
  }

  function updateText() {
    const rpm = +$('rpm').value
    const litres = ((rpm * data.mlPerRev) / 1000).toFixed(1)
    const percent = value => `${Math.round(value * 100)}%`
    $('rpmOut').textContent = `${rpm} rpm, ${litres} L/min ideal`
    $('cutOut').textContent = state.cut === 0 ? 'Closed' : percent(state.cut)
    $('explodeOut').textContent = state.explode === 0 ? 'Assembled' : percent(state.explode)
    $('play').textContent = state.playing ? 'Pause' : 'Play'
  }

  // --- controls ---
  $('play').onclick = () => {
    state.playing = !state.playing
    if (state.playing && +$('rpm').value === 0) $('rpm').value = START.rpm
    updateText()
  }
  $('rpm').oninput = updateText
  $('cut').oninput = event => {
    state.cut = +event.target.value
    layout()
    updateText()
  }
  $('explode').oninput = event => {
    const next = +event.target.value
    // Scale the current distance, so the user's own viewing angle and zoom are kept.
    const factor = spread(next) / spread(state.explode)
    camera.position.sub(controls.target).multiplyScalar(factor).add(controls.target)
    state.explode = next
    layout()
    updateText()
  }
  $('liquid').onchange = event => {
    liquid.group.visible = event.target.checked
    redraw()
  }
  $('reset').onclick = () => {
    state.cut = START.cut
    state.explode = START.explode
    $('cut').value = START.cut
    $('explode').value = START.explode
    layout()
    resetCamera()
    updateText()
    select(null)
  }
  controls.addEventListener('change', redraw)
  document.addEventListener('highlight-change', redraw)
  new ResizeObserver(resize).observe(stage)
  enablePicking(renderer.domElement, camera, items, cutPlane, id => select(id, true))

  // --- start ---
  resize()
  layout()
  turn()
  resetCamera()
  updateText()
  select(null)
  status.textContent = ''

  let last = performance.now()
  renderer.setAnimationLoop(now => {
    const seconds = Math.min((now - last) / 1000, 0.1) // no jump after the tab was hidden
    last = now
    const rpm = +$('rpm').value
    if (state.playing && rpm > 0) {
      const step = (rpm / 60) * 2 * Math.PI * seconds
      state.angle = (state.angle + step) % (2000 * Math.PI) // whole turns, so nothing jumps
      turn()
    }
    controls.update()
    if (!state.dirty) return
    state.dirty = false
    renderer.render(scene, camera)
    placeLabels(labels, root, camera, state)
  })
}

// ---------------------------------------------------------------------------------------------
// Loading and scene
// ---------------------------------------------------------------------------------------------

async function loadJson(name) {
  const response = await fetch(base + name)
  if (!response.ok) throw new Error(`${name}: ${response.status}`)
  return response.json()
}

/** Return the meshes in model.glb as { part name: geometry }. */
async function loadGeometry() {
  const gltf = await new GLTFLoader().loadAsync(base + 'model.glb')
  const geometry = {}
  gltf.scene.traverse(object => {
    if (!object.isMesh) return
    const bare = object.geometry.clone()
    bare.deleteAttribute('normal')
    // Smooth round surfaces, but keep edges sharper than 28 degrees crisp.
    const creased = toCreasedNormals(bare, THREE.MathUtils.degToRad(28))
    creased.computeBoundingBox()
    geometry[object.name] = creased
  })
  return geometry
}

function createStage(floorHeight) {
  // The stencil buffer is needed to fill the cut faces, see addCutFace().
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, stencil: true })
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
  renderer.localClippingEnabled = true
  renderer.shadowMap.enabled = true
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  stage.prepend(renderer.domElement)

  const scene = new THREE.Scene()
  // Soft room reflections, mostly for the steel.
  const environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04)
  scene.environment = environment.texture
  scene.environmentIntensity = 0.42

  const sun = new THREE.DirectionalLight(0xffffff, 1.9)
  sun.position.set(-160, 420, 260)
  sun.castShadow = true
  sun.shadow.mapSize.set(2048, 2048)
  sun.shadow.bias = -0.0005
  sun.shadow.normalBias = 0.6
  sun.shadow.radius = 5
  // Wide enough for the exploded view.
  Object.assign(sun.shadow.camera, {
    left: -460,
    right: 460,
    top: 260,
    bottom: -260,
    near: 50,
    far: 1200
  })
  scene.add(sun)

  // Invisible floor that only shows the shadow. The background itself is CSS.
  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(4000, 4000),
    new THREE.ShadowMaterial({ opacity: 0.28 })
  )
  floor.rotation.x = -Math.PI / 2
  floor.position.y = floorHeight - 0.2
  floor.receiveShadow = true
  scene.add(floor)

  const camera = new THREE.PerspectiveCamera(32, 1, 5, 6000)
  const controls = new OrbitControls(camera, renderer.domElement)
  controls.enableDamping = true
  controls.minDistance = 120
  controls.maxDistance = 2600
  controls.maxPolarAngle = Math.PI * 0.56 // stay roughly above the floor
  return { renderer, scene, camera, controls }
}

// ---------------------------------------------------------------------------------------------
// Pump
// ---------------------------------------------------------------------------------------------

/** One material per part type, so that a part can be highlighted on its own. */
function partMaterials(parts, cutPlane) {
  const materials = {}
  for (const part of parts) {
    const steel = !part.printed && !isRubber(part.id)
    materials[part.id] = new THREE.MeshStandardMaterial({
      color: colourOf(part),
      metalness: steel ? 0.9 : 0,
      roughness: steel ? 0.32 : 0.55,
      clippingPlanes: SLICED.has(part.id) ? [cutPlane] : [],
      clipShadows: true
    })
  }
  return materials
}

function buildPump(root, data, geometry, materials, cutPlane) {
  // One group per shaft, keyed by its x position. Turning the group turns everything on the shaft.
  const spinners = new Map()
  for (const x of [0, data.centre, -data.centre]) {
    const group = new THREE.Group()
    group.position.x = x
    root.add(group)
    spinners.set(x, group)
  }

  const items = []
  const caps = []
  for (const instance of data.instances) {
    const matrix = new THREE.Matrix4().set(...instance.M.flat())
    // The holder moves when exploding; the mesh inside keeps its assembled position.
    const holder = new THREE.Group()
    if (instance.spin) {
      const [x, y, z] = instance.M.map(row => row[3])
      matrix.setPosition(0, y, z)
      spinners.get(Math.round(x)).add(holder)
    } else {
      root.add(holder)
    }

    const mesh = new THREE.Mesh(geometry[instance.part], materials[instance.part])
    mesh.applyMatrix4(matrix)
    mesh.castShadow = true
    mesh.receiveShadow = true
    mesh.userData.part = instance.part
    holder.add(mesh)
    items.push({ instance, holder, mesh })

    if (SLICED.has(instance.part)) {
      const order = caps.length * 3 + 1
      caps.push(
        addCutFace(root, holder, instance, geometry[instance.part], matrix, cutPlane, order)
      )
    }
  }
  // Draw the parts themselves after every cut face, which each need a clean stencil buffer.
  for (const { mesh } of items) mesh.renderOrder = caps.length * 3 + 5
  return { items, caps, spinners }
}

/**
 * Fill the flat face left where the cut plane slices a part, which would otherwise look hollow.
 *
 * Draw the part twice into the stencil buffer only, adding one for each back face and taking one
 * away for each front face. Where the plane lies inside the solid, the count does not return to
 * zero. Then paint a flat sheet at the plane, only where the count is not zero.
 */
function addCutFace(root, holder, instance, geometry, matrix, cutPlane, order) {
  const passes = [
    [THREE.BackSide, THREE.IncrementWrapStencilOp],
    [THREE.FrontSide, THREE.DecrementWrapStencilOp]
  ]
  passes.forEach(([side, operation], i) => {
    const counter = new THREE.Mesh(geometry, stencilCounter(side, operation, cutPlane))
    counter.applyMatrix4(matrix)
    counter.renderOrder = order + i
    counter.raycast = () => {}
    holder.add(counter)
  })

  const rubber = isRubber(instance.part)
  const colour = new THREE.Color(colourOf({ id: instance.part, printed: true }))
  const material = new THREE.MeshStandardMaterial({
    color: colour.lerp(new THREE.Color(0xffffff), rubber ? 0.1 : 0.22), // paler than the outside
    roughness: 0.8,
    stencilWrite: true,
    stencilRef: 0,
    stencilFunc: THREE.NotEqualStencilFunc,
    stencilFail: THREE.ReplaceStencilOp,
    stencilZFail: THREE.ReplaceStencilOp,
    stencilZPass: THREE.ReplaceStencilOp
  })

  const { min, max } = geometry.boundingBox.clone().applyMatrix4(matrix)
  const cap = new THREE.Mesh(
    new THREE.PlaneGeometry(max.x - min.x + 2, max.z - min.z + 2),
    material
  )
  cap.rotation.x = -Math.PI / 2
  cap.position.set((min.x + max.x) / 2, 0, (min.z + max.z) / 2)
  cap.renderOrder = order + 2
  cap.receiveShadow = true
  cap.raycast = () => {}
  cap.onAfterRender = renderer => renderer.clearStencil() // ready for the next part

  const group = new THREE.Group()
  group.add(cap)
  root.add(group)
  return { cap, group, instance, bottom: min.y, top: max.y }
}

const stencilCounters = new Map()

/** Material that draws nothing visible and only counts surfaces. Shared by all cut faces. */
function stencilCounter(side, operation, cutPlane) {
  if (!stencilCounters.has(side)) {
    const material = new THREE.MeshBasicMaterial({
      side,
      depthWrite: false,
      depthTest: false,
      colorWrite: false,
      clippingPlanes: [cutPlane],
      stencilWrite: true,
      stencilFunc: THREE.AlwaysStencilFunc,
      stencilFail: operation,
      stencilZFail: operation,
      stencilZPass: operation
    })
    stencilCounters.set(side, material)
  }
  return stencilCounters.get(side)
}

// ---------------------------------------------------------------------------------------------
// Liquid
// ---------------------------------------------------------------------------------------------

/**
 * The closed pockets between the screws.
 *
 * All pockets have the same shape, spaced half a lead apart because the screws have two threads.
 * Turning a helix looks exactly like sliding it along its axis, so one turn of the screws moves
 * the pockets by one lead, with no change of shape.
 */
function buildLiquid(root, data, geometry) {
  const [screwStart, screwEnd] = data.rotor
  // Cut the pockets off where the screws end. Planes are in world space, where z points along +x.
  const ends = [
    new THREE.Plane(new THREE.Vector3(1, 0, 0)),
    new THREE.Plane(new THREE.Vector3(-1, 0, 0))
  ]
  const materials = LIQUID.map(
    color =>
      new THREE.MeshStandardMaterial({
        color,
        transparent: true,
        opacity: 0.8,
        roughness: 0.2,
        depthWrite: false,
        clippingPlanes: ends
      })
  )

  const group = new THREE.Group()
  root.add(group)
  const pockets = Array.from({ length: 9 }, () => {
    const pocket = new THREE.Mesh(geometry, materials[0])
    pocket.raycast = () => {}
    pocket.renderOrder = 9999 // see-through, so last
    group.add(pocket)
    return pocket
  })

  const spacing = data.lead / 2
  function update(angle) {
    const shift = screwStart + (angle * data.lead) / (2 * Math.PI)
    // Number the pockets along an endless row and show those that touch the screws. A pocket keeps
    // its number, and so its colour, all the way through the pump.
    const first = Math.ceil((screwStart - shift - data.chamber.z1) / spacing)
    pockets.forEach((pocket, i) => {
      const number = first + i
      pocket.position.z = shift + number * spacing
      pocket.visible = pocket.position.z + data.chamber.z0 < screwEnd
      pocket.material = materials[Math.abs(number % 2)]
    })
  }
  function clip(rootX) {
    ends[0].constant = -(rootX + screwStart)
    ends[1].constant = rootX + screwEnd
  }
  return { group, update, clip }
}

// ---------------------------------------------------------------------------------------------
// Labels, picking and the part list
// ---------------------------------------------------------------------------------------------

function buildLabels(bodyLength) {
  const portInset = 15
  return [
    { text: 'Liquid in', z: bodyLength - portInset, port: true },
    { text: 'Liquid out', z: portInset, port: true },
    { text: 'Drive', z: 280, port: false }
  ].map(label => {
    const element = document.createElement('span')
    element.textContent = label.text
    $('labels').append(element)
    return { ...label, element }
  })
}

const point = new THREE.Vector3()

/** Move the HTML labels to where their points appear on screen. */
function placeLabels(labels, root, camera, { cut, explode }) {
  for (const { element, z, port } of labels) {
    // The drive shaft stays put while other parts move past it, so its label would only confuse.
    element.hidden = !port && explode > 0.04
    // Above the hose fittings, or above the open body once the cut has removed them.
    const height = cut > 0 ? 40 : 73 + 75 * explode
    root.localToWorld(point.set(0, port ? height : 0, z)).project(camera)
    const x = ((point.x + 1) / 2) * stage.clientWidth
    const y = ((1 - point.y) / 2) * stage.clientHeight
    element.style.transform = `translate(${x}px, ${y}px) translate(-50%, -100%)`
  }
}

/** Call onPick with the part under a click or tap, or null. Drags are ignored. */
function enablePicking(canvas, camera, items, cutPlane, onPick) {
  const raycaster = new THREE.Raycaster()
  const pointer = new THREE.Vector2()
  let start = null

  function partAt(event) {
    const box = canvas.getBoundingClientRect()
    pointer.set(
      ((event.clientX - box.left) / box.width) * 2 - 1,
      1 - ((event.clientY - box.top) / box.height) * 2
    )
    raycaster.setFromCamera(pointer, camera)
    const meshes = items.filter(item => item.holder.visible).map(item => item.mesh)
    // The raycaster does not know about the cut, so skip hits on material that was cut away.
    const hit = raycaster
      .intersectObjects(meshes, false)
      .find(
        ({ object, point }) => !SLICED.has(object.userData.part) || point.y <= cutPlane.constant
      )
    return hit ? hit.object.userData.part : null
  }

  canvas.addEventListener('pointerdown', event => {
    start = [event.clientX, event.clientY]
  })
  canvas.addEventListener('pointerup', event => {
    if (start && Math.hypot(event.clientX - start[0], event.clientY - start[1]) < 5) {
      onPick(partAt(event))
    }
    start = null
  })
}

/**
 * Fill the two part lists. Returns select(id, scroll), which opens a part's entry and highlights
 * the part in the model. Selecting the open part again, or null, closes it.
 */
function buildLists(parts, materials) {
  const rows = {}
  let current = null

  function highlight(id) {
    for (const [key, material] of Object.entries(materials)) {
      material.emissive.setHex(key === id ? HIGHLIGHT : 0)
    }
    document.dispatchEvent(new Event('highlight-change'))
  }

  function select(id, scroll = false) {
    current = id === current ? null : id
    for (const [key, { row, button }] of Object.entries(rows)) {
      row.classList.toggle('on', key === current)
      button.setAttribute('aria-expanded', key === current)
    }
    highlight(current)
    // On phones the list is below the model, so scrolling there would hide what was tapped.
    if (scroll && current && innerWidth > 800) {
      rows[current].row.scrollIntoView({ block: 'nearest' })
    }
  }

  for (const part of parts) {
    const swatch = document.createElement('i')
    swatch.style.background = '#' + colourOf(part).toString(16).padStart(6, '0')
    const name = document.createElement('span')
    name.textContent = part.label
    const quantity = document.createElement('b')
    quantity.textContent = '×' + part.qty

    const button = document.createElement('button')
    button.type = 'button'
    button.append(swatch, name, quantity)
    button.onclick = () => select(part.id)
    button.onpointerenter = () => highlight(part.id)
    button.onpointerleave = () => highlight(current)

    const details = document.createElement('div')
    details.append(part.note)
    if (part.printed) {
      const link = document.createElement('a')
      link.href = `${base}stl/${part.id}.stl`
      link.download = ''
      link.textContent = 'Download STL'
      details.append(document.createElement('br'), link)
    }

    const row = document.createElement('li')
    row.append(button, details)
    rows[part.id] = { row, button }
    $(part.printed ? 'printed' : 'bought').append(row)
  }
  return select
}
