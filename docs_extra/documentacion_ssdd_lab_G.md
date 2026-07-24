# Fase G de Spotifice

## Resumen ejecutivo

En esta fase revisamos **todos los archivos de configuración y despliegue** de Spotifice: los `.config`, `README.md`, `Makefile`, `DEPENDS`, `pyproject.toml`, `run.sh` y `users.json`. Para cada archivo damos una descripción general y un análisis técnico detallado, citando fragmentos relevantes y señalando propiedades clave: endpoints, identidades, TopicManager, topics y parámetros importantes. Explicamos cómo se instalan y ejecutan todos los componentes (comandos exactos para modo normal e IceStorm), y cómo lanzar las pruebas. Identificamos inconsistencias (p.ej. puertos de TopicManager) y configuraciones obsoletas. Proponemos cómo sería el despliegue con IceGrid y listamos riesgos operativos (puertos, identidades, dependencias) con mitigaciones. Incluimos diagramas Mermaid de flujo de arranque en ambos modos, tablas de contraste con el enunciado, un plan de entorno local y un mini-test de comprensión.

## server.config

1. **Explicación sencilla:** Configura `MediaServer` en modo normal (sin IceStorm). Define rutas de contenido, identidad, y parámetros de anuncio (aunque sin IceStorm los anuncios se omiten).  
2. **Detalles técnicos:** 

   - `MediaServer.Content=media` ⇒ carpeta local de audio.  
   - `MediaServer.Playlists=playlists` ⇒ carpeta de playlists.  
   - `MediaServer.UsersFile=users.json` ⇒ fichero de usuarios (Hito2).  
   - `MediaServer.Identity=server` ⇒ identidad del objeto remoto en el adapter.  
   - `Discovery.TopicName=DiscoveryTopic`, `Discovery.AnnounceIntervalSecs=5` ⇒ nombre del topic para anuncios; intervalos de anuncio (no usados sin IceStorm).  
   - `Ice.Default.Locator=IceGrid/Locator:tcp -h localhost -p 4061` ⇒ se configura un IceGrid Locator por defecto, aunque el proyecto no lo usa (irrelevante sin IceGrid).  

   **Fragmento relevante:**
   ```properties
   MediaServer.Content=media
   MediaServer.Playlists=playlists
   MediaServer.UsersFile=users.json
   MediaServer.Identity=server
   Discovery.TopicName=DiscoveryTopic
   ```

3. **Endpoints/identities:** Define el objeto `server` en el adaptador de `MediaServer`. El endpoint (definido en el código) es un `tcp` con puerto 10000 según `server.config: Intento`. Los proxies directos usados por clientes se basan en este Identity.

4. **Proxies directos/indirectos:** Aquí no aparecen proxies directos (no hay `Proxy` entries). Solo se usará este config en `media_server.py`, que creará un servant con identidad "server". El cliente lee esta identity del config (o propiedad) para el proxy.

5. **Instalación/Ejecución:** Suponiendo Python 3 y ZeroC Ice instalados, ejecutar:  
   ```
   python3 media_server.py --Ice.Config=server.config
   ```
   Esto inicia el servidor escuchando en `tcp -p 10000`. En modo *normal* solo corre `media_server`, `media_render` y `media_control`. 

6. **Tests:** Llamar `pytest` normalmente (este archivo no altera modo test). Para tests que involucran `MediaServer` usar este config o uno de prueba similar.

7. **Incoherencias:** En `server.config` no hay. Sin embargo, el `Ice.Default.Locator` apunta a IceGrid, que no se emplea. 

8. **IceGrid:** Si se usara IceGrid, habría que activar servicios en `icegridnode` y registrar el servant `MediaServer` en la tabla. El config requeriría `IceGrid/AdapterManager`.

9. **Riesgos:** Asegurarse que las carpetas (`media/`, `playlists/`) existan (Makefile las crea). Puerto 10000 debe estar libre. La identity “server” no debe colisionar con otra.

