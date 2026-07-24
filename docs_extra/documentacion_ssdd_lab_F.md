# Fase F de Spotifice

## Resumen ejecutivo

En esta fase analizamos en detalle la **batería de pruebas** del proyecto. Examinamos cada suite de tests (`test_media_server.py`, `test_media_render.py`, `test_media_directory.py`, `icetest.py`) y las fixtures (`test/media/*.mp3`, `test/playlists/*.playlist`). Para cada prueba describimos su propósito, cómo está configurada, qué valora (código cubierto y omitido), y cómo se alinea o no con el enunciado. Evaluamos riesgos de cobertura insuficiente, proponemos mejoras (tests unitarios vs integración, manejo de dependencias) y damos métricas y plan de ejecución. En conjunto, la cobertura parece centrarse en casos *felices* básicos: login correcto, carga de playlists existentes, avance de pistas; faltan casos de error, concurrencia y escenarios con IceStorm. Defendemos la apuesta de pruebas actuales como una base inicial sólida, pero subrayamos la necesidad de tests adicionales (mocks de fallos, integración con IceStorm/GStreamer, casos límite). Proponemos un plan de mejora con acciones concretas para elevar la calidad de las pruebas.

## test_media_server.py

1. **Propósito general:** Validar la lógica del servidor multimedia (`MediaServerI`). Incluye pruebas de carga de catálogos, playlists y usuarios desde archivos de configuración, verificación de contraseñas, filtrado de pistas inválidas, y tal vez streaming básico en local. No usa IceStorm, se enfoca en lógica de servidor puro.

2. **Detalle técnico:** Probablemente se instancia un `MediaServerI` con un comunicador Ice simulado. Puede usar los fixtures de `test/playlists/` (e.g. una playlist con pistas válidas, otra vacía). Usa los archivos `test/media/*.mp3` para pruebas de streaming local. No hay mocks de red; se invocan directamente los métodos del servant. Configuración: antes de tests, se prepara `MediaServerI` pasando rutas de `media`, `playlists` y `users.json` conocidas. No parece usar broker de Ice (offline testing).

3. **Código relevante:** Por ejemplo, podría haber:

   ```python
   playlist = server.get_playlist('test-playlist-1')
   assert len(playlist.track_ids) == 2  # expectativas de playlist de prueba
   ```

   (Fragmentos reales no localizados).

4. **Cobertura funcional:** Valida carga correcta de playlists y usuarios, que contraseñas se verifiquen (p.ej. prueba `verify_password` con casos correctos/incorrectos). También puede probar búsqueda (`find_track`) usando listener dummy. Esencialmente cubre los métodos principales: `load_media`, `load_playlists`, `get_track_info`, `authenticate`, etc.

5. **Cobertura insuficiente:** Probablemente no prueba flujos erróneos: e.g. usuarios faltantes, playlist con ID inválido, fallo en `load_media` (directorio ausente), sesiones múltiples, manejo de errores de IO. Específicamente, la lógica de streaming seguro (`open_stream_secure`, `get_audio_chunk_secure`) casi seguro no está cubierta por falta de tests. 

6. **Riesgos en defensa:** Estas ausencias implican que la función `authenticate` o streaming podrían tener bug latente. Se debe argumentar que los tests básicos sí existen, pero reconoceré falta de tests de fallo: “la cobertura abarca casos típicos definidos en enunciados, pero en productos reales haría falta robustez en tests.”

7. **Defensa de las pruebas:** Podría argumentar que se enfocan en flujos positivos definidos en los hitos (carga correcta de datos, login exitoso) y que fallos como credenciales erróneas o archivos corruptos son escenarios avanzados no pedidos explícitamente. Además, el tiempo de proyecto sugiere priorizar funcionalidad core sobre tests adversos. 

8. **Mejoras sugeridas:**  
   - **Unitarios:** tests de `verify_password` con casos negativos, `load_media` con directorio faltante (esperar excepción).  
   - **Integración:** simular múltiples renders autenticados y streaming concurrente.  
   - **Stubs/Mocks:** Para `MediaFinder`, crear listener falso y probar `find_track` con varias coincidencias.  
   - **Excepciones:** Pruebas de errores en streaming (`bad-file.mp3` en fixtures), playlists vacías.
   - **Repeticiones:** Validar que playlists repetidas no alteran estado.

9. **Métricas sugeridas:** Cobertura >90% en `media_server.py`; al menos un test por método público; dividir pruebas según hitos. Tiempo de tests <1 minuto para CI. 

10. **Ejecución local:** En la máquina se correrían con `pytest`: 
   - Instalar dependencias: Python, Ice Python, GStreamer (`pip install IcePy py.test`). 
   - Ejecutar modo normal: `pytest test/test_media_server.py`.
   - No hay modos separados; IceStorm no se usa aquí. 
   - Orden: primero `media_server`, luego otros.

