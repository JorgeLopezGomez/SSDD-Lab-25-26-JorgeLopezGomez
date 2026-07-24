# Fase B de Spotifice

## Resumen ejecutivo

Spotifice, en su estado actual, no es un único programa sino un conjunto de procesos y objetos Ice que reparten funciones distintas: catálogo, playlists y autenticación en el servidor; estado de reproducción y salida de audio en el render; control y callbacks en el cliente; e inventario de objetos activos en el directorio. Esa separación está ya fijada en el contrato Slice final: `MediaServer` agrega `MusicLibrary`, `PlaylistManager`, `AuthManager` y `MediaFinder`; `MediaRender` agrega `PlaybackController`, `ContentManager` y `RenderConnectivity`; y `MediaDirectory` agrega `AnnounceListener` y `Directory`. Fuente principal: `spotifice_v3.ice:28-31, 46-49, 67-80, 89-95, 108-150`.

La arquitectura real combina **cuatro patrones** distintos, y esto es lo más importante para la defensa. Primero, **RPC directa Ice** para control y metadatos; segundo, **callbacks remotos Ice** para devolver resultados de búsqueda; tercero, **publicación/suscripción con IceStorm** para lanzar búsquedas y anunciar presencia; y cuarto, **llamadas locales al proceso** para reproducir audio con GStreamer y para el trabajo interno entre `SecureStreamManagerI` y `MediaServerI`. Fuentes: `media_control.py:118-125, 166-180, 222-235`; `media_server.py:445-470, 594-600`; `media_render.py:87-89, 115, 206-213, 237-257`; `gst_player.py:121-159`.

Arquitectónicamente hay dos modos. El **modo base** que arranca `run.sh` usa tres procesos (`media_server.py`, `media_render.py`, `media_control.py`) y proxies directos estáticos a `mediaServer1` y `mediaRender1`. El **modo Hito 3 completo** añade `media_directory.py` e IceStorm, usando `FinderTopic` para búsqueda y `DiscoveryTopic` para anuncios. Fuentes: `run.sh:3-8`; `server.config:1-6`; `render.config:1-3`; `control.config:1-4`; `server_icestorm.config:1-10`; `render_icestorm.config:1-6`; `control_icestorm.config:1-7`; `directory_icestorm.config:1-4`; `icestorm.config:1-9`.

La observación más importante de cara a defensa es esta: **el descubrimiento y la búsqueda sí están implementados, pero en `media_control.py` se usan como demostración separada; el flujo real de reproducción sigue obteniendo `MediaServer.Proxy` y `MediaRender.Proxy` desde configuración estática**. No conviene afirmar que el cliente ya selecciona dinámicamente el servidor o el render a partir del directorio o del finder para luego reproducir, porque el código principal no hace eso. Fuente: `media_control.py:214-235`.

No he localizado en el código ni en las configuraciones revisadas ningún despliegue con IceGrid. En esta fase, por tanto, lo correcto es tratarlo como **no desplegado / no especificado** en la implementación actual. Evidencia indirecta: las configuraciones de aplicación usan proxies directos `identidad:tcp -p puerto`, no locators ni descriptores de despliegue; véanse `control.config:1-4` y `control_icestorm.config:1-7`.

## Explicación sencilla

Spotifice resuelve un problema muy claro: **separar quién guarda y sirve la música, quién la reproduce, quién la controla y, en el Hito 3, quién descubre qué objetos hay vivos y dónde está cada recurso**. El servidor no reproduce audio. El render no almacena la biblioteca. El control no transporta el audio. Y el directorio no sirve pistas: solo mantiene inventario de proxies vivos.

La idea simple es esta:

- **MediaServer** sabe qué pistas existen, qué playlists existen, qué usuarios existen y cómo abrir una sesión de streaming autenticada.
- **MediaRender** mantiene el estado de reproducción y usa un `GstPlayer` local para sacar audio por el equipo donde corre.
- **MediaControl** es el cliente que manda órdenes y, si se usa el Hito 3, también recibe callbacks de búsqueda.
- **MediaDirectory** escucha anuncios y responde “qué servidores y renders tengo ahora mismo”.
- **IceStorm** no es lógica de aplicación: es infraestructura para publicar búsquedas y anuncios sin acoplar directamente emisor y receptor.

La separación de responsabilidades se ve muy bien en Slice. El servidor no es “solo streaming”; en realidad es un objeto remoto grande que mezcla biblioteca, playlists, autenticación y búsqueda:

```ice
interface MediaServer extends MusicLibrary, PlaylistManager, AuthManager, MediaFinder {};
interface MediaRender extends PlaybackController, ContentManager, RenderConnectivity {};
interface MediaDirectory extends AnnounceListener, Directory {};
```

Fuente: `spotifice_v3.ice:94, 133, 150`.

