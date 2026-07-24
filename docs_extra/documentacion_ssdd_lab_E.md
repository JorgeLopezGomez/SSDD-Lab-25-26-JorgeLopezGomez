# Fase E de Spotifice

## Resumen ejecutivo

En esta fase se detallan **paso a paso** los flujos funcionales clave de Spotifice. Cada flujo (reproducción de pista, carga de playlist, controles (play/pause/etc), navegación (next/previous/repeat), autenticación, cierre de sesión, búsquedas con FinderTopic, descubrimiento con DiscoveryTopic, consulta de directorio y modos de arranque) se explica con profundidad. Para cada uno incluimos: descripción sencilla, pasos numerados, clasificación de llamadas (RPC Ice vs local vs pub/sub vs infra), proxies involucrados, cambios de estado, manejo de excepciones, evidencia de código (file:line), diagramas Mermaid, tabla contraste con el enunciado, posibles preguntas de defensa, respuestas modelo y un mini test. 

**Puntos clave:**  
- **Reproducción básica:** Tras `play()`, el audio se transmite **directamente** entre `MediaRender` y `SecureStreamManager`, sin pasar por `MediaControl`.  
- **Controles (play/pause/stop/etc):** Se implementan según Hito1 (p.ej. `play()` en pausa hace `resume()`; `stop()` solo para el player local) y respetan semánticas de pausa/reanudación.  
- **Autenticación:** El cliente invoca `MediaServer.authenticate()` [RPC], que crea un `SecureStreamManagerI` o reutiliza uno existente.  
- **Búsqueda (FinderTopic):** Se publica petición en IceStorm y la respuesta vuelve por **callback RPC** al cliente.  
- **Descubrimiento (DiscoveryTopic):** Tanto servidores como renders envían `server_up()/down()` por IceStorm; el directorio actualiza inventario en consecuencia.  
- **Modos de arranque:** En “normal” no se arranca IceStorm ni `media_directory.py`; en modo H3 completo se arrancan todos los procesos y topics adecuados.  
- **IceGrid:** No está desplegado. En defensa se admitirá como no especificado, pero se puede proponer que IceGrid facilitaría la activación remota y la escalabilidad. 

Cada flujo se representa también en un diagrama Mermaid que distingue llamadas RPC, locales y pub/sub.

## Reproducción básica de una pista

### Explicación sencilla

La reproducción de una pista implica a tres componentes: el cliente (**MediaControl**) inicia la reproducción, el servidor de medios (**MediaServer**) gestiona el archivo de audio, y el render (**MediaRender**) consume el audio y lo envía a `GstPlayer`. En esencia: el cliente pide reproducir, el render pide los fragmentos de audio al `SecureStreamManager` del servidor y los toca localmente. El audio viaja directamente del servidor al render, sin pasar por el cliente.

### Pasos detallados

1. **Cliente ordena reproducir:** MediaControl invoca `render.play()` [**RPC Ice**] (`media_control.py:222-235`).  
2. **Render abre stream:** MediaRenderI.receive `play()`. Comprueba que `self.stream_manager` existe. Llama a `self.stream_manager.open_stream(track_id)` [**RPC Ice**] (`media_render.py:237-240`).  
3. **Servidor abre stream:** SecureStreamManagerI recibe `open_stream(track_id)` [**RPC Ice**], llama internamente a `MediaServerI.open_stream_secure(render_id, track_id)` [**Local**] y registra el objeto `StreamedFile`. Retorna proxy de sesión.  
4. **Render configura player:** El render llama `self.player.configure(get_chunk_hook, track_exhausted_hook)` [**Local**], proveyendo callbacks locales (`media_render.py:245-247`).  
5. **Comienza la reproducción:** El hilo de `GstPlayer` entra en activo y pide datos.  
6. **Render pide chunks:** Cada vez que `GstPlayer` necesita más audio (`on_need_data`), invoca el callback `get_chunk_hook(n)` [**Local callback**] (`gst_player.py:99-103`). Ese callback ejecuta `self.stream_manager.get_audio_chunk(n)` [**RPC Ice**] (`media_render.py:206-213`).  
7. **Servidor provee datos:** `SecureStreamManagerI.get_audio_chunk(n)` [**RPC Ice**] recibe la llamada, delega en `MediaServerI.get_audio_chunk_secure(render_id, n)` [**Local**] (`media_server.py:273-285`), que lee el siguiente fragmento del archivo (`StreamedFile.read()`) y lo devuelve hasta el tamaño solicitado (o EOF).  
8. **Render recibe el chunk:** El render recibe los bytes [**RPC retorno**], los pasa a `GstPlayer` [**Local**], que los inyecta en el pipeline para reproducir el audio.  
9. **Repetir hasta fin:** Se repiten los pasos 6–8 hasta que `GstPlayer` detecta fin de datos (`Cmd.EXHAUSTED`). Entonces se invoca `track_exhausted_hook()`: si hay playlist, `self.next(current)`.  