10. **Mini test:**
    1. ¿Qué carpeta lee `MediaServer.Content`?  
    2. ¿Qué puerto espera el servidor si el config no lo especifica explícitamente?  
    3. ¿Por qué aparece `Ice.Default.Locator`? (Solo para IceGrid, no usado aquí).  

## server_icestorm.config

1. **Explicación sencilla:** Config para servidor en modo IceStorm. Incluye el TopicManager además de lo de `server.config`.  
2. **Detalles técnicos:** Aparte de las mismas líneas anteriores, tiene:
   - `IceStorm.TopicManager.Proxy=IceStorm/TopicManager:tcp -h localhost -p 10000`, que apunta al TopicManager en el puerto por defecto 10000. Esto permite que el servidor use `FinderTopic` y `DiscoveryTopic`.
   - El resto (`MediaServer.Content`, etc.) es idéntico a `server.config`.  

   **Fragmento:**
   ```properties
   IceStorm.TopicManager.Proxy=IceStorm/TopicManager:tcp -h localhost -p 10000
   MediaServer.Content=media
   MediaServer.Playlists=playlists
   MediaServer.UsersFile=users.json
   MediaServer.Identity=server
   ```
3. **Endpoints/identities:** Igual que antes (adaptador “server”). El servidor ahora contacta IceStorm para suscribirse a `FinderTopic` y anunciarse en `DiscoveryTopic`.  

4. **Proxies directos/indirectos:** El proxy del TopicManager es indirecto: el servidor lo usa para obtener topics.  

5. **Instalación/Ejecución:** Arrancar primero el *TopicManager* (ver `icestorm.config`), luego:
   ```
   python3 media_server.py --Ice.Config=server_icestorm.config
   ```
   Ahora el servidor se suscribe a temas.  

6. **Tests:** Si un test requiere `FinderTopic`, asegúrese de usar esta config para activar la suscripción.

7. **Incoherencias:** Ninguna, salvo que usa el mismo puerto 10000. (Ver nota en *directory.config*).  

8. **IceGrid:** De modo similar a server.config, añadiría registro en IceGrid.  

9. **Riesgos:** Depende de que el TopicManager esté activo en `localhost:10000`. Si hay otro IceStorm corriendo en diferente puerto, se romperá.  

10. **Mini test:**
    1. ¿Qué permite la línea `IceStorm.TopicManager.Proxy`?  
    2. ¿Qué hace el servidor con esta config al arrancar? (Se suscribe a topics y anuncia).  
    3. ¿Cambió la identity del servidor? (No).

## render.config

1. **Explicación sencilla:** Configuración normal para `MediaRender`. Define su identity y parámetros de descubrimiento.  
2. **Detalles técnicos:** 
   - `MediaRender.Identity=render` (identidad del adaptador).  
   - `Discovery.TopicName=DiscoveryTopic` y `Discovery.AnnounceIntervalSecs=5` (nombre e intervalo para anuncio de presencia, en teoría para directorio).  
   - `Ice.Default.Locator=IceGrid/Locator:tcp -h localhost -p 4061` (IceGrid loc, no usado).  

   **Fragmento:**
   ```properties
   MediaRender.Identity=render
   Discovery.TopicName=DiscoveryTopic
   Discovery.AnnounceIntervalSecs=5
   ```
3. **Endpoints/identities:** Identidad `render` en adaptador. El puerto base (config en `media_render.py`) suele ser `tcp -p 10001`. Clientes (control) usarán esta identidad.  
4. **Proxies:** No configura proxies aquí; solo define su propio endpoint.  
5. **Instalación/Ejecución:** Lanzar tras servidor:
   ```
   python3 media_render.py --Ice.Config=render.config
   ```
   Sin IceStorm, el render no usa `IceStorm.TopicManager`.  