También es importante entender que **el audio no pasa por MediaControl**. El cliente solo controla. Cuando se reproduce una pista, el render obtiene la pista o playlist desde `MediaServer`, pero los chunks de audio los pide directamente al `SecureStreamManager` asociado a su sesión, y el `GstPlayer` local los consume. Eso se ve en `MediaRenderI.play()`, donde el `get_chunk_hook()` llama a `self.stream_manager.get_audio_chunk(chunk_size)`, y después se configura el `GstPlayer`. Fuentes: `media_render.py:206-213, 237-247`; `gst_player.py:96-108, 121-159`.

### Versión ultra clara para defensa oral de un minuto

Spotifice está dividido en varios objetos remotos con responsabilidades separadas. El `MediaServer` guarda catálogo, playlists y usuarios, y además autentica al cliente creando un `SecureStreamManager` por sesión. El `MediaRender` mantiene el estado de reproducción y usa localmente `GstPlayer` para sonar; cuando reproduzco, el audio no pasa por `MediaControl`, sino que el render tira de chunks directamente del `SecureStreamManager` autenticado. `MediaControl` es el cliente que da órdenes y, en el Hito 3, aloja un listener para recibir callbacks de búsqueda. `MediaDirectory` mantiene el inventario de `MediaServer` y `MediaRender` activos. Para descubrimiento, el sistema usa dos topics de IceStorm: `DiscoveryTopic`, donde server y render anuncian `server_up`/`server_down`, y `FinderTopic`, donde el control publica búsquedas; las respuestas no vuelven por topic, sino por callback Ice directo al `MediaFinderListener`. En esta implementación, búsqueda y directorio están hechos, pero la reproducción principal sigue arrancando con proxies estáticos desde configuración. Fuentes: `spotifice_v3.ice:67-80, 83-95, 136-150`; `media_control.py:166-180, 222-235`; `media_server.py:445-470, 594-600`; `media_render.py:206-213, 237-247`.

## Explicación técnica

### Qué es Spotifice y por qué sí es un sistema distribuido

Spotifice es, literalmente, “a distributed multimedia streaming system built with ZeroC Ice and Python”, tal como indica el `README`. No es una biblioteca local ni un reproductor aislado: hay varios procesos, varios endpoints y varias referencias remotas. Fuente: `README.md:4-6`.

Es un sistema distribuido por cuatro razones técnicas, no por una definición vaga:

| Razón | Evidencia |
|---|---|
| Hay varios procesos distintos con endpoints distintos | `MediaServerAdapter.Endpoints = tcp -p 10000`, `MediaRenderAdapter.Endpoints = tcp -p 10001`, `MediaDirectoryAdapter.Endpoints = tcp -p 10002`, `MediaControlAdapter.Endpoints = tcp` o `tcp -p 10003` en modo IceStorm. Fuentes: `server.config:1`; `render.config:1`; `directory_icestorm.config:1`; `control.config:4`; `control_icestorm.config:5`. |
| La coordinación se hace con proxies y operaciones remotas Ice | `server = get_proxy(...)`, `render = get_proxy(...)`, `stream_manager = server.authenticate(...)`, `render.bind_media_server(...)`. Fuente: `media_control.py:21-35, 222-235`. |
| Existe desacoplamiento por publicación/suscripción con IceStorm | `finder_topic.getPublisher()`, `finder.find_track(...)`, `discovery_topic.getPublisher()`, `announce_publisher.server_up(...)`. Fuentes: `media_control.py:166-179`; `media_server.py:594-600`; `media_render.py:483-489`. |
| El estado está repartido | `MediaServerI` mantiene `tracks`, `playlists`, `users`, `active_streams`, `active_sessions`; `MediaRenderI` mantiene pista actual, playlist actual, índice, repeat e historial; `MediaDirectoryI` mantiene diccionarios de servidores y renders. Fuentes: `media_server.py:119-123`; `media_render.py:24-32`; `media_directory.py:33-37`. |

### Papel de cada componente

La tabla siguiente distingue expresamente entre interfaz remota, lógica local y uso de IceStorm.

