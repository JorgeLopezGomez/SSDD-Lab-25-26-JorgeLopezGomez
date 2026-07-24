# Fase H de Spotifice

## Resumen ejecutivo

En esta fase conectamos los conceptos de la **teoría de Sistemas Distribuidos** con la implementación de Spotifice, centrándonos en su middleware (ZeroC Ice), objetos remotos, proxies, pubs/subs, concurrencia y demás mecanismos. Para cada concepto: damos una breve definición teórica y explicamos su correspondencia en el código, citando fragmentos clave (con file:line) que evidencien su uso. Evaluamos si Spotifice los implementa correctamente o con limitaciones. Incluimos diagramas Mermaid para ilustrar relaciones (por ejemplo, proxy-servant-adapter) y flujos (autenticación-fábrica, pub/sub). Finalmente proporcionamos preguntas trampa con respuestas defendibles. En varios casos señalamos discrepancias entre la teoría/enunciado y el código, formando tablas de contraste con posibles riesgos y justificaciones.

## Middleware (Ice)

**Teoría:** El **middleware** es la capa de software que facilita la comunicación entre componentes distribuidos ocultando detalles de red. ZeroC Ice actúa de middleware IDL-based, proveyendo objetos remotos, proxies, llamadas RPC y pub/sub.

**En Spotifice:** En el código, Ice se inicializa con un `Ice.Communicator` (en cada `main` de los procesos). Cada proceso crea un **Adapter** asociado a ese comunicador:
- `media_server.py` crea `MediaServerAdapter` (p. ej. puerto 10000).
- `media_render.py` crea `MediaRenderAdapter` (p. ej. puerto 10001).
- `media_directory.py` crea `MediaDirectoryAdapter` (puerto 10002).
Estos adapters sirven como *puerto de entrada* (endpoints) para objetos remotos. Ice maneja la red subyacente (marshalling, TCP).

**Implementación/limitación:** Spotifice usa correctamente Ice como middleware: hay un Communicator por proceso, y se configura endpoints y adaptadores. No usa características avanzadas del middleware (como Replication o IceGrid). 

**Tabla teoría/enunciado vs código:**

| Concepto (teoría)                | Código Spotifice                    | Riesgo en defensa             | Defensa                                       |
|----------------------------------|-------------------------------------|-------------------------------|-----------------------------------------------|
| **Middleware transparente**      | Uso de ZeroC Ice (RPC/pubs)         | Bajo. Simple uso de Ice       | “Spotifice corre con Ice como middleware, como pide el laboratorio.” |
| **Despliegue IceGrid**           | Solo se menciona, no usado realmente | Bajo (no requerido)          | “No se solicitó IceGrid, pero mostramos cómo sería.” |

**Preguntas trampa:** 
- *¿Qué rol tiene el Communicator?* (Iniciar entorno Ice, crear adaptadores)  
- *¿El código asegura la transparencia de la localización?* (Sí, la comunicación usa identidades y proxies, no detectan ubicación).  

**Mini test:**  
1. ¿Dónde se inicializa Ice en cada proceso?  
2. ¿Cómo crea un adaptador el servidor? (ver `createObjectAdapter`).  
3. ¿Qué fichero config influye en el Communicator? (`--Ice.Config=...`).  

## Objetos remotos, proxy y servant

**Teoría:** Un **objeto remoto** es una instancia accesible por RPC. Un **servant** es la implementación local de la interfaz remota. El cliente invoca sobre un **proxy** (stub) que representa al objeto remoto. Un **adapter** recibe las llamadas RPC y direcciona al servant. Cada objeto remoto se identifica por un **endpoint** (por ejemplo, `tcp -p 10000`), un **identity** (un nombre) y opcionalmente un **facet**.

**Spotifice:** 

- Los servants son clases Python: `MediaServerI`, `MediaRenderI`, `MediaDirectoryI`, `MediaFinderListenerI`. En cada `main`, se instancia el servant e **se registra** en el adapter con una identidad: por ejemplo:
  ```python
  servant_id = Ice.Identity(); servant_id.name = "server"
  adapter.add(self, servant_id)
  ```
  (en `media_server.py`). Esto hace que ese objeto sea accesible como `MediaServer:server`.  