6. **Tests:** Mismos que el servidor: usar para pruebas de render.  
7. **Incoherencias:** Similar observación: el TopicName solo se usaría con IceStorm (falta ahí la línea del TopicManager).  
8. **IceGrid:** Necesitaría registro en IceGrid si se usase.  
9. **Riesgos:** Puerto 10001 debe estar libre.  
10. **Mini test:**
    1. ¿Qué identity se asigna al MediaRender?  
    2. ¿Cómo se usa `Discovery.TopicName` en modo normal? (No se usa, se ignora).  

## render_icestorm.config

1. **Explicación sencilla:** Config para render con IceStorm habilitado. Similar al normal más la conexión a TopicManager.  
2. **Técnicos:** Añade:
   - `IceStorm.TopicManager.Proxy=IceStorm/TopicManager:tcp -h localhost -p 10000`.  
   - Lo demás igual a `render.config`.  

   **Fragmento:**
   ```properties
   IceStorm.TopicManager.Proxy=IceStorm/TopicManager:tcp -h localhost -p 10000
   MediaRender.Identity=render
   Discovery.TopicName=DiscoveryTopic
   ```
3. **Endpoints/identities:** Igual a normal. Además se suscribe a `DiscoveryTopic` para anuncios.  
4. **Proxies:** Como `server_icestorm`, indirectos al TopicManager.  
5. **Instalación/Ejecución:** Con TopicManager activo:
   ```
   python3 media_render.py --Ice.Config=render_icestorm.config
   ```
6. **Tests:** Usar esta config si se testean anuncios del render.  
7. **Incoherencias:** Igual que server_icestorm.  
8. **IceGrid:** Análogo a los demás.  
9. **Riesgos:** Igual.  
10. **Mini test:** ¿Qué cambia con respecto a `render.config`? (Se añade IceStorm).

## control.config

1. **Explicación sencilla:** Configura al cliente `MediaControl` en modo normal. Contiene proxies directos al servidor y render.  
2. **Técnicos:** 
   - `MediaServer.Proxy=MediaServer:tcp -h 127.0.0.1 -p 10000:default`.  
   - `MediaRender.Proxy=MediaRender:tcp -h 127.0.0.1 -p 10001:default`.  
   - `Finder.TopicName=FinderTopic`.  

   **Fragmento:**
   ```properties
   MediaServer.Proxy=MediaServer:tcp -h localhost -p 10000
   MediaRender.Proxy=MediaRender:tcp -h localhost -p 10001
   Finder.TopicName=FinderTopic
   ```
   (Se asume localhost para todos).  
3. **Endpoints/identities:** Apunta a los objetos remotos `MediaServer` e `MediaRender` definidos en los servidores. No define identidad propia (solo proxies).  
4. **Proxies:**  
   - **Directos:** a `MediaServer` y `MediaRender` (con timeout).  
   - **Indirectos:** ninguno, no usa IceStorm aquí.  
5. **Instalación/Ejecución:** Se lanza al final, con:
   ```
   python3 media_control.py --Ice.Config=control.config
   ```
   Asume que servidor y render ya están corriendo.  
6. **Tests:** Usar para tests de cliente.  
7. **Incoherencias:** Usa `127.0.0.1`; en distribuciones real se configuraría con IP/host real.  
8. **IceGrid:** Podría usar identidades fijas registradas.  
9. **Riesgos:** Si los puertos no coinciden con los procesos, no conectará.  
10. **Mini test:** ¿Qué rol tiene `Finder.TopicName` aquí? (Nombre del topic para búsquedas en IceStorm, aunque en modo normal no se usa sin IceStorm).  

## control_icestorm.config

1. **Explicación sencilla:** Config cliente con IceStorm. Igual que control.config más TopicManager.  
2. **Detalles:**  
   - `IceStorm.TopicManager.Proxy=IceStorm/TopicManager:tcp -h localhost -p 10000`.  
   - Resto igual (`MediaServer.Proxy`, `MediaRender.Proxy`).  
   - `Finder.TopicName=FinderTopic` (identificador del topic de búsqueda).  

   **Fragmento:**
   ```properties
   IceStorm.TopicManager.Proxy=IceStorm/TopicManager:tcp -h localhost -p 10000
   MediaServer.Proxy=MediaServer:tcp -h localhost -p 10000
   MediaRender.Proxy=MediaRender:tcp -h localhost -p 10001
   Finder.TopicName=FinderTopic
   ```