| Componente | Qué es realmente | Papel principal | Tipo dominante de interacción | Evidencia |
|---|---|---|---|---|
| `MediaServer` | **Objeto remoto Ice** | Biblioteca musical, playlists, autenticación y búsqueda | RPC directa Ice + suscripción a `FinderTopic` | `spotifice_v3.ice:76-95`; `media_server.py:358-441, 445-470, 578-589` |
| `MediaRender` | **Objeto remoto Ice** | Estado de reproducción y control del reproductor | RPC directa Ice; usa localmente `GstPlayer` | `spotifice_v3.ice:108-133`; `media_render.py:47-61, 80-139, 181-390` |
| `MediaControl` | **Proceso cliente**, no interfaz Slice propia | Orquesta la demo; obtiene proxies; lanza órdenes; recibe callbacks de finder | RPC directa Ice + publicación en `FinderTopic` + callbacks | `media_control.py:1-7, 49-83, 110-146, 149-205, 207-309` |
| `MediaDirectory` | **Objeto remoto Ice** | Inventario de `MediaServer` y `MediaRender` activos | Suscripción a `DiscoveryTopic` + RPC directa para consultas | `spotifice_v3.ice:136-150`; `media_directory.py:27-120, 186-203` |
| `GstPlayer` | **Clase local** | Pipeline GStreamer y consumo de chunks | Solo local al proceso | `gst_player.py:34-48, 68-108, 121-167` |
| `SecureStreamManager` | **Objeto remoto Ice por sesión** | Abrir/cerrar stream y devolver chunks autenticados; además representa la sesión | RPC directa Ice; internamente delega localmente en el servidor | `spotifice_v3.ice:59-71, 76-80`; `media_server.py:47-110, 358-441` |
| `MediaFinder` | **Interfaz remota usada vía IceStorm** | Recibir peticiones de búsqueda de pistas/playlists | Pub/sub en solicitud; callback Ice en respuesta | `spotifice_v3.ice:83-95`; `media_control.py:166-180`; `media_server.py:445-470` |
| `MediaFinderListener` | **Callback remoto Ice** | Recibir resultados asíncronos de búsqueda | Callback RPC directa Ice | `spotifice_v3.ice:83-86`; `media_control.py:49-83`; `media_server.py:454, 470` |
| `AnnounceListener` | **Interfaz remota usada como tipo de topic de descubrimiento** | Recibir anuncios de alta/baja | Pub/sub IceStorm | `spotifice_v3.ice:136-138`; `media_server.py:596-600, 623-625`; `media_render.py:485-489, 512-514`; `media_directory.py:41-100` |
| `Directory` | **Interfaz remota de consulta** | Consultar listas de servers/renders activos | RPC directa Ice | `spotifice_v3.ice:145-147`; `media_directory.py:104-120`; `media_control.py:132-142` |
| `try_player.py` | **Programa local de prueba** | Probar `GstPlayer` sin Ice | Solo local al proceso | `try_player.py:5-25` |

### Lo más importante para no confundirte en defensa

Este es el reparto de tipos de llamada. Es la tabla que más te conviene memorizar.

| Flujo | Clasificación correcta | Evidencia |
|---|---|---|
| `MediaControl -> MediaServer.authenticate()` | **Remota (Ice)** | `media_control.py:228`; `spotifice_v3.ice:76-80` |
| `MediaControl -> MediaRender.bind_media_server()` | **Remota (Ice)** | `media_control.py:235`; `spotifice_v3.ice:108-113` |
| `MediaRender -> MediaServer.get_track_info()` / `get_playlist()` | **Remota (Ice)** | `media_render.py:88, 115, 135, 338, 368` |
| `MediaRender -> SecureStreamManager.open_stream/get_audio_chunk/close_stream` | **Remota (Ice)** | `media_render.py:209-213, 237-257`; `spotifice_v3.ice:67-71` |
| `SecureStreamManagerI -> MediaServerI.open_stream_secure/...` | **Local al proceso** | `media_server.py:95-109, 296-330` |
| `MediaRenderI -> GstPlayer.configure/pause/resume/stop` | **Local al proceso** | `media_render.py:198, 245-246, 263-280`; `gst_player.py:121-159` |
| `MediaControl -> FinderTopic.find_*()` | **Pub/sub (IceStorm)** | `media_control.py:166-180`; `server_icestorm.config:10`; `control_icestorm.config:7` |
| `FinderTopic -> MediaServer.find_*()` | **Pub/sub (IceStorm)** | `media_server.py:580-589, 445-470` |
| `MediaServer -> MediaFinderListener.track_found/playlist_found` | **Remota (Ice callback)** | `media_server.py:451-455, 467-470`; `media_control.py:60-72` |
| `MediaServer/MediaRender -> DiscoveryTopic.server_up/server_down` | **Pub/sub (IceStorm)** | `media_server.py:594-600, 623-625`; `media_render.py:483-489, 512-514` |
| `DiscoveryTopic -> MediaDirectory.server_up/server_down` | **Pub/sub (IceStorm)** | `media_directory.py:186-203, 41-100` |
| `MediaControl -> MediaDirectory.get_media_servers/get_media_renders` | **Remota (Ice)** | `media_control.py:123-142`; `media_directory.py:104-120` |

**Matiz fino pero muy útil para una defensa exigente:** dentro de `MediaDirectory.server_up()`, el directorio recibe un `Object* proxy` por pub/sub y luego intenta distinguir su tipo con `Spotifice.MediaServerPrx.checkedCast(proxy)` y `Spotifice.MediaRenderPrx.checkedCast(proxy)`. Conceptualmente el evento sigue siendo **pub/sub**, pero ese `checkedCast` puede desencadenar una comprobación remota adicional sobre el objeto anunciado. Fuentes: `media_directory.py:41-79`.

### Diagrama general de arquitectura

El diagrama de abajo refleja la arquitectura que de verdad sale del Slice y del código, distinguiendo RPC directa, callbacks, pub/sub y lógica local.

