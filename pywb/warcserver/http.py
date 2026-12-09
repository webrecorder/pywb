import logging
import socket

import requests
import http.client
from requests.adapters import DEFAULT_POOLBLOCK, HTTPAdapter
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.exceptions import HTTPError
from urllib3.poolmanager import PoolManager
from urllib3.util.connection import allowed_gai_family
from urllib3.util.retry import Retry

http.client._MAXHEADERS = 10000
http.client._MAXLINE = 131072


logger = logging.getLogger('warcserver')


# =============================================================================
class BlockedConnectionError(HTTPError):
    """Raised when a guarded connection is made to a blocked address.

    Not a connection error, so urllib3 does not retry it.
    """


# =============================================================================
def resolve(host, port):
    """Return the addresses ``host`` resolves to, as urllib3 resolves it to connect."""
    addr_infos = socket.getaddrinfo(host.strip('[]'), port, allowed_gai_family(), socket.SOCK_STREAM)
    return [addr_info[4][0] for addr_info in addr_infos]


# =============================================================================
class GuardedConnectionMixin(object):
    """Checks the addresses of a connection, before anything is sent.

    The host is resolved and its addresses checked before connecting. The
    address connected to is checked again, as the host may resolve to a
    different address when connecting (DNS rebinding).
    """

    # set by LiveUrlFilter.init(), ``is_ip_blocked(addr)`` returns True if
    # the connection to ``addr`` is not allowed
    is_ip_blocked = None

    def _new_conn(self):
        is_ip_blocked = GuardedConnectionMixin.is_ip_blocked
        if not is_ip_blocked:
            return super(GuardedConnectionMixin, self)._new_conn()

        # the host as urllib3 resolves it, with any trailing dot
        host = getattr(self, '_dns_host', self.host)
        try:
            addrs = resolve(host, self.port)
        except (OSError, UnicodeError):
            # not resolved, urllib3 raises the error when connecting
            addrs = []

        for addr in addrs:
            if is_ip_blocked(addr):
                self._blocked(addr)

        sock = super(GuardedConnectionMixin, self)._new_conn()

        addr = sock.getpeername()[0]
        if is_ip_blocked(addr):
            sock.close()
            self._blocked(addr)

        return sock

    def _blocked(self, addr):
        logger.warning('live_url_filter blocked: connection to %s:%s at %s',
                       self.host, self.port, addr)
        raise BlockedConnectionError('Blocked by live_url_filter')


class GuardedHTTPConnection(GuardedConnectionMixin, HTTPConnection):
    pass


class GuardedHTTPSConnection(GuardedConnectionMixin, HTTPSConnection):
    pass


class GuardedHTTPConnectionPool(HTTPConnectionPool):
    ConnectionCls = GuardedHTTPConnection


class GuardedHTTPSConnectionPool(HTTPSConnectionPool):
    ConnectionCls = GuardedHTTPSConnection


# =============================================================================
class PywbHttpAdapter(HTTPAdapter):
    """This adaptor exists exists to restore the default behavior
    of urllib3 < 1.25.x, which was to not verify ssl certs,
    until a better solution is found

    With ``guarded=True``, direct connections are checked by
    :class:`GuardedConnectionMixin`. Connections through a proxy are not, as
    they are made to the proxy.
    """

    def __init__(self, cert_reqs='CERT_NONE', ca_cert_dir=None, guarded=False, **init_kwargs):
        self.cert_reqs = cert_reqs
        self.ca_cert_dir = ca_cert_dir
        self.guarded = guarded
        return super(PywbHttpAdapter, self).__init__(**init_kwargs)

    def init_poolmanager(
        self, connections, maxsize, block=DEFAULT_POOLBLOCK, **pool_kwargs
    ):
        self._pool_connections = connections
        self._pool_maxsize = maxsize
        self._pool_block = block
        self.poolmanager = PoolManager(
            num_pools=connections,
            maxsize=maxsize,
            block=block,
            strict=True,
            cert_reqs=self.cert_reqs,
            ca_cert_dir=self.ca_cert_dir,
            **pool_kwargs
        )

        if self.guarded:
            self.poolmanager.pool_classes_by_scheme = {
                'http': GuardedHTTPConnectionPool,
                'https': GuardedHTTPSConnectionPool,
            }

    def proxy_manager_for(self, proxy, **proxy_kwargs):
        proxy_kwargs['cert_reqs'] = self.cert_reqs
        proxy_kwargs['ca_cert_dir'] = self.ca_cert_dir
        return super(PywbHttpAdapter, self).proxy_manager_for(proxy, **proxy_kwargs)


# =============================================================================
class DefaultAdapters(object):
    live_adapter = PywbHttpAdapter(max_retries=Retry(3), guarded=True)
    remote_adapter = PywbHttpAdapter(max_retries=Retry(3))

    # default timeout (seconds) to connect and between reads
    timeout = 30


requests.packages.urllib3.disable_warnings()

