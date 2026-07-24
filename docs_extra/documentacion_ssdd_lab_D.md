# Fase D de Spotifice

## Resumen ejecutivo

Esta fase es una **revisión estática exhaustiva del código principal** de Spotifice centrada en `media_server.py`, `media_render.py`, `media_control.py`, `media_directory.py`, `gst_player.py` y `try_player.py`. No he ejecutado el sistema en este entorno, así que todo lo que afirmo aquí está apoyado en lectura directa del código, del contrato `spotifice_v3.ice` y de los enunciados de hitos. Cuando algo no queda respaldado por el código o por la documentación, lo marco explícitamente como **no especificado** o **no verificado**.

La conclusión más importante para la defensa oral es esta: **el núcleo funcional está bien separado**, pero no todo el código tiene el mismo grado de solidez arquitectónica. `media_server.py` concentra catálogo, playlists, sesiones autenticadas y búsqueda; `media_render.py` concentra el estado de reproducción y delega el audio real a `gst_player.py`; `media_control.py` hace de cliente de demostración y además aloja callbacks; `media_directory.py` resuelve inventario de objetos activos; y `gst_player.py` aporta la base local concurrente sobre la que se apoya todo el render. Esa arquitectura encaja bien con `spotifice_v3.ice`, donde `MediaServer` hereda `MusicLibrary`, `PlaylistManager`, `AuthManager` y `MediaFinder`, `MediaRender` hereda `PlaybackController`, `ContentManager` y `RenderConnectivity`, y `MediaDirectory` hereda `AnnounceListener` y `Directory` (`spotifice_v3.ice:67-150`).

También hay **tres riesgos de defensa** que conviene tener muy claros. El primero: `media_render.py` conserva una rama de compatibilidad sin `stream_manager`, pero el contrato final `v3` ya no expone `open_stream/get_audio_chunk` en `MediaServer`, así que esa rama no debe venderse como camino principal del proyecto final (`media_render.py:209-212, 238-240`; `spotifice_v3.ice:94, 108-133`). El segundo: `media_control.py` **demuestra** directorio y finder, pero la reproducción real sigue yendo por proxies estáticos configurados en `control.config` o `control_icestorm.config`, no por descubrimiento dinámico integrado (`media_control.py:214-235`; `control.config:1-4`; `control_icestorm.config:1-7`). El tercero: `media_server.py` y `media_render.py` tienen muy poca sincronización explícita sobre estado mutable; en laboratorio puede ser suficiente, pero en defensa conviene reconocerlo como simplificación controlada (`media_server.py:119-123`; `media_render.py:24-32`; `media_directory.py:34-37` sí usa `Lock`).

Si tu objetivo es evitar penalizaciones, lo que más debes dominar de esta fase es: el flujo **authenticate → bind_media_server → load_playlist/load_track → play → open_stream/get_audio_chunk**, la diferencia exacta entre **RPC Ice**, **callbacks Ice**, **pub/sub con IceStorm** y **llamadas locales**, y el porqué de cada estado guardado en servidor y render.

## media_server.py

### Explicación sencilla

`media_server.py` es el “lado catálogo + autenticación + sesiones + búsqueda” del proyecto. No reproduce audio. Lo que hace es:

- cargar las pistas del directorio `media`,
- cargar playlists desde `playlists`,
- cargar usuarios desde `users.json`,
- contestar consultas públicas de biblioteca y playlists,
- autenticar renders y crear un `SecureStreamManager` por sesión,
- responder a búsquedas del Hito 3,
- y, si hay IceStorm, suscribirse al `FinderTopic` y anunciarse en `DiscoveryTopic`.

La idea oral más importante aquí es: **el servidor no envía música al cliente de control**. El control solo obtiene proxies. El flujo de audio acaba yendo del render al `SecureStreamManager`, y este delega localmente en el propio servidor para leer fichero y dar chunks.

### Explicación técnica

#### Qué clases contiene y qué papel tiene cada una

| Clase / elemento | Papel | Tipo de interacción dominante |
|---|---|---|
| `StreamedFile` | Envoltura local sobre un fichero MP3 abierto | **Local al proceso** |
| `SecureStreamManagerI` | Servant remoto por sesión autenticada; implementa `Session` + `SecureStreamManager` | **RPC Ice** hacia fuera; **local** hacia `MediaServerI` |
| `MediaServerI` | Servant principal del proceso; implementa `MediaServer` | **RPC Ice**, **callbacks Ice**, **pub/sub IceStorm** |
| `AnnouncerThread` | Hilo local que manda `server_up()` periódico | **Pub/sub IceStorm** desde hilo local |
| `main(ic)` | Arranque, adapter, identities, topics y cleanup | **Infraestructura/configuración** |

#### Estado importante

El estado real del servidor está en `MediaServerI.__init__()`:

```python
self.tracks = {}
self.playlists = {}
self.active_streams = {}
self.users = {}
self.active_sessions = {}
```

`media_server.py:119-123`

Esto es lo que debes saber defender:

- `tracks`: catálogo cargado en memoria.
- `playlists`: playlists filtradas y normalizadas al arrancar.
- `active_streams`: stream abierto por `render_id`.
- `users`: credenciales y metadatos.
- `active_sessions`: proxy de sesión activa por `render_id`.

No hay bloqueo explícito alrededor de esos diccionarios. Eso es una posible simplificación de laboratorio, no una garantía de concurrencia fuerte.

#### Flujo de ejecución al arrancar

El arranque real ocurre en `main(ic)`:

1. lee propiedades de `MediaServer.Content`, `MediaServer.Playlists`, `MediaServer.UsersFile`, `MediaServer.Identity`, `Discovery.TopicName`, `Finder.TopicName` y `Discovery.AnnounceIntervalSecs` (`media_server.py:539-556`);
2. crea `MediaServerAdapter` (`media_server.py:558`);
3. instancia `MediaServerI(...)`, que a su vez llama a `load_media()`, `load_playlists()` y `load_users()` (`media_server.py:113-126`);
4. registra el servant con la identity configurada (`media_server.py:565-567`);
5. guarda su propio proxy remoto con `set_server_proxy()` para poder usarlo después en callbacks de finder (`media_server.py:567-568`);
6. si hay IceStorm, se suscribe a `FinderTopic`, obtiene publisher de `DiscoveryTopic`, manda anuncio inicial y arranca `AnnouncerThread` (`media_server.py:578-608`);
7. activa el adapter y espera shutdown (`media_server.py:612-613`);
8. al cerrar, para el anunciador, manda `server_down()` y se desuscribe de `FinderTopic` (`media_server.py:616-635`).

#### Qué parte del Slice implementa

`MediaServerI` implementa `Spotifice.MediaServer`, que en `v3` hereda estas cuatro interfaces:

- `MusicLibrary` (`spotifice_v3.ice:28-31`)
- `PlaylistManager` (`spotifice_v3.ice:46-49`)
- `AuthManager` (`spotifice_v3.ice:76-80`)
- `MediaFinder` (`spotifice_v3.ice:88-94`)

Eso significa que **una misma instancia de servant** atiende consultas públicas, autenticación y búsquedas.

#### Métodos clave y clasificación exacta de llamadas

| Método / flujo | Tipo correcto |
|---|---|
| `load_media()`, `load_playlists()`, `load_users()` | **Local al proceso** |
| `get_all_tracks()`, `get_track_info()`, `get_all_playlists()`, `get_playlist()` | **RPC Ice** cuando se invocan a través del proxy |
| `authenticate(media_render, ...)` | **RPC Ice** |
| `authenticate()` → `media_render.ice_ping()` | **RPC Ice** al render |
| creación de `SecureStreamManagerI` y `adapter.add(...)` | **Local al proceso** + **infraestructura Ice** |
| `SecureStreamManagerI.open_stream()/get_audio_chunk()/close_stream()` | **RPC Ice** desde el render |
| `SecureStreamManagerI` → `MediaServerI.open_stream_secure()/...` | **Local al proceso** |
| `find_track()` y `find_playlist()` recibidos por topic | **pub/sub (IceStorm)** en la recepción |
| `listener.track_found(...)`, `listener.playlist_found(...)` | **callback RPC Ice** |
| `announce_publisher.server_up()/server_down()` | **pub/sub (IceStorm)** |
| `get_topic_manager()` / `get_or_create_topic()` | **infraestructura/configuración** |

#### Función crítica explicada línea a línea