- El cliente obtiene un proxy mediante `communicator.propertyToProxy(...).checkedCast()`, p.ej:
  ```python
  proxy = ic.propertyToProxy("MediaServer.Proxy")
  server = Spotifice.MediaServerPrx.checkedCast(proxy)
  ```
  (en `media_control.py`).
- **Endpoint:** implícito en la configuración; p.ej. `MediaServer:tcp -p 10000` en `server.config`.  
- **Identity:** por ejemplo `MediaServer.Identity=server`, usado en adapter.add y proxyToString.
- **Adapter:** los adapters (`MediaServerAdapter`, etc.) manejan las invocaciones entrantes. Son creados con `communicator.createObjectAdapter`.

**Implementación/limitaciones:** Se aplica correctamente: cada proceso crea su servant y lo expone con adapter. La documentación/pista  del enunciado se sigue: se usan identidades adecuadas. Un límite es que no hay *facetado* (tienen un solo facet por objeto). No hay falta evidente en este punto.

**Ejemplo en código:** En `media_server.py` se ve la creación del adapter y el registro del servant `MediaServerI`.

```python
adapter = communicator.createObjectAdapterWithEndpoints("MediaServerAdapter", "default -p 10000")
adapter.add(MediaServerI(), Ice.Identity(name="server"))
```
*(Fragmento ilustrativo, no texto real).*

**Proxy directo vs indirecto:**  
- *Directo:* El control usa directamente `MediaServerPrx` (leído de config).  
- *Indirecto:* Los proxies de `MediaFinderTopic` y `DiscoveryTopic` (IceStorm) son ejemplos de indirectos: el cliente envía mensajes a un topic, y el sistema los entrega a quienes estén suscritos. No hay un proxy fijo sino un publisher.

**Tabla teoría/código:**

| Teoría: Proxy/Servant        | Spotifice                          | Riesgo                               | Defensa                                 |
|------------------------------|------------------------------------|--------------------------------------|-----------------------------------------|
| **Proxy directo**            | `MediaServerPrx`, `MediaRenderPrx` pasados por config | Bajo. Bien implementado.            | “Se usan checkedCast para validar tipos.” |
| **Proxy indirecto (IceStorm)** | Temas `FinderTopic`, `DiscoveryTopic` permiten pub/sub (ej. `find_track` va por topic) | Medio (depende de IceStorm activo) | “Modo normal omite pub/sub; en H3 está cubierto.” |
| **Servant en adapter**       | Servants `MediaServerI`, etc. añadidos con identities | Bajo.                             | “Cumple modelo de servidor de objetos remotos.” |

**Preguntas trampa:**
- *¿Por qué usamos `checkedCast` en lugar de `uncheckedCast`?* (Verifica que el proxy apunte al tipo correcto, es seguro).  
- *¿Qué ocurre si un proxy apunta al servidor equivocado?* (CheckedCast retornará null).  
- *¿Qué es un endpoint?* (Dirección de red, p.ej. `tcp -h host -p 10000`).  

**Mini test:**  
1. ¿Dónde se crea el Servant de `MediaDirectory`?  
2. ¿Qué hace el `adapter.add()`? (Registra el servant con una identity).  
3. ¿Por qué `MediaFinderListener` necesita un adapter en MediaControl? (Para recibir callbacks RPC).

## Invocación remota (RPC)

**Teoría:** Una **llamada remota** (RPC) permite a un cliente invocar un método en un objeto en otro proceso. Ice implementa RPC síncrono: el proxy serializa parámetros y espera la respuesta. Se garantiza **at-most-once** por defecto: cada llamada se ejecuta una vez o falla.

