# FASE C — Slice y evolución por hitos de Spotifice

> **Alcance de esta entrega:** esta fase analiza únicamente el contrato distribuido definido en `spotifice_v0.ice`, `spotifice_v1.ice`, `spotifice_v2.ice` y `spotifice_v3.ice`, contrastándolo con el enunciado de los hitos y con las clases reales que cargan e implementan `spotifice_v3.ice` en el código. No avanzo todavía a la revisión exhaustiva fichero a fichero de la Fase D.
>
> **Método usado:** revisión estática del ZIP. En esta fase no estoy ejecutando el sistema porque el entorno de análisis no tiene garantizadas las dependencias de runtime de Ice/GStreamer. Las referencias tipo `archivo:línea-línea` salen del material real del proyecto extraído del ZIP.

---

## 1. Explicación sencilla

El fichero `.ice` es el **contrato remoto** de Spotifice. Es decir, define qué objetos pueden invocarse remotamente, qué métodos ofrecen, qué datos viajan entre procesos y qué excepciones pueden aparecer. No contiene lógica de aplicación. La lógica está en los `.py`, pero los `.py` deben respetar las firmas y tipos que declara Slice.

En Spotifice hay cuatro versiones del contrato:

| Versión Slice | Papel en el proyecto | Idea principal |
|---|---|---|
| `spotifice_v0.ice` | Versión base | Biblioteca de pistas, streaming simple y control básico del render. |
| `spotifice_v1.ice` | Hito 1 | Añade playlists y operaciones nuevas de reproducción. |
| `spotifice_v2.ice` | Hito 2 | Sustituye el streaming abierto por sesiones autenticadas con `SecureStreamManager`. |
| `spotifice_v3.ice` | Hito 3 | Añade búsqueda por IceStorm, callbacks y servicio de directorio. |

La idea clave para defenderlo es esta:

> **Cada hito cambia el modelo distribuido, no solo añade métodos.**
>
> En Hito 1 el servidor sigue siendo el proveedor de contenido, pero ahora también gestiona playlists. En Hito 2 aparece una factoría remota de sesiones: `authenticate()` crea o devuelve un `SecureStreamManager`. En Hito 3 el sistema deja de depender únicamente de proxies estáticos para descubrir recursos y añade comunicación desacoplada mediante IceStorm.

---

## 2. Lectura correcta de Slice para defensa

Antes de entrar versión por versión, conviene fijar cuatro ideas que suelen generar errores en defensa.

### 2.1. Un `class`, `struct` o `sequence` en Slice no es automáticamente un objeto remoto

En este proyecto:

- `TrackInfo`, `PlaybackStatus`, `Playlist` y `UserInfo` son **tipos de datos** que viajan en llamadas remotas.
- `MediaServer`, `MediaRender`, `SecureStreamManager`, `MediaFinderListener` y `MediaDirectory` sí son **interfaces remotas**.
- Una interfaz remota solo se convierte en objeto remoto real cuando un proceso crea un **servant**, lo registra en un **ObjectAdapter** con una **identity** y entrega un **proxy**.

Ejemplo importante: `TrackInfo` aparece como `class TrackInfo` en `spotifice_v3.ice:5-9`, pero eso no significa que haya un servidor remoto `TrackInfo`. Es solo un objeto de datos con `id`, `title` y `filename`.

### 2.2. Un proxy no es el objeto remoto

Un parámetro como `MediaServer* media_server` o `SecureStreamManager* stream_manager` representa un **proxy Ice** hacia un objeto remoto de ese tipo. El proxy vive localmente en el proceso que lo recibe, pero las llamadas sobre él pueden cruzar la red.

Ejemplo:

```ice
idempotent void bind_media_server(
    MediaServer* media_server, SecureStreamManager* stream_manager)
    throws BadReference;
```

Referencia: `spotifice_v3.ice:108-112`.

Eso quiere decir que el `MediaRender` recibe dos referencias remotas: una al `MediaServer` y otra al `SecureStreamManager` de la sesión autenticada.

### 2.3. `idempotent` no significa “local” ni “sin efectos”

`idempotent` indica a Ice que una operación puede repetirse con una semántica segura en determinados fallos, porque ejecutar la operación dos veces debería dejar el mismo efecto observable que ejecutarla una vez. No significa que sea local, ni que no modifique estado.

Ejemplos defendibles:

| Operación | Marcada como idempotente | Por qué tiene sentido |
|---|---:|---|
| `get_track_info()` | Sí | Consultar metadatos no cambia estado. |
| `get_all_playlists()` | Sí | Consultar playlists no cambia estado. |
| `close_stream()` | Sí | Cerrar algo ya cerrado puede tratarse como operación segura. |
| `stop()` | Sí | Parar un reproductor ya parado puede considerarse equivalente a dejarlo parado. |
| `set_repeat(bool)` | Sí | Fijar el valor de repetición al mismo valor deja el mismo estado. |
| `get_audio_chunk()` | No | Leer un chunk avanza el flujo del fichero, por tanto repetir la llamada no devuelve necesariamente el mismo resultado. |
| `next()` / `previous()` | No | Cambian de pista, modifican posición/historial. |
| `play()` | No | Puede abrir stream, configurar player y cambiar estado de reproducción. |

### 2.4. Heredar interfaces en Slice no significa heredar código Python

Cuando Slice dice:

```ice
interface MediaServer extends MusicLibrary, PlaylistManager, AuthManager, MediaFinder {};
```

Referencia: `spotifice_v3.ice:94`.

significa que un objeto remoto `MediaServer` debe ofrecer todas esas operaciones. En Python se implementa con una clase servant que hereda de la clase generada `Spotifice.MediaServer`, pero el punto importante de defensa es contractual: **un proxy `MediaServerPrx` permite invocar operaciones de biblioteca, playlists, autenticación y finder**.

---

## 3. Evolución global del contrato

```mermaid
flowchart LR
    V0["v0\nStreaming básico\nMusicLibrary + StreamManager\nMediaRender básico"]
    V1["v1 / Hito 1\nPlaylists\nEstado de reproducción\npause, next, previous, repeat"]
    V2["v2 / Hito 2\nAutenticación\nSession + SecureStreamManager\nAuthManager como factoría"]
    V3["v3 / Hito 3\nFinderTopic\nCallbacks\nDiscoveryTopic\nMediaDirectory"]

    V0 --> V1 --> V2 --> V3
```

| Salto | Cambio principal | Consecuencia distribuida |
|---|---|---|
| `v0 → v1` | Se añaden playlists y control avanzado | El servidor expone más metadatos y el render mantiene más estado de reproducción. |
| `v1 → v2` | Se reemplaza `StreamManager` por `SecureStreamManager` autenticado | Aparece una sesión remota por render autenticado y `authenticate()` actúa como factoría de objetos remotos. |
| `v2 → v3` | Se añaden finder, listener, announce y directory | Aparecen callbacks y comunicación pub/sub mediante IceStorm. |

---

## 4. `spotifice_v0.ice` — contrato base

### 4.1. Explicación sencilla