```mermaid
flowchart LR
  subgraph MCProc["Proceso media_control.py"]
    MC["MediaControl\n(cliente)"]
    MFL["MediaFinderListenerI\n(callback servant)"]
  end

  subgraph MSProc["Proceso media_server.py"]
    MS["MediaServerI\nMediaServer + MediaFinder"]
    SSM["SecureStreamManagerI*\n(uno o más, por sesión)"]
  end

  subgraph MRProc["Proceso media_render.py"]
    MR["MediaRenderI"]
    GP["GstPlayer\n(local)"]
  end

  subgraph MDProc["Proceso media_directory.py"]
    MD["MediaDirectoryI\nMediaDirectory = Directory + AnnounceListener"]
  end

  subgraph IS["IceStorm / IceBox"]
    FT["FinderTopic"]
    DT["DiscoveryTopic"]
  end

  MC -->|"RPC Ice directa\nMediaServerPrx"| MS
  MC -->|"RPC Ice directa\nMediaRenderPrx"| MR
  MC -->|"RPC Ice directa\nMediaDirectoryPrx"| MD

  MC -->|"pub/sub IceStorm\nfind_track / find_playlist"| FT
  FT -->|"entrega a suscriptores"| MS
  MS -->|"callback RPC Ice directa\ntrack_found / playlist_found"| MFL

  MC -->|"authenticate(render, u, p)\nRPC Ice"| MS
  MS -->|"retorna SecureStreamManagerPrx"| MC
  MC -->|"bind_media_server(server, session)\nRPC Ice"| MR

  MR -->|"RPC Ice directa\nget_track_info / get_playlist"| MS
  MR -->|"RPC Ice directa\nopen_stream / get_audio_chunk / close_stream"| SSM
  SSM -. "llamadas locales" .-> MS
  MR -. "llamadas locales" .-> GP

  MS -->|"pub/sub IceStorm\nserver_up / server_down"| DT
  MR -->|"pub/sub IceStorm\nserver_up / server_down"| DT
  DT -->|"entrega a suscriptor"| MD
```

Correspondencia con el código: `MediaControl` publica búsquedas con `finder = Spotifice.MediaFinderPrx.uncheckedCast(finder_publisher)` y `finder.find_track(...)`; `MediaServer` responde al callback con `listener.track_found(track_info, self.server_proxy)`; `MediaRender` tira de chunks vía `self.stream_manager.get_audio_chunk(chunk_size)` y luego se apoya en `GstPlayer`. Fuentes: `media_control.py:166-180`; `media_server.py:451-455`; `media_render.py:206-213`; `gst_player.py:96-108`.

### Diagrama simplificado para la explicación de un minuto

```mermaid
flowchart LR
  C["MediaControl"] -->|"RPC Ice\ncontrol y auth"| S["MediaServer"]
  C -->|"RPC Ice\nórdenes de reproducción"| R["MediaRender"]
  S -->|"SecureStreamManager\nsesión autenticada"| R
  R -->|"local\nGstPlayer"| G["Audio local"]

  C -->|"pub/sub\nFinderTopic"| F["IceStorm"]
  F -->|"entrega"| S
  S -->|"callback Ice\nresultado de búsqueda"| C

  S -->|"pub/sub\nDiscoveryTopic"| F
  R -->|"pub/sub\nDiscoveryTopic"| F
  F -->|"entrega"| D["MediaDirectory"]
  C -->|"RPC Ice\nconsultas de inventario"| D
```

## Evidencia en código y configuración

### Árbol de procesos y objetos

```text
media_server.py
└─ MediaServerAdapter  (endpoint: tcp -p 10000; identidad configurable)
   ├─ mediaServer1 -> MediaServerI
   │                 expone MediaServer = MusicLibrary + PlaylistManager + AuthManager + MediaFinder
   ├─ finder-subscriber-<serverId> -> mismo MediaServerI
   │                                 usado como suscriptor de FinderTopic
   └─ SecureStreamManager-<usuario>-<uuid> -> SecureStreamManagerI
                                             creado dinámicamente por authenticate()

media_render.py
└─ MediaRenderAdapter (endpoint: tcp -p 10001; identidad configurable)
   └─ mediaRender1 -> MediaRenderI
                     expone MediaRender = PlaybackController + ContentManager + RenderConnectivity
      └─ local: GstPlayer (hilo local, no objeto remoto)

media_control.py
└─ MediaControlAdapter (endpoint: tcp o tcp -p 10003 según config)
   └─ finder-listener-<uuid> -> MediaFinderListenerI
                               callback remoto para resultados de FinderTopic
   Nota: no existe una interfaz Slice llamada MediaControl; el proceso es un cliente.

media_directory.py
└─ MediaDirectoryAdapter (endpoint: tcp -p 10002; identidad configurable)
   ├─ directory -> MediaDirectoryI
   │             expone MediaDirectory = AnnounceListener + Directory
   └─ directory-subscriber-<uuid> -> mismo MediaDirectoryI
                                     usado como suscriptor de DiscoveryTopic

try_player.py
└─ sin communicator Ice, sin adapter, sin servants
   └─ usa localmente GstPlayer con un MP3 de test
```