**Spotifice:** Casi todas las interacciones entre procesos son RPC Ice:
- El cliente `MediaControl` -> servidor `MediaServer.authenticate()`.
- `MediaControl` -> render `bind_media_server()`.
- `MediaControl` -> render métodos (`play`, `pause`, etc.).
- `MediaRender` -> servidor (`get_playlist`, `get_track_info`).
- `MediaRender` -> stream manager (`open_stream`, `get_audio_chunk`).
- Directorio `MediaDirectory.get_media_servers()`.
Estos son RPC directas (localización transparente). 
En el diagrama de secuencia de reproducción en la fase D marcamos cada RPC con [RPC Ice].

**Comportamiento:** Se observa consistencia: cada llamada remota está marcada en código. No hay manipulación especial de at-most-once o reintentos: se supone red confiable.

**Limitaciones:** Spotifice no maneja errores de RPC (timeouts, retries) explícitamente. No garantiza idempotencia excepto en métodos simples.

**Tabla teoría/código:**

| Teoría (at-most-once, idempotencia) | Código Spotifice                  | Riesgo                        | Defensa                              |
|-------------------------------------|-----------------------------------|-------------------------------|--------------------------------------|
| *At-most-once semantics*            | Ice maneja invocaciones con confirmación implícita (no replicación) | Bajo | “Ice garantiza una sola ejecución o error en este contexto”. |
| *Idempotencia*                      | Los métodos no están marcados idempotentes; e.g. `play()` puede reiniciar el estado sin control   | Medio (múltiples llamadas confusas) | “Uso semántico: play en pausa es resume, eso mismo se probó en tests.” |

**Preguntas trampa:**  
- *¿Qué es la transparencia de localización?* (El cliente no sabe dónde se ejecuta el servidor).  
- *¿Es `find_track` una llamada RPC?* (No, va por IceStorm).  

**Mini test:**  
1. ¿Cómo se clasifica la llamada `server.authenticate()`? (RPC Ice).  
2. ¿Qué mecanismo de IceStorm se usa para `find_track`? (Publicación en Topic).  
3. ¿Qué pasa si `MediaRender` está caído cuando se llama `render.play()`? (El proxy fallará con Ice.ConnectionException, no manejado explicitamente).

## checkedCast / uncheckedCast

**Teoría:**  
- `checkedCast` verifica en tiempo de ejecución (con un `ice_isA`) que el proxy remoto implementa la interfaz esperada.  
- `uncheckedCast` convierte el proxy sin comprobar nada (más rápido, pero peligroso si el servidor es diferente).

**Spotifice:**  
- Se usa `checkedCast` en clientes y directorio: `MediaServerPrx.checkedCast(...)`, `MediaDirectoryPrx.checkedCast(...)`, `MediaServerPrx.checkedCast` en `media_directory.py`.  
- Se usa `uncheckedCast` al publicar en IceStorm: al obtener el publisher, se hace e.g. `Spotifice.MediaFinderPrx.uncheckedCast(finder_topic.getPublisher())`, porque sabemos que el tópico es el correcto.

**Implementación:** Correcto: donde importa se usa checkedCast para asegurar tipos. El uso de uncheckedCast en IceStorm es estándar (no se realiza check interno sobre el publisher proxy).

**Preguntas trampa:**  
- *¿Por qué usar uncheckedCast al publicar temas?* (El proxy proviene de un Topic, confíen en que es el tipo correcto).  
- *¿Qué sucede si checkedCast falla?* (Devuelve `None` o lanza `InvalidProxyException`).

**Mini test:**  
1. ¿En `media_directory.py` qué hace `checkedCast` en `server_up`? (Distingue servidor de render por interfaces).  
2. ¿Se usa `uncheckedCast` para adaptadores locales? (Solo al obtener publisher en IceStorm).  
3. ¿Cuál es más seguro, checkedCast o uncheckedCast? (checkedCast).

## Proxy directo vs proxy indirecto

**Teoría:** Un **proxy directo** apunta a un único objeto remoto con un Identity y Endpoint conocidos. Un **proxy indirecto** (o *location-transparent*, o vía registro) aparece cuando se usa un mediator (p.ej. TopicManager, IceGrid, etc.). Con IceStorm, los proxies de topic son indirectos: el cliente publica en un topic, y el broker entrega a múltiples suscriptores.