La versión 0 define el Spotifice mínimo:

1. Un servidor (`MediaServer`) que lista pistas y sirve chunks de audio.
2. Un render (`MediaRender`) que se vincula al servidor, carga una pista y reproduce o detiene.
3. Varios tipos de error para distinguir fallos de fichero, identidad, referencia, reproductor, stream o pista.

En esta versión no hay playlists, autenticación, sesiones, búsqueda ni directorio.

### 4.2. Tipos de datos y secuencias

| Elemento | Líneas | Qué representa | Local/remoto/pub-sub |
|---|---:|---|---|
| `class TrackInfo` | `spotifice_v0.ice:5-9` | Metadatos de una pista: `id`, `title`, `filename`. | Tipo de datos serializable. No es objeto remoto. |
| `sequence<byte> AudioChunk` | `spotifice_v0.ice:11` | Bloque binario de audio. | Datos devueltos por una invocación remota. |
| `sequence<TrackInfo> TrackInfoSeq` | `spotifice_v0.ice:12` | Lista de metadatos de pistas. | Datos devueltos por `get_all_tracks()`. |

### 4.3. Excepciones

| Excepción | Líneas | Uso conceptual |
|---|---:|---|
| `Error` | `spotifice_v0.ice:14-17` | Excepción base de aplicación. Tiene `item` opcional y `reason`. |
| `IOError` | `spotifice_v0.ice:19` | Error al acceder a ficheros o leer contenido. |
| `BadIdentity` | `spotifice_v0.ice:20` | Identidad Ice inválida, especialmente para asociar stream a un render. |
| `BadReference` | `spotifice_v0.ice:21` | Proxy o referencia remota inválida. |
| `PlayerError` | `spotifice_v0.ice:22` | Error del reproductor o estado no válido del render. |
| `StreamError` | `spotifice_v0.ice:23` | Error de flujo de audio. |
| `TrackError` | `spotifice_v0.ice:24` | Pista inexistente o no cargable. |

La jerarquía con `Error` es útil en defensa porque muestra que no se usan solo excepciones genéricas de Ice. Hay errores definidos por la aplicación, con semántica de dominio.

### 4.4. Interfaces remotas

#### `MusicLibrary`

```ice
interface MusicLibrary {
    TrackInfoSeq get_all_tracks() throws IOError;
    TrackInfo get_track_info(string track_id) throws IOError, TrackError;
};
```

Referencia: `spotifice_v0.ice:26-29`.

**Qué hace:** expone operaciones de consulta sobre la biblioteca musical.

**Tipo de interacción:** invocación remota Ice directa cuando un cliente o render usa un `MusicLibraryPrx` o un `MediaServerPrx`.

**Defensa oral:** “`MusicLibrary` separa la consulta de metadatos del streaming. No entrega audio, solo información de pistas”.

#### `StreamManager`

```ice
interface StreamManager {
    idempotent void open_stream(string track_id, Ice::Identity media_render_id)
        throws BadIdentity, IOError, TrackError;
    idempotent void close_stream(Ice::Identity media_render_id);
    AudioChunk get_audio_chunk(Ice::Identity media_render_id, int chunk_size)
        throws IOError, StreamError;
};
```

Referencia: `spotifice_v0.ice:31-37`.

**Qué hace:** gestiona el stream abierto para cada render. En v0/v1 el servidor identifica al render mediante `Ice::Identity media_render_id`.

**Punto clave:** `get_audio_chunk()` no es idempotente porque cada llamada consume datos del fichero.

**Tipo de interacción:** invocación remota Ice directa desde `MediaRender` hacia `MediaServer`.

**Relación con streaming pull-based:** el render pide chunks cuando los necesita. El servidor no empuja audio al render por iniciativa propia.

#### `MediaServer`

```ice
interface MediaServer extends MusicLibrary, StreamManager {};
```

Referencia: `spotifice_v0.ice:39`.

**Qué hace:** compone las interfaces de biblioteca y streaming.

**Defensa oral:** “El servidor base tiene dos responsabilidades remotas: consultar pistas y suministrar audio por chunks”.

#### `RenderConnectivity`

```ice
interface RenderConnectivity {
    idempotent void bind_media_server(MediaServer* media_server) throws BadReference;
    idempotent void unbind_media_server();
};
```

Referencia: `spotifice_v0.ice:41-44`.

**Qué hace:** permite asociar un render a un servidor.

**Tipo de interacción:** el cliente invoca remotamente `bind_media_server()` sobre el render, pasándole un proxy remoto al `MediaServer`.

**Importante:** el parámetro `MediaServer*` no es el servidor en sí, sino una referencia/proxy al servidor.

#### `ContentManager`

```ice
interface ContentManager {
    idempotent void load_track(string track_id)
        throws BadReference, IOError, PlayerError, StreamError, TrackError;
    idempotent TrackInfo get_current_track();
};
```

Referencia: `spotifice_v0.ice:46-50`.

**Qué hace:** carga una pista en el render y permite consultar la pista actual.

**Estado afectado:** en la implementación final, este estado vive en `MediaRenderI.current_track`, no en `MediaControl`.

#### `PlaybackController`

```ice
interface PlaybackController {
    void play() throws BadReference, IOError, PlayerError, StreamError, TrackError;
    idempotent void stop() throws PlayerError;
};
```

Referencia: `spotifice_v0.ice:52-55`.

**Qué hace:** inicia o detiene la reproducción.

**Punto defendible:** `play()` no es idempotente porque puede abrir un stream y cambiar el estado del reproductor. `stop()` sí puede tratarse como idempotente porque parar algo ya parado deja el sistema parado.

#### `MediaRender`

```ice
interface MediaRender extends RenderConnectivity, ContentManager, PlaybackController {};
```

Referencia: `spotifice_v0.ice:57`.

**Qué hace:** compone conectividad, gestión de contenido y control de reproducción.

### 4.5. Modelo distribuido de v0

```mermaid
sequenceDiagram
    participant C as MediaControl
    participant R as MediaRender remoto
    participant S as MediaServer remoto
    participant G as GstPlayer local al render

    C->>R: bind_media_server(MediaServer*)
    C->>R: load_track(track_id)
    R->>S: get_track_info(track_id)
    C->>R: play()
    R->>S: open_stream(track_id, render_id)
    loop Mientras GStreamer necesita datos
        G-->>R: need-data local
        R->>S: get_audio_chunk(render_id, chunk_size)
        S-->>R: AudioChunk
        R-->>G: push-buffer local
    end
```

**Clasificación correcta:**

- `MediaControl -> MediaRender`: remoto Ice.
- `MediaRender -> MediaServer`: remoto Ice.
- `MediaRender -> GstPlayer`: local al proceso del render.
- No hay IceStorm.
- No hay directorio.
- No hay sesiones autenticadas.

---

## 5. `spotifice_v1.ice` — Hito 1: playlists y control avanzado

### 5.1. Qué pide el enunciado

