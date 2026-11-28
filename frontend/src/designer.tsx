import {createRoot} from "react-dom/client";
import {useLayoutEffect,useRef} from "react";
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
  const children=node.children?.filter(n=>matches(n,q,p.labels))||[];
  return <li><button type="button" className={"outline-row"+(p.selected===node.id?" outline-active":"")}
    aria-label={"Select component: "+node.label} aria-pressed={p.selected===node.id} onClick={()=>p.onSelectNode(node.id)} title={node.id}>
    <span className="outline-symbol" aria-hidden="true">{node.children?"▱":"◇"}</span><span className="outline-label">{node.label}</span><small>{p.labels[node.type]||node.type}</small>
  </button>{children.length>0&&<ul>{children.map(n=><OutlineNode key={n.id} node={n} p={p} q={q}/>)}</ul>}</li>;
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
function Palette({p}:{p:DesignerProps}){
  const q=p.paletteQuery.trim().toLowerCase(),groups=p.groups.map(([title,types])=>[title,types.filter(t=>(p.labels[t]||t).toLowerCase().includes(q))] as const).filter(([,types])=>types.length);
  return <><label>Search components<input value={p.paletteQuery} onChange={e=>p.onPaletteQuery(e.currentTarget.value)}/></label>
    <p className="muted">Click or drag a component onto the canvas.</p>
    {groups.map(([title,types])=><section className="palette-group" key={title}><h3>{title}</h3><div className="component-grid">
      {types.map(t=><button type="button" key={t} draggable className="palette-component" aria-label={"+ "+(p.labels[t]||t)}
        onClick={()=>p.onAdd(t)} onDragStart={(e:DragEvent<HTMLButtonElement>)=>{e.dataTransfer.setData("application/x-ngep-type",t);e.dataTransfer.effectAllowed="copy"}}>
        <span aria-hidden="true">+</span>{" "+(p.labels[t]||t)}</button>)}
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
