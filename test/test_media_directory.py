"""
Tests para las funcionalidades del Hito 3: MediaDirectory y MediaFinder.
"""
import threading
import time

import Ice

from media_directory import Spotifice
from media_directory import main as directory_main
from media_server import main as server_main
from media_render import main as render_main
from gst_player import GstPlayer

from .icetest import IceTestCase


class TestMediaDirectory(IceTestCase):
    """
    Tests para el servicio MediaDirectory.
    Nota: Estos tests funcionan sin IceStorm, verificando la funcionalidad básica.
    """
    directory_port = 10102
    server_port = 10100
    render_port = 10101

    def setUp(self):
        """
        Configura el entorno de pruebas creando un servidor de directorio y proxies para el directorio.
        Este método se ejecuta antes de cada test para asegurar un entorno limpio.
        Crea un servidor de directorio con las propiedades especificadas y luego crea un proxy para acceder al directorio en los tests.
        """
        # Crear servidor de directorio
        directory_props = {
            'MediaDirectoryAdapter.Endpoints': f'tcp -p {self.directory_port}',
            'MediaDirectory.Identity': 'directory',
        }
        directory_endpoint = f'directory:default -p {self.directory_port} -t 500'
        self.create_server(directory_main, directory_props)
        self.directory = self.create_proxy(
            directory_endpoint, Spotifice.MediaDirectoryPrx)

    def test_directory_exists(self):
        """
        Verifica que el directorio se puede crear y acceder.
        Este test asegura que el proxy del directorio se ha creado correctamente y que su identidad es la esperada.
        """
        self.assertIsNotNone(self.directory)
        self.assertEqual(self.directory.ice_id(), '::Spotifice::MediaDirectory')

    def test_get_media_servers_empty(self):
        """
        Verifica que inicialmente no hay servidores registrados.
        Este test llama al método get_media_servers del directorio y verifica que la lista de servidores está vacía, lo que es el comportamiento esperado al inicio.
        """
        servers = self.directory.get_media_servers()
        self.assertEqual(len(servers), 0)

    def test_get_media_renders_empty(self):
        """
        Verifica que inicialmente no hay renders registrados.
        Este test llama al método get_media_renders del directorio y verifica que la lista de renders está vacía, lo que es el comportamiento esperado al inicio.
        """
        renders = self.directory.get_media_renders()
        self.assertEqual(len(renders), 0)

    def test_server_up_and_down(self):
        """
        Verifica el registro y baja de un servidor.
        Este test simula el registro de un servidor en el directorio utilizando un proxy falso y 
        luego verifica que el directorio maneja correctamente la llamada sin lanzar excepciones.
        Nota: Dado que el proxy es falso, no se espera que aparezca en la lista de servidores registrados, 
        pero el test asegura que la llamada a server_up no lanza errores.
        """
        # Crear un proxy falso para simular un servidor
        fake_server_proxy = self.client_ic.stringToProxy(
            'fakeServer:tcp -p 19999')
        
        # Simular server_up
        self.directory.server_up(fake_server_proxy)
        
        # Nota: El directorio intenta hacer checkedCast, asi que no aparecera
        # en la lista porque el servidor falso no existe realmente
        # Este test verifica que la llamada no lanza excepción


class TestMediaDirectoryWithServer(IceTestCase):
    """
    Tests de integración del directorio con un MediaServer real.
    """
    directory_port = 10202
    server_port = 10200

    def setUp(self):
        """
        Configura el entorno de pruebas creando un servidor de directorio y un MediaServer real.
        Este método se ejecuta antes de cada test para asegurar un entorno limpio.
        Crea un servidor de directorio con las propiedades especificadas y luego crea un proxy para acceder al directorio. 
        Luego, crea un servidor de MediaServer real con las propiedades especificadas y crea un proxy para acceder al MediaServer en los tests.
        """
        # Crear servidor de directorio
        directory_props = {
            'MediaDirectoryAdapter.Endpoints': f'tcp -p {self.directory_port}',
            'MediaDirectory.Identity': 'directory',
        }
        directory_endpoint = f'directory:default -p {self.directory_port} -t 500'
        self.create_server(directory_main, directory_props)
        self.directory = self.create_proxy(
            directory_endpoint, Spotifice.MediaDirectoryPrx)

        # Crear MediaServer
        server_props = {
            'MediaServerAdapter.Endpoints': f'tcp -p {self.server_port}',
            'MediaServer.Content': 'test/media',
            'MediaServer.Playlists': 'test/playlists',
            'MediaServer.UsersFile': 'users.json',
            'MediaServer.Identity': 'testServer',
        }
        server_endpoint = f'testServer:default -p {self.server_port} -t 500'
        self.create_server(server_main, server_props)
        self.server = self.create_proxy(server_endpoint, Spotifice.MediaServerPrx)

    def test_manual_server_registration(self):
        """
        Verifica el registro manual de un servidor en el directorio.
        Este test simula el registro de un servidor en el directorio utilizando un proxy real del MediaServer creado en el setUp.
        Luego, verifica que el servidor aparece en la lista de servidores registrados en el directorio."""
        # Registrar el servidor manualmente
        self.directory.server_up(self.server)
        
        # Esperar un poco para que se procese
        time.sleep(0.1)
        
        # Verificar que aparece en la lista
        servers = self.directory.get_media_servers()
        self.assertEqual(len(servers), 1)

    def test_manual_server_unregistration(self):
        """
        Verifica la baja manual de un servidor del directorio.
        Este test simula el registro de un servidor en el directorio utilizando un proxy real del MediaServer creado en el setUp, 
        y luego simula la baja del servidor.
        Finalmente, verifica que el servidor ya no aparece en la lista de servidores registrados en el directorio.
        """
        # Registrar primero
        self.directory.server_up(self.server)
        time.sleep(0.1)
        
        # Verificar que esta registrado
        servers = self.directory.get_media_servers()
        self.assertEqual(len(servers), 1)
        
        # Dar de baja
        self.directory.server_down(self.server)
        time.sleep(0.1)
        
        # Verificar que ya no esta
        servers = self.directory.get_media_servers()
        self.assertEqual(len(servers), 0)