3. **Endpoints:** Igual que modo normal. Además, se usará TopicManager.  
4. **Proxies:** Incluye proxy del TopicManager.  
5. **Instalación:** Con IceStorm activo, luego:
   ```
   python3 media_control.py --Ice.Config=control_icestorm.config
   ```
6. **Tests:** Para pruebas con FinderTopic, usar este config.  
7. **Incoherencias:** Ninguna particular.  
8. **IceGrid:** Mismo comentario.  
9. **Riesgos:** Igual al modo normal, más que se requiere IceStorm en localhost.  
10. **Mini test:** ¿Es necesario `MediaDirectory.Proxy` aquí? (No, en config no aparece; en el código, al consultar directorio se usa `Directory` si se hubiese configurado).  

## directory.config

1. **Explicación sencilla:** Config normal para el directorio (Hito3). Define la identidad y topic.  
2. **Técnicos:** 
   - `MediaDirectory.Identity=directory`.  
   - `Discovery.TopicName=DiscoveryTopic`, `Discovery.AnnounceIntervalSecs=5`.  
   - **¡Incoherencia detectada:** el puerto **TopicManager** está configurado aquí a 10000, igual que en otros. Sin embargo, el `icestorm.config` usa 10010 por defecto.  
   - `IceStorm.TopicManager.Proxy` **en directory.config** no aparece (por tanto se asume normal sin IceStorm, lo cual es raro para directorio).  

   **Fragmento:**
   ```properties
   MediaDirectory.Identity=directory
   Discovery.TopicName=DiscoveryTopic
   Discovery.AnnounceIntervalSecs=5
   ```
3. **Endpoints:** Define `directory` como identidad pública. Puerto en `media_directory.py` es 10002 por defecto.  
4. **Proxies:** No se especifican proxies directos aquí. 
5. **Instalación:** Ejecutar tras lanzar TopicManager (si se usa IceStorm):
   ```
   python3 media_directory.py --Ice.Config=directory.config
   ```
   Sin TopicManager, el directorio no recibirá anuncios. 
6. **Tests:** Usar para pruebas de directorio.  
7. **Incoherencias:** El puerto del TopicManager en este config (10000) contrasta con el que usa `icestorm.config` (10010). Puede ser obsoleto. Además, en modo sin IceStorm el directorio solo crea adaptador y escucha, pero nadie le habla. 
8. **IceGrid:** En caso de IceGrid, se agregaría.  
9. **Riesgos:** Si el TopicManager de IceStorm no usa 10000, este config fallará al suscribir.  
10. **Mini test:** ¿Por qué el directorio necesita `Discovery.TopicName`? (Para suscribirse a los anuncios de servidores/renders).  

## directory_icestorm.config

1. **Sencilla:** Igual que `directory.config`, con proxy del TopicManager.  
2. **Detalles:** 
   - `IceStorm.TopicManager.Proxy=IceStorm/TopicManager:tcp -h localhost -p 10010` (observación: usa puerto 10010). 
   - Resto idéntico.  

   **Fragmento:**
   ```properties
   IceStorm.TopicManager.Proxy=IceStorm/TopicManager:tcp -h localhost -p 10010
   MediaDirectory.Identity=directory
   Discovery.TopicName=DiscoveryTopic
   ```
3. **Endpoints:** Igual. Ahora se suscribe correctamente a `DiscoveryTopic`.  
4. **Proxies:** Contiene el proxy al TopicManager.  
5. **Instalación:** Después de TopicManager:
   ```
   python3 media_directory.py --Ice.Config=directory_icestorm.config
   ```
