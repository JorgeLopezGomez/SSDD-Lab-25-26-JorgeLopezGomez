#!/usr/bin/env python3
import json
import logging
import sys
import threading
import uuid
from pathlib import Path

import Ice
import IceStorm
from Ice import identityToString as id2str                          # noqa: E402
import hashlib
import secrets

Ice.loadSlice('-I{} spotifice_v3.ice'.format(Ice.getSliceDir()))    # type: ignore # noqa: E402
import Spotifice                                                    # type: ignore # noqa: E402

logging.basicConfig(level=logging.INFO)                             # noqa: E402
logger = logging.getLogger("MediaServer")                           # noqa: E402


class StreamedFile:
    """
    Clase auxiliar para manejar el estado de un archivo abierto para streaming.
    - track: TrackInfo de la pista que se está transmitiendo
    - file: objeto de archivo abierto en modo binario
    """
    def __init__(self, track_info, media_dir):
        """
        Inicializa el StreamedFile abriendo el archivo correspondiente a la pista.
        Lanza IOError si no se puede abrir el archivo."""
        self.track = track_info
        filepath = media_dir / track_info.filename

        try:
            self.file = open(filepath, 'rb')
        except Exception as e:
            raise Spotifice.IOError(track_info.filename, f"Error opening media file: {e}")

    def read(self, size):
        """
        Lee un chunk de datos del archivo. Devuelve bytes. Si se alcanza el final del archivo, devuelve b''.
        Lanza IOError si hay un error de lectura.
        """
        return self.file.read(size)

    def close(self):
        """
        Cierra el archivo. Lanza IOError si hay un error al cerrar.
        """
        try:
            if self.file:
                self.file.close()
        except Exception as e:
            logger.error(f"Error closing file for track '{self.track.id}': {e}")

    def __repr__(self):
        """
        Representación para debugging.
        """
        return f"<StreamState '{self.track.id}'>"


class SecureStreamManagerI(Spotifice.SecureStreamManager):
    """
    Implementación de SecureStreamManager que gestiona una sesión autenticada
    para un render específico.
    """
    def __init__(self, user_info, render_id, media_server, adapter):
        """
        Inicializa el SecureStreamManager con la información del usuario, el render_id,
        y una referencia al MediaServer para gestionar los streams.
        - user_info: Spotifice.UserInfo del usuario autenticado
        - render_id: Ice.Identity del MediaRender asociado a esta sesión
        - media_server: referencia a MediaServerI para gestionar streams
        - adapter: el ObjectAdapter para gestionar la vida del servant
        """
        self.user_info = user_info
        self.render_id = render_id  # Ice.Identity del MediaRender
        self.str_render_id = id2str(render_id)
        self.media_server = media_server  # Referencia a MediaServerI
        self.adapter = adapter
        self.is_closed = False

    def ensure_not_closed(self):
        """
        Verifica que la sesión no esté cerrada.
        Lanza AuthError si la sesión ya fue cerrada.
        """
        if self.is_closed:
            raise Spotifice.AuthError(reason="Session is closed")

    # --- Session interface ---
    def get_user_info(self, current=None):
        """
        Devuelve la información del usuario autenticado.
        Lanza AuthError si la sesión está cerrada.
        """
        self.ensure_not_closed()
        return self.user_info

    def close(self, current=None):
        """
        Cierra la sesión y limpia recursos.
        - Cierra cualquier stream abierto asociado a este render.
        - Elimina la sesión del registro de sesiones activas del MediaServer.
        - Destruye el objeto servant para liberar recursos.
        Lanza AuthError si la sesión ya está cerrada.
        """
        if self.is_closed:
            return  # Ya cerrada, no hacer nada
        
        self.is_closed = True
        
        # Cerrar stream si está abierto
        self.media_server.close_stream_by_render(self.render_id)
        
        # Eliminar sesión del registro del servidor
        self.media_server.remove_session(self.render_id, current)
        
        # Destruir el objeto servant
        try:
            identity = current.id
            self.adapter.remove(identity)
            logger.info(f"Session closed for user '{self.user_info.username}', render '{self.str_render_id}'")
        except Exception as e:
            logger.error(f"Error destroying SecureStreamManager: {e}")

    # --- SecureStreamManager interface ---
    def open_stream(self, track_id, current=None):
        """
        Abre un stream para la pista especificada (sin necesidad de render_id).
        Lanza AuthError si la sesión está cerrada.
        Lanza TrackError si la pista no existe.
        """
        self.ensure_not_closed()
        self.media_server.open_stream_secure(track_id, self.render_id)
        logger.info(f"Stream opened for track '{track_id}' by user '{self.user_info.username}'")

    def close_stream(self, current=None):
        """
        Cierra el stream actual (sin necesidad de render_id).
        Lanza AuthError si la sesión está cerrada.
        """
        self.ensure_not_closed()
        self.media_server.close_stream_by_render(self.render_id)

    def get_audio_chunk(self, chunk_size, current=None):
        """
        Obtiene un chunk de audio (sin necesidad de render_id).
        Lanza AuthError si la sesión está cerrada.
        Lanza StreamError si no hay un stream abierto para este render.
        Lanza IOError si hay un error al leer el archivo.
        """
        self.ensure_not_closed()
        return self.media_server.get_audio_chunk_secure(self.render_id, chunk_size)