La función más importante del fichero es `authenticate()`:

```python
render_proxy = media_render.ice_timeout(500)
render_proxy.ice_ping()
render_id = media_render.ice_getIdentity()
str_render_id = id2str(render_id)
if str_render_id in self.active_sessions:
```

`media_server.py:374-383`

Línea a línea:

- `ice_timeout(500)`: crea un proxy con timeout corto para validar reachability.
- `ice_ping()`: **[RPC Ice]** para verificar que el `MediaRender` existe y responde.
- `ice_getIdentity()`: obtiene la identity remota del render.
- `id2str(render_id)`: normaliza identity a string para usarla como clave interna.
- `if ... in self.active_sessions`: implementa la regla “una sesión activa por render”.

El bloque de reutilización y alta nueva es todavía más importante:

```python
if existing_user_info.username == username:
    if username in self.users:
        user_data = self.users[username]
        if self.verify_password(password, user_data['salt'], user_data['digest']):
            return existing_session
```

`media_server.py:389-395`

Esto significa:

- si el render ya tiene sesión,
- y el usuario es el mismo,
- y la contraseña vuelve a validar,
- entonces se **reutiliza** la sesión existente.

El alta nueva acaba aquí:

```python
stream_manager_proxy = self.adapter.add(
    stream_manager_servant, stream_manager_identity)
self.active_sessions[str_render_id] = Spotifice.SecureStreamManagerPrx.uncheckedCast(
    stream_manager_proxy)
return self.active_sessions[str_render_id]
```

`media_server.py:432-441`

Esto es una **factoría de objetos remotos** en sentido clásico de SSDD: crea un servant nuevo, lo publica en el adapter, lo convierte en proxy y lo devuelve.

#### Hilos, callbacks y sincronización

- `AnnouncerThread` es un hilo local daemon que periódicamente hace `server_up()` al topic (`media_server.py:514-536`).
- Los métodos `find_track()` y `find_playlist()` responden mediante callback al listener del cliente (`media_server.py:445-470`).
- `MediaServerI` **no usa locks** para `active_streams` ni `active_sessions`.
- `SecureStreamManagerI.close()` destruye su propio servant con `adapter.remove(current.id)` (`media_server.py:85-91`), lo cual es correcto como patrón, pero exige que la invocación sea realmente remota y que `current` exista.

#### Puntos delicados

1. **`load_media()` no comprueba si el directorio existe** antes de iterar (`media_server.py:136-143`). Si falta `media/`, el servicio puede fallar al arrancar; y el `Makefile` confirma que ese directorio se prepara con `make` (`Makefile:1-8`).
2. **Hay métodos legacy de streaming** (`open_stream`, `close_stream`, `get_audio_chunk`) en la clase Python (`media_server.py:257-293`), pero el `MediaServer` de `v3` ya no hereda `StreamManager` (`spotifice_v3.ice:64-65, 94`).
3. **No hay sincronización explícita** sobre `active_streams` y `active_sessions`.
4. **Se capturan excepciones genéricas** en varios puntos de reachability y cleanup (`media_server.py:376-377, 456-457, 627-635`), lo que simplifica el código pero empeora el diagnóstico fino.
5. **MD5+salt** no es una elección moderna de seguridad, pero aquí sigue el enunciado exacto del Hito 2 (`doc/EnunciadoHito2/Hito2.md:123-150`).

#### Contraste entre enunciado y código

| Qué pide el enunciado | Qué hace el código | Posible riesgo en defensa | Cómo lo defendería |
|---|---|---|---|
| El servidor debe cargar playlists y **omitir pistas inexistentes** (`doc/EnunciadoHito1/Hito1.md:81-88`) | Filtra `track_ids` contra `self.tracks` antes de construir la playlist (`media_server.py:162-177`) | Bajo | “Cumplo exactamente el requisito y además lo hago al arrancar, no bajo demanda.” |
| El Hito 2 reemplaza `StreamManager` por `SecureStreamManager` y `MediaServer` deja de exponer streaming abierto (`doc/EnunciadoHito2/Hito2.md:3-8, 62-68`) | La clase conserva métodos antiguos `open_stream/get_audio_chunk` (`media_server.py:257-293`) aunque `MediaServer` v3 ya no los publica (`spotifice_v3.ice:94`) | Alto si dices que el proyecto final sigue ofreciendo ambos caminos remotamente | “El contrato final defendible es el autenticado. Los métodos antiguos quedan como compatibilidad residual en la clase Python, no como API remota principal de `MediaServerPrx`.” |
| `authenticate()` debe actuar como factoría de objetos remotos (`doc/EnunciadoHito2/Hito2.md:62-68`) | Crea `SecureStreamManagerI`, lo registra en el adapter y devuelve un proxy (`media_server.py:424-441`) | Bajo | “La factoría está implementada de forma literal.” |
| Hito 3: el server debe implementar `MediaFinder` y suscribirse a `FinderTopic` (`doc/EnunciadoHito3/Hito3.md:7-13`) | Implementa `find_track/find_playlist` y se suscribe al topic (`media_server.py:445-475, 580-589`) | Bajo | “La petición entra por topic y la respuesta sale por callback Ice.” |
| Sin IceStorm, las funciones Hito 3 se deshabilitan y el sistema sigue (`doc/EnunciadoHito3/Documentacion_Hito3.md:218-220`) | Si no hay TopicManager, emite warning y sigue arrancando (`media_server.py:578-610`) | Bajo | “Hay degradación controlada.” |

### Evidencia en código

**Carga de playlists filtrando pistas inexistentes**

```python
valid_track_ids = [
    track_id for track_id in data.get('track_ids', [])
    if track_id in self.tracks
]
```

`media_server.py:163-166`

**Verificación de contraseña según Hito 2**

```python
calc_digest = hashlib.md5((password + salt).encode("utf-8")).hexdigest()
return secrets.compare_digest(calc_digest, digest)
```

`media_server.py:210-211`

**Respuesta de finder por callback directo, no por topic**

```python
if track_id in self.tracks:
    track_info = self.tracks[track_id]
    listener.track_found(track_info, self.server_proxy)
```

`media_server.py:450-455`

**Alta dinámica de un objeto remoto de sesión**

```python
stream_manager_proxy = self.adapter.add(
    stream_manager_servant, stream_manager_identity)
return self.active_sessions[str_render_id]
```

`media_server.py:432-441`

### Relación con teoría de Sistemas Distribuidos

`media_server.py` es donde mejor se ve la teoría:

- **servant remoto**: `MediaServerI`, `SecureStreamManagerI`;
- **adapter + identity**: publicación de ambos objetos (`media_server.py:558-568, 430-433`);
- **proxy**: `MediaServerPrx`, `SecureStreamManagerPrx`;
- **factoría remota**: `authenticate()`;
- **estado distribuido**: sesiones, streams y catálogo;
- **callback**: `MediaFinderListener`;
- **pub/sub**: `FinderTopic` y `DiscoveryTopic`.

Lo más defendible aquí es que el servidor no es “solo un repositorio de canciones”, sino un nodo con responsabilidades de sesión, lookup y descubrimiento.

### Posibles preguntas de defensa

- ¿Por qué `authenticate()` recibe un `MediaRender*` y no solo usuario/contraseña?
- ¿Dónde queda asociada exactamente la sesión?
- ¿Por qué devuelves la misma sesión si el mismo render vuelve a autenticarse con las mismas credenciales?
- ¿Cómo justificas usar MD5?
- ¿El servidor final sigue implementando `StreamManager` o no?
- ¿Qué pasa si el listener de búsqueda no responde?
- ¿Qué pasa si falta el directorio `media/`?
- ¿Cómo se anuncia el servidor en Hito 3?

### Respuestas modelo

**¿Por qué `authenticate()` recibe el render?**  
Porque la sesión queda ligada a un `MediaRender` concreto. El Hito 2 elimina la necesidad de pasar `media_render_id` en cada operación del stream precisamente porque esa identidad queda encapsulada en el `SecureStreamManager` de sesión (`doc/EnunciadoHito2/Hito2.md:3-8, 62-68`; `media_server.py:52-57, 358-441`).

**¿Dónde queda asociada la sesión?**  
En `active_sessions`, indexada por `render_id` serializado (`media_server.py:123, 379-383, 436-441`).

**¿Por qué reutilizas sesión?**  
Porque el propio código implementa el caso “mismo render, mismo usuario, mismas credenciales” como reutilización, evitando duplicar objetos remotos y manteniendo unicidad por render (`media_server.py:382-399`).

