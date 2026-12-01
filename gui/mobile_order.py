"""QR 주문 화면과 서버가 공유하는 메뉴 표현. 결제는 시연용 즉시 승인이다."""
from __future__ import annotations

import html
import json
from pathlib import Path

from domain.options import available_options

MENU_IMAGES = Path(__file__).resolve().parent / "assets" / "menu"


def image_for(menu_id: str) -> Path | None:
    if len(menu_id) != 4 or not menu_id.startswith("M") or not menu_id[1:].isdigit():
        return None
    return next((p for p in sorted(MENU_IMAGES.glob(f"{menu_id}_*")) if p.suffix.lower() in {".png", ".jpg", ".jpeg"}), None)


def menu_payload(menu: dict) -> list[dict]:
    result = []
    for item in menu.values():
        result.append({
            "id": item["id"], "name": item["name"], "category": item["category"],
            "price": item["price"], "stock": max(0, item.get("stock", 0)),
            "sold_out": bool(item.get("sold_out") or item.get("stock", 0) <= 0),
            "allergens": item.get("allergens", []), "options": available_options(item),
            "image": f'/menu-image/{item["id"]}' if image_for(item["id"]) else "",
        })
    return result


def order_page(token: str, member_name: str = "") -> str:
    """키오스크의 메뉴 데이터와 규칙을 쓰는 휴대폰 세로형 화면."""
    greeting = f"{html.escape(member_name)}님" if member_name else "손님"
    return PAGE.replace("__TOKEN__", json.dumps(token)).replace("__GREETING__", greeting)


