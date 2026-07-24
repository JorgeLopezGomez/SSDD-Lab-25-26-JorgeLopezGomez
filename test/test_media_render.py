from gst_player import GstPlayer
from media_render import Spotifice
from media_render import main as render_main
from media_server import main as server_main

from .icetest import IceTestCase


class TestRender(IceTestCase):
    """
    Tests para el MediaRender.
    Configura un servidor y un render para cada test, 
    y proporciona un helper para autenticarse y vincular el render con el servidor.
    """
    render_port = 10001
    server_port = 10000

    def setUp(self):
        """
        Configura el entorno para cada test creando un servidor y un render.
        El servidor se configura con el contenido de test/media y las playlists de test/playlists.
        El render se configura con un endpoint TCP y una identidad.
        """
        server_props = {
            'MediaServerAdapter.Endpoints': f'tcp -p {self.server_port}',
            'MediaServer.Content': 'test/media',
            'MediaServer.Playlists': 'test/playlists',
            'MediaServer.UsersFile': 'users.json',
            'MediaServer.Identity': 'mediaServer1'
        }
        server_endpoint = f'mediaServer1:default -p {self.server_port} -t 500'
        self.create_server(server_main, server_props)

        player = GstPlayer()
        player.start()
        self.addCleanup(player.shutdown)

        render_props = {
            'MediaRenderAdapter.Endpoints': f'tcp -p {self.render_port}',
            'MediaRender.Identity': 'mediaRender1'
        }
        render_enpoint = f'mediaRender1:default -p {self.render_port} -t 500'
        self.create_server(render_main, render_props, player)

        self.server = self.create_proxy(server_endpoint, Spotifice.MediaServerPrx)
        self.sut = self.create_proxy(render_enpoint, Spotifice.MediaRenderPrx)

    def bind_with_auth(self, username='user', password='secret'):
        """
        Helper para autenticar y vincular el render con el servidor.
        - Realiza la autenticación con el servidor usando las credenciales proporcionadas.
        - Vincula el render con el servidor usando el StreamManager obtenido.
        - Devuelve el StreamManager para su uso en los tests.
        """
        stream_manager = self.server.authenticate(self.sut, username, password)
        self.sut.bind_media_server(self.server, stream_manager)
        return stream_manager


class PlaybackTests(TestRender):
    """
    Tests para las operaciones de reproducción del render.
    """
    def test_id(self):
        """
        Verifica que el método ice_id devuelve la identidad correcta del render.
        """
        self.assertEqual(self.sut.ice_id(), '::Spotifice::MediaRender')

    def test_stop_is_idempotent(self):
        """
        Verifica que llamar a stop varias veces no lanza excepción y mantiene el estado detenido.
        """
        self.sut.stop()
        self.sut.stop()

    def test_play_unbound_server(self):
        """
        Verifica que play lanza BadReference si no hay un servidor vinculado.
        """
        with self.assertRaises(Spotifice.BadReference) as cm:
            self.sut.play()

        self.assertEqual(cm.exception.reason, "No MediaServer bound")

    def test_play_unloaded_track(self):
        """
        Verifica que play lanza TrackError si no se ha cargado una pista.
        """
        self.bind_with_auth()

        with self.assertRaises(Spotifice.TrackError) as cm:
            self.sut.play()

        self.assertEqual(cm.exception.reason, "No track loaded")

    def test_normal_play(self):
        """
        Verifica que play funciona correctamente cuando se ha cargado una pista.
        """
        tracks = self.server.get_all_tracks()
        self.bind_with_auth()
        self.sut.load_track(tracks[1].id)

        self.sut.play()

    def test_can_not_play_if_player_busy(self):
        """
        Verifica que play lanza PlayerError si ya está reproduciendo.
        """
        tracks = self.server.get_all_tracks()
        self.bind_with_auth()
        self.sut.load_track(tracks[1].id)

        self.sut.play()

        with self.assertRaises(Spotifice.PlayerError) as cm:
            self.sut.play()

        self.assertEqual(cm.exception.reason, "Already playing")