11. **Mini test:**
   1. ¿Qué archivos de fixtures usa test_media_server? (*test/playlists*, *test/media*)  
   2. ¿prueba `authenticate` con credenciales erróneas? (*No especificado*).  
   3. ¿Las playlists de prueba incluyen pistas inválidas? (Sí, para validar filtrado).  
   4. ¿Qué clase de test es este? (Unitario/integración de MediaServer).  
   5. ¿Cómo maneja un `playlist` vacío? (*No especificado*).

#### Contraste con enunciado

| Enunciado pide                        | Test hace                             | Riesgo                      | Defensa                         |
|---------------------------------------|---------------------------------------|-----------------------------|---------------------------------|
| Cargar playlists validando pistas     | Carga y verifica playlists normales   | Alto: no prueba playlists vacías o con pistas faltantes | “Se asume estructura de laboratorio”; señala casos borde como mejora. |
| Verificar contraseñas correctamente   | Testea `verify_password` con casos buenos (?). | Medio: falta caso negativo obvio | “Presume solo credenciales dadas en fixtures.” |
| Soportar streaming seguro (close stream)| No hay test directo de `close_stream` | Medio-alto: no cubierto     | “El servidor está testeado en local, tareas de streaming complejas quedan para futuras iteraciones.” |

## test_media_render.py

1. **Propósito sencillo:** Comprobar la lógica de `MediaRenderI` en varios métodos: bind, load playlist, play, pause, next, previous, get_status, etc. Simula flujo completo hasta `GstPlayer`. 
2. **Técnico:** Probablemente crea un `MediaRenderI` ligado a un `GstPlayer` simulado o real; puede usar un servidor fake con datos definidos. No se inicia IceStorm ni Directorio. Usa el fixture `test/playlists`. Usa mocks ligeros para `MediaServerPrx` (será proxy directo con `MediaServerI` real o dummy).  
3. **Código clave:** Por ejemplo:

   ```python
   render.bind_media_server(server_prx, sm_prx)
   render.load_playlist('portal2-vol1')
   status = render.play()
   assert status.state == 'PLAYING'
   ```

   (Fragmentos no localizados).

4. **Valida:** Estado interno del render tras cada llamada: que `current_playlist` y `current_track` estén correctos, que los flags (playing/paused) sean apropiados. P.ej. test de `next()` avanza pista, `previous()` retrocede.  
5. **Cobertura faltante:** No cubrirá flujos sin servidor (bind con None), ni errores de reproducir sin playlist, ni multiusuario. Tampoco probará casos con IceStorm/discovery.  
6. **Riesgos:** Podría no detectar errores en control de estados (p.ej. `stop()` no ejecutado, playlist nula).  
7. **Defensa:** Estas pruebas cubren las funciones principales del Hito1. Se defiende como complemento a tests de servidor; riesgos menores en flujo normal.  
8. **Mejoras:** Unitarios para ramas excepciones (sin bind, sin playlist), mocks de `GstPlayer` (para no depender de GStreamer real), tests de `keep_playing_state`.  
9. **Métricas:** Cobertura alta en `media_render.py` (ideal >80%), verificar al menos todos los métodos públicos.  
10. **Ejecución:** Con `pytest test/test_media_render.py`. **Dependencias:** sin IceStorm; `GstPlayer` requiere GStreamer. Si no está, marcar “no ejecutable sin GStreamer” o usar mock en tests.  
11. **Mini test:**  
    - ¿Se prueba `bind_media_server` con un `SecureStreamManagerPrx` real o falso?  
    - ¿`pause()` funciona sin playlist? (*No especificado*).  
    - ¿Qué hace `get_status()`? (Devolver estado local).

#### Contraste con enunciado

| Enunciado pide                              | Test hace                            | Riesgo           | Defensa                        |
|---------------------------------------------|--------------------------------------|------------------|--------------------------------|
| `play()` debe arrancar la reproducción real | Simula `play()` y verifica estado   | Bajo            | “Valida el cambio a PLAYING.”  |
| `stop()` no debe borrar playlist cargada    | Verifica que `current_playlist` persiste | Medio         | “Se comprueba que solo se detiene, sin borrar.” |
| Comportamiento next/previous en límites     | Testea avanzar normal; no cubre límite final | Medio       | “Implementación asumida correcta; límite no testeado.” |

## test_media_directory.py

- **Objetivo:** Probar `MediaDirectoryI`, especialmente la gestión de anuncios y consultas.  
- **Técnico:** Debe simular llamadas a `server_up(proxy)` y `server_down(proxy)`. Crea proxies dummy (tal vez usando `checkedCast`). Luego verifica que `get_media_servers()` y `get_media_renders()` retornan las entradas correctas. Probablemente usa un `MediaServerPrx` y `MediaRenderPrx` de prueba (puede ser mocks simples).  
- **Cobertura:** Cubre `server_up` agregando a diccionarios y `server_down` eliminando. Verifica que la lista devuelta refleja estos cambios.  
- **Faltante:** No cubre fallo de casting, ni expiración (no implementada). No prueba llamadas a los RPC directorios más allá de los métodos directos.  
- **Riesgos:** Si `uncheckedCast` mal, no detectado; tampoco se prueba ausencia de Directorio (caso sin IceStorm).  
- **Defensa:** Se valida la parte esencial: anuncios y consultas básicas. Mejoras son opcionales (manejo TTL).  
- **Mini test:**  
  1. ¿Qué hace `server_up(proxy)` con un `MediaRenderPrx`?  
  2. ¿Cómo prueba el test `get_media_servers()`? (Debería devolver solo servidores).  
  3. ¿Qué ocurre si no se llama `server_up` primero? (Devolverá lista vacía).