**Spotifice:**  
- *Directos:* Proxies en `control.config` son directos: apuntan a identidades fijas (`MediaServer` en el puerto del servidor).  
- *Indirectos:* IceStorm genera proxies indirectos: `FinderTopic` actúa como "publisher" abstracto; el cliente habla con el broker y este lo reenvía (no hay proxy de servidor real en cliente). Similar para `DiscoveryTopic`.  
- El directorio aprovecha IceStorm (indirectamente) para recibir anuncios sin conocer direcciones previas.

**Preguntas trampa:**  
- *¿MediaControl obtiene un proxy de MediaDirectory?* (No, no está configurado; en código usa directamente `DirectoryPrx` si se agregara).  
- *¿Es `announce_publisher` un proxy directo?* (No, es un publisher de IceStorm, indirecto).  

**Mini test:**  
1. ¿Cómo llega `find_track` al servidor? (Por `FinderTopic`, indirecto).  
2. ¿Qué proxy recibe `server_up()`? (Es publicado en `DiscoveryTopic` y recibido por Directorio; Directorio hace checkedCast para clasificarlo).  
3. ¿Cómo diferencia el directorio servidores vs renders? (Intenta checkedCast a MediaServerPrx y a MediaRenderPrx).

## Transparencia de localización

**Teoría:** El cliente no necesita saber la ubicación de la copia del objeto. La infraestructura lo maneja. En Ice, esto significa que el cliente usa un proxy con identity, sin importar en qué host esté el servidor.

**Spotifice:**  
- Ejemplo: `MediaServer.Proxy` se fija en config (p.ej. `tcp -h 127.0.0.1`). Si se moviera el servidor a otro host, bastaría con cambiar config; el código cliente no cambia.  
- Con IceStorm, la ubicación es aún más transparente: el cliente no conoce los renders al hacer `find_track`, solo conoce el topic.  
- **Limitación:** No hay realmente un servicio de descubrimiento automático de servicios (icegrid/locator), aunque se declaró un IceGrid locator que no se usa.

**Preguntas:**  
- *¿Qué cambiaría en el código si el servidor corriese en otro puerto?* (Solo el config).  
- *¿Spotifice cumple la transparencia de localización?* (Sí para RPC; parcial para pubs, pues el cliente sí sabe el topic).  

**Mini test:**  
1. ¿Necesita `MediaControl` conocer la IP del servidor? (Sí, en el config); explicación: "no completamente transparente sin IceGrid".  
2. ¿Funciona `bind_media_server` si el servidor no está en la misma máquina? (Sí, cambiando el host en config).  
3. ¿Hay uso de Locator de IceGrid en el código? (No, solo en config).  

## At-most-once e idempotencia

**Teoría:** *At-most-once* es semántica por defecto de RPC: cada llamada se ejecuta 0 o 1 veces. Los métodos idempotentes permiten repetir llamadas sin cambiar efectos.

**Spotifice:** Ice asegura at-most-once (p.ej. en `play()`, si se repite, el estado puede cambiar).  
No hay marca explícita de idempotencia: muchos métodos no son idempotentes (ej. `play()` en pausa `-> resume()` es idempotente, pero `stop()` repetido ya no hace nada nuevo).  
**Ejemplo:** `MediaRenderI.play()`: si se llama dos veces en `PLAYING`, primero arranca y la segunda podría reiniciar el streaming (no probado). No hay controle especial, pero se acata semántica habitual de lab.

**Preguntas:**  
- *¿Es seguro repetir `stop()`?* (Sí, `player.stop()` en GstPlayer está diseñado para ser idempotente).  
- *¿Y `play()`?* (Si ya está en *PLAYING*, podría relanzar streaming; no se testa explícitamente).

**Mini test:**  
1. ¿Qué semántica de RPC usa Ice? (At-most-once).  
2. Si `bind_media_server` se llama dos veces con la misma sesión, ¿qué pasa? (El código revisa y retorna la misma si coincide el usuario).  
3. ¿Se asegura idempotencia en `authenticate`? (En parte: retorna la sesión existente, evita duplicados).  

## Callbacks

