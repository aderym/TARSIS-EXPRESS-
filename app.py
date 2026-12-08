import os, sqlite3, secrets, hashlib, hmac, html, json, re, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlsplit, parse_qs, urlencode
from http.cookies import SimpleCookie
from pathlib import Path
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
BASE=Path(__file__).parent; DATA=Path(os.getenv('DATA_DIR',str(BASE/'data'))); DATA.mkdir(parents=True,exist_ok=True)
DB=DATA/'tarsis.sqlite'; ROLES=['admin','employee','client','seller','store','driver','accountant']; STATES=['Recibido','Preparado','Enviado','En El Salvador','Entregado']; ORDER_STATES=['Pendiente','Confirmado','En preparación','Enviado','Entregado','Cancelado','Reembolsado']; E=lambda x:html.escape(str(x if x is not None else ''),quote=True)
def db():
 c=sqlite3.connect(DB,timeout=15); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
def hashpw(p,s=None):
 s=s or secrets.token_hex(16); return s+':'+hashlib.scrypt(p.encode(),salt=bytes.fromhex(s),n=16384,r=8,p=1).hex()
def verify(p,h):
 try:return hmac.compare_digest(hashpw(p,h.split(':')[0]),h)
 except:return False
def cents(v):
 d=Decimal(str(v)); assert d.is_finite() and 0<=d<=100000000; return int((d*100).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
def money(n):return f'${n/100:,.2f}'
def init():
 with db() as c:
  c.executescript('''PRAGMA journal_mode=WAL;
 CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,username TEXT UNIQUE COLLATE NOCASE,password TEXT,role TEXT,name TEXT,email TEXT,locker TEXT UNIQUE,commission INTEGER DEFAULT 60,active INTEGER DEFAULT 1,created TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id INTEGER REFERENCES users(id),csrf TEXT,expires INTEGER);
 CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
 CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY,store_id INTEGER REFERENCES users(id),name TEXT,description TEXT,category TEXT,origin TEXT,cost INTEGER,extra INTEGER,price INTEGER,stock INTEGER,image TEXT,approved INTEGER DEFAULT 0,commission INTEGER,created TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS packages(id INTEGER PRIMARY KEY,client_id INTEGER REFERENCES users(id),tracking TEXT UNIQUE,weight REAL,length REAL,width REAL,height REAL,value INTEGER,photo TEXT,status TEXT DEFAULT 'Recibido',created TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS shipments(id INTEGER PRIMARY KEY,client_id INTEGER REFERENCES users(id),mode TEXT,weight REAL,charge INTEGER,cost INTEGER DEFAULT 0,tax INTEGER DEFAULT 0,paid INTEGER DEFAULT 0,status TEXT DEFAULT 'Solicitado',created TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS shipment_items(package_id INTEGER PRIMARY KEY REFERENCES packages(id),shipment_id INTEGER REFERENCES shipments(id));
 CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY,client_id INTEGER REFERENCES users(id),seller_id INTEGER REFERENCES users(id),status TEXT DEFAULT 'Pendiente',total INTEGER,paid INTEGER DEFAULT 0,created TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS order_items(id INTEGER PRIMARY KEY,order_id INTEGER REFERENCES orders(id),product_id INTEGER REFERENCES products(id),store_id INTEGER REFERENCES users(id),qty INTEGER,price INTEGER,cost INTEGER,commission INTEGER,pickup INTEGER DEFAULT 0);
 CREATE TABLE IF NOT EXISTS cart(client_id INTEGER REFERENCES users(id),product_id INTEGER REFERENCES products(id),seller_id INTEGER NOT NULL DEFAULT 0,qty INTEGER NOT NULL CHECK(qty>0),PRIMARY KEY(client_id,product_id,seller_id));
 CREATE TABLE IF NOT EXISTS catalog(seller_id INTEGER REFERENCES users(id),product_id INTEGER REFERENCES products(id),PRIMARY KEY(seller_id,product_id));
 CREATE TABLE IF NOT EXISTS withdrawals(id INTEGER PRIMARY KEY,seller_id INTEGER REFERENCES users(id),amount INTEGER,status TEXT DEFAULT 'Pendiente',created TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id),message TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,user_id INTEGER,action TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS applications(id INTEGER PRIMARY KEY,name TEXT,email TEXT,kind TEXT,message TEXT,status TEXT DEFAULT 'Pendiente',created TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS claims(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id),order_id INTEGER REFERENCES orders(id),message TEXT,status TEXT DEFAULT 'Pendiente',created TEXT DEFAULT CURRENT_TIMESTAMP);
 ''')
  for k,v in {'name':'TARSIS EXPRESS','shop':'TARSIS SHOP','contact':'','address':'','logo':'/static/logo.png','air_rate':'9','sea_rate':'5','volumetric_divisor':'139','accent':'#ef7925'}.items():c.execute('INSERT OR IGNORE INTO settings VALUES(?,?)',(k,v))
  if not c.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():
   pw=os.getenv('ADMIN_PASSWORD','101010'); c.execute('INSERT INTO users(username,password,role,name,email) VALUES(?,?,?,?,?)',('tarsisexpress',hashpw(pw),'admin','Administrador',''))
  c.execute('DELETE FROM sessions WHERE expires<?',(int(time.time()),))

def settings(c):return dict(c.execute('SELECT key,value FROM settings').fetchall())
def field(n,label,typ='text',value='',required=True):return f'<label>{E(label)}<input name="{E(n)}" type="{typ}" value="{E(value)}" {"required" if required else ""} {"step=\"any\" min=\"0\"" if typ=="number" else ""}></label>'
def select(n,label,opts):return f'<label>{E(label)}<select name="{E(n)}">'+''.join(f'<option value="{E(v)}">{E(t)}</option>' for v,t in opts)+'</select></label>'
def form(action,csrf,body,label='Guardar'):return f'<form method="post" action="/action/{action}" class="form"><input type="hidden" name="csrf" value="{E(csrf)}">{body}<button>{E(label)}</button></form>'
def hidden(n,v):return f'<input type="hidden" name="{E(n)}" value="{E(v)}">'
def table(headers,rows):return '<div class="tablewrap"><table><thead><tr>'+''.join(f'<th>{E(h)}</th>' for h in headers)+'</tr></thead><tbody>'+(''.join('<tr>'+''.join(f'<td>{v}</td>' for v in row)+'</tr>' for row in rows) or f'<tr><td colspan="{len(headers)}">No hay registros.</td></tr>')+'</tbody></table></div>'
def panel(title,body):return f'<section><h2>{E(title)}</h2>{body}</section>'
def notify(c,uid,msg):c.execute('INSERT INTO notifications(user_id,message) VALUES(?,?)',(uid,msg))
def audit(c,u,msg):c.execute('INSERT INTO audit(user_id,action) VALUES(?,?)',(u['id'],msg))
def usersel(c,role,name='client_id'):return select(name,'Cuenta',[(r['id'],r['name']+' · '+r['username']) for r in c.execute('SELECT * FROM users WHERE role=? AND active=1',(role,))])
def require(ok):
 if not ok:raise PermissionError('No autorizado')
def integer(v,lo=0,hi=100000):
 x=int(v); assert lo<=x<=hi; return x
def num(v):
 x=float(v); assert 0<=x<=100000; return x
def safeimg(v):return v if v.startswith('https://') or v.startswith('/static/') else ''
NAV={'admin':[('dashboard','Resumen'),('users','Usuarios'),('shop','TARSIS SHOP'),('products','Productos'),('reports','Reportes'),('packages','Paquetes'),('shipments','Envíos'),('orders','Pedidos'),('finance','Finanzas'),('applications','Afiliaciones'),('claims','Reclamos'),('settings','Configuración'),('audit','Auditoría')], 'employee':[('dashboard','Resumen'),('packages','Paquetes'),('shipments','Envíos'),('orders','Pedidos')], 'client':[('dashboard','Mi casillero'),('shop','TARSIS SHOP'),('cart','Mi carrito'),('packages','Mis paquetes'),('shipments','Mis envíos'),('orders','Mis compras'),('claims','Reclamos')], 'seller':[('dashboard','Resumen'),('catalog','Mi catálogo'),('orders','Mis ventas'),('finance','Mis comisiones')], 'store':[('dashboard','Resumen'),('products','Mis productos'),('orders','Pedidos')], 'driver':[('dashboard','Resumen'),('shipments','Envíos')], 'accountant':[('dashboard','Resumen'),('finance','Finanzas'),('orders','Pedidos')]}
class App(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def send(self,body,status=200,typ='text/html; charset=utf-8',headers=None):
  self.send_response(status); self.send_header('Content-Type',typ); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('X-Frame-Options','DENY'); self.send_header('Referrer-Policy','same-origin'); self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' https:; style-src 'self' 'unsafe-inline'; script-src 'self'; form-action 'self'; frame-ancestors 'none'"); self.send_header('Cache-Control','no-store');
  for k,v in (headers or {}).items():self.send_header(k,v)
  self.end_headers(); self.wfile.write(body.encode() if isinstance(body,str) else body)
 def redirect(self,url,headers=None):self.send('',303,headers={'Location':url,**(headers or {})})
 def identity(self,c):
  co=SimpleCookie(self.headers.get('Cookie','')); token=co['sid'].value if 'sid' in co else ''; return c.execute('SELECT u.*,s.csrf,s.token FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires>? AND u.active=1',(token,int(time.time()))).fetchone()
 def page(self,c,u,title,body):
  s=settings(c); nav= NAV[u['role']] if u else [('shop','TARSIS SHOP'),('apply','Solicitar cuenta'),('login','Iniciar sesión')]; links=''.join(f'<a href="/{a}">{E(b)}</a>' for a,b in nav); extra=f'<a href="/notifications">Notificaciones</a><a href="/profile">Mi perfil</a>'+form('logout',u['csrf'],'','Salir') if u else ''; logo=safeimg(s['logo']) or '/static/logo.png'; accent=s['accent'] if re.fullmatch('#[0-9a-fA-F]{6}',s['accent']) else '#ef7925'; self.send(f'<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{E(title)} · {E(s["name"])}</title><link rel="stylesheet" href="/static/style.css"><script defer src="/static/app.js"></script></head><body style="--accent:{accent}"><header><a class="brand" href="/"> <img src="{E(logo)}" alt="Logo"> <b>{E(s["name"])}</b></a><div class="top"><span>{E(u["name"]) if u else "USA → El Salvador"}</span><button id="theme" type="button" aria-label="Cambiar tema">◐</button></div></header><div class="shell"><aside>{links}{extra}</aside><main><div class="eyebrow">LOGISTICS / MARKETPLACE</div><h1>{E(title)}</h1>{body}</main></div><footer>{E(s["name"])} · {E(s["contact"])} · {E(s["address"])}</footer></body></html>')
 def do_GET(self):
  p=urlsplit(self.path); path=p.path.strip('/') or 'home'; q=parse_qs(p.query)
  if path in ['static/logo.png','static/style.css','static/app.js']:
   f=BASE/path; return self.send(f.read_bytes(),typ={'png':'image/png','css':'text/css','js':'text/javascript'}[f.suffix[1:]])
  try:
   with db() as c:
    u=self.identity(c); s=settings(c); csrf=u['csrf'] if u else ''
    if path=='home':
     if u:return self.redirect('/dashboard')
     return self.page(c,u,s['name'],'<div class="hero landing"><small>ESTADOS UNIDOS · EL SALVADOR</small><h2>Tu mundo, más cerca.</h2><p>Compra en Estados Unidos, recibe en tu casillero y envía a El Salvador. Descubre productos y oportunidades de negocio en TARSIS SHOP.</p><a class="button" href="/shop">Explorar marketplace</a> <a class="button secondary" href="/login">Mi cuenta</a></div><div class="business-grid"><article><small>LOGÍSTICA</small><h3>Casillero internacional</h3><p>Recibe y consolida tus compras en Estados Unidos.</p><a href="/apply">Solicitar casillero →</a></article><article><small>COMERCIO</small><h3>TARSIS SHOP</h3><p>Productos nacionales e internacionales.</p><a href="/shop">Comprar →</a></article><article><small>EMPRENDIMIENTO</small><h3>Vende sin inventario</h3><p>Crea tu catálogo y gana comisiones por ventas confirmadas.</p><a href="/apply">Solicitar afiliación →</a></article><article><small>TIENDAS</small><h3>Únete a nuestra red</h3><p>Publica tu catálogo y recibe pedidos en El Salvador.</p><a href="/apply">Afiliar mi negocio →</a></article></div>')
    if path=='login':
     if u:return self.redirect('/dashboard')
     return self.page(c,u,'Iniciar sesión','<div class="login-layout"><div class="login-intro"><small>PORTAL EMPRESARIAL</small><h2>Tu negocio, sin fronteras.</h2><p>Gestiona compras, casilleros, envíos, tiendas y oportunidades comerciales desde una sola plataforma.</p><div class="feature-list"><span>01 · Logística internacional</span><span>02 · Marketplace nacional e internacional</span><span>03 · Red de vendedores y tiendas</span></div></div>'+panel('Acceso privado',form('login','',field('username','Usuario')+field('password','Contraseña','password'),'Iniciar sesión')+'<p>¿Necesitas una cuenta? <a href="/apply">Solicita acceso a TARSIS EXPRESS</a>.</p><p>'+E(s['contact'])+'</p>')+'</div>')
    if path=='apply':return self.page(c,u,'Solicitar afiliación',panel('Contacto',form('apply','',field('name','Nombre')+field('email','Correo','email')+select('kind','Tipo de cuenta',[(x,x) for x in ['client','seller','store']])+field('message','Información de contacto y negocio'),'Enviar solicitud')))
    if path=='shop' or path.startswith('vendedor/') or path.startswith('tienda/'):
     sql='SELECT p.*,u.name AS store_name FROM products p LEFT JOIN users u ON u.id=p.store_id WHERE p.approved=1 AND p.stock>0'; args=[]; seller=''
     if path.startswith('vendedor/'):
      r=c.execute("SELECT id FROM users WHERE username=? AND role='seller' AND active=1",(path.split('/')[1],)).fetchone(); require(r); seller=r['id']; sql+=' AND p.id IN (SELECT product_id FROM catalog WHERE seller_id=?)'; args.append(seller)
     if path.startswith('tienda/'):
      sql+=' AND u.username=? AND u.active=1'; args.append(path.split('/')[1])
     search=q.get('q',[''])[0]; origin=q.get('origin',[''])[0]
     if search:sql+=' AND (p.name LIKE ? OR p.description LIKE ? OR p.category LIKE ?)'; args.extend(['%'+search+'%']*3)
     if origin in ['Nacional','Internacional']:sql+=' AND p.origin=?'; args.append(origin)
     rows=c.execute(sql,args).fetchall(); cards=''
     for r in rows:
      image=f'<img src="{E(safeimg(r["image"]))}" alt="Producto" loading="lazy">' if safeimg(r['image']) else '<div class="placeholder">▧</div>'
      purchase=form('cart_add',csrf,hidden('product_id',r['id'])+hidden('seller_id',seller)+field('qty','Cantidad','number',1),'Agregar al carrito') if u and u['role']=='client' else '<a class="button" href="/login">Acceder para comprar</a>'
      cards+=f'<article class="product">{image}<small>{E(r["origin"])} · {E(r["category"])}</small><h3>{E(r["name"])}</h3><p>{E(r["description"])}</p><strong>{money(r["price"])}</strong><p>Disponibles: {r["stock"]}</p>{purchase}</article>'
     return self.page(c,u,s['shop'],f'<div class="hero"><small>COMPRAS SIN FRONTERAS</small><h2>Compra local.<br>Compra internacional.</h2><p>Tu conexión comercial entre Estados Unidos y El Salvador.</p></div><form method="get" class="filters">{field("q","Buscar",value=search,required=False)}{select("origin","Origen",[("","Todos"),("Nacional","Nacional"),("Internacional","Internacional")])}<button>Buscar</button></form><div class="products">{cards or "<p>El catálogo está listo para recibir productos aprobados.</p>"}</div>')
    if not u:return self.redirect('/login')
    if path=='reports.csv':
     require(u['role']=='admin')
     import csv,io
     days=integer(q.get('period',['30'])[0],1,366)
     out=io.StringIO(); writer=csv.writer(out); writer.writerow(['Fecha','Pedidos','Ingresos USD','Costos USD','Comisiones USD','Margen USD'])
     for r in c.execute("SELECT date(o.created),COUNT(DISTINCT o.id),SUM(i.price*i.qty),SUM(i.cost*i.qty),SUM(i.commission) FROM orders o JOIN order_items i ON i.order_id=o.id WHERE o.status='Entregado' AND o.paid>=o.total AND o.created>=datetime('now',?) GROUP BY date(o.created)",('-'+str(days)+' days',)):
      writer.writerow([r[0],r[1],r[2]/100,r[3]/100,r[4]/100,(r[2]-r[3]-r[4])/100])
     return self.send(out.getvalue(),typ='text/csv; charset=utf-8',headers={'Content-Disposition':'attachment; filename="tarsis-report.csv"'})
    role=u['role']; admin=role=='admin'; staff=role in ('admin','employee'); allowed={a for a,b in NAV[role]}|{'notifications','profile'}; require(path in allowed)
    body=''
    if path=='dashboard':
     if admin:
      stats=[('Clientes',c.execute("SELECT count(*) FROM users WHERE role='client'").fetchone()[0]),('Productos',c.execute('SELECT count(*) FROM products').fetchone()[0]),('Pedidos',c.execute('SELECT count(*) FROM orders').fetchone()[0]),('Paquetes',c.execute('SELECT count(*) FROM packages').fetchone()[0])]; body='<div class="metrics">'+''.join(f'<article><small>{a}</small><strong>{b}</strong></article>' for a,b in stats)+'</div>'
     if role=='client':body=panel('Tu dirección de casillero',f'<h3>{E(u["name"])} · {E(u["locker"])}</h3><p>{E(s["address"]) or "Dirección pendiente de configurar por administración."}</p><p>Incluye tu número de casillero en todas tus compras.</p>')
     if role=='seller':body=panel('Tu enlace comercial',f'<a href="/vendedor/{E(u["username"])}">/vendedor/{E(u["username"])}</a>')
     if role=='store':body=panel('Tu tienda pública',f'<a href="/tienda/{E(u["username"])}">/tienda/{E(u["username"])}</a>')
     if admin:
       body+= '<div class="dashboard-banner"><small>CENTRO DE CONTROL</small><h2>Operaciones TARSIS EXPRESS</h2><p>Supervisa logística, ventas, afiliaciones y finanzas en tiempo real.</p><a class="button" href="/orders">Ver pedidos</a> <a class="button secondary" href="/packages">Gestionar paquetes</a></div>'
       body+=panel('Áreas de negocio','<div class="business-grid"><article><small>01 / LOGÍSTICA</small><h3>Casillero internacional</h3><p>Recepción, consolidación, transporte y seguimiento.</p><a href="/packages">Paquetes</a> · <a href="/shipments">Envíos</a></article><article><small>02 / COMERCIO</small><h3>TARSIS SHOP</h3><p>Productos nacionales e internacionales, inventario y ventas.</p><a href="/products">Productos</a> · <a href="/orders">Pedidos</a></article><article><small>03 / RED COMERCIAL</small><h3>Vendedores y tiendas</h3><p>Afiliaciones, cuentas, comisiones y retiros.</p><a href="/users">Usuarios</a> · <a href="/applications">Solicitudes</a></article><article><small>04 / ADMINISTRACIÓN</small><h3>Finanzas y control</h3><p>Ingresos, ganancias y auditoría de operaciones.</p><a href="/finance">Finanzas</a> · <a href="/audit">Auditoría</a></article></div>')
      body+=panel('Centro de operaciones','<div class="tiles">'+''.join(f'<a href="/{a}">{E(b)} <span>→</span></a>' for a,b in NAV[role] if a!='dashboard')+'</div>')
    elif path=='users':
     body=panel('Crear cuenta',form('user',csrf,field('username','Usuario')+field('name','Nombre')+field('email','Correo','email')+field('password','Contraseña temporal','password')+select('role','Rol',[(r,r) for r in ROLES if r!='admin'])+field('commission','Comisión %','number',60),'Crear cuenta'))
     body+=panel('Usuarios',table(['Usuario','Nombre','Rol','Casillero','Comisión','Estado / modificar'],[[E(r['username']),E(r['name']),E(r['role']),E(r['locker']),E(r['commission'])+'%',form('user_update',csrf,hidden('id',r['id'])+field('commission','Comisión','number',r['commission'])+select('active','Estado',[(r['active'],'Activo' if r['active'] else 'Suspendido'),(1-r['active'],'Suspendido' if r['active'] else 'Activo')])) if r['role']!='admin' else 'Principal'] for r in c.execute('SELECT * FROM users')]))
    elif path=='cart':
     require(role=='client')
     rs=c.execute('SELECT ca.*,p.name,p.price,p.stock,p.approved FROM cart ca JOIN products p ON p.id=ca.product_id WHERE ca.client_id=?',(u['id'],)).fetchall()
     body=panel('Mi carrito',table(['Producto','Precio','Cantidad','Subtotal','Acción'],[[E(r['name']),money(r['price']),str(r['qty']),money(r['price']*r['qty']),form('cart_remove',csrf,hidden('product_id',r['product_id'])+hidden('seller_id',r['seller_id']),'Eliminar')] for r in rs]))
     if rs:body+=panel('Resumen del pedido','<h2>'+money(sum(r['price']*r['qty'] for r in rs))+'</h2><p>El precio y la disponibilidad se validan al confirmar. Pago sujeto a confirmación administrativa.</p>'+form('checkout',csrf,'','Confirmar pedido'))
     body+='<a class="button" href="/shop">Seguir comprando</a>'
    elif path=='reports':
     require(admin)
     period=q.get('period',['30'])[0]; days=integer(period,1,366); since='-'+str(days)+' days'
     rows=c.execute("SELECT date(o.created) AS day,COUNT(DISTINCT o.id) AS orders,SUM(i.price*i.qty) AS revenue,SUM(i.cost*i.qty) AS costs,SUM(i.commission) AS commissions FROM orders o JOIN order_items i ON i.order_id=o.id WHERE o.status='Entregado' AND o.paid>=o.total AND o.created>=datetime('now',?) GROUP BY date(o.created) ORDER BY day DESC",(since,)).fetchall()
     body=panel('Periodo','<form method="get" class="filters">'+select('period','Días',[('1','Hoy (últimas 24 horas)'),('7','7 días'),('30','30 días'),('365','365 días')])+'<button>Consultar</button></form><p>Periodo consultado: '+str(days)+' días. Ventas entregadas y pagadas.</p>')
     body+=panel('Resultados comerciales',table(['Fecha','Pedidos','Ingresos','Costos','Comisiones','Margen'],[[E(r['day']),str(r['orders']),money(r['revenue']),money(r['costs']),money(r['commissions']),money(r['revenue']-r['costs']-r['commissions'])] for r in rows]))
     body+='<a class="button" href="/reports.csv?period='+str(days)+'">Descargar CSV</a>'
    elif path=='products':
     body=panel('Nuevo producto',form('product',csrf,(select('store_id','Tienda',[('','TARSIS')]+[(r['id'],r['name']) for r in c.execute("SELECT * FROM users WHERE role='store'")]) if admin else '')+field('name','Producto')+field('description','Descripción')+field('category','Categoría')+select('origin','Origen',[(x,x) for x in ['Nacional','Internacional']])+field('cost','Costo USD','number',0)+field('extra','Gastos USD','number',0)+field('price','Precio USD','number',0)+field('stock','Inventario','number',0)+field('image','URL HTTPS de imagen',required=False)+(field('commission','Comisión específica % (vacío = vendedor)','number','',False) if admin else ''),'Crear producto'))
     rs=c.execute('SELECT * FROM products'+('' if admin else ' WHERE store_id=?'),() if admin else (u['id'],)).fetchall(); body+=panel('Inventario',table(['Producto','Origen','Precio','Stock','Aprobación','Actualizar'],[[E(r['name']),E(r['origin']),money(r['price']),E(r['stock']),'Publicado' if r['approved'] else 'Pendiente',form('product_update',csrf,hidden('id',r['id'])+field('name','Nombre',value=r['name'])+field('price','Precio','number',r['price']/100)+field('stock','Inventario','number',r['stock'])+(select('approved','Publicación',[(r['approved'],'Publicado' if r['approved'] else 'Oculto'),(1-r['approved'],'Oculto' if r['approved'] else 'Publicado')]) if admin else '' ))] for r in rs]))
    elif path=='packages':
     if staff:body=panel('Recepción de mercancía',form('package',csrf,usersel(c,'client')+field('tracking','Tracking')+field('weight','Peso lb','number')+field('length','Largo in','number')+field('width','Ancho in','number')+field('height','Alto in','number')+field('value','Valor USD','number')+field('photo','URL HTTPS fotografía',required=False),'Registrar paquete'))
     rs=c.execute('SELECT p.*,u.locker FROM packages p JOIN users u ON u.id=p.client_id'+('' if staff else ' WHERE p.client_id=?'),() if staff else (u['id'],)).fetchall(); body+=panel('Paquetes',table(['Tracking','Casillero','Peso','Dimensiones','Valor','Estado','Foto'],[[E(r['tracking']),E(r['locker']),E(r['weight'])+' lb',E(f"{r['length']} × {r['width']} × {r['height']}"),money(r['value']),E(r['status']),f'<a href="{E(safeimg(r["photo"]))}">Ver</a>' if safeimg(r['photo']) else '—'] for r in rs]))
     if role=='client':body+=panel('Solicitar consolidación',form('shipment',csrf,''.join(f'<label class="check"><input type="checkbox" name="package" value="{r["id"]}">{E(r["tracking"])} · {r["weight"]} lb</label>' for r in rs if r['status']=='Recibido' and not c.execute('SELECT 1 FROM shipment_items WHERE package_id=?',(r['id'],)).fetchone())+select('mode','Transporte',[('air','Aéreo'),('sea','Marítimo')]),'Solicitar envío'))
    elif path=='shipments':
     rs=c.execute('SELECT * FROM shipments'+(' WHERE client_id=?' if role=='client' else ''),(u['id'],) if role=='client' else ()).fetchall(); body=panel('Envíos y rastreo',table(['Envío','Modo','Peso facturable','Total','Pago','Estado'],[[str(r['id']),E(r['mode']),E(r['weight'])+' lb',money(r['charge']),money(r['paid']),form('shipment_update',csrf,hidden('id',r['id'])+select('status','Estado',[(r['status'],r['status'])]+[(x,x) for x in STATES if x!=r['status']])+(field('paid','Pago USD','number',r['paid']/100)+field('cost','Costo USD','number',r['cost']/100)+field('tax','Impuesto USD','number',r['tax']/100) if admin else '')) if staff else E(r['status'])] for r in rs]))
    elif path=='catalog':
     rs=c.execute('SELECT * FROM products WHERE approved=1 AND stock>0').fetchall(); body=panel('Selecciona productos',table(['Producto','Precio','Ganancia estimada','Catálogo'],[[E(r['name']),money(r['price']),money(max(0,r['price']-r['cost']-r['extra'])*(r['commission'] if r['commission'] is not None else u['commission'])//100),form('catalog',csrf,hidden('id',r['id']),'Quitar' if c.execute('SELECT 1 FROM catalog WHERE seller_id=? AND product_id=?',(u['id'],r['id'])).fetchone() else 'Agregar')] for r in rs]))
    elif path=='orders':
     sql='SELECT DISTINCT o.* FROM orders o JOIN order_items i ON i.order_id=o.id'; args=(); where={'client':'o.client_id','seller':'o.seller_id','store':'i.store_id'}.get(role)
     if where:sql+=' WHERE '+where+'=?'; args=(u['id'],)
     rs=c.execute(sql,args).fetchall(); rows=[]
     for r in rs:
      items=c.execute('SELECT i.*,p.name FROM order_items i JOIN products p ON p.id=i.product_id WHERE order_id=?'+(' AND i.store_id=?' if role=='store' else ''),(r['id'],u['id']) if role=='store' else (r['id'],)).fetchall(); detail='; '.join(E(i['name'])+' × '+str(i['qty']) for i in items)
      actions=E(r['status'])
      if admin or role=='accountant':actions=form('order_update',csrf,hidden('id',r['id'])+select('status','Estado',[(r['status'],r['status'])]+[(x,x) for x in ORDER_STATES if x!=r['status']])+field('paid','Pago USD','number',r['paid']/100))
      if role=='store':actions+=''.join(form('pickup',csrf,hidden('id',i['id']),'Recogida solicitada' if i['pickup'] else 'Solicitar recogida') for i in items)
      if staff or role=='accountant':detail+=''.join('<br>Recogida solicitada' for i in items if i['pickup'])
      rows.append([str(r['id']),detail,money(sum(i['price']*i['qty'] for i in items)),actions])
     body=panel('Pedidos',table(['Pedido','Productos','Importe','Estado'],rows))
    elif path=='finance':
     if role=='seller':
      earned=c.execute("SELECT COALESCE(SUM(i.commission),0) FROM order_items i JOIN orders o ON o.id=i.order_id WHERE o.seller_id=? AND o.status='Entregado' AND o.paid>=o.total",(u['id'],)).fetchone()[0]; used=c.execute("SELECT COALESCE(SUM(amount),0) FROM withdrawals WHERE seller_id=? AND status!='Rechazado'",(u['id'],)).fetchone()[0]; body=panel('Saldo disponible',f'<h2>{money(max(0,earned-used))}</h2>'+form('withdraw',csrf,field('amount','Monto USD','number'),'Solicitar retiro')); rs=c.execute('SELECT * FROM withdrawals WHERE seller_id=?',(u['id'],))
     else:
      rev=c.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE status='Entregado' AND paid>=total").fetchone()[0]; costs=c.execute("SELECT COALESCE(SUM(i.cost*i.qty+i.commission),0) FROM order_items i JOIN orders o ON o.id=i.order_id WHERE o.status='Entregado' AND o.paid>=o.total").fetchone()[0]; body=panel('Ventas entregadas y pagadas',f'<div class="metrics"><article><small>Ingresos</small><strong>{money(rev)}</strong></article><article><small>Margen tras comisiones</small><strong>{money(rev-costs)}</strong></article></div>'); rs=c.execute('SELECT * FROM withdrawals')
     body+=panel('Retiros',table(['Vendedor','Monto','Estado'],[[str(r['seller_id']),money(r['amount']),form('withdraw_update',csrf,hidden('id',r['id'])+select('status','Estado',[(x,x) for x in ['Pendiente','Aprobado','Pagado','Rechazado']])) if admin and r['status'] not in ['Pagado','Rechazado'] else E(r['status'])] for r in rs]))
    elif path=='applications':body=panel('Solicitudes',table(['Nombre','Correo','Tipo','Mensaje','Estado'],[[E(r['name']),E(r['email']),E(r['kind']),E(r['message']),form('application_update',csrf,hidden('id',r['id'])+select('status','Estado',[(x,x) for x in ['Pendiente','Aprobada','Rechazada']]))] for r in c.execute('SELECT * FROM applications')]))
    elif path=='claims':
     if role=='client':body=panel('Nuevo reclamo',form('claim',csrf,select('order_id','Pedido',[(r['id'],'Pedido '+str(r['id'])) for r in c.execute('SELECT id FROM orders WHERE client_id=?',(u['id'],))])+field('message','Motivo'),'Enviar'))
     body+=panel('Reclamos',table(['Pedido','Mensaje','Estado'],[[str(r['order_id']),E(r['message']),form('claim_update',csrf,hidden('id',r['id'])+select('status','Estado',[(x,x) for x in ['Pendiente','En revisión','Resuelto']])) if admin else E(r['status'])] for r in c.execute('SELECT * FROM claims'+('' if admin else ' WHERE user_id=?'),() if admin else (u['id'],))]))
    elif path=='settings':body=panel('Identidad y tarifas',form('settings',csrf,''.join(field(k,l,value=s[k],required=k not in ['contact','address']) for k,l in [('name','Nombre del sitio'),('shop','Nombre tienda'),('logo','URL del logotipo'),('accent','Color hexadecimal'),('contact','Contacto'),('address','Dirección de bodega'),('air_rate','Tarifa aérea USD/lb'),('sea_rate','Tarifa marítima USD/lb'),('volumetric_divisor','Divisor volumétrico')]))+'<p>Las tarifas iniciales son valores de demostración: verifica las tarifas comerciales antes de operar.</p>')
    elif path=='audit':body=panel('Registro administrativo',table(['Usuario','Acción','Fecha'],[[E(r['user_id']),E(r['action']),E(r['created'])] for r in c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT 200')]))
    elif path=='notifications':body=panel('Notificaciones',table(['Mensaje','Fecha'],[[E(r['message']),E(r['created'])] for r in c.execute('SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC',(u['id'],))]))
    elif path=='profile':body=panel('Cambiar contraseña',form('password',csrf,field('old','Contraseña actual','password')+field('new','Nueva contraseña (mínimo 12 caracteres)','password')))
    return self.page(c,u,dict(NAV[role]).get(path,path.capitalize()),body)
  except PermissionError:self.send('Acceso denegado',403)
  except Exception as e:print(repr(e),flush=True); self.send('Error interno',500)
 def do_POST(self):
  action=urlsplit(self.path).path.removeprefix('/action/'); dest={'user':'users','user_update':'users','product':'products','product_update':'products','package':'packages','shipment':'shipments','shipment_update':'shipments','buy':'orders','cart_add':'cart','cart_remove':'cart','checkout':'orders','order_update':'orders','pickup':'orders','catalog':'catalog','withdraw':'finance','withdraw_update':'finance','application_update':'applications','claim':'claims','claim_update':'claims','settings':'settings','password':'profile'}.get(action,'dashboard')
  try:
   size=int(self.headers.get('Content-Length','0')); assert 0<size<65536; f=parse_qs(self.rfile.read(size).decode(),keep_blank_values=True); g=lambda k,d='':f.get(k,[d])[0]; origin=self.headers.get('Origin'); host=self.headers.get('Host'); require(not origin or urlsplit(origin).netloc==host); 
   with db() as c:
    if action=='login':
     u=c.execute('SELECT * FROM users WHERE username=? AND active=1',(g('username'),)).fetchone()
     if not u or not verify(g('password'),u['password']):return self.send('Usuario o contraseña incorrectos. <a href="/login">Volver</a>',401)
     token=secrets.token_urlsafe(32); c.execute('INSERT INTO sessions VALUES(?,?,?,?)',(token,u['id'],secrets.token_urlsafe(24),int(time.time())+43200)); c.commit(); return self.redirect('/dashboard',{'Set-Cookie':f'sid={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age=43200'+('; Secure' if os.getenv('SECURE_COOKIE')=='1' else '')})
    if action=='apply':
     require(g('kind') in ['client','seller','store']); c.execute('INSERT INTO applications(name,email,kind,message) VALUES(?,?,?,?)',(g('name')[:200],g('email')[:200],g('kind'),g('message')[:2000])); c.commit(); return self.send('Solicitud recibida. La administración se pondrá en contacto contigo. <a href="/">Volver</a>')
    u=self.identity(c); require(u and hmac.compare_digest(g('csrf'),u['csrf'])); role=u['role']; admin=role=='admin'; staff=role in ['admin','employee']; c.execute('BEGIN IMMEDIATE')
    if action=='logout':c.execute('DELETE FROM sessions WHERE token=?',(u['token'],)); c.commit(); return self.redirect('/login',{'Set-Cookie':'sid=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax'})
    if action=='password':
     require(verify(g('old'),u['password'])); assert 12<=len(g('new'))<=128; c.execute('UPDATE users SET password=? WHERE id=?',(hashpw(g('new')),u['id'])); c.execute('DELETE FROM sessions WHERE user_id=? AND token!=?',(u['id'],u['token']))
    elif action=='user':
     require(admin); assert g('role') in ROLES[1:] and re.fullmatch('[a-zA-Z0-9_-]{3,40}',g('username')) and 8<=len(g('password'))<=128; locker='TE-'+secrets.token_hex(5).upper() if g('role')=='client' else None; c.execute('INSERT INTO users(username,password,role,name,email,locker,commission) VALUES(?,?,?,?,?,?,?)',(g('username'),hashpw(g('password')),g('role'),g('name'),g('email'),locker,integer(g('commission'),0,100)))
    elif action=='user_update':
     require(admin); c.execute("UPDATE users SET active=?,commission=? WHERE id=? AND role!='admin'",(integer(g('active'),0,1),integer(g('commission'),0,100),integer(g('id'))))
    elif action=='product':
     require(admin or role=='store'); store=integer(g('store_id')) if admin and g('store_id') else (u['id'] if role=='store' else None); assert not store or c.execute("SELECT 1 FROM users WHERE id=? AND role='store'",(store,)).fetchone(); assert g('origin') in ['Nacional','Internacional']; c.execute('INSERT INTO products(store_id,name,description,category,origin,cost,extra,price,stock,image,commission) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(store,g('name'),g('description'),g('category'),g('origin'),cents(g('cost')),cents(g('extra')),cents(g('price')),integer(g('stock')),safeimg(g('image')),integer(g('commission'),0,100) if admin and g('commission') else None))
    elif action=='product_update':
     require(admin or role=='store'); r=c.execute('SELECT * FROM products WHERE id=?',(integer(g('id')),)).fetchone(); require(r and (admin or r['store_id']==u['id'])); c.execute('UPDATE products SET name=?,price=?,stock=?,approved=? WHERE id=?',(g('name'),cents(g('price')),integer(g('stock')),integer(g('approved'),0,1) if admin else 0,r['id']))
    elif action=='package':
     require(staff); uid=integer(g('client_id')); require(c.execute("SELECT 1 FROM users WHERE id=? AND role='client'",(uid,)).fetchone()); c.execute('INSERT INTO packages(client_id,tracking,weight,length,width,height,value,photo) VALUES(?,?,?,?,?,?,?,?)',(uid,g('tracking'),num(g('weight')),num(g('length')),num(g('width')),num(g('height')),cents(g('value')),safeimg(g('photo')))); notify(c,uid,'Paquete recibido: '+g('tracking'))
    elif action=='shipment':
     require(role=='client'); ids=list(set(integer(x) for x in f.get('package',[]))); assert ids and len(ids)<=100 and g('mode') in ['air','sea']; s=settings(c); weight=0
     for i in ids:
      r=c.execute("SELECT * FROM packages WHERE id=? AND client_id=? AND status='Recibido' AND NOT EXISTS(SELECT 1 FROM shipment_items WHERE package_id=packages.id)",(i,u['id'])).fetchone(); require(r); weight+=max(r['weight'],r['length']*r['width']*r['height']/float(s['volumetric_divisor']))
     import math
     weight=math.ceil(weight); charge=cents(Decimal(str(weight))*Decimal(s[g('mode')+'_rate'])); sid=c.execute('INSERT INTO shipments(client_id,mode,weight,charge) VALUES(?,?,?,?)',(u['id'],g('mode'),weight,charge)).lastrowid; c.executemany('INSERT INTO shipment_items VALUES(?,?)',[(i,sid) for i in ids]); notify(c,u['id'],'Consolidación solicitada #'+str(sid))
    elif action=='shipment_update':
     require(staff); r=c.execute('SELECT * FROM shipments WHERE id=?',(integer(g('id')),)).fetchone(); require(r); assert g('status') in STATES+['Solicitado']; c.execute('UPDATE shipments SET status=?,paid=?,cost=?,tax=? WHERE id=?',(g('status'),cents(g('paid')) if admin else r['paid'],cents(g('cost')) if admin else r['cost'],cents(g('tax')) if admin else r['tax'],r['id'])); c.execute('UPDATE packages SET status=? WHERE id IN (SELECT package_id FROM shipment_items WHERE shipment_id=?)',(g('status') if g('status')!='Solicitado' else 'Recibido',r['id'])); notify(c,r['client_id'],'Envío #'+str(r['id'])+': '+g('status'))
    elif action=='catalog':
     require(role=='seller'); pid=integer(g('id')); require(c.execute('SELECT 1 FROM products WHERE id=? AND approved=1',(pid,)).fetchone()); old=c.execute('SELECT 1 FROM catalog WHERE seller_id=? AND product_id=?',(u['id'],pid)).fetchone(); c.execute('DELETE FROM catalog WHERE seller_id=? AND product_id=?' if old else 'INSERT INTO catalog VALUES(?,?)',(u['id'],pid))
    elif action in ['cart_add','cart_remove']:
     require(role=='client'); pid=integer(g('product_id')); sid=integer(g('seller_id') or '0')
     if action=='cart_remove':c.execute('DELETE FROM cart WHERE client_id=? AND product_id=? AND seller_id=?',(u['id'],pid,sid))
     else:
      qty=integer(g('qty'),1,1000); p=c.execute('SELECT * FROM products WHERE id=? AND approved=1',(pid,)).fetchone(); require(p)
      if sid:require(c.execute("SELECT 1 FROM users u JOIN catalog ca ON ca.seller_id=u.id WHERE u.id=? AND u.role='seller' AND u.active=1 AND ca.product_id=?",(sid,pid)).fetchone())
      current=c.execute('SELECT COALESCE(SUM(qty),0) FROM cart WHERE client_id=? AND product_id=?',(u['id'],pid)).fetchone()[0]; assert current+qty<=p['stock']
      c.execute('INSERT INTO cart VALUES(?,?,?,?) ON CONFLICT(client_id,product_id,seller_id) DO UPDATE SET qty=qty+excluded.qty',(u['id'],pid,sid,qty))
    elif action=='checkout':
     require(role=='client'); rows=c.execute('SELECT * FROM cart WHERE client_id=?',(u['id'],)).fetchall(); assert rows and len(rows)<=100
     groups={}
     for row in rows:
      p=c.execute('SELECT * FROM products WHERE id=? AND approved=1 AND stock>=?',(row['product_id'],row['qty'])).fetchone(); require(p)
      sid=row['seller_id']; qty=row['qty']; commission=0
      if sid:
       seller=c.execute("SELECT u.* FROM users u JOIN catalog ca ON ca.seller_id=u.id WHERE u.id=? AND u.role='seller' AND u.active=1 AND ca.product_id=?",(sid,p['id'])).fetchone(); require(seller)
       commission=max(0,p['price']-p['cost']-p['extra'])*qty*(p['commission'] if p['commission'] is not None else seller['commission'])//100
      c.execute('UPDATE products SET stock=stock-? WHERE id=?',(qty,p['id'])); groups.setdefault(sid,[]).append((p,qty,commission))
     for sid,items in groups.items():
      total=sum(p['price']*qty for p,qty,commission in items)
      oid=c.execute('INSERT INTO orders(client_id,seller_id,total) VALUES(?,?,?)',(u['id'],sid or None,total)).lastrowid
      for p,qty,commission in items:
       c.execute('INSERT INTO order_items(order_id,product_id,store_id,qty,price,cost,commission) VALUES(?,?,?,?,?,?,?)',(oid,p['id'],p['store_id'],qty,p['price'],p['cost']+p['extra'],commission))
       if p['store_id']:notify(c,p['store_id'],'Nuevo pedido #'+str(oid))
      notify(c,u['id'],'Pedido creado #'+str(oid))
     c.execute('DELETE FROM cart WHERE client_id=?',(u['id'],))
    elif action=='buy':
     require(role=='client'); pid=integer(g('product_id')); qty=integer(g('qty'),1,1000); p=c.execute('SELECT * FROM products WHERE id=? AND approved=1 AND stock>=?',(pid,qty)).fetchone(); require(p); seller=None; commission=0
     if g('seller_id'):
      seller=integer(g('seller_id')); r=c.execute("SELECT u.* FROM users u JOIN catalog ca ON ca.seller_id=u.id WHERE u.id=? AND u.role='seller' AND u.active=1 AND ca.product_id=?",(seller,pid)).fetchone(); require(r); commission=max(0,p['price']-p['cost']-p['extra'])*qty*(p['commission'] if p['commission'] is not None else r['commission'])//100
     oid=c.execute('INSERT INTO orders(client_id,seller_id,total) VALUES(?,?,?)',(u['id'],seller,p['price']*qty)).lastrowid; c.execute('INSERT INTO order_items(order_id,product_id,store_id,qty,price,cost,commission) VALUES(?,?,?,?,?,?,?)',(oid,pid,p['store_id'],qty,p['price'],p['cost']+p['extra'],commission)); c.execute('UPDATE products SET stock=stock-? WHERE id=?',(qty,pid)); notify(c,u['id'],'Pedido creado #'+str(oid));
     if p['store_id']:notify(c,p['store_id'],'Nuevo pedido #'+str(oid))
    elif action=='order_update':
     require(admin or role=='accountant'); r=c.execute('SELECT * FROM orders WHERE id=?',(integer(g('id')),)).fetchone(); require(r); status=g('status'); assert status in ORDER_STATES and r['status'] not in ['Cancelado','Reembolsado'] and (r['status']!='Entregado' or status=='Entregado'); paid=cents(g('paid')); assert paid<=r['total']; assert status!='Entregado' or paid==r['total'];
     if status=='Cancelado':
      assert paid==0
      for i in c.execute('SELECT * FROM order_items WHERE order_id=?',(r['id'],)).fetchall():c.execute('UPDATE products SET stock=stock+? WHERE id=?',(i['qty'],i['product_id']))
     assert status!='Reembolsado' # refunds require payment integration and reconciliation
     c.execute('UPDATE orders SET status=?,paid=? WHERE id=?',(status,paid,r['id'])); notify(c,r['client_id'],'Pedido #'+str(r['id'])+': '+status)
    elif action=='pickup':
     require(role=='store'); c.execute('UPDATE order_items SET pickup=1 WHERE id=? AND store_id=?',(integer(g('id')),u['id']))
    elif action=='withdraw':
     require(role=='seller'); earned=c.execute("SELECT COALESCE(SUM(i.commission),0) FROM order_items i JOIN orders o ON o.id=i.order_id WHERE o.seller_id=? AND o.status='Entregado' AND o.paid>=o.total",(u['id'],)).fetchone()[0]; used=c.execute("SELECT COALESCE(SUM(amount),0) FROM withdrawals WHERE seller_id=? AND status!='Rechazado'",(u['id'],)).fetchone()[0]; amt=cents(g('amount')); assert 0<amt<=earned-used; c.execute('INSERT INTO withdrawals(seller_id,amount) VALUES(?,?)',(u['id'],amt))
    elif action=='withdraw_update':
     require(admin); r=c.execute('SELECT * FROM withdrawals WHERE id=?',(integer(g('id')),)).fetchone(); require(r); assert g('status') in {'Pendiente':['Aprobado','Rechazado'],'Aprobado':['Pagado','Rechazado']}.get(r['status'],[]); c.execute('UPDATE withdrawals SET status=? WHERE id=?',(g('status'),r['id'])); notify(c,r['seller_id'],'Retiro: '+g('status'))
    elif action=='application_update':
     require(admin); assert g('status') in ['Pendiente','Aprobada','Rechazada']; c.execute('UPDATE applications SET status=? WHERE id=?',(g('status'),integer(g('id'))))
    elif action=='claim':
     require(role=='client'); oid=integer(g('order_id')); require(c.execute('SELECT 1 FROM orders WHERE id=? AND client_id=?',(oid,u['id'])).fetchone()); c.execute('INSERT INTO claims(user_id,order_id,message) VALUES(?,?,?)',(u['id'],oid,g('message')))
    elif action=='claim_update':
     require(admin); assert g('status') in ['Pendiente','En revisión','Resuelto']; c.execute('UPDATE claims SET status=? WHERE id=?',(g('status'),integer(g('id'))))
    elif action=='settings':
     require(admin); assert safeimg(g('logo')) and re.fullmatch('#[0-9a-fA-F]{6}',g('accent')) and num(g('volumetric_divisor'))>0; cents(g('air_rate')); cents(g('sea_rate')); c.executemany('UPDATE settings SET value=? WHERE key=?',[(g(k),k) for k in settings(c)])
    else:raise PermissionError()
    audit(c,u,action); c.commit(); return self.redirect('/'+dest)
  except PermissionError:self.send('Acceso denegado',403)
  except (ValueError,AssertionError,sqlite3.IntegrityError,InvalidOperation):self.send('Operación no válida. Verifica los datos o el estado del registro. <a href="/'+dest+'">Volver</a>',400)
  except Exception as e:print(repr(e),flush=True); self.send('Error interno',500)
if __name__=='__main__':
 init(); print('TARSIS EXPRESS en puerto '+os.getenv('PORT','8080'),flush=True); ThreadingHTTPServer(('0.0.0.0',int(os.getenv('PORT','8080'))),App).serve_forever()
