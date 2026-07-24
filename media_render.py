#!/usr/bin/env python3
import logging
import sys
import threading
import uuid
from contextlib import contextmanager

import Ice
import IceStorm
from Ice import identityToString as id2str

from gst_player import GstPlayer

Ice.loadSlice('-I{} spotifice_v3.ice'.format(Ice.getSliceDir()))    # type: ignore # noqa: E402
import Spotifice                                                    # type: ignore # noqa: E402

logging.basicConfig(level=logging.INFO)                             # Configuración básica de logging    
logger = logging.getLogger("MediaRender")                           # Logger específico para MediaRender


class MediaRenderI(Spotifice.MediaRender):
    """
    Implementación del MediaRender. Maneja la reproducción de pistas y playlists, 
    y se comunica con el MediaServer para obtener información y datos de audio.
    Mantiene un historial de pistas reproducidas para permitir la función "previous".
    Soporta anuncios periódicos al DiscoveryTopic usando IceStorm.
    """
    def __init__(self, player):
        """
        Inicializa el MediaRender con un reproductor de audio.
        - player: instancia de GstPlayer para manejar la reproducción local.
        - Inicialmente no está vinculado a ningún MediaServer ni SecureStreamManager.
        - current_track, current_playlist e índices se inicializan en None o -1.
        - repeat se inicializa en False.
        - history se inicializa como lista vacía para almacenar el historial de pistas reproducidas.
        - _skip_history_update es un flag interno para evitar añadir al historial cuando se llama a play() 
        desde dentro de keep_playing_state.
        """
        self.player = player
        self.server: Spotifice.MediaServerPrx = None
        self.stream_manager: Spotifice.SecureStreamManagerPrx = None
        self.current_track = None
        self.current_playlist = None
        self.current_playlist_index = -1
        self.repeat = False
        self.history = []  # Historial de pistas reproducidas
        self._skip_history_update = False  # Flag interno para evitar duplicados en historial

    def ensure_player_stopped(self):
        """
        Verifica que el reproductor esté completamente parado.
        Lanza PlayerError si el reproductor está reproduciendo o pausado.
        """
        if self.player.is_playing():
            raise Spotifice.PlayerError(reason="Already playing")

    def ensure_server_bound(self):
        """
        Verifica que el MediaRender esté vinculado a un MediaServer.
        Lanza BadReference si no hay un MediaServer vinculado.
        """
        if not self.server:
            raise Spotifice.BadReference(reason="No MediaServer bound")

    # --- RenderConnectivity ---
    def bind_media_server(self, media_server, stream_manager=None, current=None):
        """
        Vincula el render a un MediaServer y opcionalmente a un SecureStreamManager.
        
        En Hito 2, el stream_manager es obligatorio para operaciones de streaming.
        El media_server se mantiene para operaciones públicas (MusicLibrary, PlaylistManager).
        """
        try:
            proxy = media_server.ice_timeout(500)
            proxy.ice_ping()
        except Ice.ConnectionRefusedException as e:
            raise Spotifice.BadReference(reason=f"MediaServer not reachable: {e}")

        self.server = media_server
        self.stream_manager = stream_manager
        
        # Reiniciar historial al cambiar de servidor
        self.history = []
        
        if stream_manager:
            logger.info(f"Bound to MediaServer '{id2str(media_server.ice_getIdentity())}' with authenticated stream manager")
        else:
            logger.info(f"Bound to MediaServer '{id2str(media_server.ice_getIdentity())}' (no authentication)")

    def unbind_media_server(self, current=None):
        """
        Desvincula el render del MediaServer. Detiene cualquier reproducción en curso y limpia el estado.
        """
        self.stop(current)
        self.server = None
        self.stream_manager = None
        self.history = []
        logger.info("Unbound MediaServer")

    # --- ContentManager ---
    def load_track(self, track_id, current=None):
        """
        Carga una pista individual y actualiza el historial.
        """
        self.ensure_server_bound()

        try:
            with self.keep_playing_state(current):
                self.current_track = self.server.get_track_info(track_id)
                # Añadir al historial solo si es diferente de la última
                if not self.history or self.history[-1] != track_id:
                    self.history.append(track_id)
                # Descargar playlist al cargar una pista individual
                self.current_playlist = None
                self.current_playlist_index = -1

            logger.info(f"Current track set to: {self.current_track.title}")

        except Spotifice.TrackError as e:
            logger.error(f"Error setting track: {e.reason}")
            raise

    def get_current_track(self, current=None):
        """
        Devuelve la pista actualmente cargada.
        """
        return self.current_track

    def load_playlist(self, playlist_id, current=None):
        """
        Carga una playlist y automáticamente carga la primera pista.
        No inicia la reproducción automáticamente.
        Reinicia el historial.
        """
        self.ensure_server_bound()

        try:
            # Obtener la playlist del servidor
            playlist = self.server.get_playlist(playlist_id)
            
            if not playlist.track_ids:
                raise Spotifice.PlaylistError(
                    playlist_id, "Playlist is empty")

            # Detener reproducción antes de cargar playlist
            # (load_playlist siempre deja el estado en STOPPED)
            if self.player.is_playing():
                self.player.stop()

            # Guardar la playlist actual
            self.current_playlist = playlist
            self.current_playlist_index = 0
            
            # Reiniciar historial al cargar playlist
            self.history = []
            
            # Cargar la primera pista (solo info, sin reproducir)
            first_track_id = playlist.track_ids[0]
            self.current_track = self.server.get_track_info(first_track_id)
            
            logger.info(f"Loaded playlist '{playlist.name}' with {len(playlist.track_ids)} tracks")
            logger.info(f"Current track set to: {self.current_track.title}")

        except Spotifice.PlaylistError as e:
            logger.error(f"Error loading playlist: {e.reason}")
            raise
        except Spotifice.TrackError as e:
            logger.error(f"Error loading track from playlist: {e.reason}")
            raise

    # --- PlaybackController ---
    @contextmanager
    def keep_playing_state(self, current):
        """
        Context manager que preserva el estado de reproducción al cargar una nueva pista.
        Distingue entre PLAYING, PAUSED y STOPPED.
        """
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
            # Activar flag para que play() no añada al historial
            self._skip_history_update = True
            try:
                if was_playing:
                    self.play(current)
                elif was_paused:
                    self.play(current)
                    self.pause(current)
            finally:
                self._skip_history_update = False

    def play(self, current=None):
        """
        Inicia la reproducción de la pista actual.
        Si el reproductor está pausado, simplemente reanuda.
        Si hay una playlist cargada y la pista termina, avanza automáticamente.
        
        En Hito 2, usa SecureStreamManager para streaming autenticado.
        """
        assert current, "remote invocation required"
        
        self.ensure_server_bound()

        if not self.current_track:
            raise Spotifice.TrackError(reason="No track loaded")

        # Si está pausado, simplemente reanudar
        if self.player.is_playing() and self.player.get_state() == 'PAUSED':
            self.player.resume()
            logger.info("Resumed from pause")
            return

        # Verificar que no esté reproduciendo ya
        if self.player.is_playing() and self.player.get_state() == 'PLAYING':
            raise Spotifice.PlayerError(reason="Already playing")

        def get_chunk_hook(chunk_size):
            """
            Hook que el reproductor llama para obtener el siguiente chunk de audio.
            Usa SecureStreamManager si está disponible, sino el método clásico del servidor.
            """
            try:
                # Usar SecureStreamManager si está disponible, sino usar StreamManager clásico
                if self.stream_manager:
                    return self.stream_manager.get_audio_chunk(chunk_size)
                else:
                    return self.server.get_audio_chunk(current.id, chunk_size)
            except Spotifice.IOError as e:
                logger.error(e)
            except Ice.Exception as e:
                logger.critical(e)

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

        # Añadir al historial al iniciar reproducción (solo si no es llamada interna)
        if not self._skip_history_update:
            if not self.history or self.history[-1] != self.current_track.id:
                self.history.append(self.current_track.id)

        try:
            # Usar SecureStreamManager si está disponible
            if self.stream_manager:
                self.stream_manager.open_stream(self.current_track.id)
            else:
                self.server.open_stream(self.current_track.id, current.id)
        except Spotifice.BadIdentity as e:
            logger.error(f"Error starting stream: {e.reason}")
            raise Spotifice.StreamError(reason="Strean setup failed")

        self.player.configure(get_chunk_hook, track_exhausted_hook)
        if not self.player.confirm_play_starts():
            raise Spotifice.PlayerError(reason="Failed to confirm playback")

    def stop(self, current=None):
        """
        Detiene la reproducción. La pista actual se reinicia pero se mantiene cargada.
        """
        if self.server and current:
            # Usar SecureStreamManager si está disponible
            if self.stream_manager:
                try:
                    self.stream_manager.close_stream()
                except Exception as e:
                    logger.warning(f"Error closing secure stream: {e}")
            else:
                self.server.close_stream(current.id)

        if not self.player.stop():
            raise Spotifice.PlayerError(reason="Failed to confirm stop")

        logger.info("Stopped")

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
        logger.info("Paused")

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

        # ID de la pista actual
        current_track_id = self.current_track.id if self.current_track else ""

        return Spotifice.PlaybackStatus(
            state=state,
            current_track_id=current_track_id,
            repeat=self.repeat
        )

    def next(self, current=None):
        """
        Avanza a la siguiente pista en la playlist.
        Si no hay playlist, no hace nada.
        Si está al final y repeat está activado, vuelve al inicio.
        Mantiene el estado de reproducción (playing/stopped).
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
        
        try:
            with self.keep_playing_state(current):
                self.current_track = self.server.get_track_info(next_track_id)
                # Añadir al historial (importante para previous)
                if not self.history or self.history[-1] != next_track_id:
                    self.history.append(next_track_id)
            
            logger.info(f"Next track: {self.current_track.title}")
        except Spotifice.TrackError as e:
            logger.error(f"Error loading next track: {e.reason}")
            raise Spotifice.PlaylistError(next_track_id, f"Error loading track: {e.reason}")

    def previous(self, current=None):
        """
        Retrocede a la pista anterior en el historial.
        Si no hay pista anterior, no hace nada.
        Mantiene el estado de reproducción.
        """
        # Necesitamos al menos 2 elementos en el historial para retroceder
        # (la pista actual y la anterior)
        if len(self.history) < 2:
            # No hay pista anterior
            return

        # Remover la pista actual del historial
        self.history.pop()
        
        # Obtener la pista anterior
        previous_track_id = self.history[-1]

        try:
            with self.keep_playing_state(current):
                self.current_track = self.server.get_track_info(previous_track_id)
            
            # Si estamos en una playlist, actualizar el índice
            if self.current_playlist:
                try:
                    self.current_playlist_index = self.current_playlist.track_ids.index(
                        previous_track_id)
                except ValueError:
                    # La pista anterior no está en la playlist actual
                    # Esto puede pasar si se cargó una playlist después
                    pass
            
            logger.info(f"Previous track: {self.current_track.title}")
        except Spotifice.TrackError as e:
            logger.error(f"Error loading previous track: {e.reason}")
            raise Spotifice.PlaylistError(previous_track_id, f"Error loading track: {e.reason}")

    def set_repeat(self, value, current=None):
        """
        Activa o desactiva el modo de repetición.
        """
        self.repeat = value
        logger.info(f"Repeat mode: {'enabled' if value else 'disabled'}")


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
    def __init__(self, announce_publisher, render_proxy, interval_secs):
        """
        Inicializa el hilo de anuncios.
        - announce_publisher: proxy del AnnounceListener para enviar anuncios
        - render_proxy: proxy del propio render para incluir en los anuncios
        - interval_secs: intervalo en segundos entre anuncios
        """
        super().__init__(daemon=True)
        self.announce_publisher = announce_publisher
        self.render_proxy = render_proxy
        self.interval_secs = interval_secs
        self._stop_event = threading.Event()

    def run(self):
        """
        Envia anuncios periodicos hasta que se indique que se detenga.
        """
        logger.info(f"Iniciando anuncios periodicos cada {self.interval_secs} segundos")
        while not self._stop_event.wait(self.interval_secs):
            try:
                self.announce_publisher.server_up(self.render_proxy)
                logger.debug("Anuncio enviado")
            except Ice.Exception as e:
                logger.warning(f"Error enviando anuncio: {e}")

    def stop(self):
        """
        Indica al hilo que se detenga.
        """
        self._stop_event.set()


def main(ic, player):
    """
    Función principal del MediaRender. Configura el MediaRender, se registra en IceStorm, y maneja el ciclo de vida.
    - ic: comunicador de Ice ya inicializado
    - player: instancia de GstPlayer para manejar la reproducción local
    Configura anuncios periódicos al DiscoveryTopic si IceStorm está disponible.
    Al shutdown, envía un anuncio de baja al DiscoveryTopic.
    """
    properties = ic.getProperties()

    # Propiedades del Hito 3
    identity_str = properties.getPropertyWithDefault(
        'MediaRender.Identity', str(uuid.uuid4()))
    discovery_topic_name = properties.getPropertyWithDefault(
        'Discovery.TopicName', 'DiscoveryTopic')
    announce_interval = int(properties.getPropertyWithDefault(
        'Discovery.AnnounceIntervalSecs', '15'))

    servant = MediaRenderI(player)

    adapter = ic.createObjectAdapter("MediaRenderAdapter")

    # Registrar con identidad configurable
    identity = ic.stringToIdentity(identity_str)
    proxy = adapter.add(servant, identity)
    render_proxy = Spotifice.MediaRenderPrx.uncheckedCast(proxy)
    logger.info(f"MediaRender: {proxy}")

    # Variables para cleanup
    announcer_thread = None
    discovery_topic = None

    # Configurar IceStorm si esta disponible
    topic_manager = get_topic_manager(ic, properties)
    if topic_manager:
        # Configurar anuncios al DiscoveryTopic
        discovery_topic = get_or_create_topic(topic_manager, discovery_topic_name)
        discovery_publisher = discovery_topic.getPublisher()
        announce_publisher = Spotifice.AnnounceListenerPrx.uncheckedCast(discovery_publisher)

        # Enviar anuncio inicial
        try:
            announce_publisher.server_up(render_proxy)
            logger.info("Anuncio inicial enviado")
        except Ice.Exception as e:
            logger.warning(f"Error enviando anuncio inicial: {e}")

        # Iniciar hilo de anuncios periodicos
        announcer_thread = AnnouncerThread(
            announce_publisher, render_proxy, announce_interval)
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
            announce_publisher.server_down(render_proxy)
            logger.info("Anuncio de baja enviado")
        except Ice.Exception as e:
            logger.warning(f"Error enviando anuncio de baja: {e}")

    logger.info("Shutdown")


if __name__ == "__main__":
    """
    Punto de entrada del MediaRender. Inicializa Ice, configura el MediaRender, y maneja el ciclo de vida.
    - Verifica que se proporcione un archivo de configuración.
    - Inicializa el GstPlayer.
    - Inicializa Ice con el archivo de configuración y llama a main().
    - Maneja KeyboardInterrupt para permitir una salida limpia.
    - Asegura que el GstPlayer se cierre correctamente al finalizar.
    """
    if len(sys.argv) < 2:
        sys.exit("Usage: media_render.py <config-file>")

    player = GstPlayer()
    player.start()
    try:
        with Ice.initialize(sys.argv[1]) as communicator:
            main(communicator, player)
    except KeyboardInterrupt:
        logger.info("Server interrupted by user.")
    finally:
        player.shutdown()
