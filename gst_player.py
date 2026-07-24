#!/usr/bin/env python3

import logging
import queue
import threading
from enum import Enum, auto
from time import monotonic

import gi

gi.require_version('Gst', '1.0')
from gi.repository import Gst  # type: ignore # noqa: E402

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("GstPlayer")

Gst.init(None)

state_map = {
    Gst.State.NULL: 'STOP',
    Gst.State.READY: 'STOP',
    Gst.State.PAUSED: 'PAUSED',
    Gst.State.PLAYING: 'PLAYING',
    None: 'STOP'
}

class Cmd(Enum):
    """
    Comandos para controlar el reproductor de audio GstPlayer.
    """
    CONFIGURED = auto()
    STOP = auto()
    EXHAUSTED = auto()
    SHUTDOWN = auto()


class GstPlayer(threading.Thread):
    """
    Reproductor de audio basado en GStreamer que se ejecuta en un hilo separado.
    Proporciona métodos para configurar la fuente de audio, controlar la reproducción y obtener el estado actual del reproductor.
    """
    CHUNK_SIZE = 4096
    PIPELINE = 'appsrc name=src ! decodebin ! audioconvert ! audioresample ! autoaudiosink'
    TIMEOUT_SECS = 2

    def __init__(self, **kwargs):
        """
        Inicializa el reproductor de audio GstPlayer.
        Configura la cola de comandos, los eventos de confirmación y 
        las variables necesarias para el funcionamiento del reproductor.
        """
        super().__init__(**kwargs)
        self.command_queue = queue.Queue()
        self.play_confirmed_e = threading.Event()
        self.stop_confirmed_e = threading.Event()
        self.stop_confirmed_e.set()

        self.pipeline: Gst.Pipeline = None
        self.get_chunk_hook = None
        self.track_exhausted_hook = lambda: None

        self.show_stats = False

    def run(self):
        """
        Ejecuta el bucle principal del reproductor de audio GstPlayer.
        Escucha los comandos en la cola y ejecuta las acciones correspondientes para configurar, iniciar, pausar, reanudar o detener la reproducción de audio.
        """
        while True:
            command = self.command_queue.get()
            logger.debug(f"Processing command: {command}")
            match command:
                case Cmd.CONFIGURED:
                    self.activate_stream()
                case Cmd.STOP | Cmd.EXHAUSTED | Cmd.SHUTDOWN:
                    was_active = self.deactivate_stream()
                    if command == Cmd.SHUTDOWN:
                        break
                    if command == Cmd.EXHAUSTED and was_active:
                        threading.Thread(target=self.track_exhausted_hook).start()
                case _:
                    logger.warning(f"Unexpected command: {command}")

    def setup_pipeline(self):
        """
        Configura la tubería de GStreamer para la reproducción de audio.
        Crea una instancia de la tubería utilizando la descripción definida en PIPELINE, 
        obtiene el elemento appsrc y establece sus propiedades para la reproducción de audio en tiempo real.
        Conecta la señal 'need-data' del elemento appsrc al método on_need_data para 
        manejar la solicitud de datos durante la reproducción.
        Devuelve la instancia de la tubería configurada.
        """
        retval = Gst.parse_launch(self.PIPELINE)
        self.appsrc = retval.get_by_name('src')
        self.appsrc.set_properties(
            format=Gst.Format.TIME, block=True, is_live=True, max_bytes=8192)
        self.appsrc.connect('need-data', self.on_need_data)
        return retval

    def activate_stream(self):
        """
        Activa la reproducción de audio configurando la tubería de GStreamer 
        y estableciendo su estado a PLAYING.
        También restablece los eventos de confirmación y muestra un mensaje de información 
        indicando que la reproducción ha comenzado.
        """
        self.last_time = None
        self.stop_confirmed_e.clear()
        self.pipeline = self.setup_pipeline()
        self.pipeline.set_state(Gst.State.PLAYING)
        self.play_confirmed_e.set()
        logger.info("Playing...")

    def deactivate_stream(self):
        """
        Desactiva la reproducción de audio deteniendo la tubería de GStreamer y liberando los recursos asociados.
        Si la tubería no está activa, devuelve False. De lo contrario, detiene la tubería, 
        restablece los eventos de confirmación y muestra un mensaje de información indicando 
        que la reproducción ha sido detenida. Devuelve True si la tubería estaba activa y se detuvo correctamente, 
        o False si no había una tubería activa para detener.
        """
        if not self.pipeline:
            return False

        self.play_confirmed_e.clear()
        self.appsrc.disconnect_by_func(self.on_need_data)
        self.pipeline.set_state(Gst.State.NULL)
        self.pipeline = None
        self.stop_confirmed_e.set()
        logger.info("Stopped.")
        return True

    def on_need_data(self, src, length):
        """
        Maneja la señal 'need-data' del elemento appsrc durante la reproducción de audio.
        Solicita un fragmento de datos utilizando el hook get_chunk_hook y 
        lo envía al elemento appsrc para su reproducción.
        Si no se obtienen datos (es decir, si el fragmento está vacío), 
        emite la señal 'end-of-stream' para indicar que se ha agotado la fuente de audio y 
        coloca el comando EXHAUSTED en la cola de comandos para manejar la situación de agotamiento.
        Si se obtienen datos, crea un buffer de GStreamer con el fragmento de datos y 
        lo envía al elemento appsrc para su reproducción.
        Además, si la opción show_stats está habilitada, muestra estadísticas de bitrate durante la reproducción.
        """
        assert self.get_chunk_hook

        chunk_size = length if length > 0 else self.CHUNK_SIZE
        if not (chunk := self.get_chunk_hook(chunk_size)):
            src.emit('end-of-stream')
            logger.info("Stream exhaused.")
            self.command_queue.put(Cmd.EXHAUSTED)
            return

        buf = Gst.Buffer.new_allocate(None, len(chunk), None)
        buf.fill(offset=0, src=chunk)
        src.emit('push-buffer', buf)

        if self.show_stats:
            self.print_stats(len(chunk))

    def print_stats(self, chunk_size):
        """
        Muestra estadísticas de bitrate durante la reproducción de audio.
        Calcula el bitrate en kilobytes por segundo (kB/s) basado en el tamaño del fragmento de datos y 
        el tiempo transcurrido desde la última vez que se mostró una estadística.
        Si se ha registrado un tiempo anterior, calcula el bitrate y lo muestra en la consola. 
        Luego, actualiza el tiempo de la última estadística con el tiempo actual.
        """
        if self.last_time:
            elapsed = monotonic() - self.last_time
            if elapsed > 0:
                bitrate = (chunk_size) / elapsed / 1000  # kB/s
                print(f"\rbitrate: {bitrate:.2f} kB/s    ", end='', flush=True)
        self.last_time = monotonic()

    def configure(self, get_chunk_hook, track_exhausted_hook=None):
        """
        Configura el reproductor de audio GstPlayer con los hooks necesarios para obtener fragmentos de datos y 
        manejar el agotamiento de la pista.
        Establece el hook get_chunk_hook para obtener fragmentos de datos durante la reproducción y 
        el hook track_exhausted_hook para manejar la situación de agotamiento de la pista.
        Luego, restablece el evento de confirmación de detención y coloca el comando 
        CONFIGURED en la cola de comandos para iniciar la configuración del reproductor.
        """
        self.get_chunk_hook = get_chunk_hook
        self.track_exhausted_hook = track_exhausted_hook or (lambda: None)
        self.stop_confirmed_e.clear()
        self.command_queue.put(Cmd.CONFIGURED)

    def stop(self):
        """
        Detiene la reproducción de audio del reproductor GstPlayer.
        Si la reproducción ya ha sido confirmada como detenida, devuelve True.
        De lo contrario, coloca el comando STOP en la cola de comandos para iniciar el proceso de detención y 
        espera a que se confirme la detención mediante el evento stop_confirmed_e.
        Devuelve True si la detención fue confirmada dentro del tiempo de espera definido por TIMEOUT_SECS, 
        o False si no se confirmó la detención dentro de ese tiempo.
        """
        if self.stop_confirmed_e.is_set():
            return True

        self.command_queue.put(Cmd.STOP)
        retval = self.stop_confirmed_e.wait(self.TIMEOUT_SECS)
        logger.debug(f"stop confirmed: {retval}")
        return retval

    def pause(self):
        """
        Pausa la reproducción de audio del reproductor GstPlayer.
        Asegura que la reproducción esté en curso antes de intentar pausarla, 
        y luego establece el estado de la tubería de GStreamer a PAUSED para pausar la reproducción.
        """
        assert self.is_playing()
        self.pipeline.set_state(Gst.State.PAUSED)

    def resume(self):
        """Reanuda la reproducción de audio del reproductor GstPlayer.
        Asegura que la reproducción esté en curso antes de intentar reanudarla,
        y luego establece el estado de la tubería de GStreamer a PLAYING para reanudar la reproducción.
        """
        assert self.is_playing()
        self.pipeline.set_state(Gst.State.PLAYING)

    def get_state(self):
        """
        Obtiene el estado actual del reproductor de audio GstPlayer.
        Si la tubería de GStreamer no está activa, devuelve 'STOP'.
        De lo contrario, obtiene el estado de la tubería y 
        lo mapea a una cadena legible utilizando el diccionario state_map.
        Devuelve el estado actual del reproductor como una cadena que puede ser 'STOP', 'PAUSED' o 'PLAYING'.
        """
        if self.pipeline is None:
            return 'STOP'

        state = self.pipeline.get_state(Gst.SECOND)
        logger.debug("{} -> {}".format(state.state.value_name, state.pending.value_name))

        return state_map.get(state.state)

    def is_playing(self):
        """
        Verifica si el reproductor de audio GstPlayer está actualmente en reproducción.
        Devuelve True si la reproducción ha sido confirmada como iniciada mediante el evento play_confirmed_e, 
        o False si no se ha confirmado la reproducción.
        """
        return self.play_confirmed_e.is_set()

    def confirm_play_starts(self):
        """
        Confirma que la reproducción de audio del reproductor GstPlayer ha comenzado.
        Espera a que se confirme la reproducción mediante el evento play_confirmed_e y 
        devuelve True si la reproducción fue confirmada dentro del tiempo de espera definido por TIMEOUT_SECS, 
        o False si no se confirmó la reproducción dentro de ese tiempo.
        """
        retval = self.play_confirmed_e.wait(self.TIMEOUT_SECS)
        logger.debug(f"play confirmed: {retval}")
        return retval

    def shutdown(self):
        """
        Apaga el reproductor de audio GstPlayer de manera segura.
        Coloca el comando SHUTDOWN en la cola de comandos para iniciar el proceso de apagado y 
        luego espera a que el hilo del reproductor termine su ejecución utilizando el método join con un
        tiempo de espera definido por TIMEOUT_SECS. Si el hilo sigue activo después del tiempo de espera, 
        muestra una advertencia indicando que no se pudo apagar correctamente. 
        De lo contrario, muestra un mensaje de información indicando que el apagado se completó con éxito.
        """
        self.command_queue.put(Cmd.SHUTDOWN)
        self.join(self.TIMEOUT_SECS)
        if self.is_alive():
            logger.warning("Failed to shutdown GstPlayer thread")
        else:
            logger.info("Shutdown complete.")
