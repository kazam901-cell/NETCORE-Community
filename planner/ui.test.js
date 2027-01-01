/* A DOM-adapter smoke test. Does not launch a graphical browser. */
const {test}=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const core=require("./core.js");
class Element {
  constructor(tag){this.tagName=tag;this.children=[];this.events=new Map();this.attributes={};this.textContent="";this.value="";this.checked=false}
  append(...children){this.children.push(...children)}
  replaceChildren(...children){this.children=children}
  setAttribute(k,v){this.attributes[k]=v}
  addEventListener(k,v){this.events.set(k,v)}
  fire(k){this.events.get(k)?.()}
  click(){this.fire("click")}
}
test("route lab DOM wiring and export",async()=>{
  const html=fs.readFileSync(path.join(__dirname,"index.html"),"utf8");
  const elements=new Map([...html.matchAll(/\bid="([^"]+)"/g)].map(m=>[m[1],new Element("div")]));
  const doc={getElementById:id=>elements.get(id),createElement:tag=>new Element(tag),createElementNS:(_,tag)=>new Element(tag),createTextNode:text=>({textContent:text})};
  let blob=null;
  const context={document:doc,NetcorePlanner:core,URL:{createObjectURL:x=>{blob=x;return "blob:test"},revokeObjectURL:()=>{}},Blob,setTimeout:fn=>fn()};
  const script=html.match(/<script>([\s\S]*?)<\/script>/)[1];
  vm.runInNewContext(script,context);
  assert.equal(elements.get("selected").textContent,"Active in model: primary");
  const findCheck=(group,label)=>elements.get(group).children.find(x=>x.children[1].textContent===label).children[0];
  const toggle=(group,label)=>{const checkbox=findCheck(group,label);checkbox.checked=true;checkbox.fire("change")};
  toggle("fails","Relay A"); assert.equal(elements.get("selected").textContent,"Active in model: backup");
  toggle("fails","Relay B"); assert.equal(elements.get("selected").textContent,"Active in model: direct");
  toggle("fails","Entry"); assert.equal(elements.get("selected").textContent,"No available route in model");
  elements.get("reset").click(); assert.equal(elements.get("selected").textContent,"Active in model: primary");
  elements.get("export").click(); assert.equal(JSON.parse(await blob.text()).simulation.selected_route,"primary");
  elements.get("config").value='{"nodes":[]}'; elements.get("validate").click();assert.match(elements.get("error").textContent,/2–30 nodes/);
  elements.get("reset").click();assert.equal(elements.get("error").textContent,"");
  elements.get("config").value=JSON.stringify({...core.example,routes:core.example.routes.slice(0,1)});
  elements.get("export").click();assert.match(elements.get("error").textContent,/Validate again/);
});
