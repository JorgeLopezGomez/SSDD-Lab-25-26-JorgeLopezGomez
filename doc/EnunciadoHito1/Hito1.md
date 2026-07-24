# Hito 1: Playlists y nuevas operaciones de reproducción

En este primer hito evaluable se ampliará la funcionalidad básica de **Spotifice** incorporando soporte para listas de reproducción (*playlists*) y nuevas operaciones de control del reproductor. 

A continuación se listan los objetivos específicos de este hito:

---

## 1. Interfaz `PlaylistManager` en el `MediaServer`

Se debe incorporar la interfaz **`PlaylistManager`** en el `MediaServer`, que implementa los siguientes métodos:

- `get_all_playlists()`: devuelve una lista con las playlists disponibles (tipo `PlaylistSeq`).
- `get_playlist()`: devuelve la información de una playlist dado su identificador (tipo `Playlist`).

El proyecto base incluye un directorio `playlists` con varios ficheros **JSON** que contienen listas de reproducción.  
Los ficheros `playlist` tienen el siguiente formato:

```json
{
  "id": "Portal2-vol1",
  "name": "Portal 2 Soundtrack Volume 1",
  "description": "",
  "owner": "Valve Inc",
  "created_at": "25-05-2011",
  "track_ids": [
    "Portal2-01-Science_is_Fun.mp3",
    "Portal2-02-Concentration_Enhancing_Menu_Initialiser.mp3",
    "Portal2-03-999999.mp3"
  ]
}
```

El **MediaServer** debe cargar todas las playlists disponibles al iniciarse, almacenándolas en memoria para su posterior consulta.  
Cada playlist contiene una lista de pistas identificadas por sus nombres de archivo, que se corresponden con los temas de la banda sonora del videojuego *Portal 2*.

El `Makefile` del proyecto incluye un objetivo denominado `media`, que descarga automáticamente dichas pistas y las descomprime en el directorio `media`.

---

## 2. Ampliación de `ContentManager`

Se debe ampliar la funcionalidad de **`ContentManager`** con un nuevo método:

- `load_playlist()`: para cargar una nueva playlist en el `MediaRender`.

---

## 3. Extensión de `PlaybackController`

Se deben añadir las siguientes operaciones:

- `pause()`: suspende temporalmente la reproducción, que se reanuda invocando `play()`.  
  El método `stop()` puede parar la reproducción aunque esté pausada.
- `get_status()`: ofrece información sobre la configuración actual del reproductor (tipo `PlaybackStatus`) y su estado (tipo `PlaybackState`).
- `next()`:  
  - Si hay una playlist cargada, avanza a la siguiente pista.  
  - Al llegar al final de la playlist, no hace nada a menos que esté activada la repetición, en cuyo caso vuelve a comenzar la playlist desde la primera pista.  
  - Si no hay playlist cargada, no hace nada.
- `previous()`: cambia a la pista anteriormente reproducida, independientemente de la configuración del reproductor.  
  Si no hay pista anterior, no hace nada.  
  Para lograr esto, es necesario mantener un histórico, que se reinicia si se cambia de `MediaServer` o se carga una playlist.
- `set_repeat()`: activa o desactiva el modo de repetición.  
  Se aplica tanto a una pista individual como a una playlist.  
  La repetición está desactivada por defecto.

---

## 4. Propiedades obligatorias del `MediaServer`

En la configuración del **MediaServer** es imprescindible utilizar dos propiedades que especifiquen la ubicación de las pistas y las listas de reproducción.  
Deben tener obligatoriamente los siguientes nombres:

```text
MediaServer.Content = media
MediaServer.Playlists = playlists
```

---

## 5. Detalles sobre el comportamiento de la reproducción

- Si cuando se invoca `next()`, `previous()`, o `load_track()`, el reproductor estaba **parado**, seguirá parado después del cambio de pista.  
  Si estaba **reproduciendo**, reproducirá la nueva pista.
- Cargar una playlist con `load_playlist()` carga automáticamente la primera pista, pero **no inicia la reproducción**.
- Si el `MediaServer` detecta que una de las pistas listadas en las playlists del directorio `playlists` no está disponible, **la omite** y continúa con la siguiente.
- `stop()` detiene la reproducción y **reinicia la pista actual**: al invocar `play()`, se reproduce desde el inicio de esa pista.  
  Este reinicio afecta solo a la canción en curso, **no a la posición dentro de la playlist**.

---

## 6. Evaluación del hito

La evaluación del **Hito 1** comprobará:

1. La correcta implementación de las nuevas interfaces y métodos.  
2. El comportamiento de las nuevas operaciones de control del reproductor.  
3. La correcta gestión de playlists en el `MediaServer` y `MediaRender`, conforme a las especificaciones anteriores.