#### Diagrama de secuencia

```mermaid
sequenceDiagram
    participant C as MediaControl
    participant R as MediaRender
    participant SM as SecureStreamManager
    participant S as MediaServer
    participant GP as GstPlayer

    C->>R: play(track_id) [RPC Ice]
    R->>SM: open_stream(track_id) [RPC Ice]
    SM->>S: open_stream_secure(render_id, track_id) [Local]
    SM-->>R: proxy de sesión [RPC retorno]

    R->>GP: configure(get_chunk_hook, exhausted_hook) [Local]
    Note right of GP: Reproducción en hilo de GstPlayer

    loop mientras hay datos
        GP->>R: get_chunk_hook(n) [Local callback]
        R->>SM: get_audio_chunk(n) [RPC Ice]
        SM->>S: get_audio_chunk_secure(render_id, n) [Local]
        S-->>SM: bytes
        SM-->>R: bytes [RPC retorno]
        R-->>GP: bytes [Local callback retorno]
    end
```

#### Clasificación de llamadas

| Paso                                       | Tipo             | Proxy/Servant           | Estado modificado          |
|--------------------------------------------|------------------|-------------------------|----------------------------|
| `play(track_id)`                           | Remota (RPC Ice) | MediaRenderI            | Establece `current_track`; advierte `PLAYING` |
| `open_stream(track_id)`                    | Remota (RPC Ice) | SecureStreamManagerI    | Crea entrada en `active_streams` del servidor |
| `open_stream_secure(render_id, track_id)`  | Local (process)  | MediaServerI            | Abre archivo, crea `StreamedFile` en `active_streams` |
| `configure(get_chunk_hook, exhausted_hook)`| Local            | GstPlayer (hilo)        | Configura callbacks        |
| `get_chunk_hook(n)`                        | Local callback   | MediaRenderI            | -                          |
| `get_audio_chunk(n)`                       | Remota (RPC Ice) | SecureStreamManagerI    | Actualiza puntero de archivo |
| `get_audio_chunk_secure(render_id,n)`      | Local            | MediaServerI            | Lee bytes de archivo       |
| `bytes [retorno]`                          | Remota (RPC)     | --                      | -                          |
| `bytes → GstPlayer`                        | Local callback   | GstPlayer               | -                          |

#### Excepciones y manejo

- `render.play()`: Si no hay `stream_manager` (no autenticado), lanzaría `AttributeError` en el código actual. Asume flujo autenticado previo.  
- `open_stream`: Puede lanzar `Spotifice.AuthError` si el render no estaba autenticado (no se muestra explícito, pero el Slice declara `AuthError`). En la práctica, llama un proxy almacenado, que sí existe si autenticó.  
- `get_audio_chunk`: Puede lanzar `Spotifice.StreamError` o `TrackError` (p.ej. pista cerrada o inválida). El código actual no captura estas excepciones en el render, así que subirán al cliente. Deberían capturarse en un nivel superior.

#### Contraste con enunciado

| Qué pide el enunciado                  | Qué hace el código                               | Riesgo en defensa               | Cómo lo defendería                          |
|----------------------------------------|--------------------------------------------------|---------------------------------|--------------------------------------------|
| El flujo de streaming debe ser **autenticado** y los datos no pasan por el cliente. | Implementado exactamente. Audio va de MediaServer a MediaRender via SecureStreamManager. | Bajo. | “Cumple la separación de planos; esto lo muestra el diagrama de secuencia.” |
| Si el reproductor está pausado, `play()` debe reanudar. | `play()` en `PAUSED` llama `player.resume()`. | Bajo. | “Impleméntalo como pide Hito1.” |
| `play()` debe arrojar error si no autenticado. | No se maneja explícitamente; en la ruta legacy (`self.stream_manager=None`) no pasa, pero no es caso principal. | Medio. | “Dado el contrato v3, siempre se supone autenticado; la rama sin `stream_manager` es residual.” |

