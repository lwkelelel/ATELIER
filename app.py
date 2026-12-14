"""ATELIER laboratory prototype (local demo; no real payments or user authentication)."""
from __future__ import annotations
import json, sqlite3, uuid
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from flask import Flask, render_template, request, jsonify, send_file, session, redirect, url_for
from werkzeug.utils import secure_filename

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'atelier.sqlite3'
LOG = ROOT / 'logs' / 'events.jsonl'
LOG.parent.mkdir(parents=True, exist_ok=True)
UNIFIED_LOG = ROOT / 'logs' / 'atelier_journal.jsonl'
LAB6_JSONL = ROOT / 'lab6' / 'наблюдения_ЛР6.jsonl'
LOCK = Lock()
app = Flask(__name__)
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0
# Signed session for local demonstration only; freely switchable, not real authentication.
app.secret_key='atelier-local-lab5-demo-only-session-key-v2'
DEMO_ACCOUNTS={
    'anna': {'name':'Анна Смирнова','role':'Покупатель'},
    'maria': {'name':'Мария Иванова','role':'Покупатель'},
    'manager': {'name':'Менеджер','role':'Менеджер'},
    'designer': {'name':'Дизайнер','role':'Дизайнер'},
    'warehouse': {'name':'Сотрудник склада','role':'Склад'},
}
def actor_id(): return session.get('actor_id','anna')
def actor_role(): return DEMO_ACCOUNTS.get(actor_id(),DEMO_ACCOUNTS['anna'])['role']
def require_role(*roles):
    if actor_role() not in roles: return fail('Недостаточно прав для этой операции',403)
    return None
app.config['MAX_CONTENT_LENGTH'] = 9 * 1024 * 1024

PRODUCTS = [
 ('P001','Платье «Лазурь»','dress','Платья','Весна–лето',4590,'S,M,L','голубой','хлопок','Лёгкое платье для летнего сезона.','https://images.unsplash.com/photo-1496747611176-843222e1e57c?w=700',10),
 ('P002','Пальто «Элеганс»','coat','Верхняя одежда','Осень–зима',12490,'S,M,L','бежевый','шерсть','Элегантное пальто для прохладной погоды.','https://images.unsplash.com/photo-1529139574466-a303027c1d8b?w=700',7),
 ('P003','Костюм «Классика»','suit','Костюмы','Базовый гардероб',9990,'S,M,L','чёрный','вискоза','Лаконичный костюм на каждый день.','https://images.unsplash.com/photo-1483985988355-763728e1935b?w=700',8),
 ('P004','Платье «Нежность»','dress','Платья','Весна–лето',7490,'XS,S,M','белый','лён','Воздушный летний образ.','https://images.unsplash.com/photo-1539109136881-3be0616acf4b?w=700',12),
 ('P005','Свитер «Облако»','knit','Трикотаж','Осень–зима',4290,'S,M,L,XL','бежевый','хлопок','Тёплая модель для повседневного гардероба.','https://images.unsplash.com/photo-1512436991641-6745cdb1723f?w=700',11),
 ('P006','Жакет «Силуэт»','suit','Костюмы','Базовый гардероб',8490,'S,M,L','синий','лён','Универсальный жакет.','https://images.unsplash.com/photo-1485968579580-b6d095142e6e?w=700',9),
]

def now(): return datetime.now(timezone.utc).isoformat(timespec='milliseconds')
def connect():
    db=sqlite3.connect(DB,timeout=10)
    db.row_factory=sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    return db

