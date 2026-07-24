#!/usr/bin/env python3
"""
MediaDirectory - Servicio de directorio para Spotifice (Hito 3).

Este servicio mantiene un registro actualizado de los MediaServer y MediaRender
disponibles en el sistema distribuido. Implementa las interfaces:
- AnnounceListener: recibe notificaciones de presencia vía IceStorm
- Directory: permite a los clientes consultar el inventario de objetos activos
"""
import logging
import sys
import threading
import uuid

import Ice
import IceStorm
from Ice import identityToString as id2str

Ice.loadSlice('-I{} spotifice_v3.ice'.format(Ice.getSliceDir()))
import Spotifice  # type: ignore # noqa: E402

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("MediaDirectory")


class MediaDirectoryI(Spotifice.MediaDirectory):
    """
    Implementación del servicio de directorio.
    Mantiene listas actualizadas de MediaServer y MediaRender disponibles.
    """
    def __init__(self):
        """
        Inicializa los diccionarios para servidores y renders, y el lock para sincronización.
        """
        self._lock = threading.Lock()
        # Diccionarios: identity_str -> proxy
        self._media_servers = {}
        self._media_renders = {}

    # --- AnnounceListener interface ---
    def server_up(self, proxy, current=None):
        """
        Registra un servidor (MediaServer o MediaRender) como disponible.
        Se invoca cuando un servidor anuncia su presencia.
        """
        if not proxy:
            logger.warning("Recibido server_up con proxy None")
            return

        identity = proxy.ice_getIdentity()
        identity_str = id2str(identity)

        with self._lock:
            # Intentar determinar el tipo de servidor
            # Primero intentamos como MediaServer
            try:
                media_server_prx = Spotifice.MediaServerPrx.checkedCast(proxy)
                if media_server_prx:
                    is_new = identity_str not in self._media_servers
                    self._media_servers[identity_str] = media_server_prx
                    if is_new:
                        logger.info(f"MediaServer registrado: {identity_str}")
                    return
            except Ice.Exception:
                pass

            # Si no es MediaServer, intentar como MediaRender
            try:
                media_render_prx = Spotifice.MediaRenderPrx.checkedCast(proxy)
                if media_render_prx:
                    is_new = identity_str not in self._media_renders
                    self._media_renders[identity_str] = media_render_prx
                    if is_new:
                        logger.info(f"MediaRender registrado: {identity_str}")
                    return
            except Ice.Exception:
                pass

            logger.warning(f"Proxy desconocido recibido en server_up: {identity_str}")

    def server_down(self, proxy, current=None):
        """
        Elimina un servidor del registro cuando anuncia su baja.
        """
        if not proxy:
            logger.warning("Recibido server_down con proxy None")
            return

        identity = proxy.ice_getIdentity()
        identity_str = id2str(identity)

        with self._lock:
            if identity_str in self._media_servers:
                del self._media_servers[identity_str]
                logger.info(f"MediaServer eliminado: {identity_str}")
            elif identity_str in self._media_renders:
                del self._media_renders[identity_str]
                logger.info(f"MediaRender eliminado: {identity_str}")
            else:
                logger.warning(f"Servidor desconocido en server_down: {identity_str}")

    # --- Directory interface ---
    def get_media_servers(self, current=None):
        """
        Devuelve la lista de MediaServer actualmente registrados.
        """
        with self._lock:
            servers = list(self._media_servers.values())
            logger.debug(f"Consultados {len(servers)} MediaServers")
            return servers

    def get_media_renders(self, current=None):
        """
        Devuelve la lista de MediaRender actualmente registrados.
        """
        with self._lock:
            renders = list(self._media_renders.values())
            logger.debug(f"Consultados {len(renders)} MediaRenders")
            return renders

def get_topic_manager(ic, properties):
    """
    Obtiene el TopicManager de IceStorm.
    Devuelve None si no está configurado.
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

def main(ic):
    """
    Función principal del servicio MediaDirectory.
    Configura el adaptador, registra el servant, y se suscribe al topic de descubrimiento.
    """
    properties = ic.getProperties()

    # Leer propiedades de configuración
    identity_str = properties.getPropertyWithDefault(
        "MediaDirectory.Identity", "directory")
    discovery_topic_name = properties.getPropertyWithDefault(
        "Discovery.TopicName", "DiscoveryTopic")

    # Crear adaptador
    adapter = ic.createObjectAdapter("MediaDirectoryAdapter")

    # Crear el servant del directorio
    directory_servant = MediaDirectoryI()

    # Registrar el servant con la identidad configurada
    identity = ic.stringToIdentity(identity_str)
    directory_proxy = adapter.add(directory_servant, identity)
    logger.info(f"MediaDirectory: {directory_proxy}")

    # Variables para cleanup
    discovery_topic = None
    subscriber_proxy = None

    # Obtener TopicManager y suscribirse al topic de descubrimiento
    topic_manager = get_topic_manager(ic, properties)
    if topic_manager:
        discovery_topic = get_or_create_topic(topic_manager, discovery_topic_name)

        # Suscribirse al topic como AnnounceListener
        # Usamos una identidad única para el suscriptor
        subscriber_identity = ic.stringToIdentity(f"directory-subscriber-{uuid.uuid4()}")
        subscriber_proxy = adapter.add(directory_servant, subscriber_identity)

        # QoS para la suscripción (vacío por defecto)
        qos = {}
        try:
            discovery_topic.subscribeAndGetPublisher(qos, subscriber_proxy)
            logger.info(f"Suscrito al topic '{discovery_topic_name}'")
        except IceStorm.AlreadySubscribed:
            logger.warning(f"Ya suscrito al topic '{discovery_topic_name}'")
    else:
        logger.warning("IceStorm no configurado, el directorio funcionara sin suscripcion automatica")

    # Activar el adaptador
    adapter.activate()

    logger.info("MediaDirectory listo y esperando anuncios...")

    # Esperar shutdown
    ic.waitForShutdown()

    # Desuscribirse al cerrar
    if discovery_topic and subscriber_proxy:
        try:
            discovery_topic.unsubscribe(subscriber_proxy)
            logger.info(f"Desuscrito del topic '{discovery_topic_name}'")
        except Exception as e:
            logger.warning(f"Error al desuscribirse: {e}")

    logger.info("Shutdown")


if __name__ == "__main__":
    """
    Punto de entrada del servicio MediaDirectory.
    Lee la configuración, inicializa el comunicador y ejecuta el servicio.
    Maneja KeyboardInterrupt para un shutdown limpio.
    """    
    if len(sys.argv) < 2:
        sys.exit("Usage: media_directory.py <config-file>")

    try:
        with Ice.initialize(sys.argv[1]) as communicator:
            main(communicator)
    except KeyboardInterrupt:
        logger.info("Server interrupted by user.")