El Hito 1 pide incorporar playlists y nuevas operaciones de reproducción. El enunciado exige `PlaylistManager` con `get_all_playlists()` y `get_playlist()` (`doc/EnunciadoHito1/Hito1.md:9-15`), ampliar `ContentManager` con `load_playlist()` (`doc/EnunciadoHito1/Hito1.md:41-45`) y extender `PlaybackController` con `pause()`, `get_status()`, `next()`, `previous()` y `set_repeat()` (`doc/EnunciadoHito1/Hito1.md:49-65`). También exige las propiedades `MediaServer.Content` y `MediaServer.Playlists` (`doc/EnunciadoHito1/Hito1.md:69-77`).

### 5.2. Qué añade Slice v1

| Añadido | Líneas | Por qué aparece |
|---|---:|---|
| `PlaylistError` | `spotifice_v1.ice:25` | Para errores específicos de playlists. |
| `TrackIdSeq` | `spotifice_v1.ice:40-41` | Lista de IDs de pistas dentro de una playlist. |
| `struct Playlist` | `spotifice_v1.ice:43-51` | Metadatos de playlist: id, nombre, descripción, propietario, fecha y pistas. |
| `PlaylistSeq` | `spotifice_v1.ice:53-54` | Lista de playlists. |
| `PlaylistManager` | `spotifice_v1.ice:56-60` | Interfaz nueva que expone playlists desde el servidor. |
| `PlaybackState` | `spotifice_v1.ice:64-69` | Estados `STOPPED`, `PLAYING`, `PAUSED`. |
| `PlaybackStatus` | `spotifice_v1.ice:71-76` | Estado compuesto del reproductor: estado, pista actual y repeat. |
| `load_playlist()` | `spotifice_v1.ice:88-90` | Cargar playlist en el render. |
| `pause()` | `spotifice_v1.ice:98` | Pausar reproducción. |
| `get_status()` | `spotifice_v1.ice:99` | Consultar estado de reproducción. |
| `next()` | `spotifice_v1.ice:100` | Avanzar en playlist. |
| `previous()` | `spotifice_v1.ice:101` | Volver a pista previa según histórico. |
| `set_repeat()` | `spotifice_v1.ice:102` | Activar/desactivar repetición. |

### 5.3. Interfaces modificadas

#### `MediaServer` en v1

```ice
interface MediaServer extends MusicLibrary, StreamManager, PlaylistManager {};
```

Referencia: `spotifice_v1.ice:62`.

**Cambio respecto a v0:** el servidor sigue ofreciendo biblioteca y streaming clásico, pero ahora también ofrece playlists.

**Defensa oral:** “El servidor es el lugar correcto para `PlaylistManager` porque las playlists son parte del catálogo de contenido, no del estado de reproducción local del render”.

#### `ContentManager` en v1

```ice
idempotent void load_playlist(string playlist_id)
    throws PlaylistError, TrackError, PlayerError;
```

Referencia: `spotifice_v1.ice:88-90`.

**Qué implica:** el render debe pedir la playlist al servidor, cargar la primera pista y modificar su estado interno, pero sin empezar a reproducir automáticamente, según el enunciado (`doc/EnunciadoHito1/Hito1.md:83-88`).

#### `PlaybackController` en v1

```ice
void pause() throws PlayerError;
idempotent PlaybackStatus get_status();
void next() throws PlaylistError;
void previous() throws PlaylistError;
idempotent void set_repeat(bool value);
```

Referencia: `spotifice_v1.ice:97-102`.

**Cambio conceptual:** el render deja de ser un simple “play/stop” y pasa a mantener estado de reproducción rico: estado actual, playlist cargada, índice, repetición e histórico.

### 5.4. Modelo distribuido de v1

En v1 no aparece ningún proceso nuevo. El cambio está en las responsabilidades:

| Componente | Nuevo papel en Hito 1 |
|---|---|
| `MediaServer` | Carga playlists en memoria y las expone remotamente. |
| `MediaRender` | Gestiona playlist actual, índice, estado, repeat e histórico. |
| `MediaControl` | Puede demostrar `load_playlist`, `pause`, `next`, `previous`, `set_repeat`. |

### 5.5. Riesgo típico de defensa en Hito 1

| Qué pide el enunciado | Qué declara Slice | Riesgo | Cómo defenderlo |
|---|---|---|---|
| `previous()` debe ir a la pista anteriormente reproducida y requiere histórico (`Hito1.md:60-62`) | `previous()` no recibe parámetros y solo puede actuar con estado interno del render (`spotifice_v1.ice:101`) | Que parezca que el servidor decide el anterior. | “El histórico pertenece al render porque depende del uso concreto de ese render, no del catálogo global del servidor”. |
| `load_playlist()` carga la primera pista pero no reproduce (`Hito1.md:85`) | `load_playlist()` está en `ContentManager`, no en `PlaybackController` (`spotifice_v1.ice:83-90`) | Confundir cargar con reproducir. | “Cargar contenido y controlar reproducción son responsabilidades separadas”. |
| `set_repeat()` se aplica a pista y playlist (`Hito1.md:63-65`) | `PlaybackStatus` incluye `repeat` (`spotifice_v1.ice:72-76`) | Olvidar que el estado debe ser consultable. | “Por eso el contrato añade `PlaybackStatus`, para que el cliente pueda conocer configuración y estado”. |

---

## 6. `spotifice_v2.ice` — Hito 2: autenticación y sesiones

### 6.1. Qué pide el enunciado

El Hito 2 introduce autenticación y sesiones seguras. El enunciado dice explícitamente que se reemplaza `StreamManager` por `SecureStreamManager`, que añade `Session` y elimina la necesidad de indicar el `MediaRender` en cada operación porque va ligado a la sesión (`doc/EnunciadoHito2/Hito2.md:3-8`). También establece que `authenticate()` valida credenciales y devuelve un `SecureStreamManager`, funcionando como **factoría de objetos remotos** (`doc/EnunciadoHito2/Hito2.md:62-68`).

### 6.2. Qué añade Slice v2

| Añadido/modificado | Líneas | Significado |
|---|---:|---|
| `AuthError` | `spotifice_v2.ice:26` | Error específico de autenticación. |
| `UserInfo` | `spotifice_v2.ice:51-58` | Datos públicos del usuario autenticado. |
| `Session` | `spotifice_v2.ice:60-64` | Interfaz de sesión: consultar usuario y cerrar sesión. |
| `StreamManager` vacío y deprecated | `spotifice_v2.ice:66-68` | Se marca obsoleto; el streaming ya no debe hacerse por esta interfaz. |
| `SecureStreamManager` | `spotifice_v2.ice:70-75` | Canal remoto autenticado para abrir/cerrar stream y leer chunks. |
| Forward declaration `MediaRender` | `spotifice_v2.ice:77` | Necesaria porque `AuthManager` usa `MediaRender*` antes de definir `MediaRender`. |
| `AuthManager` | `spotifice_v2.ice:79-84` | Interfaz de autenticación que devuelve `SecureStreamManager*`. |
| `MediaServer` ya no extiende `StreamManager` | `spotifice_v2.ice:86` | El servidor expone biblioteca, playlists y autenticación. |
| `bind_media_server()` recibe `SecureStreamManager*` | `spotifice_v2.ice:100-104` | El render queda vinculado tanto al servidor como a la sesión autenticada. |