**¿El servidor final expone streaming abierto?**  
No como contrato final de `v3`. La clase Python conserva métodos legacy, pero el `MediaServer` definido en `spotifice_v3.ice` no hereda `StreamManager`; el camino defendible es el autenticado con `SecureStreamManager` (`spotifice_v3.ice:64-65, 94`).

### Mini test

1. **¿Qué objeto remoto crea `authenticate()`?**  
   `SecureStreamManager`.

2. **¿Qué diccionario guarda las sesiones activas?**  
   `active_sessions`.

3. **¿El callback de finder vuelve por IceStorm?**  
   No. La petición entra por IceStorm, pero la respuesta vuelve por **RPC Ice directa** al listener.

4. **¿Dónde se filtran las pistas inexistentes de una playlist?**  
   En `load_playlists()`.

5. **¿Qué tienes que reconocer como mejora futura?**  
   Mayor sincronización sobre `active_sessions/active_streams` y retirada de ramas legacy no contractuales.

## media_render.py

### Explicación sencilla

`media_render.py` es el proceso que **mantiene el estado del reproductor** y que convierte órdenes remotas en reproducción local real. Es el sitio donde más conviene que tengas claras las diferencias entre lo remoto y lo local:

- remoto: hablar con `MediaServer` y `SecureStreamManager`,
- local: hablar con `GstPlayer`,
- pub/sub: anunciar presencia en `DiscoveryTopic`.

A nivel oral, la frase clave es: **el render no almacena el catálogo; solo guarda el estado de reproducción y consume localmente el stream**.

### Explicación técnica

#### Estado importante

El constructor define el estado entero del render:

```python
self.server = None
self.stream_manager = None
self.current_track = None
self.current_playlist = None
self.current_playlist_index = -1
self.repeat = False
self.history = []
```

`media_render.py:25-31`

Esto se traduce en:

- referencia al servidor remoto,
- referencia a la sesión de streaming remoto,
- pista actual,
- playlist actual,
- índice dentro de la playlist,
- modo repeat,
- histórico para `previous()`.

No hay `Lock`. Es una decisión simple, válida en laboratorio pero discutible si hubiera concurrencia real con varias llamadas simultáneas.

#### Flujo de arranque

1. en `__main__`, crea y arranca `GstPlayer` (`media_render.py:526-527`);
2. inicializa Ice y entra a `main(communicator, player)` (`media_render.py:529-530`);
3. lee `MediaRender.Identity`, `Discovery.TopicName` y `Discovery.AnnounceIntervalSecs` (`media_render.py:458-463`);
4. crea `MediaRenderI(player)` (`media_render.py:465`);
5. crea `MediaRenderAdapter` y registra el servant con la identity configurada (`media_render.py:467-472`);
6. si hay IceStorm, obtiene publisher de `DiscoveryTopic`, manda `server_up()` inicial y arranca `AnnouncerThread` (`media_render.py:479-497`);
7. activa adapter y espera shutdown (`media_render.py:501-502`);
8. al cerrar, para el hilo, manda `server_down()` y finalmente hace `player.shutdown()` en el `finally` del `__main__` (`media_render.py:504-519, 533-534`).

#### Métodos por responsabilidad

| Bloque | Métodos | Tipo dominante |
|---|---|---|
| Conectividad | `bind_media_server`, `unbind_media_server` | **RPC Ice** entrante y estado local |
| Contenido | `load_track`, `get_current_track`, `load_playlist` | **RPC Ice** + **RPC Ice** saliente a `MediaServer` |
| Reproducción | `play`, `stop`, `pause`, `get_status`, `next`, `previous`, `set_repeat` | mezcla de **RPC Ice** + **local** a `GstPlayer` |
| Utilidades | `keep_playing_state`, `ensure_server_bound` | **Local al proceso** |
| Hito 3 | `AnnouncerThread`, topic helpers | **pub/sub (IceStorm)** |

#### Tipos de llamada importantes

| Llamada | Tipo correcto |
|---|---|
| `bind_media_server(server, stream_manager)` | **RPC Ice** |
| `self.server.get_track_info(...)` / `get_playlist(...)` | **RPC Ice** |
| `self.stream_manager.open_stream(...)` / `get_audio_chunk(...)` / `close_stream()` | **RPC Ice** |
| `self.server.open_stream(...)` / `get_audio_chunk(...)` en rama legacy | **RPC Ice**, pero no respaldada por contrato v3 principal |
| `self.player.configure(...)`, `pause()`, `resume()`, `stop()` | **Local al proceso** |
| `announce_publisher.server_up()` / `server_down()` | **pub/sub (IceStorm)** |
| `track_exhausted_hook()` al avanzar pista | **Local en hilo auxiliar** |

#### Función crítica explicada línea a línea

La función más crítica es `play()`:

```python
if self.player.is_playing() and self.player.get_state() == 'PAUSED':
    self.player.resume()
    return
```

`media_render.py:197-200`

Esto implementa la semántica del Hito 1: si está pausado, `play()` reanuda, no reinicia.

Luego viene el núcleo del streaming:

```python
if self.stream_manager:
    return self.stream_manager.get_audio_chunk(chunk_size)
else:
    return self.server.get_audio_chunk(current.id, chunk_size)
```

`media_render.py:209-212`

Lectura exacta:

- con sesión autenticada: **[RPC Ice]** al `SecureStreamManager`;
- sin sesión: **[RPC Ice]** al viejo flujo directo contra servidor;
- esa segunda rama es la que debes defender como compatibilidad residual, no como arquitectura final.

Y la apertura del stream:

```python
if self.stream_manager:
    self.stream_manager.open_stream(self.current_track.id)
else:
    self.server.open_stream(self.current_track.id, current.id)
```

`media_render.py:237-240`

Después, el render ya no “tira” del audio él mismo; se limita a configurar el `GstPlayer` local con hooks:

```python
self.player.configure(get_chunk_hook, track_exhausted_hook)
if not self.player.confirm_play_starts():
    raise Spotifice.PlayerError(reason="Failed to confirm playback")
```

`media_render.py:245-247`

#### Hilos, callbacks y sincronización

Aquí hay que ser especialmente fino en la defensa:

- `GstPlayer` corre en su propio hilo (`media_render.py:526-527`; `gst_player.py:34-67`).
- `play()` le pasa dos callbacks locales:
  - `get_chunk_hook()`, que a su vez invoca **RPC Ice** al stream manager (`media_render.py:206-217`);
  - `track_exhausted_hook()`, que llama a `self.next(current)` si hay playlist (`media_render.py:218-228`).
- `GstPlayer` lanza `track_exhausted_hook` en un hilo separado cuando recibe `Cmd.EXHAUSTED` (`gst_player.py:63-64`).

Eso implica un detalle importante: **el cambio automático de pista ocurre desde un hilo local secundario y sin lock sobre el estado del render**. En laboratorio puede funcionar bien; en defensa conviene reconocer que no es diseño para alta concurrencia dura.

#### Puntos delicados

1. `bind_media_server()` acepta `stream_manager=None` (`media_render.py:47-61`), pero la firma Slice v3 exige `SecureStreamManager*` (`spotifice_v3.ice:108-112`).
2. La rama legacy sin `stream_manager` invoca métodos en `self.server` que ya no forman parte del contrato remoto principal de `MediaServer` v3 (`media_render.py:209-212, 238-240`; `spotifice_v3.ice:94`).
3. `play()` empieza con `assert current, "remote invocation required"` (`media_render.py:189`): está pensado para invocación remota real.
4. No hay locks sobre `history`, `current_track`, `current_playlist_index`, etc.
5. `stop()` cierra el stream antes de confirmar del todo la parada del player; si luego `player.stop()` falla, puede quedar una inconsistencia menor entre stream cerrado y estado local (`media_render.py:253-265`).

#### Contraste entre enunciado y código

