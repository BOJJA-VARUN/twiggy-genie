"use strict";
const $ = id => document.getElementById(id);
let manualMode=false, cartItems=[], restaurantRecords=[], menuRecords=[], selectedRestaurant=null, cuisineFilter="All", browseVersion=0;
let customer=null, guestNext=null;
let groupActive=false, groupCode=null;
let orderActive=false, refreshQueued=false, cartSignature=null;
const menuCache=new Map(), MENU_TTL=30000;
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
    const detail=Array.isArray(data.detail)?data.detail.map(e=>(e.loc||[]).join(".")+": "+e.msg).join("; "):data.detail;
    const error=new Error(typeof detail==="string"?detail:"Request failed ("+response.status+")");error.status=response.status;throw error;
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
  orderActive=false;renderGroup(null);cartSignature=null;menuCache.clear();
  const box=$("profileSummary"); box.replaceChildren();
  box.append(el("strong",p.city),el("div",p.budget_enabled===false?"Budget: Not set":"Budget: "+money(p.budget)));
  box.append(el("span",({veg:"Vegetarian",nonveg:"Non-vegetarian",jain:"Jain",eggetarian:"Eggetarian"})[p.diet]||p.diet,"tag diet-"+(p.diet==="nonveg"?"nonveg":p.diet==="eggetarian"?"egg":"veg")));
  const labels=el("div", p.allergens.length?"Excluding":"No listed allergens","small muted"); box.append(labels);
  for(const a of p.allergens) box.append(el("span",a.replaceAll("_"," "),"tag"));
  $("city").value=p.city; $("diet").value=p.diet; $("budget").value=p.budget_enabled===false?"":p.budget; $("budgetSettings").open=p.budget_enabled!==false;
  $("allergens").querySelectorAll("input").forEach(input=>input.checked=p.allergens.includes(input.value));
  $("browseCity").textContent=p.city+" · "+p.diet+(p.budget_enabled===false?" · Nearby restaurants":" · Budget "+money(p.budget)); loadRestaurants(); loadSuggestions(p);
}
function controls() {
  $("send").disabled=busy||!profile;
  $("message").disabled=busy||!profile;
  $("profileButton").disabled=busy;
  for(const b of document.querySelectorAll(".suggestion,.option,#preview,#clear,#yes,#no,#cancelOrder")) b.disabled=busy||!profile||b.dataset.expired==="1";
  $("confirmation").hidden=!pending;
  document.querySelectorAll(".browse-action,.qty-button,#checkoutYes,#checkoutNo").forEach(b=>b.disabled=busy||!profile);
  $("preview").disabled=busy||!profile||!cartItems.length||groupActive;
  $("groupStart").disabled=busy||!profile||pending;
  $("groupClose").disabled=busy||!profile;
  $("clear").disabled=busy||!profile||!cartItems.length;

  $("mic").disabled=busy||!profile||!SpeechRecognitionAPI;
  $("wakeMode").disabled=busy||!profile||!SpeechRecognitionAPI||Boolean(activeRecognition);
  $("speakReplies").disabled=!synth||!window.SpeechSynthesisUtterance;
  document.querySelectorAll(".contact-button").forEach(b=>b.disabled=busy||b.dataset.unavailable==="1");
}
function setPending(value){pending=Boolean(value);controls();}
function setBusy(value){busy=value;controls();if(!busy && $("workspace").classList.contains("genie-mode"))$("message").focus();}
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
  if("group" in s)renderGroup(s.group);
  const c=s.cart||{}, items=c.items||[];
  manualMode=Boolean(s.manual_mode); cartItems=items;
  const signature=JSON.stringify([manualMode,items]);
  const cartChanged=signature!==cartSignature;cartSignature=signature;
  orderActive=Boolean(s.order && ["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY"].includes(s.order.status));
  if("customer" in s)renderCustomer(s.customer);
  if(s.browse_trace){resetTrace();s.browse_trace.forEach(toolEvent);}
  const cart=$("cart");cart.replaceChildren();
  cart.className=items.length?"":"empty";
  if(!items.length)cart.textContent="Your cart is empty.";
  items.forEach(item=>{
    const row=el("div",undefined,"cart-row"); const label=el("div",item.name);
    label.append(el("small",item.quantity+" × "+money(item.price)));
    row.append(label,el("strong",money(item.subtotal)));
    if(manualMode){label.append(quantityControl(item.dish_id,item.quantity));}
    cart.append(row);
  });
  $("cartCount").textContent=items.reduce((a,i)=>a+Number(i.quantity),0);
  $("navCount").textContent=$("cartCount").textContent;
  $("total").textContent=money(c.total);
  if(cartChanged && selectedRestaurant && menuRecords.length) renderMenu();
  $("budgetNote").textContent=profile?(profile.budget_enabled===false?"No budget filter":"Budget "+money(c.budget??profile.budget))+(c.within_budget===false?" · Over order limit":""):"";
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
  if(s.order_customer){
    const c=s.order_customer;
    tr.append(el("div","Deliver to "+c.name+" · ••••••"+c.phone.slice(-4),"partner"),el("p",c.address+" · "+c.city,"small muted"),el("p","Demo receipt address; route is approximate.","small muted"));
  }else if(o.delivery?.delivery_address)tr.append(el("p",o.delivery.delivery_address,"small muted"));
  if(["PLACED","ACCEPTED","PREPARING"].includes(o.status)){
    const cancel=el("button","Cancel order","secondary");cancel.id="cancelOrder";cancel.onclick=()=>send("cancel order "+o.order_id);tr.append(cancel);
  }
  controls();
}
async function refresh(){
  if(!profile||busy)return;
  if(pollRunning){refreshQueued=true;return;}
  pollRunning=true;const version=revision;
  try{const state=await(await request("/api/state")).json();if(version===revision&&!busy)renderState(state);}
  catch(e){if(version===revision)$("budgetNote").textContent="Refresh unavailable: "+e.message;}
  finally{pollRunning=false;if(refreshQueued){refreshQueued=false;refresh();}}
}
async function send(text){
  text=wakeCommand(text).command;if(!text||busy)return;
  if(!profile){$("profileDialog").showModal();return;}
  if(groupActive){showMode("genie");message("assistant","Close group sharing in your cart before chatting with Genie.");return;}
  if(manualMode){message("assistant","Complete or clear your Browse cart before using Genie chat. Your cart is unchanged.");return;}
  showMode("genie");
  if(pending&&!customer&&/^(yes|confirm|place (my |the )?order|proceed|sure)\b/i.test(text)){openGuest("genie");return;}
  stopVoice(true);stopReading();
  revision++;setBusy(true);$("message").value="";
  document.querySelectorAll(".option").forEach(b=>{b.dataset.expired="1";b.disabled=true;});
  message("user",text);resetTrace();$("phase").hidden=false;$("phase").textContent="Genie is working…";
  let finished=false,stateReceived=false;
  try {
    const r=await request("/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({message:text})});
    const reader=r.body.getReader(), decoder=new TextDecoder();let buf="";
    function event(e){
      if(e.type==="phase")$("phase").textContent=e.message;
      else if(e.type==="tool")toolEvent(e);
      else if(e.type==="reply"){message("assistant",e.message);options(e.data);setPending(e.confirmation_pending);readReply(e.message);finished=true;}
      else if(e.type==="state"){renderState(e);stateReceived=true;}
      else if(e.type==="notice"||e.type==="error"){message("error",e.message);finished=true;}
    }
    while(true){const{value,done}=await reader.read();if(done)break;buf+=decoder.decode(value,{stream:true});let i;while((i=buf.indexOf("\n"))!==-1){const line=buf.slice(0,i);buf=buf.slice(i+1);if(line.trim())event(JSON.parse(line));}}
    buf+=decoder.decode();if(buf.trim())event(JSON.parse(buf));
    if(!finished)throw new Error("Connection ended before the reply.");
  } catch(e){message("error",e.message+" Refresh the cart before retrying an order.");if(e.status===428)openGuest("genie");}
  finally{$("phase").hidden=true;setBusy(false);if(!stateReceived)refresh();}
}
// Voice input is always a draft. The user reviews it and presses Send.
// This also protects both confirmation steps from speech recognition errors.
// Optional wake phrase. Keep the accepted command separate from the name.
function wakeCommand(text){
  const value=String(text).trim();
  const match=value.match(/^(?:(?:hey|hi|hello)[,\s]+(?:genie|jeannie|jenny|geni|jini)|(?:हे|हाय)\s+(?:जीनी|जिनी)|(?:హే|హాయ్)\s+(?:జీనీ|జిని|జీని))(?=[\s,.!?:;]|$)[\s,.!?:;]*/i);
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
  r.lang=$("voiceLanguage").value;r.continuous=wakeMode;r.interimResults=false;r.maxAlternatives=1;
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
  speech.lang=/[\u0c00-\u0c7f]/.test(text)?"te-IN":"en-IN";speech.rate=.96;
  const voices=synth.getVoices();
  const voice=voices.find(v=>v.lang.toLowerCase()===speech.lang.toLowerCase())||voices.find(v=>v.lang.toLowerCase().startsWith(speech.lang.slice(0,2)));
  if(speech.lang==="te-IN"&&!voice){$("voiceStatus").textContent="Telugu speech voice is not available on this device. Read the reply in the chat.";return;}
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
$("preview").onclick=()=>manualMode?manualPreview():send("preview my order again");$("clear").onclick=()=>clearBrowse();
$("yes").onclick=()=>send("yes");$("no").onclick=()=>send("no");
$("profileButton").onclick=()=>{stopVoice(true);stopReading();$("closeProfile").hidden=!profile;$("profileDialog").showModal();};
$("closeProfile").onclick=()=>$("profileDialog").close();
$("profileDialog").addEventListener("cancel",e=>{if(!profile)e.preventDefault();});
$("profileForm").addEventListener("submit",async e=>{
  e.preventDefault();$("start").disabled=true;$("profileError").textContent="";
  try{
    const payload={city:$("city").value,diet:$("diet").value,budget:$("budget").value.trim()===""?100000:Number($("budget").value),
      allergens:[...$("allergens").querySelectorAll("input:checked")].map(x=>x.value)};
    const data=await(await request("/api/session",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)})).json();
    revision++;manualMode=false;cartItems=[];renderCustomer(null);renderContacts([],null);setupProfile(data.profile);$("messages").replaceChildren();
    message("assistant","Hi! I'm Genie. Tell me what you'd like to eat in "+profile.city+".");
    pending=false;resetTrace();$("profileDialog").close();controls();refresh();
  }catch(e){$("profileError").textContent=e.message;}
  finally{$("start").disabled=false;}
});
(async()=>{controls();try{const s=await(await request("/api/session")).json();setupProfile(s.profile);renderCustomer(s.customer||null);
 if(s.history.length){$("messages").replaceChildren();for(const h of s.history)message(h.role==="user"?"user":"assistant",h.content);}
 renderGroup(s.group);setPending(s.confirmation_pending);refresh();
}catch(e){$("profileDialog").showModal();}controls();})();
setInterval(()=>{if((orderActive||groupActive)&&!document.hidden&&!busy&&!pollRunning)refresh();},5000);
document.addEventListener("visibilitychange",()=>{if(!document.hidden&&(orderActive||groupActive))refresh();});

