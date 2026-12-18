from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from multiconn_archicad import ConnHeader, MultiConn, Port

from caracara_archicad_mcp.jobs import JobStore


class ServerState[T]:
    """A process-wide server-state slot."""

    _UNSET = object()

    def __init__(self, name: str) -> None:
        self._name = name
        self._value: Any = self._UNSET

    def get(self) -> T:
        if self._value is self._UNSET:
            raise LookupError(f"{self._name} has not been initialized.")
        return self._value

    def set(self, value: T) -> None:
        self._value = value

    def clear(self) -> None:
        self._value = self._UNSET


mcp_instance: ServerState[MCPServer] = ServerState("mcp_instance")
multi_conn_instance: ServerState[MultiConn] = ServerState("multi_conn_instance")
job_store_instance: ServerState[JobStore] = ServerState("job_store_instance")


def get_header(port: int) -> ConnHeader:
    multi_conn = multi_conn_instance.get()
    if Port(port) not in multi_conn.open_port_headers:
        # A fresh server knows no ports until discovery runs, and the model may already know
        # the port from an earlier conversation; look at that one port instead of failing.
        multi_conn.refresh.from_ports(Port(port))
        multi_conn.connect.from_ports(Port(port))
    try:
        return multi_conn.open_port_headers[Port(port)]
    except LookupError:
        raise ToolError(f"Port {port} is not an active Archicad connection.") from None