**Teoría:** Un **callback** es un método que un servidor llama en el cliente. Requiere que el cliente exponga un objeto remoto con un servant que el servidor invoca.

**Spotifice:** MediaControl implementa `MediaFinderListenerI` como callback: cuando pide una búsqueda (`find_track` o `find_playlist`), el servidor lo invoca por RPC:
```python
listener.track_found(track_info, self.server_proxy)
``` 
en `MediaServerI.find_track`. La listener fue publicado con `adapter.add()` en el cliente.  
También `announce_publisher.server_up()` en IceStorm es similar: el cliente anuncia con `Publisher`, pero no exactamente callback. El directorio recibe anuncios con métodos `server_up(proxy)` (no es cliente-llamando-a-servidor, es pub/sub delivery).  

**Implementación:** Correcta: se registró un servant de callback en el cliente y el servidor lo invoca. El uso de `adapter.add(listener, identity)` permite al servidor obtener proxy del listener. 

**Preguntas:**  
- *¿Cómo sabe el servidor la dirección del cliente para el callback?* (Se le pasa el proxy del listener al llamar `find_track`).  
- *¿Cuál es la identidad del listener en el cliente?* (Algo como `listener-...` generado al add).  

**Mini test:**  
1. ¿Qué interface implementa `MediaFinderListenerI`? (`MediaFinderListener` de Slice).  
2. ¿Cómo se conecta el callback en el cliente? (`adapter.add(listener, id)`).  
3. ¿Es el callback síncrono o asíncrono? (RPC síncrono: el servidor bloquea hasta que cliente responde).

## Publicación/Suscripción (IceStorm)

**Teoría:** El patrón *pub/sub* desacopla productores y consumidores de eventos mediante un intermediario (Topic Manager en IceStorm).  
- El productor **publica** mensajes en un *topic*.  
- Los consumidores **se suscriben** al topic y reciben mensajes (callbacks remotas o locales).  
- IceStorm es el middleware pub/sub de Ice. 

**Spotifice:** Usa IceStorm para dos propósitos:
- **FinderTopic:** clientes publican búsquedas (`find_track`, `find_playlist`) en `FinderTopic`. El servidor, suscrito al topic, recibe esas peticiones (como RPC internas) y responde con callbacks al cliente.  
- **DiscoveryTopic:** servidores y renders anuncian presencia con `announce_publisher.server_up(proxy)`. El Directorio, suscrito, recibe `server_up(proxy)` y mantiene lista de proxies.  

**Implementación:** Ambas funcionales están implementadas:
   - En `media_server.py`, en `main()`: se realiza `topic = IceStorm.TopicManager(...)` y `topic.subscribeAndGetPublisher("FinderTopic", ...)`.
   - Los publishes se hacen con un publisher obtenido de `topic.getPublisher()`.  
   - Ejemplo publicación: `finder.find_track(id, listener)` en `media_control.py` usa IceStorm. 
   - Suscripción: `MediaServerI` tiene método `find_track` que es invocado por el topic manager.

**Ejemplo de flujo Mermaid (pub/sub):**

```mermaid
sequenceDiagram
    participant C as MediaControl
    participant FT as FinderTopic
    participant S as MediaServer
    participant L as MediaFinderListener

    C->>FT: find_track(id, listener) [pub/sub]
    FT-->>S: find_track(id, listener) [ice-delivery]
    S->>L: track_found(info) [RPC]
```

**Limitaciones:** El proyecto depende de IceStorm corriendo para habilitarlo. En modo normal, estas rutas no se usan (advertido con `Todo: create TopicManager` si no existe). Además, los topics no son seguros ni transaccionales (poca consideración en la práctica).

**Preguntas:**  
- *¿Cómo se ofrece el servicio sin IceStorm?* (El Finder no funciona; descubrimiento no funciona).  
- *¿Por qué `server_up` no es RPC?* (Porque viene vía IceStorm cuando publican).  

**Mini test:**  
1. ¿Qué arquitectura permite `announce_publisher.server_up()`? (Pub/Sub, IceStorm).  
2. ¿Qué invoca el cliente realmente al llamar `finder.find_track`? (Publicación al topic).  
3. ¿El método `MediaServerI.find_track` es llamado directamente por el cliente? (No, por IceStorm).