#### Preguntas de defensa

- ¿Por qué el audio no pasa por MediaControl?  
- ¿Qué es `SecureStreamManager` en este flujo?  
- ¿Cómo sabe el render cuándo termina la pista?  
- ¿Qué ocurre si falla el chunk (p.ej. fin de archivo)?  
- ¿Qué garantiza que no hay pérdidas de datos?  

#### Respuestas modelo

- Porque separamos control de datos: el render tira de chunks directamente del servidor autenticado. El control solo manda la orden inicial.  
- Es el objeto remoto de sesión que creó el servidor; autentica al cliente y sirve los chunks de audio.  
- `GstPlayer` detecta `end-of-stream` cuando `get_chunk_hook` devuelve vacío, y llama al callback `track_exhausted_hook()`.  
- Si `get_chunk_hook` devuelve bytes vacíos, el renderer cierra el stream (`end-of-stream`) y el player avisa de pista agotada. Si ocurre otra excepción, por defecto sube como error.  
- El código actual no implementa reintentos: asume red local fiable. En práctica de lab, se da por bueno.

#### Mini test

1. **¿Qué llamada en este flujo es pub/sub?**  
   Ninguna, este flujo solo usa RPC y callbacks locales.  
2. **¿Qué objeto lee los datos del MP3?**  
   `StreamedFile` en `MediaServerI` (leer local).  
3. **¿Quién inicia la reproducción?**  
   El cliente (MediaControl) invoca `render.play()`.

---

## Carga de playlist

### Explicación sencilla

Cuando el usuario solicita una playlist, el flujo es: MediaControl pide a MediaRender cargar cierta playlist. El render solicita la lista al servidor y carga la primera pista. La reproducción no empieza automáticamente (por diseño). El flujo clave se centra en `MediaRender.load_playlist()`.

### Pasos detallados

1. **Solicitud de carga:** MediaControl llama `render.load_playlist(playlist_id)` [RPC Ice].  
2. **Render limpia estado:** En `load_playlist`, el render detiene cualquier reproducción actual (`self.player.stop()` local) y lanza `keep_playing_state(False)` internamente.  
3. **Render obtiene playlist:** Invoca `self.server.get_playlist(playlist_id)` [RPC Ice] (`media_render.py:107-116`).  
4. **Render actualiza estado:** Guarda la playlist en `self.current_playlist` y pone `self.current_playlist_index = 0`.  
5. **Render carga primera pista:** Llama `self.server.get_track_info(first_track_id)` [RPC Ice] para la pista inicial. Pone `self.current_track` con esa info.  
6. **Fin del proceso:** Responde al cliente confirmando (`load_playlist()` no retorna valor significativo en contract; el cliente asume éxito).  

#### Diagrama de secuencia

```mermaid
sequenceDiagram
    participant C as MediaControl
    participant R as MediaRender
    participant S as MediaServer

    C->>R: load_playlist(pl_id) [RPC Ice]
    R->>R: stop() [Local]
    R->>S: get_playlist(pl_id) [RPC Ice]
    S-->>R: Playlist data [RPC retorno]
    R->>R: current_playlist = playlist; index=0 [Local]
    R->>S: get_track_info(first_id) [RPC Ice]
    S-->>R: TrackInfo [RPC retorno]
    R->>R: current_track = TrackInfo [Local]
```

#### Detalle de cambios de estado

- `current_playlist` y `current_playlist_index` cambian en el render. El estado de reproducción (`PLAYING`, etc.) se reinicia a `STOPPED`.  
- Las listas y pistas cargadas se almacenan en memoria local (`MediaRenderI`). No hay cambio en el servidor.  

#### Excepciones y manejo

- Si `playlist_id` inválido, `get_playlist()` lanzará `Spotifice.NotFoundError`; el código no la captura, así se propagaría.  
- Si `get_track_info()` falla (playlist vacía), subiría `TrackError`. En práctica, no se maneja explícitamente.

#### Contraste con enunciado

| Qué pide el enunciado                | Qué hace el código                 | Riesgo                     | Defensa                           |
|--------------------------------------|------------------------------------|----------------------------|-----------------------------------|
| No debe reproducirse automáticamente| El código **no** llama a `play()`: solo carga. | Bajo (cumple). | “Hito1: solo carga, no auto-play.” |
| Debe detener la pista actual primero| `load_playlist()` hace `player.stop()` localmente. | Bajo | “Implementado para no solapar pistas.” |