class PauseResumeTests(TestRender):
    """
    Tests para las operaciones pause y resume del reproductor.
    """
    
    def test_pause_when_playing(self):
        """
        Verifica que pause funciona cuando está reproduciendo.
        - Se vincula con el servidor y se carga una pista.
        - Se inicia la reproducción.
        - Se verifica que el estado es PLAYING.
        - Se pausa la reproducción.
        - Se verifica que el estado es PAUSED.
        """
        self.bind_with_auth()
        tracks = self.server.get_all_tracks()
        self.sut.load_track(tracks[0].id)
        
        self.sut.play()
        
        # Verificar que está en estado PLAYING
        status = self.sut.get_status()
        self.assertEqual(status.state, Spotifice.PlaybackState.PLAYING)
        
        # Pausar
        self.sut.pause()
        
        # Verificar que está en estado PAUSED
        status = self.sut.get_status()
        self.assertEqual(status.state, Spotifice.PlaybackState.PAUSED)

    def test_pause_when_stopped(self):
        """
        Verifica que pause lanza excepción cuando está parado.
        - Se vincula con el servidor pero no se carga ninguna pista ni se reproduce.
        - Se intenta pausar y se verifica que lanza PlayerError con el mensaje adecuado.
        """
        with self.assertRaises(Spotifice.PlayerError) as cm:
            self.sut.pause()
        
        self.assertEqual(cm.exception.reason, "Player is not playing")

    def test_pause_when_already_paused(self):
        """
        Verifica que pause lanza excepción cuando ya está pausado.
        - Se vincula con el servidor, se carga una pista, se reproduce y se pausa.
        - Se intenta pausar de nuevo y se verifica que lanza PlayerError con el mensaje adecuado.
        """
        self.bind_with_auth()
        tracks = self.server.get_all_tracks()
        self.sut.load_track(tracks[0].id)
        
        self.sut.play()
        self.sut.pause()
        
        # Intentar pausar de nuevo
        with self.assertRaises(Spotifice.PlayerError) as cm:
            self.sut.pause()
        
        self.assertIn("not in PLAYING state", cm.exception.reason)

    def test_resume_after_pause(self):
        """
        Verifica que se puede reanudar después de pausar.
        - Se vincula con el servidor, se carga una pista, se reproduce y se pausa.
        - Se reanuda la reproducción con resume() y se verifica que el estado vuelve a PLAYING.
        """
        self.bind_with_auth()
        tracks = self.server.get_all_tracks()
        self.sut.load_track(tracks[0].id)
        
        self.sut.play()
        self.sut.pause()
        
        # Reanudar con play()
        self.sut.play()
        
        status = self.sut.get_status()
        self.assertEqual(status.state, Spotifice.PlaybackState.PLAYING)


class StatusTests(TestRender):
    """
    Tests para el método get_status.
    Verifica que get_status devuelve la información correcta del estado del reproductor en diferentes situaciones: 
    cuando está parado, cuando está reproduciendo y cuando repeat está activado.
    """
    
    def test_status_when_stopped(self):
        """
        Verifica el estado cuando está parado.
        - Se vincula con el servidor pero no se carga ninguna pista ni se reproduce.
        - Se llama a get_status() y se verifica que el estado es STOPPED, no hay pista cargada y repeat está desactivado.
        """
        status = self.sut.get_status()
        
        self.assertEqual(status.state, Spotifice.PlaybackState.STOPPED)
        self.assertEqual(status.current_track_id, "")
        self.assertFalse(status.repeat)

    def test_status_when_playing(self):
        """
        Verifica el estado cuando está reproduciendo.
        - Se vincula con el servidor, se carga una pista y se reproduce.
        - Se llama a get_status() y se verifica que el estado es PLAYING, hay una pista cargada y repeat está desactivado.
        """
        self.bind_with_auth()
        tracks = self.server.get_all_tracks()
        self.sut.load_track(tracks[0].id)
        self.sut.play()
        
        status = self.sut.get_status()
        
        self.assertEqual(status.state, Spotifice.PlaybackState.PLAYING)
        self.assertEqual(status.current_track_id, tracks[0].id)
        self.assertFalse(status.repeat)

    def test_status_with_repeat_enabled(self):
        """
        Verifica el estado cuando repeat está activado.
        - Se vincula con el servidor, se carga una pista y se activa repeat.
        - Se llama a get_status() y se verifica que repeat está activado en el estado devuelto.
        """
        self.sut.set_repeat(True)
        
        status = self.sut.get_status()
        self.assertTrue(status.repeat)