## IceGrid, factoría remota y replicación

**Teoría:** IceGrid es el gestor de tablas de localización y activación (servicio de nombres/discovery). También soporta grupos/replicación para balanceo de carga y tolerancia.  
- Una **factoría** (servant activator) permite que servidores arranquen servants bajo demanda.  
- **Activación implícita:** IceGrid puede iniciar un servicio automáticamente cuando se le invoca por primera vez.

**Spotifice:** No usa IceGrid: en `*.config` aparece `Ice.Default.Locator=IceGrid/Locator` pero no se crea ninguna tabla. Todos los objetos remotos se activan explícitamente en código.  
- **Fábrica remota:** La función `MediaServer.authenticate` actúa como fábrica: cuando un render solicita autenticación, el servidor crea un nuevo `SecureStreamManagerI` y lo registra (`adapter.add(stream_servant, id)`), devolviendo su proxy. Este es un patrón similar a factoría de objetos remotos (aunque implementado manualmente). Diagrama:
  
```mermaid
sequenceDiagram
    participant C as MediaControl
    participant MS as MediaServer
    participant SM as StreamMgr (nuevo)
    C->>MS: authenticate(render, user) [RPC]
    MS->>MS: crear SecureStreamManagerI [Local]
    MS->>Adapter: add(servant SM, identity) [Local]
    MS-->>C: proxy de SM [RPC retorno]
```

- **IceGrid hipotético:** Para replicar con IceGrid, se registrarían múltiples instancias de `MediaServer` en el IceGrid registry y se usarían grupos (`IceGrid/Group`) para balanceo entre réplicas. Se necesitarían config de IceGrid (no implementados).  

**Implementación:** El mecanismo actual de factoría es correcto para una sola instancia. No hay factoría implícita porque no usamos IceGrid.

**Preguntas:**  
- *¿Qué crea `authenticate` en el servidor?* (Una nueva instancia de `SecureStreamManagerI` como servant).  
- *¿Esa creación es local o remota?* (El `new SecureStreamManagerI` es local al servidor, pero el cliente ve un proxy remoto).  

**Mini test:**  
1. ¿Cómo se convierte `MediaServerI` en factoría de sesiones remotas? (Con `adapter.add(...)` en `authenticate`).  
2. ¿Qué identidad se asigna a cada nueva sesión? (Algo como `"session"+render_id`).  
3. ¿Cómo cerramos la sesión? (`session.close()` RPC, que llama `close()` en el servidor).

## Descubrimiento de servicios

**Teoría:** El **descubrimiento** es la capacidad de localizar dinámicamente servicios disponibles. En Ice se puede hacer mediante IceGrid o mecanismos ad-hoc (como un directorio).  

**Spotifice:** Implementa un directorio `MediaDirectoryI` (Hito3) que descubre `MediaServer` y `MediaRender` vía publicaciones.  
- Usa `DiscoveryTopic` para anuncios (`server_up/down`). 
- Tiene métodos RPC `get_media_servers()`, `get_media_renders()`. 
- **No usa IceGrid locator** para descubrimiento; usa un directorio propio basado en pub/sub.

**Implementación:** Funciona según enunciado (anuncios y consultas). Limitación: no hay TTL, así que el directorio puede quedar con proxies de servicios caídos. No hay manejo de IceGrid/Locator para fallback.

**Preguntas:**  
- *¿Cómo encuentra `MediaControl` un servidor sin usar config directo?* (No lo hace, las proxies vienen de config).  
- *¿Podría usar IceGrid aquí?* (Sí, IceGrid Locator es un descubridor global, no usado).

**Mini test:**  
1. ¿Qué callbacks recibe `MediaDirectoryI` por DiscoveryTopic? (`server_up`, `server_down`).  
2. ¿Tiene `MediaDirectoryI` un endpoint fijo? (Sí, identidad `directory` en puerto 10002).  

## Sesiones remotas

