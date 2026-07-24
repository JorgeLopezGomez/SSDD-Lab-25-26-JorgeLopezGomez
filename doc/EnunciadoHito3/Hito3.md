## 3.3. Hito 3

En este hito el objetivo es dotar a la aplicación **Spotifice** de mecanismos de búsqueda, descubrimiento de objetos, de forma que los clientes puedan localizar recursos sin depender de configuraciones estáticas y los servidores puedan anunciar su disponibilidad en tiempo real. Para ello, el estudiantado deberá implementar las interfaces especificadas en el fichero `spotifice_v3.ice` que se proporciona en CampusVirtual junto con esta nueva versión del enunciado.

### 3.3.1. Servicio de búsqueda de medios

Este servicio permite a un cliente determinar qué `MediaServer` dispone de una pista o lista de reproducción concreta. El diseño sigue un patrón publicación-suscripción:

- Los `MediaControl` pueden invocar `find_track()` y/o `find_playlist()` para averiguar qué `MediaServer`[^2] dispone de una pista o playlist concreta dado su identificador. Para que los `MediaServer` puedan recibir estas consultas, estas invocaciones se enviarán a través de IceStorm a un canal denominado `FinderTopic`[^3].
- El `MediaServer` debe implementar la interfaz `MediaFinder`, suscribiéndose al canal `FinderTopic` para recibir las peticiones. Cuando recibe una de estas invocaciones, comprueba si tiene la pista o playlist solicitada y, en caso afirmativo, responde al emisor invocando el método `track_found()` o `playlist_found()` del objeto `MediaFinderListener` proporcionado.
- El `MediaControl` implementa la clase `MediaFinderListener` para recibir las respuestas de los `MediaServer`.

Este modelo permite que múltiples `MediaServer` respondan a una misma consulta, y que el `MediaControl` gestione las respuestas de forma asíncrona.

### 3.3.2. Servicio de directorio

La segunda parte del hito consiste en implementar un servicio de directorio (interfaz `MediaDirectory`) que mantiene información actualizada sobre qué `MediaServer` y `MediaRender` están disponibles en la aplicación distribuida.

El cliente accede a esta información mediante la interfaz `Directory`, que le permite obtener en cualquier momento el inventario de objetos activos. Por otro lado, el directorio obtiene su información gracias a la interfaz `AnnounceListener`, suscriptor de un canal llamado `DiscoveryTopic`[^4] que recibe las notificaciones publicadas por los servidores informando de su presencia. El `MediaDirectory` procesa estas notificaciones, actualiza su lista de objetos activos y ofrece a los clientes esa información.

La interfaz `MediaDirectory` debe implementarse en un nuevo programa llamado obligatoriamente `media_directory.py`.

### 3.3.3. Nuevas propiedades de configuración

El nuevo servidor `MediaDirectory` debe aceptar las siguientes propiedades:

- `MediaDirectory.Identity`: identidad del objeto. Por defecto: `directory`.
- `IceStorm.TopicManager.Proxy`: Proxy del gestor de canales de IceStorm.
- `Discovery.TopicName`: nombre del canal de eventos para recibir anuncios. Por defecto: `DiscoveryTopic`.

Como ahora puede haber múltiples `MediaServer` y `media_render`, sus identidades se deben poder fijar mediante una propiedad y, de no indicarse, utilizarán un UUID. También necesitan propiedades para configurar su anuncio periódico.

Por tanto, `MediaServer` también debe leer las siguientes propiedades:

- `MediaServer.Identity`: identidad del objeto. Por defecto: un UUID.
- `IceStorm.TopicManager.Proxy`: Proxy del gestor de canales de IceStorm.
- `Discovery.TopicName`: nombre del canal de eventos para anuncios. Por defecto: `DiscoveryTopic`.
- `Discovery.AnnounceIntervalSecs`: intervalo entre anuncios (en segundos). Por defecto: `15`.
- `Finder.TopicName`: nombre del canal de eventos para recibir búsquedas de contenido. Por defecto: `FinderTopic`.

Por su parte, el `MediaRender` debe leer las siguientes propiedades:

- `MediaRender.Identity`: identidad del objeto. Por defecto: un UUID.
- `IceStorm.TopicManager.Proxy`: Proxy del gestor de canales de IceStorm.
- `Discovery.TopicName`: nombre del canal de eventos para anuncios. Por defecto: `DiscoveryTopic`.
- `Discovery.AnnounceIntervalSecs`: intervalo entre anuncios (en segundos). Por defecto: `15`.

Como en los hitos anteriores, todos los programas debe tener una función `main()` que acepte el parámetro `ic` (el comunicador Ice) y lea las propiedades de configuración indicadas. Para el nuevo `media_directory.py`, se puede utilizar el mismo esquema básico ya proporcionado anteriormente para los otros servidores.

[^2]: Podrían ser varios.  
[^3]: Aunque puede especificarse otro nombre con la propiedad `Finder.TopicName`.  
[^4]: Aunque también es configurable con la propiedad `Discovery.TopicName`.