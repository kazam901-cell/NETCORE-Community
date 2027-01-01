/* NETCORE topology planner. Simulation only: no network or system calls. */
(function(root,factory){
  const api=factory();
  if(typeof module==="object" && module.exports) module.exports=api;
  else root.NetcorePlanner=api;
})(typeof globalThis==="object"?globalThis:this,function(){
  "use strict";
  const ID=/^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$/;
  const fail=(message)=>{throw new Error(message);};
  const key=(a,b)=>a+"\u0000"+b;
  function checkID(id,label){
    if(typeof id!=="string"||!ID.test(id)) fail(label+" must be 1–32 ASCII letters, numbers, underscores or hyphens.");
    return id;
  }
  function exact(obj,keys,label){
    if(!obj||typeof obj!=="object"||Array.isArray(obj)) fail(label+" must be an object.");
    if(Object.keys(obj).some(k=>!keys.includes(k))) fail(label+" contains unsupported fields.");
  }
  function validate(data){
    exact(data,["nodes","links","routes"],"Topology");
    if(!Array.isArray(data.nodes)||data.nodes.length<2||data.nodes.length>30) fail("Use 2–30 nodes.");
    if(!Array.isArray(data.links)||data.links.length<1||data.links.length>120) fail("Use 1–120 directed links.");
    if(!Array.isArray(data.routes)||data.routes.length<1||data.routes.length>10) fail("Use 1–10 routes.");
    const nodeIds=new Set(), links=new Map(), routeIds=new Set(), paths=new Set();
    const nodes=data.nodes.map(n=>{
      exact(n,["id","label"],"Node");
      const id=checkID(n.id,"Node ID");
      if(nodeIds.has(id)) fail("Duplicate node: "+id); nodeIds.add(id);
      if(typeof n.label!=="string"||!n.label.trim()||n.label.length>50) fail("Node label must have 1–50 characters.");
      return {id,label:n.label.trim()};
    });
    const normalizedLinks=data.links.map(l=>{
      exact(l,["from","to","latency_ms"],"Link");
      if(!nodeIds.has(l.from)||!nodeIds.has(l.to)) fail("Link refers to unknown node.");
      if(l.from===l.to) fail("Self-loop is not permitted.");
      if(!Number.isFinite(l.latency_ms)||l.latency_ms<0||l.latency_ms>60000) fail("Link latency must be 0–60000 ms.");
      const k=key(l.from,l.to);
      if(links.has(k)) fail("Duplicate directed link: "+l.from+" → "+l.to);
      const item={from:l.from,to:l.to,latency_ms:l.latency_ms};
      links.set(k,item);return item;
    });
    let endpoints=null;
    const routes=data.routes.map(r=>{
      exact(r,["id","priority","path"],"Route");
      const id=checkID(r.id,"Route ID");
      if(routeIds.has(id)) fail("Duplicate route ID: "+id); routeIds.add(id);
      if(!Number.isInteger(r.priority)||r.priority<1||r.priority>100) fail("Priority must be an integer from 1 to 100.");
      if(!Array.isArray(r.path)||r.path.length<2||r.path.length>5) fail("A route must include 2–5 nodes.");
      if(r.path.some(n=>!nodeIds.has(n))) fail("Route "+id+" refers to unknown node.");
      if(new Set(r.path).size!==r.path.length) fail("Route "+id+" contains a cycle.");
      const sig=r.path.join("\u0000");if(paths.has(sig)) fail("Duplicate route path.");paths.add(sig);
      const pair=[r.path[0],r.path[r.path.length-1]];
      if(endpoints&&endpoints.some((n,i)=>n!==pair[i])) fail("Alternative routes must share entry and destination.");
      endpoints=pair;
      for(let i=1;i<r.path.length;i++){
        if(!links.has(key(r.path[i-1],r.path[i]))) fail("Route "+id+" has no link "+r.path[i-1]+" → "+r.path[i]+".");
      }
      return {id,priority:r.priority,path:[...r.path]};
    });
    return {nodes,links:normalizedLinks,routes};
  }
  function simulate(data,scenario={}){
    const t=validate(data); exact(scenario,["failed_nodes","failed_links"],"Scenario");
    const allowedNodes=new Set(t.nodes.map(n=>n.id));
    const links=new Map(t.links.map(l=>[key(l.from,l.to),l]));
    const fn=scenario.failed_nodes??[];
    const fl=scenario.failed_links??[];
    if(!Array.isArray(fn)||!Array.isArray(fl)) fail("Failure lists must be arrays.");
    const downNodes=new Set(fn),downLinks=new Set();
    for(const n of downNodes) if(!allowedNodes.has(n)) fail("Unknown failed node: "+n);
    for(const l of fl){
      exact(l,["from","to"],"Failed link");
      if(!links.has(key(l.from,l.to))) fail("Unknown failed link.");
      downLinks.add(key(l.from,l.to));
    }
    const rows=t.routes.map(r=>{
      const brokenNodes=r.path.filter(n=>downNodes.has(n));const brokenLinks=[];
      let latency=0;
      for(let i=1;i<r.path.length;i++){
        const a=r.path[i-1],b=r.path[i],k=key(a,b);
        latency+=links.get(k).latency_ms;
        if(downLinks.has(k)) brokenLinks.push({from:a,to:b});
      }
      const available=brokenNodes.length===0&&brokenLinks.length===0;
      return {...r,mode:r.path.length>2?"cascade":"direct",
              available,estimated_latency_ms:available?Math.round(latency*100)/100:null,
              failed_nodes:brokenNodes,failed_links:brokenLinks};
    }).sort((a,b)=>a.priority-b.priority||(a.estimated_latency_ms??Infinity)-(b.estimated_latency_ms??Infinity)||a.id.localeCompare(b.id,"en"));
    const selected=rows.find(r=>r.available);
    const common=t.nodes.map(n=>n.id).filter(n=>t.routes.every(r=>r.path.includes(n)));
    const internalCommon=common.filter(n=>n!==t.routes[0].path[0]&&n!==t.routes[0].path[t.routes[0].path.length-1]);
    return {mode:"offline-simulation",selected_route:selected?.id??null,
      routes:rows,common_internal_nodes:internalCommon,
      availability:selected?"reachable-in-model":"unreachable-in-model",
      warnings:[...(t.routes.length===1?["No alternative routes configured."]:[]),
        ...(internalCommon.length?["All alternatives share internal nodes: "+internalCommon.join(", ")+"."]:[]),
        "Estimated costs are operator-provided link values, not live measurements. No routes are installed." ]};
  }
  function manifest(data,scenario={}){
    const topology=validate(data);
    return {schema:"netcore.topology.v1",kind:"dry-run",topology,
      scenario,simulation:simulate(topology,scenario),
      deployment:"not implemented; operator review required"};
  }
  const example={
    nodes:[{id:"entry",label:"Entry"},{id:"relay-a",label:"Relay A"},{id:"relay-b",label:"Relay B"},{id:"exit",label:"Destination"}],
    links:[{from:"entry",to:"relay-a",latency_ms:10},{from:"relay-a",to:"exit",latency_ms:15},
      {from:"entry",to:"relay-b",latency_ms:14},{from:"relay-b",to:"exit",latency_ms:18},{from:"entry",to:"exit",latency_ms:45}],
    routes:[{id:"primary",priority:1,path:["entry","relay-a","exit"]},
      {id:"backup",priority:2,path:["entry","relay-b","exit"]},{id:"direct",priority:3,path:["entry","exit"]}]
  };
  return {validate,simulate,manifest,example};
});