class TestMediaFinder(IceTestCase):
    """
    Tests para la interfaz MediaFinder del MediaServer.
    Nota: Estos tests funcionan sin IceStorm, llamando directamente a find_track/find_playlist.
    """
    server_port = 10020
    
    def setUp(self):
        """
        Configura el entorno de pruebas creando un servidor de MediaServer real.
        Este método se ejecuta antes de cada test para asegurar un entorno limpio.
        Crea un servidor de MediaServer real con las propiedades especificadas y crea un proxy para acceder al MediaServer en los tests.
        """
        server_props = {
            'MediaServerAdapter.Endpoints': f'tcp -p {self.server_port}',
            'MediaServer.Content': 'test/media',
            'MediaServer.Playlists': 'test/playlists',
            'MediaServer.UsersFile': 'users.json',
            'MediaServer.Identity': 'finderTestServer',
        }
        server_endpoint = f'finderTestServer:default -p {self.server_port} -t 500'
        self.create_server(server_main, server_props)
        self.server = self.create_proxy(server_endpoint, Spotifice.MediaServerPrx)

    def test_server_implements_media_finder(self):
        """
        Verifica que el servidor implementa la interfaz MediaFinder.
        Este test asegura que el proxy del servidor se ha creado correctamente y que el servidor tiene los métodos find_track y find_playlist, 
        lo que indica que implementa la interfaz MediaFinder.
        """
        # El servidor deberia tener los metodos find_track y find_playlist
        self.assertTrue(hasattr(self.server, 'find_track'))
        self.assertTrue(hasattr(self.server, 'find_playlist'))


class MediaFinderListenerI(Spotifice.MediaFinderListener):
    """
    Implementación de listener para tests de MediaFinder.
    Este listener almacena las pistas y playlists encontradas en listas protegidas por un lock, 
    y utiliza un evento para notificar cuando se reciben resultados.
    """
    def __init__(self):
        """
        Inicializa las listas para almacenar resultados y los mecanismos de sincronización.
        """
        self.found_tracks = []
        self.found_playlists = []
        self._lock = threading.Lock()
        self._event = threading.Event()

    def track_found(self, track_info, media_server, current=None):
        """
        Callback que se llama cuando se encuentra una pista. 
        Almacena la información de la pista y el servidor en una lista protegida por un lock, 
        y luego establece un evento para notificar que se han recibido resultados.
        :param track_info: Información de la pista encontrada
        :param media_server: Servidor que encontró la pista
        :param current: Contexto de la llamada (no utilizado)
        """
        with self._lock:
            self.found_tracks.append((track_info, media_server))
        self._event.set()

    def playlist_found(self, playlist, media_server, current=None):
        """
        Callback que se llama cuando se encuentra una playlist.
        Almacena la información de la playlist y el servidor en una lista protegida por un lock, 
        y luego establece un evento para notificar que se han recibido resultados.
        :param playlist: Información de la playlist encontrada
        :param media_server: Servidor que encontró la playlist
        :param current: Contexto de la llamada (no utilizado)
        """
        with self._lock:
            self.found_playlists.append((playlist, media_server))
        self._event.set()

    def wait_for_results(self, timeout=1.0):
        """
        Espera a que se reciban resultados de pistas o playlists.
        Este método bloquea hasta que se recibe al menos una pista o playlist, o hasta que se alcanza el tiempo de espera especificado. 
        Devuelve True si se recibieron resultados, o False si se alcanzó el tiempo de espera sin recibir resultados.
        :param timeout: Tiempo máximo en segundos para esperar resultados
        :return: True si se recibieron resultados, False si se alcanzó el tiempo de espera sin recibir resultados
        """
        return self._event.wait(timeout)

    def reset(self):
        """
        Resetea el estado del listener para esperar nuevos resultados.
        Limpia las listas de resultados y resetea el evento para que el listener pueda esperar nuevos resultados en pruebas subsecuentes.
        """
        with self._lock:
            self.found_tracks = []
            self.found_playlists = []
            self._event.clear()


