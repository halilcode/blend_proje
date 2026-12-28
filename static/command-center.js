const command = document.querySelector("#command-center");
const launcher = document.querySelector("#command-open");
const field = document.querySelector("#command-input");
const items = document.querySelector("#command-results");
const themeNames = [["dark","Midnight"],["light","Porcelain"],["obsidian","Obsidian"],["aurora","Aurora"]];
function setTheme(theme) {
  document.documentElement.dataset.theme=theme;
  try {localStorage.setItem("outcomia-theme",theme);} catch {}
}
const actions=[];
function register(title,run) {
  if (!actions.some(item=>item.title===title)) actions.push({title,run});
}
if (command) {
  document.querySelectorAll("#navigation nav a, [data-command-course]").forEach(link=>{
    const title=(link.dataset.commandCourse||link.textContent.trim().replace(/^[^a-zA-Z]+/,"")).trim();
    register(title,()=>location.assign(link.href));
  });
  const obs=command.dataset.observatory;
  if (obs) {
    register(window.gettext("Academic Globe"),()=>location.assign(obs+"#globe"));
    register(window.gettext("Academic DNA"),()=>location.assign(obs+"?mode=dna#dna"));
    register(window.gettext("Time Machine"),()=>location.assign(obs+"#time-machine"));
    register(window.gettext("Academic Wrapped"),()=>location.assign(obs+"?open=wrapped"));
    register(window.gettext("Outcomia profile card"),()=>location.assign(obs+"?open=card"));
  }
  themeNames.forEach(([theme,label])=>register(window.gettext("Theme: ")+window.gettext(label),()=>setTheme(theme)));
  function rank(title,query) {
    const text=title.toLowerCase();
    const exact=text.indexOf(query);
    if (exact>=0) return exact;
    let i=-1, penalty=25;
    for(const letter of query) {
      const next=text.indexOf(letter,i+1);
      if(next<0) return Infinity;
      penalty+=next-i-1;
      i=next;
    }
    return penalty;
  }
  let results=[], active=0;
  function highlight(scroll=false) {
    [...items.querySelectorAll("button")].forEach((item,index)=>item.setAttribute("aria-selected",String(index===active)));
    const selected=items.querySelectorAll("button")[active];
    if(selected) {
      field.setAttribute("aria-activedescendant",selected.id);
      if(scroll) selected.scrollIntoView({block:"nearest"});
    } else field.removeAttribute("aria-activedescendant");
  }
  function update() {
    const query=field.value.toLowerCase().trim();
    results=actions.map(action=>({...action,score:rank(action.title,query)})).filter(action=>Number.isFinite(action.score))
      .sort((a,b)=>a.score-b.score).slice(0,18);
    active=0;
    items.replaceChildren(...results.map((action,i)=>{
      const li=document.createElement("li");
      li.setAttribute("role","presentation");
      const button=document.createElement("button");
      button.type="button";
      button.id="command-item-"+i;
      button.tabIndex=-1;
      button.setAttribute("role","option");
      button.textContent=action.title;
      button.onclick=()=>execute(i);
      button.onpointermove=()=>{active=i;highlight();};
      li.append(button);
      return li;
    }));
    document.querySelector("#command-status").textContent=results.length?results.length+window.gettext(" available actions"):window.gettext("No matching actions");
    highlight();
  }
  function execute(index) {
    if(!results[index]) return;
    command.close();
    results[index].run();
  }
  let requestedCourses=false;
  const open=()=>{
    field.value="";
    update();
    if(!command.open) command.showModal();
    field.focus();
    if (!requestedCourses) {
      requestedCourses=true;
      fetch(command.dataset.courseUrl,{headers:{Accept:"application/json"}}).then(response=>{
        if(!response.ok) throw new Error("Course list unavailable");
        return response.json();
      }).then(({courses})=>{
        courses.forEach(item=>register(item.title,()=>location.assign(item.url)));
        if(command.open) update();
      }).catch(()=>{requestedCourses=false;});
    }
  };
  launcher.onclick=open;
  command.querySelector("[data-close]").onclick=()=>command.close();
  field.addEventListener("input",update);
  field.addEventListener("keydown",event=>{
    if(event.key==="Escape") {event.preventDefault();command.close();return;}
    if(event.key==="Enter") {event.preventDefault();execute(active);}
    if(["ArrowUp","ArrowDown"].includes(event.key) && results.length) {
      event.preventDefault();
      active=(active+(event.key==="ArrowDown"?1:-1)+results.length)%results.length;
      highlight(true);
    }
  });
  document.addEventListener("keydown",event=>{
    if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==="k") {
      event.preventDefault();
      if(command.open) command.close();
      else open();
    }
  });
}

const motionPreference=matchMedia("(prefers-reduced-motion: reduce)");
const workspace=document.querySelector(".workspace");
if(workspace && !motionPreference.matches && matchMedia("(pointer:fine)").matches) {
  let pending;
  workspace.addEventListener("pointermove",event=>{
    cancelAnimationFrame(pending);
    pending=requestAnimationFrame(()=>{
      workspace.style.setProperty("--ambient-x",(event.clientX/innerWidth*100)+"%");
      workspace.style.setProperty("--ambient-y",(event.clientY/innerHeight*100)+"%");
    });
  },{passive:true});
}
const loginForm=document.querySelector(".login-form");
try {
  if(loginForm) loginForm.addEventListener("submit",()=>sessionStorage.setItem("outcomia-auth-entry","pending"));
  else if(workspace && sessionStorage.getItem("outcomia-auth-entry")==="pending") {
    sessionStorage.setItem("outcomia-auth-entry","played");
    if(!motionPreference.matches) {
      const brand=document.querySelector("#navigation .brand img");
      const entrance=document.createElement("div");
      entrance.className="entrance";
      entrance.setAttribute("aria-hidden","true");
      const label=document.createElement("b");
      if(brand) label.append(brand.cloneNode(true));
      label.append("Outcomia");
      entrance.append(label);
      document.body.append(entrance);
      entrance.addEventListener("animationend",()=>entrance.remove(),{once:true});
    }
  }
} catch {}