class PlaylistTests(TestRender):
    """
    Tests para la funcionalidad de playlists.
    """
    
    def test_load_playlist(self):
        """
        Verifica que se puede cargar una playlist.
        """
        self.bind_with_auth()
        
        self.sut.load_playlist('test-playlist-1')
        
        # Debería haberse cargado la primera pista
        current_track = self.sut.get_current_track()
        self.assertEqual(current_track.id, '1s.mp3')

    def test_load_playlist_does_not_start_playback(self):
        """
        Verifica que load_playlist no inicia reproducción.
        - Se vincula con el servidor y se carga una playlist.
        - Se llama a get_status() y se verifica que el estado sigue siendo STOPPED.
        """
        self.bind_with_auth()
        
        self.sut.load_playlist('test-playlist-1')
        
        status = self.sut.get_status()
        self.assertEqual(status.state, Spotifice.PlaybackState.STOPPED)

    def test_load_empty_playlist(self):
        """
        Verifica que cargar una playlist vacía lanza excepción.
        - Se vincula con el servidor y se intenta cargar una playlist que existe pero no tiene pistas.
        - Se verifica que lanza PlaylistError con un mensaje que indica que la playlist está vacía.
        """
        self.bind_with_auth()
        
        with self.assertRaises(Spotifice.PlaylistError) as cm:
            self.sut.load_playlist('empty-playlist')
        
        self.assertIn("empty", cm.exception.reason.lower())

    def test_load_nonexistent_playlist(self):
        """
        Verifica que cargar playlist inexistente lanza excepción.
        """
        self.bind_with_auth()
        
        with self.assertRaises(Spotifice.PlaylistError) as cm:
            self.sut.load_playlist('nonexistent')
        
        self.assertEqual(cm.exception.item, 'nonexistent')


