import * as T from "./vendor/three.module.min.js";

const motion = matchMedia("(prefers-reduced-motion: reduce)");
const spherePoint = (i, n, radius) => {
  const y = 1 - 2 * (i + .5) / n;
  const angle = i * Math.PI * (3 - Math.sqrt(5));
  const r = Math.sqrt(1 - y * y);
  return new T.Vector3(r * Math.cos(angle), y, r * Math.sin(angle)).multiplyScalar(radius);
};

function dispose(group) {
  group.traverse(item => {
    item.geometry?.dispose();
    item.material?.dispose();
  });
  group.clear();
}

function orbit(radius, color, tilt, opacity) {
  const points = Array.from({length:96}, (_, i) => {
    const angle = i * Math.PI / 48;
    return new T.Vector3(radius * Math.cos(angle), radius * Math.sin(angle), 0);
  });
  const line = new T.LineLoop(new T.BufferGeometry().setFromPoints(points),
    new T.LineBasicMaterial({color, transparent:true, opacity}));
  line.rotation.set(...tilt);
  return line;
}

function globe(group, colors) {
  const glass = new T.Mesh(new T.SphereGeometry(1.38, 48, 32), new T.ShaderMaterial({
    transparent:true, depthWrite:false, side:T.FrontSide,
    uniforms:{edge:{value:new T.Color(colors.primary)}},
    vertexShader:`
      varying vec3 normalView;
      varying vec3 positionView;
      void main(){
        vec4 p=modelViewMatrix*vec4(position,1.);
        normalView=normalize(normalMatrix*normal);
        positionView=-p.xyz;
        gl_Position=projectionMatrix*p;
      }`,
    fragmentShader:`
      uniform vec3 edge;
      varying vec3 normalView;
      varying vec3 positionView;
      void main(){
        vec3 n=normalize(normalView);
        float rim=pow(1.-abs(dot(n,normalize(positionView))),2.6);
        float light=pow(max(0.,dot(n,normalize(vec3(-.65,.55,.75)))),9.);
        gl_FragColor=vec4(edge*(.2+.8*rim)+vec3(.7,.9,1.)*light,.04+rim*.32+light*.14);
      }`,
  }));
  group.add(glass);
  for (const tilt of [[.5,.12,.35],[1.5,-.25,0],[.2,.95,0],[1.2,.6,.15]]) {
    group.add(orbit(1.4, colors.primary, tilt, .27));
  }
  group.add(orbit(1.65, colors.secondary, [1.13,.2,-.45], .54));
  group.add(orbit(1.7, colors.primary, [1.13,.2,-.45], .10));
}

function helixPosition(score, fraction, phase) {
  const r = .42 + score * .38;
  const angle = fraction * Math.PI * 5 + phase;
  return new T.Vector3(Math.cos(angle)*r, (fraction-.5)*3.0, Math.sin(angle)*r);
}

function strand(group, rows, phase, color) {
  const points = Array.from({length:138}, (_, i) => {
    const t = i/137;
    const index = t*(rows.length-1);
    const a = rows[Math.floor(index)]?.value;
    const b = rows[Math.ceil(index)]?.value;
    const step = index % 1;
    const radius = a == null || b == null ? .14 : (+a*(1-step)+ +b*step)/100;
    return helixPosition(radius,t,phase);
  });
  const tube = new T.TubeGeometry(new T.CatmullRomCurve3(points), 132, .033, 8, false);
  group.add(new T.Mesh(tube,new T.MeshPhysicalMaterial({color,emissive:color,emissiveIntensity:.25,
    transparent:true, opacity:.63,metalness:.32,roughness:.24,clearcoat:1})));
  group.add(new T.Line(new T.BufferGeometry().setFromPoints(points),
    new T.LineBasicMaterial({color,transparent:true,opacity:.83})));
}

