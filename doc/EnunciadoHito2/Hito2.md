# Hito 2: Autenticación

Este hito introduce autenticación y sesiones seguras. Hasta ahora cualquier cliente podía vincular un MediaRender a un MediaServer y pedir audio sin control de acceso.
Se reemplaza la interfaz **StreamManager** por **SecureStreamManager**, que añade gestión de sesión (*Session*) y elimina la necesidad de indicar el MediaRender en cada operación, pues va ligado a la sesión.

El MediaServer deja de implementar StreamManager y pasa a ofrecer **AuthManager**, responsable de validar credenciales y emitir objetos **SecureStreamManager** específicos para cada sesión autenticada.

Así, **MusicLibrary**, **PlaylistManager** y **AuthManager** siguen siendo accesibles sin autenticación para listar pistas o playlists, pero el *streaming* requiere obtener (p.ej. desde MediaControl) un SecureStreamManager mediante `authenticate()` y asociarlo al MediaRender.
Desde el punto de vista del cliente, Secjorgegmen@jorgegmen-OMEN-Laptop-15-en1xxx:~/Documentos/Github/25-26-JorgeLopezGomez$ make run-server
./media_server.py server.config
INFO:MediaServer:Load media:  64 tracks
INFO:MediaServer:Loaded playlist 'Portal2-vol1' with 22 valid tracks
INFO:MediaServer:Loaded playlist 'Portal2-vol2' with 18 valid tracks
INFO:MediaServer:Loaded playlist 'Portal2-vol3' with 24 valid tracks
INFO:MediaServer:Loaded playlists: 3 total
INFO:MediaServer:Loaded 2 users
INFO:MediaServer:MediaServer: mediaServer1 -t -e 1.1:tcp -h 192.168.1.17 -p 10000 -t 60000
INFO:MediaServer:Authenticated user 'user' for render 'mediaRender1'
INFO:MediaServer:Reusing existing session for user 'user', render 'mediaRender1'
INFO:MediaServer:Secure stream opened for track 'Portal2-01-Reconstructing_More_Science.mp3' on render 'mediaRender1'
INFO:MediaServer:Stream opened for track 'Portal2-01-Reconstructing_More_Science.mp3' by user 'user'
INFO:MediaServer:Secure stream closed for render 'mediaRender1'
INFO:MediaServer:Session removed for render 'mediaRender1'
INFO:MediaServer:Session closed for user 'user', render 'mediaRender1'
INFO:MediaServer:Authenticated user 'user' for render 'mediaRender1'
INFO:MediaServer:Session removed for render 'mediaRender1'
INFO:MediaServer:Session closed for user 'user', render 'mediaRender1'ureStreamManager sustituye completamente a StreamManager.
Los listados 2 y 3 muestran el cambio.

---

## LISTADO 2: Interfaz *StreamManager* (válida hasta el hito 1)

```ice
interface StreamManager {
    idempotent void open_stream(string track_id, Ice::Identity media_render_id)
        throws BadIdentity, IOError, TrackError;

    idempotent void close_stream(Ice::Identity media_render_id);

    AudioChunk get_audio_chunk(Ice::Identity media_render_id, int chunk_size)
        throws IOError, StreamError;
};
```

---

## LISTADO 3: Nueva interfaz *SecureStreamManager*

```ice
interface SecureStreamManager extends Session {
    idempotent void open_stream(string track_id) throws IOError, TrackError;

    idempotent void close_stream();

    AudioChunk get_audio_chunk(int chunk_size) throws IOError, StreamError;
};
```

---

AuthManager expone `authenticate()`, que valida usuario y contraseña y devuelve un SecureStreamManager que representa también la sesión y es específico para ese cliente.
Por tanto, el método `authenticate()` funciona como una factoría de objetos remotos.

El objeto SecureStreamManager es el canal autenticado desde el que el MediaRender abre, cierra y lee flujos; por ello `bind_media_server()` debe recibir también su referencia. El proceso se ilustra en la Figura 3.