Evidencias: `media_server.py:558-568, 582-589, 425-437`; `media_render.py:465-472, 526-534`; `media_control.py:171-174, 207-212`; `media_directory.py:172-179, 193-200`; `try_player.py:5-25`. Las identidades configuradas por defecto o ejemplo salen de `server.config:1-6`, `render.config:1-3`, `directory_icestorm.config:1-4`, `control_icestorm.config:5`.

### Tabla de proxies intercambiados

| Origen | Destino | Tipo | Interfaz Slice | Ejemplo de creación/uso |
|---|---|---|---|---|
| `media_control` | `MediaServer` | **Proxy directo** | `MediaServerPrx` | `server = get_proxy(ic, 'MediaServer.Proxy', Spotifice.MediaServerPrx)` en `media_control.py:222`; config en `control.config:1` |
| `media_control` | `MediaRender` | **Proxy directo** | `MediaRenderPrx` | `render = get_proxy(ic, 'MediaRender.Proxy', Spotifice.MediaRenderPrx)` en `media_control.py:223`; config en `control.config:2` |
| `media_control` | `MediaDirectory` | **Proxy directo** | `MediaDirectoryPrx` | `directory = Spotifice.MediaDirectoryPrx.checkedCast(proxy)` en `media_control.py:123-126`; config en `control_icestorm.config:3` |
| `media_control` | `FinderTopic` | **Proxy indirecto vía IceStorm** | `MediaFinderPrx` | `finder_publisher = finder_topic.getPublisher(); finder = Spotifice.MediaFinderPrx.uncheckedCast(finder_publisher)` en `media_control.py:166-168` |
| `media_control` | callback propio | **Proxy directo** | `MediaFinderListenerPrx` | `listener_proxy = adapter.add(listener_servant, listener_identity)` y `listener = ...uncheckedCast(listener_proxy)` en `media_control.py:171-174` |
| `media_server` | `MediaRender` recibido en `authenticate` | **Proxy directo** | `MediaRender*` | parámetro `authenticate(media_render, ...)` y `media_render.ice_ping()` en `media_server.py:358-379` |
| `media_server` | devuelve sesión al cliente | **Proxy directo** | `SecureStreamManagerPrx` | `stream_manager_proxy = self.adapter.add(...)`; `return self.active_sessions[...]` en `media_server.py:425-441` |
| `media_render` | `MediaServer` ya vinculado | **Proxy directo** | `MediaServerPrx` | `self.server = media_server` en `media_render.py:60`; uso en `self.server.get_track_info(...)` y `self.server.get_playlist(...)` en `media_render.py:88, 115` |
| `media_render` | `SecureStreamManager` ya vinculado | **Proxy directo** | `SecureStreamManagerPrx` | `self.stream_manager = stream_manager` en `media_render.py:61`; uso en `self.stream_manager.open_stream(...)`, `get_audio_chunk(...)`, `close_stream()` en `media_render.py:209-210, 237-238, 255-257` |
| `media_server` | callback al cliente | **Proxy directo** | `MediaFinderListener*` | `listener.track_found(track_info, self.server_proxy)` / `listener.playlist_found(...)` en `media_server.py:451-455, 467-470` |
| `media_server` | `DiscoveryTopic` | **Proxy indirecto vía IceStorm** | `AnnounceListenerPrx` | `discovery_publisher = discovery_topic.getPublisher(); announce_publisher = ...uncheckedCast(...)` en `media_server.py:594-596` |
| `media_render` | `DiscoveryTopic` | **Proxy indirecto vía IceStorm** | `AnnounceListenerPrx` | `discovery_publisher = discovery_topic.getPublisher(); announce_publisher = ...uncheckedCast(...)` en `media_render.py:483-485` |
| `media_server` | suscripción a `FinderTopic` | **Proxy directo local usado por IceStorm como suscriptor** | no tipado explícitamente en la variable; dispatch de `MediaFinder` | `finder_subscriber_proxy = adapter.add(servant, finder_subscriber_identity)` y `finder_topic.subscribeAndGetPublisher(...)` en `media_server.py:582-589` |
| `media_directory` | suscripción a `DiscoveryTopic` | **Proxy directo local usado por IceStorm como suscriptor** | no tipado explícitamente en la variable; dispatch de `AnnounceListener` | `subscriber_proxy = adapter.add(directory_servant, subscriber_identity)` y `discovery_topic.subscribeAndGetPublisher(...)` en `media_directory.py:193-200` |
| `media_directory` | proxies anunciados por servidores/renders | **Proxies directos recibidos como `Object*` y recasteados** | `MediaServerPrx` / `MediaRenderPrx` | `Spotifice.MediaServerPrx.checkedCast(proxy)` y `Spotifice.MediaRenderPrx.checkedCast(proxy)` en `media_directory.py:57-70` |

**Observación importante:** no he localizado proxies indirectos de aplicación vía IceGrid. Lo que hay son proxies directos de objetos Ice normales y proxies de publicador/suscriptor mediadas por IceStorm.