class MediaServerI(Spotifice.MediaServer):
    """
    Implementación de MediaServer que gestiona el catálogo de pistas, playlists, usuarios,
    y las sesiones de streaming.
    - media_dir: directorio donde se encuentran los archivos de audio (.mp3)
    - playlist_dir: directorio donde se encuentran las playlists (.playlist)
    - users_file: archivo JSON con las credenciales de usuarios
    - adapter: ObjectAdapter para gestionar objetos servant
    - server_proxy: proxy del propio servidor para responder a búsquedas (configurado después de crear el servant)
    """
    def __init__(self, media_dir, playlist_dir, users_file, adapter, server_proxy=None):
        """
        Inicializa el MediaServer cargando pistas, playlists y usuarios desde los archivos.
        - media_dir: Path al directorio de medios
        - playlist_dir: Path al directorio de playlists
        - users_file: Path al archivo JSON de usuarios
        - adapter: ObjectAdapter para gestionar servants
        - server_proxy: proxy del propio servidor (configurado después de crear el servant)
        """
        self.media_dir = Path(media_dir)
        self.playlist_dir = Path(playlist_dir)
        self.users_file = Path(users_file)
        self.adapter = adapter
        self.server_proxy = server_proxy  # Proxy del propio servidor para respuestas
        self.tracks = {}
        self.playlists = {}
        self.active_streams = {}  # render_id_str -> StreamedFile
        self.users = {}  # username -> user_data (con salt, digest, etc.)
        self.active_sessions = {}  # render_id_str -> SecureStreamManagerPrx
        self.load_media()
        self.load_playlists()
        self.load_users()

    def set_server_proxy(self, proxy):
        """
        Establece el proxy del servidor (necesario para MediaFinder).
        Este método se llama después de crear el servant para configurar el proxy.
        """
        self.server_proxy = proxy

    def ensure_track_exists(self, track_id):
        """
        Verifica que una pista con el track_id exista en el catálogo.
        Lanza TrackError si no existe.
        """
        if track_id not in self.tracks:
            raise Spotifice.TrackError(track_id, "Track not found")

    def load_media(self):
        """
        Carga todas las pistas desde el directorio de medios.
        Solo se incluyen archivos .mp3. El track_id es el nombre del archivo.
        """
        for filepath in sorted(Path(self.media_dir).iterdir()):
            if not filepath.is_file() or filepath.suffix.lower() != ".mp3":
                continue

            self.tracks[filepath.name] = self.track_info(filepath)

        logger.info(f"Load media:  {len(self.tracks)} tracks")

    def load_playlists(self):
        """
        Carga todas las playlists desde el directorio de playlists.
        Solo incluye las pistas que existen en el directorio de medios.
        """
        if not self.playlist_dir.exists():
            logger.warning(f"Playlists directory '{self.playlist_dir}' does not exist")
            return

        for filepath in sorted(self.playlist_dir.iterdir()):
            if not filepath.is_file() or filepath.suffix != ".playlist":
                continue

            try:
                with open(filepath, 'r') as f:
                    data = json.load(f)
                
                # Filtrar las pistas que no existen en el directorio de medios
                valid_track_ids = [
                    track_id for track_id in data.get('track_ids', [])
                    if track_id in self.tracks
                ]

                # Convertir la fecha a timestamp (timestamp Unix en segundos)
                created_at = self._parse_date(data.get('created_at', ''))

                playlist = Spotifice.Playlist(
                    id=data.get('id', ''),
                    name=data.get('name', ''),
                    description=data.get('description', ''),
                    owner=data.get('owner', ''),
                    created_at=created_at,
                    track_ids=valid_track_ids
                )

                self.playlists[playlist.id] = playlist
                logger.info(f"Loaded playlist '{playlist.id}' with {len(valid_track_ids)} valid tracks")

            except Exception as e:
                logger.error(f"Error loading playlist '{filepath}': {e}")

        logger.info(f"Loaded playlists: {len(self.playlists)} total")

    def load_users(self):
        """
        Carga las credenciales de usuarios desde el archivo JSON.
        """
        if not self.users_file.exists():
            logger.warning(f"Users file '{self.users_file}' does not exist")
            return

        try:
            with open(self.users_file, 'r') as f:
                self.users = json.load(f)
            
            logger.info(f"Loaded {len(self.users)} users")
        except Exception as e:
            logger.error(f"Error loading users file: {e}")

    @staticmethod
    def verify_password(password, salt, digest):
        """
        Verifica una contraseña contra el salt y digest almacenados.
        Usa comparación segura para prevenir timing attacks.
        """
        calc_digest = hashlib.md5((password + salt).encode("utf-8")).hexdigest()
        return secrets.compare_digest(calc_digest, digest)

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

    @staticmethod
    def _parse_iso_date(date_str):
        """
        Convierte una fecha en formato ISO 8601 a timestamp Unix (UTC).
        Si hay error, devuelve 0.
        """
        try:
            from datetime import datetime
            dt = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
            return int(dt.timestamp())
        except:
            return 0

    @staticmethod
    def track_info(filepath):
        """
        Crea un Spotifice.TrackInfo a partir de un Path de archivo.
        El track_id es el nombre del archivo, y el título es el nombre sin extensión.
        """
        return  Spotifice.TrackInfo(
            id=filepath.name,
            title=filepath.stem,
            filename=filepath.name)

    # ---- MusicLibrary ----
    def get_all_tracks(self, current=None):
        """
        Devuelve una lista con la información de todas las pistas disponibles.
        """
        return list(self.tracks.values())

    def get_track_info(self, track_id, current=None):
        """
        Devuelve la información de una pista específica dada su ID.
        Lanza TrackError si no existe.
        """
        self.ensure_track_exists(track_id)
        return self.tracks[track_id]

    # ---- StreamManager (deprecated pero mantenido para compatibilidad) ----
    def open_stream(self, track_id, render_id, current=None):
        """
        Abre un stream para la pista especificada y el render dado.
        Lanza TrackError si la pista no existe.
        Lanza BadIdentity si el render_id no tiene un nombre válido.
        Este método es parte de la interfaz StreamManager original, pero se mantiene
        para compatibilidad. Se recomienda usar open_stream_secure en su lugar.
        """
        str_render_id = id2str(render_id)
        self.ensure_track_exists(track_id)

        if not render_id.name:
            raise Spotifice.BadIdentity(str_render_id, "Invalid render identity")

        self.active_streams[str_render_id] = StreamedFile(
            self.tracks[track_id], self.media_dir)

        logger.info("Open stream for track '{}' on render '{}'".format(
            track_id, str_render_id))

    def close_stream(self, render_id, current=None):
        """
        Cierra un stream dado un render_id.
        Lanza BadIdentity si el render_id no tiene un nombre válido.
        Este método es parte de la interfaz StreamManager original, pero se mantiene
        para compatibilidad. Se recomienda usar close_stream_by_render en su lugar.
        """
        str_render_id = id2str(render_id)
        if stream_state := self.active_streams.pop(str_render_id, None):
            stream_state.close()
            logger.info(f"Closed stream for render '{str_render_id}'")

    def get_audio_chunk(self, render_id, chunk_size, current=None):
        """
        Obtiene un chunk de audio para un render dado.
        Lanza BadIdentity si el render_id no tiene un nombre válido.
        Lanza StreamError si no hay un stream abierto para este render.
        Lanza IOError si hay un error al leer el archivo.
        Este método es parte de la interfaz StreamManager original, pero se mantiene
        para compatibilidad. Se recomienda usar get_audio_chunk_secure en su lugar.
        """
        str_render_id = id2str(render_id)
        try:
            streamed_file = self.active_streams[str_render_id]
        except KeyError:
            raise Spotifice.StreamError(str_render_id, "No open stream for render")

        try:
            data = streamed_file.read(chunk_size)
            if not data:
                logger.info(f"Track exhausted: '{streamed_file.track.id}'")
                self.close_stream(render_id, current)
            return data

        except Exception as e:
            raise Spotifice.IOError(
                streamed_file.track.filename, f"Error reading file: {e}")

    # ---- Secure Stream Management (usado por SecureStreamManager) ----
    def open_stream_secure(self, track_id, render_id):
        """
        Abre un stream para un render autenticado.
        Lanza TrackError si la pista no existe.
        Lanza BadIdentity si el render_id no tiene un nombre válido.
        Este método es llamado por SecureStreamManagerI.open_stream después de verificar la autenticación.
        """
        str_render_id = id2str(render_id)
        self.ensure_track_exists(track_id)

        self.active_streams[str_render_id] = StreamedFile(
            self.tracks[track_id], self.media_dir)

        logger.info(f"Secure stream opened for track '{track_id}' on render '{str_render_id}'")

    def close_stream_by_render(self, render_id):
        """
        Cierra un stream dado un render_id.
        Lanza BadIdentity si el render_id no tiene un nombre válido.
        Este método es llamado por SecureStreamManagerI.close después de verificar la autenticación.
        """
        str_render_id = id2str(render_id)
        if stream_state := self.active_streams.pop(str_render_id, None):
            stream_state.close()
            logger.info(f"Secure stream closed for render '{str_render_id}'")

    def get_audio_chunk_secure(self, render_id, chunk_size):
        """
        Obtiene un chunk de audio para un render autenticado.
        Lanza BadIdentity si el render_id no tiene un nombre válido.
        Lanza StreamError si no hay un stream abierto para este render.
        Lanza IOError si hay un error al leer el archivo.
        Este método es llamado por SecureStreamManagerI.get_audio_chunk después de verificar la autenticación.
        """
        str_render_id = id2str(render_id)
        try:
            streamed_file = self.active_streams[str_render_id]
        except KeyError:
            raise Spotifice.StreamError(str_render_id, "No open stream for render")

        try:
            data = streamed_file.read(chunk_size)
            if not data:
                logger.info(f"Track exhausted: '{streamed_file.track.id}'")
                self.close_stream_by_render(render_id)
            return data

        except Exception as e:
            raise Spotifice.IOError(
                streamed_file.track.filename, f"Error reading file: {e}")

    def remove_session(self, render_id, current=None):
        """
        Elimina una sesión del registro de sesiones activas.
        Lanza BadIdentity si el render_id no tiene un nombre válido.
        Este método es llamado por SecureStreamManagerI.close después de verificar la autenticación.
        """
        str_render_id = id2str(render_id)
        if str_render_id in self.active_sessions:
            del self.active_sessions[str_render_id]
            logger.info(f"Session removed for render '{str_render_id}'")

    # ---- PlaylistManager ----
    def get_all_playlists(self, current=None):
        """
        Devuelve todas las playlists disponibles.
        """
        return list(self.playlists.values())

    def get_playlist(self, playlist_id, current=None):
        """
        Devuelve la información de una playlist específica.
        Lanza PlaylistError si no existe.
        """
        if playlist_id not in self.playlists:
            raise Spotifice.PlaylistError(playlist_id, "Playlist not found")
        
        return self.playlists[playlist_id]

    # ---- AuthManager ----
    def authenticate(self, media_render, username, password, current=None):
        """
        Autentica un usuario y devuelve un SecureStreamManager asociado al render.
        
        Comportamiento especial según enunciado:
        - Si ya existe una sesión activa para el mismo render+usuario+password,
        devuelve la sesión existente.
        - Si ya existe una sesión activa para el mismo render pero diferente usuario,
        lanza AuthError.
        """
        # Verificar que el render no sea None
        if not media_render:
            raise Spotifice.BadReference(reason="MediaRender cannot be None")
        
        # Intentar hacer ping al render para verificar que existe
        try:
            render_proxy = media_render.ice_timeout(500)
            render_proxy.ice_ping()
        except Exception as e:
            raise Spotifice.BadReference(reason=f"MediaRender not reachable: {e}")
        
        render_id = media_render.ice_getIdentity()
        str_render_id = id2str(render_id)
        
        # Verificar si ya hay una sesión activa para este render
        if str_render_id in self.active_sessions:
            existing_session = self.active_sessions[str_render_id]
            try:
                existing_user_info = existing_session.get_user_info()
                
                # Caso 1: Mismo usuario y credenciales -> Devolver sesión existente
                if existing_user_info.username == username:
                    # Verificar contraseña para asegurar que coincide
                    if username in self.users:
                        user_data = self.users[username]
                        if self.verify_password(password, user_data['salt'], user_data['digest']):
                            logger.info(f"Reusing existing session for user '{username}', render '{str_render_id}'")
                            return existing_session
                
                # Caso 2: Diferente usuario -> Error
                raise Spotifice.AuthError(
                    reason=f"Render already has an active session with user '{existing_user_info.username}'")
            
            except Ice.ObjectNotExistException:
                # La sesión anterior fue cerrada, eliminarla del registro
                del self.active_sessions[str_render_id]
        
        # Verificar que el usuario existe
        if username not in self.users:
            raise Spotifice.AuthError(reason="Invalid username or password")
        
        user_data = self.users[username]
        
        # Verificar la contraseña
        if not self.verify_password(password, user_data['salt'], user_data['digest']):
            raise Spotifice.AuthError(reason="Invalid username or password")
        
        # Crear UserInfo
        user_info = Spotifice.UserInfo(
            username=username,
            fullname=user_data.get('fullname', ''),
            email=user_data.get('email', ''),
            is_premium=user_data.get('is_premium', False),
            created_at=self._parse_iso_date(user_data.get('created_at', ''))
        )
        
        # Crear SecureStreamManager
        stream_manager_servant = SecureStreamManagerI(
            user_info, render_id, self, self.adapter)
        
        # Añadir al adapter con identidad única
        import uuid
        stream_manager_identity = Ice.stringToIdentity(
            f"SecureStreamManager-{username}-{uuid.uuid4()}")
        stream_manager_proxy = self.adapter.add(
            stream_manager_servant, stream_manager_identity)
        
        # Registrar la sesión
        self.active_sessions[str_render_id] = Spotifice.SecureStreamManagerPrx.uncheckedCast(
            stream_manager_proxy)
        
        logger.info(f"Authenticated user '{username}' for render '{str_render_id}'")
        
        return self.active_sessions[str_render_id]

    # ---- MediaFinder (Hito 3) ----
    def find_track(self, track_id, listener, current=None):
        """
        Busca una pista por su ID. Si la tiene, responde al listener.
        Este metodo es invocado via IceStorm desde el FinderTopic.
        """
        if track_id in self.tracks:
            track_info = self.tracks[track_id]
            try:
                # Responder al listener con la informacion de la pista
                listener.track_found(track_info, self.server_proxy)
                logger.info(f"Respondido find_track para '{track_id}'")
            except Ice.Exception as e:
                logger.warning(f"Error respondiendo find_track: {e}")
        else:
            logger.debug(f"Track '{track_id}' no encontrado en este servidor")

    def find_playlist(self, playlist_id, listener, current=None):
        """
        Busca una playlist por su ID. Si la tiene, responde al listener.
        Este metodo es invocado via IceStorm desde el FinderTopic.
        """
        if playlist_id in self.playlists:
            playlist = self.playlists[playlist_id]
            try:
                # Responder al listener con la informacion de la playlist
                listener.playlist_found(playlist, self.server_proxy)
                logger.info(f"Respondido find_playlist para '{playlist_id}'")
            except Ice.Exception as e:
                logger.warning(f"Error respondiendo find_playlist: {e}")
        else:
            logger.debug(f"Playlist '{playlist_id}' no encontrada en este servidor")