class TestMediaFinderWithListener(IceTestCase):
    """
    Tests de MediaFinder con un listener real.
    Nota: Estos tests funcionan sin IceStorm, llamando directamente a find_track/find_playlist con un listener real.
    """
    server_port = 10030
    listener_port = 10031

    def setUp(self):
        """
        Configura el entorno de pruebas creando un servidor de MediaServer real y un listener.
        Este método se ejecuta antes de cada test para asegurar un entorno limpio.
        Crea un servidor de MediaServer real con las propiedades especificadas y crea un proxy para acceder al MediaServer en los tests. 
        Luego, crea un adaptador para el listener, una instancia del listener, 
        y un proxy para el listener que se utilizará en las llamadas a find_track y find_playlist.
        """
        # Crear MediaServer
        server_props = {
            'MediaServerAdapter.Endpoints': f'tcp -p {self.server_port}',
            'MediaServer.Content': 'test/media',
            'MediaServer.Playlists': 'test/playlists',
            'MediaServer.UsersFile': 'users.json',
            'MediaServer.Identity': 'finderServer',
        }
        server_endpoint = f'finderServer:default -p {self.server_port} -t 500'
        self.create_server(server_main, server_props)
        self.server = self.create_proxy(server_endpoint, Spotifice.MediaServerPrx)

        # Crear adaptador para el listener
        self.listener_adapter = self.client_ic.createObjectAdapterWithEndpoints(
            'ListenerAdapter', f'tcp -p {self.listener_port}')
        self.listener_adapter.activate()
        self.addCleanup(self.listener_adapter.destroy)

        # Crear listener
        self.listener_servant = MediaFinderListenerI()
        listener_identity = self.client_ic.stringToIdentity('testListener')
        self.listener_proxy = self.listener_adapter.add(
            self.listener_servant, listener_identity)
        self.listener = Spotifice.MediaFinderListenerPrx.uncheckedCast(
            self.listener_proxy)

    def test_find_track_existing(self):
        """
        Verifica que find_track encuentra una pista existente.
        Este test llama al método find_track del servidor con el nombre de una pista que existe en el contenido del servidor, 
        y luego espera a que el listener reciba la información de la pista encontrada.
        Finalmente, verifica que se recibió la información de la pista y que corresponde a la pista buscada.
        """
        self.listener_servant.reset()
        
        # Buscar una pista que existe
        self.server.find_track('1s.mp3', self.listener)
        
        # Esperar respuesta
        found = self.listener_servant.wait_for_results(2.0)
        self.assertTrue(found)
        self.assertEqual(len(self.listener_servant.found_tracks), 1)
        
        track_info, server = self.listener_servant.found_tracks[0]
        self.assertEqual(track_info.id, '1s.mp3')

    def test_find_track_not_existing(self):
        """
        Verifica que find_track no responde para una pista inexistente.
        Este test llama al método find_track del servidor con el nombre de una pista que no existe en el contenido del servidor,
        y luego espera a que el listener reciba información de la pista encontrada.
        Finalmente, verifica que no se recibió información de la pista, lo que es el comportamiento esperado para una pista inexistente.
        """
        self.listener_servant.reset()
        
        # Buscar una pista que no existe
        self.server.find_track('no-existe.mp3', self.listener)
        
        # Esperar un poco - no deberia haber respuesta
        found = self.listener_servant.wait_for_results(0.5)
        self.assertFalse(found)
        self.assertEqual(len(self.listener_servant.found_tracks), 0)

    def test_find_playlist_existing(self):
        """
        Verifica que find_playlist encuentra una playlist existente.
        Este test llama al método find_playlist del servidor con el nombre de una playlist que existe en el contenido del servidor,
        y luego espera a que el listener reciba la información de la playlist encontrada.
        Finalmente, verifica que se recibió la información de la playlist y que corresponde a la playlist buscada.
        """
        self.listener_servant.reset()
        
        # Buscar una playlist que existe
        self.server.find_playlist('test-playlist-1', self.listener)
        
        # Esperar respuesta
        found = self.listener_servant.wait_for_results(2.0)
        self.assertTrue(found)
        self.assertEqual(len(self.listener_servant.found_playlists), 1)
        
        playlist, server = self.listener_servant.found_playlists[0]
        self.assertEqual(playlist.id, 'test-playlist-1')

    def test_find_playlist_not_existing(self):
        """
        Verifica que find_playlist no responde para una playlist inexistente.
        Este test llama al método find_playlist del servidor con el nombre de una playlist que no existe en el contenido del servidor,
        y luego espera a que el listener reciba información de la playlist encontrada.
        Finalmente, verifica que no se recibió información de la playlist, lo que es el comportamiento esperado para una playlist inexistente.
        """
        self.listener_servant.reset()
        
        # Buscar una playlist que no existe
        self.server.find_playlist('no-existe', self.listener)
        
        # Esperar un poco - no deberia haber respuesta
        found = self.listener_servant.wait_for_results(0.5)
        self.assertFalse(found)
        self.assertEqual(len(self.listener_servant.found_playlists), 0)