// Restaurant-first screens use real catalog data (not generated dish prices).
const cuisineArt={"Biryani":"biryani","South Indian":"south","North Indian":"north","Chinese":"chinese","Street Food":"street","Desserts":"dessert","Healthy":"healthy","Seafood":"seafood"};
function showMode(mode){
  $("workspace").className=mode==="genie"?"genie-mode":"browse-mode";
  $("browseTab").classList.toggle("active",mode==="browse");
  $("genieTab").classList.toggle("active",mode==="genie");
  $("cartTab").classList.toggle("active",mode==="cart");
  if(mode==="cart")$("cartPanel").scrollIntoView({behavior:"smooth",block:"start"});
  else window.scrollTo({top:0,behavior:"smooth"});
}
$("browseTab").onclick=()=>showMode("browse");
$("genieTab").onclick=$("heroGenie").onclick=()=>showMode("genie");
$("cartTab").onclick=()=>showMode("cart");
function photo(cuisine,cls=""){
  const pic=el("div",undefined,"food-photo "+cls);
  pic.dataset.food=cuisineArt[cuisine]||"mixed";
  pic.setAttribute("role","img");pic.setAttribute("aria-label",cuisine+" illustrative food");
  return pic;
}
async function loadRestaurants(){
  if(!profile)return;
  const ver=++browseVersion;
  selectedRestaurant=null;restaurantRecords=[];menuRecords=[];cuisineFilter="All";
  $("menuView").hidden=true;$("restaurantList").hidden=false;$("restaurantCards").replaceChildren();
  $("browseStatus").textContent="Finding available restaurants…";
  try{
    const records=await(await request("/api/browse/restaurants")).json();
    if(ver!==browseVersion)return;
    restaurantRecords=records;
    renderCuisines();renderRestaurants();
  }catch(e){if(ver===browseVersion){$("browseStatus").textContent=e.status===404?"Restaurant API unavailable (404). The backend may need redeployment.":e.message;const retry=el("button","Retry","secondary");retry.onclick=loadRestaurants;$("browseStatus").append(" ",retry);}}
}
function renderCuisines(){
  const box=$("cuisines");box.replaceChildren();
  for(const c of ["All",...new Set(restaurantRecords.map(r=>r.cuisine))]){
    const b=el("button",c,"cuisine-chip"+(c===cuisineFilter?" selected":""));
    b.onclick=()=>{cuisineFilter=c;renderCuisines();renderRestaurants();};box.append(b);
  }
}
function renderRestaurants(){
  const term=$("restaurantSearch").value.trim().toLowerCase();
  const found=restaurantRecords.filter(r=>(cuisineFilter==="All"||r.cuisine===cuisineFilter)&&
    (r.name+" "+r.cuisine).toLowerCase().includes(term));
  $("restaurantCards").replaceChildren();
  $("browseStatus").textContent=found.length?found.length+" restaurants available":"No matching restaurants. Try another cuisine or profile.";
  for(const r of found){
    const b=el("button",undefined,"restaurant-card");
    b.setAttribute("aria-label","Open "+r.name+" menu");
    const art=photo(r.cuisine,"restaurant-photo");
    if(r.estimated_delivery_minutes!=null)art.append(el("span","~ "+r.estimated_delivery_minutes+" min","eta-tag"));
    const body=el("div",undefined,"restaurant-info");
    const top=el("div",undefined,"restaurant-title");top.append(el("strong",r.name),el("span","★ "+r.rating,"rating"));
    body.append(top,el("div",r.cuisine+(r.distance_km!=null?" · "+Number(r.distance_km).toFixed(1)+" km":""),"muted"),el("div",r.minimum_price!=null?"From "+money(r.minimum_price):"View menu","restaurant-bottom"));
    b.append(art,body);b.onclick=()=>openMenu(r);$("restaurantCards").append(b);
  }
}
async function openMenu(r){
  const ver=++browseVersion;
  selectedRestaurant=r;menuRecords=[];
  $("restaurantList").hidden=true;$("menuView").hidden=false;
  $("restaurantHeading").replaceChildren(el("h2",r.name),el("p","Loading menu…","muted"));
  $("menuCards").replaceChildren();$("menuSearch").value="";
  try{
    const cached=menuCache.get(r.id);
    const m=cached&&Date.now()-cached.time<MENU_TTL?cached.data:await(await request("/api/browse/restaurants/"+encodeURIComponent(r.id))).json();
    if(ver!==browseVersion)return;
    if(!cached||m!==cached.data)menuCache.set(r.id,{data:m,time:Date.now()});
    selectedRestaurant={...r,...m.restaurant}; menuRecords=m.dishes;
    const head=$("restaurantHeading");head.replaceChildren(photo(r.cuisine,"menu-hero"));
    const info=el("div");info.append(el("h2",r.name),el("p",r.cuisine+" · ★ "+r.rating+" · "+r.city,"muted"),
      el("p",r.estimated_delivery_minutes!=null?"Delivery from approximately "+r.estimated_delivery_minutes+" min":"Estimated delivery shown at checkout","small"));
    head.append(info);renderMenu();$("menuView").scrollIntoView({behavior:"smooth"});
  }catch(e){if(ver===browseVersion)$("menuCards").append(el("p",e.message,"error"));}
}
function quantityControl(id,q){
  const bar=el("div",undefined,"quantity-control");
  const minus=el("button","−","qty-button secondary"),plus=el("button","+","qty-button secondary");
  minus.type=plus.type="button";minus.setAttribute("aria-label","Remove one "+id);plus.setAttribute("aria-label","Add one "+id);
  minus.onclick=()=>changeQuantity(id,q-1);plus.onclick=()=>changeQuantity(id,q+1);
  bar.append(minus,el("strong",q),plus);return bar;
}
function renderMenu(){
  if(!selectedRestaurant)return;
  const box=$("menuCards");box.replaceChildren();
  const term=$("menuSearch").value.toLowerCase().trim();
  const records=menuRecords.filter(d=>d.name.toLowerCase().includes(term));
  for(const d of records){
    const row=el("article",undefined,"menu-item");
    const info=el("div",undefined,"dish-info");
    info.append(el("span",d.veg_type==="nonveg"?"Non-vegetarian":d.veg_type==="egg"?"Egg":d.jain_friendly?"Jain":"Vegetarian","tag diet-"+d.veg_type),
      el("h3",d.name),el("strong",money(d.price)),el("p","★ "+d.rating+" · "+d.prep_minutes+" min prep","small muted"),
      el("p",d.allergens.length?"Listed allergens: "+d.allergens.join(", ").replaceAll("_"," "):"No listed allergens","small muted"));
    const side=el("div",undefined,"dish-side");side.append(photo(selectedRestaurant.cuisine,"dish-photo"));
    const q=cartItems.find(i=>i.dish_id===d.id)?.quantity||0;
    if(q&&manualMode)side.append(quantityControl(d.id,q));
    else{const b=el("button","Add +","browse-action");b.onclick=()=>changeQuantity(d.id,1);side.append(b);}
    row.append(info,side);box.append(row);
  }
  if(!records.length)box.append(el("p","No compatible dishes match your search.","muted"));
  controls();
}
$("restaurantSearch").oninput=renderRestaurants;$("menuSearch").oninput=renderMenu;
$("backRestaurants").onclick=()=>{browseVersion++;selectedRestaurant=null;$("menuView").hidden=true;$("restaurantList").hidden=false;renderRestaurants();};
async function browsePost(path,payload){
  const r=await request("/api/browse/"+path,{method:"POST",headers:{"Content-Type":"application/json"},body:payload===undefined?undefined:JSON.stringify(payload)});
  return r.json();
}
async function changeQuantity(id,q){
  if(busy||!profile||q<0||q>50)return;
  revision++;setBusy(true);$("cartFeedback").textContent="";
  let reconcile=false;
  try{renderState(await browsePost("cart",{dish_id:id,quantity:q}));$("cartFeedback").textContent="Cart updated.";}
  catch(e){reconcile=true;menuCache.clear();$("cartFeedback").textContent=e.message;alert(e.message);}
  finally{setBusy(false);if(reconcile)refresh();}
}
async function clearBrowse(){
  if(busy||!cartItems.length)return;
  if(!confirm("Clear all items from your cart?"))return;
  revision++;setBusy(true);
  let reconcile=false;
  try{renderState(await browsePost("clear"));document.querySelectorAll(".option").forEach(b=>b.dataset.expired="1");$("cartFeedback").textContent="Cart cleared. No order placed.";}
  catch(e){reconcile=true;$("cartFeedback").textContent=e.message;}
  finally{setBusy(false);if(reconcile)refresh();}
}
async function manualPreview(){
  if(busy)return;
  if(!customer){openGuest("manual");return;}
  setBusy(true);$("cartFeedback").textContent="";
  try{
    const p=await browsePost("preview");
    if(p.browse_trace){resetTrace();p.browse_trace.forEach(toolEvent);}
    const box=$("checkoutDetails");box.replaceChildren();
    for(const i of p.items){const row=el("div",undefined,"cart-row");row.append(el("span",i.name+" × "+i.quantity),el("strong",money(i.subtotal)));box.append(row);}
    box.append(el("h3","Total "+money(p.total)));
    if(p.delivery?.estimated_delivery_minutes!=null)box.append(el("p","Approx. "+p.delivery.estimated_delivery_minutes+" min delivery","small"));
    if(customer)box.append(el("p","Guest: "+customer.name+" · ••••••"+customer.phone.slice(-4),"small"),el("p","Demo address: "+customer.address+" · "+customer.city,"small muted"));
    $("checkoutFeedback").textContent=p.extra_confirmation_required?"This order requires two separate confirmations.":"Review the total before confirming.";
    $("checkoutYes").textContent="Confirm order";$("checkoutDialog").showModal();
  }catch(e){$("cartFeedback").textContent=e.message;}
  finally{setBusy(false);}
}
$("checkoutYes").onclick=async()=>{
  if(busy)return;
  setBusy(true);revision++;let reconcile=false;
  try{
    const r=await browsePost("confirm",{confirmed:true});
    if(r.requires_second_confirmation){$("checkoutFeedback").textContent=r.message;$("checkoutYes").textContent="Confirm again";}
    else{$("checkoutDialog").close();renderState({...r.state,browse_trace:r.browse_trace});$("cartFeedback").textContent="Order placed: "+r.order_id;showMode("cart");}
  }catch(e){reconcile=true;$("checkoutFeedback").textContent=e.message+" Close and preview again.";}
  finally{setBusy(false);if(reconcile)refresh();}
};
async function rejectCheckout(){
  if(busy)return;
  setBusy(true);
  try{await browsePost("reject");$("checkoutDialog").close();}
  catch(e){$("checkoutFeedback").textContent=e.message;}
  finally{setBusy(false);}
}
$("checkoutNo").onclick=$("checkoutClose").onclick=rejectCheckout;
$("checkoutDialog").addEventListener("cancel",e=>{e.preventDefault();rejectCheckout();});

