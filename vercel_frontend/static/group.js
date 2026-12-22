"use strict";
const $=id=>document.getElementById(id), code=location.hash.slice(1);
const money=n=>"₹"+Number(n).toFixed(2);
let active=true,busy=false,menuVersion=0;
function node(tag,text,cls){const e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;return e;}
async function req(path,body){
  const r=await fetch("/api/group/"+path,{method:body?"POST":"GET",headers:{"X-Group-Code":code,...(body?{"Content-Type":"application/json"}:{})},...(body?{body:JSON.stringify(body)}:{})});
  if(!r.ok){const d=await r.json().catch(()=>({}));if(r.status===404&&path==="state"){active=false;$("content").hidden=true;}throw new Error(typeof d.detail==="string"?d.detail:"Request failed ("+r.status+")");}
  return r.json();
}
function render(s){
  $("profile").textContent=s.profile.city+" · "+s.profile.diet+" · Excluded allergens: "+(s.profile.allergens.join(", ")||"None listed")+" · "+(s.budget===null?"No selected budget":"Budget "+money(s.budget));
  $("cart").replaceChildren();
  for(const i of s.cart.items)$("cart").append(node("p",i.name+" × "+i.quantity+" — "+money(i.subtotal)));
  if(!s.cart.items.length)$("cart").append(node("p","Cart is empty."));
  $("total").textContent="Total: "+money(s.cart.total);
}
async function refresh(){if(!active||busy)return;busy=true;try{render(await req("state"));}catch(e){$("status").textContent=e.message;}finally{busy=false;}}
async function loadMenu(){
  const version=++menuVersion,rid=$("restaurant").value;
  $("menu").replaceChildren(node("p","Loading compatible menu…"));
  try{
    const r=await req("restaurants/"+rid);if(version!==menuVersion)return;
    $("menu").replaceChildren();
    for(const d of r.dishes){
      const card=node("div","","group-card"),info=node("div",""),button=node("button","Add +");
      info.append(node("strong",d.name),node("p",money(d.price)+" · "+d.veg_type),node("small","Listed allergens: "+(d.allergens.join(", ")||"None")));
      button.onclick=async()=>{
        if(busy||!active)return;busy=true;button.disabled=true;
        try{render(await req("add",{dish_id:d.id}));$("status").textContent="Added "+d.name+" to the shared cart.";}
        catch(e){$("status").textContent=e.message;}finally{busy=false;button.disabled=false;}
      };
      card.append(info,button);$("menu").append(card);
    }
    if(!r.dishes.length)$("menu").append(node("p","No compatible dishes."));
  }catch(e){if(version===menuVersion)$("menu").replaceChildren(node("p",e.message));}
}
$("refresh").onclick=refresh;
$("restaurant").onchange=loadMenu;
(async()=>{
  if(!/^[A-Za-z0-9_-]{43}$/.test(code)){$("status").textContent="Open a valid invite link from your host.";active=false;return;}
  try{
    render(await req("state"));$("content").hidden=false;
    const rs=await req("restaurants");$("restaurant").replaceChildren();
    for(const r of rs){const opt=node("option",r.name+" · "+r.cuisine);opt.value=r.id;$("restaurant").append(opt);}
    if(rs.length)await loadMenu();else $("menu").textContent="No compatible restaurants.";
  }catch(e){$("status").textContent=e.message;}
})();
setInterval(()=>{if(!document.hidden)refresh();},5000);