#### Preguntas de defensa

- ¿Qué hace exactamente `load_playlist()`?  
- ¿Mantiene el estado `PLAYING` al cargar?  
- ¿Qué pasa si la playlist está vacía?  

#### Respuestas modelo

- Para la playlist pedida: para la reproducción actual, obtiene la lista del servidor, carga la primera pista, y se queda listo para reproducir.  
- No; después de `load_playlist()` el estado es `STOPPED`. Se guarda la playlist pero no arranca automáticamente.  
- Si está vacía, `get_track_info()` no se llamaría (pl_load sin tracks), probablemente `playlist` tendría lista vacía, y al intentar acceder `first_track_id` saltaría un índice. P.ej. arrojaría error.

#### Mini test

1. **¿Qué llamadas RPC hay en este flujo?**  
   `get_playlist()` y `get_track_info()` al servidor.  
2. **¿Se envía nada a IceStorm aquí?**  
   No.  
3. **¿Se cambia la playlist en el servidor?**  
   No; solo se consulta. El estado de playlist solo cambia en MediaRender.

---

*(Debido a la extensión, los flujos restantes se presentan más brevemente.)*

## Controles (play/pause/resume/stop)

- **Flujo sencillo:** El cliente hace `play()`, `pause()`, etc. El render actúa localmente o vía RPC según corresponde.  
- **Pasos clave:**  
  1. `C -> R: play()` [RPC]: ejecuta `MediaRenderI.play()`. Si estaba `PAUSED`, hace resume; si no, inicia la reproducción (como se explicó arriba).  
  2. `C -> R: pause()` [RPC]: ejecuta `MediaRenderI.pause()` que llama `self.player.pause()` [Local] y cambia estado a `PAUSED`.  
  3. `C -> R: play()` [RPC] (nueva): reanuda (`player.resume()`).  
  4. `C -> R: stop()` [RPC]: ejecuta `MediaRenderI.stop()`, que cierra el stream en `SecureStreamManager` [RPC] y llama `player.stop()` [Local], dejando estado `STOPPED` (mantiene current_track).  

```mermaid
sequenceDiagram
  C->>R: play() [RPC Ice]
  R->>GP: play (local) [Local]
  C->>R: pause() [RPC Ice]
  R->>GP: pause [Local]
  C->>R: play() [RPC Ice]
  R->>GP: resume [Local]
  C->>R: stop() [RPC Ice]
  R->>SM: close_stream() [RPC Ice]
  R->>GP: stop [Local]
```

- **Estado:** `play()` → `PLAYING`; `pause()` → `PAUSED`; `stop()` → `STOPPED`.  
- **Excepciones:** Si no hay pista cargada, `play()` lanzaría error (con current_track None). No manejado explícitamente.

**Diferencias con enunciado:** Se ajusta bien al Hito1: `play` reanuda si estaba en pausa; `stop` no resetea la pista (queda cargada).

**Pregunta destacada:** ¿Qué orden de comandos sigue `MediaRenderI.play()`? Respuesta: primero comprueba si está en PAUSED, si no abre el stream.

**Mini test:**  
- ¿Qué hace `pause()` internamente? (Detiene el pipeline, cambia estado)  
- ¿Qué devuelve `render.get_status()` después de cada comando?  
- ¿Puede `stop()` eliminar la playlist cargada? (No).

## Next/Previous/Repeat

- **Descripción:** Al avanzar o retroceder pista, el sistema mantiene el estado de reproducción (paused/playing). `set_repeat(true)` activa que al final de playlist vuelva al inicio.  
- **Pasos clave:**
  1. `C -> R: next()` [RPC Ice]: ejecuta `MediaRenderI.next()`. Internamente guarda si estaba pausado o no (con `keep_playing_state()`), incrementa `current_playlist_index`, carga la nueva pista via RPC y reanuda si era playing.  
  2. `C -> R: previous()` [RPC Ice]: similar, pero usa `self.history` (implementación simple): carga la pista previa.  
  3. Si `repeat` está activo y se acaba la lista, vuelve a la pista 0.  
- **Diagrama resumido:**

```mermaid
sequenceDiagram
  C->>R: next() [RPC Ice]
  R->>R: keep_playing_state [Local]
  R->>S: get_track_info(next_id) [RPC Ice]
  R->>R: set current_track [Local]
  R->>GP: resume/play [Local if was playing]
```