| Qué pide el enunciado | Qué hace el código | Posible riesgo en defensa | Cómo lo defendería |
|---|---|---|---|
| `bind_media_server()` debe recibir `MediaServer*` y `SecureStreamManager*` en Hito 2/3 (`doc/EnunciadoHito2/Hito2.md:65-68`; `spotifice_v3.ice:108-112`) | Firma Python acepta `stream_manager=None` (`media_render.py:47`) | Medio | “El contrato remoto exige el parámetro; el `None` es tolerancia interna/compatibilidad, no el camino principal del proyecto final.” |
| `load_playlist()` carga la primera pista pero **no reproduce automáticamente** (`doc/EnunciadoHito1/Hito1.md:83-88`) | Carga playlist, pone índice 0 y obtiene `get_track_info()`, sin llamar a `play()` (`media_render.py:105-138`) | Bajo | “Cumple exactamente la semántica pedida.” |
| `next()/previous()/load_track()` deben preservar estado playing/stopped (`doc/EnunciadoHito1/Hito1.md:83-88`) | Usa `keep_playing_state()` para reconstruir playing/paused tras el cambio (`media_render.py:149-180, 336-343, 367-379`) | Bajo | “Está implementado explícitamente con un context manager.” |
| `stop()` debe reiniciar la pista actual, pero no la posición de la playlist (`doc/EnunciadoHito1/Hito1.md:87-88`) | No borra `current_track` ni `current_playlist_index`; solo cierra stream y para el player (`media_render.py:249-266`) | Bajo | “La pista sigue cargada y la posición de playlist se conserva.” |
| Streaming final autenticado vía `SecureStreamManager` (`doc/EnunciadoHito2/Hito2.md:3-8`) | Rama principal usa `stream_manager`, pero queda rama legacy | Alto | “La ruta contractual que defiendo es la autenticada; la otra es compatibilidad residual.” |

### Evidencia en código

**Binding con verificación de reachability**

```python
proxy = media_server.ice_timeout(500)
proxy.ice_ping()
self.server = media_server
self.stream_manager = stream_manager
```

`media_render.py:55-61`

**Carga de playlist sin autoplay**

```python
self.current_playlist = playlist
self.current_playlist_index = 0
first_track_id = playlist.track_ids[0]
self.current_track = self.server.get_track_info(first_track_id)
```

`media_render.py:127-135`

**Streaming autenticado preferente**

```python
if self.stream_manager:
    self.stream_manager.open_stream(self.current_track.id)
else:
    self.server.open_stream(self.current_track.id, current.id)
```

`media_render.py:237-240`

**Autoavance de playlist al agotarse la pista**

```python
if self.current_playlist:
    try:
        self.next(current)
```

`media_render.py:223-225`

### Relación con teoría de Sistemas Distribuidos

`media_render.py` encarna muy bien la idea de **fachada remota sobre recurso local**:

- el objeto remoto visible es `MediaRender`,
- el recurso local real es `GstPlayer`,
- el stream remoto se desacopla mediante `SecureStreamManager`,
- el estado de reproducción es **estado distribuido localizado en el render**, no en el cliente.

Además, `keep_playing_state()` es una forma práctica de mantener semántica observable coherente pese a cambios internos de pista.

### Posibles preguntas de defensa

- ¿Dónde está realmente el estado de reproducción?
- ¿Por qué `play()` no le pide chunks al cliente de control?
- ¿Cómo implementas `pause()` y la reanudación?
- ¿Cómo mantienes `previous()`?
- ¿`stop()` borra la playlist?
- ¿Qué pasa si termina una pista dentro de una playlist?
- ¿Por qué aceptas `stream_manager=None`?
- ¿Qué parte de este fichero depende de IceStorm?

### Respuestas modelo

**¿Dónde está el estado de reproducción?**  
En `MediaRenderI`: pista actual, playlist actual, índice, repeat e historial (`media_render.py:24-32`).

**¿Cómo reanudas al hacer `play()` si estaba pausado?**  
Primero compruebo si el player local está en `PAUSED`; si lo está, hago `resume()` y retorno, sin reiniciar el stream (`media_render.py:197-200`).

**¿Qué pasa al agotarse una pista?**  
`GstPlayer` dispara `track_exhausted_hook()`. Si hay playlist, el render invoca `next(current)` y carga automáticamente la siguiente pista (`media_render.py:218-228`; `gst_player.py:59-64`).

**¿Por qué existe `stream_manager=None`?**  
Como tolerancia interna o compatibilidad residual. Pero la defensa correcta del proyecto final es con `SecureStreamManager`, porque eso es lo que pide el contrato `v3`.

### Mini test

1. **¿Qué variables hacen falta para soportar `previous()`?**  
   `history` y, cuando aplica, `current_playlist_index`.

2. **¿`load_playlist()` reproduce automáticamente?**  
   No.

3. **¿Quién tira de `get_audio_chunk()` durante la reproducción?**  
   El callback local `get_chunk_hook()` del render, que invoca al `SecureStreamManager`.

4. **¿Qué llamada es local y cuál remota aquí: `self.player.pause()` frente a `self.server.get_track_info()`?**  
   `self.player.pause()` es local; `self.server.get_track_info()` es **RPC Ice**.

5. **¿Qué mejora futura clara hay aquí?**  
   Añadir sincronización explícita sobre el estado del render y eliminar la rama legacy no contractual.

## media_control.py

### Explicación sencilla

`media_control.py` no es un “servidor” del sistema en sentido de negocio. Es el **cliente de demostración**. Su papel es:

- obtener proxies de servidor y render,
- autenticar,
- vincular render con servidor y sesión,
- lanzar órdenes de reproducción,
- y, en el Hito 3, alojar un listener para recibir resultados de búsqueda.

En una defensa, conviene decirlo así: **MediaControl es cliente y, solo para callbacks, también se comporta como pequeño servidor** porque abre un adapter y publica un `MediaFinderListener`.

### Explicación técnica

#### Qué contiene

| Elemento | Papel | Tipo dominante |
|---|---|---|
| `get_proxy()` | Construcción robusta de proxies directos desde propiedades | **Infraestructura** + **RPC Ice** para ping/cast |
| `MediaFinderListenerI` | Callback servant del cliente | **RPC Ice** entrante |
| `demo_directory()` | Demostración de `MediaDirectory` | **RPC Ice** |
| `demo_finder()` | Demostración de `FinderTopic` + callbacks | **pub/sub** + **callback RPC Ice** |
| `main(ic)` | Orquesta demo Hito 3 y reproducción Hitos 1/2 | mezcla de **RPC Ice**, **pub/sub**, **infraestructura** |

#### Flujo de arranque

1. crea `MediaControlAdapter` para poder recibir callbacks (`media_control.py:210-212`);
2. ejecuta `demo_directory()` (`media_control.py:214-215`);
3. ejecuta `demo_finder()` (`media_control.py:216`);
4. obtiene `MediaServerPrx` y `MediaRenderPrx` desde propiedades estáticas (`media_control.py:222-223`);
5. llama a `server.authenticate(render, 'user', 'secret')` (`media_control.py:228`);
6. llama a `render.bind_media_server(server, stream_manager)` (`media_control.py:235`);
7. consulta playlists, carga la primera y manda órdenes `play`, `pause`, `play`, `next`, `previous`, `set_repeat`, `stop` (`media_control.py:238-309`);
8. consulta `stream_manager.get_user_info()` y cierra sesión con `stream_manager.close()` (`media_control.py:293-309`).

#### Lo más importante: qué sí usa descubrimiento y qué no

`demo_directory()` y `demo_finder()` existen y funcionan como demo de Hito 3, pero **no reconducen el flujo principal de reproducción**.

Esto se ve muy claro aquí:

```python
demo_directory(ic, properties)
demo_finder(ic, properties, adapter)
server = get_proxy(ic, 'MediaServer.Proxy', Spotifice.MediaServerPrx)
render = get_proxy(ic, 'MediaRender.Proxy', Spotifice.MediaRenderPrx)
```

`media_control.py:214-223`

Es decir:

- el Hito 3 se demuestra,
- pero la reproducción principal sigue usando proxies directos configurados,
- no el resultado del directorio ni del finder.

#### Clasificación precisa de llamadas

| Llamada | Tipo correcto |
|---|---|
| `ic.propertyToProxy(...)` / `ic.stringToProxy(...)` | **Infraestructura/configuración** |
| `proxy.ice_ping()` en `get_proxy()` | **RPC Ice** |
| `checkedCast()` sobre proxy externo | **RPC Ice / verificación de tipo** |
| `directory.get_media_servers()` / `get_media_renders()` | **RPC Ice** |
| `finder.find_track(...)`, `finder.find_playlist(...)` | **pub/sub (IceStorm)** |
| `track_found()` / `playlist_found()` recibidos en listener | **callback RPC Ice** |
| `server.authenticate(...)` | **RPC Ice** |
| `render.bind_media_server(...)`, `load_playlist(...)`, `play()`, etc. | **RPC Ice** |
| `print_status(render)` | **RPC Ice** sobre `render.get_status()` |

