#!/usr/bin/env python3
"""
Cliente de control para demostrar las funcionalidades de Spotifice.
Actualizado para usar spotifice_v3.ice con soporte de:
- Autenticación (Hito 2)
- Búsqueda de medios y directorio (Hito 3)
"""
import sys
import threading
import uuid
from time import sleep

import Ice
import IceStorm

Ice.loadSlice('-I{} spotifice_v3.ice'.format(Ice.getSliceDir()))
import Spotifice  # type: ignore # noqa: E402


def get_proxy(ic, property, cls):
    """
    Obtiene un proxy a partir de una propiedad de configuración y verifica su validez.
    - ic: el comunicador de Ice
    - property: el nombre de la propiedad que contiene el proxy (ej. 'MediaServer.Proxy')
    - cls: la clase de proxy esperada (ej. Spotifice.MediaServerPrx)
    """
    proxy = ic.propertyToProxy(property)

    for _ in range(5):
        try:
            proxy.ice_ping()
            break
        except Ice.ConnectionRefusedException:
            sleep(0.5)

    object = cls.checkedCast(proxy)
    if object is None:
        raise RuntimeError(f'Invalid proxy for {property}')

    return object


def print_status(render):
    """
    Imprime el estado actual del reproductor
    - render: proxy del MediaRender para consultar su estado
    """
    status = render.get_status()
    print(f"\n{'='*60}")
    print(f"Estado actual:")
    print(f"  Estado:  {status.state}")
    print(f"  Track:   {status.current_track_id}")
    print(f"  Repeat:  {status.repeat}")
    print(f"{'='*60}\n")


class MediaFinderListenerI(Spotifice.MediaFinderListener):
    """
    Implementación del listener para recibir respuestas de búsqueda.
    """
    def __init__(self):
        """
        Inicializa el listener con listas vacías y un lock para sincronización.
        """
        self.found_tracks = []
        self.found_playlists = []
        self._lock = threading.Lock()
        self._event = threading.Event()

    def track_found(self, track_info, media_server, current=None):
        """
        Recibe una respuesta de búsqueda de track.
        - track_info: información del track encontrado
        - media_server: el servidor donde se encontró el track
        - current: información adicional (opcional)
        """
        with self._lock:
            self.found_tracks.append((track_info, media_server))
            print(f"  [ENCONTRADO] Track '{track_info.title}' en servidor")
        self._event.set()

    def playlist_found(self, playlist, media_server, current=None):
        """
        Recibe una respuesta de búsqueda de playlist.
        - playlist: información de la playlist encontrada
        - media_server: el servidor donde se encontró la playlist
        - current: información adicional (opcional)
        """
        with self._lock:
            self.found_playlists.append((playlist, media_server))
            print(f"  [ENCONTRADO] Playlist '{playlist.name}' en servidor")
        self._event.set()

    def wait_for_results(self, timeout=2.0):
        """
        Espera a recibir al menos un resultado.
        - timeout: tiempo máximo a esperar en segundos
        """
        self._event.wait(timeout)

    def reset(self):
        """
        Reinicia el listener para una nueva búsqueda.
        """
        with self._lock:
            self.found_tracks = []
            self.found_playlists = []
            self._event.clear()


def get_topic_manager(ic, properties):
    """
    Obtiene el TopicManager de IceStorm.
    - ic: el comunicador de Ice
    - properties: las propiedades de configuración para obtener el proxy del TopicManager
    """
    proxy_str = properties.getProperty("IceStorm.TopicManager.Proxy")
    if not proxy_str:
        return None

    try:
        proxy = ic.stringToProxy(proxy_str)
        return IceStorm.TopicManagerPrx.checkedCast(proxy)
    except Ice.Exception:
        return None


def get_or_create_topic(topic_manager, topic_name):
    """
    Obtiene un topic existente o lo crea si no existe.
    - topic_manager: el proxy del TopicManager de IceStorm
    - topic_name: el nombre del topic a obtener o crear
    """
    try:
        return topic_manager.retrieve(topic_name)
    except IceStorm.NoSuchTopic:
        try:
            return topic_manager.create(topic_name)
        except IceStorm.TopicExists:
            return topic_manager.retrieve(topic_name)


def demo_directory(ic, properties):
    """
    Demuestra el uso del servicio de directorio (Hito 3).
    """
    print("\n" + "="*60)
    print("DEMOSTRACIÓN DEL SERVICIO DE DIRECTORIO (Hito 3)")
    print("="*60)

    directory_proxy_str = properties.getProperty("MediaDirectory.Proxy")
    if not directory_proxy_str:
        print("MediaDirectory.Proxy no configurado, omitiendo demo de directorio")
        return None, None

    try:
        proxy = ic.stringToProxy(directory_proxy_str)
        directory = Spotifice.MediaDirectoryPrx.checkedCast(proxy)
        if not directory:
            print("No se pudo obtener el proxy del directorio")
            return None, None

        print("\nConsultando servidores disponibles...")
        
        servers = directory.get_media_servers()
        print(f"\nMediaServers registrados: {len(servers)}")
        for s in servers:
            print(f"  - {s}")

        renders = directory.get_media_renders()
        print(f"\nMediaRenders registrados: {len(renders)}")
        for r in renders:
            print(f"  - {r}")

        return servers[0] if servers else None, renders[0] if renders else None

    except Ice.Exception as e:
        print(f"Error conectando con el directorio: {e}")
        return None, None