### Fragmentos breves de código que conviene saber explicar

**El servidor final junta cuatro papeles remotos:**

```ice
interface MediaServer extends MusicLibrary, PlaylistManager, AuthManager, MediaFinder {};
```

Fuente: `spotifice_v3.ice:94`.

**La búsqueda se emite a un topic, no a un servidor concreto:**

```python
finder_publisher = finder_topic.getPublisher()
finder = Spotifice.MediaFinderPrx.uncheckedCast(finder_publisher)
finder.find_track("Portal2-01-Science_is_Fun.mp3", listener)
```

Fuente: `media_control.py:166-180`.

**La respuesta de búsqueda no vuelve por topic: vuelve por callback directo al listener del cliente:**

```python
listener.track_found(track_info, self.server_proxy)
listener.playlist_found(playlist, self.server_proxy)
```

Fuente: `media_server.py:451-455, 467-470`.

**El render no pide audio al control; lo pide a la sesión autenticada:**

```python
if self.stream_manager:
    return self.stream_manager.get_audio_chunk(chunk_size)
```

Fuente: `media_render.py:209-210`.

**El directorio no conoce tipos por adelantado; recibe `Object*` y decide por cast:**

```python
media_server_prx = Spotifice.MediaServerPrx.checkedCast(proxy)
media_render_prx = Spotifice.MediaRenderPrx.checkedCast(proxy)
```

Fuente: `media_directory.py:57-70`.

### Contraste entre enunciado y lo que realmente hace el código

| Qué pide el enunciado | Qué hace el código | Posible riesgo en defensa | Cómo lo defendería |
|---|---|---|---|
| El Hito 3 busca que los clientes localicen recursos “sin depender de configuraciones estáticas” y que el directorio permita inventario de objetos activos. Fuente: `doc/EnunciadoHito3/Hito3.md:3-20`. | `media_control.py` **demuestra** directorio y finder, pero luego sigue usando `MediaServer.Proxy` y `MediaRender.Proxy` leídos de config para la reproducción real: `demo_directory(...)` no se aprovecha y después se hace `server = get_proxy(...)`, `render = get_proxy(...)`. Fuente: `media_control.py:214-235`. | Alto si afirmas “todo el flujo de reproducción ya va por descubrimiento dinámico”. | Diría: “La parte de descubrimiento está implementada y demostrada, pero no está integrada aún en el camino principal de binding y reproducción; ese camino sigue usando proxies estáticos”. |
| El cliente accede al inventario mediante la interfaz `Directory`. Fuente: `doc/EnunciadoHito3/Hito3.md:17-20`. | El cliente hace `checkedCast` a `MediaDirectoryPrx`, no a `DirectoryPrx`. Fuente: `media_control.py:123-126`. | Bajo; alguien puede preguntarte por qué usas la subinterfaz y no la interfaz mínima. | Respuesta defendible: “Uso `MediaDirectoryPrx` por comodidad, pero conceptualmente estoy consumiendo los métodos de `Directory`, porque `MediaDirectory` hereda de `Directory`”. |
| Sin `IceStorm.TopicManager.Proxy`, las funcionalidades del Hito 3 deben deshabilitarse y el sistema seguir funcionando. Fuente: `doc/EnunciadoHito3/Hito3.md:48`; `doc/EnunciadoHito3/Documentacion_Hito3.md:218-220`. | El código sí hace eso en server, render y control: si no hay TopicManager, emite warning y continúa. Fuentes: `media_server.py:578-610`; `media_render.py:479-499`; `media_control.py:157-160`. Pero `directory.config` incluye `IceStorm.TopicManager.Proxy` y además apunta al puerto `10000`, mientras que `icestorm.config` usa `10010`. Fuentes: `directory.config:3`; `icestorm.config:1`. | Medio si te preguntan por “modo normal” y arrancas el directorio con `directory.config`. | Diría: “El modo normal real es el que usan `run.sh`, `server.config`, `render.config` y `control.config`. `directory.config` parece una configuración secundaria o desactualizada; para Hito 3 completo usaría `directory_icestorm.config`”. |
| El Hito 3 introduce `MediaDirectory` y IceStorm como parte del sistema ampliado. Fuente: `doc/EnunciadoHito3/Hito3.md:15-31`. | `run.sh` solo arranca `media_server.py`, `media_render.py` y `media_control.py`; no arranca ni `media_directory.py` ni IceStorm. Fuente: `run.sh:3-8`. | Medio si dices que “el arranque por defecto ya demuestra todo Hito 3”. | Diría: “El arranque por defecto demuestra el camino base; el modo completo de Hito 3 requiere arrancar también directorio e IceStorm con las configs `_icestorm`”. |
| La documentación propia del Hito 2 afirma compatibilidad retroactiva con Hito 1 y soporte de `bind_media_server` sin `stream_manager`. Fuente: `doc/EnunciadoHito2/Documentacion_Hito2.md:82`; `639-652`. | `MediaRenderI` mantiene ramas de compatibilidad sin `stream_manager`, pero el Slice actual `spotifice_v3.ice` no expone en `MediaServer` las operaciones antiguas de `StreamManager`; la ruta principal y respaldada por el contrato actual es la autenticada con `SecureStreamManager`. Fuentes: `spotifice_v3.ice:64-80, 94`; `media_render.py:209-213, 237-257`. | Alto si afirmas con demasiada seguridad que el sistema final soporta igual de bien el streaming no autenticado con el contrato actual. | Yo lo defendería así: “La arquitectura final que sostengo es la autenticada de Hitos 2 y 3; el código conserva rastros de compatibilidad, pero no es lo que pondría como camino principal del contrato v3”. |
| El diseño de finder permite que varios servidores respondan a una misma consulta. Fuente: `doc/EnunciadoHito3/Hito3.md:13`. | El listener puede acumular varios resultados, pero la demo espera “al menos uno” o timeout de 2 segundos y no orquesta una ventana de recogida más rica. Fuente: `media_control.py:54-83, 176-200`. | Medio si dices “recojo siempre todos los resultados de todos los servidores”. | Diría: “La infraestructura soporta múltiples respuestas; mi demo usa una recogida simple con timeout y muestra los resultados que entran en esa ventana”. |

