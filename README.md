<div align="center">

# Spotifice

### Sistema distribuido de streaming de audio con ZeroC Ice, IceStorm y GStreamer

Proyecto académico de **Sistemas Distribuidos** · UCLM - F. CC. SS. y TI. · Curso 2025/2026

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![ZeroC Ice](https://img.shields.io/badge/ZeroC%20Ice-3.7-00599C)
![GStreamer](https://img.shields.io/badge/GStreamer-1.0-EA1D25?logo=gstreamer&logoColor=white)
![Tests](https://img.shields.io/badge/tests-73%20casos%20incluidos-2EA44F)
[![Licencia MIT](https://img.shields.io/badge/licencia-MIT-yellow.svg)](LICENSE)

</div>

---

## Índice

- [Sobre el proyecto](#sobre-el-proyecto)
- [Arquitectura](#arquitectura)
- [Evolución por hitos](#evolución-por-hitos)
- [Decisiones de diseño](#decisiones-de-diseño)
- [Tecnologías](#tecnologías)
- [Estructura del repositorio](#estructura-del-repositorio)
- [Instalación](#instalación)
- [Ejecución](#ejecución)
- [Pruebas](#pruebas)
- [Competencias aplicadas](#competencias-aplicadas)
- [Documentación técnica](#documentación-técnica)
- [Alcance y mejoras futuras](#alcance-y-mejoras-futuras)
- [Autoría y créditos](#autoría-y-créditos)
- [Licencia](#licencia)

## Sobre el proyecto

**Spotifice** es un prototipo de plataforma multimedia distribuida construido para
explorar, de forma práctica, los principales mecanismos de comunicación entre
procesos: invocación remota, objetos distribuidos, streaming por fragmentos,
callbacks, sesiones, publicación/suscripción y descubrimiento de servicios.

La aplicación separa sus responsabilidades en varios procesos independientes:

| Componente | Responsabilidad |
| --- | --- |
| **MediaServer** | Cataloga pistas y playlists, autentica usuarios, crea sesiones, sirve audio por fragmentos y responde a búsquedas. |
| **MediaRender** | Mantiene el estado de reproducción, controla playlists e historial y entrega el audio a GStreamer. |
| **MediaControl** | Ejecuta la demostración cliente, autentica, controla el render y recibe callbacks de búsqueda. |
| **MediaDirectory** | Conserva un inventario concurrente de servidores y renders anunciados mediante IceStorm. |
| **GstPlayer** | Encapsula el pipeline local de GStreamer y desacopla la reproducción del middleware distribuido. |

El contrato final se define en [`spotifice_v3.ice`](spotifice_v3.ice), mientras que
las versiones anteriores se conservan para mostrar cómo evolucionó la API remota a
lo largo del laboratorio.

## Arquitectura

```mermaid
flowchart LR
    Control["MediaControl<br/>cliente y callbacks"]
    Server["MediaServer<br/>catálogo · autenticación · streaming"]
    Render["MediaRender<br/>estado · playlists · reproducción"]
    Player["GstPlayer / GStreamer<br/>salida de audio"]
    Directory["MediaDirectory<br/>inventario de servicios"]

    subgraph IceStorm["IceStorm"]
        Finder{{FinderTopic}}
        Discovery{{DiscoveryTopic}}
    end

    Control -->|"RPC: catálogo y autenticación"| Server
    Control -->|"RPC: controles"| Render
    Render -->|"RPC: metadatos y audio mediante sesión"| Server
    Render --> Player
    Control -->|"RPC: consulta"| Directory

    Control -->|"publica búsquedas"| Finder
    Finder -->|"fan-out"| Server
    Server -->|"callback con el resultado"| Control

    Server -->|"server_up / server_down"| Discovery
    Render -->|"server_up / server_down"| Discovery
    Discovery --> Directory
```

El flujo combina dos estilos de comunicación:

- **RPC con ZeroC Ice** para autenticación, catálogo, control y transferencia de
  audio.
- **Publicación/suscripción con IceStorm** para búsquedas globales y anuncios de
  presencia.

Las búsquedas se publican para todos los servidores y los resultados regresan
mediante un callback directo al cliente. El directorio se actualiza con los
anuncios de `MediaServer` y `MediaRender`.

> [!NOTE]
> El Hito 3 demuestra búsqueda y descubrimiento dinámicos, pero la demostración de
> reproducción conserva los proxies directos de `MediaServer` y `MediaRender` en
> los archivos de configuración. El directorio todavía no sustituye esa
> configuración de extremo a extremo.

## Evolución por hitos

| Etapa | Contrato | Trabajo realizado |
| --- | --- | --- |
| **Base inicial** | [`v0`](spotifice_v0.ice) | Catálogo de pistas, vinculación entre servidor y render, reproducción básica y streaming incremental mediante `AudioChunk`. |
| **Hito 0** | — | Identificación académica del repositorio y validación del fichero `STUDENT`. |
| **Hito 1** | [`v1`](spotifice_v1.ice) | Gestión de playlists, carga de colecciones, pausa, consulta de estado, navegación `next`/`previous`, historial y modo repetición. |
| **Hito 2** | [`v2`](spotifice_v2.ice) | Autenticación, factoría de sesiones remotas, `SecureStreamManager`, información de usuario, reutilización y cierre de sesiones y streaming asociado a un render autenticado. |
| **Hito 3** | [`v3`](spotifice_v3.ice) | Búsqueda distribuida con `FinderTopic`, callbacks `MediaFinderListener`, anuncios en `DiscoveryTopic`, identidades configurables y servicio `MediaDirectory`. |

### Funcionalidades implementadas

- Catálogo automático de archivos MP3 y consulta remota de metadatos.
- Streaming bajo demanda en fragmentos, sin cargar la pista completa en memoria.
- Tres playlists de ejemplo, con filtrado de referencias a pistas inexistentes.
- Estados de reproducción `STOPPED`, `PLAYING` y `PAUSED`.
- Carga de pista o playlist, pausa/reanudación, parada, avance, retroceso y
  repetición.
- Historial de reproducción y conservación del estado al cambiar de pista.
- Transición automática a la siguiente pista al finalizar la actual.
- Usuarios de demostración almacenados en JSON y autenticación con digest y salt.
- Una sesión remota de streaming asociada a cada render autenticado.
- Búsqueda uno-a-muchos de pistas y playlists mediante IceStorm.
- Respuesta asíncrona al cliente mediante objetos callback.
- Registro y baja de servicios con anuncios iniciales, periódicos y de cierre.
- Acceso concurrente al directorio protegido mediante locks.
- Cierre explícito de hilos, suscripciones, streams y sesiones en sus respectivos
  ciclos de vida.
- Modo compatible sin broker IceStorm para ejecutar el flujo base.

## Decisiones de diseño

| Decisión | Motivo |
| --- | --- |
| **Contratos Slice versionados** | Permiten observar la evolución del sistema sin perder el contrato de cada hito. |
| **Streaming por chunks** | Limita el uso de memoria y convierte cada lectura de audio en una operación remota controlada. |
| **Sesión-servant por render** | Encapsula la identidad del usuario y evita enviar el identificador del render en cada operación segura. |
| **Finder por pub/sub + callback** | Difunde una consulta a varios servidores sin conocerlos previamente y permite que cada coincidencia responda al cliente. |
| **Directorio pull + anuncios push** | Los servicios publican cambios de presencia y los clientes consultan el inventario cuando lo necesitan. |
| **Modo IceStorm opcional** | Mantiene operativo el flujo directo de los hitos anteriores y permite probar por separado la infraestructura del Hito 3. |

## Tecnologías

| Área | Herramientas y conceptos |
| --- | --- |
| Lenguaje | Python 3.10+ |
| Middleware | ZeroC Ice 3.7, Slice, proxies, servants y object adapters |
| Mensajería | IceStorm, IceBox, topics y callbacks |
| Multimedia | GStreamer 1.0 y PyGObject |
| Concurrencia | `threading.Thread`, `Lock`, `Event` y colas |
| Datos | JSON para usuarios y playlists; archivos MP3 para el catálogo |
| Calidad | pytest/unittest y Ruff |
| Automatización | GNU Make, Bash y tmux |
| Plataforma objetivo | GNU/Linux — Debian 12/13 o Ubuntu 24.04 LTS |

## Estructura del repositorio

```text
.
├── media_server.py             # Catálogo, sesiones, streaming y búsquedas
├── media_render.py             # Reproducción, estado, playlists e historial
├── media_control.py            # Cliente de demostración y callbacks
├── media_directory.py          # Directorio de servicios
├── gst_player.py               # Pipeline y ciclo de vida de GStreamer
├── try_player.py               # Smoke test manual del reproductor
├── spotifice_v0.ice            # Contrato base
├── spotifice_v1.ice            # Hito 1
├── spotifice_v2.ice            # Hito 2
├── spotifice_v3.ice            # Contrato final
├── playlists/                  # Playlists de demostración
├── test/                       # Suite automatizada y fixtures
├── diagrama/                   # Diagramas de arquitectura y secuencia
├── doc/                        # Enunciados y memorias por hito
├── *.config                    # Configuración del modo directo
├── *_icestorm.config           # Configuración del modo con IceStorm
├── icebox.config               # Carga de IceStorm como servicio IceBox
├── icestorm.config             # TopicManager, publisher y persistencia LMDB
├── Makefile                    # Medios, tests y tareas auxiliares
├── run.sh                      # Arranque del modo directo mediante tmux
└── DEPENDS                     # Dependencias del entorno GNU/Linux
```

## Instalación

### 1. Requisitos del sistema

La aplicación está preparada para ejecutarse en GNU/Linux. Ice 3.7 está disponible
en los repositorios de [Debian](https://packages.debian.org/trixie/zeroc-ice-all-dev)
y [Ubuntu 24.04 LTS](https://packages.ubuntu.com/noble/zeroc-ice-all-dev). En
Ubuntu, comprueba que el repositorio `universe` esté habilitado.

Instala las dependencias con:

```bash
sudo apt update
sudo apt install \
  python3 make wget unzip tmux \
  zeroc-ice-all-dev zeroc-ice-all-runtime python3-zeroc-ice \
  python3-gi gstreamer1.0-plugins-base gstreamer1.0-plugins-good \
  python3-pytest
```

Si GStreamer no encuentra un decodificador MP3 en tu distribución, instala además
uno de los paquetes disponibles para ese formato, por ejemplo
`gstreamer1.0-plugins-ugly` o `gstreamer1.0-libav`.

Las dependencias nativas también están inventariadas en [`DEPENDS`](DEPENDS).
`pyproject.toml` configura las herramientas de calidad, pero no funciona como
instalador del proyecto.

### 2. Clonar el repositorio

```bash
git clone https://github.com/JorgeLopezGomez/SSDD-Lab-25-26-JorgeLopezGomez.git
cd SSDD-Lab-25-26-JorgeLopezGomez
```

Todos los comandos deben ejecutarse desde la raíz: los procesos cargan
`spotifice_v3.ice`, los archivos de configuración y los directorios de datos
mediante rutas relativas.

### 3. Preparar el catálogo multimedia

```bash
make
```

El target predeterminado descarga la banda sonora de ejemplo configurada en el
[`Makefile`](Makefile) y la extrae en `media/`. Este paso es obligatorio antes de
iniciar `MediaServer`, ya que los archivos multimedia completos no se almacenan en
Git.

También puedes crear tu propio directorio `media/` con archivos `.mp3`; en ese caso,
actualiza las referencias de `playlists/` para que coincidan con sus nombres.

## Ejecución

### Modo directo

Este modo reproduce el flujo de los Hitos 1 y 2 sin levantar un broker IceStorm.
Abre tres terminales desde la raíz:

```bash
# Terminal 1 — catálogo, autenticación y streaming
python3 media_server.py server.config
```

```bash
# Terminal 2 — reproducción local
python3 media_render.py render.config
```

```bash
# Terminal 3 — demostración cliente
python3 media_control.py control.config
```

`media_control.py` no es una interfaz interactiva: ejecuta una demostración
programada de autenticación, carga de playlist, reproducción, pausa, navegación,
repetición, consulta de usuario y cierre de sesión.

Las credenciales incluidas son exclusivamente de demostración:

```text
usuario:    user
contraseña: secret
```

#### Arranque automático con tmux

```bash
chmod +x run.sh media_server.py media_render.py media_control.py
./run.sh
```

El script crea una sesión de tmux llamada `session` con los tres procesos del modo
directo. No inicia `MediaDirectory` ni IceStorm.

### Modo completo con IceStorm

Este despliegue activa el directorio, las búsquedas distribuidas y los anuncios de
presencia del Hito 3.

Primero prepara la base de datos local e inicia IceStorm:

```bash
# Terminal 1 — broker de eventos
mkdir -p /tmp/icestorm-db
icebox --Ice.Config=icebox.config
```

Después arranca cada componente en una terminal diferente y en este orden:

```bash
# Terminal 2 — suscriptor de DiscoveryTopic
python3 media_directory.py directory_icestorm.config
```

```bash
# Terminal 3 — catálogo, streaming, FinderTopic y anuncios
python3 media_server.py server_icestorm.config
```

```bash
# Terminal 4 — render y anuncios
python3 media_render.py render_icestorm.config
```

```bash
# Terminal 5 — consulta de directorio, búsquedas y reproducción
python3 media_control.py control_icestorm.config
```

Espera unos segundos antes de iniciar el cliente para permitir que los anuncios
periódicos actualicen el directorio.

#### Puertos del despliegue

| Servicio | Puerto |
| --- | ---: |
| MediaServer | `10000` |
| MediaRender | `10001` |
| MediaDirectory | `10002` |
| Callbacks de MediaControl | `10003` |
| IceStorm TopicManager | `10010` |
| IceStorm Publisher | `10012` |

## Pruebas

La versión final incluye **73 casos de prueba**:

| Área | Archivo | Casos |
| --- | --- | ---: |
| Catálogo, streaming, playlists y autenticación | [`test_media_server.py`](test/test_media_server.py) | 16 |
| Reproducción, estado, navegación y sesiones | [`test_media_render.py`](test/test_media_render.py) | 44 |
| Directorio, búsqueda e identidades | [`test_media_directory.py`](test/test_media_directory.py) | 13 |
| **Total** |  | **73** |

Para ejecutar la suite completa:

```bash
make test
```

o, de forma equivalente:

```bash
python3 -m pytest -v test
```

La evolución documentada del laboratorio fue de 46 casos en el Hito 1, 60 en el
Hito 2 y 73 en la entrega final. La memoria del Hito 3 conserva el resultado de
referencia de los 73 casos superados en el entorno de la asignatura.

Las pruebas levantan objetos Ice reales en hilos y usan puertos fijos, por lo que
conviene detener antes cualquier instancia de la aplicación. Los casos del Hito 3
ejercitan la lógica de directorio y búsqueda, pero no levantan un broker IceStorm;
la integración completa con el broker se comprueba con el despliegue manual
anterior.

Para validar únicamente el pipeline de audio:

```bash
python3 try_player.py
```

Este smoke test reproduce `test/media/4s.mp3` y requiere una salida de audio
disponible.

## Competencias aplicadas

El desarrollo del laboratorio permitió trabajar de forma práctica con:

- diseño de contratos remotos y evolución compatible de interfaces;
- diferencias entre objeto remoto, servant, proxy y object adapter;
- invocaciones RPC, excepciones remotas e idempotencia;
- transferencia incremental de datos y gestión del estado distribuido;
- factorías de objetos remotos y ciclo de vida de sesiones;
- comunicación síncrona, publicación/suscripción y callbacks;
- descubrimiento y registro de servicios;
- concurrencia, sincronización y apagado ordenado;
- pruebas de integración local de componentes distribuidos;
- configuración externa de identidades, endpoints y servicios.

## Documentación técnica

| Recurso | Contenido |
| --- | --- |
| [Memoria del Hito 1](doc/EnunciadoHito1/Documentacion_Hito1.md) | Playlists, estados, navegación, historial, decisiones de diseño y pruebas. |
| [Memoria del Hito 2](doc/EnunciadoHito2/Documentacion_Hito2.md) | Autenticación, sesiones, `SecureStreamManager` y ciclo de vida. |
| [Memoria del Hito 3](doc/EnunciadoHito3/Documentacion_Hito3.md) | Finder, callbacks, directorio, IceStorm, configuración y despliegue. |
| [Secuencias de PlaybackController](diagrama/PLAYBACK_CONTROLLER_SECUENCIAS.md) | Flujos de `play`, `pause`, `stop`, `next`, `previous`, estado y repetición. |
| [Diagramas de Spotifice](diagrama/diagramas_spotifice.html) | Arquitectura, componentes y comunicaciones del sistema. |

## Alcance y mejoras futuras

Spotifice es una implementación académica orientada al aprendizaje, no un servicio
preparado para producción. Sus límites actuales están identificados:

- La autenticación utiliza `MD5(password + salt)` por requisito del laboratorio y
  no cifra el transporte. Un sistema real debería usar Argon2/bcrypt/scrypt,
  gestión de secretos y TLS.
- El catálogo, las playlists y los usuarios proceden de archivos locales; no hay
  base de datos, edición en caliente ni persistencia distribuida.
- No se implementan IceGrid, replicación, balanceo de carga ni alta disponibilidad
  del broker.
- El directorio no aplica leases ni elimina por timeout una instancia que finalice
  sin publicar `server_down`.
- El descubrimiento del Hito 3 todavía no reemplaza los proxies estáticos del flujo
  principal de reproducción.
- Faltan pruebas end-to-end que levanten IceStorm y simulen fallos de red o varios
  clientes concurrentes.

Estas limitaciones marcan una evolución natural del proyecto: endurecer la
seguridad, persistir el estado, automatizar el despliegue, añadir observabilidad,
incorporar tolerancia a fallos y convertir el descubrimiento en la única vía de
conexión.

## Autoría y créditos

**Desarrollo e integración de los Hitos 1, 2 y 3**

**Autor:** [Jorge López Gómez](https://github.com/JorgeLopezGomez)  
**Email Académico (UCLM):** [Jorge.Lopez32@alu.uclm.es](mailto:Jorge.Lopez32@alu.uclm.es)

El repositorio parte del código base y de la especificación proporcionados por el
equipo docente de la asignatura **Sistemas Distribuidos de la Escuela Superior de Informática junto con la Facultad de Ciencias Sociales y Tecnologías de la Información de la Universidad de Castilla-La Mancha (UCLM)**. 

## Licencia

El código de este repositorio se distribuye bajo la
[licencia MIT](LICENSE). Los archivos multimedia descargados por el `Makefile`
pertenecen a sus respectivos titulares y no quedan cubiertos por dicha licencia.