#### Función crítica explicada línea a línea

El núcleo Hito 3 es `demo_finder()`:

```python
finder_topic = get_or_create_topic(topic_manager, finder_topic_name)
finder_publisher = finder_topic.getPublisher()
finder = Spotifice.MediaFinderPrx.uncheckedCast(finder_publisher)
```

`media_control.py:166-168`

Eso significa:

- obtiene o crea el topic,
- pide el publisher del topic,
- lo recastea a `MediaFinderPrx`,
- y desde ahí publica búsquedas como si fuera un proxy normal, aunque realmente el destino es IceStorm.

El callback del cliente se registra así:

```python
listener_identity = ic.stringToIdentity(f"finder-listener-{uuid.uuid4()}")
listener_proxy = adapter.add(listener_servant, listener_identity)
listener = Spotifice.MediaFinderListenerPrx.uncheckedCast(listener_proxy)
```

`media_control.py:172-174`

Esto es importantísimo de explicar oralmente:

- el cliente abre un adapter,
- publica un servant callback,
- obtiene un proxy a ese callback,
- y lo pasa como parámetro remoto en `find_track()`.

#### Sincronización y hilos

Aquí la sincronización está mejor resuelta de lo que parece:

- `MediaFinderListenerI` usa `threading.Lock()` y `threading.Event()` (`media_control.py:54-59`);
- `track_found()` y `playlist_found()` añaden resultados protegidos por lock y hacen `event.set()` (`media_control.py:60-72`);
- `wait_for_results()` espera hasta 2 segundos (`media_control.py:74-76`);
- `reset()` limpia estado y borra el evento (`media_control.py:78-83`).

Aun así, hay una limitación importante: el patrón de demo espera **al menos un resultado**, no una recogida exhaustiva durante ventana configurable.

#### Puntos delicados

1. `demo_directory()` devuelve `servers[0]` y `renders[0]`, pero `main()` ignora ese resultado (`media_control.py:142, 214-223`).
2. `demo_finder()` muestra resultados, pero tampoco los integra en la reproducción real.
3. El cliente castea a `MediaDirectoryPrx`, no a `DirectoryPrx` (`media_control.py:125`); es funcional, pero más rico de lo necesario.
4. `get_proxy()` reintenta `ice_ping()` cinco veces, lo cual es buena tolerancia básica (`media_control.py:24-29`).
5. Si no hay `MediaDirectory.Proxy` o TopicManager, degrada limpiamente (`media_control.py:118-121, 157-160`).

#### Contraste entre enunciado y código

| Qué pide el enunciado | Qué hace el código | Posible riesgo en defensa | Cómo lo defendería |
|---|---|---|---|
| En Hito 3 los clientes pueden localizar recursos sin depender de config estática (`doc/EnunciadoHito3/Hito3.md:3-19`) | Hay demo de directorio y finder, pero el flujo de reproducción sigue usando `MediaServer.Proxy` y `MediaRender.Proxy` (`media_control.py:214-235`) | Alto si afirmas descubrimiento extremo a extremo | “El descubrimiento está implementado y demostrado, pero no se ha integrado todavía en el pipeline principal de reproducción.” |
| El cliente usa `Directory` para consultar inventario (`doc/EnunciadoHito3/Hito3.md:17-19`) | Usa `MediaDirectoryPrx.checkedCast(proxy)` (`media_control.py:125`) | Bajo | “Consumo métodos de `Directory`, aunque casteo al subtipo completo por comodidad.” |
| MediaControl implementa `MediaFinderListener` para respuestas asíncronas (`doc/EnunciadoHito3/Hito3.md:9-13`) | Implementa `MediaFinderListenerI` con lock/event y lo publica en adapter (`media_control.py:49-83, 170-174`) | Bajo | “Está implementado literalmente.” |
| El modelo admite múltiples respuestas de varios servidores (`doc/EnunciadoHito3/Hito3.md:13`) | El listener las puede acumular, pero la demo espera una ventana corta de 2 segundos (`media_control.py:74-76, 179-200`) | Medio | “La infraestructura soporta múltiples respuestas; la demo usa una ventana simple de recogida.” |

### Evidencia en código

**Construcción de proxy directo con verificación**

```python
proxy = ic.propertyToProxy(property)
proxy.ice_ping()
object = cls.checkedCast(proxy)
```

`media_control.py:22-31`

**Publicación de búsqueda al topic**

```python
finder_publisher = finder_topic.getPublisher()
finder = Spotifice.MediaFinderPrx.uncheckedCast(finder_publisher)
finder.find_track("Portal2-01-Science_is_Fun.mp3", listener)
```

`media_control.py:167-179`

**Callback servant local del cliente**

```python
listener_proxy = adapter.add(listener_servant, listener_identity)
listener = Spotifice.MediaFinderListenerPrx.uncheckedCast(listener_proxy)
```

`media_control.py:173-174`

**Pipeline principal aún estático**

```python
server = get_proxy(ic, 'MediaServer.Proxy', Spotifice.MediaServerPrx)
render = get_proxy(ic, 'MediaRender.Proxy', Spotifice.MediaRenderPrx)
stream_manager = server.authenticate(render, 'user', 'secret')
```

`media_control.py:222-228`

### Relación con teoría de Sistemas Distribuidos

Aquí se ve muy bien el patrón de **cliente que también aloja callbacks**. En teoría de middleware, esto rompe la intuición simplista de “servidor = el que escucha, cliente = el que solo llama”. En Spotifice:

- `MediaControl` es cliente para la reproducción,
- pero servidor de callbacks para `MediaFinderListener`,
- y publicador en el modelo pub/sub para `FinderTopic`.

También es donde mejor puedes explicar la diferencia entre **control plane** y **data plane**: el control viaja por `MediaControl`, pero los datos de audio no.

### Posibles preguntas de defensa

- ¿`MediaControl` es un objeto remoto del sistema?
- ¿Por qué necesita un adapter si es cliente?
- ¿Qué diferencia hay entre `FinderTopic` y `MediaFinderListener`?
- ¿La reproducción principal usa directorio/finder?
- ¿Por qué haces `checkedCast` y no `uncheckedCast` en los proxies estáticos?
- ¿Qué hace `get_proxy()` exactamente?
- ¿Cómo se sincroniza la recogida de resultados de búsqueda?
- ¿Qué se imprime y qué se usa realmente?

### Respuestas modelo

**¿`MediaControl` es un objeto remoto del sistema?**  
No como interfaz funcional principal del dominio. Es el cliente de demostración. Solo aloja un objeto remoto callback, `MediaFinderListenerI`, para recibir respuestas de búsqueda (`media_control.py:49-83, 210-212`).

**¿Por qué necesita adapter?**  
Porque para recibir callbacks el cliente debe exponer un servant remoto accesible por Ice (`media_control.py:210-212, 171-174`).

**¿La reproducción usa ya descubrimiento dinámico?**  
No en el flujo principal. El discovery y el finder están implementados y se demuestran, pero el binding real sigue por proxies directos leídos de configuración (`media_control.py:214-235`).

### Mini test

1. **¿Qué dos roles cumple `MediaControl`?**  
   Cliente de reproducción y host de callback listener.

2. **¿`finder.find_track()` es RPC directa o pub/sub?**  
   Pub/sub con IceStorm.

3. **¿`directory.get_media_servers()` es RPC o pub/sub?**  
   RPC Ice directa.

4. **¿Qué resultado de `demo_directory()` se usa después en `main()`?**  
   Ninguno; el resultado se ignora.

5. **¿Qué mejora futura clara puedes reconocer?**  
   Integrar directorio/finder en la selección real de `MediaServer` y `MediaRender`.

## media_directory.py

### Explicación sencilla

`media_directory.py` implementa el servicio de directorio del Hito 3. Su función es doble:

- escuchar anuncios de alta/baja por `DiscoveryTopic`,
- y devolver a los clientes la lista actual de `MediaServer` y `MediaRender` activos.

Dicho simple: **es un inventario vivo de proxies**, no un servidor de música ni de reproducción.

### Explicación técnica

#### Qué implementa

`MediaDirectoryI` hereda de `Spotifice.MediaDirectory`, y en `v3` eso combina:

