import logging
import time
from functools import cached_property
from threading import Thread
from unittest import TestCase

import Ice


class IceTestCase(TestCase):
    """
    Clase base para pruebas que requieren la inicialización de Ice y la creación de servidores y proxies.
    Proporciona métodos para facilitar la creación de proxies y servidores, así como para esperar a que los objetos estén listos.
    """
    def ice_initialize_with_props(self, props_dict):
        """
        Inicializa el entorno de Ice con un diccionario de propiedades.
        :param props_dict: Diccionario de propiedades para configurar Ice
        :return: Instancia de Ice.InitializationData configurada con las propiedades proporcionadas
        """
        init_data = Ice.InitializationData()
        init_data.properties = Ice.createProperties()
        for k, v in props_dict.items():
            init_data.properties.setProperty(k, v)

        return Ice.initialize(init_data)

    def wait_object_ready(self, proxy):
        """
        Espera a que un objeto proxy esté listo para recibir llamadas.
        Realiza intentos de ping al objeto proxy con un tiempo de espera entre cada intento.
        Si el objeto no responde después de un número determinado de intentos, la prueba falla.
        :param proxy: Objeto proxy de Ice que se desea verificar
        """
        attempts = 3
        proxy = proxy.ice_timeout(500)
        for _ in range(attempts):
            try:
                proxy.ice_ping()
                return
            except Ice.Exception:
                time.sleep(0.5)

        self.fail(f'Object not ready after {attempts} attempts')

    @cached_property
    def client_ic(self):
        """
        Propiedad que inicializa y devuelve el cliente Ice. Se asegura de que el entorno de Ice se destruya al finalizar la prueba.
        :return: Instancia de Ice.InitializationData para el cliente
        """
        client_ic = Ice.initialize()
        self.addCleanup(client_ic.destroy)
        return client_ic

    def create_proxy(self, proxy_str, cast):
        """
        Crea un proxy de Ice a partir de una cadena de proxy y lo verifica para asegurarse de que esté listo.
        :param proxy_str: Cadena de proxy que identifica el objeto remoto
        :param cast: Función de casting para convertir el proxy genérico al tipo específico esperado
        :return: Proxy de Ice listo para usar
        """
        proxy = self.client_ic.stringToProxy(proxy_str)
        self.wait_object_ready(proxy)
        proxy = cast.checkedCast(proxy)
        self.assertIsNotNone(proxy)
        return proxy

    def create_server(self, main, props, *args):
        """
        Crea un servidor de Ice con las propiedades y argumentos proporcionados.
        :param main: Función principal del servidor
        :param props: Diccionario de propiedades para configurar Ice
        :param args: Argumentos adicionales para la función principal del servidor
        """
        ic = self.ice_initialize_with_props(props)
        args = (ic,) + args
        thread = Thread(target=main, args=args)
        thread.start()
        self.addCleanup(self.server_shutdown, ic, thread)

    @staticmethod
    def server_shutdown(ic, thread):
        """
        Método de limpieza para detener el servidor de Ice y unirse al hilo del servidor.
        :param ic: Instancia de Ice.InitializationData del servidor
        :param thread: Hilo en el que se ejecuta el servidor
        """
        ic.shutdown()
        ic.destroy()

        thread.join(3)
        if thread.is_alive():
            logging.warning("Thread could not be joined in time")
