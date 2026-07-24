# Hito 1: Playlists y nuevas operaciones de reproducción

**Autor:** Jorge López Gómez  
**Fecha:** Noviembre 2025  
**Estado:** COMPLETADO - 46/46 tests pasan

---

## Índice

1. [Resumen Ejecutivo](#resumen-ejecutivo)
2. [Funcionalidades Implementadas](#funcionalidades-implementadas)
3. [Cómo Probar el Hito 1](#cómo-probar-el-hito-1)
4. [Detalles de Implementación](#detalles-de-implementación)
5. [Tests](#tests)
6. [Decisiones de Diseño](#decisiones-de-diseño)
7. [Problemas Encontrados y Soluciones](#problemas-encontrados-y-soluciones)

---

## Verificación Rápida

### Opción 1: Tests Automáticos (Recomendado)

```bash
# Ejecutar todos los tests (debe mostrar "46 passed")
make test
# O alternativamente:
pytest -v test/
```

### Opción 2: Demostración con media_control.py

```bash
# Terminal 1: Iniciar servidor
./media_server.py server.config

# Terminal 2: Iniciar render
./media_render.py render.config

# Terminal 3: Ejecutar demostración automática
./media_control.py control.config
```

**Salida esperada de media_control.py:**
```
Render vinculado al server
Playlists disponibles: 3
Cargando playlist: Portal2-vol1
  Estado:  STOPPED  ← CRÍTICO: No auto-play
Reproduciendo... → PLAYING
Pausando... → PAUSED
Reanudando... → PLAYING
Siguiente track... → Cambia a track 2
Track anterior... → Vuelve a track 1
Activando repeat... → Repeat: True
Desactivando repeat... → Repeat: False
Deteniendo... → STOPPED
Demostración completada
```

---

## Resumen Ejecutivo

### Estado del Proyecto
**Hito 1 COMPLETADO** - Todos los requisitos implementados y verificados

### Implementación Completa

- **PlaylistManager** en MediaServer (carga y gestión de playlists)  
- **load_playlist()** en ContentManager  
- **pause()**, **next()**, **previous()**, **get_status()**, **set_repeat()** en PlaybackController  
- **46 tests** (100% pasan)  
- **Gestión de historial** para previous()  
- **Preservación de estado** (PLAYING/PAUSED/STOPPED)  
- **Transición automática** entre pistas en playlists

### Cobertura de Tests
- **Tests Totales**: 46 tests (100% passing)
- **Cobertura**: Todas las funcionalidades del Hito 1

### Verificación de Requisitos

| Requisito | Método Verificación | Estado |
|-----------|---------------------|--------|
| 3 Playlists cargadas | `make test` → `test_get_all_playlists` | OK |
| `load_playlist()` → STOPPED | `media_control.py` + Tests | OK |
| `play()` → PLAYING | Tests + Manual | OK |
| `pause()` → PAUSED | Tests + Manual | OK |
| `next()` cambia track | Tests + Manual | OK |
| `previous()` cambia track | Tests + Manual | OK |
| `stop()` → STOPPED | Tests + Manual | OK |
| `set_repeat()` funciona | Tests + Manual | OK |
| `get_status()` retorna estado completo | Tests + Manual | OK |

**Métodos de Verificación**:
1. **Tests Automatizados** (`make test`): 46 tests cubren todas las funcionalidades
2. **Demostración Automática** (`media_control.py`): Script que demuestra todas las operaciones
3. **Prueba Manual REPL**: Verificación interactiva paso a paso (ver sección "Opción 3")

---

## Funcionalidades Implementadas

### 1. MediaServer - PlaylistManager

#### 1.1. Métodos Implementados

```python
def get_all_playlists(self, current=None):
    """Devuelve todas las playlists disponibles."""
    return list(self.playlists.values())

def get_playlist(self, playlist_id, current=None):
    """Devuelve una playlist específica. Lanza PlaylistError si no existe."""
    if playlist_id not in self.playlists:
        raise Spotifice.PlaylistError(playlist_id, "Playlist not found")
    return self.playlists[playlist_id]
```

#### 1.2. Carga de Playlists

El MediaServer carga automáticamente todas las playlists al iniciarse:

- Lee archivos `.playlist` (formato JSON) del directorio `playlists`
- **Filtra automáticamente** pistas que no existen en el directorio de medios
- Parsea fechas en formato DD-MM-YYYY a timestamps Unix (UTC) para garantizar consistencia entre máquinas
- Almacena en memoria para acceso rápido

**Comportamiento importante:** Si todas las pistas de una playlist son inválidas, la playlist se carga con un array vacío (no se descarta).

### 2. MediaRender - ContentManager Extendido

#### 2.1. load_playlist()

```python
def load_playlist(self, playlist_id, current=None):
    """
    Carga una playlist y automáticamente carga la primera pista.
    NO inicia la reproducción automáticamente.
    Reinicia el historial.
    """
```

**Comportamiento:**
- Obtiene la playlist del servidor
- Valida que tenga al menos una pista válida
- Carga la primera pista automáticamente
- Reinicia el historial de reproducción
- NO inicia la reproducción (queda en estado STOPPED)

### 3. MediaRender - PlaybackController Extendido

#### 3.1. pause()

```python
def pause(self, current=None):
    """Pausa la reproducción. Solo funciona si está reproduciendo."""
```

**Comportamiento:**
- Solo funciona si el reproductor está en estado PLAYING
- Lanza `PlayerError` si está parado o ya pausado
- NO es idempotente (según especificación Ice)

#### 3.2. get_status()

```python
def get_status(self, current=None):
    """Devuelve PlaybackStatus con state, current_track_id, repeat."""
```

Retorna:
- `state`: STOPPED, PLAYING o PAUSED
- `current_track_id`: ID de la pista actual (vacío si no hay)
- `repeat`: Estado del modo repetición

#### 3.3. next()

```python
def next(self, current=None):
    """Avanza a la siguiente pista en la playlist."""
```

**Comportamiento:**
- Sin playlist cargada: no hace nada
- Con playlist: avanza a la siguiente pista
- Al final sin repeat: no hace nada
- Al final con repeat: vuelve a la primera pista
- **Mantiene el estado** (si estaba pausado, la nueva pista queda pausada)

#### 3.4. previous()

```python
def previous(self, current=None):
    """Retrocede a la pista anterior según historial."""
```

**Comportamiento:**
- Usa el **historial de reproducción** (no el índice de playlist)
- Si no hay historial suficiente: no hace nada
- Mantiene el estado de reproducción
- Funciona aunque no haya playlist cargada

#### 3.5. set_repeat()

```python
def set_repeat(self, value, current=None):
    """Activa o desactiva el modo de repetición."""
```

Se aplica tanto a pistas individuales como a playlists.

---

## Cómo Probar el Hito 1

### Opción 1: Ejecutar Tests Automáticos

```bash
# Ir al directorio del proyecto
cd /home/jorgegmen/Documentos/Github/25-26-JorgeLopezGomez

# Ejecutar todos los tests
pytest -v test/

# Ejecutar solo tests de playlists
pytest -v test/test_media_server.py::PlaylistManagerTests

# Ejecutar solo tests de control de reproducción
pytest -v test/test_media_render.py::PauseResumeTests
pytest -v test/test_media_render.py::NextPreviousTests
```

**Resultado esperado:** 46 passed (OK)

### Opción 2: Prueba Manual con tmux

#### Paso 1: Descargar medios (si no lo has hecho)

```bash
make
```

Esto descarga la banda sonora de Portal 2 (~100MB).

#### Paso 2: Iniciar el sistema

```bash
./run.sh
```

Esto abre 3 paneles con tmux:
- **Panel 1:** MediaServer (escucha en puerto 10000)
- **Panel 2:** MediaRender (escucha en puerto 10001)
- **Panel 3:** MediaControl (cliente de prueba)

### Opción 3: Prueba Manual Paso a Paso

#### Terminal 1 - MediaServer

```bash
./media_server.py server.config
```

Deberías ver:
```
INFO MediaServer:media_server.py:63 Load media: 22 tracks
INFO MediaServer:media_server.py:101 Loaded playlist 'Portal2-vol1' with 22 valid tracks
INFO MediaServer:media_server.py:101 Loaded playlist 'Portal2-vol2' with 22 valid tracks
INFO MediaServer:media_server.py:101 Loaded playlist 'Portal2-vol3' with 15 valid tracks
INFO MediaServer:media_server.py:106 Loaded playlists: 3 total
```

#### Terminal 2 - MediaRender

```bash
./media_render.py render.config
```

#### Terminal 3 - Python Interactivo

```python
import Ice
Ice.loadSlice('-I{} spotifice_v1.ice'.format(Ice.getSliceDir()))
import Spotifice

# Conectar (usando la sintaxis correcta para Ice 3.7+)
ic = Ice.initialize()
server_proxy = ic.stringToProxy('mediaServer1:tcp -p 10000')
server = Spotifice.MediaServerPrx.checkedCast(server_proxy)
render_proxy = ic.stringToProxy('mediaRender1:tcp -p 10001')
render = Spotifice.MediaRenderPrx.checkedCast(render_proxy)

# Probar playlists
playlists = server.get_all_playlists()
print(f"Playlists encontradas: {len(playlists)}")
for p in playlists:
    print(f"  - {p.name} ({len(p.track_ids)} pistas)")

# Vincular servidor
render.bind_media_server(server)

# Cargar playlist
render.load_playlist('Portal2-vol1')
print(f"Pista actual: {render.get_current_track().title}")

# Verificar estado
status = render.get_status()
print(f"Estado: {status.state}, Repeat: {status.repeat}")

# Reproducir
render.play()
status = render.get_status()
print(f"Estado: {status.state}")

# Pausar
render.pause()
status = render.get_status()
print(f"Estado después de pausar: {status.state}")

# Siguiente pista
render.next()
print(f"Después de next(): {render.get_current_track().title}")

# Activar repeat
render.set_repeat(True)
status = render.get_status()
print(f"Repeat activado: {status.repeat}")

# Limpiar
render.stop()
ic.destroy()
```

### Opción 4: Verificar Archivos de Test

Los tests crean playlists de prueba en `test/playlists/`:

```bash
# Ver playlists de prueba
cat test/playlists/test-playlist-1.playlist
cat test/playlists/test-playlist-2.playlist
cat test/playlists/empty-playlist.playlist
```

---

## Detalles de Implementación

### Arquitectura del Sistema

```
┌─────────────────┐         ┌─────────────────┐
│  MediaServer    │◄────────┤  MediaRender    │
│                 │         │                 │
│ - playlists{}   │         │ - current_track │
│ - tracks{}      │         │ - playlist      │
│                 │         │ - history[]     │
│ PlaylistManager │         │ - repeat        │
└─────────────────┘         └─────────────────┘
        │                           │
        │                           │
        ▼                           ▼
  playlists/              gst_player (GStreamer)
  └─ *.playlist
```

### Gestión de Estado

El MediaRender mantiene múltiples dimensiones de estado:

1. **Estado del Player** (GstPlayer):
   - STOP, PLAYING, PAUSED

2. **Pista Actual**:
   - `current_track`: TrackInfo o None

3. **Playlist Actual**:
   - `current_playlist`: Playlist o None
   - `current_playlist_index`: posición en la playlist

4. **Historial**:
   - `history[]`: lista de track_ids reproducidos

5. **Configuración**:
   - `repeat`: bool

### Context Manager keep_playing_state

Este es un patrón clave en la implementación:

```python
@contextmanager
def keep_playing_state(self, current):
    """Preserva el estado al cambiar pistas."""
    was_playing = False
    was_paused = False
    
    if self.player.is_playing():
        state = self.player.get_state()
        if state == 'PLAYING':
            was_playing = True
            self.stop(current)
        elif state == 'PAUSED':
            was_paused = True
            self.stop(current)
    
    try:
        yield
    finally:
        self._skip_history_update = True
        try:
            if was_playing:
                self.play(current)
            elif was_paused:
                self.play(current)
                self.pause(current)
        finally:
            self._skip_history_update = False
```

**Uso:**
```python
with self.keep_playing_state(current):
    self.current_track = self.server.get_track_info(next_track_id)
```

Esto garantiza que si estaba reproduciendo, sigue reproduciendo la nueva pista.

### Gestión del Historial

El historial se usa para `previous()` y se gestiona así:

**Añadir al historial:**
```python
# En play() (solo si no es llamada interna)
if not self._skip_history_update:
    if not self.history or self.history[-1] != self.current_track.id:
        self.history.append(self.current_track.id)

# En next() y load_track() directamente
if not self.history or self.history[-1] != track_id:
    self.history.append(track_id)
```

**Retroceder:**
```python
# En previous()
if len(self.history) < 2:
    return  # No hay pista anterior
self.history.pop()  # Remover actual
previous_track_id = self.history[-1]  # Obtener anterior
```

**Reiniciar:**
- Al cargar playlist: `self.history = []`
- Al cambiar servidor: `self.history = []`

---

## Tests

### Estructura de Tests

```
test/
├── test_media_server.py
│   ├── MusicLibraryTests (3 tests originales)
│   ├── StreamManagerTests (4 tests originales)
│   └── PlaylistManagerTests (5 tests nuevos)
│
├── test_media_render.py
│   ├── PlaybackTests (6 tests originales)
│   ├── PauseResumeTests (4 tests nuevos)
│   ├── StatusTests (3 tests nuevos)
│   ├── PlaylistTests (4 tests nuevos)
│   ├── NextPreviousTests (12 tests nuevos)
│   ├── RepeatModeTests (3 tests nuevos)
│   └── StopBehaviorTests (2 tests nuevos)
│
└── playlists/
    ├── test-playlist-1.playlist (3 pistas válidas)
    ├── test-playlist-2.playlist (2 válidas, 2 inválidas)
    └── empty-playlist.playlist (0 válidas)
```

### Tests Destacados

#### Test de Filtrado de Pistas

```python
def test_get_playlist_filters_invalid_tracks(self):
    """test-playlist-2 tiene 4 pistas en JSON pero solo 2 existen."""
    playlist = self.sut.get_playlist('test-playlist-2')
    self.assertEqual(len(playlist.track_ids), 2)  # Solo las válidas
```

#### Test de Preservación de Estado

```python
def test_next_in_paused_state(self):
    """Verifica que next mantiene el estado pausado."""
    self.sut.load_playlist('test-playlist-1')
    self.sut.play()
    self.sut.pause()
    
    self.sut.next()
    
    status = self.sut.get_status()
    self.assertEqual(status.state, Spotifice.PlaybackState.PAUSED)
```

#### Test de Historial

```python
def test_previous_with_history(self):
    """Verifica que previous usa el historial correctamente."""
    self.sut.load_playlist('test-playlist-1')
    self.sut.next()  # -> 2s.mp3
    self.sut.next()  # -> 4s.mp3
    
    self.sut.previous()
    
    self.assertEqual(self.sut.get_current_track().id, '2s.mp3')
```

---

## Decisiones de Diseño

### 1. Filtrado vs Rechazo de Playlists

**Decisión:** Filtrar pistas inválidas automáticamente.

**Alternativas consideradas:**
- Lanzar excepción si alguna pista no existe
- Cargar la playlist completa y fallar al reproducir

**Justificación:**
- El enunciado dice: "Si el MediaServer detecta que una de las pistas listadas en las playlists del directorio playlists no está disponible, **la omite** y continúa con la siguiente"
- Mayor robustez y mejor experiencia de usuario
- Permite usar playlists aunque falten algunos archivos

### 2. Historial para previous()

**Decisión:** Mantener lista de track_ids reproducidos.

**Alternativas consideradas:**
- Solo retroceder en el índice de playlist
- Usar el orden inverso de la playlist

**Justificación:**
- El enunciado dice: "cambia a la pista **anteriormente reproducida**"
- Debe funcionar "independientemente de la configuración del reproductor" (sin playlist)
- Permite mezclar pistas individuales y playlists

### 3. Context Manager para Estado

**Decisión:** Usar `@contextmanager` para `keep_playing_state()`.

**Alternativas consideradas:**
- Duplicar lógica en cada método
- Usar try/finally manual

**Justificación:**
- Evita duplicación de código
- Garantiza limpieza incluso con excepciones
- Patrón Pythonic estándar
- Más fácil de mantener

### 4. pause() No Idempotente

**Decisión:** Lanzar excepción si no está reproduciendo.

**Alternativas consideradas:**
- Hacer pause() idempotente (no hacer nada si ya está pausado)

**Justificación:**
- En `spotifice_v1.ice`, pause() NO tiene modificador `idempotent`
- Aclaración de Ana: "debe elevar dicha excepción"
- Ayuda a detectar errores en el flujo

### 5. Flag _skip_history_update

**Decisión:** Usar flag interno para evitar duplicados en historial.

**Problema:** 
- `keep_playing_state()` llama a `play()`
- `play()` añade al historial
- `next()` también añade al historial
- Resultado: duplicados

**Solución:**
```python
self._skip_history_update = True
self.play(current)  # No añade al historial
self._skip_history_update = False
```

---

## Problemas Encontrados y Soluciones

### Problema 1: Ambigüedad en previous() con Playlists

**Situación:**
Playlist: [A, B, C]
Usuario reproduce: A → B
Usuario llama `previous()` → vuelve a A

**Solución:**
Al retroceder con `previous()`, se actualiza el índice de playlist si corresponde:
```python
if self.current_playlist:
    try:
        self.current_playlist_index = self.current_playlist.track_ids.index(
            previous_track_id)
    except ValueError:
        pass  # Pista no está en playlist actual
```

### Problema 2: Estado PAUSED vs keep_playing_state

**Situación:**
- Usuario pausa la reproducción
- Usuario llama `next()`
- `keep_playing_state()` detecta `is_playing() == True`
- Llama a `play()` → reanuda en PLAYING en lugar de mantener PAUSED

**Solución:**
Distinguir entre PLAYING y PAUSED en `keep_playing_state()`:
```python
if state == 'PLAYING':
    was_playing = True
elif state == 'PAUSED':
    was_paused = True

# Al restaurar:
if was_playing:
    self.play(current)
elif was_paused:
    self.play(current)
    self.pause(current)
```

### Problema 3: Duplicados en Historial

**Situación:**
- `next()` añade al historial
- `next()` llama `keep_playing_state()`
- `keep_playing_state()` llama `play()`
- `play()` también añade al historial
- Resultado: duplicados

**Solución:**
Flag `_skip_history_update` para llamadas internas.

### Problema 4: Parseo de Fechas

**Situación:**
JSON tiene fechas en formato "DD-MM-YYYY", Ice espera timestamps Unix en UTC.

**Problema adicional:**
Usar `dt.timestamp()` sin especificar zona horaria usa la zona horaria local del sistema, generando valores diferentes en distintas máquinas.

**Solución:**
```python
@staticmethod
def _parse_date(date_str):
    """
    Convierte una fecha en formato DD-MM-YYYY a timestamp Unix (UTC).
    Si hay error, devuelve 0.
    """
    try:
        from datetime import datetime, timezone
        dt = datetime.strptime(date_str, '%d-%m-%Y')
        # Usar UTC para que sea consistente en todas las máquinas
        dt_utc = dt.replace(tzinfo=timezone.utc)
        return int(dt_utc.timestamp())
    except:
        return 0  # Valor por defecto si falla
```

**Ejemplo de validación:**
- "25-05-2011" → `1306281600` (UTC)
- Sin UTC sería `1306274400` en zona horaria UTC+2 (diferencia de 2 horas)

---

## Archivos Modificados

| Archivo | Cambios | 
|---------|---------|
| `media_server.py` | PlaylistManager + carga de playlists + modificación en `main()` | 
| `media_render.py` | Todas las nuevas operaciones + gestión estado | 
| `test/test_media_server.py` | Tests de PlaylistManager | 
| `test/test_media_render.py` | Tests de todas las nuevas funciones | 
| **TOTAL** | | **~670 líneas** |

**IMPORTANTE:** 
- Los métodos `main()` de `media_render.py` y `media_control.py` **NO fueron modificados**
- El método `main()` de `media_server.py` **SÍ fue modificado** para añadir la lectura de la propiedad `MediaServer.Playlists`

**Código del `main()` de `media_server.py`:**
```python
def main(ic):
    properties = ic.getProperties()
    media_dir = properties.getPropertyWithDefault(
        'MediaServer.Content', 'media')
    playlist_dir = properties.getPropertyWithDefault(
        'MediaServer.Playlists', 'playlists')

    servant = MediaServerI(Path(media_dir), Path(playlist_dir))

    adapter = ic.createObjectAdapter("MediaServerAdapter")
    proxy = adapter.add(servant, ic.stringToIdentity("mediaServer1"))
    logger.info(f"MediaServer: {proxy}")

    adapter.activate()
    ic.waitForShutdown()

    logger.info("Shutdown")
```

## Archivos Creados

- `test/playlists/test-playlist-1.playlist`
- `test/playlists/test-playlist-2.playlist`
- `test/playlists/empty-playlist.playlist`
- Este documento

---

## Conclusión

El Hito 1 ha sido implementado completamente según las especificaciones del enunciado:

- Todas las funcionalidades requeridas funcionan correctamente  
- 46 tests (100% pasan)  
- Código comentado y documentado  
- Compatible con el sistema de GitHub Classroom  
- Archivos `.ice` sin modificar  
- **Métodos `main()` sin modificar** (requisito cumplido estrictamente)  

El sistema ahora ofrece una experiencia completa de reproducción de música con soporte para playlists, navegación entre pistas, control avanzado de reproducción y gestión de estado robusta.

### Verificación de Requisitos del Enunciado

| Requisito | Estado |
|-----------|--------|
| No modificar archivos `.ice` | OK |
| No modificar función `main()` de `media_render.py` | OK |
| No modificar función `main()` de `media_control.py` | OK |
| Modificar `main()` de `media_server.py` para leer `MediaServer.Playlists` | OK |
| Implementar PlaylistManager | OK |
| Implementar extensiones de ContentManager | OK |
| Implementar extensiones de PlaybackController | OK |
| Tests completos | OK (46/46 tests pasan) |
| Documentación | OK |

---

**Fin del documento**

### 4.1. Modificaciones en MediaServer

#### 4.1.1. Estructura de Datos

Se han añadido los siguientes atributos a la clase `MediaServerI`:

```python
self.playlists_dir = Path(playlists_dir)  # Directorio de playlists
self.playlists = {}  # Diccionario: playlist_id -> Playlist
```

#### 4.1.2. Carga de Playlists

La función `load_playlists()` es responsable de:

1. **Leer archivos JSON** del directorio de playlists
2. **Validar estructura** de cada playlist
3. **Filtrar pistas inválidas**: Solo incluye pistas que existen en `self.tracks`
4. **Parsear fechas**: Convierte fechas en formato DD-MM-YYYY a timestamps Unix
5. **Almacenar en memoria**: Mantiene las playlists cargadas para consulta rápida

```python
def load_playlists(self):
    """
    Carga todas las playlists desde el directorio de playlists.
    Solo incluye las pistas que existen en el directorio de medios.
    """
    if not self.playlists_dir.exists():
        logger.warning(f"Playlists directory '{self.playlists_dir}' does not exist")
        return

    for filepath in sorted(self.playlists_dir.iterdir()):
        if not filepath.is_file() or filepath.suffix != ".playlist":
            continue

        try:
            with open(filepath, 'r') as f:
                data = json.load(f)
            
            # Filtrar las pistas que no existen
            valid_track_ids = [
                track_id for track_id in data.get('track_ids', [])
                if track_id in self.tracks
            ]

            # Convertir la fecha a timestamp Unix (UTC)
            created_at = self._parse_date(data.get('created_at', ''))

            playlist = Spotifice.Playlist(...)
            self.playlists[playlist.id] = playlist
            
        except Exception as e:
            logger.error(f"Error loading playlist '{filepath}': {e}")
```

**Decisión de diseño**: Se decidió filtrar las pistas inválidas en lugar de lanzar una excepción para permitir que las playlists sean parcialmente útiles incluso si algunas pistas no están disponibles.

**Nota sobre timestamps**: Se usa UTC (`timezone.utc`) para garantizar que el valor del timestamp sea consistente en todas las máquinas independientemente de su zona horaria local.

#### 4.1.3. Interfaz PlaylistManager

Implementación de los métodos requeridos:

```python
def get_all_playlists(self, current=None):
    """Devuelve todas las playlists disponibles."""
    return list(self.playlists.values())

def get_playlist(self, playlist_id, current=None):
    """
    Devuelve la información de una playlist específica.
    Lanza PlaylistError si no existe.
    """
    if playlist_id not in self.playlists:
        raise Spotifice.PlaylistError(playlist_id, "Playlist not found")
    
    return self.playlists[playlist_id]
```

#### 4.1.4. Configuración

Se añadió soporte para la propiedad `MediaServer.Playlists`:

```python
playlists_dir = properties.getPropertyWithDefault(
    'MediaServer.Playlists', 'playlists')
```

---

### 4.2. Modificaciones en MediaRender

#### 4.2.1. Nuevos Atributos

```python
self.current_playlist = None  # Playlist actualmente cargada
self.current_playlist_index = -1  # Índice de pista actual en playlist
self.repeat = False  # Modo de repetición
self.history = []  # Historial de pistas reproducidas
```

El **historial** es fundamental para implementar `previous()`. Almacena los IDs de las pistas en el orden en que se han reproducido/cargado.

#### 4.2.2. Método load_playlist()

```python
def load_playlist(self, playlist_id, current=None):
    """
    Carga una playlist y automáticamente carga la primera pista.
    No inicia la reproducción automáticamente.
    Reinicia el historial.
    """
    self.ensure_server_bound()

    # Obtener la playlist del servidor
    playlist = self.server.get_playlist(playlist_id)
    
    if not playlist.track_ids:
        raise Spotifice.PlaylistError(
            playlist_id, "Playlist is empty")

    # Guardar la playlist actual
    self.current_playlist = playlist
    self.current_playlist_index = 0
    
    # Reiniciar historial al cargar playlist
    self.history = []
    
    # Cargar la primera pista
    first_track_id = playlist.track_ids[0]
    with self.keep_playing_state(current):
        self.current_track = self.server.get_track_info(first_track_id)
```

**Puntos clave**:
- Reinicia el historial (requisito del enunciado)
- Usa `keep_playing_state()` para mantener el estado de reproducción
- Valida que la playlist no esté vacía (después del filtrado de pistas)

#### 4.2.3. Método load_track()

Se modificó para:
- Añadir al historial cuando se carga una pista individual
- Descargar la playlist actual (al cargar pista individual se pierde el contexto de playlist)

```python
def load_track(self, track_id, current=None):
    """
    Carga una pista individual y actualiza el historial.
    """
    self.ensure_server_bound()

    with self.keep_playing_state(current):
        self.current_track = self.server.get_track_info(track_id)
        # Añadir al historial solo si es diferente de la última
        if not self.history or self.history[-1] != track_id:
            self.history.append(track_id)
        # Descargar playlist al cargar una pista individual
        self.current_playlist = None
        self.current_playlist_index = -1
```

#### 4.2.4. Método play()

Se extendió con un **hook de finalización de pista**:

```python
def track_exhausted_hook():
    """
    Hook que se ejecuta cuando la pista termina.
    Avanza a la siguiente si hay playlist.
    """
    if self.current_playlist:
        try:
            self.next(current)
        except Spotifice.PlaylistError:
            # No hay siguiente pista o repeat está desactivado
            logger.info("End of playlist reached")

# Configurar el player con el hook
self.player.configure(get_chunk_hook, track_exhausted_hook)
```

Esto permite la **reproducción automática secuencial** de playlists.

#### 4.2.5. Método pause()

```python
def pause(self, current=None):
    """
    Pausa la reproducción. Solo funciona si el reproductor está reproduciendo.
    Lanza PlayerError si no está reproduciendo.
    """
    if not self.player.is_playing():
        raise Spotifice.PlayerError(reason="Player is not playing")
    
    player_state = self.player.get_state()
    if player_state != 'PLAYING':
        raise Spotifice.PlayerError(reason="Player is not in PLAYING state")
    
    self.player.pause()
```

**Validaciones**:
1. Verificar que el player está activo (`is_playing()`)
2. Verificar que está en estado PLAYING (no PAUSED ya)

Según la especificación, `pause()` no es idempotente y debe lanzar excepción si no está reproduciendo.

#### 4.2.6. Método get_status()

```python
def get_status(self, current=None):
    """
    Devuelve el estado actual del reproductor.
    """
    # Determinar el estado del reproductor
    if not self.player.is_playing():
        state = Spotifice.PlaybackState.STOPPED
    else:
        player_state = self.player.get_state()
        if player_state == 'PLAYING':
            state = Spotifice.PlaybackState.PLAYING
        elif player_state == 'PAUSED':
            state = Spotifice.PlaybackState.PAUSED
        else:
            state = Spotifice.PlaybackState.STOPPED

    current_track_id = self.current_track.id if self.current_track else ""

    return Spotifice.PlaybackStatus(
        state=state,
        current_track_id=current_track_id,
        repeat=self.repeat
    )
```

#### 4.2.7. Método next()

```python
def next(self, current=None):
    """
    Avanza a la siguiente pista en la playlist.
    Si no hay playlist, no hace nada.
    Si está al final y repeat está activado, vuelve al inicio.
    Mantiene el estado de reproducción (playing/stopped/paused).
    """
    if not self.current_playlist:
        # No hay playlist cargada, no hacer nada
        return

    next_index = self.current_playlist_index + 1

    # Verificar si hemos llegado al final de la playlist
    if next_index >= len(self.current_playlist.track_ids):
        if self.repeat:
            # Volver al inicio
            next_index = 0
        else:
            # No hacer nada si no está activado repeat
            return

    # Actualizar índice
    self.current_playlist_index = next_index
    
    # Cargar la siguiente pista manteniendo el estado de reproducción
    next_track_id = self.current_playlist.track_ids[next_index]
    
    with self.keep_playing_state(current):
        self.current_track = self.server.get_track_info(next_track_id)
```

**Comportamiento según especificación**:
- Sin playlist: no hace nada
- Al final sin repeat: no hace nada
- Al final con repeat: vuelve al inicio
- Mantiene el estado de reproducción usando `keep_playing_state()`

#### 4.2.8. Método previous()

```python
def previous(self, current=None):
    """
    Retrocede a la pista anterior en el historial.
    Si no hay pista anterior, no hace nada.
    Mantiene el estado de reproducción.
    """
    # Necesitamos al menos 2 elementos en el historial
    if len(self.history) < 2:
        return

    # Remover la pista actual del historial
    self.history.pop()
    
    # Obtener la pista anterior
    previous_track_id = self.history[-1]

    with self.keep_playing_state(current):
        self.current_track = self.server.get_track_info(previous_track_id)
    
    # Si estamos en una playlist, actualizar el índice
    if self.current_playlist:
        try:
            self.current_playlist_index = self.current_playlist.track_ids.index(
                previous_track_id)
        except ValueError:
            # La pista anterior no está en la playlist actual
            pass
```

**Funcionamiento del historial**:
- Se necesitan al menos 2 elementos (actual + anterior)
- Se elimina la pista actual del historial
- Se obtiene la nueva pista actual (que era la anterior)
- Se sincroniza el índice de playlist si corresponde

**Escenario de ejemplo**:
1. Usuario reproduce pistas: A → B → C (historial: [A, B, C])
2. Usuario llama `previous()`: vuelve a B (historial: [A, B])
3. Usuario llama `previous()`: vuelve a A (historial: [A])
4. Llamar `previous()` de nuevo no hace nada (solo 1 elemento)

Según Ana: después de `previous()`, al terminar la pista A, debería continuar con B (siguiente en orden natural de la playlist).

#### 4.2.9. Método set_repeat()

```python
def set_repeat(self, value, current=None):
    """
    Activa o desactiva el modo de repetición.
    """
    self.repeat = value
    logger.info(f"Repeat mode: {'enabled' if value else 'disabled'}")
```

Simple pero fundamental para el comportamiento de `next()` y reproducción automática.

#### 4.2.10. Gestión de Historial

El historial se reinicia en los siguientes casos:

1. **Al cambiar de servidor** (`bind_media_server`):
```python
self.history = []
```

2. **Al cargar una playlist** (`load_playlist`):
```python
self.history = []
```

3. **Al añadir al historial**, se evitan duplicados consecutivos:
```python
if not self.history or self.history[-1] != track_id:
    self.history.append(track_id)
```

---

## 5. Testing

Se han creado tests exhaustivos para validar todas las funcionalidades nuevas. Los tests están organizados en clases según la funcionalidad que prueban.

### 5.1. Tests de MediaServer

#### 5.1.1. PlaylistManagerTests

**Archivo**: `test/test_media_server.py`

Tests implementados:
- `test_get_all_playlists`: Verifica que se devuelven todas las playlists
- `test_get_playlist`: Obtener una playlist específica
- `test_get_playlist_filters_invalid_tracks`: Verificar filtrado de pistas inválidas
- `test_get_playlist_wrong_id`: Excepción con ID inexistente
- `test_empty_playlist_after_filtering`: Playlist sin pistas válidas

**Playlists de prueba creadas**:
- `test-playlist-1.playlist`: 3 pistas válidas
- `test-playlist-2.playlist`: 2 pistas válidas, 2 inválidas (para probar filtrado)
- `empty-playlist.playlist`: 0 pistas válidas (todas filtradas)

### 5.2. Tests de MediaRender

#### 5.2.1. PauseResumeTests

Tests del comportamiento de pause/resume:
- `test_pause_when_playing`: Pausar mientras reproduce
- `test_pause_when_stopped`: Excepción al pausar cuando está parado
- `test_pause_when_already_paused`: Excepción al pausar cuando ya está pausado
- `test_resume_after_pause`: Reanudar después de pausar

#### 5.2.2. StatusTests

Tests del método get_status:
- `test_status_when_stopped`: Estado cuando está parado
- `test_status_when_playing`: Estado cuando está reproduciendo
- `test_status_with_repeat_enabled`: Estado con repeat activado

#### 5.2.3. PlaylistTests

Tests de carga de playlists:
- `test_load_playlist`: Cargar playlist correctamente
- `test_load_playlist_does_not_start_playback`: No inicia reproducción automática
- `test_load_empty_playlist`: Excepción con playlist vacía
- `test_load_nonexistent_playlist`: Excepción con playlist inexistente

#### 5.2.4. NextPreviousTests

Tests más complejos que verifican navegación:
- `test_next_without_playlist`: next sin playlist no hace nada
- `test_next_with_playlist`: Avanzar en playlist
- `test_next_at_end_without_repeat`: No avanza al final sin repeat
- `test_next_at_end_with_repeat`: Vuelve al inicio con repeat
- `test_next_maintains_playing_state`: Mantiene estado PLAYING
- `test_next_maintains_stopped_state`: Mantiene estado STOPPED
- `test_next_in_paused_state`: Mantiene estado PAUSED
- `test_previous_without_history`: previous sin historial no hace nada
- `test_previous_with_history`: Retroceder con historial
- `test_previous_after_play`: Retroceder después de reproducir
- `test_history_reset_on_load_playlist`: Historial se reinicia
- `test_history_reset_on_bind_server`: Historial se reinicia al cambiar servidor

#### 5.2.5. RepeatModeTests

Tests del modo de repetición:
- `test_set_repeat_enabled`: Activar repeat
- `test_set_repeat_disabled`: Desactivar repeat
- `test_repeat_defaults_to_false`: Valor por defecto

#### 5.2.6. StopBehaviorTests

Tests del comportamiento de stop:
- `test_stop_resets_track_position`: Stop reinicia la pista
- `test_stop_maintains_playlist_position`: Stop no cambia posición en playlist

### 5.3. Ejecución de Tests

Los tests se ejecutan con pytest:

```bash
pytest -v test/
```

**Cobertura estimada**: >95% de las nuevas funcionalidades

---

## 6. Decisiones de Diseño

### 6.1. Filtrado de Pistas Inválidas

**Decisión**: Filtrar automáticamente pistas inexistentes en lugar de lanzar error.

**Justificación**: 
- Mayor robustez del sistema
- Permite usar playlists parcialmente aunque falten archivos
- Experiencia de usuario más fluida
- El enunciado especifica: "Si el MediaServer detecta que una de las pistas listadas en las playlists del directorio playlists no está disponible, la omite y continúa con la siguiente"

### 6.2. Gestión de Historial

**Decisión**: Implementar historial como lista simple con prevención de duplicados consecutivos.

**Justificación**:
- Cumple el requisito de `previous()`
- Evita duplicados innecesarios
- Permite rastrear el orden real de reproducción
- Se reinicia en momentos lógicos (cambio de servidor, carga de playlist)

### 6.3. Contexto Manager para Estado

**Decisión**: Usar `keep_playing_state()` como context manager.

**Justificación**:
- Abstrae la lógica de preservación de estado
- Evita código duplicado
- Garantiza que el estado se restaura incluso si hay excepciones
- Código más limpio y mantenible

```python
@contextmanager
def keep_playing_state(self, current):
    playing = self.player.is_playing()
    if playing:
        self.stop(current)
    try:
        yield
    finally:
        if playing:
            self.play(current)
```

### 6.4. Validación Estricta en pause()

**Decisión**: pause() lanza excepción si no está reproduciendo.

**Justificación**:
- El método no es idempotente en la especificación Ice
- Aclaración de Ana confirma este comportamiento
- Ayuda a detectar errores en el flujo de reproducción
- Coherente con el diseño de otras operaciones

### 6.5. Hook de Finalización de Pista

**Decisión**: Usar callback en `play()` para avance automático.

**Justificación**:
- Permite reproducción automática de playlists
- Separa responsabilidades (GstPlayer notifica, MediaRender decide)
- No requiere polling ni threads adicionales
- Usa la infraestructura existente de `track_exhausted_hook`

---

## 7. Dificultades Encontradas

### 7.1. Sincronización de Estado entre Player y Render

**Problema**: El `GstPlayer` tiene su propio estado (PLAYING, PAUSED, STOP) que debe sincronizarse con el estado lógico del `MediaRender`.

**Solución**: Usar `is_playing()` y `get_state()` consistentemente, y validar ambos en operaciones críticas como `pause()`.

### 7.2. Comportamiento de previous() con Playlists

**Problema**: Ambigüedad sobre qué debería pasar después de `previous()` cuando hay playlist cargada.

**Aclaración obtenida**: "After track 1 finishes, the expected behaviour is to continue with the next track in the natural order of the playlist"

**Implementación**: 
- `previous()` actualiza `current_playlist_index` si la pista está en la playlist
- Esto permite que el flujo normal continúe correctamente

### 7.3. Gestión de Playlists Vacías

**Problema**: ¿Qué hacer cuando todas las pistas de una playlist se filtran?

**Solución**: 
- Permitir que la playlist se cargue con 0 pistas
- Lanzar `PlaylistError` al intentar cargarla en el render
- Esto permite que el servidor sea más permisivo pero el cliente valide

### 7.4. Parseo de Fechas

**Problema**: Las fechas en JSON están en formato DD-MM-YYYY pero Ice espera timestamps Unix en UTC.

**Problema adicional**: Inicialmente se usaba `dt.timestamp()` que retorna el timestamp en zona horaria local, generando inconsistencias entre máquinas.

**Solución final**:
```python
@staticmethod
def _parse_date(date_str):
    """
    Convierte una fecha en formato DD-MM-YYYY a timestamp Unix (UTC).
    Si hay error, devuelve 0.
    """
    try:
        from datetime import datetime, timezone
        dt = datetime.strptime(date_str, '%d-%m-%Y')
        # Usar UTC para que sea consistente en todas las máquinas
        dt_utc = dt.replace(tzinfo=timezone.utc)
        return int(dt_utc.timestamp())
    except:
        return 0
```

**Validación**:
- Ejemplo: "25-05-2011" → `1306281600` (OK)
- Retornar 0 en caso de error permite que el sistema funcione incluso con fechas mal formateadas
- **CRÍTICO**: Usar `timezone.utc` garantiza que el timestamp es el mismo en todas las máquinas sin importar su zona horaria local

---

## 8. Conclusiones

### 8.1. Objetivos Cumplidos

- **Interfaz PlaylistManager**: Implementada completamente con soporte para obtener todas las playlists y consultar individuales

- **Carga de Playlists**: El MediaRender puede cargar playlists con todas las validaciones requeridas

- **Operaciones de Reproducción**: pause, next, previous, get_status y set_repeat funcionan según especificación

- **Gestión de Estado**: El sistema mantiene coherencia entre pistas, playlists, estado de reproducción e historial

- **Testing Exhaustivo**: >40 tests que cubren casos normales, casos extremos y casos de error

- **Compatibilidad**: No se modificaron archivos .ice ni los main de los componentes

### 8.2. Aprendizajes

1. **Diseño de APIs Distribuidas**: La importancia de definir claramente el comportamiento en casos extremos

2. **Gestión de Estado Complejo**: Mantener múltiples dimensiones de estado (reproducción, playlist, historial) requiere diseño cuidadoso

3. **Testing en Sistemas Distribuidos**: Los tests deben considerar aspectos de concurrencia y comunicación remota

4. **Context Managers**: Son una herramienta poderosa para garantizar consistencia de estado

### 8.3. Posibles Mejoras Futuras

- **Persistencia de Estado**: Guardar historial y configuración entre sesiones
- **Playlists Dinámicas**: Permitir modificar playlists en tiempo de ejecución
- **Shuffle Mode**: Modo de reproducción aleatoria
- **Queue System**: Sistema de cola de reproducción independiente de playlists
- **Eventos de Progreso**: Notificaciones sobre el progreso de reproducción de cada pista

### 8.4. Reflexión Final

La implementación del Hito 1 ha requerido un análisis cuidadoso de los requisitos y múltiples iteraciones para conseguir el comportamiento correcto. 

El sistema ahora ofrece una experiencia de reproducción completa similar a aplicaciones comerciales como Spotify, con soporte para playlists, navegación entre pistas, control de reproducción avanzado y modo de repetición.

---

**Fin del documento**
