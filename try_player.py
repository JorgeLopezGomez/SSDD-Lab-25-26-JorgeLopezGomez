#! /usr/bin/env python3
# Script de prueba para el reproductor de audio GstPlayer

import time
# Importar el módulo del reproductor GstPlayer
from gst_player import GstPlayer

# Crear una instancia del reproductor de audio
player = GstPlayer()
# Iniciar el reproductor
player.start()

# Abrir el archivo de audio en modo lectura binaria
with open('test/media/4s.mp3', 'rb') as fd:
    # Configurar el reproductor con el contenido del archivo de audio
    player.configure(fd.read)
    # Confirmar que la reproducción ha comenzado
    player.confirm_play_starts()

    # Esperar 2 segundos mientras se reproduce
    time.sleep(2)
    # Pausar la reproducción
    player.pause()

    # Mostrar el estado actual del reproductor
    print(f"\nState: {player.get_state()}")

    # Esperar 1 segundo
    time.sleep(1)
    # Reanudar la reproducción
    player.resume()

    # Bucle que continúa mientras el reproductor esté en reproducción
    while player.is_playing():
        # Esperar 0.5 segundos entre verificaciones
        time.sleep(0.5)

    # Detener la reproducción
    player.stop()

# Cerrar y liberar los recursos del reproductor
player.shutdown()
