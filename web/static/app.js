"use strict";
const $ = id => document.getElementById(id);
let profile = null, busy = false, pending = false, pollRunning = false, revision = 0;
const SpeechRecognitionAPI = window.SpeechRecognition || window.webkitSpeechRecognition;
const synth = window.speechSynthesis;
let activeRecognition = null, recognitionTimer = null, contactTarget = null;
const money = n => "₹" + Number(n || 0).toLocaleString("en-IN", {minimumFractionDigits:2,maximumFractionDigits:2});
const el = (tag, text, cls) => {
  const n = document.createElement(tag);
  if (text !== undefined) n.textContent = String(text);
  if (cls) n.className = cls;
  return n;
};
const allergenList = ["peanut","tree_nut","dairy","egg","gluten","soy","shellfish"];
for (const a of allergenList) {
  const label = el("label");
  const input = document.createElement("input"); input.type="checkbox"; input.value=a;
  label.append(input, document.createTextNode(" "+a.replaceAll("_"," "))); $("allergens").append(label);
}
async function request(path, options={}) {
  const response = await fetch(path, options);
  if (!response.ok) {
    const data = await response.json().catch(()=>({}));
    throw new Error(typeof data.detail === "string" ? data.detail : "Request failed ("+response.status+")");
  }
  return response;
}
function scroll() { $("messages").scrollTop = $("messages").scrollHeight; }
function message(role, text) {
  $("messages").querySelector(".welcome")?.remove();
  $("messages").append(el("div",text,"message "+role));
  scroll();
}
function setupProfile(p) {
  profile=p;
  const box=$("profileSummary"); box.replaceChildren();
  box.append(el("strong",p.city),el("div","Budget: "+money(p.budget)));
  box.append(el("span",({veg:"Vegetarian",nonveg:"Non-vegetarian",jain:"Jain",eggetarian:"Eggetarian"})[p.diet]||p.diet,"tag"));
  const labels=el("div", p.allergens.length?"Excluding":"No listed allergens","small muted"); box.append(labels);
  for(const a of p.allergens) box.append(el("span",a.replaceAll("_"," "),"tag"));
  $("city").value=p.city; $("diet").value=p.diet; $("budget").value=p.budget;
  $("allergens").querySelectorAll("input").forEach(input=>input.checked=p.allergens.includes(input.value));
}
function controls() {
  $("send").disabled=busy||!profile;
  $("message").disabled=busy||!profile;
  $("profileButton").disabled=busy;
  for(const b of document.querySelectorAll(".suggestion,.option,#preview,#clear,#yes,#no,#cancelOrder")) b.disabled=busy||!profile||b.dataset.expired==="1";
  $("confirmation").hidden=!pending;
  $("mic").disabled=busy||!profile||!SpeechRecognitionAPI;
  $("wakeMode").disabled=busy||!profile||!SpeechRecognitionAPI||Boolean(activeRecognition);
  $("speakReplies").disabled=!synth||!window.SpeechSynthesisUtterance;
  document.querySelectorAll(".contact-button").forEach(b=>b.disabled=busy||b.dataset.unavailable==="1");
}
function setPending(value){pending=Boolean(value);controls();}
function setBusy(value){busy=value;controls();if(!busy)$("message").focus();}
function resetTrace(){$("tools").replaceChildren(el("div","No recorded commerce tools yet.","muted small"));}
function toolEvent(e) {
  const box=$("tools");
  if(box.firstElementChild?.classList.contains("muted")) box.replaceChildren();
  let row = [...box.children].reverse().find(x=>x.dataset.name===e.name && x.dataset.status==="running");
  if(!row||e.status==="running"){
    row=el("div",undefined,"tool-row");
    row.dataset.name=e.name;
    row.append(el("code",e.name),el("span","","tool-status"));box.append(row);
  }
  row.dataset.status=e.status;
  row.lastChild.textContent=({running:"Running",done:"Done",error:"Failed"})[e.status]||e.status;
  row.lastChild.className="tool-status"+(e.status==="error"?" error":"");
}
function options(data) {
  if(!Array.isArray(data)||!data.length||!data.every(x=>x.dish_id&&x.dish_name))return;
  const box=el("div",undefined,"options");
  data.slice(0,5).forEach((d,i)=>{
    const button=el("button",undefined,"option");
    const info=el("span",d.dish_name);
    info.append(el("small",d.restaurant_name+" · "+d.eta_minutes+" min"));
    button.append(info,el("strong",money(d.total)));
    button.type="button";button.addEventListener("click",()=>send(String(i+1)));
    box.append(button);
  });$("messages").append(box);controls();scroll();
}
function renderState(s) {
  const c=s.cart||{}, items=c.items||[];
  const cart=$("cart");cart.replaceChildren();
  cart.className=items.length?"":"empty";
  if(!items.length)cart.textContent="Your cart is empty.";
  items.forEach(item=>{
    const row=el("div",undefined,"cart-row"); const label=el("div",item.name);
    label.append(el("small",item.quantity+" × "+money(item.price)));
    row.append(label,el("strong",money(item.subtotal)));cart.append(row);
  });
  $("cartCount").textContent=items.reduce((a,i)=>a+Number(i.quantity),0);
  $("total").textContent=money(c.total);
  $("budgetNote").textContent=profile?"Budget "+money(c.budget??profile.budget)+(c.within_budget===false?" · Over budget":""):"";
  setPending(s.confirmation_pending);
  renderContacts(s.contacts||[],s.order);
  const tr=$("tracking");tr.replaceChildren();
  if(!s.order){tr.className="empty";tr.textContent="Your latest simulated order appears here.";return;}
  const o=s.order, tracking=o.live_tracking||{}, partner=o.delivery_partner;
  tr.className="";
  tr.append(el("div",o.order_id,"order-code"),el("div",o.status.replaceAll("_"," "),"status"));
  const progress=Number(tracking.delivery_progress_percentage);
  if(tracking.tracking_available && Number.isFinite(progress)){
    const bar=el("div",undefined,"progress"),fill=document.createElement("div");
    const pct=Math.min(100,Math.max(0,progress));fill.style.width=pct+"%";bar.append(fill);tr.append(bar);
    tr.append(el("div",Math.round(pct)+"% · "+(tracking.remaining_distance_km??"—")+" km remaining","small muted"));
  }
  if(o.estimated_remaining_seconds!==undefined && !["DELIVERED","CANCELLED"].includes(o.status)){
    tr.append(el("p","Demo time remaining: "+o.estimated_remaining_seconds+"s","small muted"));
  }
  if(partner)tr.append(el("div",partner.name+" · "+partner.vehicle_type+" · "+partner.delivery_status,"partner"));
  if(o.delivery?.delivery_address)tr.append(el("p",o.delivery.delivery_address,"small muted"));
  if(["PLACED","ACCEPTED","PREPARING"].includes(o.status)){
    const cancel=el("button","Cancel order","secondary");cancel.id="cancelOrder";cancel.onclick=()=>send("cancel order "+o.order_id);tr.append(cancel);
  }
  controls();
}
async function refresh(){
  if(!profile||busy||pollRunning)return;
  pollRunning=true;const version=revision;
  try{const state=await(await request("/api/state")).json();if(version===revision&&!busy)renderState(state);}
  catch(e){if(version===revision)$("budgetNote").textContent="Refresh unavailable: "+e.message;}
  finally{pollRunning=false;}
}
async function send(text){
  text=wakeCommand(text).command;if(!text||busy)return;
  if(!profile){$("profileDialog").showModal();return;}
  stopVoice(true);stopReading();
  revision++;setBusy(true);$("message").value="";
  document.querySelectorAll(".option").forEach(b=>{b.dataset.expired="1";b.disabled=true;});
  message("user",text);resetTrace();$("phase").hidden=false;$("phase").textContent="Genie is working…";
  let finished=false;
  try {
    const r=await request("/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({message:text})});
    const reader=r.body.getReader(), decoder=new TextDecoder();let buf="";
    function event(e){
      if(e.type==="phase")$("phase").textContent=e.message;
      else if(e.type==="tool")toolEvent(e);
      else if(e.type==="reply"){message("assistant",e.message);options(e.data);setPending(e.confirmation_pending);readReply(e.message);finished=true;}
      else if(e.type==="state")renderState(e);
      else if(e.type==="notice"||e.type==="error"){message("error",e.message);finished=true;}
    }
    while(true){const{value,done}=await reader.read();if(done)break;buf+=decoder.decode(value,{stream:true});let i;while((i=buf.indexOf("\n"))!==-1){const line=buf.slice(0,i);buf=buf.slice(i+1);if(line.trim())event(JSON.parse(line));}}
    buf+=decoder.decode();if(buf.trim())event(JSON.parse(buf));
    if(!finished)throw new Error("Connection ended before the reply.");
  } catch(e){message("error",e.message+" Refresh the cart before retrying an order.");}
  finally{$("phase").hidden=true;setBusy(false);refresh();}
}
// Voice input is always a draft. The user reviews it and presses Send.
// This also protects both confirmation steps from speech recognition errors.
// Optional wake phrase. Keep the accepted command separate from the name.
function wakeCommand(text){
  const value=String(text).trim();
  const match=value.match(/^(?:hey|hi|hello)[,\s]+(?:genie|jeannie|jenny|geni|jini)(?=[\s,.!?:;]|$)[\s,.!?:;]*/i);
  return {matched:Boolean(match),command:match?value.slice(match[0].length).trim():value};
}
function normalizeVoice(text){
  text=wakeCommand(text).command;
  const words={one:"1",two:"2",three:"3",four:"4",five:"5"};
  const clean=text.trim().replace(/[.!?]+$/,"");
  const m=clean.match(/^(?:(?:option|choose|select)\s+)?(one|two|three|four|five|[1-5])$/i);
  if(m)return words[m[1].toLowerCase()]||m[1];
  if(/^(yes|no|confirm)$/i.test(clean))return clean.toLowerCase();
  return text.trim();
}
function micState(on){
  $("mic").setAttribute("aria-pressed",String(on));
  $("mic").title=on?"Stop dictation":"Dictate your message";
  $("mic").setAttribute("aria-label",$("mic").title);
  controls();
}
function stopVoice(discard=false){
  if(!activeRecognition)return;
  const r=activeRecognition;
  if(discard){
    activeRecognition=null;
    clearTimeout(recognitionTimer);
    micState(false);
    try{r.abort();}catch(_){}
    $("voiceStatus").textContent="Click the microphone and say: Hey Genie, order something spicy.";
  }else{try{r.stop();}catch(_){}}
}
function startVoice(){
  if(!SpeechRecognitionAPI||busy||!profile)return;
  if(activeRecognition){stopVoice();return;}
  stopReading();
  const r=new SpeechRecognitionAPI();
  activeRecognition=r;
  const draft=$("message").value.trim();
  const wakeMode=$("wakeMode").checked;
  let armed=false, accepted=false, hadError=false;
  r.lang="en-IN";r.continuous=wakeMode;r.interimResults=false;r.maxAlternatives=1;
  micState(true);
  $("voiceStatus").textContent="Requesting microphone access…";
  r.onstart=()=>{if(activeRecognition===r)$("voiceStatus").textContent=wakeMode?"Listening for Hey Genie…":"Listening… say Hey Genie, then your command.";};
  r.onresult=event=>{
    if(activeRecognition!==r||busy||accepted)return;
    const text=Array.from(event.results).slice(event.resultIndex||0).filter(x=>x.isFinal).map(x=>x[0].transcript).join(" ").trim();
    if(!text)return;
    const wake=wakeCommand(text);
    if(wakeMode&&!armed&&!wake.matched){
      $("voiceStatus").textContent="Waiting for Hey Genie. Try saying the name followed by your request.";
      return;
    }
    if(wake.matched){armed=true;}
    const command=normalizeVoice(wake.command);
    if(!command){
      $("voiceStatus").textContent=wakeMode?"Genie is listening. What would you like to order?":"Say Hey Genie followed by your request in one sentence.";
      return;
    }
    accepted=true;
    $("message").value=(draft?draft+" ":"")+command;
    $("voiceStatus").textContent="Genie heard you. Review the command, then press Send.";
    $("message").focus();
    // Stop capture when a command is accepted. No automatic order or approval.
    try{r.stop();}catch(_){}
  };
  r.onerror=event=>{
    if(activeRecognition!==r)return;
    hadError=true;
    const errors={"not-allowed":"Microphone permission denied. Allow access in your browser or type instead.",
      "no-speech":"No speech detected. Try again or type.",
      "network":"Speech service unavailable. Check your connection or type.",
      "audio-capture":"No microphone found. Connect one or type."};
    $("voiceStatus").textContent=errors[event.error]||"Voice input unavailable. You can still type.";
  };
  r.onend=()=>{
    if(activeRecognition!==r)return;
    activeRecognition=null;clearTimeout(recognitionTimer);micState(false);
    if(!accepted && !hadError && (wakeMode||$("voiceStatus").textContent.startsWith("Listening")||$("voiceStatus").textContent.startsWith("Requesting")))
      $("voiceStatus").textContent="Listening ended. Click the microphone to try again or type.";
  };
  try{r.start();recognitionTimer=setTimeout(()=>{if(activeRecognition===r)stopVoice();},wakeMode?30000:20000);}
  catch(_){activeRecognition=null;micState(false);$("voiceStatus").textContent="Could not start microphone. Try typing instead.";}
}
function stopReading(){if(synth)synth.cancel();$("stopSpeech").hidden=true;}
function readReply(text){
  if(!$("speakReplies").checked||!synth||!window.SpeechSynthesisUtterance)return;
  stopReading();
  const speech=new SpeechSynthesisUtterance(text);
  speech.lang="en-IN";speech.rate=.96;
  const voice=synth.getVoices().find(v=>v.lang==="en-IN");
  if(voice)speech.voice=voice;
  $("stopSpeech").hidden=false;
  speech.onend=speech.onerror=()=>{$("stopSpeech").hidden=true;};
  try{synth.speak(speech);}catch(_){$("stopSpeech").hidden=true;}
}
$("mic").addEventListener("click",startVoice);
$("stopSpeech").addEventListener("click",stopReading);
$("speakReplies").addEventListener("change",()=>{if(!$("speakReplies").checked)stopReading();});
if(!SpeechRecognitionAPI)$("voiceStatus").textContent="Voice input is unavailable in this browser. You can still type.";
$("wakeMode").addEventListener("change",()=>{
  $("voiceStatus").textContent=$("wakeMode").checked
    ?"Wake phrase mode enabled. Click the microphone, then say Hey Genie and your request."
    :"Click the microphone and speak your command with or without Hey Genie.";
});
window.addEventListener("pagehide",()=>{stopVoice(true);stopReading();});

function renderContacts(contacts,order){
  const box=$("orderContacts");box.replaceChildren();
  box.className=order?"":"empty";
  if(!order){box.textContent="Restaurant and delivery partner contacts will appear here after ordering.";return;}
  for(const c of contacts){
    const card=el("div",undefined,"contact-card");
    card.append(el("div",c.role==="restaurant"?"Restaurant":"Delivery partner","contact-role"),
      el("strong",c.name),el("div",c.id+(c.city?" · "+c.city:""),"small muted"),
      el("div","Demo reference: "+c.demo_email,"small muted"),
      el("div","Phone: not supplied in dataset","small muted"));
    if(c.vehicle_type)card.append(el("div",c.vehicle_type+(c.rating?" · Rating "+c.rating:""),"small muted"));
    const b=el("button",c.available?"Contact (demo)":"Contact ended","secondary contact-button");
    b.dataset.unavailable=c.available?"0":"1";b.disabled=busy||!c.available;
    b.onclick=()=>openContact(c,order.order_id);
    card.append(b);box.append(card);
  }
  if(!contacts.some(c=>c.role==="restaurant"))box.append(el("p","Restaurant contact not available.","small muted"));
  if(!contacts.some(c=>c.role==="delivery_partner"))box.append(el("p","Delivery partner not yet assigned.","small muted"));
}
function openContact(c,orderId){
  contactTarget={role:c.role,order_id:orderId};
  $("contactTitle").textContent="Contact "+c.name;
  $("contactDetails").textContent=c.id+" · "+c.demo_email;
  $("contactMessage").value="";
  $("contactFeedback").textContent="";
  $("contactDialog").showModal();
}
$("contactClose").onclick=()=>$("contactDialog").close();
$("contactForm").addEventListener("submit",async e=>{
  e.preventDefault();if(!contactTarget)return;
  const target={...contactTarget};
  const text=$("contactMessage").value.trim();
  if(!text)return;
  $("contactSend").disabled=true;$("contactFeedback").textContent="Checking the simulated order status…";
  try{
    const result=await(await request("/api/contact",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({...target,message:text})})).json();
    $("contactFeedback").textContent="Simulated response: "+result.reply+"\nNo real message was sent.";
  }catch(e){$("contactFeedback").textContent=e.message;}
  finally{$("contactSend").disabled=false;}
});

