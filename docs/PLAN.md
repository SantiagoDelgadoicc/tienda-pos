# Plan de trabajo — Prototipo Tienda POS

Documento vivo. Se actualiza a medida que avanzamos.
`[ ]` pendiente · `[x]` completado

**Estado:** las fases 0 a 7 están cerradas y el prototipo ya se presentó. Las fases 8 a 14 son la
segunda etapa, abierta tras la primera reunión con el cliente.

> **Advertencia de plazo de la primera etapa, que se cumplió:** un POS completo, empaquetado y
> documentado en una semana es ambicioso. Por eso las fases están ordenadas de forma que
> **al terminar la Fase 2 ya existe una demo presentable**. Si el tiempo se agota, se corta
> en la fase que sea y lo entregado sigue siendo coherente y estable.

---

## Fase 0 — Repositorio y documentación base

- [x] Crear repositorio privado `SantiagoDelgadoicc/tienda-pos`
- [x] Inicializar git en `C:\Projects\Prototipo` y crear la estructura de carpetas
- [x] `.gitignore` (entornos, `__pycache__`, `dist/`, bases de datos, logs)
- [x] `README.md`
- [x] `CLAUDE.md` con contexto, trazabilidad de requisitos, arquitectura y convenciones
- [x] `docs/PLAN.md`
- [x] `docs/PREGUNTAS-CLIENTE.md`
- [x] `docs/DECISIONES.md`
- [x] Primer commit y push

**Criterio de aceptación:** el repositorio existe, tiene su primer commit y los documentos
son comprensibles para alguien ajeno al proyecto.

---

## Fase 1 — Núcleo de datos y negocio (sin interfaz)