def setup():
    with connect() as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS products (id TEXT PRIMARY KEY, name TEXT, category TEXT, category_name TEXT, collection TEXT, price INTEGER, sizes TEXT, color TEXT, fabric TEXT, description TEXT, image TEXT, stock INTEGER, active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, created_at TEXT, full_name TEXT, phone TEXT, email TEXT, address TEXT, payment TEXT, payment_status TEXT, status TEXT, total INTEGER, discount INTEGER DEFAULT 0, promo TEXT DEFAULT '', return_reason TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS order_items (id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT REFERENCES orders(id), product_id TEXT REFERENCES products(id), size TEXT, quantity INTEGER, price INTEGER);
        CREATE TABLE IF NOT EXISTS models (id TEXT PRIMARY KEY, name TEXT, description TEXT, fabric TEXT, price INTEGER, category TEXT, collection TEXT, image_name TEXT, technical_name TEXT, status TEXT);
        CREATE TABLE IF NOT EXISTS stock_movements (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, product_id TEXT, kind TEXT, old_qty INTEGER, new_qty INTEGER, reason TEXT);
        CREATE TABLE IF NOT EXISTS promos (code TEXT PRIMARY KEY, percent INTEGER NOT NULL, active INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS reviews (id TEXT PRIMARY KEY, product_id TEXT, order_id TEXT, rating INTEGER, body TEXT, response TEXT DEFAULT '', status TEXT DEFAULT 'На проверке');
        ''')
        # Migrations for databases created by previous ATELIER versions.
        order_cols={r[1] for r in db.execute('PRAGMA table_info(orders)')}
        if 'buyer_id' not in order_cols: db.execute("ALTER TABLE orders ADD COLUMN buyer_id TEXT NOT NULL DEFAULT 'legacy'")
        model_cols={r[1] for r in db.execute('PRAGMA table_info(models)')}
        if 'review_comment' not in model_cols: db.execute("ALTER TABLE models ADD COLUMN review_comment TEXT NOT NULL DEFAULT ''")
        if 'reviewed_at' not in model_cols: db.execute("ALTER TABLE models ADD COLUMN reviewed_at TEXT NOT NULL DEFAULT ''")
        review_cols={r[1] for r in db.execute('PRAGMA table_info(reviews)')}
        if 'edited_at' not in review_cols: db.execute("ALTER TABLE reviews ADD COLUMN edited_at TEXT NOT NULL DEFAULT ''")
        for p in PRODUCTS:
            db.execute('INSERT OR IGNORE INTO products (id,name,category,category_name,collection,price,sizes,color,fabric,description,image,stock) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', p)
        db.execute('INSERT OR IGNORE INTO promos VALUES (?,?,?)', ('VIP15',15,1))
setup()

def rows(sql,params=()):
    with connect() as db:
        return [dict(r) for r in db.execute(sql,params).fetchall()]

def fail(message,code=400): return jsonify(error=message),code

def payload():
    x=request.get_json(silent=True)
    return x if isinstance(x,dict) else {}

def integer(x,default=None):
    try:
        if isinstance(x,bool): return default
        return int(x) if str(x).strip()==str(int(x)) else default
    except (ValueError,TypeError): return default

def initialize_unified_log():
    """Prepare the downloadable combined JSONL once, without overwriting past entries."""
    with LOCK:
        if UNIFIED_LOG.exists():
            return
        with UNIFIED_LOG.open('x', encoding='utf-8') as combined:
            # Duration observations keep their source field; they are not UI events.
            for original in (LAB6_JSONL, LOG):
                if not original.is_file():
                    continue
                with original.open(encoding='utf-8-sig') as src:
                    for line in src:
                        if not line.strip():
                            continue
                        try:
                            item = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if original == LOG:
                            item.setdefault('record_type', 'ui_event')
                        combined.write(json.dumps(item, ensure_ascii=False) + '\n')

initialize_unified_log()

def event_log(data):
    allowed=('session_id','participant_id','role','scenario_id','step_id','action','object_type','object_id','result','page','client_time')
    item={k:str(data.get(k,'') or '')[:150] for k in allowed}
    item['timestamp']=now()
    item['record_type']='ui_event'
    item['source']='Журнал действий ATELIER'
    row=json.dumps(item, ensure_ascii=False)+'\n'
    with LOCK:
        # Keep old log for the Lab 5 analyzer and the combined log for export.
        with LOG.open('a',encoding='utf-8') as f: f.write(row)
        with UNIFIED_LOG.open('a',encoding='utf-8') as f: f.write(row)
    return item

@app.get('/api/demo/identity')
def identity_get():
    return jsonify(id=actor_id(),name=DEMO_ACCOUNTS.get(actor_id(),DEMO_ACCOUNTS['anna'])['name'],role=actor_role(),accounts=DEMO_ACCOUNTS)

@app.post('/api/demo/identity')
def identity_switch():
    ident=str(payload().get('id',''))
    if ident not in DEMO_ACCOUNTS:return fail('Неизвестный демонстрационный пользователь')
    previous=actor_id()
    session['actor_id']=ident
    event_log({'session_id':'demo-switch','action':'demo_user_changed','role':actor_role(),'object_type':'demo_actor','object_id':ident,'result':'success'})
    return jsonify(ok=True,id=ident,role=actor_role(),name=DEMO_ACCOUNTS[ident]['name'])

@app.after_request
def no_store(resp):
    if resp.mimetype=='text/html' or request.path.startswith('/api/'):
        resp.headers['Cache-Control']='no-store, max-age=0'
    return resp

@app.get('/')
def home(): return render_template('index.html',page='index',title='Главная',current_role=actor_role(),current_actor=actor_id())
@app.get('/<page>')
def show(page):
    pages={'catalog':'Каталог','product':'Карточка товара','cart':'Корзина','checkout':'Оформление заказа','my-orders':'Мои заказы','my-reviews':'Мои отзывы','orders':'Заказы','approvals':'Согласование моделей','order':'Карточка заказа','models':'Модели','model':'Карточка модели','warehouse':'Склад','stock':'Карточка складского товара','testing':'Тестирование','reviews':'Отзывы','discounts':'Скидки','analytics':'Аналитика'}
    if page not in pages: return fail('Страница не найдена',404)
    # The buyer's own orders and reviews have dedicated routes; manager-only pages are never rendered for buyers.
    if page=='reviews' and actor_role()=='Покупатель':
        return redirect(url_for('show',page='my-reviews'))
    # Compatibility with legacy menu links: buyer always lands in their private list.
    if page=='orders' and actor_role()=='Покупатель':
        return redirect(url_for('show',page='my-orders'))
    restrictions={'catalog':('Покупатель',),'product':('Покупатель',),'cart':('Покупатель',),'checkout':('Покупатель',),'my-orders':('Покупатель',),'my-reviews':('Покупатель',),'orders':('Менеджер',),'order':('Покупатель','Менеджер'),'models':('Дизайнер',),'model':('Дизайнер',),'approvals':('Менеджер',),'warehouse':('Склад',),'stock':('Склад',),'discounts':('Менеджер',),'analytics':('Менеджер',),'reviews':('Менеджер',)}
    if page in restrictions and actor_role() not in restrictions[page]:return redirect('/?role_restricted=1')
    return render_template(page+'.html',page=page,title=pages[page],current_role=actor_role(),current_actor=actor_id())

@app.get('/api/products')
def products():
    denied=require_role('Покупатель')
    if denied:return denied
    return jsonify(rows('SELECT * FROM products WHERE active=1 ORDER BY id'))
@app.get('/api/orders')
def orders():
    if actor_role()=='Менеджер':return jsonify(rows('SELECT * FROM orders ORDER BY created_at DESC'))
    if actor_role()=='Покупатель':return jsonify(rows('SELECT * FROM orders WHERE buyer_id=? ORDER BY created_at DESC',(actor_id(),)))
    return fail('Доступ запрещён',403)
@app.get('/api/orders/<oid>')
def order_get(oid):
    data=rows('SELECT * FROM orders WHERE id=?',(oid,))
    if not data:return fail('Заказ не найден',404)
    if actor_role() not in ('Менеджер','Покупатель') or (actor_role()=='Покупатель' and data[0]['buyer_id']!=actor_id()):return fail('Заказ недоступен',403)
    data[0]['items']=rows('SELECT oi.*,p.name,p.stock FROM order_items oi JOIN products p ON p.id=oi.product_id WHERE order_id=?',(oid,))
    return jsonify(data[0])

@app.post('/api/orders')
def create_order():
    denied=require_role('Покупатель')
    if denied:return denied
    x=payload(); cart=x.get('items',[])
    if not isinstance(cart,list) or not cart or len(cart)>40: return fail('Корзина пуста или некорректна')
    required=['full_name','phone','email','address','payment']
    if any(not isinstance(x.get(k),str) or len(x[k].strip())<3 for k in required):return fail('Проверьте обязательные поля')
    if '@' not in x['email'] or len(x['phone'])<10: return fail('Проверьте email и телефон')
    if x['payment'] not in ('online_demo','on_delivery'):return fail('Выберите способ оплаты')
    oid='A-'+uuid.uuid4().hex[:9].upper()
    try:
      with LOCK,connect() as db:
        db.execute('BEGIN IMMEDIATE')
        final=[]; total=0
        for item in cart:
            if not isinstance(item,dict):raise ValueError('Неверная позиция заказа')
            p=db.execute('SELECT * FROM products WHERE id=? AND active=1',(item.get('id'),)).fetchone()
            q=integer(item.get('quantity'))
            if p is None or not q or q<1 or q>99 or item.get('size') not in p['sizes'].split(','):
                raise ValueError('Проверьте размер и количество')
            if p['stock']<q:raise ValueError(f'Недостаточно на складе: {p["name"]}, доступно {p["stock"]}')
            total+=p['price']*q;final.append((p,q,item['size']))
        promo=x.get('promo','').strip().upper()[:20]
        discount=0
        if promo:
            pr=db.execute('SELECT percent FROM promos WHERE code=? AND active=1',(promo,)).fetchone()
            if not pr:raise ValueError('Промокод не существует или неактивен')
            discount=pr['percent']
        amount=round(total*(100-discount)/100)
        db.execute('INSERT INTO orders (id,created_at,full_name,phone,email,address,payment,payment_status,status,total,discount,promo,buyer_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',(oid,now(),x['full_name'].strip(),x['phone'].strip(),x['email'].strip(),x['address'].strip(),x['payment'],'Оплачен (демо)' if x['payment']=='online_demo' else 'Ожидает оплаты','Новый',amount,discount,promo,actor_id()))
        for p,q,size in final:
            db.execute('INSERT INTO order_items (order_id,product_id,size,quantity,price) VALUES (?,?,?,?,?)',(oid,p['id'],size,q,p['price']))
            db.execute('UPDATE products SET stock=stock-? WHERE id=?',(q,p['id']))
            db.execute('INSERT INTO stock_movements (created_at,product_id,kind,old_qty,new_qty,reason) VALUES (?,?,?,?,?,?)',(now(),p['id'],'Резерв заказа',p['stock'],p['stock']-q,oid))
    except ValueError as e:return fail(str(e))
    return jsonify(id=oid,total=amount,status='Новый',payment_status='Оплачен (демо)' if x['payment']=='online_demo' else 'Ожидает оплаты'),201

@app.patch('/api/orders/<oid>')
def update_order(oid):
    denied=require_role('Менеджер')
    if denied:return denied
    x=payload(); allowed={'Новый','Комплектация','Отправлен','Выполнен','Отменён','Возврат'}
    try:
      with LOCK,connect() as db:
        old=db.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone()
        if not old:return fail('Заказ не найден',404)
        status=x.get('status',old['status']); address=x.get('address',old['address'])
        if status not in allowed or not isinstance(address,str) or len(address.strip())<8:return fail('Неверный статус или адрес')
        if old['status'] in ('Отменён','Возврат') and status!=old['status']:return fail('Закрытый заказ нельзя возобновить')
        if status=='Отменён' and old['status'] in ('Отправлен','Выполнен'):return fail('После отправки используйте возврат')
        if status in ('Отменён','Возврат') and old['status'] not in ('Отменён','Возврат'):
            for item in db.execute('SELECT product_id,quantity FROM order_items WHERE order_id=?',(oid,)):
                p=db.execute('SELECT stock FROM products WHERE id=?',(item['product_id'],)).fetchone()
                db.execute('UPDATE products SET stock=stock+? WHERE id=?',(item['quantity'],item['product_id']))
                db.execute('INSERT INTO stock_movements (created_at,product_id,kind,old_qty,new_qty,reason) VALUES (?,?,?,?,?,?)',(now(),item['product_id'],'Возврат на склад',p['stock'],p['stock']+item['quantity'],oid))
        db.execute('UPDATE orders SET status=?,address=?,return_reason=? WHERE id=?',(status,address.strip(),str(x.get('return_reason',old['return_reason']))[:240],oid))
    except sqlite3.Error:return fail('Ошибка изменения заказа',500)
    return jsonify(ok=True,status=status)

@app.post('/api/orders/<oid>/return')
def request_return(oid):
    denied=require_role('Покупатель')
    if denied:return denied
    reason=str(payload().get('reason','')).strip()
    if len(reason)<5:return fail('Укажите причину возврата (не менее 5 символов)')
    with LOCK,connect() as db:
        order=db.execute('SELECT buyer_id,status FROM orders WHERE id=?',(oid,)).fetchone()
        if order is None:return fail('Заказ не найден',404)
        if order['buyer_id']!=actor_id():return fail('Чужой заказ недоступен',403)
        if order['status'] in ('Возврат','Отменён'):return fail('Заявка уже закрыта',409)
        # Return request is separate from manager approval: do not refund stock yet.
        db.execute('UPDATE orders SET return_reason=? WHERE id=?',(reason,oid))
    event_log({'session_id':'server','role':'Покупатель','action':'return_requested','object_type':'order','object_id':oid,'result':'success'})
    return jsonify(ok=True,message='Заявка отправлена менеджеру')

@app.get('/api/models')
def models():
    denied=require_role('Дизайнер','Менеджер')
    if denied:return denied
    return jsonify(rows('SELECT * FROM models ORDER BY rowid DESC'))
@app.route('/api/models/<mid>',methods=['GET','PATCH','DELETE'])
def model_detail(mid):
    denied=require_role('Дизайнер','Менеджер')
    if denied:return denied
    m=rows('SELECT * FROM models WHERE id=?',(mid,))
    if not m:return fail('Модель не найдена',404)
    if request.method=='GET':return jsonify(m[0])
    if actor_role()!='Дизайнер':return fail('Менеджер может только согласовывать модели',403)
    if request.method=='DELETE':
        if m[0]['status'] not in ('Черновик','Отклонена'):return fail('Нельзя удалить модель на согласовании или в производстве',409)
        with connect() as db:db.execute('DELETE FROM models WHERE id=?',(mid,))
        return jsonify(ok=True)
    x=payload()
    status=m[0]['status']
    if 'status' in x:
        target=x['status']
        if target=='Согласование' and status in ('Черновик','Отклонена'):
            with connect() as db:db.execute("UPDATE models SET status='Согласование',review_comment='',reviewed_at='' WHERE id=?",(mid,))
            event_log({'session_id':'server','role':actor_role(),'action':'model_submitted','object_type':'model','object_id':mid,'result':'success'})
            return jsonify(ok=True,status=target)
        if target=='В производстве' and status=='Одобрена':
            with connect() as db:db.execute("UPDATE models SET status='В производстве' WHERE id=?",(mid,))
            return jsonify(ok=True,status=target)
        return fail('Переход между статусами запрещён',409)
    if status not in ('Черновик','Отклонена'):return fail('Редактирование возможно только для черновика или отклонённой модели',409)
    allowed=('name','description','fabric','price','category','collection','image_name','technical_name')
    update={k:x[k] for k in allowed if k in x}
    if 'price' in update and (integer(update['price']) is None or integer(update['price'])<0):return fail('Некорректная цена')
    if not update:return fail('Нет изменений')
    with connect() as db:db.execute('UPDATE models SET '+','.join(f'{k}=?' for k in update)+' WHERE id=?',(*update.values(),mid))
    return jsonify(ok=True)

@app.post('/api/models/<mid>/approval')
def approve_model(mid):
    denied=require_role('Менеджер')
    if denied:return denied
    x=payload();decision=x.get('decision');comment=str(x.get('comment','')).strip()[:500]
    if decision not in ('approve','reject'):return fail('Неизвестное решение')
    if decision=='reject' and len(comment)<3:return fail('Укажите причину отклонения')
    with LOCK,connect() as db:
        m=db.execute('SELECT status FROM models WHERE id=?',(mid,)).fetchone()
        if not m:return fail('Модель не найдена',404)
        if m['status']!='Согласование':return fail('Рассматриваются только модели на согласовании',409)
        new='Одобрена' if decision=='approve' else 'Отклонена'
        db.execute('UPDATE models SET status=?,review_comment=?,reviewed_at=? WHERE id=?',(new,comment,now(),mid))
    event_log({'session_id':'server','role':actor_role(),'action':'model_approved' if decision=='approve' else 'model_rejected','object_type':'model','object_id':mid,'result':'success'})
    return jsonify(ok=True,status=new,review_comment=comment)

@app.post('/api/models')
def model_create():
    denied=require_role('Дизайнер')
    if denied:return denied
    x=payload();must=('name','fabric','description','category','collection','price')
    if any(str(x.get(k,'')).strip()=='' for k in must):return fail('Заполните поля модели')
    price=integer(x['price'])
    if price is None or price<0:return fail('Некорректная цена')
    mid='M-'+uuid.uuid4().hex[:8].upper()
    with connect() as db:
        db.execute('INSERT INTO models (id,name,description,fabric,price,category,collection,image_name,technical_name,status) VALUES (?,?,?,?,?,?,?,?,?,?)',(mid,*[str(x[k])[:250] for k in ('name','description','fabric')],price,str(x['category'])[:60],str(x['collection'])[:60],str(x.get('image_name',''))[:120],str(x.get('technical_name',''))[:120],'Черновик'))
    return jsonify(id=mid,status='Черновик'),201

@app.get('/api/stock')
def stock():
    denied=require_role('Менеджер','Склад')
    if denied:return denied
    return jsonify(rows('SELECT id,name,stock,category_name,color,collection FROM products WHERE active=1 ORDER BY id'))
@app.post('/api/stock/<pid>/movement')
def stock_update(pid):
    denied=require_role('Склад')
    if denied:return denied
    x=payload();kind=x.get('kind');q=integer(x.get('quantity'));reason=str(x.get('reason','')).strip()
    if kind not in ('Приёмка','Отгрузка','Инвентаризация','Списание') or q is None or q<0 or not reason:return fail('Проверьте тип операции, количество и причину')
    with LOCK,connect() as db:
        p=db.execute('SELECT stock FROM products WHERE id=?',(pid,)).fetchone()
        if not p:return fail('Товар не найден',404)
        old=p['stock'];new=q if kind=='Инвентаризация' else old+(q if kind=='Приёмка' else -q)
        if new<0:return fail('Нельзя списать больше доступного остатка')
        db.execute('UPDATE products SET stock=? WHERE id=?',(new,pid))
        cur=db.execute('INSERT INTO stock_movements (created_at,product_id,kind,old_qty,new_qty,reason) VALUES (?,?,?,?,?,?)',(now(),pid,kind,old,new,reason))
        move_id=cur.lastrowid
    return jsonify(ok=True,old=old,new=new,difference=new-old,act_id=move_id)
@app.get('/api/stock/movements')
def movements():
    denied=require_role('Склад')
    if denied:return denied
    return jsonify(rows('SELECT sm.*,p.name FROM stock_movements sm JOIN products p ON p.id=sm.product_id ORDER BY sm.id DESC LIMIT 100'))

@app.route('/api/promos',methods=['GET','POST'])
def promos():
    denied=require_role('Менеджер')
    if denied:return denied
    if request.method=='GET':return jsonify(rows('SELECT * FROM promos ORDER BY code'))
    x=payload();code=str(x.get('code','')).upper().strip();pct=integer(x.get('percent'))
    if not 3<=len(code)<=20 or pct is None or not 1<=pct<=80:return fail('Введите код от 3 до 20 символов и скидку 1–80%')
    with connect() as db:db.execute('INSERT OR REPLACE INTO promos VALUES (?,?,?)',(code,pct,1))
    return jsonify(ok=True)
@app.patch('/api/promos/<code>')
def promo_toggle(code):
    denied=require_role('Менеджер')
    if denied:return denied
    active=integer(payload().get('active'))
    if active not in (0,1):return fail('Неверное значение')
    with connect() as db:db.execute('UPDATE promos SET active=? WHERE code=?',(active,code))
    return jsonify(ok=True)
@app.route('/api/reviews',methods=['GET','POST'])
def reviews():
    """Customer: own reviews only; manager: moderation queue for all orders."""
    role=actor_role()
    if role not in ('Покупатель','Менеджер'):
        return fail('Нет доступа к отзывам',403)
    if request.method=='GET':
        if role=='Менеджер':
            return jsonify(rows("""SELECT r.*,o.full_name,p.name AS product_name
                FROM reviews r JOIN orders o ON o.id=r.order_id
                JOIN products p ON p.id=r.product_id
                ORDER BY r.rowid DESC"""))
        return jsonify(rows("""SELECT r.*,p.name AS product_name
            FROM reviews r JOIN orders o ON o.id=r.order_id
            JOIN products p ON p.id=r.product_id
            WHERE o.buyer_id=? ORDER BY r.rowid DESC""",(actor_id(),)))
    if role!='Покупатель':return fail('Отзывы пишет только покупатель',403)
    x=payload();rating=integer(x.get('rating'));oid=str(x.get('order_id','')).strip();pid=str(x.get('product_id','')).strip()
    body=str(x.get('body','')).strip()
    if rating not in range(1,6) or not 5<=len(body)<=1000:
        return fail('Поставьте оценку от 1 до 5 и напишите отзыв (5–1000 символов)')
    with LOCK,connect() as db:
        owned=db.execute("""SELECT o.status FROM orders o
            JOIN order_items oi ON oi.order_id=o.id
            WHERE o.id=? AND o.buyer_id=? AND oi.product_id=?""",(oid,actor_id(),pid)).fetchone()
        if not owned:return fail('Можно оценить только товар из своего заказа',403)
        if owned['status'] in ('Отменён','Возврат'):
            return fail('По отменённому или возвращённому заказу отзыв недоступен',409)
        if db.execute('SELECT 1 FROM reviews WHERE order_id=? AND product_id=?',(oid,pid)).fetchone():
            return fail('Отзыв на этот товар из заказа уже отправлен',409)
        rid='R-'+uuid.uuid4().hex[:8].upper()
        db.execute('INSERT INTO reviews (id,order_id,product_id,rating,body,status) VALUES (?,?,?,?,?,?)',
                   (rid,oid,pid,rating,body,'На проверке'))
    event_log({'session_id':'server','role':role,'action':'review_created','object_type':'review','object_id':rid,'result':'success'})
    return jsonify(id=rid,status='На проверке'),201

@app.get('/api/my/reviewable')
def reviewable_items():
    denied=require_role('Покупатель')
    if denied:return denied
    return jsonify(rows("""SELECT DISTINCT o.id AS order_id,oi.product_id,p.name AS product_name,
           o.created_at,o.status,
           CASE WHEN r.id IS NULL THEN 0 ELSE 1 END AS already_reviewed
        FROM orders o JOIN order_items oi ON oi.order_id=o.id
        JOIN products p ON p.id=oi.product_id
        LEFT JOIN reviews r ON r.order_id=o.id AND r.product_id=oi.product_id
        WHERE o.buyer_id=? AND o.status NOT IN ('Отменён','Возврат')
        ORDER BY o.created_at DESC""",(actor_id(),)))

@app.get('/api/products/<pid>/reviews')
def product_reviews(pid):
    denied=require_role('Покупатель')
    if denied:return denied
    return jsonify(rows("""SELECT r.id,r.rating,r.body,r.response,r.status
        FROM reviews r WHERE r.product_id=? AND r.status='Опубликован' ORDER BY r.rowid DESC""",(pid,)))

@app.patch('/api/reviews/<rid>')
def moderate_review(rid):
    denied=require_role('Менеджер')
    if denied:return denied
    x=payload();status=x.get('status')
    if status not in ('На проверке','Опубликован','Отклонён'):
        return fail('Выберите статус отзыва')
    with LOCK,connect() as db:
        old=db.execute('SELECT * FROM reviews WHERE id=?',(rid,)).fetchone()
        if not old:return fail('Отзыв не найден',404)
        body=str(x.get('body',old['body'])).strip()
        rating=integer(x.get('rating',old['rating']))
        response=str(x.get('response',old['response'])).strip()
        if not 5<=len(body)<=1000 or rating not in range(1,6) or len(response)>700:
            return fail('Проверьте оценку, текст отзыва и ответ')
        db.execute('UPDATE reviews SET body=?,rating=?,status=?,response=?,edited_at=? WHERE id=?',
                   (body,rating,status,response[:700],now(),rid))
    event_log({'session_id':'server','role':'Менеджер','action':'review_moderated','object_type':'review','object_id':rid,'result':'success'})
    return jsonify(ok=True,status=status)

@app.get('/api/analytics')
def analytics():
    denied=require_role('Менеджер')
    if denied:return denied
    return jsonify({
       'orders':rows("SELECT substr(created_at,1,7) AS month,COUNT(*) AS count,COALESCE(SUM(total),0) AS revenue FROM orders WHERE status NOT IN ('Отменён','Возврат') GROUP BY substr(created_at,1,7) ORDER BY month"),
       'statuses':rows('SELECT status, COUNT(*) AS count FROM orders GROUP BY status ORDER BY status'),
       'products':rows("SELECT p.id,p.name,COALESCE(SUM(oi.quantity),0) AS sold FROM products p LEFT JOIN order_items oi ON p.id=oi.product_id GROUP BY p.id ORDER BY sold DESC")
    })
@app.get('/api/reports/sales.csv')
def report_sales_csv():
    denied=require_role('Менеджер')
    if denied:return denied
    import csv,io
    output=io.StringIO();writer=csv.writer(output,delimiter=';')
    writer.writerow(['Месяц','Количество заказов','Выручка, руб.'])
    for item in rows("SELECT substr(created_at,1,7) AS month,COUNT(*) AS count,COALESCE(SUM(total),0) AS revenue FROM orders WHERE status NOT IN ('Отменён','Возврат') GROUP BY substr(created_at,1,7) ORDER BY month"):
        writer.writerow([item['month'],item['count'],item['revenue']])
    import io as io_bytes
    data=io_bytes.BytesIO(('\ufeff'+output.getvalue()).encode('utf-8'))
    return send_file(data,mimetype='text/csv; charset=utf-8',as_attachment=True,download_name='atelier_sales.csv')

@app.post('/api/uploads')
def upload():
    denied=require_role('Дизайнер')
    if denied:return denied
    """Local demo upload: uploads kept on local disk, never sent to external services."""
    kind=request.form.get('kind','')
    ext_allowed={'sketch':{'.png','.jpg','.jpeg','.pdf'},'technical':{'.obj','.glb','.stl'}}
    if kind not in ext_allowed:return fail('Неизвестный тип файла')
    file=request.files.get('file')
    if not file or not file.filename:return fail('Не выбран файл')
    from pathlib import PurePath
    import os
    suffix=PurePath(file.filename).suffix.lower()
    if suffix not in ext_allowed[kind]:return fail('Неподдерживаемый формат')
    display=secure_filename(file.filename)
    stored=uuid.uuid4().hex+suffix
    target=ROOT/'uploads'/stored
    target.parent.mkdir(exist_ok=True)
    # Bound each file to 8 MiB, with 9 MiB HTTP envelope cap.
    file.stream.seek(0,2)
    if file.stream.tell()>8*1024*1024:return fail('Файл больше 8 МБ')
    file.stream.seek(0)
    file.save(target)
    return jsonify(filename=display or stored,stored=stored),201

@app.post('/api/demo/reset')
def reset_demo():
    denied=require_role('Менеджер')
    if denied:return denied
    x=payload()
    if x.get('confirmation')!='RESET_DEMO':return fail('Подтвердите очистку демонстрационных данных')
    with LOCK,connect() as db:
        for table in ('order_items','orders','models','stock_movements','reviews','promos'):
            db.execute(f'DELETE FROM {table}')
        for p in PRODUCTS:db.execute('UPDATE products SET stock=? WHERE id=?',(p[-1],p[0]))
        db.execute('INSERT INTO promos (code,percent,active) VALUES (?,?,?)',('VIP15',15,1))
    # Logs intentionally remain intact as test evidence.
    return jsonify(ok=True)

@app.post('/api/log')
def log():
    x=payload()
    if not x.get('session_id') or not x.get('action'):return fail('Нет session_id или action')
    event_log(x)
    return jsonify(ok=True)
# Lab 6 duration observations and live events remain distinguishable by record_type.

@app.get('/testing/lab6')
def lab6_results_page():
    if not LAB6_JSONL.exists():
        return fail('Набор данных ЛР6 не найден', 404)
    records = []
    with LAB6_JSONL.open(encoding='utf-8') as source_file:
        for line in source_file:
            if line.strip():
                records.append(json.loads(line))
    by_scenario = {}
    for item in records:
        by_scenario.setdefault(item['scenario_id'], []).append(item)
    # Read new, actually recorded UI actions from the same combined export file.
    recent_events = []
    if UNIFIED_LOG.exists():
        with UNIFIED_LOG.open(encoding='utf-8') as unified_file:
            for line in unified_file:
                if not line.strip():
                    continue
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if item.get('record_type') == 'ui_event':
                    recent_events.append(item)
    return render_template('lab6_results.html', page='testing', title='Результаты ЛР №6',
                           current_role=actor_role(), current_actor=actor_id(),
                           by_scenario=by_scenario, total=len(records),
                           recent_events=recent_events[-20:][::-1], events_total=len(recent_events))

@app.get('/api/lab6/observations.jsonl')
def lab6_download():
    # Compatibility with old bookmarks: both URLs return the same file.
    return redirect(url_for('log_export'))

@app.get('/testing/lab6/download')
def lab6_download_legacy():
    return redirect(url_for('log_export'))

import json
from flask import Response

@app.get("/api/log/export")
def log_export():
    path = Path(__file__).resolve().parent / "logs" / "atelier_journal.jsonl"

    if not path.exists():
        return "Журнал не найден", 404

    output = []

    with path.open("r", encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue

            record = json.loads(line)

            if record.get("record_type") == "scenario_duration_observation":
                output.append({
                    "record_type": record.get("record_type"),
                    "scenario_id": record.get("scenario_id"),
                    "participant_id": record.get("participant_id"),
                    "duration_seconds": record.get("duration_seconds"),
                    "goms_seconds": record.get("goms_seconds"),
                })

    return Response(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in output) + "\n",
        mimetype="application/x-ndjson",
        headers={
            "Content-Disposition": 'attachment; filename="atelier_results.jsonl"'
        },
    )

if __name__=='__main__':app.run(debug=True,port=5000)
