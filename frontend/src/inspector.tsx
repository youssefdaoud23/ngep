import {createRoot} from "react-dom/client";
import {useState} from "react";

type Field={key:string;label:string;kind:"text"|"textarea"|"checkbox"|"select";value:string|boolean;max?:number;options?:readonly (readonly [string,string])[]};
type Props={id:string;type:string;fields:readonly Field[];onChange:(id:string,key:string,value:string|boolean)=>void};
function Inspector({id,type,fields,onChange}:Props){
  const [copyStatus,setCopyStatus]=useState("Copy ID");
  return <div data-inspector-engine="react" className="inspector-fields">
    <div className="inspector-identity"><span className="inspector-type">{type}</span><code title={id}>{id}</code><button type="button" onClick={async()=>{try{await navigator.clipboard.writeText(id);setCopyStatus("Copied")}catch{setCopyStatus("Unavailable")}}} aria-label="Copy component ID">{copyStatus}</button></div>
    {fields.map(f=><label key={f.key} className={f.kind==="checkbox"?"inspector-check":""}>
      {f.kind==="checkbox"?<><input type="checkbox" checked={Boolean(f.value)} onChange={e=>onChange(id,f.key,e.currentTarget.checked)}/>{f.label}</>:<>{f.label}{f.kind==="select"?<select aria-label={f.label} value={String(f.value)} onChange={e=>onChange(id,f.key,e.currentTarget.value)}>{f.options?.map(([value,label])=><option key={value} value={value}>{label}</option>)}</select>:f.kind==="textarea"?<textarea value={String(f.value)} maxLength={f.max} rows={4} onChange={e=>onChange(id,f.key,e.currentTarget.value)}/>:<input value={String(f.value)} maxLength={f.max} onChange={e=>onChange(id,f.key,e.currentTarget.value)}/>}</>}
    </label>)}
  </div>
}
export function mountInspector(host:HTMLElement,initial:Props){
  const root=createRoot(host),update=(p:Props)=>root.render(<Inspector key={p.id} {...p}/>);update(initial);return {update,dispose:()=>root.unmount()}
}
