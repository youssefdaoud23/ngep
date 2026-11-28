import {createRoot} from "react-dom/client";
import {useId,useState} from "react";

type Scalar=string|number|boolean|null;
type Operand={field:string}|{literal:Scalar};
type Start={id:string;type:"start";next:string};
type Assign={id:string;type:"assign";key:string;value:Operand;next:string};
type Branch={id:string;type:"branch";left:Operand;op:string;right:Operand;yes:string;no:string};
type Finish={id:string;type:"finish";output:string[]};
type WorkflowNode=Start|Assign|Branch|Finish;
type Graph={format:"ngep-workflow-v1";name:string;entry:string;nodes:WorkflowNode[]};
type Edge={from:string;to:string;port:"next"|"yes"|"no"};
type TraceStep={node:string;outcome:string;next?:string};
type Props={graph:unknown;readOnly:boolean;trace:readonly TraceStep[];onChange:(g:Graph)=>void};

const labels={start:"Start",assign:"Assignment",branch:"Decision",finish:"Finish"};
const ops=[["eq","Equals"],["ne","Not equal"],["gt","Greater than"],["gte","At least"],["lt","Less than"],["lte","At most"]];
const idPattern=/^[A-Za-z][A-Za-z0-9_-]{0,63}$/;
function obj(v:unknown):v is Record<string,unknown>{return v!==null&&typeof v==="object"&&!Array.isArray(v)}
function keys(v:Record<string,unknown>,expected:string[]){return Object.keys(v).length===expected.length&&expected.every(k=>Object.hasOwn(v,k))}
function id(v:unknown):v is string{return typeof v==="string"&&idPattern.test(v)}
function scalar(v:unknown):v is Scalar{return v===null||typeof v==="boolean"||typeof v==="string"||typeof v==="number"&&Number.isFinite(v)}
function operand(v:unknown):v is Operand{return obj(v)&&((keys(v,["field"])&&typeof v.field==="string")||(keys(v,["literal"])&&scalar(v.literal)))}
// A structural guard, not the authoritative graph validator. Invalid topology
// remains editable; unknown properties or types cannot be silently discarded.
function supported(v:unknown):v is Graph{
  if(!obj(v)||!keys(v,["format","name","entry","nodes"])||v.format!=="ngep-workflow-v1"||typeof v.name!=="string"||!id(v.entry)||!Array.isArray(v.nodes)||v.nodes.length>40)return false;
  const ids=new Set<string>();
  for(const n of v.nodes){
    if(!obj(n)||!id(n.id)||ids.has(n.id))return false;ids.add(n.id);
    if(n.type==="start"){if(!keys(n,["id","type","next"])||typeof n.next!=="string")return false}
    else if(n.type==="assign"){if(!keys(n,["id","type","key","value","next"])||typeof n.key!=="string"||!operand(n.value)||typeof n.next!=="string")return false}
    else if(n.type==="branch"){if(!keys(n,["id","type","left","op","right","yes","no"])||!operand(n.left)||!operand(n.right)||!ops.some(([op])=>op===n.op)||typeof n.yes!=="string"||typeof n.no!=="string")return false}
    else if(n.type==="finish"){if(!keys(n,["id","type","output"])||!Array.isArray(n.output)||!n.output.every(x=>typeof x==="string"))return false}
    else return false;
  }
  return true;
}
function outgoing(n:WorkflowNode):Edge[]{
  if(n.type==="finish")return [];
  if(n.type==="branch")return [{from:n.id,to:n.yes,port:"yes"},{from:n.id,to:n.no,port:"no"}];
  return [{from:n.id,to:n.next,port:"next"}];
}
function topology(g:Graph){
  const nodes=new Map(g.nodes.map(n=>[n.id,n])),edges=g.nodes.flatMap(outgoing),depth=new Map<string,number>(),active=new Set<string>(),done=new Set<string>(),issues:string[]=[];
  let cycle=false;
  function visit(key:string,level:number){
    if(!nodes.has(key))return;
    if(active.has(key)){cycle=true;return}
    if(depth.has(key)&&depth.get(key)!>=level&&done.has(key))return;
    depth.set(key,Math.max(depth.get(key)||0,level));
    active.add(key);for(const edge of outgoing(nodes.get(key)!))visit(edge.to,level+1);active.delete(key);done.add(key);
  }
  // Bounded graph (40 nodes). Traverse each vertex once for cycle/reachability;
  // use separate iterative layering to avoid combinatorial DAG path traversal.
  const visited=new Set<string>();
  function scan(key:string){
    if(active.has(key)){cycle=true;return}
    if(visited.has(key)||!nodes.has(key))return;
    visited.add(key);active.add(key);for(const e of outgoing(nodes.get(key)!))scan(e.to);active.delete(key);
  }
  scan(g.entry);
  if(nodes.get(g.entry)?.type!=="start"||g.nodes.filter(n=>n.type==="start").length!==1)issues.push("Exactly one start node must match the entry.");
  if(edges.some(e=>!nodes.has(e.to)))issues.push("One or more connections need a valid target.");
  if(cycle)issues.push("Cycles are not supported.");
  if(visited.size!==g.nodes.length)issues.push("Some nodes are unreachable from the start.");
  if(!cycle)visit(g.entry,0);
  else if(nodes.has(g.entry))depth.set(g.entry,0);
  const last=Math.max(0,...depth.values())+1;
  const groups=new Map<number,WorkflowNode[]>();
  for(const n of [...g.nodes].sort((a,b)=>a.id.localeCompare(b.id))){const col=depth.get(n.id)??last;groups.set(col,[...(groups.get(col)||[]),n])}
  const pos=new Map<string,{x:number;y:number}>();
  const maxRows=Math.max(1,...Array.from(groups.values(),v=>v.length));
  for(const [col,group] of groups){group.forEach((n,i)=>pos.set(n.id,{x:20+col*236,y:20+i*98+Math.round((maxRows-group.length)*49)}))}
  return {edges,pos,width:Math.max(420,...Array.from(pos.values(),p=>p.x+200)),height:Math.max(210,...Array.from(pos.values(),p=>p.y+96)),issues};
}
function OperandEditor({label,value,disabled,onChange}:{label:string;value:Operand;disabled:boolean;onChange:(v:Operand)=>void}){
  const isField="field" in value;
  const literal="literal" in value?value.literal:null;
  const kind=literal===null?"null":typeof literal;
  return <fieldset className="workflow-operand" disabled={disabled}><legend>{label}</legend>
    <label>{label} source<select aria-label={label+" source"} value={isField?"field":"literal"} onChange={e=>onChange(e.currentTarget.value==="field"?{field:"amount"}:{literal:""})}><option value="field">Input / variable</option><option value="literal">Literal value</option></select></label>
    {isField?<label>{label} field<input aria-label={label+" field"} value={value.field} maxLength={64} onChange={e=>onChange({field:e.currentTarget.value})}/></label>:<>
      <label>{label} type<select aria-label={label+" type"} value={kind} onChange={e=>{const k=e.currentTarget.value;onChange({literal:k==="number"?0:k==="boolean"?false:k==="null"?null:""})}}><option value="string">Text</option><option value="number">Number</option><option value="boolean">Boolean</option><option value="null">Null</option></select></label>
      {kind==="string"?<label>{label} literal<input aria-label={label+" literal"} value={String(literal)} maxLength={1000} onChange={e=>onChange({literal:e.currentTarget.value})}/></label>:kind==="number"?<label>{label} literal<input aria-label={label+" literal"} type="number" step="any" value={Number(literal)} onChange={e=>{const n=e.currentTarget.valueAsNumber;if(Number.isFinite(n))onChange({literal:n})}}/></label>:kind==="boolean"?<label>{label} literal<select aria-label={label+" literal"} value={String(literal)} onChange={e=>onChange({literal:e.currentTarget.value==="true"})}><option value="true">True</option><option value="false">False</option></select></label>:null}
    </>}
  </fieldset>
}
function GraphEditor({graph:g,readOnly,trace,onChange}:Props&{graph:Graph}){
  const [selected,setSelected]=useState(g.entry),[port,setPort]=useState<"next"|"yes"|"no">("next"),marker=useId();
  const layout=topology(g),node=g.nodes.find(n=>n.id===selected)||g.nodes.find(n=>n.id===g.entry)||g.nodes[0],steps=new Map(trace.map(t=>[t.node,t]));
  const patch=(n:WorkflowNode)=>onChange({...g,nodes:g.nodes.map(x=>x.id===n.id?n:x)});
  const nodeEdges=node?outgoing(node):[],edge=nodeEdges.find(e=>e.port===port)||nodeEdges[0];
  function connect(n:WorkflowNode,p:Edge["port"],to:string):WorkflowNode{
    if(n.type==="branch"&&(p==="yes"||p==="no"))return {...n,[p]:to};
    if((n.type==="start"||n.type==="assign")&&p==="next")return {...n,next:to};
    return n;
  }
  function insert(kind:"assign"|"branch"|"finish"){
    if(!node||!edge||readOnly||g.nodes.length>=40)return;
    let i=1,key=kind+i;while(g.nodes.some(n=>n.id===key)){key=kind+(++i)}
    const fresh:WorkflowNode=kind==="assign"?{id:key,type:kind,key:"value"+i,value:{literal:null},next:edge.to}:kind==="branch"?{id:key,type:kind,left:{field:"amount"},op:"gte",right:{literal:0},yes:edge.to,no:edge.to}:{id:key,type:kind,output:[]};
    onChange({...g,nodes:[...g.nodes.map(n=>n.id===node.id?connect(n,edge.port,key):n),fresh]});setSelected(key);setPort("next")
  }
  function remove(){
    if(!node||node.type==="start"||readOnly||!window.confirm("Remove this draft node? Review any connections before saving."))return;
    const replacement=node.type==="assign"?node.next:node.type==="branch"&&node.yes===node.no?node.yes:null;
    onChange({...g,nodes:g.nodes.filter(n=>n.id!==node.id).map(n=>outgoing(n).reduce((current,e)=>e.to===node.id&&replacement&&replacement!==node.id?connect(current,e.port,replacement):current,n))});setSelected(g.entry);setPort("next")
  }
  return <div className="workflow-visual">
    <div className="workflow-tools"><div><h2>Workflow graph</h2><p>{g.nodes.length} of 40 nodes · {readOnly?"Read-only":"Select a node to edit its properties and connections."}</p></div><div className="toolbar">
      <button type="button" disabled={readOnly||!edge||g.nodes.length>=40} onClick={()=>insert("assign")}>Insert assignment</button>
      <button type="button" disabled={readOnly||!edge||g.nodes.length>=40} onClick={()=>insert("branch")}>Insert decision</button>
      <button type="button" disabled={readOnly||!edge||g.nodes.length>=40} onClick={()=>insert("finish")}>Insert finish</button>
    </div></div>
    <div className="workflow-graph-layout"><div className="workflow-canvas" aria-label="Workflow graph canvas"><div className="workflow-plane" style={{width:layout.width,height:layout.height}}>
      <svg className="workflow-edges" width={layout.width} height={layout.height} aria-hidden="true"><defs><marker id={marker} markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0 L8 4 L0 8 Z" fill="currentColor"/></marker></defs>
      {layout.edges.map(e=>{const a=layout.pos.get(e.from),b=layout.pos.get(e.to);if(!a||!b)return null;const x=a.x+180,y=a.y+(e.port==="yes"?22:e.port==="no"?49:35),tx=b.x,ty=b.y+35,mid=Math.max(x+25,(x+tx)/2),highlight=steps.get(e.from)?.next===e.to&&(e.port==="next"||steps.get(e.from)?.outcome===e.port);return <path key={e.from+e.port} d={'M '+x+' '+y+' C '+mid+' '+y+', '+(tx-35)+' '+ty+', '+tx+' '+ty} className={highlight?"workflow-edge executed":"workflow-edge"} markerEnd={'url(#'+marker+')'}/>})}
      </svg>
      {g.nodes.map(n=>{const p=layout.pos.get(n.id)!;return <button type="button" key={n.id} aria-label={"Workflow node: "+n.id} aria-pressed={node?.id===n.id} onClick={()=>{setSelected(n.id);setPort("next")}} className={"workflow-graph-node "+(node?.id===n.id?"selected ":"")+(steps.has(n.id)?"executed":"")} data-kind={n.type} style={{left:p.x,top:p.y}}><span>{labels[n.type]}{steps.has(n.id)?" · "+steps.get(n.id)!.outcome:""}</span><strong>{n.id}</strong><small>{outgoing(n).map(e=>e.port+" → "+e.to).join(" · ")||"Output"}</small></button>})}
    </div></div>
    <section className="workflow-inspector panel"><h3>Node properties</h3>
      <label>Workflow name<input value={g.name} maxLength={100} disabled={readOnly} onChange={e=>onChange({...g,name:e.currentTarget.value})}/></label>
      {node&&<><p><strong>{node.id}</strong> · {labels[node.type]}</p>
      {node.type==="assign"&&<><label>Variable name<input value={node.key} maxLength={64} disabled={readOnly} onChange={e=>patch({...node,key:e.currentTarget.value})}/></label><OperandEditor label="Assigned value" value={node.value} disabled={readOnly} onChange={value=>patch({...node,value})}/></>}
      {node.type==="branch"&&<><OperandEditor label="Left operand" value={node.left} disabled={readOnly} onChange={left=>patch({...node,left})}/><label>Comparison<select aria-label="Comparison" value={node.op} disabled={readOnly} onChange={e=>patch({...node,op:e.currentTarget.value})}>{ops.map(([v,l])=><option value={v} key={v}>{l}</option>)}</select></label><OperandEditor label="Right operand" value={node.right} disabled={readOnly} onChange={right=>patch({...node,right})}/></>}
      {node.type==="finish"&&<fieldset className="workflow-operand" disabled={readOnly}><legend>Output fields</legend>
        {node.output.map((field,i)=><div className="workflow-output-row" key={i}><label>Output field {i+1}<input value={field} maxLength={64} onChange={e=>patch({...node,output:node.output.map((v,j)=>i===j?e.currentTarget.value:v)})}/></label><button type="button" aria-label={"Remove output field "+(i+1)} onClick={()=>patch({...node,output:node.output.filter((_,j)=>i!==j)})}>Remove</button></div>)}
        <button type="button" disabled={node.output.length>=32} onClick={()=>{let i=1;while(node.output.includes("value"+i))i++;patch({...node,output:[...node.output,"value"+i]})}}>Add output field</button>
      </fieldset>}
      {nodeEdges.map(e=><label key={e.port}>{e.port==="next"?"Next node":e.port==="yes"?"True branch":"False branch"}<select aria-label={e.port==="next"?"Next node":e.port==="yes"?"True branch":"False branch"} value={e.to} disabled={readOnly} onChange={ev=>patch(connect(node,e.port,ev.currentTarget.value))}>{!g.nodes.some(n=>n.id===e.to)&&<option value={e.to}>Missing target: {e.to||"(empty)"}</option>}{g.nodes.filter(n=>n.id!==node.id&&n.type!=="start").map(n=><option key={n.id} value={n.id}>{n.id}</option>)}{(e.to===node.id||e.to===g.entry)&&<option value={e.to}>{e.to} (invalid target)</option>}</select></label>)}
      {nodeEdges.length>1&&<label>Insert on branch<select aria-label="Insert on branch" disabled={readOnly} value={edge?.port} onChange={e=>setPort(e.currentTarget.value==="no"?"no":"yes")}><option value="yes">True branch</option><option value="no">False branch</option></select></label>}
      <button type="button" className="danger" disabled={readOnly||node.type==="start"} onClick={remove}>Remove node</button></>}
    </section></div>
    <div className="workflow-graph-status" role="status">{layout.issues.length?<><strong>Graph needs review</strong><ul>{layout.issues.map(i=><li key={i}>{i}</li>)}</ul></>:<span>Connections are structurally reachable. Server validation still applies.</span>}</div>
  </div>
}
function WorkflowEditor(p:Props){return supported(p.graph)?<GraphEditor {...p} graph={p.graph}/>:<p className="muted">Visual editing is unavailable for malformed or unknown graph properties. Correct the JSON definition below; nothing has been changed.</p>}
export function mountWorkflow(host:HTMLElement,initial:Props){
  const root=createRoot(host),update=(p:Props)=>root.render(<WorkflowEditor {...p}/>);update(initial);return {update,dispose:()=>root.unmount()}
}