- [x] `config.py`: rutas de datos en `%LOCALAPPDATA%\TiendaPOS\`
- [x] `utils/money.py`: formato y aritmética de CLP en enteros
- [x] `db/schema.sql`: esquema completo
- [x] `db/connection.py`: conexión única, PRAGMAs (WAL, `foreign_keys`), transacciones
- [x] `db/migrations.py`: versionado del esquema con `PRAGMA user_version`
- [x] `db/seed.py`: catálogo demo de minimarket (~60 productos con EAN-13 válidos)
- [x] `domain/models.py` y `domain/errors.py`
- [x] `repositories/`: productos, ventas, usuarios
- [x] `services/catalogo.py`: búsqueda por código exacto y por nombre parcial
- [x] `services/venta.py`: carrito, agrupación de repetidos, descuento, totales y cierre
      transaccional con descuento de stock
- [x] `services/auth.py`: PIN con hash y salt, roles
- [x] Pruebas `pytest` de todo lo anterior

**Criterio de aceptación:** las pruebas pasan, incluyendo código inexistente, stock
insuficiente, descuento mayor que el total y fallo a mitad del cierre de venta, que debe
revertir por completo sin dejar datos a medias.

---

## Fase 2 — Interfaz de venta y consulta de precio ← primera demo presentable

- [x] Ventana principal, gestión del foco y atajos de teclado
- [x] Campo de escaneo, tabla del carrito y totales
- [x] Pantalla de consulta de precio (F2), tipografía grande
- [x] Diálogo de código no encontrado
- [x] Cierre de venta con confirmación

**Criterio de aceptación:** tecleando códigos (equivalente exacto a lo que envía la pistola)
se puede consultar un precio, armar un carrito y cerrar una venta, sin que nada se rompa.

---

## Fase 3 — Administración, acceso e informe del día

- [x] Diálogo de PIN al iniciar y modo administrador
- [x] Alta, edición y baja lógica de productos (solo administrador)
- [x] Descuento manual sobre la venta (monto o porcentaje)
- [x] Pantalla de ventas del día: listado, total y detalle
- [x] Stock visible en la ficha del producto

**Criterio de aceptación:** un administrador da de alta un producto, lo escanea, lo vende,
lo ve reflejado en el informe del día y comprueba el stock descontado.

---

## Fase 4 — Robustez

- [x] Manejador global de excepciones con diálogo legible; la aplicación no se cierra
- [x] Logging rotativo
- [x] Respaldo automático de la base al iniciar, con retención de los últimos 7
- [x] Sonidos distintos para éxito y error
- [x] Validación del formato del código y detección pistola/teclado
- [x] Pruebas de los caminos de error

**Criterio de aceptación:** provocar errores a propósito (base bloqueada, código con basura,
cierre forzado a mitad de venta) no pierde datos ni cierra el programa.

---

## Fase 5 — Empaquetado

- [x] PyInstaller → `TiendaPOS.exe`
- [x] Creación de la base y de los datos demo en el primer arranque
- [x] Icono propio y acceso directo en el escritorio
- [x] Prueba en carpeta limpia, en un equipo sin Python

**Criterio de aceptación:** doble clic en el acceso directo y el programa abre en menos de
3 segundos sin entorno de desarrollo instalado.

---

## Fase 6 — Documentación y demo

- [x] `docs/MANUAL-USUARIO.md` con capturas
- [x] `docs/TECNICA.md`
- [x] `docs/GUION-DEMO.md`
- [x] `docs/PREGUNTAS-CLIENTE.md` finalizado
- [x] README actualizado

**Criterio de aceptación:** alguien ajeno instala, ejecuta y realiza una venta guiándose
solo por la documentación.

---

## Fase 7 — Mejoras pedidas por Santiago (2026-09-11)

- [x] Descuento aplicable a un producto además de a la venta entera (D-012, migración 2)
- [x] Botón de copiar el código de barras en cada línea del carrito
- [x] Subir y bajar la cantidad de una línea, con el ratón y con el teclado (↑ ↓ ← → + −)
- [x] Rueda de configuración (F9): tema, sonido, confirmación de cobro, barra de atajos
- [x] Tema oscuro, aplicable sin reiniciar (D-013)
- [x] Manual, documentación técnica y capturas al día

**Criterio de aceptación:** un cajero arma una venta, cambia cantidades, descuenta un producto
y cobra sin tocar el ratón; y el tema elegido sigue puesto al volver a abrir el programa.

No confirmado por el cliente: **todo lo de esta fase**. Son decisiones de Santiago, como el
resto del punto 3.2 de `CLAUDE.md`.

### Fase 7.1 — Movimiento (2026-09-23, D-029)

- [x] Sección «Movimiento» en `docs/DESIGN.md`: duraciones, curvas y qué no se anima
- [x] Destello verde en la línea del carrito que entra o suma una unidad
- [x] Fundido de entrada y salida del aviso de escaneo, y parpadeo al renovarse
- [x] Plegado animado de la barra lateral, sin que los iconos cambien de altura
- [x] Preferencia *Animar los cambios en pantalla* en F9
- [x] Segunda tanda: sacudida del PIN incorrecto, fundido del precio en la consulta y de la
      apertura de los diálogos
- ~~Despliegue animado de la tarjeta de subtotal~~ *descartado:* ver D-029

**Criterio de aceptación:** ninguna animación retrasa un escaneo ni el foco, todas se
interrumpen, y con la preferencia apagada la caja se comporta exactamente como antes.

También decisión de Santiago, no del cliente.

---

## Segunda etapa — tras la primera reunión con el cliente (2026-09-13)

El cliente vio el prototipo y aportó información que hasta ahora no teníamos. Lo relevante:

- Su sistema anterior **se le quedaba pegado**. Es su queja concreta, y convierte el rendimiento en
  un requisito medible en vez de en una aspiración (D-022).
- En ese sistema tenía, por producto, **cantidad, precio de compra, precio de venta y familia**.
  Hoy solo existen el precio de venta y el stock. *(2026-09-14: el cliente retiró la familia y el
  precio de compra. Se quedan cantidad y precio de venta, o sea lo que ya había. D-016 y D-017
  quedan retiradas.)*
- Quiere **conservar esos datos**, pero el PC donde estaban no enciende. Ver `RESCATE-DATOS.md`.
- El sistema debe funcionar en **dos PC**. Esto desmonta el supuesto de "una sola caja" con el que
  se construyeron las siete fases anteriores (D-015).
- Quiere una **instalación mejor** que copiar una carpeta (D-020).
- Mencionó **LocalShop** y preguntó si se puede hacer algo parecido. LocalShop es un servicio
  chileno por suscripción, en la nube, con catálogo precargado y boleta electrónica ante el SII.
  Según lo hablado, lo que le atrajo fue lo completo que se ve, no la nube ni el SII —pero eso hay
  que confirmarlo, porque si pide boleta electrónica es otro proyecto. Ver el bloque G de
  `PREGUNTAS-CLIENTE.md`.

**Ya estaba hecho, y solo hay que confirmárselo:** el stock baja al vender, dentro de la misma
transacción que registra la venta, y la venta se rechaza si no alcanza (D-009).

Las fases están ordenadas para que lo que se puede enseñar llegue antes que lo caro e invisible. La
fase 13 es la más costosa y la que más código toca, y por eso va después de las que cambian el
modelo de datos: da igual portar cinco funciones más que cinco menos.

### Orden de ejecución revisado el 2026-09-14

Los números de fase se conservan para no romper las referencias, pero **el orden en que se abordan
cambia**. Dos hechos nuevos lo justifican: el cliente ya designó el PC principal y está por cargar
el catálogo, pero **todavía no vende**; y al retirar la familia y el precio de compra, la fase 9
deja de ser bloqueante, que era el único motivo para ponerla primero.

1. **Fase 10 — importación CSV.** Es lo que hace falta esta semana: es la diferencia entre teclear
   el catálogo entero y abrirlo de un archivo.
2. **Fase 13 — las dos cajas.** Ya sin nada que la bloquee. Mientras solo carguen catálogo no
   hace falta, pero tiene que estar antes de que empiecen a vender.
3. **Fase 12 — usuarios.** Antes de vender de verdad: los PIN de fábrica están publicados en el
   manual.
4. **Fase 9 — trazabilidad de inventario.** Recortada a D-018 y sin prisa.
5. **Fase 11 y fase 14** cuando toquen.

La fase 8 sigue por delante de todo lo que dependa del catálogo real: mientras no se sepa si los
datos del PC viejo se rescatan o hay que teclearlos, no se sabe cuánto trabajo es cargarlo.

**Mientras tanto, sin escribir código:** que carguen en una planilla y no en el programa —dos
personas pueden llenarla en paralelo sin ningún problema de sincronización— y que el catálogo se
cargue **solo en el PC principal** si lo meten directo al sistema. Cargar en los dos vuelve a crear
el problema de bases divergentes, y esta vez con los datos de verdad.

---

## Fase 8 — Rescate de los datos del cliente ← lo urgente

No es programación. Es ejecutar `docs/RESCATE-DATOS.md` y no se puede escribir el importador de
verdad hasta saber en qué formato están los datos.

- [ ] Paso 0: preguntar si ya existe una copia (pendrive, correo, contador, listado impreso)
- [ ] Paso 1: diagnosticar el PC y decidir la ruta de rescate
- [ ] Paso 2 y 3: obtener los archivos y copiarlos en bloque a un disco sano
- [ ] Paso 4: identificar el formato y exportarlo a CSV en UTF-8
- [ ] Paso 5: normalizar al CSV de importación
- [ ] Avisar al cliente de que las cantidades habrá que contarlas físicamente igualmente

**Criterio de aceptación:** existe un CSV normalizado con el catálogo real del cliente, o la
constancia escrita de que hay que recargarlo a mano y cuánto costaría (paso 6 de la guía).

---

## Fase 9 — Trazabilidad de inventario (D-018)

**Recortada el 2026-09-14.** Era "modelo de datos ampliado (D-016, D-017, D-018)". El cliente retiró
la familia y el precio de compra, así que se cae todo lo que dependía de ellos: la tabla `familia`,
`producto.familia_id`, `producto.costo_clp`, `venta_linea.costo_unit_clp`, la pantalla de familias y
los informes de margen y de ventas por familia. Queda D-018, que nunca dependió de esos campos.

**Deja de ser bloqueante.** El motivo para hacerla antes que nada era evitar que el catálogo se
cargara sin familia ni costo y hubiera que reabrir producto por producto. Sin esos campos, ese
retrabajo no existe: el catálogo se puede cargar contra el esquema de hoy.

Migración 3: subir `VERSION_ESQUEMA`, registrar la función en `_MIGRACIONES` y no tocar jamás las
migraciones ya publicadas.

- [ ] Tabla `movimiento_inventario`, y el stock deja de cambiar sin emitir un movimiento. Hoy hay
      dos vías que lo cambian: `venta.py::cerrar_venta` vía `descontar_stock`, y
      `catalogo.py::actualizar_producto`, que **sobreescribe el número a pelo**. La segunda es el
      agujero: llega mercadería, alguien edita el stock y no queda rastro de qué entró ni de quién
      fue.
- [ ] `producto.stock_minimo` (hoy el umbral está fijo en `_STOCK_BAJO = 5` en `productos_view.py`,
      igual para el pan que para el whisky)
- [ ] Generar un movimiento `carga_inicial` para el catálogo ya existente dentro de la propia
      migración, o el histórico arranca con un salto inexplicable
- [ ] Pantalla de ingreso de mercadería, que sube stock y deja movimiento
- [ ] Historial de movimientos de un producto, que es para lo que existe todo esto
- [ ] Decidir y dejar escrito qué pasa con `db/schema.sql`: hoy está congelado como v1 y ya no
      refleja la base real, porque le falta la columna que añadió la migración 2. Recomendación:
      mantenerlo congelado y ponerle una cabecera que lo diga.

**Criterio de aceptación:** una base ya existente migra sin perder nada; el stock no se puede
cambiar por ninguna vía sin dejar rastro; ante un descuadre se puede abrir un producto y leer de
dónde salió cada unidad.

---

## Fase 10 — Importación y exportación CSV (D-019)

Dos pasos separados: **analizar**, que no toca la base y devuelve fila por fila si es alta,
actualización o error; y **aplicar**, que escribe todo en una sola transacción.

Columnas: `codigo_barras,nombre,precio_venta,stock`.

*(2026-09-14: eran `codigo_barras,nombre,familia,precio_venta,precio_compra,stock`. Se quitan las
dos columnas retiradas por el cliente. **Si el importador encuentra `familia` o `precio_compra` en
el archivo, las ignora sin dar error**: el CSV que el cliente o el rescate produzcan puede traerlas,
y un archivo con columnas de más no es un archivo inválido.)*

- [ ] Servicio de importación con sus dos pasos
- [ ] Pantalla con vista previa: cuántas altas, cuántas actualizaciones, qué filas fallan y por qué
- [ ] Exportación del catálogo a CSV
- [ ] Casos límite, que aquí son la mitad del trabajo: codificación Windows-1252 frente a UTF-8;
      separador `;` frente a `,`; miles con punto y decimal con coma; códigos repetidos dentro del
      propio archivo; productos sin código de barras; stock negativo; archivo vacío; archivo sin
      cabecera; archivo de 20.000 filas

**Criterio de aceptación:** el CSV de la fase 8 entra sin perder ni una fila, y volver a importarlo
actualiza en lugar de duplicar.

---

## Fase 11 — Rendimiento demostrable (D-022)

- [ ] Generador de catálogo sintético de 20.000 productos
- [ ] Pruebas con umbral que falle: escaneo → precio en pantalla < 150 ms; búsqueda por nombre
      < 200 ms; arranque < 3 s
- [ ] Revisar los dos puntos ya identificados: la búsqueda por nombre usa `LIKE '%texto%'`, que no
      puede usar índice, y el listado del catálogo lo trae entero a memoria
- [ ] Publicar los números medidos en `TECNICA.md`

**Criterio de aceptación:** los umbrales se cumplen con 20.000 productos y hay una prueba que
avisará el día que alguien los rompa. Si no se cumplen, se arregla antes de cerrar la fase.

---

## Fase 12 — Gestión de usuarios · *absorbida por la fase 15 el 2026-09-24*

> Se hizo dentro de la fase 15 (D-032), cuando el cliente pidió un usuario por empleado. La
> segunda casilla cambió de forma: en lugar de obligar a cambiar el PIN de fábrica, el PIN lo
> genera el sistema. La tercera pasa a la fase 18, que es el cierre por empleado.

Es el hueco que ya estaba pendiente antes de esta reunión. La lógica existe y está probada
(`services/auth.py::cambiar_pin`), pero no está conectada a ninguna pantalla. Con dos cajas y dos
personas atendiendo deja de ser opcional: hay que saber quién vendió qué, y los PIN de hoy están
publicados en el manual.

- [x] Pantalla de usuarios: crear, cambiar el PIN, dar de baja *(fase 15)*
- [x] ~~Obligar a cambiar el PIN de fábrica la primera vez~~ → el PIN lo genera el sistema *(D-032)*
- [x] Ventas del día por cajero → *hecho en la fase 18*, en el cierre de caja

**Criterio de aceptación:** se puede poner el sistema en una tienda sin que ningún PIN publicado en
la documentación sirva para entrar.

---

## Fase 13 — Dos cajas (D-015) ← la fase cara

**Cómo, decidido el 2026-09-14:** el transporte es **HTTP con JSON sobre la biblioteca estándar**
(D-023) y la interfaz llama **de forma bloqueante con tiempo límite corto**, sin hilos trabajadores
(D-024).

**Superficie que cruza la red: 13 operaciones.** Catálogo 7, venta 1, acceso 2, reportes 3. El
`Carrito` es puro, vive en memoria en la caja y solo se serializa entero al cobrar.

### Arreglos previos, útiles con o sin red

- [x] **Envolver en `services/` las llamadas que la interfaz hacía al repositorio.** `login_dialog`
      llamaba a `repo_usuarios.listar` y `reportes_view` a tres funciones de `repo_ventas`. Ahora
      pasan por `auth.listar_usuarios` y por el nuevo `services/reportes.py`. *(2026-09-14)*
- [x] **Eliminar el N+1 del informe del día.** Pedía las líneas de cada venta dentro del bucle: una
      ida y vuelta por venta. Ahora `reportes.ventas_del_dia` las trae en dos consultas, mediante
      `repo_ventas.lineas_de_varias`. *(2026-09-14)*
- [x] **Hacer `cerrar_venta` idempotente.** Migración 3: `venta.intento_id` con índice único. La
      caja genera un identificador al cobrar y lo reutiliza si reintenta; el servidor devuelve la
      venta original en lugar de crear otra. Las ventas antiguas quedan en NULL y la migración no
      reescribe ni una fila. *(2026-09-14)*

### La fase propiamente dicha

- [x] `Sesion` en `red/sesion.py`, con `SesionLocal` y `SesionRemota`. `ui/` ya no importa
      `sqlite3` en ningún sitio. *(2026-09-14)*
- [x] Servidor en `red/servidor.py`: HTTP + JSON, expone las 12 operaciones de `services/`, atiende
      de una en una. *(2026-09-14)*
- [x] Autenticación por PIN validada en el servidor *(2026-09-14)*
- [x] Comprobación de versión de esquema y de protocolo al conectar *(2026-09-14)*
- [x] Tiempo límite en todas las llamadas (`TIEMPO_LIMITE_RED_S = 1.5`) y `esta_conectada()` para
      el indicador *(2026-09-14)*
- [x] Modo configurable en `red.json`, editable con el Bloc de notas, sin reinstalar *(2026-09-14)*
- [x] Pruebas de dos cajas concurrentes: dos cobros simultáneos sobre el mismo stock, 10 cobros
      concurrentes sin repetir folio, reintento idempotente por red, caída del servidor
      *(2026-09-14, ejecutadas a mano — ver abajo)*
- [ ] **Indicador de conexión en la ventana**, que use `sesion.esta_conectada()`. Es lo único de la
      condición 2 de D-015 que falta: el tiempo límite ya está, pero el cajero todavía no ve el
      estado hasta que una operación falla.
- [ ] **Llevar las pruebas manuales a `tests/`** como pruebas de pytest, y añadirlas a la suite.
      *(2026-09-24: ya existe `tests/test_red.py`, con un servidor real, para las operaciones de
      usuarios de la fase 15. Las de concurrencia siguen siendo manuales.)*
- [x] **Probar en los dos PC reales.** Instalado y funcionando en la tienda desde el 2026-09-15:
      dos equipos unidos por cable directo, catálogo único, verificado incluido el reinicio de
      ambos. Ver `docs/DESPLIEGUE-TIENDA.md`.
- [x] Desactivar la carga de datos demo en instalaciones reales *(2026-09-24, D-032: ahora solo
      con `--demo`, y `--verificar` tampoco siembra ya nada)*
      (`abrir_base_datos(con_datos_demo=False)`). En la tienda los 65 productos de ejemplo se
      mezclaron con el catálogo real y hubo que separarlos a mano.

**Criterio de aceptación:** dos cajas cobrando el mismo producto a la vez no descuadran el stock ni
repiten folio; desenchufar el cable de red durante una venta muestra un aviso claro en menos de 3
segundos y no pierde el carrito; la caja principal sigue vendiendo aunque la secundaria esté
apagada.

---

## Fase 14 — Instalador (D-020)

- [ ] `.iss` de Inno Setup con selección de modo: servidor y caja, o caja secundaria
- [ ] Dirección del servidor pedida en el modo caja secundaria
- [ ] Regla de cortafuegos en el modo servidor
- [ ] Desinstalación que **no borra** `%LOCALAPPDATA%\TiendaPOS\` y avisa dónde quedaron los datos
- [ ] Probado en un Windows limpio, en los dos modos

**Criterio de aceptación:** dos PC quedan funcionando ejecutando un instalador en cada uno y
respondiendo preguntas, sin copiar carpetas a mano ni editar archivos de configuración.

---

## Tercera etapa — lo que pidió el cliente el 2026-09-18

El 2026-09-18 el cliente pidió un usuario por empleado, un cierre diario por caja y registrar el
medio de pago. El 2026-09-23 contestó por WhatsApp: el cierre con efectivo, débito y crédito por
separado y la lista de ventas con sus productos; letra más grande, color y su logotipo. No contestó
claro si quiere cuadrar el efectivo del cajón. Ver 3.1 en `CLAUDE.md`.

Boleta electrónica, impresoras y cajón de dinero **quedan fuera**: es otro proyecto, explicado en
`docs/BOLETA-ELECTRONICA-SII.md`. Las preguntas pendientes están en
`docs/PREGUNTAS-CIERRE-Y-USUARIOS.md`.

| Fase | Qué | Estado |
|---|---|---|
| — | Rojo y logotipo de la marca (D-030) · tamaño de letra ajustable (D-031) | ✅ 2026-09-24 |
| 15 | Usuarios por empleado y sesión obligatoria (D-032) | ✅ 2026-09-24 |
| 16 | Identidad de caja (D-033) | ✅ 2026-09-24 |
| 17 | Medio de pago: efectivo, débito y crédito (D-034) | ✅ 2026-09-24 |
| 18 | Informe de cierre diario por caja (D-035) | ✅ 2026-09-24 |
| 19 | Arqueo de caja, siempre activo (D-036) | ✅ 2026-09-24 |
| 20 | Documentación y manual | manual hecho; faltan guion y README |
| 21 | Venta por peso (D-037) | ✅ 2026-09-25 |
| 22 | Errores encontrados antes de la visita | ✅ 2026-09-25 |
| 23 | La caja principal se congelaba en la tienda | ✅ 2026-09-26 |
| 24 | Los cajeros pueden crear productos (D-038) | **siguiente** |

### Cómo retomar (estado al 2026-12-14)

**Dónde está todo:** rama `diseño`. `main` tiene hasta la fase 27 (PR #14, fusionado el
2026-10-13); **las fases 28, 29 y 31 están en `diseño`, sin subir a GitHub**; la 30 se construyó
se retiró y se repuso el 2026-12-14. **1012 pruebas en verde.** Esquema de la base en la **versión 10** (fases 32 a 34),
protocolo entre cajas en la **12** (fases 29 a 34).

**Cotizado el 2026-12-14:** $400.000 por las fases 25 a 27 y 30 a 34, con la instalación, en dos
pagos (nota "Cotización mejoras de octubre a diciembre 2026" en la bóveda). Las 28 y 29 fueron
arreglos dentro de la marcha blanca y no se cobran.

**Revisado antes de instalar el 2026-12-14, y con el respaldo real el 2026-12-16; pendrive listo** (ver "Revisión antes de la visita", más abajo): la
base de la versión instalada se actualiza sin perder nada, las dos cajas por la red, y se
arreglaron dos cosas.

**La tienda funciona con las fases 27 y 28 desde el 2026-10-24**: instaladas en los dos PC
(confirmado por Santiago). *Por confirmar:* si se hizo la prueba de que la dirección del cable se
repone sola (punto 3 de `LEEME-PRIMERO.txt`). **Próxima visita: las fases 29 a 31** (protocolo 12: los
dos PC el mismo día; la 30 es el redondeo del efectivo), con la 32, la 33 y la 34 (categorías, stock mínimo, informe de reposición,
proveedores y su pantalla), y arreglar en la tienda el "lays" y el Raid (ver fase 29).

Antes, la tienda funcionaba con la versión de la fase 26 desde el **2026-10-10**: los dos PC
actualizados con `ACTUALIZAR-ESTE-PC.bat`, y Santiago informó que todo salió bien. Fue la primera
actualización con migración de la base desde que la tienda está en producción. Lo que tiene hoy:
usuarios por empleado, cierre por caja, arqueo, venta por peso, Productos para todos (D-038),
buscar por nombre al lado del código y vuelto en efectivo (D-039), y recargo de los cigarros con
tarjeta (D-040). El detalle está en `docs/DESPLIEGUE-TIENDA.md`, secciones 1 y 11.

**El cliente pagó** la tercera etapa (comprobante por WhatsApp el 2026-10-01). Lo pedido el
2026-10-10 (fases 25 y 26) es trabajo nuevo: **se cotiza aparte**, según lo acordado en septiembre.

**Por confirmar de la última visita:** que se marcaron los cigarros en Productos (la migración los
deja sin marcar, y sin marca no hay recargo) y que se corrigió el precio de la "Leche de Frutilla
Soprole 200ml" (tenía su código de barras como precio; sección 11 de `DESPLIEGUE-TIENDA.md`).

**Cómo se trabaja con la tienda:**

- Para depurar, lo primero es el registro del PC 1, `%LOCALAPPDATA%\TiendaPOS\logs\tienda_pos.log`:
  fue lo que resolvió el congelamiento.
- El catálogo real tiene **unos 2.000 productos**. Toda pantalla nueva se prueba con un catálogo de
  ese tamaño y entrando más de una vez (`tablas.rellenar` para volver a llenar tablas).
- El kit del pendrive está en `E:\PUNTO-Y-FAMA` (la carpeta `INSTALACION\` más
  `dist\PuntoYFamaCaja\`). Tras copiarlo, se compara archivo por archivo.

**Pendiente del cliente** (detalle en `docs/PREGUNTAS-CIERRE-Y-USUARIOS.md`):

- H1d: quién cuenta al cerrar y qué hacen si no cuadra. Mientras tanto, la diferencia se anota y
  no bloquea nada.
- H3 (otros medios, fiado), H11 (anular ventas), H9, H4 (quién ve el cierre), H5 (imprimirlo).
  *El vuelto lo pidió el 2026-10-10 (D-039).*
- ¿Se marcan bien débito y crédito tras dos semanas de uso? Si no, se funden en "tarjeta".
- La boleta electrónica, que es otro proyecto (`docs/BOLETA-ELECTRONICA-SII.md`).

**Fase 27 (2026-10-12), instalada el 2026-10-24:** pedir un producto por peso dando el monto, que
se cobra justo, y la ventana del vuelto rediseñada. **Protocolo a la 11.**

**Fase 28 (2026-10-22), instalada el 2026-10-24:** el 2026-10-21 la caja 2 se quedó sin conexión
porque el PC 2 perdió su dirección fija del cable (D-041). Se arregló a distancia; para que no
vuelva a pasar, `PROTEGER-RED.bat` en los dos PC.

**Pendiente de Santiago:** fusionar el PR de la fase 28; cotizar las fases 25 a
27; cerrar la fase 20 (falta `GUION-DEMO.md`; el `README.md` se puso al día el 2026-10-12).

**Mejoras anotadas, sin pedir:** un **tope al precio** en el formulario de producto (fase 26: un
código de barras escaneado en el precio quedó guardado como $7,8 billones); ~~que el programa se
niegue a abrirse dos veces en el mismo PC~~ (hecho en la fase 28, tras repetirse el 2026-10-21); soltar también las ventanas de Productos, Descuento,
Efectivo, Usuarios y Configuración, que siguen sin destruirse al cerrar (fase 25: son de uso
ocasional, y leen sus campos después de cerrarse, así que cada una pide su cambio y su prueba); la
trazabilidad del stock (fase 9, D-018), que hace más falta ahora que cualquier cajero cambia
precios y stock.

---

## Fase 15 — Usuarios por empleado y sesión obligatoria (D-032) ✅

Absorbe la fase 12.

- [x] Pantalla de usuarios: alta, PIN nuevo, dar de baja, reactivar; desde las dos cajas
- [x] El PIN lo genera el sistema y se enseña una sola vez; nunca sale `1111` ni `1234`
- [x] No darse de baja a uno mismo ni al último administrador; reactivar a quien vuelve
- [x] Nunca se entra sin usuario: primer administrador en una base vacía; cobrar sin usuario se niega
- [x] `--demo` para demostraciones; sin él, una base vacía no se llena con datos de ejemplo
- [x] `--reiniciar-admin` para rescatar al administrador, solo en el PC de la base
- [x] Protocolo entre cajas a la versión 2
- [x] Nombre de usuario repetido: error legible en lugar del de SQLite
- [ ] **En la tienda:** nuevo PIN para `Administrador` y baja de `Cajero` (`DESPLIEGUE-TIENDA.md`)

**Criterio de aceptación:** no existe forma de llegar a la pantalla de venta sin usuario
identificado, ningún PIN publicado en la documentación sirve en una instalación nueva, y un
administrador que olvida su PIN puede recuperar la tienda sin llamar a nadie. **Cumplido**, salvo
la tienda ya instalada, que conserva los PIN de fábrica hasta la visita.

---

## Fase 16 — Identidad de caja (D-033) ✅

- [x] Migración 4: `venta.caja`, texto; las ventas anteriores quedan sin caja
- [x] El nombre sale de `red.json` (`nombre_caja`) o, sin él, del nombre del PC; nunca del modo
- [x] Viaja en la petición y el servidor usa ese: probado contra un servidor real
- [x] Siempre a la vista en la ficha del usuario; protocolo a la versión 3
- [ ] **En la tienda:** escribir `nombre_caja` en el `red.json` de cada PC (pregunta H8)

**Criterio de aceptación:** una venta hecha en la caja secundaria queda registrada como de la
caja secundaria, aunque la haya escrito el servidor. **Cumplido.**

Cada venta guarda en qué caja se hizo. Hoy no lo sabe nadie: `red.json` no tiene nombre de caja.
El dato **viaja en la petición** de la secundaria: si el servidor pusiera el suyo, todas las ventas
de la caja 2 saldrían como de la 1. Las ventas anteriores quedan sin caja, no se inventa.
Migración de esquema. Pendiente de la pregunta H8: cómo se llaman las cajas.

## Fase 17 — Medio de pago (D-034) ✅

- [x] Migración 5: `venta.medio_pago`, sin `CHECK`; las ventas anteriores, sin registrar
- [x] Tres botones sobre el de cobrar y F11 que los recorre; vuelve a efectivo tras cada venta
- [x] Un color por medio, el mismo en el cobro y en las ventas del día; efectivo sin color
- [x] Columna "Medio" en las ventas del día; protocolo a la versión 4
- [ ] **Con el cliente, a las dos semanas:** ¿se marcan bien débito y crédito?

**Criterio de aceptación:** el cajero registra una venta con tarjeta sin tocar el ratón. **Cumplido.**

Efectivo, débito y crédito, separados como pidió el cliente. Lo marca el cajero con una tecla que
cicla, siempre visible y sin estorbar el cobro con F12. Vuelve a efectivo tras cada venta.
Modifica D-006. Revisar con el cliente a las dos semanas si débito y crédito se marcan bien.

## Fase 18 — Informe de cierre diario por caja (D-035) ✅

- [x] `CierreCaja` en el dominio, con los totales por medio y por empleado **derivados de la lista
      de ventas**: suma por medio = suma por empleado = total por construcción, y por la red viaja
      una sola cosa
- [x] El día de la tienda es un rango con hora de corte (`config.HORA_CORTE_DIA`, pregunta H10),
      leída en cada llamada. **Las ventas del día usan el mismo rango y el mismo "hoy"**
      (`reportes.dia_comercial`, ya no `date.today()`)
- [x] `del_dia_de_caja` —con `caja IS ?`, que sirve para el grupo sin caja— y `cajas_del_dia`;
      operación `cierre_de_caja` por la red. **Protocolo a la versión 5**
- [x] Pruebas del backend (`tests/test_cierre.py`, 32): caja sin ventas, dos cajas el mismo día,
      ventas sin caja y sin usuario, **dos empleados en la misma caja**, anuladas fuera, las tres
      sumas cuadran en un día revuelto, bordes del día con corte 0 y con corte 6, `dia_comercial`,
      ida y vuelta por el protocolo y, contra un servidor real, la secundaria pidiendo el cierre
      de la principal
- [x] Pantalla conectada: entrada "Cierre de caja" en la barra lateral (sin tecla), cabecera que
      dice caja, día y ventas, y un botón **"Cierre de caja"** en las ventas del día. Solo
      administrador
- [x] Pruebas de la pantalla (`tests/test_ui_cierre.py`, 33)
- [x] Mirada renderizada a 1600×1000, a 1366×768 y a 1080×680, con letra normal y "Muy grande",
      en los dos temas. Captura `docs/img/14-cierre.png`
- [x] D-035, `CLAUDE.md` y `TECNICA.md` al día. **El manual, en la fase 20**

**Criterio de aceptación:** el dueño ve, en una pantalla, cuánto se vendió en esa caja en efectivo,
en débito y en crédito, qué empleado vendió cuánto, y los productos de cada venta. **Cumplido.**

Cambios respecto a lo planificado, todos menores y reversibles:

- **Icono propio, `registradora`**, en vez de `caja`: ese es una caja de cartón, el stock, y al lado
  de "Cierre de caja" se leía como el inventario.
- **"Ver productos" va junto al título de la lista de ventas**, con el botón sin marco de las
  cabeceras, y no en la fila del día y la caja: allí, a 1080 de ancho, el texto salía cortado.
- **Si el cierre no carga** (por ejemplo, la otra caja sin red), la pantalla se vacía y lo dice, en
  vez de dejar las cifras de la vez anterior debajo del día nuevo.
- El árbol de ventas dibuja él mismo la columna de la flecha: con la hoja de estilos, el filete
  entre filas se cortaba antes de la flecha, y darle estilo a esa columna hace que Qt no la dibuje.

Arreglos de paso, fuera de la pantalla: el carril de las barras de desplazamiento salía rayado en
el tema oscuro, en cualquier lista larga (`estilos.py`); las entradas de la barra lateral sin
tecla decían "()" al pasar el ratón; `tools/capturas.py` fallaba con una carpeta de destino fuera
del proyecto, y ahora hace las capturas en una caja con nombre, como las de verdad.

**Límite conocido:** por debajo de unos 1300 de ancho los nombres de empleado se abrevian ("Marta
…"). El nombre entero sale al pasar el ratón, y plegar la barra lateral (Ctrl+B) devuelve sitio.
A 1366×768 cabe todo, también con "Muy grande". Se suma a comprobar la resolución de los PC en la
visita a la tienda.

## Fase 19 — Arqueo de caja, siempre activo (D-036) ✅

*Rehecha el 2026-09-24.* El cliente aclaró por WhatsApp que **anota todos los retiros**, que saca
plata seguido de cada caja (ej. $150.000 de la caja dos) y paga en efectivo a algunos proveedores
desde la caja, y que quiere hacerlo en el sistema para tener cifras exactas. Con eso el arqueo es
requisito suyo, y **Santiago quita el interruptor**: si existiera, un cajero podría apagarlo.

Lo que se deja de hacer respecto al diseño del 2026-09-23: el interruptor en `meta`, su pantalla
en F9, el "hueco sin declarar" al reactivarlo y probar los dos caminos.

Diseño:

- **Turno de caja**: se abre con el efectivo que hay en el cajón y se cierra contándolo. Es por
  caja, no por empleado: los empleados entran y salen con su clave dentro de una caja abierta. No
  depende del día —una caja abierta a las 23:00 y cerrada a la 01:00 es un solo turno—, así que
  la pregunta de la medianoche (H10) no le afecta. Una sola caja abierta a la vez por nombre de
  caja, con un índice único parcial en la base.
- **No se cobra con la caja cerrada.** Lo impide la sesión, del lado del servidor, no un botón:
  la caja secundaria tampoco puede saltárselo. Al intentarlo se ofrece abrirla ahí mismo, y al
  arrancar el programa se propone abrirla si está cerrada.
- **Cada venta guarda en qué turno se hizo** (`venta.turno_id`), y eso decide cuánto efectivo
  debería haber, sin comparar horas entre dos PC.
- **Salidas y entradas de efectivo**: *retiro* (el dueño saca plata; **solo con PIN de
  administrador**), *pago a proveedor* (lo anota el cajero, con el nombre del proveedor, y queda
  a su nombre), *ingreso* (sencillo que se agrega). Nunca se borran.
- **Debería haber** = efectivo al abrir + ventas en efectivo del turno + ingresos − retiros −
  pagos. **El vuelto no entra**: sale del mismo cajón y el neto es el total de la venta.
- **Conteo a ciegas** (aprobado por Santiago): quien
  cierra escribe lo que contó sin ver cuánto debería haber. El esperado y la diferencia los ve
  solo el administrador, y el servidor ni siquiera se los manda a un cajero. Al cerrar se guarda
  el esperado de ese momento, lo contado, la diferencia, quién y una nota opcional. No bloquea
  nada (H1d sin respuesta).
- **Monto sugerido de apertura**, en `meta`, lo fija el administrador. Se propone al abrir; quien
  abre escribe lo que de verdad hay.
- Pantalla **Efectivo**, en la sección CAJA de la barra lateral, para cualquier empleado: estado
  de la caja, las salidas y entradas del turno, y los botones. El administrador ve además la
  cuenta del esperado y los cierres anteriores con su diferencia.
- Por la red viaja todo con identificador de intento, como el cobro (D-024): un reintento no
  anota dos veces un retiro.

- [x] Migración 6: `turno_caja` (con índice único parcial: una caja abierta por nombre),
      `movimiento_efectivo` y `venta.turno_id`. **Esquema a la versión 6**
- [x] Dominio (`TurnoCaja`, `MovimientoEfectivo`, `TipoMovimiento`), `repositories/arqueo.py` y
      `services/arqueo.py` con sus reglas; error nuevo `CajaCerrada`
- [x] La venta toma el turno abierto de su caja dentro de su transacción; `SesionLocal` —que es
      también el servidor— no cobra con la caja cerrada
- [x] Siete operaciones nuevas (26 en total), **protocolo a la versión 6**
- [x] Pantalla **Efectivo** en la sección CAJA, diálogo de montos, apertura al cobrar y al arrancar
- [x] Pruebas: `tests/test_arqueo.py` (64, servicio y red contra un servidor real) y
      `tests/test_ui_efectivo.py` (25). La ventana de las pruebas trabaja ahora en "Caja 1", abierta
- [x] Mirada a 1600×1000, 1366×768 y 1080×680, normal y "Muy grande", en los dos temas.
      Captura `docs/img/15-efectivo.png`. `DESPLIEGUE-TIENDA.md` con los pasos de la visita

**Criterio de aceptación:** al cerrar una caja, el administrador ve cuánto debería haber en el
cajón —con los retiros y pagos del día descontados— y cuánto se contó, y ningún cajero puede
anotar un retiro, cobrar con la caja sin abrir ni apagar el arqueo. **Cumplido.**

Notas de la construcción:

- **"Debería haber" va en el color del texto, no en el verde de los totales**: no es algo que
  "salió bien". En negativo va en rojo: en un cajón es imposible, y señala una salida mal anotada.
- **La cuenta se enseña como en un cuaderno**: una tarjeta con los cuatro renglones y otra con el
  resultado. Cinco tarjetas en fila no cabían a 1080 con la letra más grande.
- Una fuga encontrada por las pruebas: la pantalla guardaba un método de la ventana y eso hacía un
  ciclo que impedía liberarla al cerrarla; cada cambio de tema tardaba más que el anterior. Va por
  referencia débil.
- `tools/capturas.py` abre las dos cajas al empezar: si no, el primer cobro esperaría un clic.

**Límite conocido:** a 1080×680 con "Muy grande", las dos tablas quedan con una fila visible cada
una (se desplazan). Falta alto, no ancho; a 1366×768 se ve todo.

**Conteo a ciegas aprobado por Santiago** el 2026-09-24 (D-036, punto 7). Si algún día se quiere
quitar, basta con devolver el esperado a cualquier usuario en `services/arqueo.py::_visible_para`.

## Fase 20 — Documentación y manual · manual hecho, falta el resto

**2026-09-25: el manual está hecho**, como PDF para entregar al cliente:
`docs/Manual-de-usuario-Punto-y-Fama.pdf`, generado desde `docs/manual/manual.html` con
`python tools/manual_pdf.py`, con las capturas regeneradas ese día. Cubre todo lo de abajo
salvo la nota de los nombres de caja, que es de instalación y está en `LEEME-PRIMERO.txt`. Ya no
publica ningún PIN. `MANUAL-USUARIO.md` queda como puntero al PDF. **Falta:** `GUION-DEMO.md`
(arrancar con `--demo`) y `README.md`.

Lo que se pedía, para contrastar:

Decidido: **un solo manual**, el que ya existe, **escrito al final** con todo hecho. Lo que hay que
tocar en `docs/MANUAL-USUARIO.md`:

- Sección 1: publica `1111` y `1234`. Sacarlos a un recuadro "solo para la demostración (`--demo`)".
- Sección 12: dice "No permite crear usuarios ni cambiar los PIN", que ya es falso.
- Vender: el medio de pago y F11. Atajos: F11.
- Apartados nuevos: Usuarios (alta, PIN que se enseña una vez, PIN nuevo, baja y reactivar, que la
  baja no borra sus ventas); Cierre del día (qué es cada número, y que no cierra nada); el tamaño de
  letra en F9.
- Nota: cada caja firma con su nombre, y dos nombres iguales mezclan el cierre.

También: `docs/GUION-DEMO.md` (arrancar con `--demo`), `README.md`, y revisar que las capturas de
`docs/img/` estén al día.

---

## Fase 21 — Venta por peso (D-037) ✅

*2026-09-25.* Pedida por el cliente: pan, pollo y jamón a precio por kilo, con los gramos
tecleados en la caja.

- [x] Migración 7: `producto.por_peso` y `venta_linea.gramos`. **Esquema a la versión 7**
- [x] Precio al peso más cercano, en enteros; tope de 50 kg por línea
- [x] Carrito: pedir gramos, sumar al reescanear, volver a pesar, quitar; viaja por la red
- [x] Cobro: el servidor decide si es por peso; stock en gramos que no impide vender
- [x] Código interno para productos sin código (`2000001`...)
- [x] **Protocolo a la versión 7**
- [x] Pantallas: ventana del peso con el precio en vivo, líneas con "350 g" y "$7.990/kg",
      formulario de producto con "Se vende por peso", consulta, búsqueda e informes
- [x] "Cierre de caja" pasa a "Ventas por caja" (Santiago)
- [x] Pruebas: 53 nuevas; migración de una base de la tienda de la versión 3 a la 7
- [x] Capturas 16 a 18 y sección 6 del manual

**Criterio de aceptación:** el pan sin código se vende buscándolo por nombre y tecleando los
gramos, el jamón escaneado igual, el precio es exacto al peso, y todo lo que se vendía por unidad
sigue igual. **Cumplido.** Queda por ver en la tienda cómo pesan hoy: si la balanza imprime
etiquetas con código, leerlas es un paso más (D-037, punto 9).

---

## Fase 22 — Errores encontrados antes de la visita (2026-09-25)

Revisión completa del código la víspera de instalar en la tienda. Las 641 pruebas estaban en verde
y la migración de una base como la de la tienda (versión 3) a la 7 recorre todas las pantallas sin
fallos; lo que sigue lo encontró la lectura del código y se reprodujo con un script antes de
tocarlo.

**Graves: alteran datos sin avisar.**

- [x] **1. En la caja 2 se puede perder una venta entera.** Si un cobro agota el tiempo límite
      pero el servidor sí lo registró, y el cajero cancela la venta (F6) o cambia de usuario, el
      identificador del intento de cobro (D-024) sigue guardado y se reutiliza con el cliente
      siguiente. El servidor lo toma por un reintento y devuelve la venta anterior: la nueva no se
      registra, el stock no baja y la pantalla anuncia el folio y el total de la anterior.
      `ui/venta_view.py`, `cancelar_venta` y `cobrar`.
      *Arreglo:* el intento se olvida al empezar una venta nueva (cobrada, cancelada o por cambio
      de usuario) y cuando el servidor contesta que no; solo se conserva tras un cobro **sin
      respuesta**, que es el único que pudo registrarse. Si en el reintento la venta registrada
      no es lo que hay en pantalla porque el carrito cambió, se avisa al cajero. Y cancelar tras
      un cobro sin respuesta avisa de que ese cobro pudo quedar registrado.
- [x] **2. Editar un producto pisa su stock con el de cuando se abrió la pantalla.** La lista de
      Productos se carga al entrar, y guardar un cambio de precio escribe también ese stock viejo:
      lo que vendieron las cajas entre medio desaparece. Si el stock ya era negativo y cambió,
      cambiar solo el precio da "El stock no puede ser negativo". `ui/productos_view.py`,
      `services/catalogo.py::actualizar_producto`.
      *Arreglo:* el formulario manda el stock solo si se tocó; sin él, el servicio conserva el de
      la base, leído dentro de la transacción. Editar y "Stock" parten del producto tal como está
      en la base al pulsarlos, no del de la lista. **Protocolo a la versión 8**: el stock puede
      viajar vacío, y un servidor de la 7 fallaría con eso.

**Medio.**

- [x] **3. El conteo a ciegas se puede saltar.** Tras "Ver las cuentas" con el PIN del dueño en el
      PC del cajero, "Debería haber" queda a la vista, y "Actualizar" lo refresca, hasta salir de
      la pantalla. Y si con las cuentas a la vista cierra la caja el cajero, al dueño no se le
      enseña la diferencia. `ui/efectivo_view.py`.
      *Arreglo:* las cuentas vistas con un PIN prestado se ocultan solas a los dos minutos, y hay
      un botón "Ocultar las cuentas" para hacerlo antes. Al administrador que opera su propia
      caja no se le ocultan. Si la cajera cierra con el dueño mirando, él ve la diferencia.
      Manual actualizado (sección de Efectivo) y PDF regenerado.

**Menores.**

- [x] 4. Ajustar stock con un stock negativo: "−1" sobre −3 salta a 0 y dice "Entran 3 unidades".
      *Arreglo:* restar ya no baja de cero ni del negativo que había; un negativo se puede subir
      hacia cero (el servicio lo acepta, precisado en D-009); Enter guarda también sobre un
      negativo; y "Entra 1 unidad" en singular.
- [x] 5. Descuento a un producto por peso: la opción dice "(1 unidad)" en vez de los gramos.
- [x] 6. El stock por unidad puede quedar negativo (D-009, hoy) pero el de peso se corta en 0; y el
      manual, al decir que el peso "nunca impide vender", da a entender que la unidad sí.
      *Arreglo:* la diferencia **se mantiene**, porque la decidió D-037 (punto 5); queda
      explicada en D-009. El manual dice ahora que la falta de stock nunca impide vender, y que
      el negativo avisa de que falta cargar mercadería.
- [x] 7. Siete respaldos, uno al abrir y otro al cerrar: cubren tres o cuatro días.
      *Arreglo:* se guardan los 7 más recientes y, además, el último de cada uno de los últimos
      30 días (`config.RESPALDOS_DIAS`).
- [x] 8. `CLAUDE.md` da D-018 como en pie ("el stock no cambia sin dejar rastro"), pero la fase 9
      no está hecha. No prometerlo en la visita. *Corregido en `CLAUDE.md`.*

---

## Fase 23 — La caja principal se congelaba en la tienda (2026-09-26)

El día de la instalación, en el PC 1: tras cambiar de un cajero a un administrador y moverse por
la barra lateral, el programa quedó en "No responde". El registro de la tienda mostró la causa:
ocho `AttributeError: '_AparicionDeVentana' object has no attribute '_anim'` seguidos, en
`ui/movimiento.py`, justo antes de que hubiera que cerrarlo.

**Causa.** El filtro que funde cada diálogo al abrirse (`_AparicionDeVentana`) solo lo sujetaba
Qt, como hijo de su ventana; desde Python no lo sujetaba nadie. Cuando el recolector de Python
limpiaba, podía vaciarle el estado mientras Qt le seguía mandando eventos, y cada evento
reventaba. El manejador global abría un aviso de error por cada uno, uno dentro de otro, y la
caja se congelaba. Depende de cuándo recolecta Python, por eso salió tras once minutos de uso y
no en las pruebas.

- [x] Los filtros de aparición quedan sujetos desde Python (`movimiento._apariciones`) y se
      sueltan al destruirse su ventana
- [x] Red de seguridad: un filtro sin estado deja pasar el evento sin fundido, en vez de fallar
- [x] El delegado del destello del carrito tenía el mismo riesgo y se sujeta en la vista
- [x] El aviso de "Ocurrió un error" no se abre dentro de otro: con uno abierto, el resto solo
      se anota en el registro
- [x] 5 pruebas nuevas, que fallan con el código anterior

**Segunda vuelta, el mismo día: seguía congelándose, también sin animaciones**, al cambiar
mucho de pantalla. La causa de verdad era otra, y solo se ve con el catálogo de la tienda
(unos 2.000 productos): **entrar por segunda vez a Productos tardaba 127 segundos**; la primera,
0,09. Al volver a llenar una tabla que ya tenía filas, con columnas en `ResizeToContents`, Qt
volvía a medir la columna entera tras cada celda reemplazada. Con los 65 productos de ejemplo
no se notaba. "Ventas del día" tenía lo mismo, en menor medida: más de 2 segundos con 150 ventas.

- [x] `tablas.rellenar`: vacía la tabla y para el dibujo antes de llenarla. Productos y Ventas
      del día pasan a unos 0,06 s por entrada, vuelta tras vuelta, con 2.000 productos y 400
      ventas. Las demás tablas tienen pocas filas y se dejan como estaban
- [x] **El programa tardaba 13 s en aparecer en el PC 1**: `HTTPServer` le pregunta al DNS el
      nombre del equipo, y en la tienda, con dirección fija y sin DNS, esperaba a que la
      consulta se agotara. Se le daba doble clic otra vez y quedaron **cuatro programas abiertos**
      a la vez. El servidor ya no pregunta
- [x] **En Windows, dos programas podían escuchar en el mismo puerto** (`SO_REUSEADDR`), así que
      el aviso de "el programa ya está abierto" nunca salía. Ahora el segundo falla al abrir el
      puerto y lo dice
- [x] 3 pruebas más, que fallan con el código anterior

---

## Fase 24 — Cualquier empleado administra los productos (D-038) ✅

*2026-10-05.* Pedida por el cliente el 2026-10-01: "Al ingresar productos al sistema lo puede hacer
cualquier usuario." La primera redacción dejaba precio, stock y bajas con PIN; **Santiago la cambió
antes de construirla: el cajero hace en Productos todo lo que hacía el administrador.** Ver D-038.

- [x] `services/auth.exigir_sesion`: basta un usuario con sesión. La usa también el arqueo, que
      tenía su propia copia
- [x] `services/catalogo.py`: crear, actualizar, dar de baja y códigos pendientes, con
      `exigir_sesion` en lugar de `exigir_admin`
- [x] F7 entra a Productos sin PIN, con el usuario de la caja; si se cambia de usuario (F10), la
      pantalla pasa al nuevo
- [x] Protocolo a la **versión 9**: no cambia ningún mensaje, pero un servidor de la 8 les negaría
      Productos a los cajeros de la secundaria
- [x] Pruebas: el cajero hace todo, en el servicio y por la red; sin sesión, nada; F7 no pide PIN.
      Las de "un cajero que cancela no entra" pasan a Usuarios, que sigue siendo del administrador
- [x] Manual (`docs/manual/manual.html`): tabla de permisos, sección 14 y F7
- [x] PDF del manual regenerado (`python tools/manual_pdf.py`)
- [x] `.exe`, kit del pendrive y los dos PC: instalada el 2026-10-10, junto con las fases 25 y 26

**Riesgo aceptado:** sin la fase 9 (D-018) no queda rastro de quién cambió un precio o un stock.

**Criterio de aceptación:** un cajero crea, edita, ajusta stock y da de baja productos sin que
nadie ponga su PIN, en cualquiera de las dos cajas; sin sesión no se puede, ni llamando al servidor
directamente. **Cumplido**, e instalado en la tienda el 2026-10-10.

---

## Fase 25 — Buscar por nombre al lado del código, y el vuelto en efectivo (D-039) ✅

*2026-10-10.* Pedidas por el cliente ese día, en la tienda. Ver D-039.

- [x] Campo **"Por nombre"** al lado del código: la lista sale al escribir, con el primero
      marcado; flechas y Enter. F3 lleva ahí. El foco vuelve al código después de agregar
- [x] Un código escrito o escaneado en el campo del nombre se agrega como código
- [x] **Error encontrado al construirla:** con un solo resultado, el Enter de la lista llegaba
      también al campo y el producto entraba dos veces. Arreglado y con prueba
- [x] `services/venta.calcular_vuelto`: pago justo, no alcanza ("Faltan $500"), montos absurdos
- [x] **Ventana del vuelto** en efectivo, en lugar de la confirmación: Enter vacío es pago justo,
      no deja cobrar si no alcanza, pide revisar un vuelto de $20.000 o más. Al reintentar un
      cobro fallido, trae escrito el monto. El aviso dice el vuelto durante 30 s
- [x] Textos de ayuda de los dos campos medidos para que quepan a 1280 px con letra muy grande
- [x] **Ventanas que no se destruían.** Al revisar las capturas salió que cada ventana abierta con
      `.pedir()` —peso, y ahora vuelto— quedaba viva y oculta hasta cerrar el programa, con su
      fundido enganchado. Con el vuelto serían cientos por caja y por día. `dialogos.ejecutar_y_soltar`
      las destruye al cerrar: vuelto, peso, confirmar, avisos y código no encontrado. Con prueba
- [x] Pruebas (`tests/test_ui_nombre_y_vuelto.py`), con teclas de verdad para el Enter
- [x] Manual: secciones 5, 6, 7, 8, 15 y teclas; capturas y PDF regenerados (mismas 19 páginas)
- [x] `.exe` y kit del pendrive (`E:\PUNTO-Y-FAMA`), comprobado archivo por archivo (2026-10-10)
- [x] Instalado en los dos PC con `ACTUALIZAR-ESTE-PC.bat` (2026-10-10)

**Sin cambios de base ni de protocolo:** el monto recibido no se guarda.

**Criterio de aceptación:** el pan se agrega escribiendo "pan" y Enter, sin abrir ventanas; en
efectivo se ve el vuelto antes de cobrar; con tarjeta no cambia nada. **Cumplido** en código y
pruebas, e instalado en la tienda el 2026-10-10.

---

## Fase 26 — Recargo de los cigarros pagados con tarjeta (D-040) ✅

*2026-10-10.* Pedido por el cliente ese día: una casilla para marcar los cigarros, y $500 más por
cajetilla si se paga con débito o crédito, con el monto modificable. Ver D-040.

- [x] Migración 8: `producto.es_cigarro` y `venta.recargo_clp`, con 0 por defecto; probada desde
      una base de la versión 7 con datos
- [x] `catalogo.recargo_cigarro` / `fijar_recargo_cigarro` (en `meta`, solo administrador, de $0
      a $10.000); un cigarro no se vende por peso
- [x] El carrito cuenta cajetillas y calcula el recargo por medio; **el servidor lo recalcula** con
      la base y rechaza el cobro si el monto que mostró la caja ya no es el vigente, o si el
      producto dejó de ser cigarro (o pasó a serlo) con el carrito abierto
- [x] Protocolo a la **versión 10**: producto, venta y carrito llevan lo suyo, y dos operaciones
      nuevas, `recargo_cigarro` y `fijar_recargo_cigarro`
- [x] Venta: el total cambia al marcar débito o crédito, con una fila "Recargo cigarros · 2 × $500";
      la confirmación lo dice; si el servidor rechaza por recargo cambiado, la pantalla muestra
      el total nuevo antes del aviso
- [x] Arreglado antes de que pasara: el reconocimiento de reintentos comparaba el total del
      carrito sin recargo, y una venta con tarjeta habría disparado el aviso de "venta
      registrada en el intento anterior"
- [x] Productos: casilla "Es cigarro" (se apaga con "por peso"), "· cigarro" en la lista, el filtro
      "cigarro" los muestra, y abajo el recargo con "Cambiar recargo" (PIN de administrador)
- [x] Ventas del día y cierre muestran el recargo de cada venta
- [x] Dos cajetillas en el catálogo de ejemplo, al final para no mover códigos
- [x] Pruebas (`tests/test_recargo_cigarros.py`, 47): ajuste, carrito, cobro, migración, red y
      pantallas
- [x] `.exe` y pendrive, comprobado archivo por archivo. **Migración probada con la base real**
      (respaldo del PC 1 del 2026-10-10, 11:20: 796 productos, 328 ventas): solo cambia la
      versión; conteos y sumas idénticos, y el programa arranca contra ella
- [x] Instalado en los dos PC (2026-10-10)
- [ ] **Por confirmar:** que se marcaron los cigarros del catálogo real
- [ ] **Por confirmar — dato malo encontrado en esa base:** "Leche de Frutilla Soprole 200ml" (código interno
      2000002) tiene de precio su código de barras, $7.802.900.056.025. Nunca se vendió.
      Corregirlo en la tienda. *Recomendación, sin pedir:* un tope al precio en el formulario

**Criterio de aceptación:** dos cajetillas pagadas con débito cobran $1.000 más y se ven así en la
pantalla, en las ventas del día y en el cierre; en efectivo no cambia nada; el dueño cambia el
monto y vale en las dos cajas; nadie puede cobrar un total distinto del que se mostró.
**Cumplido**, e instalado en la tienda el 2026-10-10.

---

## Fase 27 — Pedir un producto por peso dando el monto ✅

*2026-10-12.* Pedido por el cliente: cuando le piden "deme $2.000 de marraqueta", el cajero
calculaba de cabeza cuántos gramos son. Ahora escribe el monto y el programa dice los gramos,
sin perder lo de siempre (gramos → precio). Ver D-037, punto 10.

- [x] `utils/money.gramos_por_monto`: los gramos de un monto, al gramo más cercano
- [x] Ventana del peso: campo **"En pesos"** al lado de los gramos (`Tab` para pasar), cada uno
      llena el otro
- [x] **Se cobra el monto justo** (Santiago, 2026-10-12, tras probar la primera versión, que
      cobraba el peso más cercano y avisaba de la diferencia): `LineaCarrito.monto_clp`. Sumar a
      la línea conserva lo de cada parte; volver a pesar con gramos vuelve al precio del peso
- [x] El servidor comprueba que el monto corresponda a los gramos. **Protocolo a la versión 11**
- [x] Montos que no son montos, negativos, de más de 50 kg y productos a $0 el kilo
- [x] Pruebas en `test_venta_por_peso.py` y `test_ui_peso.py`, con teclas de verdad
- [x] **Ventana del vuelto rediseñada** (pedido de Santiago, de paso): sin el texto de relleno en
      letra gigante, "Paga con" con una pista debajo, y el vuelto en una franja verde con su
      rótulo al lado
- [x] Manual, sección 6: "Deme dos mil pesos de pan"
- [x] Capturas y PDF del manual regenerados (2026-10-22, con la fase 28)
- [x] Instalada en los dos PC el 2026-10-24, con la fase 28

**Sin cambio de base** (`venta_linea.subtotal_clp` ya guardaba el importe de la línea), pero
**protocolo a la 11**: los dos PC se actualizan juntos.

**Criterio de aceptación:** "$2.000 de marraqueta" a $1.300 el kilo dice 1.538 g y cobra
$2.000 justos, en la pantalla y en la venta guardada; escribir los gramos funciona como antes.

---

## Fase 28 — La caja 2 sin conexión: la dirección del cable se vigila sola (D-041) ✅

*2026-10-21/22.* **Lo que pasó.** La caja 2 decía "No hay conexión con la caja principal". Se
diagnosticó a distancia, con fotos:

1. En el PC 1, el programa abierto no había podido abrir el puerto 8477 (WinError 10048): había
   otra copia abierta. Se arregló reiniciando el PC 1 y dejando que el programa se abriera solo.
2. Aun así, la caja 2 seguía sin conexión: el navegador del PC 2 no llegaba a
   `192.168.50.1:8477` ("tardó demasiado en responder"), y el del PC 1 sí. `ipconfig`: el PC 1
   tenía `192.168.50.1` en el cable; **el PC 2 tenía `169.254.187.210`, "de configuración
   automática"**, en vez de `192.168.50.2`. El cable estaba bien: con el cable cortado no hay
   dirección ninguna.
3. Se arregló con `netsh interface ipv4 set address name="Ethernet" static 192.168.50.2
   255.255.255.0` en el PC 2, como administrador.

**Causa.** Algo le borró al PC 2 la dirección fija; casi seguro una actualización de Windows o
del controlador. El kit la ponía sin apagar la automática (DHCP) de forma explícita.

- [x] `_red_cable.ps1` apaga la automática antes de poner la fija
- [x] `-Proteger`: tarea "Punto y Fama - Vigilar red" (SYSTEM, al encender y cada 10 minutos)
      que repone la dirección si falta, reconociendo la tarjeta por su MAC, y lo anota en
      `C:\ProgramData\PuntoYFama\red\vigilar.log`. Si está bien, no toca nada
- [x] El script de la tarea, en una carpeta que solo SYSTEM y Administradores escriben
- [x] `-Simular`, para ver lo que haría sin tocar nada
- [x] `PROTEGER-RED.bat`: elige la dirección según `red.json`; no toca base ni programa.
      `PASO-3` y `PASO-4` también instalan la vigilancia
- [x] La caja 2 dice cuándo la culpa es suya (`red/diagnostico.py`): sin dirección en la red de
      la principal, el aviso lo dice y nombra `PROTEGER-RED.bat`
- [x] Pruebas: `test_diagnostico_red.py` (13); `PROTEGER-RED.bat` probado con los cuatro casos de
      `red.json`, con dobles en vez de los scripts reales
- [x] **El programa no se abre dos veces en el mismo equipo** (2026-10-24, pedido por Santiago;
      estaba en "Mejoras anotadas"). La otra mitad del 2026-10-21: un candado (`QLockFile`,
      `programa.lock` en la carpeta de datos); la segunda copia avisa "ya está abierto" y se
      cierra. Un programa que muere de golpe no deja el candado puesto. El rescate de
      administrador también se niega con el programa abierto. Pruebas en
      `test_una_sola_copia.py` (5), con un segundo proceso de verdad
- [ ] **Sin probar en un equipo con cable:** registrar la tarea y cambiar la dirección. El de
      desarrollo no tiene tarjeta de cable; se probó en simulado. Se prueba en la tienda
- [x] **Pendrive listo (2026-10-24)**, `E:\PUNTO-Y-FAMA`: programa (173 archivos), kit (16) y manual comparados
      por SHA-256 con el original, sin diferencias; `--verificar` desde el pendrive, correcto.
      816 pruebas en verde
- [x] Instalada en los dos PC el 2026-10-24
- [ ] *Por confirmar:* la prueba de abajo (la dirección se repone sola)

**Criterio de aceptación, en la tienda:** tras `PROTEGER-RED.bat` en los dos PC, en el PC 2
(como administrador) se pone a propósito la automática —`netsh interface ipv4 set address
name="Ethernet" dhcp`—; en 10 minutos como mucho, o al reiniciar, vuelve sola a `192.168.50.2`,
la caja 2 conecta y `vigilar.log` lo cuenta.

---

## Fase 29 — Los productos dados de baja ya no ocupan su código a escondidas ✅ en código

*2026-10-24.* **Lo que pasó.** En la tienda, un Raid "no funcionaba": al cargarlo decía "Ya existe
un producto con ese código", no aparecía al buscarlo, y al escanearlo tampoco. Se revisó el
respaldo del PC 1 de ese día (`RESPALDOS\PC1-20261024-124314`, 1.035 productos):

- **Un "lays" (`7802000021763`) dado de baja el 2026-09-14** se escaneó **11 veces** como "no
  encontrado" hasta el 2026-10-19, y hay un "lays queso cheddar" cargado con un código inventado
  (`2896527`). Es el mismo síntoma: un producto dado de baja **sigue ocupando su código**, no se
  ve en ninguna lista, no se vende, y el programa no tenía forma de verlo ni de reactivarlo.
- **El Raid** es casi seguro "Raid mata mosca, mosquito y zancudos 255g", cargado el 2026-10-24 a
  las 08:41 con un código inventado (`2896533`). **Su código real no está en el respaldo**, así
  que no se pudo confirmar quién lo ocupa. Con esta versión, escanearlo dirá el nombre del
  producto que lo tiene.

**El hueco.** Desde D-038 cualquier empleado da de baja productos, y la baja es lógica (no se
borra, por el historial). Pero el código quedaba ocupado, y los mensajes no decían por quién.

- [x] `ProductoDeBaja` (un `ProductoNoEncontrado` que dice de qué producto era el código)
- [x] Escanear un código dado de baja: la venta dice "«lays» (código …) está dado de baja. Para
      venderlo, actívelo en Productos"; la consulta de precio, lo mismo. Sigue quedando en
      pendientes
- [x] **Crear un producto con ese código pregunta si activarlo**, con los datos que se
      escribieron. Es el mismo registro: sus ventas pasadas se conservan. Recomendado por Claude
      y aceptado por Santiago al pedir "hay que trabajar"
- [x] "Ya existe un producto con el código …" dice ahora **de cuál** («nombre»), al crear y al
      cambiar un código; cambiar al código de uno dado de baja explica cómo usarlo
- [x] **Protocolo a la versión 12** (error nuevo y `crear_producto` con `reactivar`)
- [x] Pruebas: `test_productos_de_baja.py` (18), con un servidor de verdad para la caja 2
- [ ] Instalar en los dos PC (protocolo 12: el mismo día)
- [ ] **En la tienda, arreglar los datos:** escanear la bolsa del "lays" y el Raid; donde diga
      "dado de baja", crearlo en Productos con su código y su nombre (el programa ofrece
      activarlo); después dar de baja los que quedaron con código inventado (`2896527`,
      `2896533`) si son el mismo producto

**Criterio de aceptación:** escanear un producto dado de baja dice su nombre; crearlo con su
código lo trae de vuelta con los datos nuevos y sus ventas anteriores; nadie vuelve a ver "ya
existe" sin saber de qué producto se trata.

---

## Fase 31 — La lista de los productos por peso, en la venta ✅ en código

*2026-12-12.* Pedido por el cliente, con una foto de la pantalla de venta marcando el hueco de la
columna derecha: buscar ahí solo entre los productos por peso y verlos en lista. También pidió
"cuadraditos" de acceso rápido, como en su programa antiguo.

- [x] **En el hueco: un buscador "Por peso" y, debajo, la lista** de los productos por peso, cada
      fila con el nombre y el precio del kilo, los más vendidos del mes primero
- [x] Filtra sin tildes ni mayúsculas, con varias palabras en cualquier orden ("jamon" encuentra
      "Jamón pierna"). Un clic en una fila, o Enter, la agrega: es lo mismo que escanearla, abre
      la ventana del peso. ↑↓ recorren la lista sin soltar el buscador; Escape vuelve al escaneo
- [x] **Solo usa el espacio que sobra**: la tarjeta no reclama altura. Si el hueco se achica, la
      lista se acorta y se desplaza; si no cabe, se oculta antes que encimarse
- [x] ~~**El aviso de cada escaneo flota** sobre el final de la lista~~. *Desde el 2026-12-16 el
      aviso va en la cabecera del carrito y al agregar no hay aviso (ver "Revisión antes de la
      visita")*
- [x] Ni el buscador ni la lista le quitan el foco a la pistola
- [x] La lista se pide con una consulta propia (`productos_por_peso`), no con el catálogo entero:
      en la caja 2 cruza la red. Va en el **protocolo 12**, que todavía no se instala
- [x] Se recarga al volver a la pantalla de venta; si la principal no contesta, queda la de antes
- [x] **Arreglado de paso:** con la letra "muy grande", el botón "Efectivo" se cortaba
      ("Efectivc"; se ve en la foto del cliente). El selector de medio ya no crece con la letra,
      como los demás controles que se usan de cerca
- [x] Pruebas: `test_accesos_por_peso.py` (19), con la caja 2 contra un servidor de verdad
- [ ] Instalar con la fase 29 (protocolo 12: los dos PC el mismo día)

**Lo que se probó y se descartó (Santiago, 2026-12-12):** primero, cuadrados en el hueco, que con
la letra agrandada de la tienda aplastaban la tarjeta de cobro; después, cuadrados desplegados
encima del carrito, que a Santiago no le gustaron. **Los accesos rápidos se omiten:** la lista,
con los más vendidos primero, ya cumple ese papel.

**Criterio de aceptación:** en la tienda, con su letra y a mitad de venta, el cajero escribe "pan"
en "Por peso" o hace clic en la fila del pan, escribe los gramos y el pan queda en el carrito, sin
que la tarjeta de cobro cambie de lugar.

---

## Fase 32 — Categorías de productos e informe de reposición en PDF (D-044) ✅ en código

*2026-12-12.* Pedido el mismo día que la fase 31: un documento con los productos que tienen poco
stock o no tienen, cuánto queda de cada uno y sus proveedores, y una categoría en los productos.
Santiago decidió primero un mínimo único para todo el catálogo; **ese mismo día el cliente
pidió que cada producto tenga su mínimo en la ficha**, y quedó así: **el suyo, o el general si se
deja vacío**. **PDF para imprimir** y los **proveedores, por decidir** (ver "Decisiones
pendientes"), por decisión de Santiago. Va sumado a la cotización de las fases 25 a 31.

- [x] **Migración 9 (esquema a la versión 9):** tabla `categoria` (nombre único, sin distinguir
      mayúsculas), `producto.categoria_id` y `producto.stock_minimo`, nulas; borrar una categoría
      deja a sus productos sin categoría (`ON DELETE SET NULL`), nunca los borra. **Crea las tres
      de la tienda: Abarrotes, Licorería y Confitería** (las dio el cliente el 2026-12-14; se
      agregaron a la migración porque todavía no está instalada en la tienda)
- [x] **Stock mínimo en la ficha de cada producto**; vacío, usa el general (5 mientras no se
      cambie). Lo que se vende por peso no lo muestra
- [x] Servicio: crear, cambiar nombre y borrar categorías; **ponerle una categoría a varios
      productos de una vez** (el catálogo de la tienda tiene unos mil sin categoría); el mínimo de
      stock en `meta` ($5 por defecto, de 0 a 100.000), y lo que tiene el mínimo o menos. Cualquier
      empleado con sesión, como el resto de Productos (D-038)
- [x] **El informe deja fuera lo que se vende por peso** (su stock son gramos que nadie pesa,
      D-037) y lo dado de baja; incluye el stock negativo (vendido sin cargar) y lo marca en rojo
- [x] Productos: columna y **filtro por categoría**; marcar varias filas (Ctrl o Mayús) y
      "Categoría" para ponérsela de una vez, escribiendo una nueva o eligiendo una existente; desde
      ahí también se cambia el nombre de una o se borra; la categoría en el formulario del producto
- [x] El rojo del stock bajo en la lista sigue al mínimo de cada producto (antes era un 5 fijo)
- [x] **"Reponer (PDF)"**: pregunta el mínimo general (y lo guarda), arma el PDF agrupado por
      categoría, con cuánto queda, el mínimo con que entró y una columna en blanco para el pedido, lo guarda en
      `Documentos\Punto y Fama` y lo abre para imprimir. Con `QPdfWriter`: sin dependencias nuevas
- [x] Productos en dos filas (filtros arriba, acciones abajo): con la letra de la tienda, una sola
      fila con los filtros y seis botones no cabía
- [x] Protocolo: 9 operaciones nuevas y el producto trae `categoria_id` y `stock_minimo`. Sigue en la **12**, que
      todavía no se instala
- [x] Pruebas: `test_categorias_y_reposicion.py` (46), con migración desde una base de la versión 8
      y la caja 2 contra un servidor de verdad
- [ ] **Probar la migración con una copia del respaldo real del PC 1** antes de llevarla (sin
      pendrive el 2026-12-12)
- [ ] Instalar con las fases 29, 31 y 33

**Criterio de aceptación:** en la tienda, el dueño marca varios productos y les pone "Bebidas";
les pone un mínimo a los cigarros; pide "Reponer (PDF)" y le sale una hoja por categorías con lo que
está en su mínimo o por debajo, lista para imprimir.

---

## Fase 33 — Proveedores de cada producto (D-045) ✅ en código

*2026-12-13.* Lo que faltaba del pedido de la fase 32: los proveedores en el informe de
reposición. **Santiago decidió** una lista de proveedores, y que **un proveedor trae varios
productos y un producto puede venir de varios proveedores**. El informe **sigue agrupado por
categoría**, con el proveedor en una columna. El teléfono del proveedor, opcional, lo agregó Claude
para que la hoja sirva para llamar al hacer el pedido.

- [x] **Migración 10 (esquema a la versión 10):** tablas `proveedor` (nombre único sin distinguir
      mayúsculas, teléfono opcional) y `producto_proveedor` (los pares); borrar un proveedor borra
      sus pares, nunca los productos
- [x] Servicio: crear, editar y borrar proveedores; dejar a un producto con ciertos proveedores
      (el formulario) y **agregar o quitar un proveedor a varios productos de una vez**, sin tocar
      los otros proveedores que ya tenían. Cualquier empleado con sesión (D-038)
- [x] Productos: botón **"Proveedores"** (la lista, con teléfono y cuántos productos trae, y
      agregar o quitar el elegido a los productos marcados); columna **Proveedores** en la lista
      (acortada si es muy larga) y el filtro de texto también busca por proveedor
- [x] Formulario del producto: **"Proveedores … Elegir…"** abre una lista con casillas; si el
      proveedor no existe, se escribe y se agrega ahí mismo
- [x] El PDF de reposición lleva la columna **Proveedor**
- [x] Protocolo: 7 operaciones nuevas, en la **12**, que todavía no se instala
- [x] Pruebas: `test_proveedores.py` (38), con migración desde una base de la versión 9 y la caja 2
      contra un servidor de verdad
- [ ] Probar la migración con una copia del respaldo real del PC 1 (junto con la 9)
- [ ] Instalar con las fases 29, 31 y 32
- [ ] Cargar los proveedores del catálogo real: lo hace la tienda, marcando productos y usando
      "Agregar a los marcados"

**Criterio de aceptación:** en la tienda, el dueño crea "Coca Cola", marca las bebidas y se lo
agrega a todas; a una le agrega también el mayorista; pide "Reponer (PDF)" y cada producto sale con
sus proveedores.

---

## Fase 34 — Pantalla Proveedores, con su ficha de contacto, e informe más formal (D-046) ✅ en código

*2026-12-14.* Pedido de Santiago tras ver el informe: que el documento sea **"un poco más
profesional"**, con **un apartado de información de contacto**, y **una pantalla de proveedores**
donde llenar esos datos y **asignar desde ahí qué productos trae cada proveedor**.

- [x] **Ficha de contacto:** persona de contacto, correo y descripción libre (qué trae, qué día
      pasa, cómo se le paga), además del nombre y el teléfono. Todo opcional menos el nombre; el
      correo se revisa que lo parezca. Va en la **migración 10**, que todavía no se instala
- [x] Servicio `fijar_productos_de_proveedor`: deja a un proveedor con exactamente esos productos.
      Solo toca los activos: lo de un producto dado de baja se conserva por si vuelve
- [x] **Pantalla Proveedores** en la barra lateral, debajo de Productos, para cualquier empleado
      (D-038): lista con buscador (nombre o contacto) y, a la derecha, la ficha del elegido con
      sus datos y los productos que trae. **"Elegir productos…"** abre el catálogo entero con
      casillas, los que ya trae primero, buscador y "Ver solo los marcados"
- [x] El botón "Proveedores" de Productos sigue, para agregar o quitar un proveedor a los
      productos marcados en la lista
- [x] **Informe rehecho, sobrio como una factura** (Santiago pidió primero "más profesional" y,
      al ver una versión con logotipo, colores y cifras en recuadros, "lo más simple pero funcional
      e informativo posible"): en blanco y negro, sin logotipo ni colores. Arriba el negocio, la
      fecha larga y quién lo preparó, y una línea con cuántos hay por reponer, sin stock y sin
      proveedor; una sola tabla con una fila por categoría, cuyos títulos se repiten en cada hoja;
      lo agotado en negrita; "Sin proveedor" donde falta; y al final **"Contacto de
      proveedores"**: los de este pedido, con contacto, teléfono, correo, descripción y cuántos
      productos suyos hay que reponer. "Página X de Y" al pie de cada hoja
- [x] Protocolo: `crear_proveedor` y `editar_proveedor` llevan la ficha, y una operación nueva,
      `fijar_productos_de_proveedor`. Sigue en la **12**, que todavía no se instala
- [x] Pruebas: `test_proveedores_ficha.py` (39)
- [ ] Instalar con las fases 29, 31, 32 y 33, y probar antes la migración con el respaldo real
- [ ] Cargar las fichas y los productos de cada proveedor en la tienda

**Criterio de aceptación:** en la tienda, el dueño crea "CCU" con su contacto y correo, le marca
sus productos desde la pantalla Proveedores, pide "Reponer (PDF)" y al final del informe sale la
ficha de CCU con cuántos productos suyos hay que pedir.

---

## Revisión antes de la visita (2026-12-14) ✅

Antes de instalar las fases 29 a 34, una prueba de punta a punta contra **la versión que está en
la tienda** (`975013e`), sin el respaldo real (no había pendrive):

- [x] Con el programa instalado se armó una base v8 como la de la tienda: 20.075 productos,
      cigarros, por peso, el Raid y el "lays" dados de baja, 60 ventas en los tres medios y las
      dos cajas abiertas con retiro y pago a proveedor
- [x] **Actualizarla a la v10** con el programa nuevo: 30 ms; integridad y claves foráneas bien;
      productos, ventas, líneas, usuarios, turnos, movimientos, stock, precios y totales
      **idénticos**; las tres categorías creadas una sola vez aunque se abra dos veces; las
      ventas viejas sin redondeo
- [x] **Por la red**, con la caja 2: 80 comprobaciones del redondeo (1–5 baja, 6–9 sube, $5 → $0,
      tarjeta exacta, cigarros con recargo, pan por monto), productos dados de baja y
      reactivarlos, categorías, proveedores con sus fichas y errores, mínimos, informe, arqueo
      (el cierre cuadra exacto con el redondeo) y cierre por caja. **Sin fallas**
- [x] **Versiones mezcladas:** caja vieja con servidor nuevo y al revés, las dos avisan al arrancar
      y no dejan trabajar
- [x] Velocidad: escanear por la red, igual que la versión instalada (unos 20 ms); el PDF con
      3.250 productos, 3 s; Productos con 20.000 filas, 0,6 s. Cada pantalla abierta sobre la base
      actualizada, con letra muy grande, sin errores
- [x] `PuntoYFamaCaja.exe --verificar` sobre una copia de la base v8: CORRECTO
- [x] **Arreglado: buscar por nombre no ignoraba las tildes.** `LIKE ... COLLATE NOCASE` de SQLite
      solo iguala mayúsculas en letras sin tilde: "jamon" no encontraba "Jamón", ni "ñoquis" a
      "ÑOQUIS". Ahora se compara sin tildes ni mayúsculas (`utils/texto.py`, una función
      `sin_tildes` registrada en cada conexión), y `%` y `_` se buscan tal cual. Venía de antes
- [x] **Arreglado: `--verificar` no respaldaba antes de abrir la base**, y abrirla la migra. En la
      tienda no era un riesgo (el `.bat` respalda primero), pero ahora respalda como el arranque
- [x] Pruebas: `test_busqueda_sin_tildes.py` (9)
- [x] **Con el respaldo real del PC 1** (2026-12-16, `RESPALDOS\PC1-20261024-124314`: 1.035
      productos, 3.841 ventas, 12 usuarios, versión 8): actualizada a la 10 en 10 ms, **las siete
      tablas idénticas fila por fila**; ninguna venta antigua muestra redondeo; el cierre del
      23/10 cuadra en las dos cajas; 43 de los 152 productos con tilde ahora se encuentran sin
      ella; el `.exe` del pendrive pasa `--verificar` sobre esa copia
- [x] **Pendrive armado el 2026-12-16** en `E:\Principal\PUNTO-Y-FAMA` (la carpeta se movió ahí):
      programa nuevo comparado archivo por archivo (173, iguales), `LEEME-PRIMERO.txt` de esta
      visita, manual nuevo. Los `.bat` no cambiaron desde la visita del 2026-10-24
- [ ] **Datos de la tienda que hay que corregir allá** (no son errores del programa): 111
      productos con stocks imposibles (el código de barras escrito en Stock, parece) y 42
      negativos. El informe de reposición no sirve para ellos hasta contarlos
- [x] **El aviso, a la cabecera del carrito** (2026-12-16, pedido de Santiago): el aviso verde que
      salía con cada producto flotaba sobre la lista por peso, la tapaba y quitaba agilidad (el de
      la venta con vuelto duraba 30 s y parecía pegado). Ahora **al agregar no hay aviso: la línea
      agregada queda en verde** hasta el siguiente cambio del carrito, con o sin movimiento; la
      venta registrada, el vuelto y los errores salen en una línea al lado del título "Carrito",
      donde no tapan ni mueven nada. El de la venta se va al empezar el siguiente producto

---

## Fase 30 — En efectivo se cobra a la decena (D-043) ✅ en código

*Construida el 2026-10-24, retirada el 2026-12-12 sin instalarse y **repuesta el 2026-12-14**
(Santiago eligió la regla de la ley).* **Pedido por el cliente**, porque en Chile ya no se paga
con monedas de $1 y $5; se nota sobre todo en lo que se vende por peso ($2.797). Como la **Ley
20.956**: **de 1 a 5 se baja, de 6 a 9 se sube**, **solo en efectivo**, sobre el **total** de la
venta y no producto por producto.

- [x] `services/venta.redondeo_efectivo` y `Carrito.redondeo_clp`; `total_con(EFECTIVO)` ya
      redondeado. **Lo decide el servidor**, como el recargo: la caja solo lo muestra
- [x] Sin cambio de base: el redondeo va dentro de `venta.total_clp`, y `Venta.redondeo_clp` es
      la diferencia con subtotal − descuento + recargo. El arqueo suma `total_clp`, así que **el
      efectivo esperado es lo que de verdad entró al cajón**
- [x] Pantalla de venta: fila "REDONDEO" en efectivo (la misma del recargo, que nunca va con
      efectivo); el vuelto se calcula sobre el total redondeado
- [x] Ventas del día y cierre muestran el redondeo de cada venta
- [x] Pruebas: `test_redondeo_efectivo.py` (25), con la caja 2 contra un servidor de verdad
- [x] Repuesta con `git revert` del revert: el código entró sin conflictos sobre las fases 31 a
      34, y la suite entera pasa
- [ ] Instalar con las fases 29 y 31 a 34 (protocolo 12)

**Criterio de aceptación:** 350 g de jamón ($2.797) se cobran $2.800 en efectivo y $2.797 con
débito; el cierre y el arqueo cuadran con lo cobrado.

---

## Decisiones pendientes

Resueltas en esta etapa: **instalador** → D-020 · **segunda caja** → D-015 · **trazabilidad de
inventario** → D-018.

Siguen abiertas:

- [x] ~~**Proveedores**~~ → **decidido el 2026-12-13** (D-045, fase 33): lista de proveedores,
      varios por producto, columna en el informe agrupado por categoría. *Queda abierto:* si el
      "pago a proveedor" de Efectivo debería elegir de esta lista en vez de escribir el nombre

- [ ] **Arranque automático al encender el PC.** Recomendación: **no** por defecto. Secuestra el
      equipo, complica las actualizaciones y estorba si el PC se usa para otra cosa. Se deja acceso
      directo en el escritorio; si el cliente insiste, se activa en un minuto. *Matiz nuevo:* en el
      PC servidor sí tiene sentido que el servicio arranque solo, porque si no, la segunda caja
      depende de que alguien abra el programa en el primero.
- [ ] **Impresora de tickets.** Fuera del alcance hasta saber si el cliente tiene una.
- [ ] **Respaldo en dispositivo externo.** Depende de cuán críticos considere sus datos. Con dos
      PC gana peso: todo vive en uno solo de los dos.
- [ ] **Firma de código** (D-021). Tiene coste anual y es decisión de Santiago.
- [ ] **PC servidor dedicado.** Si la caja principal hace de servidor, apagarla deja muda a la
      segunda. Un mini-PC lo resuelve, pero es un coste del cliente. Con D-015 es un cambio de
      configuración, no de código.
- [ ] **Boleta electrónica ante el SII.** No está pedida y D-006 la excluye deliberadamente. Se
      anota aquí porque LocalShop la tiene y el cliente lo nombró: si resulta que era eso lo que le
      gustaba, hay que decir claramente que es otro proyecto, con certificado digital y
      responsabilidad tributaria.

---

## Sugerencias propuestas, no confirmadas

1. **Modo de carga rápida por teclado** para el peor caso del rescate: pistola → nombre → precio de
   venta → stock → Enter, sin tocar el ratón. Unas 2 horas para 300 productos entre dos personas.
   *Recomendada:* es el seguro de vida de la fase 8, y con dos campos menos por producto que antes
   del 2026-09-14 es aún más rápida.
2. **Toma de inventario físico** asistida: recorrer la tienda escaneando y anotando la cantidad
   real, y que el sistema genere los movimientos de ajuste. Va a hacer falta al menos una vez,
   porque las cantidades importadas estarán desfasadas. *Recomendada.*
3. **Catálogo demo con productos reales del cliente.** Sigue sin hacerse, y ahora es casi gratis: en
   cuanto haya CSV de importación, cargar veinte de sus productos cambia la reunión.
4. ~~**Sugerencia de precio de venta** a partir del costo y un margen objetivo.~~ *Descartada el
   2026-09-14:* dependía del precio de compra, que el cliente retiró (D-017).