export function createScene(host, {select, hover, contextLost}) {
  const renderer = new T.WebGLRenderer({alpha:true,antialias:true, powerPreference:"low-power", preserveDrawingBuffer:true});
  const budget = innerWidth < 650 || navigator.hardwareConcurrency < 6 ? 1.1 : 1.5;
  renderer.setPixelRatio(Math.min(devicePixelRatio, budget));
  renderer.setClearColor(0x071522, 0);
  renderer.domElement.setAttribute("aria-hidden","true");
  renderer.domElement.className = "obs-canvas";
  host.prepend(renderer.domElement);
  const scene = new T.Scene();
  const group = new T.Group();
  scene.add(group,new T.HemisphereLight(0xcaf9ff,0x132436,2.6));
  const key = new T.DirectionalLight(0xc9f5ff,3.1);
  key.position.set(-4,5,4);
  scene.add(key);
  const fill = new T.DirectionalLight(0xffad75,1.4);
  fill.position.set(3,-2,1);
  scene.add(fill);
  const camera = new T.PerspectiveCamera(42,1,.1,50);
  const ideal = new T.Spherical(5.1,1.48,.15);
  const view = ideal.clone();
  const target = new T.Vector3();
  const focus = new T.Vector3();
  const ray = new T.Raycaster();
  const pointer = new T.Vector2();
  let nodes = [];
  let paused = false;
  let awake = true, disposed = false, focused = null, pointed = null, drag = null, start = 0, frame = 0, last = 0;
  const observer = new IntersectionObserver(([entry]) => { awake = entry.isIntersecting; schedule(); });
  observer.observe(host);
  const resize = new ResizeObserver(() => {
    const {width,height} = host.getBoundingClientRect();
    if (!width || !height) return;
    renderer.setSize(width,height,false);
    camera.aspect = width/height;
    camera.updateProjectionMatrix();
    schedule();
  });
  resize.observe(host);

  function schedule() {
    if (!frame && !disposed && !paused && awake && !document.hidden) frame = requestAnimationFrame(draw);
  }

  function draw(now) {
    frame = 0;
    const dt = Math.min((now-last)/1000 || .016,.045);
    last = now;
    if (!motion.matches && !drag && focused === null && !pointed) ideal.theta += dt*.095;
    const speed = motion.matches ? 1 : 1-Math.exp(-dt*7);
    view.theta += (ideal.theta-view.theta)*speed;
    view.phi += (ideal.phi-view.phi)*speed;
    view.radius += (ideal.radius-view.radius)*speed;
    target.lerp(focus,speed);
    camera.position.setFromSpherical(view).add(target);
    camera.lookAt(target);
    const scale = motion.matches ? 1 : Math.min(1,.87 + (now-start)/3500);
    group.scale.setScalar(scale);
    renderer.render(scene,camera);
    const settling = Math.abs(ideal.theta-view.theta)+Math.abs(ideal.phi-view.phi)+
      Math.abs(ideal.radius-view.radius)+target.distanceTo(focus)>.002 || scale<1;
    if (!motion.matches && (settling || (focused===null && !drag && !pointed))) schedule();
  }

  function point(event) {
    const rect = renderer.domElement.getBoundingClientRect();
    pointer.set((event.clientX-rect.left)/rect.width*2-1,1-(event.clientY-rect.top)/rect.height*2);
    ray.setFromCamera(pointer,camera);
    return ray.intersectObjects(nodes).at(0)?.object || null;
  }

  const canvas = renderer.domElement;
  canvas.addEventListener("pointerdown", event => {
    canvas.setPointerCapture(event.pointerId);
    drag = {x:event.clientX,y:event.clientY,moved:false};
  });
  canvas.addEventListener("pointermove", event => {
    if (drag) {
      const dx = event.clientX-drag.x;
      const dy = event.clientY-drag.y;
      if (Math.abs(dx)+Math.abs(dy)>2 || drag.moved) {
        drag = {x:event.clientX,y:event.clientY,moved:true};
        focused = null;
        focus.set(0,0,0);
        ideal.radius=5.1;
        ideal.theta -= dx*.007;
        ideal.phi = Math.max(.25,Math.min(2.89,ideal.phi-dy*.007));
        hover(null);
        schedule();
      }
      return;
    }
    pointed = point(event);
    canvas.style.cursor = pointed ? "pointer" : "grab";
    nodes.forEach(node => node.scale.setScalar(node === pointed ? 1.45 : 1));
    hover(pointed?.userData.id ?? null,event.offsetX,event.offsetY);
    schedule();
  });
  canvas.addEventListener("pointerup", event => {
    if (drag && !drag.moved) {
      const hit = point(event);
      if (hit) select(hit.userData.id);
    }
    drag = null;
  });
  canvas.addEventListener("pointercancel", () => { drag = null; });
  canvas.addEventListener("pointerleave", () => {
    pointed = null;
    nodes.forEach(node => node.scale.setScalar(1));
    hover(null);
    schedule();
  });
  canvas.addEventListener("webglcontextlost", event => {
    event.preventDefault();
    contextLost();
  });
  const visibility = () => schedule();
  document.addEventListener("visibilitychange",visibility);
  motion.addEventListener("change",visibility);

  function reset() {
    focused = null;
    focus.set(0,0,0);
    ideal.radius=5.1;
    schedule();
  }

  return {
    update(rows, mode, colors, previous = []) {
      dispose(group);
      nodes = [];
      pointed = null;
      reset();
      if (mode === "globe") globe(group,colors);
      else {
        strand(group,rows,0,colors.primary);
        strand(group,rows,Math.PI,colors.secondary);
        if (previous.some(row=>row.value!=null)) strand(group,previous,Math.PI/2,colors.comparison);
      }
      rows.forEach((item,i) => {
        const v = item.value == null ? null : Number(item.value)/100;
        const t = i/Math.max(1,rows.length-1);
        const p = mode === "globe" ? spherePoint(i,rows.length,1.43) : helixPosition(v??.14,t,0);
        const color = v == null ? colors.muted : (i % 4 === 0 ? colors.secondary : colors.primary);
        const material = new T.MeshPhysicalMaterial({color, roughness:.24,metalness:.32,
          emissive:color,emissiveIntensity:v == null ? .02 : .18+v*.61,clearcoat:1});
        const node = new T.Mesh(new T.SphereGeometry(v == null ? .041 : .055+v*.047,18,12),material);
        node.position.copy(p);
        node.userData.id = item.id;
        nodes.push(node);
        group.add(node);
        if (mode === "dna") {
          const end=helixPosition(v??.14,t,Math.PI);
          const axis=end.clone().sub(p);
          const rung=new T.Mesh(new T.CylinderGeometry(.007+(v??0)*.012,.007+(v??0)*.012,axis.length(),8),
            new T.MeshStandardMaterial({color,transparent:true,opacity:v == null ? .22 : .67,emissive:color,emissiveIntensity:.25}));
          rung.position.copy(p).lerp(end,.5);
          rung.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),axis.normalize());
          group.add(rung);
        }
      });
      start=performance.now();
      schedule();
    },
    focus(id) {
      const node=nodes.find(item=>item.userData.id===id);
      if (!node) return;
      focused=id;
      focus.copy(node.position).multiplyScalar(.48);
      const angle = new T.Spherical().setFromVector3(node.position);
      ideal.theta = view.theta+Math.atan2(Math.sin(angle.theta-view.theta),Math.cos(angle.theta-view.theta));
      ideal.phi = Math.max(.31,Math.min(2.8,angle.phi));
      ideal.radius=4.25;
      schedule();
    },
    reset,
    pause(value) {
      paused=value;
      if (value) {cancelAnimationFrame(frame);frame=0;}
      else schedule();
    },
    export() {
      renderer.render(scene,camera);
      return canvas.toDataURL("image/png");
    },
    dispose() {
      disposed=true;
      cancelAnimationFrame(frame);
      observer.disconnect();
      resize.disconnect();
      document.removeEventListener("visibilitychange",visibility);
      motion.removeEventListener("change",visibility);
      dispose(group);
      renderer.dispose();
      canvas.remove();
    },
  };
}