En consecuencia, MusicLibrary y PlaylistManager siguen siendo públicos (no autenticados), mientras que el streaming requiere autenticación.
Para terminar la sesión, el cliente debe invocar el método `close()` que debe conllevar la destrucción del objeto SecureStreamManager.

---

## LISTADO 4: Caso de uso básico de reproducción con autenticación

```python
server = <obtención de la referencia a un MediaServer>
render = <obtención de la referencia a un MediaRender>

stream_mng = server.authenticate(render, 'user', 'pass')  # Autentica el render
render.bind_media_server(server, stream_mng)              # Asocia el render con el servidor

render.load_track(track_id)  # Carga la pista a reproducir
render.play()                # Inicia la reproducción
```

La especificación de las nuevas interfaces queda recogida en el fichero **spotifice_v2.ice**, que será proporcionado en CampusVirtual junto con esta nueva versión del enunciado.

---

## 3.2.1. Gestión de credenciales

Para poder autenticar a los usuarios, el MediaServer deberá implementar un sistema de almacenamiento de credenciales (basado en un fichero JSON) y un mecanismo de verificación de credenciales.
Cada entrada del fichero JSON asocia el nombre de usuario con su información personal y los datos necesarios para validar la contraseña.

El fichero de usuarios se cargará al iniciar el servidor, y su ruta se especificará mediante la propiedad de configuración:

```
MediaServer.UsersFile = users.json
```

El formato del fichero JSON de usuarios es el siguiente:

```json
{
    "user": {
        "fullname": "Test user with password 'secret'",
        "email": "test.user@example.com",
        "is_premium": false,
        "created_at": "2025-01-01T00:00:00Z",
        "salt": "1239459d33341643",
        "digest": "e749c418e1ccbf65c090c5c7859647b8"
    },
    "jdoe": {
        "fullname": "John Doe",
        "email": "jdoe@example.com",
        "is_premium": false,
        "created_at": "2024-12-23T00:00:00Z",
        "salt": "9a3f6b12d9e4f7a0",
        "digest": "b1946ac92492d2347c6235b4d2611184"
    }
}
```

Cada contraseña se almacena como un hash **MD5(password + salt)**, donde el *salt* es un valor de 8 bytes en hexadecimal.

Ejemplo para generar credenciales:

```bash
$ password="secret"
$ salt=$(openssl rand -hex 8)
$ digest=$(echo -n "${password}${salt}" | md5sum | awk '{print $1}')
$ echo "Digest: ${digest}\nSalt: ${salt}"
Digest: 64112f097b02bf83dd89b55120742cdc
Salt: 84b90428b5463ad4
```

La verificación de una contraseña consiste en volver a calcular el hash y compararlo con el digest almacenado.
En Python:

```python
import hashlib
import secrets

def verify_password(password: str, salt: str, digest: str) -> bool:
    calc = hashlib.md5((password + salt).encode("utf-8")).hexdigest()
    return secrets.compare_digest(calc, digest)

verify_password('secret', '15625b0a23e...', 'd31e4be26ac...')  # True
```

Esta es la verificación que debe realizar el método `authenticate()` de AuthManager para validar credenciales y retornar el objeto SecureStreamManager correspondiente a la sesión.

---

## Nueva versión de `main()` en *media_server.py*

```python
def main(ic):
    properties = ic.getProperties()

    media_dir = properties.getPropertyWithDefault(
        'MediaServer.Content', 'media'
    )
    playlist_dir = properties.getPropertyWithDefault(
        'MediaServer.Playlists', 'playlists'
    )
    users_file = properties.getPropertyWithDefault(
        'MediaServer.UsersFile', 'users.json'
    )

    adapter = ic.createObjectAdapter("MediaServerAdapter")
    servant = MediaServerI(
        Path(media_dir), Path(playlist_dir), Path(users_file)
    )
    proxy = adapter.add(servant, ic.stringToIdentity("mediaServer1"))

    logger.info(f"MediaServer: {proxy}")

    adapter.activate()
    ic.waitForShutdown()

    logger.info("Shutdown")
```