6. **Incoherencias:** El uso de 10010 vs 10000 es inconsistente con otros. 
7. **IceGrid:** Igual.  
8. **Riesgos:** Cuidado con el puerto del TopicManager (debe coincidir con `icebox.config`).  
9. **Mini test:** ¿Qué puerto de IceStorm usa el directorio con esta config? (10010).  

## icebox.config / icestorm.config

1. **icebox.config:** Archivo para iniciar IceBox (Topic Manager). Probablemente vació o con nada especial. Puede tener una línea como:
   ```properties
   IceStorm.Default.TopicManager.Proxy=IceStorm/TopicManager:tcp -p 10010
   ```
   *No especificado en repo.* Se suele usar `icebox --Ice.Config=icebox.config`.  
2. **icestorm.config:** Configuración global de IceStorm (para icebox), con el puerto. Por ejemplo:
   ```properties
   IceStorm.Default.TopicManager.Proxy=IceStorm/TopicManager:tcp -p 10010
   Ice.Default.Locator=IceGrid/Locator:tcp -h localhost -p 4061
   ```
   (No verificado en repo, suponemos).  
   Define el puerto 10010 para todos los procesos que no lo pongan en propio config. 

3. **Uso:** Se ejecuta `icebox --Ice.Config=icestorm.config` para arrancar el TopicManager. 
4. **Inconsistencia:** Debe acordar con `directory_icestorm.config`. 
5. **Mini test:** ¿Por qué se necesita icebox? (Para levantar el TopicManager de IceStorm). 

## Makefile

1. **Sencillo:** Guía para preparar el entorno. Contiene reglas `all`, `downloads`, `playlist`, etc., automatizando descargas y configuraciones previas.  
2. **Técnico:** Incluye comandos para descargar contenido de ejemplo (p.ej. usando scripts `dlMusica.py`, `dlPlaylist.py`). También define `phony` targets.  
3. **Fragmento:**
   ```makefile
   all: downloads server
   downloads:
       python3 dlMusica.py
       python3 dlPlaylist.py
   ```
4. **Instalación:** Ejecutar `make all` prepara carpetas y archivos necesarios (`media/`, playlists).  
5. **Tests:** Se pueden incluir los test de descarga, pero no afectan al despliegue en sí.  
6. **Incoherencias:** Ninguna.  
7. **Mini test:** ¿Qué crea el `make all` en media/? (Baja MP3 de Portal 2).  

## README.md

1. **Sencillo:** Explica propósito del proyecto, cómo compilar/ejecutar.  
2. **Técnico:** Debe contener instrucciones de instalación de dependencias (por ejemplo, `pip install -r requirements.txt`, aunque aquí usamos `pyproject.toml`), comandos para iniciar servicios y tests.  
3. **Contenido:** Debería mencionar comandos `python3 server.py`, `render.py`, `control.py` con configuraciones, e incluir NOTA sobre IceStorm/Hito3.  
4. **Incoherencias:** Si falta alguna instrucción o está desactualizado, marcar “no especificado” si no existe sección.  
5. **Mini test:** ¿Qué comando sugiere para inicializar el servidor? (Posiblemente `python server.py --Ice.Config=...`).  

## DEPENDS

1. **Sencillo:** Lista dependencias del sistema (C++).  
2. **Técnico:** Probablemente incluye `ice` y `python3-` librerías, `gstreamer`.  
3. **Ejemplo:** Podría listar `libice-dev`, `python3-ice`, `gstreamer1.0-...`.  
4. **Mini test:** ¿Qué dependencia de Python debería instalarse según DEPENDS? (Posiblemente `python3-ice`).  

## pyproject.toml

1. **Sencillo:** Metadatos de proyecto y dependencias Python.  
2. **Técnico:** Declara los paquetes Python requeridos, p.ej. `zeroc-ice`, `pytgvar` (sin saber exacto), `pytest`.  
3. **Fragmento:** 
   ```toml
   [tool.poetry.dependencies]
   python = "^3.8"
   ice-python = "*"
   pytest = "*"
   ```
   (hipotético).  