def demo_finder(ic, properties, adapter):
    """
    Demuestra el uso del servicio de busqueda de medios (Hito 3).
    """
    print("\n" + "="*60)
    print("DEMOSTRACIÓN DEL SERVICIO DE BÚSQUEDA (Hito 3)")
    print("="*60)

    topic_manager = get_topic_manager(ic, properties)
    if not topic_manager:
        print("IceStorm no configurado, omitiendo demo de búsqueda")
        return

    finder_topic_name = properties.getPropertyWithDefault(
        "Finder.TopicName", "FinderTopic")

    try:
        finder_topic = get_or_create_topic(topic_manager, finder_topic_name)
        finder_publisher = finder_topic.getPublisher()
        finder = Spotifice.MediaFinderPrx.uncheckedCast(finder_publisher)

        # Crear listener para recibir respuestas
        listener_servant = MediaFinderListenerI()
        listener_identity = ic.stringToIdentity(f"finder-listener-{uuid.uuid4()}")
        listener_proxy = adapter.add(listener_servant, listener_identity)
        listener = Spotifice.MediaFinderListenerPrx.uncheckedCast(listener_proxy)

        # Buscar un track
        print("\nBuscando track 'Portal2-01-Science_is_Fun.mp3'...")
        listener_servant.reset()
        finder.find_track("Portal2-01-Science_is_Fun.mp3", listener)
        listener_servant.wait_for_results(2.0)

        if not listener_servant.found_tracks:
            print("  No se encontraron resultados")

        # Buscar una playlist
        print("\nBuscando playlist 'Portal2-vol1'...")
        listener_servant.reset()
        finder.find_playlist("Portal2-vol1", listener)
        listener_servant.wait_for_results(2.0)

        if not listener_servant.found_playlists:
            print("  No se encontraron resultados")

        # Buscar algo que no existe
        print("\nBuscando track inexistente 'no-existe.mp3'...")
        listener_servant.reset()
        finder.find_track("no-existe.mp3", listener)
        listener_servant.wait_for_results(2.0)

        if not listener_servant.found_tracks:
            print("  No se encontraron resultados (esperado)")

    except Ice.Exception as e:
        print(f"Error en la búsqueda: {e}")


def main(ic):
    """
    Función principal del cliente de control.
    - ic: el comunicador de Ice
    """
    properties = ic.getProperties()

    # Crear adaptador para el listener (necesario para recibir callbacks)
    adapter = ic.createObjectAdapter("MediaControlAdapter")
    adapter.activate()

    # Demo de funcionalidades del Hito 3
    demo_directory(ic, properties)
    demo_finder(ic, properties, adapter)

    print("\n" + "="*60)
    print("DEMOSTRACIÓN DE REPRODUCCIÓN (Hitos 1 y 2)")
    print("="*60)

    server = get_proxy(ic, 'MediaServer.Proxy', Spotifice.MediaServerPrx)
    render = get_proxy(ic, 'MediaRender.Proxy', Spotifice.MediaRenderPrx)

    # Autenticar el render con el servidor
    print("\nAutenticando con usuario 'user' y contraseña 'secret'...")
    try:
        stream_manager = server.authenticate(render, 'user', 'secret')
        print("Autenticación exitosa\n")
    except Spotifice.AuthError as e:
        print(f"Error de autenticación: {e.reason}")
        return

    # Vincular render con server Y stream manager
    render.bind_media_server(server, stream_manager)
    print("Render vinculado al server con autenticación\n")

    # Mostrar playlists disponibles
    print("Playlists disponibles:")
    playlists = server.get_all_playlists()
    for pl in playlists:
        print(f"  - {pl.id}: {pl.name} ({len(pl.track_ids)} tracks)")

    if not playlists:
        print("No playlists found.")
        return

    # Cargar la primera playlist
    print(f"\nCargando playlist: {playlists[0].id}")
    render.load_playlist(playlists[0].id)
    print_status(render)

    # Reproducir
    print("Reproduciendo...")
    render.play()
    sleep(3)
    print_status(render)

    # Pausar
    print("Pausando...")
    render.pause()
    sleep(2)
    print_status(render)

    # Reanudar
    print("Reanudando...")
    render.play()
    sleep(2)
    print_status(render)

    # Siguiente track
    print("Siguiente track...")
    render.next()
    sleep(2)
    print_status(render)

    # Track anterior
    print("Track anterior...")
    render.previous()
    sleep(2)
    print_status(render)

    # Activar repeat
    print("Activando repeat...")
    render.set_repeat(True)
    print_status(render)

    # Desactivar repeat
    print("Desactivando repeat...")
    render.set_repeat(False)
    print_status(render)

    # Obtener información del usuario autenticado
    print("\nInformación del usuario:")
    user_info = stream_manager.get_user_info()
    print(f"  Usuario: {user_info.username}")
    print(f"  Nombre: {user_info.fullname}")
    print(f"  Email: {user_info.email}")
    print(f"  Premium: {user_info.is_premium}")

    # Detener
    print("\nDeteniendo...")
    render.stop()
    print_status(render)

    # Cerrar sesión
    print("\nCerrando sesión...")
    stream_manager.close()
    print("Sesión cerrada")

    print("\nDemostración completada")

if __name__ == '__main__':
    """
    Punto de entrada del cliente de control.
    Se espera un archivo de configuración como argumento, que debe contener al menos:
    - MediaServer.Proxy
    - MediaRender.Proxy
    Opcionalmente, para el directorio y búsqueda:
    - MediaDirectory.Proxy
    - IceStorm.TopicManager.Proxy
    """
    if len(sys.argv) < 2:
        sys.exit("Usage: media_control.py <config-file>")

    with Ice.initialize(['--Ice.Config=' + sys.argv[1]]) as communicator:
        main(communicator)