- `AnnounceListener` (`spotifice_v3.ice:136-139`)
- `Directory` (`spotifice_v3.ice:145-148`)

Por tanto, un único servant cumple dos papeles:

- suscriptor de anuncios,
- servicio consultable por RPC.

#### Estado y sincronización

Aquí sí hay sincronización explícita:

```python
self._lock = threading.Lock()
self._media_servers = {}
self._media_renders = {}
```

`media_directory.py:33-37`

Eso ya es defendible como mejora respecto a server/render: el autor ha sido consciente de que aquí sí hay acceso concurrente plausible entre anuncios y consultas.

#### Flujo de arranque

1. lee `MediaDirectory.Identity` y `Discovery.TopicName` (`media_directory.py:166-169`);
2. crea `MediaDirectoryAdapter` (`media_directory.py:172`);
3. crea `MediaDirectoryI()` (`media_directory.py:175`);
4. lo registra con la identity pública del directorio (`media_directory.py:178-180`);
5. si hay TopicManager, obtiene/crea `DiscoveryTopic`, registra el mismo servant con otra identity aleatoria como suscriptor y hace `subscribeAndGetPublisher()` (`media_directory.py:187-200`);
6. activa adapter y espera shutdown (`media_directory.py:206-212`);
7. al cerrar, se desuscribe (`media_directory.py:214-220`).

El hecho fino de defensa es este: **el mismo servant se registra con dos identities distintas**, una pública para consultas y otra efímera como suscriptor del topic.

#### Cómo clasifica proxies anunciados

La parte más delicada del fichero es `server_up()`:

```python
identity = proxy.ice_getIdentity()
identity_str = id2str(identity)
media_server_prx = Spotifice.MediaServerPrx.checkedCast(proxy)
media_render_prx = Spotifice.MediaRenderPrx.checkedCast(proxy)
```

`media_directory.py:50-70`

Semánticamente:

- recibe un `Object* proxy` por anuncio,
- extrae su identity,
- intenta tiparlo primero como `MediaServerPrx`,
- si no, como `MediaRenderPrx`,
- y lo guarda en el diccionario adecuado.

#### Tipos de llamada

| Llamada | Tipo correcto |
|---|---|
| `server_up(proxy)` / `server_down(proxy)` entregados por topic | **pub/sub (IceStorm)** |
| `checkedCast(proxy)` dentro de `server_up()` | **verificación Ice** sobre el proxy recibido |
| `get_media_servers()` / `get_media_renders()` | **RPC Ice** |
| `subscribeAndGetPublisher(...)` / `unsubscribe(...)` | **Infraestructura IceStorm** |
| acceso a diccionarios bajo lock | **Local al proceso** |

#### Puntos delicados

1. No hay política de expiración temporal de entradas. El directorio depende de `server_up/server_down`; no implementa timeout de stale entries.
2. `directory.config` parece incoherente con la configuración real de IceStorm: apunta a `IceStorm.TopicManager:tcp -p 10000` en lugar de `10010` (`directory.config:3`; `icestorm.config:1`).
3. El directorio puede arrancar sin IceStorm, pero entonces solo sirve como directorio manual, sin autoactualización (`media_directory.py:203-205`).
4. `server_up()` captura `Ice.Exception` y sigue; es razonable para robustez de anuncio, pero tapa detalle fino del porqué exacto del fallo (`media_directory.py:64-77`).

#### Contraste entre enunciado y código

| Qué pide el enunciado | Qué hace el código | Posible riesgo en defensa | Cómo lo defendería |
|---|---|---|---|
| Nuevo programa obligatorio `media_directory.py` (`doc/EnunciadoHito3/Hito3.md:21`) | Existe y concentra `AnnounceListener` + `Directory` (`media_directory.py:1-9, 27`) | Bajo | “Cumplido de forma literal.” |
| El directorio se alimenta por `DiscoveryTopic` (`doc/EnunciadoHito3/Hito3.md:17-19`) | Se suscribe al topic si hay TopicManager (`media_directory.py:186-200`) | Bajo | “Funciona como enunciado; sin TopicManager se degrada.” |
| El cliente accede mediante `Directory` (`doc/EnunciadoHito3/Hito3.md:17-19`) | El servant implementa `MediaDirectory`, que hereda `Directory` (`spotifice_v3.ice:145-150`) | Bajo | “La interfaz mínima sigue estando ahí.” |
| Inventario de objetos activos actualizado | Actualiza al recibir `server_up/server_down`, pero no tiene expiración por timeout | Medio si preguntan por caídas bruscas sin `server_down()` | “La versión actual se apoya en anuncios y bajas explícitas; una mejora futura sería introducir expiración temporal.” |

### Evidencia en código

**Protección con lock**

```python
self._lock = threading.Lock()
self._media_servers = {}
self._media_renders = {}
```

`media_directory.py:34-37`

**Clasificación del proxy recibido**

```python
media_server_prx = Spotifice.MediaServerPrx.checkedCast(proxy)
media_render_prx = Spotifice.MediaRenderPrx.checkedCast(proxy)
```

`media_directory.py:57-70`

**Suscripción al topic de descubrimiento**

```python
subscriber_identity = ic.stringToIdentity(f"directory-subscriber-{uuid.uuid4()}")
subscriber_proxy = adapter.add(directory_servant, subscriber_identity)
discovery_topic.subscribeAndGetPublisher(qos, subscriber_proxy)
```

`media_directory.py:193-200`

### Relación con teoría de Sistemas Distribuidos

`media_directory.py` es el componente que más se parece a un **servicio de descubrimiento**. No llega a ser un naming service completo como IceGrid, pero sí implementa un inventario consultable de proxies activos. Además, mezcla dos patrones:

- **pub/sub** para recibir cambios,
- **RPC** para servir consultas.

Eso es muy defendible: desacopla productores de presencia y consumidores de inventario.

### Posibles preguntas de defensa

- ¿Cómo distingue el directorio entre server y render si recibe un `Object*`?
- ¿Qué pasa si un proceso muere sin mandar `server_down()`?
- ¿Por qué usas el mismo servant con dos identities?
- ¿El directorio depende obligatoriamente de IceStorm?
- ¿Dónde está la sincronización en este fichero?
- ¿Qué devuelve exactamente `get_media_servers()`?
- ¿Qué tipo de proxy guarda el directorio?
- ¿Esto sustituye a IceGrid?

### Respuestas modelo

**¿Cómo distingue server de render?**  
Por `checkedCast()` sobre el proxy recibido: primero intenta `MediaServerPrx` y si no funciona intenta `MediaRenderPrx` (`media_directory.py:57-70`).

**¿Qué pasa si un nodo cae sin `server_down()`?**  
Con esta implementación, la entrada puede quedarse hasta que se reciba una nueva información. Es una limitación real; una mejora razonable sería una expiración basada en timestamp de último anuncio.

**¿Esto sustituye a IceGrid?**  
No. Es un directorio de aplicación para el laboratorio, no un framework completo de despliegue, localización y activación.

### Mini test

1. **¿Qué dos diccionarios mantiene `MediaDirectoryI`?**  
   `_media_servers` y `_media_renders`.

2. **¿`server_up()` llega por RPC directa o por topic?**  
   Por **pub/sub (IceStorm)**.

3. **¿Qué protege el `Lock`?**  
   Las actualizaciones y lecturas de los diccionarios de inventario.

4. **¿Qué devuelve `get_media_servers()`?**  
   Una lista de proxies `MediaServerPrx`.

5. **¿Qué limitación clara debes reconocer?**  
   No hay expiración de entradas stale por timeout.

## gst_player.py y try_player.py

### gst_player.py

#### Explicación sencilla

`gst_player.py` es el motor local de reproducción. No sabe nada de Ice, de playlists ni de usuarios. Solo sabe:

- arrancar un pipeline GStreamer,
- pedir bytes cuando los necesita,
- pausar, reanudar, parar y cerrarse,
- y avisar cuando la pista se agota.

Es la base local sobre la que se apoya `media_render.py`.

#### Explicación técnica

##### Estructura

| Elemento | Papel |
|---|---|
| `Cmd` | Pequeño protocolo interno de comandos |
| `GstPlayer(threading.Thread)` | Hilo trabajador del reproductor |
| `command_queue` | Cola de órdenes |
| `play_confirmed_e`, `stop_confirmed_e` | Sincronización de arranque/parada |
| `get_chunk_hook` | Callback que aporta audio |
| `track_exhausted_hook` | Callback al agotar la pista |