### 6.3. La idea central: `authenticate()` es una factoría remota

```ice
interface AuthManager {
    SecureStreamManager* authenticate(
        MediaRender* media_render, string username, string password)
        throws AuthError, BadReference;
};
```

Referencia: `spotifice_v2.ice:79-84`.

Esto es de **alta prioridad** para la defensa.

- `authenticate()` se invoca remotamente sobre el `MediaServer`.
- Recibe un proxy al `MediaRender` que quiere reproducir.
- Valida usuario y contraseña.
- Devuelve un proxy a un nuevo objeto remoto `SecureStreamManager`, o a una sesión ya existente si la implementación decide reutilizarla.

En el código real, esto encaja con:

- `class SecureStreamManagerI(Spotifice.SecureStreamManager)` en `media_server.py:47`.
- `def authenticate(...)` en `media_server.py:358`.
- `self.adapter.add(stream_manager_servant, stream_manager_identity)` en `media_server.py:432-433`.
- `Spotifice.SecureStreamManagerPrx.uncheckedCast(...)` en `media_server.py:436-437`.

### 6.4. Por qué `SecureStreamManager` elimina el `media_render_id` de cada operación

En v0/v1:

```ice
AudioChunk get_audio_chunk(Ice::Identity media_render_id, int chunk_size)
```

Referencia: `spotifice_v0.ice:35-36` y `spotifice_v1.ice:36-37`.

En v2:

```ice
AudioChunk get_audio_chunk(int chunk_size) throws IOError, StreamError;
```

Referencia: `spotifice_v2.ice:71-75`.

**Explicación defendible:** en v0/v1 el servidor necesitaba que cada llamada indicara qué render estaba leyendo. En v2, el `SecureStreamManager` ya está asociado a una sesión concreta y a un render concreto. Por tanto, repetir el `media_render_id` en cada operación sería redundante y menos seguro.

### 6.5. Cambio del modelo distribuido en v2

```mermaid
sequenceDiagram
    participant C as MediaControl
    participant S as MediaServer remoto
    participant R as MediaRender remoto
    participant SM as SecureStreamManager remoto
    participant G as GstPlayer local al render

    C->>S: authenticate(render, username, password)
    S-->>C: SecureStreamManager*
    C->>R: bind_media_server(server, stream_manager)
    C->>R: load_track(track_id)
    R->>S: get_track_info(track_id)
    C->>R: play()
    R->>SM: open_stream(track_id)
    loop pull-based streaming
        G-->>R: need-data local
        R->>SM: get_audio_chunk(chunk_size)
        SM-->>R: AudioChunk
        R-->>G: push-buffer local
    end
```

**Clasificación correcta:**

- `MediaControl -> MediaServer.authenticate()`: remoto Ice.
- `MediaServer -> creación de SecureStreamManagerI`: local dentro del proceso servidor hasta que se registra en el adapter.
- `MediaServer -> devuelve SecureStreamManagerPrx`: retorno de proxy remoto.
- `MediaControl -> MediaRender.bind_media_server(server, stream_manager)`: remoto Ice.
- `MediaRender -> SecureStreamManager.open_stream/get_audio_chunk`: remoto Ice.
- `SecureStreamManagerI -> MediaServerI.open_stream_secure/get_audio_chunk_secure`: llamada local dentro del proceso servidor.
- `MediaRender -> GstPlayer`: local al proceso render.

### 6.6. Punto delicado real detectado en el código

El contrato v2/v3 elimina `StreamManager` de `MediaServer`. En `spotifice_v3.ice`, `MediaServer` extiende `MusicLibrary`, `PlaylistManager`, `AuthManager` y `MediaFinder`, pero **no** `StreamManager` (`spotifice_v3.ice:94`).

Sin embargo, `media_server.py` conserva métodos antiguos:

- `open_stream(self, track_id, render_id, ...)` en `media_server.py:257`.
- `get_audio_chunk(self, render_id, chunk_size, ...)` en `media_server.py:276`.

Y `media_render.py` conserva una rama de compatibilidad:

- si hay `stream_manager`, usa `self.stream_manager.get_audio_chunk(chunk_size)` (`media_render.py:210`)
- si no hay `stream_manager`, intenta `self.server.get_audio_chunk(current.id, chunk_size)` (`media_render.py:212`)

**Interpretación rigurosa:** esos métodos antiguos existen como métodos Python del servant, pero con el contrato final `v3` no forman parte de la interfaz remota `MediaServer`. Por tanto, la ruta defendible del proyecto final es la autenticada con `SecureStreamManager`. La rama sin `stream_manager` debe defenderse como compatibilidad residual o código heredado, no como camino principal del contrato final.

| Qué pide el enunciado | Qué hace el contrato final | Qué aparece en código | Riesgo en defensa | Cómo lo defendería |
|---|---|---|---|---|
| Hito 2 reemplaza `StreamManager` por `SecureStreamManager` (`Hito2.md:3-8`) | `StreamManager` queda deprecated y vacío; `MediaServer` no lo hereda (`spotifice_v2.ice:66-86`) | `MediaServerI` conserva métodos antiguos de streaming (`media_server.py:257-290`) | Que parezca que el sistema final sigue exponiendo streaming no autenticado. | “El camino contractual final es autenticado; esos métodos son restos de compatibilidad en la clase Python, pero no forman parte del proxy `MediaServerPrx` de v3”. |
| `bind_media_server()` debe recibir también `SecureStreamManager` (`Hito2.md:65-68`) | Firma con dos parámetros (`spotifice_v2.ice:100-104`, `spotifice_v3.ice:108-112`) | `MediaRenderI.bind_media_server(self, media_server, stream_manager=None, ...)` acepta `None` (`media_render.py:47`) | Que pregunten por qué hay valor por defecto. | “La firma remota v3 exige los dos parámetros; el `None` en Python es tolerancia interna/compatibilidad, pero no cambia el contrato Slice”. |

---

## 7. `spotifice_v3.ice` — Hito 3: búsqueda, callbacks y directorio

### 7.1. Qué pide el enunciado

El Hito 3 busca dotar a Spotifice de mecanismos de búsqueda y descubrimiento para que los clientes localicen recursos sin depender de configuraciones estáticas y para que los servidores anuncien su disponibilidad (`doc/EnunciadoHito3/Hito3.md:1-4`).

El enunciado separa dos servicios:

1. **Servicio de búsqueda de medios:** el cliente publica búsquedas en `FinderTopic`, los `MediaServer` suscritos responden por callback a un `MediaFinderListener` (`doc/EnunciadoHito3/Hito3.md:5-13`).
2. **Servicio de directorio:** `MediaDirectory` recibe anuncios por `DiscoveryTopic`, actualiza inventario y expone `Directory` para que los clientes consulten servidores y renders activos (`doc/EnunciadoHito3/Hito3.md:15-21`).

