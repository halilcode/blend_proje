const byId = id => document.getElementById(id);
const root = byId("observatory");
const snapshots = JSON.parse(byId("observatory-data").textContent);
const params = new URLSearchParams(location.search);
const initial = snapshots.findIndex(item => item.id != null && String(item.id) === params.get("term"));
let recapScene = null;
let index = initial < 0 ? snapshots.length - 1 : initial;
let mode = params.get("mode") === "dna" ? "dna" : "globe";
let selection = null, scene = null, playing = null, chapter = 0;
const viewport = byId("obs-viewport");
const fallback = byId("obs-fallback");
const tooltip = byId("obs-tooltip");
const compare = byId("obs-compare");
const scrub = byId("obs-scrub");
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
const format = value => value == null ? "—" : Number(value).toFixed(1);
const deltaText = value => value == null ? "—" : (value > 0 ? "+" : "") + format(value);
const snapshot = () => snapshots[index];
const preceding = () => snapshots[index-1];
const palette = () => {
  const css = getComputedStyle(document.documentElement);
  return {primary:css.getPropertyValue("--scene-primary").trim(),secondary:css.getPropertyValue("--scene-secondary").trim(),
    muted:"#637d94",comparison:"#aac4d6"};
};
function element(tag,text,attributes={}) {
  const node = document.createElement(tag);
  node.textContent = text;
  Object.entries(attributes).forEach(([key,value]) => node.setAttribute(key,value));
  return node;
}
function delta(outcome) {
  const prior=preceding()?.outcomes.find(item=>item.id===outcome.id);
  return outcome.value == null || prior?.value == null ? null : Number(outcome.value)-Number(prior.value);
}