##### Flujo de ejecución

1. se importa `gi`, se fija la versión y se inicializa `Gst` (`gst_player.py:9-17`);
2. al crear `GstPlayer`, se inicializan cola, eventos y hooks (`gst_player.py:39-50`);
3. el hilo `run()` espera comandos en `command_queue` (`gst_player.py:52-67`);
4. `configure(...)` guarda hooks y mete `Cmd.CONFIGURED` (`gst_player.py:121-126`);
5. `activate_stream()` crea pipeline `appsrc ! decodebin ! ... ! autoaudiosink` y lo pone a `PLAYING` (`gst_player.py:68-82`);
6. GStreamer llama a `on_need_data()` y ahí se llama al `get_chunk_hook` que ha proporcionado `media_render.py` (`gst_player.py:96-108`);
7. si no llegan más bytes, emite `end-of-stream` y mete `Cmd.EXHAUSTED` (`gst_player.py:100-104`);
8. `run()` recibe `EXHAUSTED`, desactiva stream y lanza `track_exhausted_hook` en un hilo nuevo (`gst_player.py:59-64`);
9. `shutdown()` mete `SHUTDOWN` y hace `join()` (`gst_player.py:161-167`).

##### Tipos de llamada

Todo en este fichero es **local al proceso**. No hay RPC Ice ni IceStorm.

Lo único distribuido indirectamente es que `get_chunk_hook` puede contener lógica que, en `media_render.py`, acabe llamando a un proxy Ice. Pero en `gst_player.py` eso se ve solo como un callback Python.

##### Fragmento crítico

```python
chunk_size = length if length > 0 else self.CHUNK_SIZE
if not (chunk := self.get_chunk_hook(chunk_size)):
    src.emit('end-of-stream')
    self.command_queue.put(Cmd.EXHAUSTED)
    return
```

`gst_player.py:99-104`

Línea a línea:

- decide cuántos bytes pedir;
- invoca el callback del render;
- si no recibe bytes, avisa a GStreamer de fin de stream;
- publica un comando interno para disparar la lógica de pista agotada.

##### Puntos delicados

1. `pause()` y `resume()` usan `assert self.is_playing()` (`gst_player.py:136-142`), no excepciones de dominio.
2. `play_confirmed_e` y `stop_confirmed_e` son correctos para sincronización básica, pero no equivalen a verificación exhaustiva del estado real del pipeline.
3. `track_exhausted_hook` se lanza en un hilo ad hoc (`gst_player.py:63-64`), sin espera posterior.
4. Si el callback tarda mucho o bloquea, `on_need_data()` puede resentir la fluidez.

#### Evidencia en código

**Pipeline de GStreamer**

```python
PIPELINE = 'appsrc name=src ! decodebin ! audioconvert ! audioresample ! autoaudiosink'
```

`gst_player.py:36`

**Consumo de datos vía callback**

```python
if not (chunk := self.get_chunk_hook(chunk_size)):
    src.emit('end-of-stream')
    self.command_queue.put(Cmd.EXHAUSTED)
```

`gst_player.py:100-103`

#### Relación con teoría de Sistemas Distribuidos

Aunque no es distribuido en sí, `gst_player.py` es importante porque implementa la **capa local del nodo render**. Es justo el tipo de pieza que, en una arquitectura distribuida, conviene desacoplar del middleware. Ice resuelve invocación y proxy; GStreamer resuelve audio.

#### Posibles preguntas de defensa

- ¿Por qué `GstPlayer` está separado de `MediaRenderI`?
- ¿Cómo sabe cuándo pedir más audio?
- ¿Qué ocurre al final de una pista?
- ¿Por qué usas un hilo y una cola?

#### Respuestas modelo

**¿Por qué está separado de `MediaRenderI`?**  
Porque `MediaRenderI` debe centrarse en lógica distribuida y estado de reproducción, mientras que `GstPlayer` encapsula la complejidad local del pipeline GStreamer.

**¿Cómo sabe cuándo pedir más audio?**  
Por la señal `need-data` del `appsrc`, que dispara `on_need_data()` (`gst_player.py:71-73, 96-108`).

#### Mini test

1. **¿Quién crea el pipeline GStreamer?**  
   `GstPlayer.setup_pipeline()`.

2. **¿Qué comando interno representa fin de pista?**  
   `Cmd.EXHAUSTED`.

3. **¿Hay RPC Ice en `gst_player.py`?**  
   No.

4. **¿Qué callback proporciona los bytes?**  
   `get_chunk_hook`.

5. **¿Qué patrón de concurrencia usa?**  
   Hilo trabajador + cola de comandos + eventos.

### try_player.py

#### Explicación sencilla

`try_player.py` es un programa de prueba manual para `GstPlayer`. Sirve para validar el reproductor local con un MP3 de test, sin Ice, sin servidor y sin render remoto.

#### Explicación técnica

Hace esto, exactamente:

1. crea `GstPlayer()` y lo arranca (`try_player.py:7-8`);
2. abre `test/media/4s.mp3` en local (`try_player.py:10`);
3. pasa `fd.read` como callback de datos (`try_player.py:11`);
4. espera a que empiece (`try_player.py:12`);
5. pausa, reanuda, espera a que termine, hace `stop()` y `shutdown()` (`try_player.py:14-27`).

No usa communicator Ice, ni adapter, ni proxies.

#### Evidencia en código

```python
with open('test/media/4s.mp3', 'rb') as fd:
    player.configure(fd.read)
    player.confirm_play_starts()
```

`try_player.py:10-12`

#### Relación con teoría de Sistemas Distribuidos

`try_player.py` no aporta teoría distribuida directa. Su valor es metodológico: permite aislar la capa local de reproducción y comprobar que un fallo de audio no tiene por qué ser un fallo del middleware.

#### Posibles preguntas de defensa

- ¿Para qué sirve `try_player.py`?
- ¿Forma parte del sistema distribuido?
- ¿Qué ventaja te da tenerlo?

#### Respuestas modelo

**¿Forma parte del sistema distribuido?**  
No. Es un harness local de prueba para validar `GstPlayer` de forma aislada.

**¿Qué ventaja te da?**  
Separar fallos de GStreamer de fallos de Ice o de la lógica de reproducción distribuida.

#### Mini test

1. **¿Usa Ice?**  
   No.

2. **¿Qué fichero reproduce?**  
   `test/media/4s.mp3`.

3. **¿Qué callback usa como fuente de bytes?**  
   `fd.read`.

## Secuencias críticas y tabla global de riesgos

### Secuencia crítica de autenticación y reproducción

```mermaid
sequenceDiagram
    participant C as MediaControl
    participant S as MediaServer
    participant R as MediaRender
    participant SM as SecureStreamManager
    participant GP as GstPlayer

    C->>S: authenticate(render, user, password) [RPC Ice]
    S->>R: ice_ping() [RPC Ice]
    S->>S: crear SecureStreamManagerI + adapter.add() [Local]
    S-->>C: SecureStreamManagerPrx [retorno RPC]

    C->>R: bind_media_server(server, stream_manager) [RPC Ice]
    C->>R: load_playlist(playlist_id) [RPC Ice]
    R->>S: get_playlist(playlist_id) [RPC Ice]
    R->>S: get_track_info(first_track_id) [RPC Ice]

    C->>R: play() [RPC Ice]
    R->>SM: open_stream(track_id) [RPC Ice]
    R->>GP: configure(get_chunk_hook, track_exhausted_hook) [Local]

    loop need-data
        GP->>R: get_chunk_hook(chunk_size) [Local callback]
        R->>SM: get_audio_chunk(chunk_size) [RPC Ice]
        SM->>S: get_audio_chunk_secure(render_id, chunk_size) [Local]
        S-->>SM: bytes [Local]
        SM-->>R: bytes [retorno RPC]
        R-->>GP: bytes [retorno callback local]
    end
```

**Qué debes explicar oralmente aquí:** `MediaControl` desaparece del camino de datos justo después de `play()`. Eso demuestra separación entre plano de control y plano de datos.

### Secuencia crítica de búsqueda Hito 3

```mermaid
sequenceDiagram
    participant C as MediaControl
    participant FT as FinderTopic
    participant S as MediaServer
    participant L as MediaFinderListener

    C->>FT: find_track(track_id, listener) [pub/sub IceStorm]
    FT-->>S: entrega de find_track [pub/sub IceStorm]
    S->>L: track_found(track_info, server_proxy) [callback RPC Ice]
```