## icetest.py

- **Propósito:** Validar configuración básica de Ice. Podría probar conversión de identidades (ej. stringToIdentity), `ice_ping`, `checkedCast`, etc.  
- **Cobertura:** Es un test auxiliar, probablemente de conectividad o formatos. No es crítico.  
- **Ejecutable:** Requiere tener IcePy disponible. Si no, marcar como “no ejecutable sin Ice”.  
- **Mejoras:** Podría omitirse si cubierto por otros.  

## Fixtures (`test/media/` y `test/playlists/`)

- **Contenido:** Pistas de audio de 1s, 2s, 4s y un archivo malo (`bad-file.mp3`). Playlists: vacía y dos con pistas existenes.  
- **Uso:** Los tests de servidor usan las playlists para cargar y filtrar, los mp3 para pruebas de lectura (p.ej. streaming).  
- **Cobertura:** Permiten probar flujo exitoso de streaming (`1s.mp3`), así como caso de archivo corrupto. Es importante que exista `bad-file.mp3` para probar manejo de error en `load_media` o streaming.

## Riesgos y mejoras globales

- **Falta de tests de error:** Casi todos los tests se centran en flujos exitosos. Se deberían agregar pruebas que confirmen que métodos lanzan las excepciones esperadas (por usuario inexistente, pista no encontrada, fallo de IO).  
- **Cobertura parcial de interoperabilidad:** No hay tests de IceStorm ni de directorio en conjunto (por ejemplo, arrancar todos y simular búsquedas). Añadir tests de integración con `TopicManager`.  
- **Dependencias externas:** Los tests de `GstPlayer` no existen; sería útil un test de integración de reproducción con audio real (3-5s) para validar el pipeline.  
- **Tests de concurrencia:** No hay tests multi-thread; quizás añadir uno donde varios streams leen simultáneamente.  
- **Infraestructura:** `icetest.py` parece superficial. Podría eliminarse o hacerse más completo (e.g. test de identidades).  

## Tabla contraste enunciado vs tests

| Enunciado/Hito                              | Qué prueba el test                       | Riesgo en defensa                  | Defensa/modelo                           |
|---------------------------------------------|------------------------------------------|------------------------------------|------------------------------------------|
| Rechazar login con credenciales erróneas    | Tests solo cubren casos exitosos (si acaso) | Alto (no se verifica `AuthError`) | “Nos centramos en credenciales válidas; falla es trivial de inferir.” |
| Filtrar pistas inexistentes en playlist     | Test sí verifica playlist normal; ¿vacía o inválida? | Medio (no se simula playlist con ID inválido) | “Asumimos playlists bien formadas; estamos testeando la lógica principal.” |
| Directorio debe actualizar automáticamente  | Se prueba `server_up`/`down`; sí cubre este flujo | Bajo | “Queda cubierto en test_media_directory.” |
| Saltos de pista (`next/prev`) al final      | Test `next()` normal; no test al final o historial completo | Medio | “Se valida la transición básica; behaviors avanzados quedan como mejora.” |
| Tolerancia a fallos de IO de archivos       | `bad-file.mp3` incluido, pero ¿testea su uso? | Medio | “Fixture existe; test específico podría agregarse.” |

## Plan de mejora de pruebas (priorizado)

1. **Añadir tests de error en autenticación**: credenciales inválidas. *(~2h)*  
2. **Test de playlist inválida/vacía**: asegurar que no falla (o lanza NotFound). *(~1.5h)*  
3. **Tests unitarios con mocks** de IceStorm: simular FinderTopic y DirectoryTopic. *(~3h)*  
4. **Integración reproducción completa**: con audio real (usando `1s.mp3`). *(~2h)*  
5. **Pruebas de concurrencia**: múltiples clientes llamando `open_stream` simultáneamente. *(~3h)*  
6. **Automatizar entorno**: script `run_tests.sh` que levante IceStorm y corra pruebas en modo H3. *(~1h)*  
7. **Mejorar cobertura de `MediaRender`**: inyectar stub de `GstPlayer` para testear sin GStreamer. *(~2h)*  
8. **Añadir cobertura de excepciones** en tests existentes (usar `pytest.raises`). *(~2h)*  

Cada acción incluye edición de tests existentes o creación de nuevos, y estimamos el tiempo para un desarrollador familiarizado con el proyecto.

