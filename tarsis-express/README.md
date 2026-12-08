# TARSIS EXPRESS — versión independiente 0.1

Aplicación web ejecutable en Python 3.13 y SQLite, sin dependencias externas. Interfaz en español, responsive, identidad editable y modo oscuro. No utiliza ni modifica el proyecto previamente publicado.

## Iniciar localmente

`python app.py` y abrir http://localhost:8080. Usuario inicial `tarsisexpress`, contraseña temporal `101010`. Cambiarla en Mi perfil de inmediato. Para establecer una contraseña inicial distinta, definir `ADMIN_PASSWORD` antes de crear la primera base de datos. La base se crea en `data/`.

## Docker / VPS

`docker compose up -d --build`. El puerto se expone en localhost:8080; configurar proxy inverso HTTPS (por ejemplo Nginx), establecer `SECURE_COOKIE=1` y contraseña inicial fuerte antes de exponer el servicio. Los datos persisten en volumen Docker. El servidor HTTP incluido es para pruebas; revisar y sustituir por una infraestructura de producción antes de exponerlo a Internet. No se incluye despliegue público.

## Funciones implementadas

- Cuentas creadas por administración, roles separados, solicitudes de afiliación, suspensión y cambio de contraseña.
- Casillero único, recepción de paquetes, dimensiones, fotos por URL HTTPS, consolidación, cotización por peso real/volumétrico, actualización manual de estados y notificaciones internas.
- Productos nacionales e internacionales, inventario, aprobación administrativa, catálogos públicos de tiendas y vendedores, compra individual y atribución de vendedor.
- Comisión calculada sobre margen por venta, reglas por vendedor o producto, liberación tras entrega y pago completo, solicitudes de retiro.
- Pedidos, registro manual de pago, solicitud de recogida, cancelación sin pago, reclamos, resumen financiero y auditoría básica.
- Configuración del nombre, logo por URL, contacto, dirección, tarifas de ejemplo y color. No hay tarifas comerciales verificadas precargadas.
- Sesiones HTTPOnly, hash scrypt, CSRF en acciones privadas, controles de rol y propiedad en servidor, consultas parametrizadas, transacciones SQLite.

## Pruebas

`python test_app.py` usa una base temporal y prueba login, creación de roles, publicación de producto, catálogo de vendedor, compra atribuida, comisión de $18 para venta de $100 y costo de $70, retiro, recepción, consolidación y rechazo de edición de paquetes por cliente.

## Pendiente antes de producción

No es una plataforma comercial terminada ni una certificación de seguridad. Faltan integración real WooCommerce/Syncee/proveedores, pagos electrónicos y reembolsos, carrito múltiple, pedidos directos por vendedores, comisiones/balances de tiendas, gestión avanzada de proveedores y costos, impuestos y reportes exportables, transportistas y tracking externo, email/WhatsApp, recuperación/verificación de correo, MFA, rate limiting, carga directa de imágenes, permisos granulares y asignación de repartos, IA, traducción inglesa, backups programados fuera del servidor, pruebas de seguridad/carga y despliegue. Los estados y tarifas logísticas son simplificados; validar reglas por modalidad antes de operar. La interfaz permite seleccionar algunos estados que el backend rechaza si no son válidos. `backup.py` genera una copia SQLite consistente; ejecutar con DATA_DIR y BACKUP_DIR apropiados y programar externamente. No hay datos reales de clientes ni claves de API.