### 7.2. Qué añade Slice v3

| Añadido | Líneas | Qué aporta |
|---|---:|---|
| Forward declarations `MediaServer` y `MediaRender` | `spotifice_v3.ice:73-74` | Permiten usar proxies de estos tipos antes de declarar las interfaces completas. |
| `MediaFinderListener` | `spotifice_v3.ice:82-86` | Callback remoto que recibe resultados de búsqueda. |
| `MediaFinder` | `spotifice_v3.ice:88-92` | Interfaz que reciben los servidores suscritos al topic de búsqueda. |
| `MediaServer extends ... MediaFinder` | `spotifice_v3.ice:94` | El servidor final también puede procesar búsquedas. |
| `AnnounceListener` | `spotifice_v3.ice:135-139` | Interfaz de anuncios de presencia. |
| `MediaServerPrxSeq` | `spotifice_v3.ice:141` | Secuencia de proxies a servidores. |
| `MediaRenderPrxSeq` | `spotifice_v3.ice:142` | Secuencia de proxies a renders. |
| `Directory` | `spotifice_v3.ice:144-148` | Interfaz remota de consulta de inventario. |
| `MediaDirectory` | `spotifice_v3.ice:150` | Objeto que combina recepción de anuncios y consulta de directorio. |

### 7.3. `MediaFinderListener`: callback remoto

```ice
interface MediaFinderListener {
    void track_found(TrackInfo track_info, MediaServer* media_server);
    void playlist_found(Playlist playlist, MediaServer* media_server);
};
```

Referencia: `spotifice_v3.ice:83-86`.

**Qué es:** una interfaz remota implementada por el cliente de control para recibir respuestas.

**Dónde está en el código:** `class MediaFinderListenerI(Spotifice.MediaFinderListener)` en `media_control.py:49`.

**Tipo de interacción:** callback remoto Ice directo desde `MediaServer` hacia `MediaControl`. No es publicación/suscripción en la respuesta.

**Punto de defensa de alta prioridad:** la petición de búsqueda se publica en `FinderTopic`, pero la respuesta vuelve al listener mediante invocación remota Ice.

### 7.4. `MediaFinder`: búsqueda por pub/sub

```ice
interface MediaFinder {
    void find_track(string track_id, MediaFinderListener* listener);
    void find_playlist(string playlist_id, MediaFinderListener* listener);
};
```

Referencia: `spotifice_v3.ice:89-92`.

**Qué es:** interfaz que implementa el servidor para poder recibir búsquedas.

**Dónde está en el código:** `MediaServerI` implementa `find_track()` y `find_playlist()` en `media_server.py:445` y `media_server.py:461`.

**Por qué no devuelve resultado directamente:** porque la búsqueda se envía a un topic de IceStorm y podrían recibirla varios servidores. Si el método devolviera un único valor de retorno, no encajaría bien con múltiples respuestas asíncronas. Por eso recibe un `MediaFinderListener*` al que cada servidor puede responder si tiene el recurso.

### 7.5. `AnnounceListener`: eventos de presencia

```ice
interface AnnounceListener {
    void server_up(Object* proxy);
    void server_down(Object* proxy);
};
```

Referencia: `spotifice_v3.ice:136-139`.

**Qué es:** interfaz de eventos para avisar de que un componente está disponible o se da de baja.

**Por qué recibe `Object*` y no `MediaServer*`:** porque el mismo canal de descubrimiento sirve para anunciar tanto `MediaServer` como `MediaRender`. Al usar `Object*`, el directorio recibe un proxy genérico y luego intenta clasificarlo con `checkedCast`.

**Dónde se ve en el código:** `media_directory.py` intenta `Spotifice.MediaServerPrx.checkedCast(proxy)` y después `Spotifice.MediaRenderPrx.checkedCast(proxy)` en `media_directory.py:57-70`.

**Clasificación correcta:**

- `server_up()` / `server_down()` viajan por IceStorm cuando se publican en `DiscoveryTopic`.
- El `checkedCast` que hace el directorio para clasificar el proxy puede implicar comprobación remota de tipo.

### 7.6. `Directory` y `MediaDirectory`

```ice
sequence<MediaServer*> MediaServerPrxSeq;
sequence<MediaRender*> MediaRenderPrxSeq;

interface Directory {
    MediaServerPrxSeq get_media_servers();
    MediaRenderPrxSeq get_media_renders();
};

interface MediaDirectory extends AnnounceListener, Directory {};
```

Referencia: `spotifice_v3.ice:141-150`.

**Qué es:**

- `Directory` es la interfaz remota que consumen los clientes para consultar inventario.
- `AnnounceListener` es la interfaz que usa IceStorm para entregar anuncios.
- `MediaDirectory` junta ambos papeles en un único objeto remoto.

**Dónde está en el código:** `class MediaDirectoryI(Spotifice.MediaDirectory)` en `media_directory.py:27`.

**Punto fino:** `MediaDirectory` es servidor de dos formas distintas:

1. Como objeto remoto consultable por clientes (`get_media_servers()`, `get_media_renders()` en `media_directory.py:104-120`).
2. Como suscriptor de IceStorm que recibe `server_up()` y `server_down()` (`media_directory.py:41-100`).

---

## 8. Catálogo completo del contrato final `spotifice_v3.ice`

Esta es la tabla que debes usar como mapa mental para defender el Slice final.

### 8.1. Tipos de datos y secuencias

| Elemento | Líneas | Qué representa | Remoto/local/pub-sub |
|---|---:|---|---|
| `TrackInfo` | `v3:5-9` | Metadatos de una pista. | Tipo de datos. |
| `AudioChunk` | `v3:11` | Bytes de audio. | Datos devueltos por streaming remoto. |
| `TrackInfoSeq` | `v3:12` | Lista de pistas. | Datos de retorno. |
| `TrackIdSeq` | `v3:33` | Lista de ids de pista. | Datos dentro de `Playlist`. |
| `Playlist` | `v3:35-42` | Datos de una playlist. | Tipo de datos. |
| `PlaylistSeq` | `v3:44` | Lista de playlists. | Datos de retorno. |
| `UserInfo` | `v3:51-57` | Datos de usuario autenticado. | Tipo de datos de sesión. |
| `PlaybackState` | `v3:96-100` | Estado enumerado del reproductor. | Tipo de datos. |
| `PlaybackStatus` | `v3:102-106` | Estado completo del render. | Tipo de datos. |
| `MediaServerPrxSeq` | `v3:141` | Lista de proxies `MediaServer*`. | Devuelta por `Directory`. |
| `MediaRenderPrxSeq` | `v3:142` | Lista de proxies `MediaRender*`. | Devuelta por `Directory`. |

### 8.2. Excepciones

