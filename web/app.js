"use strict";
const $=id=>document.getElementById(id),video=$("video"),canvas=$("capture"),ctx=canvas.getContext("2d");
const token=document.querySelector('meta[name="dwcre-token"]').content;
let stream=null,running=false,busy=false,timer=null,generation=0,reference=null;
let statusBusy=false;
const pct=x=>Number.isFinite(x)?(x*100).toFixed(1)+"%":"—";
async function api(action,body=null){
 const res=await fetch("/api",{method:"POST",headers:{"X-DWCRE-Token":token,"X-DWCRE-Action":action},body});
 const data=await res.json();if(!res.ok)throw Error(data.error||"Request failed");return data;
}
function draw(data){
 const level=["LOW","MEDIUM","HIGH","UNKNOWN"].includes(data.level)?data.level:"UNKNOWN";
 $("risk").textContent=level;$("risk").className="risk "+level;
 for(const k of ["coverage","score","mean","pred","quality"])$(k).textContent=pct(data[k]);
 $("coveragebar").style.width=(Number.isFinite(data.coverage)?Math.min(100,data.coverage*100):0)+"%";
 $("scorebar").style.width=(Number.isFinite(data.score)?Math.min(100,data.score*100):0)+"%";
 $("latency").textContent=Number.isFinite(data.latency_ms)?data.latency_ms.toFixed(0)+" ms":"—";
 $("serial").textContent=data.serial_status||$("serial").textContent;
 $("cal").textContent=Number.isFinite(data.reference)?data.reference.toFixed(1):"Not locked";
 $("reasons").replaceChildren(...(data.reasons||[]).map(s=>{let li=document.createElement("li");li.textContent=s;return li;}));
 if(data.overlay){$("overlay").src=data.overlay;$("overlay").hidden=false;video.hidden=true;}
}
function unknown(reason,serial=null){
 draw({level:"UNKNOWN",reasons:[reason],reference,serial_status:serial});
}
async function cameras(){
 const select=$("device"),previous=select.value;
 const devices=await navigator.mediaDevices.enumerateDevices();
 select.replaceChildren(new Option("Default camera",""));
 for(const d of devices.filter(d=>d.kind==="videoinput"))select.add(new Option(d.label||"Camera "+select.length,d.deviceId));
 if([...select.options].some(o=>o.value===previous))select.value=previous;
}
async function stop(){
 generation++;running=false;clearInterval(timer);
 if(stream)stream.getTracks().forEach(t=>t.stop());
 stream=null;video.srcObject=null;video.hidden=false;
 $("overlay").hidden=true;$("placeholder").hidden=false;$("connection").textContent="Camera off";
 $("start").disabled=false;$("stop").disabled=true;$("reference").disabled=true;
 // An in-flight frame might complete after stop; await its finish before clearing.
 while(busy)await new Promise(r=>setTimeout(r,30));
 try{let result=await api("stop");unknown("Camera stopped",result.serial_status);}catch(e){unknown(e.message);}
}
async function start(){
 $("start").disabled=true;let g=++generation;
 try{
   if(!navigator.mediaDevices?.getUserMedia)throw Error("Use Chrome/Edge at the local dashboard URL");
   let d=$("device").value;
   stream=await navigator.mediaDevices.getUserMedia({audio:false,video:d?{deviceId:{exact:d}}:{width:{ideal:640},height:{ideal:480}}});
   if(g!==generation){stream.getTracks().forEach(t=>t.stop());return;}
   video.srcObject=stream;video.hidden=false;await video.play();await cameras();
   await api("reset");reference=null;
   running=true;$("connection").textContent="Camera live";$("placeholder").hidden=true;
   $("stop").disabled=false;$("reference").disabled=false;
   stream.getVideoTracks().forEach(t=>t.addEventListener("ended",stop,{once:true}));
   timer=setInterval(frame,160);frame();
 }catch(e){await stop();unknown("Camera error: "+e.message);}
}
async function frame(){
 if(!running||busy||video.readyState<2||!video.videoWidth)return;
 busy=true;const g=generation;
 try{
   canvas.width=320;canvas.height=Math.max(48,Math.round(320*video.videoHeight/video.videoWidth));
   ctx.drawImage(video,0,0,canvas.width,canvas.height);
   const blob=await new Promise(resolve=>canvas.toBlob(resolve,"image/jpeg",.83));
   const data=await api("frame",blob);
   if(running&&g===generation){reference=data.reference;draw(data);}
 }catch(e){unknown("Frame processing: "+e.message);}finally{busy=false;}
}
$("start").onclick=start;$("stop").onclick=stop;
$("reference").onclick=async()=>{try{let d=await api("reference");reference=d.reference;$("cal").textContent=reference.toFixed(1);unknown(d.message);}catch(e){unknown(e.message);}};
$("reset").onclick=async()=>{try{let d=await api("reset");reference=null;unknown("Reference cleared",d.serial_status);}catch(e){unknown(e.message);}};


// Report the USB/simulation state independently of camera frames.
async function pollSerial(){
 if(statusBusy||busy)return;
 statusBusy=true;
 try{
   const d=await api("status");
   $("serial").textContent=(d.serial_status||"UNVERIFIED")+(d.serial_port?" · "+d.serial_port:"");
 }catch(e){$("serial").textContent="Server unavailable";}
 finally{statusBusy=false;}
}
pollSerial();
setInterval(pollSerial,1000);