PAGE = r'''<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#3d220f"><title>모바일 주문 · COFFEE & SPOON</title>
<style>
:root{--brown:#3d220f;--caramel:#b77942;--cream:#f8f1e9;--paper:#fffdf9;--line:#e6d9c9;--muted:#756557;--red:#ad3f32}
*{box-sizing:border-box}body{margin:0;background:var(--cream);color:var(--brown);font:16px/1.45 "Noto Sans KR","Malgun Gothic",sans-serif}
button,input{font:inherit}button{cursor:pointer}button:disabled{opacity:.48;cursor:not-allowed}
.app{max-width:600px;margin:auto;min-height:100dvh;background:var(--paper);padding-bottom:112px}
header{position:sticky;top:0;z-index:5;background:var(--paper);border-bottom:1px solid var(--line);padding:18px 18px 12px}
.brand{font-family:Georgia,serif;font-weight:700;letter-spacing:.08em;font-size:18px}.hello{font-size:13px;color:var(--muted);margin-top:4px}
.lead{padding:22px 18px 10px}.lead h1{font-size:29px;line-height:1.18;margin:0 0 8px}.lead p{color:var(--muted);margin:0;font-size:14px}
.categories{display:flex;gap:8px;overflow:auto;padding:14px 18px 17px;scrollbar-width:none}.categories::-webkit-scrollbar{display:none}
.chip{white-space:nowrap;border:1px solid var(--line);background:#fff;border-radius:999px;padding:9px 16px;min-height:44px;color:var(--brown);font-weight:700}.chip.active{background:var(--brown);color:#fff;border-color:var(--brown)}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;padding:0 18px 22px}.item{min-width:0;border:1px solid var(--line);border-radius:18px;overflow:hidden;background:#fff;text-align:left;padding:0;box-shadow:0 3px 12px #3d220f0b}.item img{display:block;width:100%;aspect-ratio:1.25;object-fit:cover;background:#efe6d9}.item .fallback{height:auto;aspect-ratio:1.25;display:grid;place-items:center;background:#efe6d9;font-size:44px}.item .body{padding:12px}.item .name{font-weight:800;font-size:16px;min-height:46px;word-break:keep-all}.item .price{font-weight:800;margin-top:5px}.item .sold{color:var(--red);font-size:13px}.item:disabled{filter:grayscale(1)}
.bottom{position:fixed;bottom:0;left:50%;transform:translateX(-50%);width:min(100%,600px);z-index:8;padding:12px 18px calc(12px + env(safe-area-inset-bottom));background:#fff;border-top:1px solid var(--line)}
.primary{width:100%;min-height:54px;border:0;border-radius:14px;background:var(--brown);color:white;font-weight:800;font-size:17px}.secondary{min-height:48px;border:1px solid var(--line);border-radius:12px;background:#fff;color:var(--brown);font-weight:700;padding:0 16px}
.panel{position:fixed;inset:0;z-index:12;background:#3d220f77;display:flex;align-items:flex-end;justify-content:center}.sheet{width:min(100%,600px);max-height:92dvh;overflow:auto;background:var(--paper);border-radius:24px 24px 0 0;padding:20px 18px calc(22px + env(safe-area-inset-bottom))}.sheet h2{margin:0 0 6px;font-size:23px}.hint{font-size:13px;color:var(--muted)}
.row{display:flex;align-items:center;justify-content:space-between;gap:12px}.close{border:0;background:#f0e8dc;border-radius:50%;width:44px;height:44px;font-size:25px}.group{margin:22px 0}.group h3{font-size:15px;margin:0 0 9px}.choices{display:flex;flex-wrap:wrap;gap:8px}.choice{border:1px solid var(--line);background:#fff;border-radius:10px;min-height:44px;padding:8px 15px;font-weight:700}.choice.active{border-color:var(--brown);background:#f4e6d4}.qty{display:flex;align-items:center;gap:15px}.qty button{width:44px;height:44px;border:1px solid var(--line);border-radius:10px;background:#fff;font-size:21px}.qty strong{min-width:24px;text-align:center}
.cartline{border-bottom:1px solid var(--line);padding:15px 0}.cartline strong{font-size:16px}.cartline small{display:block;color:var(--muted);margin:4px 0}.cartline .row{margin-top:8px}.total{border-top:2px solid var(--brown);padding:17px 0;font-size:20px;font-weight:800}.inline{display:flex;gap:8px}.inline .secondary{flex:1}.note{background:#f4e9db;padding:11px 13px;border-radius:12px;font-size:13px;color:var(--muted)}
.error{margin:10px 18px;padding:12px;border-radius:12px;background:#fff0eb;color:var(--red);font-weight:700}.done{padding:44px 22px;text-align:center}.done .check{display:inline-grid;place-items:center;width:76px;height:76px;border-radius:50%;background:#e8f3e5;color:#2f7b43;font-size:42px}.done h1{font-size:29px}.done .number{font-size:42px;font-weight:900;margin:14px 0}.done p{color:var(--muted)}[hidden]{display:none!important}
@media(max-width:350px){.grid{gap:8px;padding:0 12px}.item .body{padding:9px}.lead{padding-left:12px}.categories{padding-left:12px}}
</style></head><body><div class="app"><header><div class="brand">COFFEE &amp; SPOON</div><div class="hello">__GREETING__ · QR 모바일 주문</div></header>
<main id="shop"><div class="lead"><h1>오늘의 한 잔을<br>골라 보세요</h1><p>메뉴를 누르면 옵션을 선택할 수 있어요.</p></div><nav class="categories" id="categories" aria-label="메뉴 분류"></nav><div id="error" class="error" role="alert" hidden></div><section class="grid" id="grid" aria-label="메뉴"></section></main>
<section id="done" class="done" hidden><div class="check">✓</div><h1>주문이 접수됐어요</h1><p>카드 결제는 진행되지 않았습니다.</p><div class="number" id="order-number"></div><p id="order-total"></p><p>주문번호를 확인하고 음료를 받아 주세요.</p><button class="secondary" id="again">새 주문하기</button></section>
<div id="bottom" class="bottom"><button id="open-cart" class="primary">장바구니 보기 · 0원</button></div></div>
<div id="option-panel" class="panel" hidden><div class="sheet"><div class="row"><h2 id="option-title"></h2><button class="close" id="option-close" aria-label="닫기">×</button></div><div id="option-fields"></div><div class="row group"><h3>수량</h3><div class="qty"><button id="option-minus" aria-label="수량 줄이기">−</button><strong id="option-qty">1</strong><button id="option-plus" aria-label="수량 늘리기">+</button></div></div><button class="primary" id="add">담기</button></div></div>
<div id="cart-panel" class="panel" hidden><div class="sheet"><div class="row"><h2>장바구니</h2><button class="close" id="cart-close" aria-label="닫기">×</button></div><div id="cart-lines"></div><div class="row total"><span>합계</span><span id="cart-total">0원</span></div><div class="group"><h3>이용 방법</h3><div class="inline"><button class="choice active" id="takeout" type="button">포장</button><button class="choice" id="dinein" type="button">매장</button></div></div><p class="note">버튼을 누르면 주문이 접수됩니다. 카드 결제는 진행되지 않습니다.</p><button class="primary" id="pay">주문 접수하기</button></div></div>
<script>
const TOKEN=__TOKEN__, $=id=>document.getElementById(id), won=n=>Math.round(n).toLocaleString('ko-KR')+'원';
let menu=[], category='커피', cart=[], selected=null, choice={}, qty=1, takeout=true, paying=false;
function showError(message){$('error').textContent=message;$('error').hidden=!message;window.scrollTo({top:0,behavior:'smooth'})}
function unit(item,opt){return item.price+(opt.size==='L'?1000:0)+(opt.extras||[]).length*500}
function lineKey(id,opt){return JSON.stringify([id,opt.temperature||'',opt.size||'',...(opt.extras||[]).slice().sort()])}
function total(){return cart.reduce((n,row)=>n+unit(row.item,row.options)*row.quantity,0)}
function refreshBottom(){const n=cart.reduce((a,b)=>a+b.quantity,0);$('open-cart').textContent=`장바구니 ${n}개 · ${won(total())}`}
function renderCategories(){let cats=[...new Set(menu.map(x=>x.category))];let nav=$('categories');nav.replaceChildren();for(const c of cats){let b=document.createElement('button');b.className='chip'+(c===category?' active':'');b.textContent=c;b.onclick=()=>{category=c;renderCategories();renderMenu()};nav.append(b)}}
function renderMenu(){let grid=$('grid');grid.replaceChildren();for(const item of menu.filter(x=>x.category===category)){let b=document.createElement('button');b.className='item';b.disabled=item.sold_out;b.onclick=()=>openOptions(item);if(item.image){let img=document.createElement('img');img.src=item.image;img.alt='';img.loading='lazy';b.append(img)}else{let fb=document.createElement('div');fb.className='fallback';fb.textContent='☕';b.append(fb)}let body=document.createElement('div');body.className='body';let name=document.createElement('div');name.className='name';name.textContent=item.name;let price=document.createElement('div');price.className='price';price.textContent=won(item.price);body.append(name,price);if(item.sold_out){let sold=document.createElement('div');sold.className='sold';sold.textContent='품절';body.append(sold)}b.append(body);grid.append(b)}}
function openOptions(item){selected=item;qty=1;choice={temperature:item.options.temperatures[0]||'',size:item.options.sizes[0]||'',extras:[]};$('option-title').textContent=item.name;renderOptions();$('option-panel').hidden=false}
function buttons(title,values,current,onSelect){let group=document.createElement('div');group.className='group';let h=document.createElement('h3');h.textContent=title;let box=document.createElement('div');box.className='choices';for(let val of values){let b=document.createElement('button');b.className='choice'+(current(val)?' active':'');b.textContent=val==='shot'?'샷 추가 +500원':val==='syrup'?'시럽 추가 +500원':val==='L'?'L +1,000원':val;b.onclick=()=>{onSelect(val);renderOptions()};box.append(b)}group.append(h,box);return group}
function renderOptions(){let fields=$('option-fields');fields.replaceChildren();let rules=selected.options;if(rules.temperatures.length)fields.append(buttons('온도',rules.temperatures,v=>choice.temperature===v,v=>choice.temperature=v));if(rules.sizes.length)fields.append(buttons('사이즈',rules.sizes,v=>choice.size===v,v=>choice.size=v));if(rules.extras.length)fields.append(buttons('추가 옵션',rules.extras,v=>choice.extras.includes(v),v=>{choice.extras=choice.extras.includes(v)?choice.extras.filter(x=>x!==v):[...choice.extras,v]}));$('option-qty').textContent=qty;$('add').textContent=`${won(unit(selected,choice)*qty)} 담기`}
function closeOptions(){$('option-panel').hidden=true}
function add(){let opt=selected.options.temperatures.length?{temperature:choice.temperature,size:choice.size,extras:choice.extras.slice().sort()}:{};let key=lineKey(selected.id,opt);let found=cart.find(x=>x.key===key);if(found){if(found.quantity+qty>10){showError('같은 메뉴는 최대 10개까지 담을 수 있어요');return}found.quantity+=qty}else cart.push({key,item:selected,options:opt,quantity:qty});closeOptions();refreshBottom();showError('')}
function renderCart(){let box=$('cart-lines');box.replaceChildren();if(!cart.length){let p=document.createElement('p');p.className='hint';p.textContent='담은 메뉴가 없어요.';box.append(p)}for(let row of cart){let div=document.createElement('div');div.className='cartline';let name=document.createElement('strong');name.textContent=row.item.name;let opt=document.createElement('small');opt.textContent=[row.options.temperature,row.options.size,...(row.options.extras||[]).map(v=>v==='shot'?'샷 추가':'시럽 추가')].filter(Boolean).join(' / ');let line=document.createElement('div');line.className='row';let controls=document.createElement('div');controls.className='qty';let minus=document.createElement('button');minus.textContent='−';minus.setAttribute('aria-label','수량 줄이기');minus.onclick=()=>{row.quantity--;if(!row.quantity)cart=cart.filter(x=>x!==row);renderCart();refreshBottom()};let count=document.createElement('strong');count.textContent=row.quantity;let plus=document.createElement('button');plus.textContent='+';plus.setAttribute('aria-label','수량 늘리기');plus.onclick=()=>{if(row.quantity<10)row.quantity++;renderCart();refreshBottom()};controls.append(minus,count,plus);let price=document.createElement('strong');price.textContent=won(unit(row.item,row.options)*row.quantity);line.append(controls,price);div.append(name,opt,line);box.append(div)}$('cart-total').textContent=won(total());$('pay').disabled=!cart.length||paying}
function closeCart(){$('cart-panel').hidden=true}
async function pay(){if(paying||!cart.length)return;paying=true;$('pay').disabled=true;$('pay').textContent='주문을 접수하는 중…';try{let response=await fetch('/api/mobile-order',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:TOKEN,takeout,items:cart.map(x=>({menu_id:x.item.id,options:x.options,quantity:x.quantity}))})});let data=await response.json();if(!response.ok)throw Error(data.error||'주문을 접수하지 못했어요');closeCart();$('shop').hidden=true;$('bottom').hidden=true;$('done').hidden=false;$('order-number').textContent=data.order_id;$('order-total').textContent=`주문 금액 ${won(data.total)}`;window.scrollTo(0,0)}catch(e){closeCart();showError(e.message)}finally{paying=false;$('pay').textContent='주문 접수하기';renderCart()}}
$('option-close').onclick=closeOptions;$('option-minus').onclick=()=>{qty=Math.max(1,qty-1);renderOptions()};$('option-plus').onclick=()=>{qty=Math.min(10,qty+1);renderOptions()};$('add').onclick=add;
$('open-cart').onclick=()=>{renderCart();$('cart-panel').hidden=false};$('cart-close').onclick=closeCart;$('pay').onclick=pay;
$('takeout').onclick=()=>{takeout=true;$('takeout').classList.add('active');$('dinein').classList.remove('active')};$('dinein').onclick=()=>{takeout=false;$('dinein').classList.add('active');$('takeout').classList.remove('active')};$('again').onclick=()=>location.href='/order';
fetch('/api/menu').then(r=>{if(!r.ok)throw Error('메뉴를 불러오지 못했어요');return r.json()}).then(data=>{menu=data.menu;if(!menu.some(x=>x.category===category))category=menu[0]?.category||'';renderCategories();renderMenu()}).catch(e=>showError(e.message));refreshBottom();
</script></body></html>'''