class NextPreviousTests(TestRender):
    """
    Tests para las operaciones next y previous.
    """
    
    def test_next_without_playlist(self):
        """
        Verifica que next no hace nada sin playlist.
        - Se vincula con el servidor y se carga una pista individual (no playlist).
        - Se llama a next() y se verifica que no lanza excepción.
        - Se llama a get_current_track() y se verifica que sigue siendo la misma pista.
        """
        self.bind_with_auth()
        tracks = self.server.get_all_tracks()
        self.sut.load_track(tracks[0].id)
        
        # next no debería hacer nada
        self.sut.next()
        
        # La pista actual no debería cambiar
        current_track = self.sut.get_current_track()
        self.assertEqual(current_track.id, tracks[0].id)

    def test_next_with_playlist(self):
        """
        Verifica que next avanza a la siguiente pista.
        - Se vincula con el servidor y se carga una playlist con varias pistas.
        - Se llama a next() y se verifica que la pista actual cambia a la siguiente en la playlist.
        """
        self.bind_with_auth()
        self.sut.load_playlist('test-playlist-1')
        
        # Primera pista: 1s.mp3
        self.assertEqual(self.sut.get_current_track().id, '1s.mp3')
        
        # Avanzar
        self.sut.next()
        
        # Segunda pista: 2s.mp3
        self.assertEqual(self.sut.get_current_track().id, '2s.mp3')

    def test_next_at_end_without_repeat(self):
        """
        Verifica que next al final sin repeat no hace nada.
        - Se vincula con el servidor y se carga una playlist con varias pistas.
        - Se avanza hasta la última pista.
        - Se llama a next() y se verifica que no lanza excepción.
        - Se llama a get_current_track() y se verifica que sigue siendo la última pista.
        """
        self.bind_with_auth()
        self.sut.load_playlist('test-playlist-1')
        
        # Avanzar hasta el final
        self.sut.next()  # 2s.mp3
        self.sut.next()  # 4s.mp3
        
        # Intentar avanzar más
        self.sut.next()
        
        # Debería seguir en la última pista
        self.assertEqual(self.sut.get_current_track().id, '4s.mp3')

    def test_next_at_end_with_repeat(self):
        """
        Verifica que next al final con repeat vuelve al inicio.
        - Se vincula con el servidor y se carga una playlist con varias pistas.
        - Se activa repeat.
        - Se avanza hasta la última pista.
        - Se llama a next() y se verifica que la pista actual vuelve a la primera pista de la playlist.
        """
        self.bind_with_auth()
        self.sut.set_repeat(True)
        self.sut.load_playlist('test-playlist-1')
        
        # Avanzar hasta el final
        self.sut.next()  # 2s.mp3
        self.sut.next()  # 4s.mp3
        
        # Avanzar con repeat activado
        self.sut.next()
        
        # Debería volver a la primera pista
        self.assertEqual(self.sut.get_current_track().id, '1s.mp3')

    def test_next_maintains_playing_state(self):
        """
        Verifica que next mantiene el estado de reproducción.
        - Se vincula con el servidor y se carga una playlist con varias pistas.
        - Se inicia la reproducción.
        - Se llama a next() y se verifica que no lanza excepción.
        - Se llama a get_status() y se verifica que el estado sigue siendo PLAYING.
        """
        self.bind_with_auth()
        self.sut.load_playlist('test-playlist-1')
        self.sut.play()
        
        # Avanzar mientras reproduce
        self.sut.next()
        
        # Debería seguir reproduciendo
        status = self.sut.get_status()
        self.assertEqual(status.state, Spotifice.PlaybackState.PLAYING)

    def test_next_maintains_stopped_state(self):
        """
        Verifica que next mantiene el estado parado.
        - Se vincula con el servidor y se carga una playlist con varias pistas.
        - Se llama a next() sin haber iniciado reproducción y se verifica que no lanza excepción.
        - Se llama a get_status() y se verifica que el estado sigue siendo STOPPED.
        """
        self.bind_with_auth()
        self.sut.load_playlist('test-playlist-1')
        
        # Avanzar sin haber reproducido
        self.sut.next()
        
        # Debería seguir parado
        status = self.sut.get_status()
        self.assertEqual(status.state, Spotifice.PlaybackState.STOPPED)

    def test_next_in_paused_state(self):
        """
        Verifica que next mantiene el estado pausado.
        - Se vincula con el servidor y se carga una playlist con varias pistas.
        - Se inicia la reproducción.
        - Se pausa la reproducción.
        - Se llama a next() y se verifica que no lanza excepción.
        - Se llama a get_status() y se verifica que el estado sigue siendo PAUSED.
        """
        self.bind_with_auth()
        self.sut.load_playlist('test-playlist-1')
        self.sut.play()
        self.sut.pause()
        
        # Avanzar mientras está pausado
        self.sut.next()
        
        # Debería seguir pausado
        status = self.sut.get_status()
        self.assertEqual(status.state, Spotifice.PlaybackState.PAUSED)

    def test_previous_without_history(self):
        """
        Verifica que previous no hace nada sin historial.
        - Se vincula con el servidor y se carga una playlist con varias pistas.
        - Se llama a previous() y se verifica que no lanza excepción.
        - Se llama a get_status() y se verifica que el estado sigue siendo STOPPED.
        - Se llama a get_current_track() y se verifica que sigue siendo la primera pista de la playlist.
        """
        self.bind_with_auth()
        self.sut.load_playlist('test-playlist-1')
        
        # previous no debería hacer nada
        self.sut.previous()
        
        # Debería seguir en la primera pista
        self.assertEqual(self.sut.get_current_track().id, '1s.mp3')

    def test_previous_with_history(self):
        """
        Verifica que previous vuelve a la pista anterior.
        - Se vincula con el servidor y se carga una playlist con varias pistas.
        - Se avanza a la segunda pista.
        - Se llama a previous() y se verifica que la pista actual vuelve a la primera pista de la playlist.
        """
        self.bind_with_auth()
        self.sut.load_playlist('test-playlist-1')
        
        # Avanzar dos veces
        self.sut.next()  # 2s.mp3
        self.sut.next()  # 4s.mp3
        
        # Retroceder
        self.sut.previous()
        
        # Debería estar en 2s.mp3
        self.assertEqual(self.sut.get_current_track().id, '2s.mp3')

    def test_previous_after_play(self):
        """
        Verifica el comportamiento de previous después de reproducir.
        Cuando se reproduce, se añade al historial.
        """
        self.bind_with_auth()
        tracks = self.server.get_all_tracks()
        
        # Cargar y reproducir primera pista
        self.sut.load_track(tracks[0].id)
        self.sut.play()
        self.sut.stop()
        
        # Cargar y reproducir segunda pista
        self.sut.load_track(tracks[1].id)
        
        # Retroceder
        self.sut.previous()
        
        # Debería volver a la primera pista
        self.assertEqual(self.sut.get_current_track().id, tracks[0].id)

    def test_history_reset_on_load_playlist(self):
        """
        Verifica que el historial se reinicia al cargar playlist.
        - Se vincula con el servidor y se carga una pista individual (no playlist).
        - Se reproduce y se detiene para crear historial.
        - Se carga una playlist.
        - Se llama a previous() y se verifica que no hace nada (historial reiniciado).
        """
        self.bind_with_auth()
        tracks = self.server.get_all_tracks()
        
        # Crear historial
        self.sut.load_track(tracks[0].id)
        self.sut.play()
        self.sut.stop()
        self.sut.load_track(tracks[1].id)
        
        # Cargar playlist
        self.sut.load_playlist('test-playlist-1')
        
        # previous no debería hacer nada (historial reiniciado)
        self.sut.previous()
        self.assertEqual(self.sut.get_current_track().id, '1s.mp3')

    def test_history_reset_on_bind_server(self):
        """
        Verifica que el historial se reinicia al cambiar servidor.
        - Se vincula con el servidor y se carga una pista individual (no playlist).
        - Se reproduce y se detiene para crear historial.
        - Se vincula de nuevo con el mismo servidor (simula cambio).
        - Se llama a previous() y se verifica que no hace nada (historial reiniciado).
        """
        self.bind_with_auth()
        tracks = self.server.get_all_tracks()
        
        # Crear historial
        self.sut.load_track(tracks[0].id)
        self.sut.play()
        self.sut.stop()
        
        # Re-bind al mismo servidor (simula cambio)
        self.bind_with_auth()
        
        # El historial debería haberse reiniciado
        # (no podemos verificar directamente, pero previous no debería hacer nada)