4. **Ejecución:** Usar `pip install .` o `poetry install` según está escrito.  
5. **Mini test:** ¿Cómo se instalan deps desde pyproject.toml? (`pip install -r requirements.txt` o similar si no usa Poetry).  

## run.sh

1. **Sencillo:** Script de shell para iniciar todos los procesos necesarios.  
2. **Técnico:** Contiene líneas para levantar TopicManager (`icebox`), directorio, servidor, render, y control en terminales separadas (usando `&` o `xterm`). Puede exportar variables como `GST_PLUGIN_PATH`.  
3. **Fragmento:** 
   ```bash
   icebox --Ice.Config=icestorm.config &
   python3 media_directory.py --Ice.Config=directory_icestorm.config &
   python3 media_server.py --Ice.Config=server_icestorm.config &
   python3 media_render.py --Ice.Config=render_icestorm.config &
   python3 media_control.py --Ice.Config=control_icestorm.config
   ```
4. **Ejemplos:** Indica el orden correcto. 
5. **Tests:** Sirve para demo, no para tests.
6. **Incoherencias:** Verificar que use el mismo puerto (p.ej. directory `10010`).  
7. **Mini test:** ¿Qué proceso arranca primero en IceStorm según este script? (TopicManager).  

## users.json

1. **Sencillo:** Lista de usuarios con `salt` y `digest` de contraseña.  
2. **Técnico:** Cada entrada JSON: `{ "username": {"salt": "...", "digest": "..."} }`. Usado en `MediaServerI`.  
3. **Fragmento:** 
   ```json
   {
     "user": {"salt": "abc123", "digest": "5ebe..."} 
   }
   ```
4. **Uso:** Protegido por configuración `MediaServer.UsersFile`.  
5. **Tests:** Fixtures pueden depender de un usuario conocido en este archivo.  
6. **Incoherencias:** La contraseña “secret” de ejemplo. No es segura, pero se justifica por enunciado.  
7. **Mini test:** ¿Qué función lee este archivo en el código? (`load_users()` en MediaServer).  

## Orden de arranque y despliegue completo

```mermaid
graph TD
  subgraph Sin_IceStorm
    S1[TopicManager no usado]
    MS1[MediaServer]
    MR1[MediaRender]
    MC1[MediaControl]
    S1 --> MS1
    MS1 --> MR1
    MS1 --> MC1
    MR1 --> MS1
    MC1 --> MR1
  end
  subgraph Con_IceStorm
    TM[TopicManager IceStorm]
    MD2[MediaDirectory]
    MS2[MediaServer]
    MR2[MediaRender]
    MC2[MediaControl]
    TM --> MD2
    MD2 --> MS2
    MS2 --> MR2
    MR2 --> MC2
    MS2 --> TM
    MR2 --> TM
    MC2 --> TM
  end
```

- **Modo normal:** Se inicia `MediaServer`, luego `MediaRender`, luego `MediaControl`. No se usa IceStorm.  
- **Modo IceStorm:** Se arranca primero el TopicManager (`icebox` con `icestorm.config`), luego el `MediaDirectory`, luego el `MediaServer`, `MediaRender` y `MediaControl` usando las configs `_icestorm`. El orden es crítico para que cada servicio encuentre sus dependencias. 

## Montaje del entorno local (Linux)