class TestIdentityConfiguration(IceTestCase):
    """
    Tests para verificar que las identidades configurables funcionan.
    Nota: Este test verifica que el servidor de MediaServer se crea con la identidad configurada en las propiedades,
    y que esta identidad es la que se obtiene al consultar el servidor a través del proxy.
    """
    server_port = 10040

    def test_server_custom_identity(self):
        """
        Verifica que el servidor usa la identidad configurada.
        Este test crea un servidor de MediaServer con una identidad personalizada especificada en las propiedades,
        y luego crea un proxy para acceder al servidor.
        Finalmente, verifica que la identidad del servidor obtenida a través del proxy coincide con la identidad"""
        custom_identity = 'customServerIdentity'
        server_props = {
            'MediaServerAdapter.Endpoints': f'tcp -p {self.server_port}',
            'MediaServer.Content': 'test/media',
            'MediaServer.Playlists': 'test/playlists',
            'MediaServer.UsersFile': 'users.json',
            'MediaServer.Identity': custom_identity,
        }
        server_endpoint = f'{custom_identity}:default -p {self.server_port} -t 500'
        self.create_server(server_main, server_props)
        
        server = self.create_proxy(server_endpoint, Spotifice.MediaServerPrx)
        
        # Verificar la identidad
        identity = server.ice_getIdentity()
        self.assertEqual(identity.name, custom_identity)


class TestRenderWithDirectory(IceTestCase):
    """
    Tests de integracion del MediaRender con el directorio.
    Nota: Este test verifica que un MediaRender se puede registrar manualmente en el directorio y que aparece en la lista de renders registrados.
    """
    directory_port = 10052
    render_port = 10051

    def setUp(self):
        """
        Configura el entorno de pruebas creando un servidor de directorio y un MediaRender real.
        Este método se ejecuta antes de cada test para asegurar un entorno limpio.
        Crea un servidor de directorio con las propiedades especificadas y luego crea un proxy para
        acceder al directorio. Luego, crea un servidor de MediaRender real con las propiedades especificadas y 
        crea un proxy para acceder al MediaRender en los tests.
        """
        # Crear servidor de directorio
        directory_props = {
            'MediaDirectoryAdapter.Endpoints': f'tcp -p {self.directory_port}',
            'MediaDirectory.Identity': 'directory',
        }
        directory_endpoint = f'directory:default -p {self.directory_port} -t 500'
        self.create_server(directory_main, directory_props)
        self.directory = self.create_proxy(
            directory_endpoint, Spotifice.MediaDirectoryPrx)

        # Crear MediaRender
        player = GstPlayer()
        player.start()
        self.addCleanup(player.shutdown)

        render_props = {
            'MediaRenderAdapter.Endpoints': f'tcp -p {self.render_port}',
            'MediaRender.Identity': 'testRender',
        }
        render_endpoint = f'testRender:default -p {self.render_port} -t 500'
        self.create_server(render_main, render_props, player)
        self.render = self.create_proxy(render_endpoint, Spotifice.MediaRenderPrx)

    def test_manual_render_registration(self):
        """
        Verifica el registro manual de un render en el directorio.
        Este test simula el registro de un render en el directorio utilizando un proxy real del MediaRender creado en el setUp.
        Luego, verifica que el render aparece en la lista de renders registrados en el directorio.
        """
        # Registrar el render manualmente
        self.directory.server_up(self.render)
        
        # Esperar un poco
        time.sleep(0.1)
        
        # Verificar que aparece en la lista de renders
        renders = self.directory.get_media_renders()
        self.assertEqual(len(renders), 1)