// Demo guest checkout, no login wall and no real phone verification.
function renderCustomer(value){
  customer=value||null;
  const box=$("customerSummary");box.replaceChildren();
  if(!customer){box.textContent="Add demo contact details at checkout.";return;}
  box.append(el("strong",customer.name),el("div","Mobile: ••••••"+customer.phone.slice(-4)),el("div",customer.address+" · "+customer.city));
}
function openGuest(next=null){
  guestNext=next;stopVoice(true);stopReading();
  $("guestName").value=customer?.name||"";
  $("guestPhone").value=customer?.phone||"";
  $("guestAddress").value=customer?.address||"";
  $("guestCity").textContent="City: "+profile.city;
  $("guestFeedback").textContent="";
  if(!$("guestDialog").open)$("guestDialog").showModal();
}
$("editCustomer").onclick=()=>{if(profile&&!busy)openGuest();};
$("sampleCustomer").onclick=()=>{
  $("guestName").value="Demo Customer";
  $("guestPhone").value="0000000000";
  $("guestAddress").value="Test Home, Demo Street, "+profile.city;
};
$("closeGuest").onclick=()=>$("guestDialog").close();
$("guestForm").addEventListener("submit",async e=>{
  e.preventDefault();if(busy)return;
  $("saveGuest").disabled=true;setBusy(true);revision++;
  const next=guestNext;let saved=false;
  try{
    const payload={name:$("guestName").value.trim(),phone:$("guestPhone").value.trim(),address:$("guestAddress").value.trim()};
    const result=await(await request("/api/customer",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)})).json();
    renderCustomer(result.customer);setPending(result.confirmation_pending);
    $("guestDialog").close();saved=true;
    if(next==="genie")message("assistant","Demo customer details saved. Review your order and confirm explicitly when ready.");
  }catch(err){$("guestFeedback").textContent=err.message;}
  finally{$("saveGuest").disabled=false;setBusy(false);}
  if(saved&&next==="manual")manualPreview();
});