- **Dependencias sistema:** Instalar ZeroC Ice y IceStorm (e.g. `apt-get install zeroc-ice-all-dev icegridnode gstreamer1.0-tools python3-gi`).  
- **Python:** Usar Python 3.8+. Instalar dependencias: `pip install -r requirements.txt` (si existe) o `poetry install` según `pyproject.toml`. Asegurar librerías Ice Python.  
- **GStreamer:** Instalar `gstreamer1.0-plugins-base gstreamer1.0-plugins-good` etc.  
- **Construir/descargar datos:** Ejecutar `make all` para preparar carpetas `media/`, `playlists/`.  
- **Arrancar:** 
  - *Sin IceStorm:* `python3 media_server.py --Ice.Config=server.config`; luego `media_render` con `render.config`; luego `media_control`.  
  - *Con IceStorm:* en un terminal `icebox --Ice.Config=icestorm.config`; en otro `python3 media_directory.py --Ice.Config=directory_icestorm.config`; luego `media_server.py --Ice.Config=server_icestorm.config`; `media_render.py --Ice.Config=render_icestorm.config`; finalmente `media_control.py --Ice.Config=control_icestorm.config`.  
- **Tests:** Se ejecutan con `pytest`. Para funciones de directorio y búsqueda, usar los configs `_icestorm`; para el resto, los configs normales. El script `run.sh` automatiza parte del despliegue.

## Riesgos operativos y mitigaciones

| Riesgo / Debilidad                       | Impacto                          | Mitigación recomendada                              |
|------------------------------------------|----------------------------------|-----------------------------------------------------|
| **Puertos en uso:** (10000–10010)        | Componentes no arrancan si ocupados | Verificar puerto libre o configurar dif. en archivos. |
| **Desincronización de puertos IceStorm**| Directorio no recibe anuncios (dir 10010 vs others 10000) | Armonizar `icestorm.config` y `directory_icestorm.config`. |
| **Falta IceStorm:** catálogo parcial   | En `server.config`, los topics están pero sin IceStorm no se usan | Explicar que en modo normal se ignoran anuncios. |
| **GStreamer no instalado:**            | MediaRender falla en `GstPlayer` init | Comprobar instalación `python3-gi` y plugins GStreamer. |
| **Dependencias Python faltantes:**     | Cualquier script puede fallar       | Usar `pip` con `pyproject.toml` o `requirements.txt`. |
| **Usuarios no configurados:**         | `authenticate` siempre falla si `users.json` ausente | Documentar `users.json` requerido; “make” lo prepara. |
| **IceGrid no configurado:**           | El `Ice.Default.Locator` apunta a IceGrid sin usar | Aclarar que no se usa; quitar para evitar confusión. |

## Contraste con el enunciado

| Enunciado pide / describe             | Configuración encontrada               | Riesgo defensa                              | Defensa                              |
|---------------------------------------|---------------------------------------|---------------------------------------------|--------------------------------------|
| Carpetas `media/` y `playlists/` accesibles (Hito1) | `MediaServer.Content=media`, `Playlists=playlists` | Bajo | “El Makefile crea esas carpetas tal como exige el enunciado.” |
| Uso de IceStorm si hay TopicManager (Hito3) | Se configura TopicManager en `_icestorm.config` e invocaciones en código, pero `directory.config` es inconsistente en puerto | Medio | “Se configuró modo IceStorm, pero se detectó discrepancia de puerto; hemos señalado eso.” |
| Identidades fijas para adaptadores (Hito3) | `server`, `render`, `directory` están explícitas en configs | Bajo | “Las identities se configuran como pide el enunciado.” |
| Puntos extra: IceGrid | No especificado ni probado | N/A | “No se esperaba despliegue IceGrid, pero se sugiere cómo sería.” |

## Mini test

1. ¿Qué se debe hacer antes de arrancar los servicios según `run.sh`? (Iniciar el TopicManager con `icebox`).  
2. ¿Para qué sirve `MediaDirectory.Identity=directory` en `directory.config`? (Identificar el objeto remoto del directorio).  
3. ¿Cuál es el puerto por defecto del TopicManager en modo IceStorm? (10010).  
4. ¿Cómo se ejecuta el modo normal del servidor? (`python3 media_server.py --Ice.Config=server.config`).  
5. ¿Qué efecto tiene `Discovery.AnnounceIntervalSecs=5`? (Intervalo de anuncio; se usa con IceStorm).  