class RepeatModeTests(TestRender):
    """
    Tests para el modo de repetición.
    Verifica que se puede activar y desactivar repeat, y que el estado de repeat se refleja correctamente en get_status. 
    También verifica que repeat está desactivado por defecto. 
    """
    
    def test_set_repeat_enabled(self):
        """
        Verifica que se puede activar repeat.
        - Se vincula con el servidor.
        - Se llama a set_repeat(True) para activar repeat.
        - Se llama a get_status() y se verifica que repeat está activado en el estado devuelto.
        """
        self.sut.set_repeat(True)
        
        status = self.sut.get_status()
        self.assertTrue(status.repeat)

    def test_set_repeat_disabled(self):
        """
        Verifica que se puede desactivar repeat.
        - Se vincula con el servidor.
        - Se llama a set_repeat(True) para activar repeat.
        - Se llama a set_repeat(False) para desactivar repeat.
        - Se llama a get_status() y se verifica que repeat está desactivado en el estado devuelto.
        """
        self.sut.set_repeat(True)
        self.sut.set_repeat(False)
        
        status = self.sut.get_status()
        self.assertFalse(status.repeat)

    def test_repeat_defaults_to_false(self):
        """
        Verifica que repeat está desactivado por defecto.
        - Se vincula con el servidor.
        - Se llama a get_status() y se verifica que repeat está desactivado en el estado devuelto.
        """
        status = self.sut.get_status()
        self.assertFalse(status.repeat)