### Dependencias de IceStorm frente a invocación directa

**Dependen de IceStorm:**

- `FinderTopic` y, por tanto, la difusión de `find_track()` y `find_playlist()`. Fuentes: `doc/EnunciadoHito3/Hito3.md:7-13`; `media_control.py:157-180`; `media_server.py:580-589`.
- `DiscoveryTopic` y, por tanto, los anuncios `server_up()` / `server_down()`. Fuentes: `doc/EnunciadoHito3/Hito3.md:17-20, 33-46`; `media_server.py:594-607, 620-625`; `media_render.py:483-496, 509-514`; `media_directory.py:186-200`.
- `TopicManager` como infraestructura. Fuentes: `icestorm.config:1-9`; `icebox.config:1-5`.

**Usan invocación directa Ice:**

- `MediaControl -> MediaServer`
- `MediaControl -> MediaRender`
- `MediaControl -> MediaDirectory`
- `MediaRender -> MediaServer`
- `MediaRender -> SecureStreamManager`
- `MediaServer -> MediaFinderListener` como callback
- `authenticate()` como factoría remota que devuelve un proxy de sesión

Fuentes: `media_control.py:118-146, 222-235`; `media_render.py:88, 115, 206-213, 237-257`; `media_server.py:358-441, 451-470`.

**Son locales al proceso:**

- `MediaRenderI -> GstPlayer`
- `SecureStreamManagerI -> MediaServerI` por referencia local al servant
- `try_player.py` completo

Fuentes: `media_render.py:198, 245-246, 263-280`; `media_server.py:52-57, 95-109`; `try_player.py:5-25`.

## Relación con teoría de Sistemas Distribuidos

Spotifice es un ejemplo bastante limpio de middleware orientado a objetos distribuidos. El contrato Slice separa interfaces y tipos datos; los procesos publican **servants** en **adapters** con **identities**; los clientes consumen **proxies**; y el sistema mezcla dos estilos clásicos: **invocación remota punto a punto** y **publicación/suscripción**.

En términos teóricos, lo más destacable en esta fase es lo siguiente:

| Concepto de SSDD | Cómo aparece en Spotifice |
|---|---|
| Objeto remoto | `MediaServer`, `MediaRender`, `MediaDirectory`, `SecureStreamManager`, `MediaFinderListener` |
| Factoría de objetos remotos | `AuthManager.authenticate()` crea y devuelve un `SecureStreamManagerPrx` nuevo o reutilizado |
| Callback | `MediaServer` llama a `track_found()` / `playlist_found()` sobre un listener que aloja `MediaControl` |
| Publicación/suscripción | `FinderTopic` para búsquedas; `DiscoveryTopic` para presencia |
| Estado distribuido | catálogo/sesiones en servidor, reproducción en render, inventario en directorio |
| Separación control/datos | el control manda órdenes, pero los datos de audio fluyen entre render y sesión de streaming |
| Infraestructura de middleware | `TopicManager`, `IceBox`, adapters, endpoints, identities, casts |

Fuentes: `spotifice_v3.ice:59-80, 83-150`; `media_server.py:358-441, 578-625`; `media_render.py:47-61, 181-257`; `media_control.py:49-83, 149-180`; `media_directory.py:27-120, 186-200`; `icebox.config:1-5`; `icestorm.config:1-9`.

## Preguntas probables de defensa

### ¿Qué es exactamente Spotifice a nivel arquitectónico?

Es una aplicación distribuida de streaming de audio sobre Ice. El servidor expone catálogo, playlists, autenticación y búsqueda; el render mantiene el estado de reproducción y reproduce localmente; el control orquesta la demo; y el directorio mantiene inventario de objetos activos. Fuentes: `README.md:4-6`; `spotifice_v3.ice:76-95, 108-150`.