function renderGroup(group){
  groupActive=Boolean(group?.code);groupCode=group?.code||null;
  $("groupStart").hidden=groupActive;$("groupControls").hidden=!groupActive;
  $("groupLink").value=groupActive?location.origin+"/static/group.html#"+groupCode:"";
  $("groupHint").textContent=groupActive?"Sharing is active. Close sharing before previewing your order.":"Invite friends to add dishes to this cart. Only you can check out.";
}
async function groupAction(path){
  if(busy||!profile)return;
  revision++;setBusy(true);$("groupFeedback").textContent="";
  try{
    const data=await(await request(path,{method:"POST"})).json();
    renderGroup(data.closed?null:data);
    $("groupFeedback").textContent=data.closed?"Sharing closed. You can now check out.":"Invite created. Valid for up to 2 hours.";
  }catch(e){$("groupFeedback").textContent=e.message;}
  finally{setBusy(false);refresh();}
}
$("groupStart").onclick=()=>groupAction("/api/group/create");
$("groupClose").onclick=()=>groupAction("/api/group/close");
$("groupCopy").onclick=async()=>{
  try{await navigator.clipboard.writeText($("groupLink").value);$("groupFeedback").textContent="Link copied.";}
  catch(e){$("groupLink").select();$("groupFeedback").textContent="Copy the selected link manually.";}
};
async function loadSuggestions(p){
  $("contextBox").hidden=false;$("contextStatus").textContent="Finding meal ideas…";$("contextSuggestions").replaceChildren();
  try{
    const r=await(await request("/api/bonus/suggestions")).json();
    if(profile!==p)return;
    $("contextStatus").textContent=r.city+" · "+r.local_time+" IST"+(r.weather?" · "+r.weather.temperature_c+"°C · "+r.weather.source:" · Weather unavailable; time-based suggestions");
    for(const idea of r.suggestions){
      const b=el("button",idea.title,"secondary");b.onclick=()=>send(idea.prompt);$("contextSuggestions").append(b);
    }
  }catch(e){if(profile===p)$("contextStatus").textContent="Meal ideas temporarily unavailable.";}
}