| Excepción | Líneas | Uso defendible |
|---|---:|---|
| `Error` | `v3:14-17` | Base de errores de aplicación, con `item` opcional y `reason`. |
| `IOError` | `v3:19` | Problemas de fichero/lectura. |
| `BadIdentity` | `v3:20` | Identidad Ice inválida. En v3 queda más asociada a compatibilidad del streaming antiguo. |
| `BadReference` | `v3:21` | Proxy inválido o no alcanzable. |
| `PlayerError` | `v3:22` | Estado incorrecto del reproductor. |
| `StreamError` | `v3:23` | Flujo no abierto o error de stream. |
| `TrackError` | `v3:24` | Pista no encontrada o inválida. |
| `PlaylistError` | `v3:25` | Playlist inexistente, vacía o inconsistente. |
| `AuthError` | `v3:26` | Credenciales incorrectas, sesión cerrada o conflicto de sesión. |

### 8.3. Interfaces remotas finales

| Interfaz | Líneas | Quién la implementa en código | Papel |
|---|---:|---|---|
| `MusicLibrary` | `v3:28-31` | `MediaServerI` | Consultar pistas. |
| `PlaylistManager` | `v3:46-49` | `MediaServerI` | Consultar playlists. |
| `Session` | `v3:59-62` | `SecureStreamManagerI` | Consultar usuario y cerrar sesión. |
| `StreamManager` | `v3:64-65` | No debe usarse como API final. | Obsoleto/deprecated. |
| `SecureStreamManager` | `v3:67-71` | `SecureStreamManagerI` | Streaming autenticado. |
| `AuthManager` | `v3:76-80` | `MediaServerI` | Autenticación y factoría de sesión. |
| `MediaFinderListener` | `v3:83-86` | `MediaFinderListenerI` en `media_control.py` | Callback de resultados. |
| `MediaFinder` | `v3:89-92` | `MediaServerI` | Recibir búsquedas desde `FinderTopic`. |
| `MediaServer` | `v3:94` | `MediaServerI` | Objeto remoto principal del servidor. |
| `RenderConnectivity` | `v3:108-112` | `MediaRenderI` | Vincular/desvincular servidor y sesión. |
| `ContentManager` | `v3:115-120` | `MediaRenderI` | Cargar pista/playlist y consultar pista actual. |
| `PlaybackController` | `v3:123-130` | `MediaRenderI` | Controlar reproducción. |
| `MediaRender` | `v3:133` | `MediaRenderI` | Objeto remoto principal del render. |
| `AnnounceListener` | `v3:136-139` | `MediaDirectoryI`; usado también como tipo de publicador en server/render | Recibir anuncios de presencia. |
| `Directory` | `v3:145-148` | `MediaDirectoryI` | Consultar inventario. |
| `MediaDirectory` | `v3:150` | `MediaDirectoryI` | Servicio completo de directorio. |

---

## 9. Contraste general: enunciado / Slice / código

| Qué pide el enunciado | Qué declara Slice | Qué implementa el código | Riesgo en defensa | Cómo responder sin mentir |
|---|---|---|---|---|
| Hito 1: añadir `PlaylistManager` al servidor (`Hito1.md:9-15`) | `PlaylistManager` y `MediaServer extends ... PlaylistManager` (`v1:56-62`) | `MediaServerI` carga playlists y tiene `get_all_playlists()` / `get_playlist()` (`media_server.py:333-352`) | Bajo. | “El contrato y el servidor final incorporan playlists como parte del catálogo”. |
| Hito 1: `load_playlist()` en render (`Hito1.md:41-45`) | `load_playlist()` en `ContentManager` (`v1:88-90`, `v3:119-120`) | `MediaRenderI.load_playlist()` (`media_render.py:105`) | Bajo. | “El render carga la playlist porque es quien mantiene el estado de reproducción”. |
| Hito 1: pause/status/next/previous/repeat (`Hito1.md:49-65`) | Métodos en `PlaybackController` (`v1:97-102`, `v3:123-130`) | `MediaRenderI.pause/get_status/next/previous/set_repeat` | Bajo/medio según comportamiento concreto, se verá en Fase D. | “El contrato separa control de reproducción de gestión de contenido”. |
| Hito 2: reemplazar `StreamManager` por `SecureStreamManager` (`Hito2.md:3-8`) | `StreamManager` queda deprecated y vacío; `SecureStreamManager` aparece (`v2:66-75`) | Se implementa `SecureStreamManagerI`; quedan métodos antiguos en `MediaServerI` | Alto si se afirma que el streaming antiguo sigue siendo parte del contrato final. | “La API final defendible es la autenticada. Los métodos antiguos son residuales en la clase Python”. |
| Hito 2: `authenticate()` como factoría (`Hito2.md:62-68`) | `AuthManager.authenticate()` devuelve `SecureStreamManager*` (`v2:79-84`) | `MediaServerI.authenticate()` crea servant y lo añade al adapter (`media_server.py:358-441`) | Bajo. | “Aquí aparece claramente el patrón factoría de objetos remotos”. |
| Hito 3: búsqueda por `FinderTopic` (`Hito3.md:5-13`) | `MediaFinder` + `MediaFinderListener` (`v3:83-92`) | `MediaControl` publica búsqueda; `MediaServerI` responde al listener | Medio si se confunde respuesta con pub/sub. | “La petición va por IceStorm, la respuesta por callback Ice directo”. |
| Hito 3: directorio con `DiscoveryTopic` (`Hito3.md:15-21`) | `AnnounceListener`, `Directory`, `MediaDirectory` (`v3:135-150`) | `MediaDirectoryI` mantiene diccionarios y server/render anuncian por topic | Bajo/medio según despliegue. | “La interfaz y la implementación existen; el modo completo requiere arrancar IceStorm y el directorio”. |
| Hito 3: localizar recursos sin depender de configuración estática (`Hito3.md:1-4`) | Slice lo permite mediante finder y directory | En Fase B se vio que `media_control.py` demuestra finder/directorio pero el flujo principal sigue usando proxies estáticos | Alto si exageras. | “El mecanismo está implementado y demostrado, pero no integrado de extremo a extremo en la ruta principal de reproducción”. |

---

## 10. Relación con teoría de Sistemas Distribuidos

### 10.1. Slice como contrato remoto

Slice es el equivalente al IDL del sistema. Define el protocolo de aplicación a alto nivel. A partir de este contrato, Ice genera las clases de proxy y las clases base para servants. En Spotifice, todos los procesos cargan el contrato final con:

```python
Ice.loadSlice('-I{} spotifice_v3.ice'.format(Ice.getSliceDir()))
```

Evidencias:

- `media_server.py:16`
- `media_render.py:15`
- `media_control.py:17`
- `media_directory.py:20`

**Respuesta oral:** “El `.ice` es el punto de acuerdo entre procesos. Si una firma cambia en Slice, deben cambiar todos los clientes y servants que la usan”.

### 10.2. Objeto remoto, servant y proxy

Ejemplo con `MediaServer`:

| Concepto | En Spotifice |
|---|---|
| Interfaz remota | `interface MediaServer ...` en `spotifice_v3.ice:94` |
| Servant | `class MediaServerI(Spotifice.MediaServer)` en `media_server.py:112` |
| Adapter | `adapter = ic.createObjectAdapter("MediaServerAdapter")` en `media_server.py:560` |
| Identity | Se lee de `MediaServer.Identity` o UUID en `media_server.py:550-552` |
| Proxy | `server_proxy = Spotifice.MediaServerPrx.uncheckedCast(proxy)` en `media_server.py:567` |