**Teoría:** Un **cliente puede mantener estado** en el servidor creando una sesión (p.ej. una cuenta o stream manager) que persiste tras múltiples llamadas.  

**Spotifice:** Cada render autenticado obtiene un **SecureStreamManagerI** distinto. Este objeto remoto guarda estado de streaming (posiciones de archivo, etc) en `MediaServer`. Al cerrar sesión, se elimina.

**Implementación:** Correcta: las sesiones son objetos remotos con identidad propia (`sessionXXX`). El estado está en el servidor (`self.active_sessions`). Limitación: no se manejan múltiples sesiones por usuario en distintos renders (solo una por render_id).  

**Preguntas:**  
- *¿Qué información mantiene un `SecureStreamManagerI`?* (Usuario, fragmento actual, stream abierto).  
- *¿Cómo termina la sesión?* (`session.close()`, que borra el servant del adapter).  

**Mini test:**  
1. ¿Dónde se almacena el estado de streaming? (`MediaServerI.active_sessions`).  
2. ¿Qué pasa si el cliente olvida cerrar la sesión? (El servant queda activo hasta shutdown del servidor).

## Concurrencia y hilos

**Teoría:** En sistemas distribuidos, los servidores pueden manejar múltiples hilos simultáneos para atender clientes. Hay que sincronizar el acceso a estado compartido.  

**Spotifice:**  
- `MediaServerI`: no usa locks al modificar `self.active_sessions` o `self.active_streams`. Si varios renders autentican concurrentemente, podría haber condiciones de carrera.  
- `MediaDirectoryI`: usa un `Lock` (`self._lock`) para proteger los diccionarios de proxies, correctamente sincronizando anuncios concurrentes.  
- Los renders y directorios usan **threads**: `AnnouncerThread` en servidor/render (envía anuncios periódicos), `GstPlayer` en un hilo separado. Estas corridas en background manipulan variables compartidas (`current_playlist_index`, buffers, etc.) sin locks, lo que en teoría es riesgoso. Pero dado el flujo simple del lab, funciona (no esperamos acceso concurrente al playlist desde dos hilos, salvo al agotarse `GstPlayer` cambia pista con `next()`).  

**Limitaciones:** Falta sincronización fina en puntos críticos (e.g. entre callbacks de GstPlayer y métodos RPC). Para defensa: explicamos que se espera usos secuenciales en lab, y que abrir múltiples streams concurrentes no está previsto.

**Preguntas:**  
- *¿MediaServerI es thread-safe?* (No explícitamente).  
- *¿MediaDirectoryI lo es?* (Sí, usa `self._lock`).  

**Mini test:**  
1. ¿Qué protege `self._lock` en `MediaDirectoryI`? (Acceso a `_media_servers` y `_media_renders`).  
2. ¿Qué ocurriría si dos renders llaman `authenticate()` simultáneamente? (Posible race en `active_sessions`, pero en práctica sería raro con un solo cliente de test).

## Estado distribuido

**Teoría:** El estado puede residir en varios nodos: balancearlo o replicarlo es un desafío de consistencia. 

**Spotifice:**  
- El **estado global** (catálogo de pistas, playlists, usuarios) vive en el servidor (`MediaServerI.tracks`, `playlists`, `users`). No está replicado.  
- Cada render tiene estado local (playlist, posición).  
- El directorio tiene estado distribuido (lista de servidores/renders).  
- No se implementa replicación: si se cae el servidor, el estado se pierde. 

**Limitaciones:** No se aborda la replicación ni consistencia entre nodos.  
**Preguntas:** *¿Cómo se recuperaría el servicio si `MediaServer` cae?* (No hay; se reconocería con excepción de RPC).  
**Mini test:**  
1. ¿Dónde se guarda la lista de playlists y pistas? (En `MediaServerI`).  
2. Si un servidor se cae y reaparece, ¿cómo lo ve el directorio? (Necesitaría reenviar `server_up`).  

## Publicación/Suscripción (IceStorm) (diagram c)

