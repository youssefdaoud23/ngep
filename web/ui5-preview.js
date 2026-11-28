/* Independently implemented render-only bridge. No source scripts or API calls. */
sap.ui.define(["sap/m/App","sap/m/Page","sap/m/VBox","sap/m/Input","sap/m/TextArea","sap/m/CheckBox","sap/m/DatePicker","sap/m/Text","sap/m/Title","sap/m/Label"],function(App,Page,VBox,Input,TextArea,CheckBox,DatePicker,Text,Title,Label){
  "use strict";
  const status=document.querySelector("#ui5-status"),types={VBox,Input,TextArea,CheckBox,DatePicker,Text,Title,Label},idPattern=/^legacy-[a-f0-9]{24}$/;
  const allowed={VBox:[],Input:["placeholder","type","required","value"],TextArea:["placeholder","required","value"],CheckBox:["text","required","selected"],DatePicker:["required","value"],Text:["text"],Title:["text"],Label:["text","required","labelFor"]};
  let view=null;
  const str=(value,max)=>typeof value==="string"&&value.length<=max&&!/[{}\u0000]/.test(value);
  function validate(model){
    if(!model||model.format!=="ngep-ui5-preview-v1"||!Array.isArray(model.pages)||!model.pages.length||model.pages.length>20)throw Error("Invalid model");
    let total=0;const ids=new Set(),refs=[];
    function id(v){if(typeof v!=="string"||!idPattern.test(v)||ids.has(v))throw Error("Invalid ID");ids.add(v)}
    function node(n,depth){
      if(!n||depth>4||++total>160||!Object.hasOwn(types,n.kind)||!n.props||Array.isArray(n.props)||!Array.isArray(n.children))throw Error("Invalid control");
      id(n.id);const keys=Object.keys(n.props);if(keys.some(k=>!allowed[n.kind].includes(k)))throw Error("Invalid property");
      for(const [key,value] of Object.entries(n.props)){
        if(key==="required"||key==="selected"){if(typeof value!=="boolean")throw Error("Invalid boolean")}
        else if(key==="labelFor"){if(!idPattern.test(value))throw Error("Invalid association");refs.push(value)}
        else if(key==="type"){if(!["Text","Number","Email","Url"].includes(value))throw Error("Invalid input type")}
        else if(!str(value,key==="text"?2000:160))throw Error("Invalid literal");
        if((key==="value"&&value!=="")||(key==="selected"&&value!==false))throw Error("Initial values not supported");
      }
      if(n.kind!=="VBox"&&n.children.length)throw Error("Invalid nesting");
      for(const ch of n.children)node(ch,depth+1);
    }
    for(const p of model.pages){if(!p||!str(p.title,100)||!Array.isArray(p.nodes))throw Error("Invalid page");id(p.id);for(const n of p.nodes)node(n,1)}
    if(refs.some(r=>!ids.has(r)))throw Error("Unknown label association");
  }
  function control(n){
    const settings={};
    // Every property is known and literal. Never pass arbitrary settings,
    // event names, binding objects, HTML or model URLs to UI5.
    for(const key of allowed[n.kind])if(Object.hasOwn(n.props,key))settings[key]=n.props[key];
    if(n.kind==="VBox")settings.items=n.children.map(control);
    const ctor=types[n.kind];
    // Some UI5 control versions do not have a required property.
    if(Object.hasOwn(settings,"required")&&!ctor.getMetadata().hasProperty("required"))delete settings.required;
    return new ctor(n.id,settings);
  }
  function render(model,index){
    validate(model);
    if(!Number.isInteger(index)||index<0||index>=model.pages.length)throw Error("Invalid page index");
    if(view){view.destroy();view=null}
    const p=model.pages[index],page=new Page(p.id,{title:p.title,content:p.nodes.map(control)});
    view=new App({pages:[page]});view.placeAt("ui5-content");status.textContent="";
  }
  // Browser origin of this document's URL, not its sandboxed security origin.
  const parentOrigin=new URL(window.location.href).origin;
  window.addEventListener("message",event=>{
    if(event.source!==window.parent||event.origin!==parentOrigin)return;
    const msg=event.data;
    if(!msg||msg.type!=="ngep-ui5-render"||typeof msg.nonce!=="string"||!/^[a-f0-9]{32}$/.test(msg.nonce))return;
    try{render(msg.model,msg.index);window.parent.postMessage({type:"ngep-ui5-result",nonce:msg.nonce,status:"rendered"},parentOrigin)}
    catch(e){status.textContent="Preview could not render this validated subset.";window.parent.postMessage({type:"ngep-ui5-result",nonce:msg.nonce,status:"error"},parentOrigin)}
  });
  if(window.parent!==window)window.parent.postMessage({type:"ngep-ui5-ready"},parentOrigin);
});