**Punto de defensa:** el objeto remoto no “existe” solo por estar en Slice. Existe cuando el servant se registra en un adapter con una identity y se obtiene un proxy.

### 10.3. `checkedCast` y `uncheckedCast`

En el código aparecen ambos:

- `checkedCast` en `media_control.py:31` para validar proxies de configuración.
- `checkedCast` en `media_directory.py:57-70` para distinguir si un `Object*` anunciado es `MediaServer` o `MediaRender`.
- `uncheckedCast` en `media_server.py:567` al convertir el proxy recién creado por el propio adapter a `MediaServerPrx`.
- `uncheckedCast` en `media_control.py:168` para convertir el publicador de IceStorm en `MediaFinderPrx`.

**Cómo explicarlo:**

- `checkedCast` comprueba remotamente o mediante introspección que el objeto soporta la interfaz esperada. Es más seguro.
- `uncheckedCast` no comprueba, pero se usa cuando el programador ya sabe qué interfaz debe haber detrás del proxy, por ejemplo justo después de registrar un servant propio o al usar un publicador de IceStorm tipado conceptualmente por el topic.

### 10.4. Callback remoto

`MediaFinderListener` es el ejemplo claro de callback. El control no solo actúa como cliente; también aloja un servant para recibir respuestas.

**Error típico:** decir que `MediaControl` “no implementa ninguna interfaz remota”. Eso era cierto en la descripción base del proyecto, pero en la implementación final del Hito 3 `media_control.py` sí implementa `MediaFinderListenerI` para callbacks. Lo correcto es matizar:

> “MediaControl no es un servidor principal de la aplicación ni expone un servicio funcional como MediaServer o MediaRender, pero en Hito 3 sí aloja un servant de callback para recibir resultados de búsqueda”.

### 10.5. Publicación/suscripción con IceStorm

En v3 hay dos tipos de comunicación pub/sub:

| Topic | Interfaz usada | Quién publica | Quién se suscribe | Para qué sirve |
|---|---|---|---|---|
| `FinderTopic` | `MediaFinder` | `MediaControl` | `MediaServer` | Difundir búsquedas de pista/playlist. |
| `DiscoveryTopic` | `AnnounceListener` | `MediaServer` y `MediaRender` | `MediaDirectory` | Anunciar presencia o baja. |

**Punto fino:** IceStorm desacopla emisor y receptor. `MediaControl` no necesita conocer todos los servidores para preguntar quién tiene una pista. Publica en un topic y los servidores suscritos reciben la petición.

---

## 11. Preguntas típicas de defensa y respuestas modelo

### Preguntas fáciles

#### ¿Para qué sirve un fichero `.ice`?

Sirve para definir el contrato remoto de la aplicación: interfaces, operaciones, tipos de datos y excepciones. En Spotifice, los `.ice` indican qué operaciones puede invocar un cliente sobre `MediaServer`, `MediaRender`, `SecureStreamManager` o `MediaDirectory`. No contienen lógica, solo la especificación común que usan cliente y servidor.

#### ¿Qué diferencia hay entre `MediaServer` y `MediaServerI`?

`MediaServer` es la interfaz remota definida en Slice. `MediaServerI` es la clase Python que implementa esa interfaz como servant. El objeto remoto real aparece cuando una instancia de `MediaServerI` se registra en un `ObjectAdapter` con una identity, y a partir de ahí se obtiene un proxy `MediaServerPrx`.

#### ¿Qué versión Slice usa el proyecto final?

Los programas principales cargan `spotifice_v3.ice`: `media_server.py`, `media_render.py`, `media_control.py` y `media_directory.py`. Por tanto, la defensa debe centrarse en el contrato v3, usando v0, v1 y v2 para explicar la evolución por hitos.

#### ¿`TrackInfo` es un objeto remoto?

No. `TrackInfo` es un tipo de datos serializable con `id`, `title` y `filename`. Se devuelve en llamadas remotas, pero no tiene identidad Ice ni se registra en un adapter como servant.

### Preguntas medias

#### ¿Por qué `get_audio_chunk()` no es idempotente?

Porque leer un chunk modifica el estado del stream: avanza el puntero del fichero. Si se repite la llamada, puede devolver el siguiente fragmento, no el mismo. Por eso tiene sentido que `open_stream()` y `close_stream()` sean idempotentes, pero `get_audio_chunk()` no.

#### ¿Por qué en Hito 2 desaparece `media_render_id` de `get_audio_chunk()`?

Porque el `SecureStreamManager` ya representa una sesión concreta asociada a un render concreto. En v0/v1 el servidor necesitaba recibir la identidad del render en cada llamada, pero en v2 esa identidad queda encapsulada en el objeto de sesión. Es una mejora de diseño porque reduce parámetros repetidos y fuerza que el streaming pase por una sesión autenticada.

#### ¿Qué significa que `authenticate()` sea una factoría de objetos remotos?

Significa que al invocar `authenticate()` sobre el `MediaServer`, el servidor no solo devuelve datos, sino una referencia a otro objeto remoto: un `SecureStreamManager`. En la implementación se crea un servant `SecureStreamManagerI`, se registra en el adapter y se devuelve un proxy `SecureStreamManagerPrx` al cliente.

#### ¿Por qué `MediaFinder.find_track()` no devuelve directamente una pista?

Porque la búsqueda se difunde a través de IceStorm y puede haber varios servidores suscritos. Si el método devolviera un único resultado, no encajaría bien con múltiples respuestas. Por eso la operación recibe un `MediaFinderListener*` y cada servidor que tenga el recurso responde mediante callback.

#### ¿Qué diferencia hay entre `Directory` y `MediaDirectory`?

`Directory` es la interfaz de consulta para obtener servidores y renders activos. `MediaDirectory` hereda de `Directory` y de `AnnounceListener`, por lo que combina dos papeles: recibir anuncios por IceStorm y permitir consultas remotas directas del inventario.

### Preguntas difíciles

#### ¿La búsqueda de Hito 3 es invocación remota directa o publicación/suscripción?

La petición de búsqueda es publicación/suscripción: `MediaControl` invoca `find_track()` o `find_playlist()` sobre el publicador del `FinderTopic`, y IceStorm entrega esa invocación a los servidores suscritos. Pero la respuesta no vuelve por IceStorm: cada `MediaServer` que encuentra el recurso invoca directamente el callback `track_found()` o `playlist_found()` sobre el `MediaFinderListener` del cliente.

#### ¿Por qué `AnnounceListener.server_up()` recibe `Object*`?

Porque el mismo `DiscoveryTopic` sirve para anunciar objetos de distinto tipo: `MediaServer` y `MediaRender`. Al recibir un `Object*`, el directorio puede intentar un `checkedCast` a `MediaServerPrx` y luego a `MediaRenderPrx`. Es una forma flexible de usar un único canal de descubrimiento para varios tipos de objeto.

