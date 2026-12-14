'use strict';
// ATELIER: client UI + scenario logging. Business data are stored in SQLite on local Flask server.
const $=id=>document.getElementById(id);
const page=document.body.dataset.page;
const money=n=>new Intl.NumberFormat('ru-RU').format(n||0)+' ₽';
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const uid=()=>globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2)}`;
const getList=(key,def=[])=>{try{const v=JSON.parse(localStorage.getItem(key)||'null');return Array.isArray(v)?v:def}catch{return def}};
let demoActor='anna',demoRole='Покупатель';
const cartKeyFor=()=>`atelier_lab5_cart_${demoActor}`;

const getCart=()=>getList(cartKeyFor()).filter(x=>x?.id&&x?.size&&Number.isInteger(x.quantity)&&x.quantity>0);
const saveCart=items=>{localStorage.setItem(cartKeyFor(),JSON.stringify(items));badge()};
const badge=()=>document.querySelectorAll('.cart-count').forEach(n=>n.textContent=getCart().reduce((s,x)=>s+x.quantity,0));
const sid=sessionStorage.getItem('atelier_session')||uid();sessionStorage.setItem('atelier_session',sid);
let activeScenario=sessionStorage.getItem('atelier_scenario')||'';
const roleFor={catalog:'Покупатель',product:'Покупатель',cart:'Покупатель',checkout:'Покупатель',orders:'Менеджер',order:'Менеджер',models:'Дизайнер',model:'Дизайнер',warehouse:'Склад',stock:'Склад',discounts:'Менеджер',analytics:'Менеджер',reviews:'Менеджер','my-reviews':'Покупатель'};
async function api(path,opts={}){
 const r=await fetch(path,{headers:{'Content-Type':'application/json'},...opts});const data=await r.json();if(!r.ok)throw new Error(data.error||'Ошибка сервера');return data;
}
async function post(path,data){return api(path,{method:'POST',body:JSON.stringify(data)})}
async function patch(path,data){return api(path,{method:'PATCH',body:JSON.stringify(data)})}
function toast(message){const el=$('toast');if(el){el.textContent=message;el.hidden=false;setTimeout(()=>el.hidden=true,3500)}}
function log(action,objectType='',objectId='',result='success',stepId=''){
 const rec={session_id:sid,participant_id:sessionStorage.getItem('atelier_participant')||'',role:currentRole(),scenario_id:activeScenario,step_id:stepId,action,object_type:objectType,object_id:String(objectId),result,page:location.pathname,client_time:new Date().toISOString()};
 // No user names, phones, emails, addresses, or free-text inputs are recorded.
 fetch('/api/log',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(rec),keepalive:true}).catch(()=>{});
}
// Demo accounts are synchronized with a signed Flask session. Not real authentication.
const allowedPages={
 index:['Покупатель','Менеджер','Дизайнер','Склад'],
 catalog:['Покупатель'],product:['Покупатель'],cart:['Покупатель'],checkout:['Покупатель'],
 'my-orders':['Покупатель'],orders:['Менеджер'],order:['Покупатель','Менеджер'],
 approvals:['Менеджер'],models:['Дизайнер'],model:['Дизайнер'],
 warehouse:['Склад'],stock:['Склад'],discounts:['Менеджер'],analytics:['Менеджер'],reviews:['Менеджер'],'my-reviews':['Покупатель'],
 testing:['Покупатель','Менеджер','Дизайнер','Склад']
};
function currentRole(){return demoRole}
function applyRole(){
 document.querySelectorAll('[data-roles]').forEach(node=>node.hidden=!node.dataset.roles.split(',').includes(demoRole));
 document.body.classList.add('role-ready');
 if(!allowedPages[page]?.includes(demoRole)){location.replace('/?role_restricted=1');return false}
 return true;
}
const identityPicker=$('demoIdentity');
async function initIdentity(){
 const info=await api('/api/demo/identity');demoActor=info.id;demoRole=info.role;
 sessionStorage.setItem('atelier_demo_role',demoRole);
 if(identityPicker){identityPicker.value=info.id;identityPicker.addEventListener('change',async()=>{
   const selected=identityPicker.value;
   try{const updated=await post('/api/demo/identity',{id:selected});demoActor=updated.id;demoRole=updated.role;sessionStorage.setItem('atelier_demo_role',demoRole);track('demo_role_changed','demo_account',selected);location.assign('/')}catch(err){toast(err.message)}
 })}
 applyRole();badge();
}
if(new URLSearchParams(location.search).has('role_restricted'))setTimeout(()=>toast('Эта страница недоступна для выбранной роли.'),50);
log('page_view','page',page);
document.addEventListener('click',e=>{const a=e.target.closest('a[href^="/"]');if(a){const route=a.getAttribute('href').split('?')[0];const action={'/catalog':'navigate_catalog','/orders':'navigate_orders','/my-orders':'navigate_my_orders','/approvals':'navigate_approvals','/models':'navigate_models','/model':'open_model_form','/warehouse':'navigate_warehouse','/discounts':'navigate_discounts','/reviews':'navigate_reviews','/my-reviews':'navigate_my_reviews'}[route];if(action)track(action,'page',route);else log('navigation','page',route)}});
const params=new URLSearchParams(location.search);
const scenarioDefs={
 S1:{role:'Покупатель',steps:[['Открыть каталог и найти летнее платье','navigate_catalog','M1.1',2,0,0],['Установить размер S и цену до 5000 ₽','filter_catalog','M1.2',3,0,4],['Открыть карточку модели','open_product','M2.1',2,0,0],['Добавить размер S в корзину','add_to_cart','M2.2',3,0,0],['Оформить заказ онлайн (демо)','order_created','M4.1',3,55,0]]},
 S2:{role:'Менеджер',steps:[['Открыть список заказов','navigate_orders','M3.1',2,0,0],['Открыть карточку заказа','open_order','M4.1',2,0,0],['Проверить доступность товара','check_stock','M4.2',2,0,0],['Перевести заказ в «Комплектация»','order_updated','M4.3',3,0,0],['Распечатать лист сборки','print_picking','M4.4',2,0,0]]},
 S3:{role:'Дизайнер',steps:[['Открыть список моделей','navigate_models','M5.1',2,0,0],['Открыть форму создания модели','open_model_form','M6.1',2,0,0],['Ввести название, описание, состав, цену и коллекцию','fill_model','M6.2',5,75,0],['Прикрепить эскиз и 3D (демо)','choose_files','M6.3',2,0,0],['Сохранить черновик','model_created','M6.4',2,0,0],['Отправить модель на согласование','model_submitted','M6.5',2,0,0]]},
 S4:{role:'Склад',steps:[['Открыть остатки','navigate_warehouse','M7.1',2,0,0],['Открыть карточку P001','open_stock','M8.1',2,0,0],['Сверить 10 учётных и 8 фактических штук','compare_stock','M8.2',2,0,0],['Указать 8 и причину «бой»','fill_stock','M8.3',3,4,0],['Подтвердить акт инвентаризации','stock_movement','M8.4',2,0,0]]},
 S5:{role:'Менеджер',steps:[['Открыть управление скидками','navigate_discounts','S5.1',2,0,0],['Создать VIP15 и активировать','promo_created','S5.2',3,5,0],['Применить промокод при оформлении заказа','order_created','S5.3',4,0,0]]},
 S6:{role:'Покупатель',steps:[['Открыть карточку своего заказа','open_order','S6.1',2,0,0],['Указать производственный дефект','fill_return','S6.2',2,22,0],['Отправить заявку на возврат','return_created','S6.3',2,0,0]]},
 S7:{role:'Склад',steps:[['Открыть карточку товара на складе','open_stock','S7.1',2,0,0],['Выбрать списание 5 штук брака','fill_stock','S7.2',3,2,0],['Указать причину и подтвердить акт','stock_movement','S7.3',2,22,0]]},
 S8:{role:'Менеджер',steps:[['Открыть отзывы','navigate_reviews','S8.1',2,0,0],['Проверить отзыв и покупку','review_checked','S8.2',2,0,0],['Ответить и опубликовать','review_moderated','S8.3',3,32,0]]}
};
// GOMS/KLM operator times from laboratory guide: mental 1.2s, click 0.4s, pointing 1.1s,
// hand movement 0.4s, keystroke 0.28s; for each step estimates are transparent example counts.
function goms(step){const clicks=step[3],typed=step[4],extra=step[5];return +(1.2+0.4+clicks*(1.1+0.4)+typed*0.28+extra*0.4).toFixed(2)}
function scenarioStep(action){if(!activeScenario)return '';const s=scenarioDefs[activeScenario];const ix=s?.steps.findIndex(x=>x[1]===action);return ix>=0?`${activeScenario}.${ix+1}`:''}
function track(action,type='',id='',result='success'){log(action,type,id,result,scenarioStep(action))}
let products=[];
async function loadProducts(){products=await api('/api/products');return products}
function prod(id){return products.find(p=>p.id===id)}
function labelStock(p){return `На складе: ${p.stock} шт.`}

// Catalog: multi-filter scenario S1.
async function catalog(){await loadProducts();const ids=['searchInput','categoryFilter','sizeFilter','priceFilter','colorFilter','collectionFilter','sortFilter','fabricFilter'];
 const redraw=()=>{const term=$('searchInput').value.toLowerCase().trim();let arr=products.filter(p=>(p.name.toLowerCase().includes(term)||p.id.toLowerCase().includes(term))&&($('categoryFilter').value==='all'||p.category===$('categoryFilter').value)&&($('sizeFilter').value==='all'||p.sizes.split(',').includes($('sizeFilter').value))&&(!$('priceFilter').value||p.price<=Number($('priceFilter').value))&&($('colorFilter').value==='all'||p.color===$('colorFilter').value)&&($('collectionFilter').value==='all'||p.collection===$('collectionFilter').value)&&($('fabricFilter').value==='all'||p.fabric===$('fabricFilter').value));
 const sort=$('sortFilter').value;if(sort==='asc')arr.sort((a,b)=>a.price-b.price);if(sort==='desc')arr.sort((a,b)=>b.price-a.price);if(sort==='name')arr.sort((a,b)=>a.name.localeCompare(b.name,'ru'));
 $('catalogCount').textContent=`Найдено товаров: ${arr.length}`;$('emptyMessage').hidden=arr.length!==0;
 $('catalogProducts').innerHTML=arr.map(p=>`<article class="catalog-product-card"><a href="/product?id=${p.id}"><img src="${esc(p.image)}" alt="${esc(p.name)}" loading="lazy"></a><div class="catalog-product-info"><p class="eyebrow">${esc(p.collection)}</p><h2>${esc(p.name)}</h2><p>${esc(p.sizes.replaceAll(',', ', '))} · ${esc(p.color)}</p><p class="catalog-product-price">${money(p.price)}</p><p class="description">${labelStock(p)}</p><a class="btn" href="/product?id=${p.id}">Подробнее</a></div></article>`).join('');};
 ids.forEach(id=>$(id)?.addEventListener(id==='searchInput'||id==='priceFilter'?'input':'change',()=>{redraw();track('filter_catalog','catalog',id)}));
 $('catalogProducts').addEventListener('click',e=>{const a=e.target.closest('a[href^="/product"]');if(a)track('open_product','product',new URL(a.href).searchParams.get('id'))});redraw();}

async function productPage(){await loadProducts();const p=prod(params.get('id'));if(!p){$('productDetails').innerHTML='Товар не найден';return}
 $('productDetails').innerHTML=`<div class="detail-image"><img src="${esc(p.image)}" alt="${esc(p.name)}"></div><div class="detail-info"><p class="eyebrow">${esc(p.collection)} · ${p.id}</p><h1>${esc(p.name)}</h1><p class="detail-price">${money(p.price)}</p><p class="description">${esc(p.description)}</p><p>${esc(p.fabric)} · ${esc(p.color)}</p><p>${labelStock(p)}</p><form id="buyForm" class="purchase-form"><label>Размер<select id="sizeSelect" required><option value="">Выберите размер</option>${p.sizes.split(',').map(x=>`<option>${x}</option>`).join('')}</select></label><label>Количество<input id="quantityInput" type="number" min="1" max="99" value="1" required></label><button class="btn">Добавить в корзину</button></form><p><a href="/cart">Перейти в корзину →</a></p></div>`;
 $('buyForm').addEventListener('submit',e=>{e.preventDefault();const qty=Number($('quantityInput').value),size=$('sizeSelect').value;const existing=getCart();const current=existing.find(x=>x.id===p.id&&x.size===size);const count=existing.filter(x=>x.id===p.id).reduce((a,x)=>a+x.quantity,0);
 if(!size||!Number.isInteger(qty)||qty<1||count+qty>p.stock){$('productStatus').textContent='Укажите размер и количество в пределах остатка.';track('add_to_cart','product',p.id,'error');return}
 if(current)current.quantity+=qty;else existing.push({id:p.id,size,quantity:qty});saveCart(existing);$('productStatus').textContent='Товар добавлен в корзину';track('add_to_cart','product',p.id);});}

async function showPublishedProductReviews(){
 const id=new URLSearchParams(location.search).get('id');if(!id)return;
 const host=$('productDetails');if(!host)return;
 const section=document.createElement('section');section.className='published-reviews';
 section.innerHTML='<h2>Отзывы покупателей</h2><p class="description">Загрузка отзывов...</p>';
 host.insertAdjacentElement('afterend',section);
 try{const list=await api(`/api/products/${encodeURIComponent(id)}/reviews`);
   section.innerHTML='<h2>Отзывы покупателей</h2>'+(list.length?list.map(r=>`<article class="record-card"><strong>${Number(r.rating)} ★</strong><p>${esc(r.body)}</p>${r.response?`<p><b>Ответ ATELIER:</b> ${esc(r.response)}</p>`:''}</article>`).join(''):'<p class="description">Пока нет опубликованных отзывов.</p>');
 }catch(e){section.textContent='Не удалось загрузить отзывы'}
}
async function cartPage(){await loadProducts();const redraw=()=>{let cart=getCart();$('cartItems').innerHTML=cart.length?cart.map((x,i)=>{const p=prod(x.id);return `<article class="cart-item"><img src="${esc(p?.image||'')}" alt=""><div><h3>${esc(p?.name||x.id)}</h3><p>Размер ${esc(x.size)}</p><label>Количество<input type="number" min="1" max="99" value="${x.quantity}" data-qty="${i}"></label><button class="btn btn-outline" type="button" data-remove="${i}">Удалить</button></div><strong>${money((p?.price||0)*x.quantity)}</strong></article>`}).join(''):'<p>Корзина пуста. <a href="/catalog">Перейти в каталог</a></p>';
 $('cartTotalCount').textContent=cart.reduce((s,x)=>s+x.quantity,0);$('cartTotalPrice').textContent=money(cart.reduce((s,x)=>s+(prod(x.id)?.price||0)*x.quantity,0));$('checkoutLink').style.pointerEvents=cart.length?'auto':'none';};
 $('cartItems').addEventListener('click',e=>{const b=e.target.closest('[data-remove]');if(b){const c=getCart();c.splice(Number(b.dataset.remove),1);saveCart(c);track('cart_remove','cart','item');redraw()}});
 $('cartItems').addEventListener('change',e=>{if(!e.target.matches('[data-qty]'))return;const c=getCart();const index=Number(e.target.dataset.qty),q=Number(e.target.value),p=prod(c[index]?.id);if(!Number.isInteger(q)||q<1||q>99||q>p.stock){toast('Некорректное количество');redraw();return}c[index].quantity=q;saveCart(c);track('cart_quantity','cart',p.id);redraw()});redraw();}

async function checkoutPage(){await loadProducts();const cart=getCart();$('checkoutItems').innerHTML=cart.map(x=>{const p=prod(x.id);return `<div class="checkout-item"><span>${esc(p?.name||x.id)} · ${esc(x.size)} · ${x.quantity} шт.</span><strong>${money((p?.price||0)*x.quantity)}</strong></div>`}).join('');$('checkoutTotal').textContent=money(cart.reduce((s,x)=>s+(prod(x.id)?.price||0)*x.quantity,0));
 $('checkoutForm').addEventListener('submit',async e=>{e.preventDefault();const form=e.currentTarget;const layout=form.closest('.checkout-layout');const button=form.querySelector('button[type="submit"]');const x=Object.fromEntries(new FormData(form).entries());x.items=getCart();if(button)button.disabled=true;try{const result=await post('/api/orders',x);saveCart([]);if(layout)layout.hidden=true;$('checkoutSuccess').hidden=false;$('orderSuccessText').textContent=`Заказ ${result.id} · ${money(result.total)} · ${result.payment_status}. Заказ доступен в разделе «Мои заказы», менеджер видит его в управлении заказами.`;track('order_created','order',result.id)}catch(err){$('checkoutStatus').textContent=err.message;track('order_created','order','new','error')}finally{if(button)button.disabled=false}});}

async function ordersPage(){const all=await api('/api/orders');const redraw=()=>{const q=$('orderSearch').value.toLowerCase(),st=$('orderFilter').value;const list=all.filter(x=>(x.id.toLowerCase().includes(q)||x.full_name.toLowerCase().includes(q))&&(st==='all'||x.status===st));$('ordersList').innerHTML=list.length?list.map(o=>`<article class="record-card"><div class="record-head"><h3>${esc(o.id)}</h3><span class="status-pill">${esc(o.status)}</span></div><p>Дата: ${new Date(o.created_at).toLocaleString('ru-RU')}</p><p>Клиент: ${esc(o.full_name)}</p><p>Сумма: <b>${money(o.total)}</b></p><a class="btn" href="/order?id=${encodeURIComponent(o.id)}">Открыть карточку</a></article>`).join(''):'<p>Заказов нет. Создайте заказ через каталог.</p>';};
 $('ordersList').addEventListener('click',e=>{if(e.target.closest('a'))track('open_order','order','card')});$('orderSearch').addEventListener('input',redraw);$('orderFilter').addEventListener('change',redraw);redraw();}

async function myOrdersPage(){
 const all=await api('/api/orders');
 $('ordersList').innerHTML=all.length?all.map(o=>`<article class="record-card"><div class="record-head"><h3>${esc(o.id)}</h3><span class="status-pill">${esc(o.status)}</span></div><p>${new Date(o.created_at).toLocaleString('ru-RU')} · ${money(o.total)}</p><p>Оплата: ${esc(o.payment_status)}</p><a class="btn" href="/order?id=${encodeURIComponent(o.id)}">Подробнее / возврат</a></article>`).join(''):'<p>Пока нет заказов. Оформите первую покупку через каталог.</p>';
 $('ordersList').addEventListener('click',e=>{if(e.target.closest('a'))track('open_order','order','own')});
}
async function approvalsPage(){
 let ms=await api('/api/models');const redraw=()=>{
 const status=$('approvalFilter').value;const list=ms.filter(x=>status==='all'||x.status===status);
 $('approvalList').innerHTML=list.length?list.map(m=>`<article class="record-card"><div class="record-head"><h3>${esc(m.name)}</h3><span class="status-pill">${esc(m.status)}</span></div><p>${esc(m.description)}</p><p><b>Коллекция:</b> ${esc(m.collection)} · <b>Состав:</b> ${esc(m.fabric)} · <b>Цена:</b> ${money(m.price)}</p><p>Эскиз: ${esc(m.image_name||'не прикреплён')} · 3D: ${esc(m.technical_name||'не прикреплена')}</p>${m.review_comment?`<p>Комментарий: ${esc(m.review_comment)}</p>`:''}${m.status==='Согласование'?`<label>Комментарий менеджера<textarea data-comment="${esc(m.id)}" placeholder="Причина отклонения или замечания"></textarea></label><div class="toolbar"><button class="btn" data-approve="${esc(m.id)}">Одобрить</button><button class="btn btn-outline" data-reject="${esc(m.id)}">Отклонить</button></div>`:''}</article>`).join(''):'<p>Моделей с выбранным статусом нет.</p>';
 };$('approvalFilter').addEventListener('change',redraw);
 $('approvalList').addEventListener('click',async e=>{
 const button=e.target.closest('[data-approve],[data-reject]');if(!button)return;
 const id=button.dataset.approve||button.dataset.reject;const decision=button.hasAttribute('data-approve')?'approve':'reject';
 const comment=document.querySelector(`[data-comment="${CSS.escape(id)}"]`)?.value||'';
 try{const result=await post(`/api/models/${encodeURIComponent(id)}/approval`,{decision,comment});track(decision==='approve'?'model_approved':'model_rejected','model',id);$('approvalStatus').textContent=`Модель ${id}: ${result.status}`;ms=await api('/api/models');redraw()}catch(err){$('approvalStatus').textContent=err.message}
 });redraw();
}
async function orderPage(){let o;try{o=await api('/api/orders/'+encodeURIComponent(params.get('id')||''))}catch(err){$('orderDetails').textContent=err.message;return}
 if(currentRole()==='Покупатель'){
  $('orderDetails').innerHTML=`<article class="record-card"><h2>Мой заказ ${esc(o.id)}</h2><p>Статус: <b>${esc(o.status)}</b> · Оплата: ${esc(o.payment_status)}</p><p>Сумма: <b>${money(o.total)}</b></p><h3>Состав заказа</h3><ul>${o.items.map(i=>`<li>${esc(i.name)} · ${esc(i.size)} · ${i.quantity} шт.</li>`).join('')}</ul>${o.return_reason?`<p>Заявка на возврат: ${esc(o.return_reason)}</p>`:''}<form id="returnForm" class="form-card"><label>Причина возврата<input name="reason" required minlength="5" placeholder="Производственный дефект"></label><button class="btn" type="submit">Отправить заявку на возврат</button></form><p id="returnResult" role="status"></p></article>`;
  $('returnForm').addEventListener('submit',async e=>{e.preventDefault();const reason=new FormData(e.currentTarget).get('reason');try{const result=await post(`/api/orders/${encodeURIComponent(o.id)}/return`,{reason});$('returnResult').textContent=result.message;track('return_created','order',o.id)}catch(err){$('returnResult').textContent=err.message}});
  return;
 }
 const render=()=>{$('orderDetails').innerHTML=`<article class="record-card"><p><b>Номер:</b> ${esc(o.id)} · <b>Статус:</b> <span class="status-pill">${esc(o.status)}</span></p><p><b>Оплата:</b> ${esc(o.payment_status)} · <b>Сумма:</b> ${money(o.total)}</p><p><b>Клиент:</b> ${esc(o.full_name)} · ${esc(o.phone)} · ${esc(o.email)}</p><form id="orderForm" class="form-card"><label>Адрес доставки<textarea name="address" required minlength="8">${esc(o.address)}</textarea></label><label>Статус<select name="status">${['Новый','Комплектация','Отправлен','Выполнен','Отменён','Возврат'].map(s=>`<option ${s===o.status?'selected':''}>${s}</option>`).join('')}</select></label><label>Причина возврата (при необходимости)<input name="return_reason" value="${esc(o.return_reason)}" placeholder="Производственный дефект"></label><div class="toolbar"><button class="btn">Сохранить изменения</button><button type="button" class="btn btn-outline" id="checkStock">Проверить остатки</button><button type="button" class="btn btn-outline" id="printPicking">Печать листа сборки</button></div></form><h3>Состав заказа</h3><ul>${o.items.map(i=>`<li>${esc(i.name)} (${esc(i.size)}) · ${i.quantity} шт. · ${money(i.price*i.quantity)}</li>`).join('')}</ul><p id="checkMessage"></p></article>`;
 $('orderForm').addEventListener('submit',async e=>{e.preventDefault();const x=Object.fromEntries(new FormData(e.target).entries());try{await patch('/api/orders/'+encodeURIComponent(o.id),x);o=await api('/api/orders/'+encodeURIComponent(o.id));track(x.status==='Возврат'?'return_created':'order_updated','order',o.id);toast('Изменения сохранены');render()}catch(err){toast(err.message)}});
 $('checkStock').addEventListener('click',async()=>{const available=await api('/api/stock');const pids=new Map(available.map(p=>[p.id,p.stock]));$('checkMessage').textContent=o.items.map(i=>`${i.name}: осталось ${pids.get(i.product_id)??0} шт. (заказанные позиции уже зарезервированы)`).join('; ');track('check_stock','order',o.id)});
 $('printPicking').addEventListener('click',()=>{track('print_picking','order',o.id);window.print()});};render();}

async function modelsPage(){const ms=await api('/api/models');$('modelsList').innerHTML=ms.length?ms.map(m=>`<article class="record-card"><div class="record-head"><h3>${esc(m.name)}</h3><span class="status-pill">${esc(m.status)}</span></div><p>${esc(m.collection)} · ${money(m.price)}</p><p>${esc(m.fabric)}</p><a class="btn" href="/model?id=${encodeURIComponent(m.id)}">Открыть карточку</a></article>`).join(''):'<p>Моделей пока нет. Нажмите «Создать модель».</p>';}
async function modelPage(){let mid=params.get('id')||'';let m=null;if(mid){try{m=await api('/api/models/'+encodeURIComponent(mid))}catch(e){toast(e.message)}}
 const f=$('modelForm');if(m){for(const k of ['name','description','fabric','price','category','collection'])f.elements[k].value=m[k]||'';}
 const controls=()=>{ $('submitModel').disabled=!mid||m?.status!=='Черновик';$('produceModel').disabled=!mid||m?.status!=='Одобрена';
  if($('modelReview'))$('modelReview').textContent=m?.review_comment?`Решение менеджера: ${m.status}. Комментарий: ${m.review_comment}`:(m?`Статус модели: ${m.status}`:'');
  [...f.querySelectorAll('input,textarea,select')].forEach(el=>{el.disabled=!!m && !['Черновик','Отклонена'].includes(m.status)});
  f.querySelector('button[type="submit"]').disabled=!!m && !['Черновик','Отклонена'].includes(m.status);};controls();
 const files=[[$('sketchFile'),['png','jpg','jpeg','pdf']],[$('technicalFile'),['obj','glb','stl']]];
 async function uploadFile(field,kind){const file=field.files[0];if(!file)return null;const fd=new FormData();fd.append('file',file);fd.append('kind',kind);const res=await fetch('/api/uploads',{method:'POST',body:fd});const out=await res.json();if(!res.ok)throw new Error(out.error||'Ошибка загрузки');return out.filename;}
 function checkFiles(){for(const [field,types] of files){const file=field.files[0];if(file&&(!types.includes(file.name.toLowerCase().split('.').pop())||file.size>8*1024*1024))throw new Error('Неверный тип файла или размер больше 8 МБ');}}
 f.addEventListener('submit',async e=>{e.preventDefault();track('fill_model','form','model');try{checkFiles();const x=Object.fromEntries(new FormData(f).entries());x.image_name=await uploadFile($('sketchFile'),'sketch')||m?.image_name||'';x.technical_name=await uploadFile($('technicalFile'),'technical')||m?.technical_name||'';
 if(mid){await patch('/api/models/'+encodeURIComponent(mid),x);track('model_edited','model',mid)}else{const r=await post('/api/models',x);mid=r.id;history.replaceState({},'',`/model?id=${mid}`);track('model_created','model',mid)}m=await api('/api/models/'+encodeURIComponent(mid));$('modelStatus').textContent='Модель сохранена. Можно отправить на согласование.';controls()}catch(err){$('modelStatus').textContent=err.message;track('model_created','model',mid,'error')}});
 $('submitModel').addEventListener('click',async()=>{await patch('/api/models/'+encodeURIComponent(mid),{status:'Согласование'});m=await api('/api/models/'+encodeURIComponent(mid));track('model_submitted','model',mid);toast('Отправлено на согласование');controls()});
 $('produceModel').addEventListener('click',async()=>{await patch('/api/models/'+encodeURIComponent(mid),{status:'В производстве'});m=await api('/api/models/'+encodeURIComponent(mid));track('model_production','model',mid);toast('Передано в производство (демо)');controls()});
 files.forEach(([field])=>field.addEventListener('change',()=>track('choose_files','model',field.id)));}

async function warehousePage(){let ps=await api('/api/stock');const redraw=()=>{const q=$('warehouseSearch').value.toLowerCase();$('warehouseList').innerHTML=ps.filter(p=>p.name.toLowerCase().includes(q)||p.id.toLowerCase().includes(q)).map(p=>`<article class="record-card"><h3>${esc(p.name)}</h3><p>Артикул: ${p.id} · ${esc(p.collection)}</p><p>Учётный остаток: <strong>${p.stock} шт.</strong></p><a class="btn" href="/stock?id=${p.id}">Открыть карточку / инвентаризация</a></article>`).join('')};$('warehouseSearch').addEventListener('input',redraw);$('warehouseList').addEventListener('click',e=>{if(e.target.closest('a'))track('open_stock','stock','card')});
 $('openMovements').addEventListener('click',async()=>{const list=await api('/api/stock/movements');$('movementsSection').hidden=false;$('movementsList').innerHTML=list.map(x=>`<article class="record-card">Акт №${x.id} · ${esc(x.name)} · ${esc(x.kind)} · ${x.old_qty} → ${x.new_qty} шт. · ${esc(x.reason)} <small>${esc(x.created_at)}</small></article>`).join('');track('view_stock_history','stock','all')});redraw();}
async function stockPage(){const id=params.get('id');const all=await api('/api/stock');const p=all.find(x=>x.id===id);if(!p){$('stockDetails').textContent='Товар не найден';return}
 $('stockDetails').innerHTML=`<article class="record-card"><h2>${esc(p.name)}</h2><p>Артикул ${p.id} · ${esc(p.collection)}</p><p><b>Учётный остаток: <span id="stockCurrent">${p.stock}</span> шт.</b></p></article>`;
 $('stockKind').addEventListener('change',()=>{$('stockQuantityLabel').firstChild.textContent=$('stockKind').value==='Инвентаризация'?'Фактическое количество':'Количество для операции'});
 $('stockForm').addEventListener('submit',async e=>{e.preventDefault();track('fill_stock','stock',id);const x=Object.fromEntries(new FormData(e.target).entries());try{const r=await post(`/api/stock/${id}/movement`,x);$('stockCurrent').textContent=r.new;$('stockStatus').textContent=`Сохранено. Остаток: ${r.new} шт.`;$('stockAct').hidden=false;$('stockAct').innerHTML=`<h3>Акт №${r.act_id} · ${esc(x.kind)}</h3><p>Товар: ${esc(p.name)} (${id}). Было: ${r.old} шт., стало: ${r.new} шт., разница: ${r.difference} шт.</p><p>Основание: ${esc(x.reason)}</p><button class="btn btn-outline" type="button" onclick="window.print()">Распечатать акт</button>`;track('stock_movement','stock',id)}catch(err){$('stockStatus').textContent=err.message;track('stock_movement','stock',id,'error')}});}

async function analyticsPage(){const d=await api('/api/analytics');const count=d.orders.reduce((s,x)=>s+x.count,0),revenue=d.orders.reduce((s,x)=>s+x.revenue,0);
 $('analyticSummary').innerHTML=`<article class="record-card"><h3>Заказы (без отмен и возвратов)</h3><strong>${count}</strong></article><article class="record-card"><h3>Выручка</h3><strong>${money(revenue)}</strong></article>`;
 const max=Math.max(1,...d.orders.map(x=>x.revenue));$('salesBars').innerHTML=d.orders.length?d.orders.map(x=>`<div class="sale-bar"><span>${esc(x.month)}</span><div style="width:${Math.max(2,100*x.revenue/max)}%;height:22px;border-radius:5px;background:#508dbb"></div><strong>${money(x.revenue)}</strong></div>`).join(''):'<p>Пока нет заказов для построения отчёта.</p>';
 $('statusSummary').innerHTML=d.statuses.map(x=>`<article class="record-card"><h3>${esc(x.status)}</h3><strong>${x.count}</strong></article>`).join('');track('analytics_view','report','sales');}
async function discountsPage(){const show=async()=>{const a=await api('/api/promos');$('promoList').innerHTML=a.map(p=>`<article class="record-card"><b>${esc(p.code)}</b> · ${p.percent}% · ${p.active?'Активен':'Отключён'} <button class="btn btn-outline" data-code="${esc(p.code)}" data-active="${p.active}">${p.active?'Деактивировать':'Активировать'}</button></article>`).join('')};
 $('promoForm').addEventListener('submit',async e=>{e.preventDefault();try{await post('/api/promos',Object.fromEntries(new FormData(e.target).entries()));track('promo_created','promo','new');toast('Промокод сохранён');await show()}catch(err){toast(err.message)}});$('promoList').addEventListener('click',async e=>{const b=e.target.closest('[data-code]');if(!b)return;await patch(`/api/promos/${encodeURIComponent(b.dataset.code)}`,{active:b.dataset.active==='1'?0:1});track('promo_toggle','promo',b.dataset.code);await show()});show();}

async function myReviewsPage(){
 const show=async()=>{
   const [purchases,reviews]=await Promise.all([api('/api/my/reviewable'),api('/api/reviews')]);
   const available=purchases.filter(p=>!p.already_reviewed);
   const pick=$('reviewPurchase');
   pick.innerHTML='<option value="">Выберите товар из своего заказа</option>'+available.map(p=>`<option value="${esc(p.order_id)}|${esc(p.product_id)}">${esc(p.product_name)} · заказ ${esc(p.order_id)}</option>`).join('');
   if(!available.length)pick.innerHTML='<option value="">Нет покупок для нового отзыва</option>';
   $('buyerReviews').innerHTML=reviews.length?reviews.map(r=>`<article class="record-card"><h3>${esc(r.product_name)} · ${r.rating} ★</h3><p>${esc(r.body)}</p><p><b>Статус:</b> ${esc(r.status)}</p>${r.response?`<p><b>Ответ менеджера:</b> ${esc(r.response)}</p>`:''}<p class="description">Заказ ${esc(r.order_id)}</p></article>`).join(''):'<p>Вы ещё не оставляли отзывы.</p>';
 };
 $('myReviewForm').addEventListener('submit',async e=>{
   e.preventDefault();const f=e.currentTarget;const values=Object.fromEntries(new FormData(f).entries());
   if(!values.purchase || !values.purchase.includes('|')){ $('reviewBuyerStatus').textContent='Сначала выберите купленный товар';return; }
   const [order_id,product_id]=values.purchase.split('|');
   try{const result=await post('/api/reviews',{order_id,product_id,rating:values.rating,body:values.body});
     $('reviewBuyerStatus').textContent='Отзыв отправлен менеджеру на проверку';
     track('review_created','review',result.id);f.reset();await show();
   }catch(err){$('reviewBuyerStatus').textContent=err.message}
 });await show();
}
async function reviewsPage(){
 let list=await api('/api/reviews');const redraw=()=>{
   const status=$('reviewStatusFilter').value;
   const filtered=list.filter(r=>status==='all'||r.status===status);
   $('reviewList').innerHTML=filtered.length?filtered.map(r=>`<article class="record-card">
     <h3>${esc(r.product_name)} · ${esc(r.id)}</h3>
     <p><b>Покупатель:</b> ${esc(r.full_name)} · заказ ${esc(r.order_id)}</p>
     <p><b>Состояние:</b> <span class="status-pill">${esc(r.status)}</span></p>
     <div class="review-manager-form" data-review-card="${esc(r.id)}">
     <label>Оценка<select data-field="rating">${[1,2,3,4,5].map(n=>`<option value="${n}" ${n===Number(r.rating)?'selected':''}>${n} ★</option>`).join('')}</select></label>
     <label>Текст отзыва<textarea data-field="body" minlength="5" maxlength="1000">${esc(r.body)}</textarea></label>
     <label>Ответ менеджера<textarea data-field="response" maxlength="700">${esc(r.response)}</textarea></label>
     <label>Решение<select data-field="status">${['На проверке','Опубликован','Отклонён'].map(x=>`<option ${x===r.status?'selected':''}>${x}</option>`).join('')}</select></label>
     <button class="btn" type="button" data-save-review="${esc(r.id)}">Сохранить изменения и решение</button></div></article>`).join(''):'<p>Отзывов с таким статусом нет.</p>';
 };
 $('reviewStatusFilter').addEventListener('change',redraw);
 $('reviewList').addEventListener('click',async e=>{
   const btn=e.target.closest('[data-save-review]');if(!btn)return;
   const id=btn.dataset.saveReview;const box=btn.closest('[data-review-card]');
   const data=Object.fromEntries([...box.querySelectorAll('[data-field]')].map(el=>[el.dataset.field,el.value]));
   btn.disabled=true;
   try{await patch(`/api/reviews/${encodeURIComponent(id)}`,data);
     track('review_moderated','review',id);$('managerReviewStatus').textContent=`Изменения отзыва ${id} сохранены`;
     list=await api('/api/reviews');redraw();
   }catch(err){$('managerReviewStatus').textContent=err.message}finally{btn.disabled=false}
 });redraw();
}

function testingPage(){const selected=()=>$('scenarioSelect').value;const draw=()=>{const s=scenarioDefs[selected()];$('scenarioSteps').innerHTML=s.steps.map((x,i)=>`<li><b>${selected()}.${i+1}</b> ${esc(x[0])} <small>GOMS ≈ ${goms(x)} с</small></li>`).join('');$('gomsSummary').textContent=`Теоретическое время GOMS: ${s.steps.reduce((t,x)=>t+goms(x),0).toFixed(2)} с. Расчёт: 1,2 с обдумывание + 0,4 с перемещение руки + число действий × (1,1 с наведение + 0,4 с клик) + 0,28 с × число вводимых символов.`};$('scenarioSelect').addEventListener('change',draw);draw();$('participantId').value=sessionStorage.getItem('atelier_participant')||'';
 $('startTest').addEventListener('click',()=>{const pid=$('participantId').value.trim();if(!/^[a-zа-я0-9_-]{2,24}$/i.test(pid)){toast('Введите код испытуемого: T01');return}sessionStorage.setItem('atelier_participant',pid);activeScenario=selected();// Scenario role is selected by the participant using the account dropdown; no implicit server role change.
 if(currentRole()!==scenarioDefs[activeScenario].role){toast('Для сценария выберите учётную запись с ролью '+scenarioDefs[activeScenario].role);return}sessionStorage.setItem('atelier_scenario',activeScenario);sessionStorage.setItem('atelier_test_started',new Date().toISOString());sessionStorage.setItem('atelier_mark_count','0');track('test_start','scenario',activeScenario);$('testingStatus').textContent=`Испытание ${activeScenario} началось для ${pid}. Выполните шаги сценария.`});
 $('finishTest').addEventListener('click',()=>{if(!activeScenario){toast('Сначала начните испытание');return}track('test_finish','scenario',activeScenario);$('testingStatus').textContent=`Испытание ${activeScenario} завершено. Скачайте журнал и запустите анализ.`;sessionStorage.removeItem('atelier_scenario');activeScenario=''});
 $('markStep').addEventListener('click',()=>{if(!activeScenario){toast('Нет активного сценария');return}const n=Number(sessionStorage.getItem('atelier_mark_count')||'0')+1;sessionStorage.setItem('atelier_mark_count',n);log('manual_step','scenario',activeScenario,'success',`${activeScenario}.${n}`);toast(`Отмечен шаг ${activeScenario}.${n}`)});
 $('resetDemo')?.addEventListener('click',async()=>{if(!confirm('Удалить все учебные заказы, модели, отзывы и движения? Журнал тестирования сохранится.'))return;await post('/api/demo/reset',{confirmation:'RESET_DEMO'});saveCart([]);toast('Демонстрационные данные восстановлены')});$('scenarioSelect').value=activeScenario||'S1';draw();}

(async()=>{try{await initIdentity();if(!allowedPages[page]?.includes(currentRole()))return;badge();if(page==='catalog')await catalog();if(page==='product'){await productPage();await showPublishedProductReviews()}if(page==='cart')await cartPage();if(page==='checkout')await checkoutPage();if(page==='orders')await ordersPage();if(page==='my-orders')await myOrdersPage();if(page==='approvals')await approvalsPage();if(page==='order')await orderPage();if(page==='models')await modelsPage();if(page==='model')await modelPage();if(page==='warehouse')await warehousePage();if(page==='stock')await stockPage();if(page==='discounts')await discountsPage();if(page==='analytics')await analyticsPage();if(page==='reviews')await reviewsPage();if(page==='my-reviews')await myReviewsPage();if(page==='testing')testingPage()}catch(err){toast(err.message);console.error(err)}})();