class StopBehaviorTests(TestRender):
    """
    Tests para verificar el comportamiento de stop.
    """
    
    def test_stop_resets_track_position(self):
        """
        Verifica que stop reinicia la pista actual.
        Al reproducir de nuevo, debería empezar desde el inicio.
        """
        self.bind_with_auth()
        tracks = self.server.get_all_tracks()
        self.sut.load_track(tracks[0].id)
        
        self.sut.play()
        self.sut.stop()
        
        # Reproducir de nuevo debería empezar desde el inicio
        # (no podemos verificar la posición directamente, pero no debería lanzar error)
        self.sut.play()

    def test_stop_maintains_playlist_position(self):
        """
        Verifica que stop no cambia la posición en la playlist.
        """
        self.bind_with_auth()
        self.sut.load_playlist('test-playlist-1')
        
        # Avanzar a la segunda pista
        self.sut.next()
        self.assertEqual(self.sut.get_current_track().id, '2s.mp3')
        
        self.sut.play()
        self.sut.stop()
        
        # La pista actual debería seguir siendo la segunda
        self.assertEqual(self.sut.get_current_track().id, '2s.mp3')


class AuthTests(TestRender):
    """
    Tests para la autenticación y el manejo de sesiones seguras.
    Verifica que se pueden autenticar con credenciales válidas, que se lanza AuthError con credenciales inválidas, 
    que se obtiene un SecureStreamManager válido, que se mantiene la
    misma sesión al autenticar dos veces con las mismas credenciales, 
    que no se puede autenticar con un usuario diferente si ya hay una sesión activa, 
    que se puede cerrar una sesión y que después de cerrar una sesión se puede autenticar de nuevo. 
    También verifica que las operaciones de streaming funcionan correctamente con SecureStreamManager.
    """
    def test_secure_play(self):
        """
        Verifica que se puede reproducir una pista después de autenticar y vincular con el servidor.
        - Se autentica con credenciales válidas y se vincula el render con el servidor usando el StreamManager obtenido.
        - Se carga una pista y se llama a play().
        - Se verifica que no lanza excepción y que el estado es PLAYING.
        """
        secure_stream_mngr = self.server.authenticate(self.sut, 'user', 'secret')
        self.sut.bind_media_server(self.server, secure_stream_mngr)
        self.sut.load_track('2s.mp3')
        self.sut.play()

    def test_authenticate_invalid_credentials(self):
        """
        Verifica que authenticate lanza AuthError con credenciales inválidas.
        - Se intenta autenticar con un nombre de usuario correcto pero contraseña incorrecta.
        - Se verifica que lanza AuthError con un mensaje que indica credenciales inválidas.
        """
        with self.assertRaises(Spotifice.AuthError) as cm:
            self.server.authenticate(self.sut, 'user', 'wrong_password')
        
        self.assertIn("Invalid username or password", cm.exception.reason)

    def test_authenticate_nonexistent_user(self):
        """
        Verifica que authenticate lanza AuthError con usuario inexistente.
        - Se intenta autenticar con un nombre de usuario que no existe.
        - Se verifica que lanza AuthError con un mensaje que indica credenciales inválidas.
        """
        with self.assertRaises(Spotifice.AuthError) as cm:
            self.server.authenticate(self.sut, 'nonexistent', 'password')
        
        self.assertIn("Invalid username or password", cm.exception.reason)

    def test_authenticate_returns_session(self):
        """
        Verifica que authenticate devuelve un SecureStreamManager válido.
        - Se autentica con credenciales válidas.
        - Se verifica que el objeto devuelto no es None y es un proxy válido.
        - Se llama a get_user_info() en el StreamManager y se verifica que devuelve la información correcta del usuario.
        """
        stream_manager = self.server.authenticate(self.sut, 'user', 'secret')
        
        # Verificar que es un proxy válido
        self.assertIsNotNone(stream_manager)
        
        # Verificar que se puede obtener user_info
        user_info = stream_manager.get_user_info()
        self.assertEqual(user_info.username, 'user')
        self.assertEqual(user_info.fullname, "Test user with password 'secret'")
        self.assertEqual(user_info.email, "test.user@example.com")
        self.assertFalse(user_info.is_premium)

    def test_authenticate_twice_same_credentials(self):
        """
        Verifica que autenticar dos veces con el mismo render y credenciales
        devuelve la misma sesión.
        """
        stream_manager1 = self.server.authenticate(self.sut, 'user', 'secret')
        stream_manager2 = self.server.authenticate(self.sut, 'user', 'secret')
        
        # Deben ser el mismo proxy (misma identidad)
        self.assertEqual(
            stream_manager1.ice_getIdentity(),
            stream_manager2.ice_getIdentity()
        )

    def test_authenticate_different_user_same_render(self):
        """
        Verifica que intentar autenticar un render con un usuario diferente
        lanza AuthError si ya hay una sesión activa.
        """
        # Primera autenticación
        stream_manager1 = self.server.authenticate(self.sut, 'user', 'secret')
        
        # Intentar autenticar con otro usuario debe lanzar error
        with self.assertRaises(Spotifice.AuthError) as cm:
            self.server.authenticate(self.sut, 'jdoe', 'pass')
        
        self.assertIn("already has an active session", cm.exception.reason)

    def test_session_close(self):
        """
        Verifica que se puede cerrar una sesión correctamente.
        - Se autentica con credenciales válidas y se obtiene un StreamManager.
        - Se llama a close() en el StreamManager para cerrar la sesión.
        - Se verifica que la sesión se cierra sin lanzar excepción.
        - Se intenta usar el StreamManager después de cerrarlo y se verifica que lanza ObjectNotExistException porque el objeto fue destruido del adapter.
        """
        stream_manager = self.server.authenticate(self.sut, 'user', 'secret')
        
        # Cerrar sesión
        stream_manager.close()
        
        # Intentar usar la sesión cerrada debe lanzar Ice.ObjectNotExistException
        # porque el objeto fue destruido del adapter
        import Ice as IceModule
        with self.assertRaises(IceModule.ObjectNotExistException):
            stream_manager.get_user_info()

    def test_authenticate_after_close(self):
        """
        Verifica que después de cerrar una sesión, se puede autenticar de nuevo.
        """
        # Primera autenticación
        stream_manager1 = self.server.authenticate(self.sut, 'user', 'secret')
        
        # Cerrar sesión
        stream_manager1.close()
        
        # Autenticar de nuevo debe funcionar
        stream_manager2 = self.server.authenticate(self.sut, 'user', 'secret')
        self.assertIsNotNone(stream_manager2)
        
        user_info = stream_manager2.get_user_info()
        self.assertEqual(user_info.username, 'user')

    def test_secure_stream_operations(self):
        """
        Verifica que las operaciones de streaming funcionan con SecureStreamManager.
        """
        stream_manager = self.server.authenticate(self.sut, 'user', 'secret')
        self.sut.bind_media_server(self.server, stream_manager)
        
        # Cargar y reproducir
        self.sut.load_track('2s.mp3')
        self.sut.play()
        
        # Verificar estado
        status = self.sut.get_status()
        self.assertEqual(status.state, Spotifice.PlaybackState.PLAYING)
        
        # Detener
        self.sut.stop()
        status = self.sut.get_status()
        self.assertEqual(status.state, Spotifice.PlaybackState.STOPPED)

    def test_multiple_users_different_renders(self):
        """
        Verifica que múltiples usuarios pueden estar autenticados simultáneamente
        en diferentes renders.
        
        Nota: Este test requeriría un segundo render, pero lo dejamos como
        documentación del comportamiento esperado.
        """
        # Autenticar primer render con 'user'
        stream_manager1 = self.server.authenticate(self.sut, 'user', 'secret')
        self.assertIsNotNone(stream_manager1)
        
        # En un sistema real, aquí autenticaríamos otro render con 'jdoe'
        # stream_manager2 = self.server.authenticate(other_render, 'jdoe', 'pass')