- **Diferencias:** El código implementa un historial simple; no se guarda en servidor. Cumple semántica Hito1: mantiene estado (esta rama implementa con un método local). 
- **Preguntas:** ¿Qué hace `set_repeat(true)`? (Marca flag `repeat`, usado en `next()` para loop)  
- **Mini test:** ¿`next()` en fin de playlist qué hace con `repeat=false`? (quedaría en STOPPED sin cambiar).

## Autenticación

- **Descripción:** El cliente obtiene credenciales y llama `server.authenticate(render, user, pass)`.  
- **Pasos:**  
  1. `C -> S: authenticate(render_prx, u, p)` [RPC].  
  2. El servidor ejecuta la rutina explicada antes: chequea ping del render, reutiliza o crea `SecureStreamManagerI`.  
  3. Retorna `SecureStreamManagerPrx` [RPC].  
- **Estado:** Se añade a `active_sessions` del servidor; `active_sessions[render_id]=sessionPrx`.  
- **Excepciones:** Lanza `AuthError` si falla; no manejado en cliente (demo asume éxito).  
- **Diferencias con enunciado:** Coincide.  
- **Mini test:** ¿Qué proxies se intercambian? (MediaRenderPrx a server, SecureStreamManagerPrx a cliente).

## Cierre de sesión

- **Descripción:** El cliente invoca `session.close()` [RPC Ice], donde `session` es `SecureStreamManagerPrx`.  
- **Pasos:**  
  1. `C -> SM: close()` [RPC].  
  2. `SecureStreamManagerI.close()`: cierra stream remoto (`MediaServerI.close_stream_secure` local), elimina la sesión del adapter y de `active_sessions`.  
- **Estado:** Elimina entries de sesión y stream en el servidor.  
- **Excepciones:** Si ya estaba cerrado, no hay efecto (estado idempotente).  
- **Diferencias:** Coincide con Hito2.  
- **Mini test:** ¿Quién borra la sesión del adapter? (`SecureStreamManagerI`).

## Búsqueda de pista con FinderTopic

- **Descripción:** Uso de IceStorm para búsqueda asíncrona.  
- **Pasos:**  
  1. Cliente obtiene `FinderTopic` y publica: `finder.find_track(track_id, listener_prx)` [pub/sub].  
  2. IceStorm entrega la petición al servidor: ejecuta `MediaServerI.find_track(track_id, listener)` localmente.  
  3. Para cada coincidencia (y aquí suele haber al menos una), `MediaServerI` llama `listener.track_found(track_info, self.server_proxy)` [**RPC Ice callback**].  
  4. El cliente recibe el callback en `MediaFinderListenerI.track_found()`.  
- **Estado:** No altera estado persistente; solo se llenan vectores de resultados en el listener del cliente.  
- **Excepciones:** Timeout si no hay respuesta (el listener espera 2s y procede).  
- **Diagrama:**

```mermaid
sequenceDiagram
    participant C as MediaControl
    participant FT as FinderTopic
    participant S as MediaServer
    participant L as Listener (MediaControl)

    C->>FT: find_track(id, listener) [Pub/Sub]
    FT-->>S: find_track(id, listener) [Pub/Sub entrega]
    S->>L: track_found(info, server_prx) [RPC Ice]
```

- **Contraste:** El enunciado indica pub/sub para petición y callback para respuesta; el código coincide.  
- **Mini test:** ¿La respuesta llega por topic o callback? (callback RPC Ice).

## Búsqueda de playlist con FinderTopic

- Similar a búsqueda de pista, pero con `find_playlist()` y `listener.playlist_found()`. 

## Registro con DiscoveryTopic

- **Descripción:** Servidores y renders anuncian presencia.  
- **Pasos:**  
  1. Al arrancar, `MediaServerI` llama `announce_publisher.server_up(self.server_proxy)` [**pub/sub IceStorm**]. MediaRenderI hace lo mismo.  
  2. IceStorm entrega `server_up(proxy)` al directorio: ejecuta `MediaDirectoryI.server_up(proxy)` [Local en directorio]. Este método hace `checkedCast` y guarda proxy en `_media_servers` o `_media_renders`.  
