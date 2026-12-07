"""Servidor OPC UA local para validacion F09.5.

No sustituye un servidor industrial: expone nodos numericos y permite probar
lectura, autenticacion y ausencia de escrituras desde el adaptador.
"""

from __future__ import annotations

import socket
import threading
from typing import Any, Dict, Optional

from asyncua import ua
from asyncua.crypto.permission_rules import User, UserRole
from asyncua.server.user_managers import UserManager
from asyncua.sync import Server


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class StaticUserManager(UserManager):
    def __init__(self, username: str, password: str):
        self.username = username
        self.password = password

    def get_user(self, iserver, username=None, password=None, certificate=None):
        if username == self.username and password == self.password:
            return User(role=UserRole.User)
        return None


class OpcUaSimServer:
    def __init__(
        self,
        values: Dict[str, float],
        *,
        username: Optional[str] = None,
        password: Optional[str] = None,
        port: Optional[int] = None,
    ):
        self.values = dict(values)
        self.port = port or _free_port()
        self.endpoint = f"opc.tcp://127.0.0.1:{self.port}"
        self.server = Server()
        self.server.set_endpoint(self.endpoint)
        self.server.set_server_name("AudioSense F09.5 OPC UA sim")
        self.server.set_security_policy([ua.SecurityPolicyType.NoSecurity])
        if username is not None and password is not None:
            self.server.set_identity_tokens([ua.UserNameIdentityToken])
            self.server.aio_obj.iserver.user_manager = StaticUserManager(username, password)
        self.node_ids: Dict[str, ua.NodeId] = {}
        self._objects: list[Any] = []

    def start(self):
        self.server.start()
        index = self.server.register_namespace("urn:audiosense:f09x")
        machine = self.server.nodes.objects.add_object(index, "SimulatedMachine")
        for name, value in self.values.items():
            node = machine.add_variable(index, name, float(value))
            node.set_writable(False)
            self.node_ids[name] = node.nodeid
        return self

    def stop(self):
        self.server.stop()


def node_id_text(node_id: ua.NodeId) -> str:
    return node_id.to_string()