$("chatForm").addEventListener("submit",e=>{e.preventDefault();send($("message").value);});
$("message").addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();send(e.target.value);}});
document.querySelectorAll(".suggestion").forEach(b=>b.onclick=()=>send(b.dataset.message));
$("preview").onclick=()=>send("preview my order again");$("clear").onclick=()=>send("clear my cart");
$("yes").onclick=()=>send("yes");$("no").onclick=()=>send("no");
$("profileButton").onclick=()=>{stopVoice(true);stopReading();$("closeProfile").hidden=!profile;$("profileDialog").showModal();};
$("closeProfile").onclick=()=>$("profileDialog").close();
$("profileDialog").addEventListener("cancel",e=>{if(!profile)e.preventDefault();});
$("profileForm").addEventListener("submit",async e=>{
  e.preventDefault();$("start").disabled=true;$("profileError").textContent="";
  try{
    const payload={city:$("city").value,diet:$("diet").value,budget:Number($("budget").value),
      allergens:[...$("allergens").querySelectorAll("input:checked")].map(x=>x.value)};
    const data=await(await request("/api/session",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)})).json();
    revision++;renderContacts([],null);setupProfile(data.profile);$("messages").replaceChildren();
    message("assistant","Hi! I'm Genie. Tell me what you'd like to eat in "+profile.city+".");
    pending=false;resetTrace();$("profileDialog").close();controls();refresh();
  }catch(e){$("profileError").textContent=e.message;}
  finally{$("start").disabled=false;}
});
(async()=>{controls();try{const s=await(await request("/api/session")).json();setupProfile(s.profile);
 if(s.history.length){$("messages").replaceChildren();for(const h of s.history)message(h.role==="user"?"user":"assistant",h.content);}
 setPending(s.confirmation_pending);refresh();
}catch(e){$("profileDialog").showModal();}controls();})();
setInterval(refresh,5000);