def get_topic_manager(ic, properties):
    """
    Obtiene el TopicManager de IceStorm.
    Devuelve None si no esta configurado.
    """
    proxy_str = properties.getProperty("IceStorm.TopicManager.Proxy")
    if not proxy_str:
        return None

    try:
        proxy = ic.stringToProxy(proxy_str)
        topic_manager = IceStorm.TopicManagerPrx.checkedCast(proxy)
        return topic_manager
    except Ice.Exception as e:
        logger.warning(f"No se pudo conectar con IceStorm: {e}")
        return None


def get_or_create_topic(topic_manager, topic_name):
    """
    Obtiene un topic existente o lo crea si no existe.
    """
    try:
        topic = topic_manager.retrieve(topic_name)
        logger.info(f"Topic '{topic_name}' recuperado")
    except IceStorm.NoSuchTopic:
        try:
            topic = topic_manager.create(topic_name)
            logger.info(f"Topic '{topic_name}' creado")
        except IceStorm.TopicExists:
            topic = topic_manager.retrieve(topic_name)
            logger.info(f"Topic '{topic_name}' recuperado (race condition)")

    return topic


class AnnouncerThread(threading.Thread):
    """
    Hilo que envia anuncios periodicos al DiscoveryTopic.
    """
    def __init__(self, announce_publisher, server_proxy, interval_secs):
        """
        Inicializa el hilo de anuncios.
        - announce_publisher: proxy del AnnounceListener para enviar anuncios
        - server_proxy: proxy del propio servidor para incluir en los anuncios
        - interval_secs: intervalo en segundos entre anuncios
        """
        super().__init__(daemon=True)
        self.announce_publisher = announce_publisher
        self.server_proxy = server_proxy
        self.interval_secs = interval_secs
        self._stop_event = threading.Event()

    def run(self):
        """
        Envia anuncios periodicos hasta que se indique que se detenga.
        """
        logger.info(f"Iniciando anuncios periodicos cada {self.interval_secs} segundos")
        while not self._stop_event.wait(self.interval_secs):
            try:
                self.announce_publisher.server_up(self.server_proxy)
                logger.debug("Anuncio enviado")
            except Ice.Exception as e:
                logger.warning(f"Error enviando anuncio: {e}")

    def stop(self):
        """
        Indica al hilo que se detenga.
        """
        self._stop_event.set()

