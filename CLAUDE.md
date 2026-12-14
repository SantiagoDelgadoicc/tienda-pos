# CLAUDE.md — Contexto y reglas del proyecto

## 1. Qué es esto

Prototipo de un sistema de punto de venta (POS) para una tienda pequeña.
El objetivo de esta etapa **no es entregar el sistema definitivo**, sino construir algo
lo bastante convincente como para que el cliente decida contratar el desarrollo real.

El prototipo ya se presentó y la conversación siguió. Desde el 2026-09-13 hay una **segunda etapa**
con requisitos que sí vienen del cliente: rendimiento, dos cajas, migrar su catálogo antiguo e
instalador. Ver las fases 8 a 14 de `docs/PLAN.md`.

Desde el 2026-09-18 hay una **tercera etapa**, también pedida por el cliente: un usuario por
empleado, cierre diario por caja y medio de pago. Son las fases 15 a 20 de `docs/PLAN.md`, que
empiezan con un apartado **"Cómo retomar"**: qué está hecho, qué falta y qué espera al cliente.
Las fases 15 a 19 están hechas; la 19 es el arqueo de caja, siempre activo (D-036). El manual
(fase 20) está hecho, en PDF. El 2026-09-25 se agregó la **venta por peso** (fase 21, D-037),
pedida por el cliente. Esa misma tarde, víspera de instalar, una revisión del código encontró y
arregló ocho errores (fase 22); el protocolo entre cajas pasó a la **versión 8**.

**Desde el 2026-09-26 la tienda funciona con esta versión**, en los dos PC. Ese día la caja
principal se congelaba con el catálogo real y se arregló en la visita (fase 23). El cliente pagó.
El 2026-10-05 se construyó la **fase 24**: cualquier empleado administra los productos sin PIN
(D-038); protocolo a la **versión 9**. El 2026-10-10, en la tienda, el cliente pidió buscar por
nombre al lado del código y el vuelto en efectivo: **fase 25** (D-039), y un recargo de $500 por
cajetilla de cigarros pagada con tarjeta: **fase 26** (D-040), que migra la base (esquema 8) y
sube el protocolo a la **versión 10**. Las dos se construyeron ese día y **están instaladas en los
dos PC desde el 2026-10-10**, junto con la 24. El 2026-10-12 se construyó la **fase 27** (pedir
por monto lo que se vende por peso; protocolo **11**) y, tras quedarse la caja 2 sin conexión el
2026-10-21, la **fase 28** (D-041: la dirección del cable se vigila sola). **Las dos están
instaladas en los dos PC desde el 2026-10-24.** Ese día se construyó la **fase 29** (D-042: un
producto dado de baja ya no ocupa su código a escondidas; protocolo **12**), sin instalar. Para retomar, leer primero "Cómo retomar" en
`docs/PLAN.md`.

## 2. Contexto del cliente

### Lo que dijo al principio, literalmente

> "Quiero un sistema de tienda que lea el código de barras de un producto y despliegue su precio."

No entregó ninguna otra especificación. Esto es fundamental: **casi todo lo que hay en este
repositorio más allá de "escanear → mostrar precio" es una decisión nuestra, no un requisito
del cliente.** Cualquiera que trabaje aquí debe mantener esa distinción viva.

### Primera reunión (2026-09-13)

Vio el prototipo y contó cosas que no sabíamos. En resumen:

- Su sistema anterior **se le quedaba pegado**.
- En ese sistema guardaba, por producto, **cantidad, precio de compra, precio de venta y familia**.
- Quiere **conservar esos datos**, pero el PC donde estaban no enciende.
- El sistema debe funcionar en **dos PC**.
- Quiere una **instalación mejor**.
- Mencionó **LocalShop** y preguntó si se puede hacer algo parecido.

Cuidado con esta reunión: dio **contexto, no respuestas**. Las preguntas de los bloques A a F de
`docs/PREGUNTAS-CLIENTE.md` siguen sin contestar, y varias de las cosas que damos hoy por
requisitos son en realidad interpretaciones nuestras de comentarios suyos. Están marcadas como
tales en 3.3.

