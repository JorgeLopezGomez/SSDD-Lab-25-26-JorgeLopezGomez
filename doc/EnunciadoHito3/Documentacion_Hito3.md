# Documentación Hito 3 - Spotifice

## Índice

1. [Introducción](#introduccion)
2. [Arquitectura](#arquitectura)
3. [Servicio de Búsqueda de Medios](#servicio-de-busqueda-de-medios)
4. [Servicio de Directorio](#servicio-de-directorio)
5. [Propiedades de Configuración](#propiedades-de-configuracion)
6. [Guía de Uso](#guia-de-uso)
7. [Tests](#tests)

---

## Introducción

El Hito 3 dota a Spotifice de mecanismos de **búsqueda y descubrimiento de objetos** distribuido, permitiendo que:

- Los clientes localicen recursos (tracks y playlists) sin configuraciones estáticas
- Los servidores anuncien su disponibilidad en tiempo real
- Un directorio centralizado mantenga un inventario de objetos activos

Para implementar estas funcionalidades se utiliza **IceStorm** como sistema de publicación-suscripción.
---

## Arquitectura

### Componentes

```
                                    IceStorm
                                       |
                    +------------------+------------------+
                    |                  |                  |
              DiscoveryTopic      FinderTopic             |
                    |                  |                  |
    +---------------+------------------+------------------+
    |               |                  |                  |
    v               v                  v                  v
+--------+    +---------+        +---------+        +---------+
|MediaDir|    |MediaServ|        |MediaServ|        |MediaRend|
|ectory  |<---|er 1     |        |er 2     |        |er       |
+--------+    +---------+        +---------+        +---------+
    ^               |                  |
    |               +------------------+
    |                        |
    v                        v
+--------+            +-----------+
|Directory|           |MediaFinder|
|Interface|           |Listener   |
+--------+            +-----------+
    ^                        ^
    |                        |
    +------------------------+
                |
           MediaControl
```

### Flujo de Comunicación

1. **Anuncios (Discovery)**:
   - `MediaServer` y `MediaRender` publican `server_up()` periódicamente al `DiscoveryTopic`
   - `MediaDirectory` está suscrito y actualiza su inventario
   - Al cerrar, publican `server_down()` para anunciar su baja

2. **Búsqueda (Finder)**:
   - `MediaControl` publica `find_track()` o `find_playlist()` al `FinderTopic`
   - Todos los `MediaServer` suscritos reciben la petición
   - Si tienen el recurso, responden vía `MediaFinderListener`

---

## Servicio de Búsqueda de Medios

### Interfaces Slice

```ice
interface MediaFinderListener {
    void track_found(TrackInfo track_info, MediaServer* media_server);
    void playlist_found(Playlist playlist, MediaServer* media_server);
};

interface MediaFinder {
    void find_track(string track_id, MediaFinderListener* listener);
    void find_playlist(string playlist_id, MediaFinderListener* listener);
};
```

### Implementación en MediaServer

El `MediaServer` implementa `MediaFinder` y se suscribe al `FinderTopic`:

```python
def find_track(self, track_id, listener, current=None):
    if track_id in self.tracks:
        track_info = self.tracks[track_id]
        listener.track_found(track_info, self.server_proxy)

def find_playlist(self, playlist_id, listener, current=None):
    if playlist_id in self.playlists:
        playlist = self.playlists[playlist_id]
        listener.playlist_found(playlist, self.server_proxy)
```

### Implementación en MediaControl

El cliente implementa `MediaFinderListener` para recibir respuestas:

```python
class MediaFinderListenerI(Spotifice.MediaFinderListener):
    def track_found(self, track_info, media_server, current=None):
        print(f"Track '{track_info.title}' encontrado")
    
    def playlist_found(self, playlist, media_server, current=None):
        print(f"Playlist '{playlist.name}' encontrada")
```

---

## Servicio de Directorio

### Interfaces Slice

```ice
interface AnnounceListener {
    void server_up(Object* proxy);
    void server_down(Object* proxy);
};

interface Directory {
    MediaServerPrxSeq get_media_servers();
    MediaRenderPrxSeq get_media_renders();
};

interface MediaDirectory extends AnnounceListener, Directory {};
```

### Implementación (media_directory.py)

El `MediaDirectory`:

1. Se suscribe al `DiscoveryTopic` como `AnnounceListener`
2. Mantiene diccionarios de servidores y renders registrados
3. Ofrece la interfaz `Directory` para consultas de clientes

```python
class MediaDirectoryI(Spotifice.MediaDirectory):
    def __init__(self):
        self._media_servers = {}  # identity -> proxy
        self._media_renders = {}

    def server_up(self, proxy, current=None):
        # Registrar el servidor segun su tipo
        
    def server_down(self, proxy, current=None):
        # Eliminar el servidor del registro
        
    def get_media_servers(self, current=None):
        return list(self._media_servers.values())
        
    def get_media_renders(self, current=None):
        return list(self._media_renders.values())
```

### Anuncios Periódicos

Los servidores y renders envían anuncios periódicos usando un hilo dedicado:

```python
class AnnouncerThread(threading.Thread):
    def run(self):
        while not self._stop_event.wait(self.interval_secs):
            self.announce_publisher.server_up(self.server_proxy)
```

---

## Propiedades de Configuración

### MediaDirectory

| Propiedad | Descripción | Valor por defecto |
|-----------|-------------|-------------------|
| `MediaDirectory.Identity` | Identidad del objeto | `directory` |
| `IceStorm.TopicManager.Proxy` | Proxy del TopicManager | (requerido) |
| `Discovery.TopicName` | Nombre del topic de anuncios | `DiscoveryTopic` |

### MediaServer

| Propiedad | Descripción | Valor por defecto |
|-----------|-------------|-------------------|
| `MediaServer.Identity` | Identidad del objeto | UUID aleatorio |
| `IceStorm.TopicManager.Proxy` | Proxy del TopicManager | (opcional) |
| `Discovery.TopicName` | Topic para anuncios | `DiscoveryTopic` |
| `Discovery.AnnounceIntervalSecs` | Intervalo de anuncios | `15` |
| `Finder.TopicName` | Topic para busquedas | `FinderTopic` |

### MediaRender

| Propiedad | Descripción | Valor por defecto |
|-----------|-------------|-------------------|
| `MediaRender.Identity` | Identidad del objeto | UUID aleatorio |
| `IceStorm.TopicManager.Proxy` | Proxy del TopicManager | (opcional) |
| `Discovery.TopicName` | Topic para anuncios | `DiscoveryTopic` |
| `Discovery.AnnounceIntervalSecs` | Intervalo de anuncios | `15` |

### MediaControl

| Propiedad | Descripción | Valor por defecto |
|-----------|-------------|-------------------|
| `MediaDirectory.Proxy` | Proxy del directorio | (opcional) |
| `IceStorm.TopicManager.Proxy` | Proxy del TopicManager | (opcional) |
| `Finder.TopicName` | Topic para búsquedas | `FinderTopic` |
---

## Guía de Uso

### Uso sin IceStorm (Retrocompatible)

El sistema es **retrocompatible**: si no se configura `IceStorm.TopicManager.Proxy`, las funcionalidades del Hito 3 se deshabilitan automáticamente y el sistema funciona como en el Hito 2.

```bash
# Ejecutar con tmux (modo Hito 2)
./run.sh
```

### Uso con IceStorm (Funcionalidad Completa)

Para probar todas las funcionalidades del Hito 3, se necesita IceStorm corriendo.

#### 1. Preparar el entorno

```bash
# Descargar archivos de audio (si no existen)
make

# Crear directorio para la base de datos de IceStorm
mkdir -p /tmp/icestorm-db
```

#### 2. Iniciar IceStorm

```bash
icebox --Ice.Config=icebox.config
```

**icebox.config**:
```
IceBox.ServiceManager.Endpoints=tcp -p 10011
IceBox.Service.IceStorm=IceStormService,37:createIceStorm --Ice.Config=icestorm.config
```

**icestorm.config**:
```
IceStorm.TopicManager.Endpoints=tcp -p 10010
IceStorm.InstanceName=IceStorm
IceStorm.Publish.Endpoints=tcp -p 10012
IceStorm.LMDB.Path=/tmp/icestorm-db
```

#### 3. Iniciar los Servicios (en terminales separadas)

```bash
# Terminal 1: MediaDirectory
./media_directory.py directory_icestorm.config

# Terminal 2: MediaServer
./media_server.py server_icestorm.config

# Terminal 3: MediaRender
./media_render.py render_icestorm.config

# Terminal 4: MediaControl (demo)
./media_control.py control_icestorm.config
```

### Archivos de Configuración con IceStorm

**directory_icestorm.config**:
```
MediaDirectoryAdapter.Endpoints = tcp -p 10002
MediaDirectory.Identity = directory
IceStorm.TopicManager.Proxy = IceStorm/TopicManager:tcp -p 10010
Discovery.TopicName = DiscoveryTopic
```

**server_icestorm.config**:
```
MediaServerAdapter.Endpoints = tcp -p 10000
MediaServer.Content = media
MediaServer.Playlists = playlists
MediaServer.UsersFile = users.json
MediaServer.Identity = mediaServer1
IceStorm.TopicManager.Proxy = IceStorm/TopicManager:tcp -p 10010
Discovery.TopicName = DiscoveryTopic
Discovery.AnnounceIntervalSecs = 5
Finder.TopicName = FinderTopic
```

**render_icestorm.config**:
```
MediaRenderAdapter.Endpoints = tcp -p 10001
MediaRender.Identity = mediaRender1
IceStorm.TopicManager.Proxy = IceStorm/TopicManager:tcp -p 10010
Discovery.TopicName = DiscoveryTopic
Discovery.AnnounceIntervalSecs = 5
```

**control_icestorm.config**:
```
MediaServer.Proxy = mediaServer1:tcp -p 10000
MediaRender.Proxy = mediaRender1:tcp -p 10001
MediaDirectory.Proxy = directory:tcp -p 10002
MediaControlAdapter.Endpoints = tcp -p 10003
IceStorm.TopicManager.Proxy = IceStorm/TopicManager:tcp -p 10010
Finder.TopicName = FinderTopic
```

## Tests

### Ejecutar Tests

```bash
make test
# o
pytest -v test
```

### Tests del Hito 3

Los tests están en `test/test_media_directory.py` e incluyen:

| Clase de Test | Descripción |
|---------------|-------------|
| `TestMediaDirectory` | Tests básicos del directorio (existe, listas vacías) |
| `TestMediaDirectoryWithServer` | Registro/baja manual de servidores |
| `TestMediaFinder` | Verifica que MediaServer implementa MediaFinder |
| `TestMediaFinderWithListener` | Búsqueda de tracks/playlists existentes e inexistentes |
| `TestIdentityConfiguration` | Identidades configurables (`MediaServer.Identity`) |
| `TestRenderWithDirectory` | Registro de MediaRender en directorio |

### Resultado de Tests

```
$ make test
pytest -v test
=========================================================== test session starts
collected 73 items

test/test_media_directory.py::TestMediaDirectory::test_directory_exists PASSED
test/test_media_directory.py::TestMediaDirectory::test_get_media_renders_empty PASSED
test/test_media_directory.py::TestMediaDirectory::test_get_media_servers_empty PASSED
test/test_media_directory.py::TestMediaDirectory::test_server_up_and_down PASSED
test/test_media_directory.py::TestMediaDirectoryWithServer::test_manual_server_registration PASSED
test/test_media_directory.py::TestMediaDirectoryWithServer::test_manual_server_unregistration PASSED
test/test_media_directory.py::TestMediaFinder::test_server_implements_media_finder PASSED
test/test_media_directory.py::TestMediaFinderWithListener::test_find_playlist_existing PASSED
test/test_media_directory.py::TestMediaFinderWithListener::test_find_playlist_not_existing PASSED
test/test_media_directory.py::TestMediaFinderWithListener::test_find_track_existing PASSED
test/test_media_directory.py::TestMediaFinderWithListener::test_find_track_not_existing PASSED
test/test_media_directory.py::TestIdentityConfiguration::test_server_custom_identity PASSED
test/test_media_directory.py::TestRenderWithDirectory::test_manual_render_registration PASSED
... (60 tests adicionales de Hitos 1 y 2)

=========================================================== 73 passed in 2.30s
```

### Cobertura de Tests

Los tests verifican:

1. ✅ Creación y acceso al directorio
2. ✅ Registro y baja de servidores/renders
3. ✅ Búsqueda de tracks existentes e inexistentes
4. ✅ Búsqueda de playlists existentes e inexistentes
5. ✅ Identidades configurables
6. ✅ Funcionamiento sin IceStorm (retrocompatibilidad)
7. ✅ No rompe tests de Hitos 1 y 2

---

## Consideraciones Técnicas

### Thread Safety

- `MediaDirectoryI` usa `threading.Lock` para proteger los diccionarios
- `MediaFinderListenerI` usa locks y eventos para sincronización
- `AnnouncerThread` usa `threading.Event` para parada limpia

### Manejo de Errores

- Los métodos `find_track` y `find_playlist` no lanzan excepciones
- Los errores de comunicación se registran vía logging
- Si IceStorm no está disponible, se registra un warning y se continúa

### Compatibilidad

- El sistema funciona sin IceStorm (modo Hito 2)
- Las interfaces existentes no se modifican
- Los tests de Hitos anteriores siguen funcionando (73 tests totales)

### Cleanup al Cerrar

Al cerrar los servicios:
1. Se detiene el hilo de anuncios periódicos
2. Se envía `server_down()` al `DiscoveryTopic`
3. Se desuscribe del topic correspondiente

---

## Archivos Modificados/Creados

| Archivo | Cambios |
|---------|---------|
| `media_directory.py` | **Nuevo** - Servicio de directorio |
| `media_server.py` | Añadido `MediaFinder`, anuncios IceStorm |
| `media_render.py` | Añadido anuncios IceStorm |
| `media_control.py` | Demo de directorio y búsqueda |
| `directory.config` | **Nuevo** - Config del directorio |
| `directory_icestorm.config` | **Nuevo** - Config con IceStorm |
| `server_icestorm.config` | **Nuevo** - Config servidor con IceStorm |
| `render_icestorm.config` | **Nuevo** - Config render con IceStorm |
| `control_icestorm.config` | **Nuevo** - Config control con IceStorm |
| `icebox.config` | **Nuevo** - Config IceBox |
| `icestorm.config` | **Nuevo** - Config IceStorm |
| `test/test_media_directory.py` | **Nuevo** - 13 tests del Hito 3 |

---

## Autor

**Jorge López Gómez** - Enero 2026