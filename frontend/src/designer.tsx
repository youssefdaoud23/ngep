import {createRoot} from "react-dom/client";
import {useLayoutEffect,useRef,useState} from "react";
import type {DragEvent} from "react";

// Read-only schema projection. All editing uses existing NGEP commands.
type NodeProjection={id:string;type:string;label:string;children?:readonly NodeProjection[]};
type PageProjection={id:string;label:string;children:readonly NodeProjection[]};
export type DesignerProps={
  pages:readonly PageProjection[];selected:string|null;pageId:string;mode:"components"|"structure";
  paletteQuery:string;outlineQuery:string;groups:readonly (readonly [string,readonly string[]])[];
  labels:Readonly<Record<string,string>>;
  onMode:(mode:"components"|"structure")=>void;onPaletteQuery:(query:string)=>void;onOutlineQuery:(query:string)=>void;
  onAdd:(type:string)=>void;onSelectPage:(id:string)=>void;onSelectNode:(id:string)=>void;
};
function matches(n:NodeProjection,q:string,labels:DesignerProps["labels"]):boolean{
  return !q||[n.label,n.id,labels[n.type]||n.type].some(s=>s.toLowerCase().includes(q))||!!n.children?.some(ch=>matches(ch,q,labels));
}
function OutlineNode({node,p,q}:{node:NodeProjection;p:DesignerProps;q:string}){
  const [expanded,setExpanded]=useState(true);
  const children=node.children?.filter(n=>matches(n,q,p.labels))||[];
  return <li><div className="outline-entry">{children.length>0&&<button type="button" className="outline-expand" aria-label={(expanded?"Collapse ":"Expand ")+node.label} aria-expanded={expanded||!!q} disabled={!!q} onClick={()=>setExpanded(!expanded)}>{expanded||q?"▾":"▸"}</button>}<button type="button" className={"outline-row"+(p.selected===node.id?" outline-active":"")}
    aria-label={"Select component: "+node.label} aria-pressed={p.selected===node.id} onClick={()=>p.onSelectNode(node.id)} title={node.id}>
    <span className="outline-symbol" aria-hidden="true">{node.children?"▱":"◇"}</span><span className="outline-label">{node.label}</span><small>{p.labels[node.type]||node.type}</small>
  </button></div>{children.length>0&&(expanded||q)&&<ul>{children.map(n=><OutlineNode key={n.id} node={n} p={p} q={q}/>)}</ul>}</li>;
}
function count(nodes:readonly NodeProjection[]):number{return nodes.reduce((total,n)=>total+1+(n.children?count(n.children):0),0)}
function Structure({p}:{p:DesignerProps}){
  const q=p.outlineQuery.trim().toLowerCase();
  const visible=p.pages.filter(pg=>!q||[pg.label,pg.id].some(s=>s.toLowerCase().includes(q))||pg.children.some(n=>matches(n,q,p.labels)));
  return <><label>Find in structure<input value={p.outlineQuery} onChange={e=>p.onOutlineQuery(e.currentTarget.value)}/></label>
    <div className="outline-summary">{p.pages.length} page(s) · {p.pages.reduce((total,pg)=>total+count(pg.children),0)} components</div>
    <ul className="outline-tree" aria-label="Application structure">{visible.map(pg=>{
      const full=!q||[pg.label,pg.id].some(s=>s.toLowerCase().includes(q));
      return <li key={pg.id} className="outline-page"><button type="button" className={"outline-row outline-page-row"+(pg.id===p.pageId?" outline-current-page":"")}
        aria-label={"Select page: "+pg.label} onClick={()=>p.onSelectPage(pg.id)}>
        <span className="outline-symbol" aria-hidden="true">▤</span><span className="outline-label">{pg.label}</span>{pg.id===p.pageId&&<small>Current</small>}
      </button><ul>{pg.children.filter(n=>full||matches(n,q,p.labels)).map(n=><OutlineNode key={n.id} node={n} p={p} q={full?"":q}/>)}</ul></li>
    })}</ul>{!visible.length&&<p className="muted">No matching components or pages.</p>}</>;
}
const glyphs:Record<string,string>={
  section:"M3 4h18v16H3z M3 9h18",columns:"M3 4h18v16H3z M12 4v16",heading:"M5 5v14 M19 5v14 M5 12h14",paragraph:"M4 6h16 M4 10h16 M4 14h12 M4 18h8",divider:"M3 12h18",spacer:"M12 3v18 M8 7l4-4 4 4 M8 17l4 4 4-4",text:"M3 6h18v12H3z M7 9v6 M9 9H5 M9 15H5",textarea:"M3 4h18v16H3z M6 8h12 M6 12h10 M6 16h6",number:"M9 3L7 21 M17 3l-2 18 M3 9h18 M3 15h18",checkbox:"M4 4h16v16H4z M7 12l3 3 7-7",email:"M3 5h18v14H3z M3 6l9 7 9-7",date:"M3 6h18v15H3z M7 3v6 M17 3v6 M3 11h18",select:"M3 6h18v12H3z M14 10l3 3 3-3 M6 12h5",radio:"M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18 M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8",switch:"M7 7h10a5 5 0 0 1 0 10H7A5 5 0 0 1 7 7 M8 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4",time:"M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18 M12 7v5l4 2",url:"M9 15l6-6 M8 17l-1 1a4 4 0 0 1-6-6l5-5a4 4 0 0 1 6 0 M16 7l1-1a4 4 0 0 1 6 6l-5 5a4 4 0 0 1-6 0",callout:"M4 4h16v16H4z M12 7v6 M12 16h.01",badge:"M3 7h13l5 5-5 5H3z",metric:"M3 19V5 M3 19h18 M7 15l5-5 4 2 5-6",live_metric:"M3 12h4l3-7 4 14 3-7h4",bar_chart:"M4 20h16 M6 17V9h3v8 M11 17V4h3v13 M16 17v-5h3v5",data_table:"M3 4h18v16H3z M3 9h18 M3 14h18 M10 9v11",api_result:"M9 4H6v6l-3 2 3 2v6h3 M15 4h3v6l3 2-3 2v6h-3",sap_result:"M3 4h18v16H3z M7 9h10 M7 13h10 M7 17h5",action_button:"M3 7h18v10H3z M9 12h6"
};
function Glyph({type}:{type:string}){return <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="1.55" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={glyphs[type]||glyphs.section}/></svg>}
function Palette({p}:{p:DesignerProps}){
  const q=p.paletteQuery.trim().toLowerCase(),groups=p.groups.map(([title,types])=>[title,types.filter(t=>(p.labels[t]||t).toLowerCase().includes(q))] as const).filter(([,types])=>types.length);
  return <><label>Search components<input value={p.paletteQuery} onChange={e=>p.onPaletteQuery(e.currentTarget.value)}/></label>
    <p className="muted">Click or drag a component onto the canvas.</p>
    {groups.map(([title,types])=><section className="palette-group" key={title}><h3>{title}</h3><div className="component-grid">
      {types.map(t=><button type="button" key={t} draggable className="palette-component" aria-label={"+ "+(p.labels[t]||t)}
        onClick={()=>p.onAdd(t)} onDragStart={(e:DragEvent<HTMLButtonElement>)=>{e.dataTransfer.setData("application/x-ngep-type",t);e.dataTransfer.effectAllowed="copy"}}>
        <Glyph type={t}/><span>{p.labels[t]||t}</span><span className="palette-plus" aria-hidden="true">+</span></button>)}
    </div></section>)}{!groups.length&&<p className="muted">No matching components.</p>}</>;
}
function Tools(p:DesignerProps){
  return <div className="react-designer-tools" data-designer-engine="react">
    <div className="designer-mode" aria-label="Designer tool view">
      <button type="button" aria-pressed={p.mode==="components"} onClick={()=>p.onMode("components")}>Components</button>
      <button type="button" aria-pressed={p.mode==="structure"} onClick={()=>p.onMode("structure")}>Structure</button>
    </div>{p.mode==="components"?<Palette p={p}/>:<Structure p={p}/>}</div>;
}
export function mountDesigner(host:HTMLElement,initial:DesignerProps){
  const root=createRoot(host);const update=(p:DesignerProps)=>root.render(<Tools {...p}/>);update(initial);
  return {update,dispose:()=>root.unmount()};
}