**Punto de defensa clave:** la petición va por IceStorm, pero la respuesta **no** vuelve por IceStorm; vuelve por callback Ice directo.

### Tabla global de riesgos y cómo defenderlos

| Riesgo o limitación | Evidencia | Impacto potencial | Cómo defenderlo sin mentir |
|---|---|---|---|
| Rama legacy de streaming en `MediaRender` usa métodos no contractuales en v3 | `media_render.py:209-212, 238-240`; `spotifice_v3.ice:94` | Alto si vendes doble camino remoto en la API final | “La ruta principal y contractual es `SecureStreamManager`. La otra rama es soporte residual/heredado.” |
| `MediaControl` no integra directorio/finder en el flujo real de reproducción | `media_control.py:214-235` | Alto si dices descubrimiento extremo a extremo | “Hito 3 está implementado como demo funcional, pero no injertado aún en la selección real de proxies de reproducción.” |
| `directory.config` apunta al puerto incorrecto de TopicManager | `directory.config:3`; `icestorm.config:1` | Medio al arrancar modo manual equivocado | “Usaría `directory_icestorm.config` para Hito 3 completo. `directory.config` parece inconsistente u obsoleto.” |
| `load_media()` no protege ausencia de carpeta `media/` | `media_server.py:136-143`; `Makefile:1-8` | Medio en demo real si no se hizo `make` | “El proyecto asume preparación previa del entorno; el `Makefile` documenta esa dependencia.” |
| Sin locks en `MediaServerI` y `MediaRenderI` | `media_server.py:119-123`; `media_render.py:24-32` | Medio en concurrencia real | “Para el laboratorio y el uso previsto es suficiente; como mejora futura, introduciría locking más fino.” |
| Autoavance de pista desde hilo auxiliar sin sincronización explícita | `media_render.py:218-228`; `gst_player.py:63-64` | Medio-bajo en laboratorio; medio en estrés | “Funciona para el escenario de prácticas, pero no es la implementación más robusta para concurrencia intensa.” |
| El directorio no expira entradas stale por timeout | `media_directory.py:41-100` | Medio si hay caídas abruptas | “El inventario se actualiza por anuncios y bajas; una mejora razonable sería asociar TTL al último `server_up()`.” |
| Uso de MD5 | `media_server.py:210-211`; `doc/EnunciadoHito2/Hito2.md:123-150` | Bajo si explicas contexto | “No es una elección moderna de seguridad, pero sigue exactamente la especificación del laboratorio.” |
| Muchas capturas genéricas de excepción | `media_server.py:376-377, 456-457`; `media_directory.py:64-77`; `media_render.py:258-259` | Bajo-medio | “Prioricé robustez y continuidad de demo; para producción convendría tipado y logging más granular.” |

## Relación con teoría, preguntas transversales y plan de estudio

### Relación breve con teoría de Sistemas Distribuidos

La lectura conjunta de estos ficheros deja cuatro ideas teóricas muy sólidas para defensa:

- **Objeto remoto + servant + adapter + proxy**: `MediaServerI`, `MediaRenderI`, `MediaDirectoryI`, `SecureStreamManagerI`.
- **Factoría remota**: `authenticate()` crea y devuelve un objeto remoto por sesión.
- **Callback**: el cliente aloja `MediaFinderListenerI`.
- **Pub/sub**: `FinderTopic` y `DiscoveryTopic` desacoplan búsqueda y presencia.

Si la profesora aprieta, una buena respuesta transversal es esta: *Spotifice no es solo un ejemplo de RPC; mezcla tres estilos de interacción: invocación directa, callback y publicación/suscripción, además de una capa local concurrente para audio.*

### Preguntas probables de defensa y respuestas concisas

**¿Dónde está el estado distribuido del sistema?**  
En el servidor están catálogo, playlists, usuarios, streams y sesiones; en el render está el estado de reproducción; en el directorio está el inventario de nodos activos.

**¿Qué llamada concreta actúa como factoría remota?**  
`MediaServer.authenticate()`, porque crea y publica un `SecureStreamManagerI` y devuelve su proxy.

**¿Qué parte del sistema usa IceStorm y cuál no?**  
Finder y discovery sí usan IceStorm. Autenticación, binding, playlists, control de reproducción y consultas al directorio usan RPC Ice directa.

**¿Por qué MediaControl necesita adapter?**  
Para recibir callbacks de búsqueda mediante `MediaFinderListener`.

**¿Dónde se reproduce de verdad el audio?**  
En el proceso `media_render`, dentro de `GstPlayer`.

**¿Qué diferencia hay entre `MediaFinder` y `MediaFinderListener`?**  
`MediaFinder` recibe solicitudes de búsqueda; `MediaFinderListener` recibe las respuestas asíncronas.

**¿Qué decisión de diseño defenderías como especialmente correcta?**  
Separar render y servidor: el servidor conoce contenido y sesiones, pero el render mantiene el estado de reproducción y encapsula la salida de audio local.

**¿Qué mejora futura reconocerías sin problema?**  
Integrar descubrimiento dinámico en el pipeline principal de reproducción y reforzar sincronización interna.

### Mini test final de la fase

1. **¿Qué llamada crea el objeto remoto de sesión?**  
   `authenticate()`.

2. **¿Qué diferencia hay entre `server_up()` y `get_media_servers()`?**  
   `server_up()` llega por **pub/sub IceStorm**; `get_media_servers()` es **RPC Ice**.

3. **¿Quién consume los chunks de audio?**  
   `GstPlayer`, a través de un callback local configurado por `MediaRenderI`.

4. **¿`MediaControl` forma parte del camino de datos del audio?**  
   No. Solo del plano de control.

5. **¿Cuál es la principal divergencia entre Hito 3 teórico y demo real?**  
   Que el descubrimiento existe, pero el flujo principal de reproducción sigue yendo por proxies estáticos.

### Plan de estudio intensivo de tres días

#### Día previo tres

**Objetivo:** dominar servidor y render.

- repasa `media_server.py` y `media_render.py` completos;
- memoriza estado interno de ambos procesos;
- dibuja de memoria el flujo `authenticate → bind → load_playlist → play`;
- ensaya explicar por qué `SecureStreamManager` existe y qué problema resuelve;
- identifica de memoria qué llamadas son **RPC Ice**, cuáles son **locales** y cuáles son **pub/sub**.

**Prioridad alta**
- `authenticate()`
- `bind_media_server()`
- `play()`
- `get_audio_chunk()`
- `keep_playing_state()`
- `load_playlist()`

**Simulacro**
- 15 minutos respondiendo sin mirar código: “Explícame cómo se reproduce una canción desde cero”.

#### Día previo dos

**Objetivo:** dominar Hito 3 y riesgos.

- repasa `media_control.py` y `media_directory.py`;
- memoriza exactamente qué hace `demo_directory()` y qué hace `demo_finder()`;
- memoriza la diferencia entre petición por topic y respuesta por callback;
- repasa configuraciones `_icestorm`;
- practica reconocer y verbalizar las limitaciones reales sin sonar inseguro.

**Prioridad alta**
- `MediaFinderListenerI`
- `server_up()` / `server_down()`
- tablas de diferencias entre enunciado y código
- riesgos globales

**Simulacro**
- 10 preguntas rápidas: “¿Esto es RPC, callback, pub/sub o local?”

#### Día previo uno

**Objetivo:** defensa oral pura.

- repasa `gst_player.py` y `try_player.py` solo hasta entender su papel;
- ensaya apertura de 1 minuto y explicación técnica de 3 minutos;
- practica respuestas cortas sobre concurrencia, compatibilidad legacy y descubrimiento;
- haz dos simulacros completos: uno amable y otro con preguntas trampa;
- repasa los fragmentos de código más cortos que justifican tu discurso.

**Lo que no debe faltarte**
- distinguir contrato final v3 de restos legacy en Python;
- explicar que el audio no pasa por `MediaControl`;
- reconocer que Hito 3 está implementado pero no completamente integrado en el flujo principal;
- saber defender por qué el diseño sigue teniendo sentido.

**Último repaso de alto rendimiento**
- `media_server.py:358-441`
- `media_render.py:181-247`
- `media_control.py:166-179, 222-235`
- `media_directory.py:41-79`
- `gst_player.py:96-108, 121-167`