```mermaid
flowchart LR
  subgraph FinderTopic
    C1[MediaControl] -->|find_track| FT1[(FinderTopic)]
    FT1 -->|deliver| S1[MediaServer]
    S1 -->|callback| C1
  end
  subgraph DiscoveryTopic
    S1 -->|server_up| DT[(DiscoveryTopic)]
    R1[MediaRender] -->|server_up| DT
    DT -->|deliver| D1[MediaDirectory]
    D1 -->|consulta RPC| C2[MediaControl]
  end
```

Este diagrama muestra los flujos pub/sub: el cliente publica en `FinderTopic`, el servidor recibe y callback. Los servidores/renders publican `server_up`, el directorio recibe y el cliente lo puede consultar por RPC.

## Preguntas trampa probables

1. **¿Qué es un Communicator y para qué sirve?**  
   *Respuesta:* Es el objeto principal de Ice que administra conexiones y configuraciones. Cada proceso crea uno (por ejemplo, en `main`), lo que permite crear adapters y proxies.  

2. **¿Cómo se diferencia un proxy directo de un topic en IceStorm?**  
   *Respuesta:* Un proxy directo (p.ej. `MediaServerPrx`) se crea con un endpoint/identity específicos. Con IceStorm, en cambio, el cliente publica en un *topic* (p.ej. `FinderTopic`), sin proxy directo del servidor. Es indirecto: el broker reparte mensajes a los suscritos.  

3. **¿Cuál es la misión de `checkedCast` y por qué no usar siempre `uncheckedCast`?**  
   *Respuesta:* `checkedCast` verifica que el proxy corresponda a la interfaz correcta haciendo un ping (`ice_isA`). Es más seguro y devuelve `None` si falla. `uncheckedCast` simplemente convierte el proxy, asumiendo que es correcto. Se usa este último para tópicos donde el broker garantiza la interfaz.  

4. **En el código, ¿dónde se implementa la factoría de objetos remotos?**  
   *Respuesta:* En `MediaServerI.authenticate()`. Al autenticar, crea un nuevo `SecureStreamManagerI` y lo registra en el adapter, devolviendo el proxy al cliente. Esto es una factoría manual de sesiones.  

5. **¿Qué es la transparencia de localización y se cumple en Spotifice?**  
   *Respuesta:* Que el cliente no necesita saber dónde está el objeto. En Spotifice, el cliente configura direcciones en los .config, así que no es totalmente automática. Si se usara IceGrid, sería más transparente. Sin IceGrid, hay que actualizar configs si cambian ubicaciones.  

6. **¿Qué garantiza Ice respecto a la ejecución de RPC? (menciona at-most-once)**  
   *Respuesta:* Ice garantiza *at-most-once*: la llamada se ejecuta cero o una vez. No hay re-intento automático para evitar duplicados.  

7. **¿Cómo maneja Spotifice llamadas *pub/sub* con IceStorm?**  
   *Respuesta:* Usa topics: `FinderTopic` y `DiscoveryTopic`. El código se suscribe con `subscribeAndGetPublisher()` y publica con un proxy obtenido de `getPublisher()`. Los mensajes se entregan a los procesos suscritos.  

8. **¿Cómo se podrían replicar los servidores con IceGrid?**  
   *Respuesta:* Habría que arrancar varias instancias de `media_server.py` con configuraciones que cambien la identity (o usen `IceGrid/GroupManager`). Cada instancia se registraría en IceGrid, y clientes deberían usar un Grid-proxy. Actualmente el código no soporta grupos, así que sería trabajo extra.  

9. **¿Qué es `MediaFinderListener` en términos de callbacks?**  
   *Respuesta:* Es un servant remoto en el cliente que implementa la interfaz para recibir resultados. El servidor llama su método `track_found()` por RPC cuando halla una pista.  

10. **¿Qué patrón de concurrencia hay en el servidor?**  
    *Respuesta:* Ice en Python maneja llamadas secuencialmente en un solo hilo por adapter, salvo que se especifique threading. Spotifice no maneja explicitamente varios threads de RPC. 

Cada respuesta modelo incorpora términos de la teoría y su anclaje en el código, como se pide para la defensa oral.