### ¿Por qué no basta con decir que MediaControl “reproduce música”?

Porque `MediaControl` no reproduce. Solo manda órdenes y aloja callbacks. El audio realmente se consume en `MediaRender`, que usa un `GstPlayer` local; y los chunks los obtiene el render desde el `SecureStreamManager`. Fuentes: `media_control.py:222-235`; `media_render.py:206-247`; `gst_player.py:121-159`.

### ¿Dónde vive el estado de reproducción?

En `MediaRenderI`: pista actual, playlist actual, índice, repeat e historial. Eso no vive en el control ni en el servidor. Fuente: `media_render.py:24-32`.

### ¿Qué hace SecureStreamManager y por qué no está dentro de MediaRender?

Es un objeto remoto de sesión autenticada creado por el servidor. Su papel es abrir, cerrar y servir chunks de audio para un render y un usuario concretos. Está en el proceso del servidor porque el acceso a contenido y la validación de sesión pertenecen al lado servidor. Fuentes: `spotifice_v3.ice:59-71, 76-80`; `media_server.py:47-110, 358-441`.

### En la búsqueda, ¿la respuesta vuelve por IceStorm?

No. La **petición** de búsqueda sí sale por IceStorm a `FinderTopic`, pero la **respuesta** vuelve como callback Ice directo a `MediaFinderListener`. Es un punto muy importante. Fuentes: `media_control.py:166-180`; `media_server.py:451-455, 467-470`.

### ¿Qué diferencia hay entre Directory y MediaDirectory?

`Directory` es la interfaz de consulta del inventario; `MediaDirectory` es la interfaz completa del servicio, que además implementa `AnnounceListener` para recibir anuncios. En el cliente se usa `MediaDirectoryPrx`, pero conceptualmente se consumen los métodos de `Directory`. Fuente: `spotifice_v3.ice:145-150`; `media_control.py:123-142`.

### ¿Cómo distingue el directorio entre un MediaServer y un MediaRender si recibe un Object*?

Recibe un `Object* proxy` y luego intenta `checkedCast` primero a `MediaServerPrx` y, si no, a `MediaRenderPrx`. Así clasifica y guarda el proxy en el diccionario correspondiente. Fuente: `media_directory.py:50-79`.

### ¿Qué parte depende de IceStorm y qué parte no?

Búsqueda y descubrimiento sí dependen de IceStorm. Reproducción, autenticación, carga de pistas/playlists y consultas al directorio usan RPC directa Ice. Fuentes: `media_control.py:118-146, 149-180, 222-235`; `media_server.py:578-625`; `media_render.py:479-499`.

### ¿El proyecto usa ya descubrimiento dinámico de extremo a extremo?

No completamente. El finder y el directorio están implementados y se demuestran, pero `media_control.py` sigue obteniendo `MediaServer.Proxy` y `MediaRender.Proxy` desde configuración estática para el flujo principal de reproducción. Fuente: `media_control.py:214-235`.

### ¿Hay IceGrid en este proyecto?

En lo revisado para esta fase, no. No he visto despliegue ni configuración de IceGrid; lo trataría como no desplegado/no especificado en esta implementación. Evidencia positiva de despliegue directo: `control.config:1-4`, `control_icestorm.config:1-7`.

## Mini test final

### ¿Qué componente sirve chunks de audio autenticados?

**Respuesta:** `SecureStreamManager`, que es un objeto remoto creado por `MediaServer.authenticate()`. Fuentes: `spotifice_v3.ice:67-80`; `media_server.py:358-441`.

### ¿Dónde está GStreamer en la arquitectura?

**Respuesta:** En `GstPlayer`, una clase local usada por `media_render.py` y por `try_player.py`. No es un objeto remoto Ice. Fuentes: `gst_player.py:34-167`; `media_render.py:13, 526-534`; `try_player.py:5-25`.

### ¿Qué parte de la búsqueda usa publicación/suscripción?

**Respuesta:** La emisión de `find_track()` y `find_playlist()` al `FinderTopic`, y la entrega de esas peticiones a los `MediaServer` suscritos. La respuesta no usa topic; usa callback Ice directo. Fuentes: `media_control.py:166-180`; `media_server.py:580-589, 451-470`.

### ¿Qué proceso aloja el objeto Directory?

**Respuesta:** `media_directory.py`, mediante `MediaDirectoryI`, que implementa `MediaDirectory`, y por herencia también `Directory` y `AnnounceListener`. Fuentes: `spotifice_v3.ice:145-150`; `media_directory.py:27-30, 175-179`.

### ¿Cuál es la diferencia entre el modo base y el modo Hito 3 completo?

**Respuesta:** El modo base arranca servidor, render y control con proxies directos estáticos. El modo Hito 3 completo añade `media_directory.py` e IceStorm para búsqueda y descubrimiento. Fuentes: `run.sh:3-8`; `server_icestorm.config:1-10`; `render_icestorm.config:1-6`; `control_icestorm.config:1-7`; `directory_icestorm.config:1-4`; `icestorm.config:1-9`.