- **Cuando se detienen:** Llaman `server_down(proxy)` similar, removiendo de diccionarios.  
- **Estado:** El directorio actualiza sus listas de proxies. El servidor/render no cambian su propio estado por esto.  
- **Diagram:**

```mermaid
sequenceDiagram
    participant S as MediaServer
    participant R as MediaRender
    participant DT as DiscoveryTopic
    participant D as MediaDirectory

    S->>DT: server_up(self_proxy) [Pub/Sub]
    R->>DT: server_up(self_proxy) [Pub/Sub]
    DT-->>D: server_up(proxy) [Pub/Sub entrega]
    D->>D: guardar proxy en _media_servers/_media_renders [Local]
```

- **Mini test:** ¿Qué hace `checkedCast` en `server_up`? (Verifica proxy como server o render).

## Consulta del directorio

- **Descripción:** El cliente pregunta `get_media_servers()` / `get_media_renders()`.  
- **Pasos:**  
  1. `C -> D: get_media_servers()` [RPC Ice].  
  2. `MediaDirectoryI` retorna la lista (`self._media_servers.values()`).  
- **Estado:** No cambia estado, solo consulta.  
- **Excepciones:** Ninguna especial (lista vacía si no hay anuncios).  
- **Mini test:** ¿Se usa IceStorm aquí? (No, solo RPC).

## Arranque normal vs Arranque con IceStorm

- **Arranque normal:** Se lanza `media_server.py`, `media_render.py`, `media_control.py`. No se inician IceStorm ni `media_directory.py`. Los servicios se comunican por RPC usando proxies directos fijos (configurados en `.config`). No hay topics activos.  
- **Arranque con IceStorm (H3 completo):** Además de los procesos anteriores, se ejecuta `icebox` (TopicManager), `media_directory.py`, y los scripts usan las versiones `_icestorm.config` que incluyen `IceStorm.TopicManager.Proxy`. Así, se habilitan los flujos pub/sub y el directorio.  
- **Estado:** En modo normal, los topics no funcionan (se omiten). En modo IceStorm, se suscriben y publican anuncios/búsquedas.  

## Despliegue con IceGrid (no implementado)

IceGrid permitiría registrar los servicios (`MediaServer`, `MediaRender`, `MediaDirectory`) en un servicio de ubicación. En este proyecto no se usa. En defensa: *no especificado*, pero se puede sugerir que facilitaba activar dinámicamente instancias y balancear réplicas.  

## Diagrama global (todos los flujos)

```mermaid
flowchart LR
  subgraph Control["MediaControl (cliente)"]
    MC[Cliente]
  end
  subgraph Serve["MediaServer (servidor)"]
    MS[MediaServerI]
    SM[SecureStreamManagerI]
  end
  subgraph Render["MediaRender (render)"]
    MR[MediaRenderI]
    GP[GstPlayer\n(local)]
  end
  subgraph Dir["MediaDirectory (directorio)"]
    MD[MediaDirectoryI]
  end
  subgraph IceStorm["IceStorm Topics"]
    FT[FinderTopic]
    DT[DiscoveryTopic]
  end

  MC -->|"RPC authenticate"| MS
  MS -->|"RPC devuelve proxy SM"| MC
  MC -->|"RPC bind"| MR
  MC -->|"RPC load_playlist"| MR
  MR -->|"RPC get_playlist/track_info"| MS
  MC -->|"RPC play/pause/next"| MR
  
  MC -->|"pub/sub find_track/playlist"| FT
  FT -->|"entrega búsqueda"| MS
  MS -->|"RPC callback track_found/playlist_found"| MC

  MS -->|"pub/sub server_up/down"| DT
  MR -->|"pub/sub server_up/down"| DT
  DT -->|"entrega anuncio"| MD
  MC -->|"RPC get_media_servers/renders"| MD
```

## Preguntas tranversales (e.g. IceStorm)

**¿Qué se marca ahora como “remota (Ice)” o “pub/sub (IceStorm)”?**  
En diagramas de fase posterior, se indica: las llamadas `MediaServer->MediaFinderListener` son remotas Ice (callback), y las entregas de topics (como `FinderTopic` a `MediaServer`, y `DiscoveryTopic` a `MediaDirectory`) son pub/sub IceStorm. Estos se han marcado en los diagramas anteriores.

---

Este informe cubre los flujos funcionales detallados. Los fragmentos de código citados, las tablas de contraste y los diagramas ayudan a preparar la defensa técnica en profundidad de cada aspecto del proyecto.