function drawFallback(host, type, rows) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
  svg.setAttribute("viewBox","0 0 400 180");
  svg.setAttribute("role","img");
  svg.setAttribute("aria-label", type === "dna" ? window.gettext("Two-dimensional DNA score preview") : window.gettext("Measured outcomes chart"));
  function shape(tag,attributes) {
    const node=document.createElementNS(svg.namespaceURI,tag);
    Object.entries(attributes).forEach(([k,v])=>node.setAttribute(k,v));
    svg.append(node);
  }
  if (type === "dna") {
    const line=(phase,i,item)=>{
      const amplitude=item.value==null ? 12 : 16+Number(item.value)*.47;
      return 90+Math.sin(i*1.18+phase)*amplitude;
    };
    const step=360/Math.max(1,rows.length-1);
    rows.forEach((item,i)=>shape("line",{x1:20+i*step,y1:line(0,i,item),x2:20+i*step,y2:line(Math.PI,i,item),
      stroke:"currentColor","stroke-opacity":item.value==null?.2:.5}));
    [0,Math.PI].forEach((phase,j)=>shape("polyline",{
      points:rows.map((item,i)=>[20+i*step,line(phase,i,item)].join(",")).join(" "),
      fill:"none",stroke:j?"var(--scene-secondary)":"var(--scene-primary)","stroke-width":3,
    }));
  } else {
    const step=365/Math.max(1,rows.length);
    rows.forEach((item,i)=>{
      const height=item.value==null?2:Number(item.value)*1.35;
      shape("rect",{x:18+i*step,y:150-height,width:step*.64,height,rx:3,fill:"currentColor",
        opacity:item.value==null?.25:.5+Number(item.value)*.004});
    });
  }
  host.replaceChildren(svg);
}
function showTooltip(id,x=0,y=0) {
  const item=snapshot().outcomes.find(row=>row.id===id);
  tooltip.hidden=!item;
  if (!item) return;
  tooltip.textContent="PO "+item.number+" · "+item.title+" · "+format(item.value);
  const max=Math.max(4,viewport.clientWidth-tooltip.offsetWidth-8);
  tooltip.style.left=Math.max(4,Math.min(x+13,max))+"px";
  tooltip.style.top=Math.max(4,y-34)+"px";
}
function select(id) {
  selection=id;
  scene?.focus(id);
  renderInspector();
}
function renderInspector() {
  const current=snapshot();
  const item=current.outcomes.find(outcome=>outcome.id===selection);
  byId("obs-period").textContent=current.label;
  byId("obs-inspector-title").textContent=item ? "PO "+item.number+" · "+item.title : window.gettext("Program outcomes");
  const summary=byId("obs-inspector-summary");
  summary.replaceChildren(element("strong",format(item?item.value:current.mean),{class:"obs-score"}),
    element("small",item ? (item.value==null?window.gettext("No published evidence"):item.provisional?window.gettext("Provisional score"):window.gettext("Measured score")) :
      current.measured+" / "+current.outcomes.length+window.gettext(" measured · ")+current.completeRecords+window.gettext(" courses with complete assessment records")));
  if (!item && current.strongest) summary.append(element("p",window.gettext("Strongest: ")+current.strongest.title+" · "+format(current.strongest.value)),
    element("p",window.gettext("Lowest measured: ")+current.weakest.title+" · "+format(current.weakest.value)));
  if (item && compare.checked) summary.append(element("p",window.gettext("Change from previous term: ")+deltaText(delta(item))));
  const labels=byId("obs-nodes");
  if (labels.children.length!==current.outcomes.length) {
    labels.replaceChildren(...current.outcomes.map(row=>{
      const button=element("button","PO "+row.number,{class:"secondary",type:"button"});
      button.addEventListener("click",()=>select(row.id));
      return button;
    }));
  }
  current.outcomes.forEach((row,i)=>{
    const button=labels.children[i];
    button.setAttribute("aria-pressed",String(selection===row.id));
    button.setAttribute("aria-label","PO "+row.number+" "+row.title+", "+(row.value==null?window.gettext("unavailable"):format(row.value)));
  });
  const evidence=byId("obs-evidence");
  evidence.replaceChildren();
  if (!item) return;
  evidence.append(element("a",window.gettext("Open complete evidence ↗"),{href:item.url}));
  item.evidence.forEach(course=>{
    const details=element("details","");
    details.append(element("summary",course.course));
    const list=element("ul","");
    course.assessments.forEach(([label,score])=>list.append(element("li",label+" · "+format(score))));
    details.append(list);
    evidence.append(details);
  });
}
function renderTable() {
  byId("obs-delta-head").hidden=!compare.checked;
  byId("obs-compare-legend").hidden=!compare.checked||!preceding();
  const radarRows=snapshot().outcomes.map(item=>({...item,projected:compare.checked?
    preceding()?.outcomes.find(row=>row.id===item.id)?.value:null}));
  const radarHost=byId("obs-radar");
  const data=element("script",JSON.stringify(radarRows),{id:"obs-radar-data",type:"application/json"});
  byId("obs-radar-data")?.remove();
  radarHost.after(data);
  radarHost.dataset.radar=data.id;
  radarHost.replaceChildren();
  if (typeof window.radar==="function") window.radar(radarHost);
  else drawFallback(radarHost,"globe",radarRows);
  const table=byId("obs-table");
  table.replaceChildren(...snapshot().outcomes.map(row=>{
    const tr=element("tr","");
    const name=element("td","");
    name.append(element("a","PO "+row.number+" · "+row.title,{href:row.url}));
    tr.append(name,element("td",format(row.value),{class:"value"}));
    if (compare.checked) {
      const change=delta(row);
      tr.append(element("td",deltaText(change),{class:"value", "data-change":change==null?"":change>0?"up":change<0?"down":""}));
    }
    return tr;
  }));
}
function renderScene() {
  const previous=compare.checked ? preceding()?.outcomes : null;
  scene?.update(snapshot().outcomes,mode,palette(),previous||[]);
  if (selection != null) scene?.focus(selection);
  drawFallback(fallback,mode,snapshot().outcomes);
  document.querySelectorAll("[data-mode]").forEach(btn=>btn.setAttribute("aria-pressed",String(btn.dataset.mode===mode)));
  byId("obs-export").disabled=false;
  byId("obs-reset-view").hidden=!scene;
}
function paint() {
  scrub.value=index;
  scrub.setAttribute("aria-valuetext",snapshot().label);
  byId("obs-prev").disabled=index===0;
  byId("obs-next").disabled=index===snapshots.length-1;
  [...byId("obs-terms").children].forEach((term,i)=>term.firstElementChild.setAttribute("aria-current",i===index?"step":"false"));
  renderInspector();
  renderTable();
  renderScene();
}
function go(to,manual=true) {
  if (manual) stop();
  index=Math.max(0,Math.min(snapshots.length-1,to));
  selection=null;
  paint();
}
function stop() {
  clearInterval(playing);
  playing=null;
  byId("obs-play").textContent=window.gettext("Play journey");
}
scrub.max=snapshots.length-1;
scrub.disabled=snapshots.length<2;
compare.disabled=snapshots.length<2;
byId("obs-play").disabled=snapshots.length<2;
snapshots.forEach((item,i)=>{
  const li=element("li","");
  const button=element("button",item.label,{type:"button"});
  button.addEventListener("click",()=>go(i));
  li.append(button);
  byId("obs-terms").append(li);
});
scrub.addEventListener("input",()=>go(Number(scrub.value)));
byId("obs-prev").onclick=()=>go(index-1);
byId("obs-next").onclick=()=>go(index+1);
byId("obs-current").onclick=()=>go(snapshots.length-1);
byId("obs-play").onclick=()=>{
  if (playing) {stop();return;}
  if (index===snapshots.length-1) go(0,false);
  byId("obs-play").textContent=window.gettext("Pause");
  playing=setInterval(()=>{
    if (index===snapshots.length-1) stop();
    else go(index+1,false);
  },2200);
};
compare.addEventListener("change",paint);
document.addEventListener("visibilitychange",()=>{if (document.hidden) stop();});
byId("obs-reset-view").onclick=()=>{selection=null;scene?.reset();renderInspector();};
document.querySelectorAll("[data-mode]").forEach(btn=>btn.onclick=()=>{
  if (mode===btn.dataset.mode) return;
  mode=btn.dataset.mode;
  if (!reducedMotion.matches) viewport.animate([{opacity:.4},{opacity:1}],{duration:340,easing:"ease-out"});
  renderScene();
});
function fallbackMode() {
  scene?.dispose();
  scene=null;
  fallback.hidden=false;
  byId("obs-status").textContent=window.gettext("2D view · Use the outcome buttons to inspect evidence");
  byId("obs-reset-view").hidden=true;
}
function download(data,name) {
  const link=element("a","",{href:data,download:name});
  link.click();
}
function exportPoster(kind) {
  const current=snapshot();
  const canvas=document.createElement("canvas");
  canvas.width=1080;
  canvas.height=700;
  const ctx=canvas.getContext("2d");
  ctx.fillStyle="#071522";
  ctx.fillRect(0,0,1080,700);
  ctx.fillStyle=palette().primary;
  ctx.font="22px sans-serif";
  ctx.fillText("OUTCOMIA  /  "+current.label,58,64);
  ctx.fillStyle="#f2f7fa";
  ctx.font="44px sans-serif";
  ctx.fillText(kind==="summary"?window.gettext("Semester overview"):mode==="dna"?window.gettext("Academic DNA"):window.gettext("Academic Globe"),58,135);
  if (kind==="summary") {
    ctx.font="28px sans-serif";
    ctx.fillText(current.measured+" of "+current.outcomes.length+" outcomes measured",58,207);
    ctx.fillText(window.gettext("Measured mean: ")+format(current.mean),58,250);
    ctx.fillStyle=palette().primary;
    current.outcomes.forEach((outcome,i)=>{
      if (outcome.value==null) return;
      const height=Number(outcome.value)*2.7;
      ctx.fillRect(58+i*85,580-height,55,height);
    });
    ctx.fillStyle="#a9bfce";
    ctx.font="17px sans-serif";
    current.outcomes.forEach((outcome,i)=>ctx.fillText("PO "+outcome.number,58+i*85,618));
    return download(canvas.toDataURL("image/png"),"outcomia-semester.png");
  }
  const source=scene ? scene.export() :
    "data:image/svg+xml;charset=utf-8,"+encodeURIComponent(new XMLSerializer().serializeToString(fallback.firstChild)
      .replace('aria-label=', 'style="color:#65e4ed;--scene-primary:#65e4ed;--scene-secondary:#eca66e" aria-label='));
  const image=new Image();
  image.onload=()=>{
    const ratio=Math.min(850/image.width,480/image.height);
    ctx.drawImage(image,(1080-image.width*ratio)/2,167,image.width*ratio,image.height*ratio);
    download(canvas.toDataURL("image/png"),"outcomia-"+mode+".png");
  };
  image.src=source;
}
byId("obs-export").onclick=()=>exportPoster("visual");
byId("wrapped-export").onclick=()=>exportPoster("summary");
const wrapped=byId("obs-wrapped");
const card=byId("obs-card");
function stepChapter(change) {
  chapter=Math.max(0,Math.min(6,chapter+change));
  paintChapter();
}
function paintChapter() {
  recapScene?.dispose();
  recapScene=null;
  const entry=snapshot();
  const improvements=entry.outcomes.map(row=>({row,change:delta(row)})).filter(item=>item.change>0)
    .sort((a,b)=>b.change-a.change);
  const best=improvements[0];
  const pages=[
    [window.gettext("Your semester in motion"),entry.measured+window.gettext(" measured outcomes"),window.gettext("Follow your published evidence for ")+entry.label+"."],
    [window.gettext("Courses completed"),String(entry.completeRecords),window.gettext("Courses with every configured assessment published and graded. This reflects assessment records.")],
    [window.gettext("Your strongest competency"),entry.strongest?.title,entry.strongest?window.gettext("Measured score ")+format(entry.strongest.value)+" / 100":""],
    [window.gettext("Your biggest improvement"),best?.row.title,best?deltaText(best.change)+window.gettext(" points compared with ")+preceding().label:""],
    [window.gettext("Your academic challenges"),entry.weakest?.title,entry.weakest?window.gettext("Lowest measured score ")+format(entry.weakest.value)+" / 100":""],
    [window.gettext("Your Academic DNA"),null,window.gettext("Each measured outcome shapes the radius and intensity of one segment.")],
    [window.gettext("Your complete semester overview"),format(entry.mean),window.gettext("Measured mean / 100 · ")+entry.measured+window.gettext(" outcomes with published evidence.")],
  ];
  const [title,feature,copy]=pages[chapter];
  byId("wrapped-title").textContent=title;
  byId("wrapped-period").textContent=entry.label+" · "+(chapter+1)+" / 7";
  byId("wrapped-progress").value=chapter+1;
  const body=byId("wrapped-body");
  body.replaceChildren();
  if (feature!=null) {
    const value=element("strong",feature,{class:"wrapped-value"});
    body.append(value);
    const numeric=parseFloat(feature);
    if (!reducedMotion.matches && /^\d+(\.\d+)?$/.test(feature)) {
      const start=performance.now();
      const places=feature.includes(".")?1:0;
      function count(now) {
        if (!value.isConnected || !wrapped.open) return;
        const progress=Math.min(1,(now-start)/550);
        value.textContent=(numeric*(1-Math.pow(1-progress,3))).toFixed(places);
        if(progress<1) requestAnimationFrame(count);
      }
      requestAnimationFrame(count);
    }
  }
  if (chapter===5 || chapter===6) {
    const graphic=element("div","",{class:"wrapped-graphic"});
    drawFallback(graphic,chapter===5?"dna":"globe",entry.outcomes);
    body.append(graphic);
    if(chapter===5 && scene) {
      import("./observatory-3d.js").then(({createScene})=>{
        if(!graphic.isConnected || !wrapped.open || chapter!==5) return;
        graphic.classList.add("wrapped-dna-stage");
        try {
          recapScene=createScene(graphic,{select:()=>{},hover:()=>{},contextLost:()=>{
            recapScene?.dispose();recapScene=null;drawFallback(graphic,"dna",entry.outcomes);
          }});
          graphic.querySelector("svg")?.remove();
          recapScene.update(entry.outcomes,"dna",palette());
        } catch {}
      }).catch(()=>{});
    }
  }
  body.append(element("p",copy||window.gettext("There is insufficient published evidence for this insight.")));
  if (!reducedMotion.matches) body.animate([{opacity:0,transform:"translateY(8px)"},{opacity:1,transform:"none"}],300);
  byId("wrapped-back").disabled=chapter===0;
  byId("wrapped-next").hidden=chapter===6;
  byId("wrapped-skip").hidden=chapter===6;
  byId("wrapped-export").hidden=chapter!==6;
}
byId("wrapped-open").onclick=()=>{stop();scene?.pause(true);chapter=0;paintChapter();wrapped.showModal();};
byId("wrapped-back").onclick=()=>stepChapter(-1);
byId("wrapped-next").onclick=()=>stepChapter(1);
byId("wrapped-skip").onclick=()=>{chapter=6;paintChapter();};
wrapped.addEventListener("close",()=>{recapScene?.dispose();recapScene=null;scene?.pause(false);});
wrapped.addEventListener("keydown",event=>{
  if (event.key==="ArrowLeft"||event.key==="ArrowRight") {
    event.preventDefault();
    stepChapter(event.key==="ArrowLeft"?-1:1);
  }
});
let touchStart=null;
wrapped.addEventListener("touchstart",event=>{touchStart=event.touches[0].clientX;},{passive:true});
wrapped.addEventListener("touchend",event=>{
  if(touchStart===null) return;
  const dx=event.changedTouches[0].clientX-touchStart;
  if(Math.abs(dx)>65) stepChapter(dx<0?1:-1);
  touchStart=null;
},{passive:true});
byId("profile-card-open").onclick=()=>{
  const entry=snapshot();
  drawFallback(byId("card-dna"),"dna",entry.outcomes);
  byId("card-stats").replaceChildren(element("strong",format(entry.mean)),element("p",entry.measured+" measured outcomes · "+entry.label));
  scene?.pause(true);
  card.showModal();
};
card.addEventListener("close",()=>scene?.pause(false));
const cardVisual=byId("digital-card");
byId("card-flip").onclick=()=>{
  byId("card-front").hidden=!byId("card-front").hidden;
  byId("card-back").hidden=!byId("card-front").hidden;
  if (!reducedMotion.matches) cardVisual.animate([{transform:"rotateY(-25deg)"},{transform:"rotateY(0)"}],350);
};
cardVisual.addEventListener("pointermove",event=>{
  if (reducedMotion.matches || event.pointerType!=="mouse") return;
  const box=cardVisual.getBoundingClientRect();
  const x=(event.clientX-box.left)/box.width-.5;
  const y=(event.clientY-box.top)/box.height-.5;
  cardVisual.style.transform="perspective(800px) rotateX("+(-y*10)+"deg) rotateY("+(x*10)+"deg)";
  cardVisual.style.setProperty("--card-light",((x+.5)*100)+"%");
});
cardVisual.addEventListener("pointerleave",()=>{cardVisual.style.transform="";});
root.querySelectorAll("[data-close]").forEach(btn=>btn.onclick=()=>btn.closest("dialog").close());
window.addEventListener("pagehide",()=>{stop();recapScene?.dispose();recapScene=null;scene?.dispose();scene=null;});
window.addEventListener("pageshow",event=>{if(event.persisted) loadScene();});
new MutationObserver(renderScene).observe(document.documentElement,{attributes:true,attributeFilter:["data-theme"]});
paint();
async function loadScene() {
  try {
    const {createScene}=await import("./observatory-3d.js");
    scene=createScene(viewport,{select,hover:showTooltip,contextLost:fallbackMode});
    fallback.hidden=true;
    byId("obs-status").textContent=window.gettext("Drag to rotate · Select a node to explore");
    renderScene();
  } catch {
    fallbackMode();
  }
}
if (snapshots.some(item=>item.outcomes.length)) {
  const observer=new IntersectionObserver(([entry])=>{
    if (!entry.isIntersecting) return;
    observer.disconnect();
    loadScene();
  });
  observer.observe(viewport);
} else fallbackMode();
if(params.get("open")==="wrapped") byId("wrapped-open").click();
if(params.get("open")==="card") byId("profile-card-open").click();