Sobre LocalShop conviene saber qué es antes de prometer nada: un **servicio chileno por
suscripción, en la nube**, con catálogo precargado de miles de productos y **boleta electrónica ante
el SII**. Nada de eso está en nuestro alcance, y dos de esas tres cosas contradicen decisiones ya
tomadas (D-001 y D-006). Lo que le atrajo, según lo hablado, fue lo completo que se ve.

## 3. Trazabilidad de requisitos

Se clasifica todo requisito en una de estas cuatro categorías, y nunca se asciende de
categoría en silencio:

### 3.1 Confirmado por el cliente

De la primera conversación:

- Leer un código de barras e identificar el producto.
- Mostrar el precio de ese producto.

De la reunión del 2026-09-13:

- El sistema anterior se le quedaba pegado. → **El rendimiento es un requisito, no un lujo** (D-022).
- Ese sistema guardaba por producto: cantidad, precio de compra, precio de venta y "familia".
  *(2026-09-14: el cliente aclaró que de esos cuatro solo le interesan la **cantidad** y el
  **precio de venta**. Ver "Retirado" en 3.3.)*
- Existe un catálogo previo suyo que quiere conservar.
- El sistema debe funcionar en dos PC (D-015).
- La instalación debe ser mejor que copiar una carpeta (D-020).

De la conversación del 2026-09-18:

- **Un usuario por empleado, con su propia clave.** En una misma caja pueden vender varios
  empleados el mismo día.
- **Cierre diario por caja**, donde se vea qué empleados vendieron en esa caja y qué ventas fueron.
- **Registrar el medio de pago** de cada venta.
- Mencionó boletería, el SII, sus impresoras y un cajón de dinero que se abría solo al cobrar.
  **No se comprometió nada de eso**: es otro proyecto y está explicado en
  `docs/BOLETA-ELECTRONICA-SII.md`.

De sus respuestas por WhatsApp del 2026-09-23:

- En el cierre quiere ver **ventas en efectivo y ventas en débito y crédito, por separado**, y
  **la lista de las ventas con los productos de cada una**.
- **"Que los números y letras sean un poquito más grandes."** → Tamaño de letra ajustable (D-031).
- **"Mi logo sería ideal"**, y entregó el archivo. → Logotipo y rojo de la marca (D-030).
- **"Ponerle un poco de color y recuadros."** Santiago concede el color y descarta los recuadros.
- Sobre los retiros de efectivo escribió *"Si se anotan todos los retiros en efectivo"*, que sin
  tilde era ambiguo. **Lo aclaró el 2026-09-24**, abajo: era un sí.

De su respuesta por WhatsApp del 2026-09-24, a la pregunta de si anotan los retiros y con cuánto
parte la caja:

- **Los retiros de efectivo se anotan todos, siempre**: "si no, le robarían un montón". Hoy van a
  un cuaderno.
- **El dueño retira seguido montos grandes de cada caja**, por ejemplo $150.000 de la caja dos o
  $200.000, y **quiere hacerlo desde el sistema**, para que le dé "cifras exactas" de lo vendido.
- **Paga a proveedores en efectivo, sacando de la caja**, porque algunos lo piden así, y quiere
  anotarlo también en el sistema.
- **Hoy cada caja parte el día con un monto distinto.** Si el sistema le indica cuánto debe haber
  al abrir, él lo deja preparado antes de empezar.
- → **Cuadrar el efectivo del cajón pasa a ser requisito del cliente** (fase 19, D-036). Queda
  sin contestar quién cuenta al cerrar y qué hacen si no cuadra (H1d).

De lo que contó el 2026-09-25, que se le había olvidado:

- **Vender por peso** el pan, el pollo o el jamón: se fija el precio del kilo y en la caja se
  teclean los gramos, escaneando si tiene código y buscándolo por nombre si no (D-037). Cómo se
  lleva el stock de esos productos lo decidió Santiago: en gramos y sin impedir vender.

De sus mensajes por WhatsApp del 2026-10-01, tras unos días fuera del negocio:

- **"Al ingresar productos al sistema lo puede hacer cualquier usuario."** Le extrañó que a sus
  empleados se les pidiera su PIN para cargar un producto. → Los cajeros administran los productos
  (fase 24, D-038). Se le propuso que los cambios de precio y las bajas siguieran con su PIN; **no
  contestó a eso**: lo decidió Santiago (ver 3.2).

De lo que pidió el 2026-10-10, en la tienda (D-039):

- **Un cuadro al lado del código para agregar productos por nombre**: agregar el pan exigía dar
  "una buena vuelta" (F3 y dos ventanas).
- **Mantener que los cajeros entren a Productos** (D-038).
- **Al pagar en efectivo, una ventana que pregunte con cuánto paga el cliente y diga el vuelto.**
  Contesta la pregunta pendiente sobre el vuelto y modifica D-006. Que el monto no se guarde, que
  Enter vacío sea pago justo y que reemplace a la confirmación lo decidió Santiago.
- **Una casilla para marcar los cigarros: pagados con débito o crédito, $500 más por cajetilla.**
  Confirmó que es por cada cajetilla, igual en débito y crédito, que el monto debe poder
  cambiarse y que cobrarlo es legal en su caso (D-040).

Pedido el 2026-10-12 (fase 27, D-037 punto 10):

- **En la venta por peso, poder escribir el monto** ("deme $2.000 de pan") y que el programa
  calcule los gramos, manteniendo lo de escribir los gramos. **Se cobra el monto justo**; la
  fracción de gramo no importa (Santiago, tras probarlo). Protocolo a la **versión 11**.

Pedido el 2026-12-12 (fase 32, D-044), el mismo día:

- **Un documento con los productos que tienen poco stock o no tienen**, cuánto queda de cada uno
  y **sus proveedores**. **Un campo de stock mínimo en la ficha de cada producto** (lo dijo el
  cliente); que el vacío use uno general, y el PDF para imprimir, lo decidió Santiago. **Los
  proveedores** los decidió Santiago el 2026-12-13 (fase 33, D-045): una lista, **varios por
  producto y varios productos por proveedor**, en una columna del informe agrupado por categoría.
- **Una categoría en los productos.** Reabre la "familia" retirada el 2026-09-14 (ver 3.3). El
  2026-12-14 dio las tres que usa: **Abarrotes, Licorería y Confitería**; la base las trae creadas.

Pedido el 2026-12-12 (fase 31), con una foto de la pantalla de venta:

- **En el hueco de la columna derecha, buscar solo entre los productos por peso** ("que sea lo
  mismo que buscar con nombre, pero que salgan solo los por peso").
- **Accesos rápidos tipo "cuadraditos"**, como en su programa antiguo (pan, palta). **Se
  omitieron** (Santiago, tras probar dos versiones): la lista por peso, con los más vendidos del
  mes primero, ya cumple ese papel.

Pedido el 2026-10-24: **redondear el efectivo** (D-043), porque ya no circulan monedas de $1 y
$5. Se construyó a la decena según la Ley 20.956 (fase 30), se retiró el 2026-12-12 sin
instalarse y **Santiago lo repuso el 2026-12-14**, eligiendo la regla de la ley entre cuatro
opciones: de 1 a 5 se baja, de 6 a 9 se sube, **solo en efectivo** y sobre el total de la venta.
La regla del cliente ("5 o más, arriba") y redondear a $50 o $100 se descartaron: por arriba es
cobrar más de lo que permite la ley.

### 3.2 Decidido por Santiago (dueño del proyecto)

- Alcance: POS con venta e inventario mínimo, no solo consulta de precios.
- Usuario principal: cajero en el mostrador.
- Aplicación de **escritorio Windows**. Explícitamente **no web**: el cliente abre un acceso
  directo y el programa arranca. Sin navegador ni `localhost`.
- Entrada manual del código además de la pistola lectora.
- **Arqueo de caja siempre activo, sin interruptor** (D-036, 2026-09-24): así ningún cajero puede
  apagarlo. Cada caja se abre con el efectivo que tiene, se anota cada salida y entrada de
  dinero, y se cierra contando. **Los retiros del dueño exigen PIN de administrador; los pagos a
  proveedor los puede anotar el cajero**, con el nombre del proveedor y a su nombre. El monto de
  apertura lo teclea quien abre, con un monto sugerido que fija el administrador. **El conteo es
  a ciegas** (2026-09-24): quien cierra escribe lo que contó sin ver cuánto debería haber; eso y
  la diferencia los ve solo el administrador.
- **La medianoche (H10), decidida el 2026-09-25**: cada caja se abre al empezar el día y se
  cierra al terminarlo, como se viene haciendo, y lo vendido entre medio es de ese turno aunque
  pase la medianoche. `HORA_CORTE_DIA` sigue en 0. El informe Cierre de caja es por día de
  calendario y en ese caso partiría el turno en dos (añadido a D-036).
- La venta se cierra con su total, **el medio de pago** —efectivo, débito o crédito, que lo
  marca el cajero— y **la caja donde se hizo**, y queda registrada (D-033, D-034; los dos,
  pedidos por el cliente). Sigue sin comprobante impreso y sin boleta electrónica (D-006).
  **Desde el 2026-10-10 muestra el vuelto** en efectivo (D-039, pedido del cliente), sin
  guardar con cuánto se pagó. **Desde el 2026-10-10 los cigarros pagados con tarjeta llevan
  recargo por cajetilla** (D-040, pedido del cliente): lo calcula el servidor, va aparte en la
  venta y el monto lo cambia el administrador en Productos, para las dos cajas.
- Stack: Python + PySide6 (Qt) + SQLite.
- Acceso con PIN de cajero y modo administrador. **Desde el 2026-09-24, un usuario por empleado**
  (pedido del cliente, ver 3.1): el PIN lo genera el sistema y se enseña una vez, **nunca se entra
  sin usuario**, y el administrador olvidado se rescata con `--reiniciar-admin` (D-032). Los datos
  de ejemplo solo se cargan con `--demo`.
- Funcionamiento **sin internet**. *(Lo que decía antes esta línea —"local en un solo PC, sin red"—
  queda superado por D-015: sigue sin internet, pero ahora hay una red local entre las dos cajas.)*
- ~~Venta solo por unidad~~. *Retirado el 2026-09-25:* el cliente pidió vender por peso (ver 3.1 y
  D-037). Sigue sin haber venta a granel sin pesar.
- Rubro asumido para el catálogo demo: almacén / minimarket.
- Reportes mínimos: ventas del día.
- Descuento manual aplicable a la venta entera o a un producto concreto.
- **Proveedores, desde el 2026-12-14 (D-046):** una pantalla propia en la barra lateral, con la
  ficha de contacto de cada proveedor (contacto, teléfono, correo y descripción) y los productos
  que trae, para cualquier empleado. El informe de reposición es sobrio, como una factura (sin logo
  ni colores, por pedido de Santiago), y termina con esas fichas.
- **Productos, desde el 2026-10-05 (D-038):** cualquier usuario con sesión hace en Productos lo
  mismo que el administrador —crear, cambiar precio y stock, dar de baja, ver pendientes— sin PIN.
  Se aceptó el riesgo de que hoy no queda rastro de quién cambió qué (D-018, sin construir).
- Tema claro y tema oscuro, elegibles desde una pantalla de configuración (F9), junto con el
  sonido, la confirmación de cobro, la barra de atajos y el **tamaño de letra** (este último,
  pedido por el cliente: ver 3.1 y D-031). Se guardan en `preferencias.json`, dentro de la
  carpeta de datos.
- **La apariencia sigue el sistema visual de `docs/DESIGN.md`** desde el 2026-09-17 (D-026 y
  D-027): navegación en barra lateral plegable, lienzo de piedra cálida y tarjetas blancas.
  **Cada color significa algo, y lo mismo en todas partes**: **rojo** (el del logotipo, D-030)
  para dónde estoy, dónde está el foco y lo que cancela o borra, siempre en lavado o filete;
  **verde** para lo que salió bien y lo que confirma, que es el único que va relleno; y desde el
  2026-09-24, **un color por medio de pago** —azul débito, violeta crédito, efectivo sin
  color—, el mismo en el cobro y en los informes (D-034). El cliente pidió color; los recuadros
  que pidió con él se descartaron.
- **Movimiento breve y con propósito** desde el 2026-09-23 (D-029): destello verde en la línea
  del carrito que cambia, fundido del aviso de escaneo y plegado animado de la barra lateral.
  Además: fundido del precio en la consulta y de los diálogos, y sacudida del PIN incorrecto.
  Se apaga desde F9. Las reglas están en la sección «Movimiento» de `docs/DESIGN.md`.
- El programa se rotula con el nombre del negocio, **Punto y Fama · Botillería y market**, y
  el ejecutable es `PuntoYFamaCaja.exe`. El nombre de la carpeta de datos (`TiendaPOS`) no
  cambia con ellos: ahí está la base de datos de la tienda.

Añadido tras la reunión del 2026-09-13:

- El multipuesto se resuelve con **un proceso servidor dueño del archivo**, no con la base en una
  carpeta compartida de red (D-015).
- Criterios de rendimiento **medidos**, con catálogo sintético de 20.000 productos (D-022).
- **Movimientos de inventario**: que el stock no cambie sin dejar rastro (D-018). Sigue en pie tras la
  retirada de D-016 y D-017: no es un atributo del producto y no depende de ninguno de los dos.
  **Decidido, pero sin construir**: es la fase 9, pendiente. Hoy el stock baja con cada venta y se
  corrige a mano sin historial de por qué cambió. No prometérselo al cliente como hecho.
- Importación y exportación **solo CSV**, con la biblioteca estándar (D-019).

### 3.3 Supuestos (a validar, no confirmados por nadie)

- Moneda: peso chileno (CLP), sin decimales.
- El precio mostrado ya incluye IVA.
- Catálogo de cientos de productos, no de decenas de miles.
- El cliente dispone de una pistola lectora USB estándar (HID).
- El PC de la tienda usa Windows 10 u 11.

**Interpretaciones nuestras de lo que dijo el cliente.** Esto es lo más fácil de ascender de
categoría por accidente, así que va aparte y explícito:

- Que **"dos PC" significa dos cajas vendiendo a la vez**. El cliente dijo que debía funcionar en
  dos computadores; "caja más oficina" también encaja con esa frase y sale mucho más barato. Se
  está construyendo para lo primero. Pregunta G11.
- Que el **descuento de stock al vender** lo pidió él. En la conversación apareció como propuesta
  de Santiago. Ya está implementado desde la fase 1 (`services/venta.py`, D-009), así que basta
  con confirmárselo.
- Que **cada caja se cuenta por separado**. Lo da a entender ("de la caja dos"), pero no lo dijo;
  cada PC tiene su cajón. El arqueo se construye por caja (D-036).
- Que el **monto sugerido de apertura** le sirve. Dijo que *podría* dejar un monto fijo si el
  sistema se lo indica: es una disposición suya, no un requisito, y por eso el monto se teclea
  igual cada mañana.
- Que de LocalShop le gustó **lo completo que se ve**, y no la nube ni la boleta electrónica.
  Preguntas G15 a G17. Si fuera lo segundo, es otro proyecto.

**Retirado el 2026-09-13:** "un solo local y una sola caja". El cliente lo desmintió.

**Retirado el 2026-09-14:** la **familia** y el **precio de compra** del producto. *(La
familia volvió el 2026-12-12 como "categoría", pedida por el cliente: fase 32, D-044. El precio de
compra sigue retirado.)* El 2026-09-13 el
cliente contó que su sistema anterior guardaba cantidad, precio de compra, precio de venta y
familia, y de ahí salieron D-016 y D-017. El 2026-09-14 comunicó que esos dos atributos no le
interesan. Ambas decisiones quedan **retiradas**, y con ellas las preguntas G6 y G7 y **todo informe
de margen o ganancia**, que sin el costo no se puede calcular. Del producto se guardan cantidad y
precio de venta, que es lo que ya había.

*Cuidado con esta retirada:* es una interpretación que viaja en la misma dirección que las demás,
pero hacia abajo. Lo que llegó fue "esos atributos no interesan"; lo que no sabemos es si eso salió
del cliente pensándolo o de una respuesta rápida. Si algún día pregunta cuánto gana, el costo hace
falta y el catálogo ya estará cargado sin él. Ver el riesgo anotado en D-017.

### 3.4 Pendiente de confirmar

Todo lo recogido en `docs/PREGUNTAS-CLIENTE.md`, que sigue sin responder de los bloques A a F, más
el bloque G añadido tras la reunión. Ese documento se lleva a la reunión.

## 4. Reglas de trabajo

1. **No inventar requisitos.** Si algo no está en 3.1 o 3.2, es supuesto o recomendación, y
   se marca como tal. Una recomendación no se convierte en requisito sin aprobación explícita.
2. **Decisiones importantes las aprueba Santiago**: arquitectura, base de datos, tecnología
   principal, infraestructura, seguridad, autenticación, modelo de datos, APIs, hardware,
   integraciones, cambios grandes de UX, costes, escalabilidad y deuda técnica significativa.
   Para ellas se usa el formato `HUMAN DECISION REQUIRED` con opciones, pros, contras,
   riesgos, recomendación e impacto.
3. **Autonomía** en lo local, mecánico, reversible y de bajo riesgo que sea coherente con el
   diseño ya aprobado.
4. **Una funcionalidad no está terminada porque funcione en el caso normal.** Hay que cubrir
   el error, el vacío y el caso límite.
5. **No modificar en silencio decisiones de la planificación.** Si cambia algo de `docs/PLAN.md`
   o de `docs/DECISIONES.md`, se dice.
6. Idioma: español, en código y en documentación. Se admiten términos técnicos en inglés
   cuando son el estándar.

## 5. Arquitectura

Aplicación de escritorio, sin internet. **Hoy monopuesto; la fase 13 la convierte en dos cajas
sobre la red local, con un proceso servidor dueño de la base de datos** (D-015). La regla de capas
de abajo es justamente lo que hace viable ese cambio.

- **Python 3.11+**
- **PySide6 (Qt 6)** para la interfaz. Se eligió sobre PyQt6 porque su licencia LGPL permite
  vender el producto como software propietario.
- **SQLite** con el módulo `sqlite3` de la biblioteca estándar, en modo WAL y con
  `foreign_keys=ON`. Sin ORM: para este tamaño, SQL explícito tras una capa de repositorios
  da más control, menos dependencias y un ejecutable más limpio.
- **pytest** para pruebas.
- **PyInstaller** para generar `TiendaPOS.exe`.

### Capas

Las dependencias van en una sola dirección: `ui → services → repositories → db`.

```
main.py                   punto de entrada del ejecutable (y de --verificar, --demo, --reiniciar-admin)
src/tienda_pos/
  app.py                  arranque: registro, errores, respaldo, base, sesión, ventana
  __main__.py             permite `python -m tienda_pos`
  config.py               rutas de datos, constantes
  db/                     conexión, esquema, migraciones, datos demo, respaldos
  domain/                 modelos y errores del negocio
  repositories/           acceso a datos, un módulo por entidad
  services/               lógica de negocio (NO importa Qt)
  ui/                     todo lo que sabe de Qt
    estilos.py            paletas, radios, sombras y la hoja de estilos entera
    barra_lateral.py      la navegación
    usuarios_view.py      usuarios por empleado y el PIN generado (D-032)
    proveedores_view.py   proveedores: ficha de contacto y productos de cada uno (D-046)
    informe_reposicion.py el PDF de lo que hay que reponer (D-044 a D-046)
    cierre_view.py        cierre diario por caja (D-035)
    efectivo_view.py      arqueo: abrir la caja, retiros y pagos, cerrar contando (D-036)
    iconos.py             los iconos, dibujados con QPainter
    movimiento.py         duraciones, curvas y animaciones compartidas
  utils/                  dinero, códigos de barras, lector, sonido, registro
tools/                    construir, icono, capturas, acceso directo
tests/                    1012 pruebas
```

**Regla dura: `services/` y `domain/` no importan nada de Qt.** Así la lógica de negocio se
prueba sin abrir una ventana, y una futura interfaz distinta (web, móvil) reutilizaría el núcleo.

### Dónde viven los datos

`%LOCALAPPDATA%\TiendaPOS\` contiene la base de datos, los respaldos y los logs.
Nunca dentro de `Archivos de Programa`: Windows bloquea la escritura ahí.

## 6. Convenciones de código

- Nombres de módulos, funciones y variables **en español**, en `snake_case`.
- Clases en `PascalCase`.
- Type hints en toda función pública.
- Docstrings breves en las funciones de servicio, explicando el *porqué* cuando no sea obvio.
- `dataclasses` para los modelos de dominio.
- **El dinero se representa siempre con enteros de CLP.** Nunca `float`: acumula errores y
  produce totales como 999,99999. Ver `utils/money.py`.
- **Las líneas de venta guardan copia del precio y del nombre** del producto en el momento de
  la venta. Cambiar un precio mañana no debe reescribir el historial de ayer.
- SQL en mayúsculas para las palabras reservadas, con parámetros `?`. Nunca concatenar valores
  dentro de una consulta.
- Toda operación que modifique varias tablas va dentro de una transacción.

## 7. Comandos

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt   # requirements.txt son solo las de ejecución

python main.py                        # ejecutar
python main.py --verificar            # arrancar sin interfaz y comprobar que todo va bien
python main.py --demo                 # con el catálogo y los usuarios de ejemplo, en una base vacía
python main.py --reiniciar-admin      # recuperar un administrador; solo en el PC de la base
pytest                                # pruebas (1012, cuatro minutos)
pytest --cov=tienda_pos               # con cobertura

python tools/construir.py             # empaquetar PuntoYFamaCaja.exe
python tools/crear_acceso_directo.py  # acceso directo en el escritorio
python tools/capturas.py              # regenerar docs/img/*.png
python tools/icono.py                 # regenerar el icono
```

## 8. Documentos vivos

| Archivo | Contenido |
|---|---|
| `docs/PLAN.md` | Fases, tareas, criterios de aceptación. Se actualiza al avanzar. |
| `docs/DESPLIEGUE-TIENDA.md` | **Cómo está instalado el sistema en la tienda y cómo se mantiene.** |
| `docs/RESCATE-DATOS.md` | Cómo recuperar el catálogo del sistema anterior del cliente. |
| `docs/PREGUNTAS-CLIENTE.md` | Preguntas de negocio para la reunión con el cliente. |
| `docs/DECISIONES.md` | Decisiones técnicas importantes con su justificación. |
| `docs/DESIGN.md` | Sistema visual: colores, tipografía, espaciado, radios y componentes. |
| `docs/GUION-DEMO.md` | Guion paso a paso de la demostración. |
| `docs/MANUAL-USUARIO.md` | Manual para quien opera la caja. |
| `docs/TECNICA.md` | Documentación técnica e instrucciones de compilación. |