#### ¿Qué problema habría si dijeras que el proyecto final sigue usando `StreamManager`?

Sería impreciso. En `spotifice_v3.ice`, `StreamManager` está deprecated y vacío, y `MediaServer` ya no lo hereda. La ruta final correcta usa `AuthManager.authenticate()` y `SecureStreamManager`. Aunque el código conserva métodos Python antiguos de streaming, esos métodos no forman parte del contrato remoto final del `MediaServerPrx` v3.

#### ¿Por qué `MediaControl` puede recibir callbacks si inicialmente se decía que no implementaba interfaz remota?

Porque esa afirmación corresponde a la arquitectura base. En Hito 3, `MediaControl` aloja un servant `MediaFinderListenerI` para recibir respuestas de búsqueda. No lo convierte en un servidor principal como `MediaServer` o `MediaRender`, pero sí le da un papel de receptor de callbacks remotos.

### Preguntas trampa

#### ¿Entonces `MediaDirectory` sustituye a `MediaServer.Proxy` y `MediaRender.Proxy` en todo el flujo?

No completamente en la implementación actual. El contrato v3 y el directorio permiten descubrir proxies activos, y el código incluye una demo de directorio, pero el flujo principal de reproducción en `media_control.py` sigue usando `MediaServer.Proxy` y `MediaRender.Proxy` desde configuración. Lo defendería como mecanismo implementado y demostrable, pero no integrado de extremo a extremo en la ruta principal de reproducción.

#### ¿`SecureStreamManagerI` es local o remoto?

Las dos cosas, según desde dónde se mire. Como instancia Python dentro de `media_server.py`, el servant es local al proceso servidor. Pero cuando se registra en el adapter y se devuelve como `SecureStreamManagerPrx`, los demás procesos lo usan como objeto remoto. Además, sus llamadas internas a `MediaServerI.open_stream_secure()` son locales dentro del servidor.

#### ¿`checkedCast` siempre es necesario?

No. Es necesario o recomendable cuando partes de un proxy genérico o leído de configuración y quieres comprobar que realmente soporta la interfaz esperada. En cambio, si acabas de crear tú mismo el servant y sabes qué interfaz implementa, puedes usar `uncheckedCast`, como hace el servidor al convertir el proxy recién registrado en `MediaServerPrx`.

#### ¿Se puede decir que `FinderTopic` devuelve los resultados?

No. El topic distribuye las peticiones de búsqueda. Los resultados llegan mediante callbacks `MediaFinderListener`. Esa distinción es muy probable que la pregunte una profesora exigente.

---

## 12. Resumen de alta prioridad para memorizar

1. `spotifice_v0.ice`: base con `MusicLibrary`, `StreamManager`, `MediaServer`, `RenderConnectivity`, `ContentManager`, `PlaybackController` y `MediaRender`.
2. `spotifice_v1.ice`: añade playlists y control avanzado: `PlaylistManager`, `Playlist`, `PlaybackStatus`, `pause`, `get_status`, `next`, `previous`, `set_repeat`.
3. `spotifice_v2.ice`: cambia el modelo de streaming. `StreamManager` queda obsoleto y aparece `SecureStreamManager`, `Session`, `UserInfo` y `AuthManager.authenticate()` como factoría de objetos remotos.
4. `spotifice_v3.ice`: añade `MediaFinder`, `MediaFinderListener`, `AnnounceListener`, `Directory` y `MediaDirectory`.
5. En Hito 3, búsqueda = petición por IceStorm + respuesta por callback Ice directo.
6. En Hito 3, directorio = anuncios por `DiscoveryTopic` + consultas directas a `Directory`.
7. No confundas tipos de datos (`TrackInfo`, `Playlist`, `UserInfo`, `PlaybackStatus`) con objetos remotos.
8. No afirmes que el flujo principal ya usa descubrimiento dinámico de extremo a extremo si te basas en el código actual.
9. No afirmes que el contrato final expone streaming no autenticado por `MediaServer`; la ruta final defendible es `SecureStreamManager`.

---

## 13. Mini test final

### Pregunta 1

¿Qué diferencia hay entre `StreamManager` en v1 y `SecureStreamManager` en v2/v3?

**Respuesta esperada:** `StreamManager` gestionaba streaming indicando el `media_render_id` en cada operación. `SecureStreamManager` representa una sesión autenticada asociada a un render, por lo que sus operaciones ya no reciben `media_render_id`.

### Pregunta 2

¿Por qué `authenticate()` es una factoría de objetos remotos?

**Respuesta esperada:** porque valida credenciales y devuelve un proxy a un objeto remoto `SecureStreamManager`, creado o registrado por el servidor para esa sesión.

### Pregunta 3

¿Qué parte de la búsqueda usa IceStorm y qué parte no?

**Respuesta esperada:** la petición `find_track()`/`find_playlist()` va por `FinderTopic` mediante IceStorm. La respuesta `track_found()`/`playlist_found()` vuelve por callback Ice directo al `MediaFinderListener` del cliente.

### Pregunta 4

¿Por qué `AnnounceListener.server_up()` recibe `Object*`?

**Respuesta esperada:** porque se anuncian tanto `MediaServer` como `MediaRender` en el mismo `DiscoveryTopic`. El directorio recibe un proxy genérico y lo clasifica con `checkedCast`.

### Pregunta 5

¿`MediaControl` implementa alguna interfaz remota?

**Respuesta esperada:** en la arquitectura base no era un servidor principal, pero en Hito 3 sí implementa `MediaFinderListener` como servant de callback para recibir resultados de búsqueda.

### Pregunta 6

¿Puedes decir que el proyecto final usa IceGrid?

**Respuesta esperada:** no a partir del contrato Slice ni del código revisado en esta fase. El contrato usa Ice e IceStorm en Hito 3, pero IceGrid sería una capa de despliegue/localización que no aparece en estos `.ice`.

### Pregunta 7

¿Qué interfaz remota implementa `media_directory.py`?

**Respuesta esperada:** implementa `MediaDirectory`, que hereda de `AnnounceListener` y `Directory`. Por tanto, puede recibir anuncios y responder consultas de inventario.

### Pregunta 8

¿Qué error sería decir que `Playlist` es un objeto remoto?

**Respuesta esperada:** `Playlist` es un `struct`, un tipo de datos que viaja en llamadas remotas. No tiene identity ni servant propio.

---

## 14. Cierre de la Fase C

Con esta fase ya puedes defender la evolución del contrato distribuido de Spotifice desde la versión base hasta Hito 3. La idea más importante es que cada versión no solo añade funciones, sino que cambia la forma de distribuir responsabilidades:

- v0: streaming básico por identidad de render.
- v1: estado de reproducción enriquecido y playlists.
- v2: sesión autenticada y factoría de objetos remotos.
- v3: pub/sub, callbacks y directorio.

La siguiente fase lógica es la **FASE D — Revisión exhaustiva del código principal**, empezando por `media_server.py`, porque es el fichero que concentra biblioteca, playlists, autenticación, sesiones seguras, finder y anuncios de presencia.
