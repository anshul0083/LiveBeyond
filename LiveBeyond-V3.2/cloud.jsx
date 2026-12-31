import {createRoot} from "react-dom/client";
import Page from "./app/page";
const queue = [];
let active;
const send = (type, data) => window.parent.postMessage({isStreamlitMessage:true,type:"streamlit:"+type,...data},location.origin);
function next() {
  if (active || !queue.length) return;
  active = queue.shift();
  const {id,path,body} = active;
  send("setComponentValue",{value:{id,path,body},dataType:"json"});
}
window.cloudRequest=(path,body)=>new Promise((resolve,reject)=>{
  queue.push({id:crypto.randomUUID(),path,body,resolve,reject});
  next();
});
let started=false;
window.addEventListener("message", e=>{
  if(e.source!==parent || e.origin!==location.origin || e.data.type!=="streamlit:render")return;
  const {reply,height}=e.data.args;
  send("setFrameHeight",{height});
  if(!started){
    started=true;
    createRoot(document.getElementById("root")).render(<><div style={{textAlign:"center",padding:"6px",fontSize:13,color:"#07584d",background:"#e5f5ef"}}>V3.2 demo · Rule-based planning · Simulated prices · Saved trips are temporary</div><Page/></>);
  }
  if(active && reply?.id===active.id){
    if(reply.error)active.reject(Error(reply.error));
    else active.resolve(reply.result);
    active=null;
    next();
  }
});
send("componentReady",{apiVersion:1});