def main(ic):
    """
    Función principal del servidor. Configura el MediaServer, se registra en IceStorm, y maneja el ciclo de vida.
    """
    properties = ic.getProperties()
    media_dir = properties.getPropertyWithDefault(
        'MediaServer.Content', 'media')
    playlist_dir = properties.getPropertyWithDefault(
        'MediaServer.Playlists', 'playlists')
    users_file = properties.getPropertyWithDefault(
        'MediaServer.UsersFile', 'users.json')

    # Propiedades del Hito 3
    identity_str = properties.getPropertyWithDefault(
        'MediaServer.Identity', str(uuid.uuid4()))
    discovery_topic_name = properties.getPropertyWithDefault(
        'Discovery.TopicName', 'DiscoveryTopic')
    finder_topic_name = properties.getPropertyWithDefault(
        'Finder.TopicName', 'FinderTopic')
    announce_interval = int(properties.getPropertyWithDefault(
        'Discovery.AnnounceIntervalSecs', '15'))

    adapter = ic.createObjectAdapter("MediaServerAdapter")

    # Crear servant
    servant = MediaServerI(
        Path(media_dir), Path(playlist_dir), Path(users_file), adapter)

    # Registrar con identidad configurable
    identity = ic.stringToIdentity(identity_str)
    proxy = adapter.add(servant, identity)
    server_proxy = Spotifice.MediaServerPrx.uncheckedCast(proxy)
    servant.set_server_proxy(server_proxy)
    logger.info(f"MediaServer: {proxy}")

    # Variables para cleanup
    announcer_thread = None
    discovery_topic = None
    finder_topic = None
    finder_subscriber_proxy = None

    # Configurar IceStorm si esta disponible
    topic_manager = get_topic_manager(ic, properties)
    if topic_manager:
        # Suscribirse al FinderTopic para recibir busquedas
        finder_topic = get_or_create_topic(topic_manager, finder_topic_name)
        finder_subscriber_identity = ic.stringToIdentity(
            f"finder-subscriber-{identity_str}")
        finder_subscriber_proxy = adapter.add(servant, finder_subscriber_identity)
        
        qos = {}
        try:
            finder_topic.subscribeAndGetPublisher(qos, finder_subscriber_proxy)
            logger.info(f"Suscrito al topic '{finder_topic_name}'")
        except IceStorm.AlreadySubscribed:
            logger.warning(f"Ya suscrito al topic '{finder_topic_name}'")

        # Configurar anuncios al DiscoveryTopic
        discovery_topic = get_or_create_topic(topic_manager, discovery_topic_name)
        discovery_publisher = discovery_topic.getPublisher()
        announce_publisher = Spotifice.AnnounceListenerPrx.uncheckedCast(discovery_publisher)

        # Enviar anuncio inicial
        try:
            announce_publisher.server_up(server_proxy)
            logger.info("Anuncio inicial enviado")
        except Ice.Exception as e:
            logger.warning(f"Error enviando anuncio inicial: {e}")

        # Iniciar hilo de anuncios periodicos
        announcer_thread = AnnouncerThread(
            announce_publisher, server_proxy, announce_interval)
        announcer_thread.start()
    else:
        logger.warning("IceStorm no configurado, funcionalidades de Hito 3 deshabilitadas")

    adapter.activate()
    ic.waitForShutdown()

    # Cleanup
    if announcer_thread:
        announcer_thread.stop()
        announcer_thread.join(timeout=2)

    if topic_manager and discovery_topic:
        try:
            # Anunciar baja
            discovery_publisher = discovery_topic.getPublisher()
            announce_publisher = Spotifice.AnnounceListenerPrx.uncheckedCast(discovery_publisher)
            announce_publisher.server_down(server_proxy)
            logger.info("Anuncio de baja enviado")
        except Ice.Exception as e:
            logger.warning(f"Error enviando anuncio de baja: {e}")

    if finder_topic and finder_subscriber_proxy:
        try:
            finder_topic.unsubscribe(finder_subscriber_proxy)
            logger.info(f"Desuscrito del topic '{finder_topic_name}'")
        except Exception as e:
            logger.warning(f"Error al desuscribirse: {e}")

    logger.info("Shutdown")


if __name__ == "__main__":
    """
    Punto de entrada del servidor. Inicializa Ice, configura el MediaServer, y maneja el ciclo de vida.
    """
    if len(sys.argv) < 2:
        sys.exit("Usage: media_server.py <config-file>")

    try:
        with Ice.initialize(sys.argv[1]) as communicator:
            main(communicator)
    except KeyboardInterrupt:
        logger.info("Server interrupted by user.")