// Canvas owns interaction chrome, not the application schema or runtime.
// A detached inert sample is rendered by the existing runtime renderer.
type CanvasNode={id:string;type:string;label:string;width?:string;children?:readonly CanvasNode[];sampleRevision:string};
export type CanvasProps={
  pageId:string;layout:string;nodes:readonly CanvasNode[];selected:string|null;
  labels:Readonly<Record<string,string>>;
  onSelect:(id:string)=>void;
  onAdd:(type:string,destination:string,before:string|null)=>void;
  onMove:(id:string,destination:string,before:string|null)=>void;
  renderSample:(id:string)=>HTMLElement|null;
};
function Sample({node,p}:{node:CanvasNode;p:CanvasProps}){
  const host=useRef<HTMLDivElement>(null);
  useLayoutEffect(()=>{
    const current=host.current;
    if(!current)return;
    current.inert=true;
    const sample=p.renderSample(node.id);
    current.replaceChildren(...(sample?[sample]:[]));
    return ()=>current.replaceChildren();
  },[node.id,node.sampleRevision,p.renderSample]);
  return <div className="node-sample" ref={host}/>;
}
function dropEvents(p:CanvasProps,parent:string,before:string|null){
  return {
    onDragOver:(e:DragEvent<HTMLElement>)=>{
      if(!e.dataTransfer.types.includes("application/x-ngep-node")&&!e.dataTransfer.types.includes("application/x-ngep-type"))return;
      e.preventDefault();e.stopPropagation();e.currentTarget.classList.add("dragover");
    },
    onDragLeave:(e:DragEvent<HTMLElement>)=>{
      if(e.relatedTarget instanceof Node&&e.currentTarget.contains(e.relatedTarget))return;
      e.currentTarget.classList.remove("dragover");
    },
    onDrop:(e:DragEvent<HTMLElement>)=>{
      e.preventDefault();e.stopPropagation();e.currentTarget.classList.remove("dragover");
      const id=e.dataTransfer.getData("application/x-ngep-node"),type=e.dataTransfer.getData("application/x-ngep-type");
      if(id)p.onMove(id,parent,before);
      else if(Object.hasOwn(p.labels,type))p.onAdd(type,parent,before);
    },
  };
}
function CanvasTree({nodes,parent,p,kind,layout}:{nodes:readonly CanvasNode[];parent:string;p:CanvasProps;kind?:string;layout?:string}){
  return <div className={"tree-list"+(kind?" tree-"+kind:"")} data-layout={layout}>
    {!nodes.length&&<p className="empty-zone">Drop a component here or choose one from Components.</p>}
    {nodes.map((n,i)=><div key={n.id} className={"node"+(p.selected===n.id?" selected":"")} data-width={n.width||"auto"}>
      <div className="node-head" draggable onDragStart={e=>{e.stopPropagation();e.dataTransfer.setData("application/x-ngep-node",n.id);e.dataTransfer.effectAllowed="move"}} {...dropEvents(p,parent,n.id)}>
        <span className="node-kind">{p.labels[n.type]||n.type}</span>
        <button type="button" className="node-title" data-node-id={n.id} aria-label={"Canvas component: "+n.label} aria-pressed={p.selected===n.id} onClick={()=>p.onSelect(n.id)}>{n.label}</button>
        <button type="button" aria-label={"Move "+n.label+" up"} disabled={i===0} onClick={()=>p.onMove(n.id,parent,nodes[i-1]?.id||null)}>↑</button>
        <button type="button" aria-label={"Move "+n.label+" down"} disabled={i===nodes.length-1} onClick={()=>p.onMove(n.id,parent,nodes[i+2]?.id||null)}>↓</button>
      </div>
      {n.children?<CanvasTree nodes={n.children} parent={n.id} p={p} kind={n.type==="columns"?"columns":"section"}/>:<Sample node={n} p={p}/>}
    </div>)}
    <div className="drop-target" {...dropEvents(p,parent,null)}>＋ Drop here</div>
  </div>;
}
function Canvas(p:CanvasProps){
  return <div data-canvas-engine="react"><CanvasTree nodes={p.nodes} parent={p.pageId} p={p} layout={p.layout}/></div>;
}
export function mountCanvas(host:HTMLElement,initial:CanvasProps){
  const root=createRoot(host);
  const update=(p:CanvasProps)=>root.render(<Canvas {...p}/>);
  update(initial);
  return {update,dispose:()=>root.unmount()};
}

export {mountWorkflow} from "./workflow";

export {mountInspector} from "./inspector";
