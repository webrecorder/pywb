import ipaddress
import logging

from urllib3.util import parse_url

from pywb.utils.loaders import load_py_name
from pywb.warcserver.http import GuardedConnectionMixin


logger = logging.getLogger('warcserver')


# =============================================================================
class LiveUrlFilter(object):
    """Optional hook called before pywb requests a url from the live web or
    from a remote (eg. memento) archive.

    Configured with the top-level ``live_url_filter`` option, set to:

    * a ``module:function`` string, for a custom filter function. It is
      called as ``func(url, cdx)``, where ``url`` is the url about to be
      requested and ``cdx`` is the :class:`CDXObject` being loaded
      (``cdx['url']`` is the original url, ``cdx.get('is_live')`` is set for
      live web loads). It must return ``True`` if the request is allowed.
    * ``true`` or a dict of options, for the built-in
      :class:`PublicUrlFilter`.

    If the function raises an exception, the request is not allowed.
    """
    func = None

    @classmethod
    def init(cls, config):
        GuardedConnectionMixin.is_ip_blocked = None

        if config is True or isinstance(config, dict):
            cls.func = PublicUrlFilter(config if isinstance(config, dict) else {})
            GuardedConnectionMixin.is_ip_blocked = cls.func.is_ip_blocked
        elif not config:
            cls.func = None
        elif isinstance(config, str):
            cls.func = load_py_name(config)
        else:
            raise TypeError('live_url_filter must be a "module:function" string, true or a dict')

    @classmethod
    def is_allowed(cls, url, cdx=None):
        if not cls.func:
            return True

        try:
            allowed = bool(cls.func(url, cdx))
        except Exception:
            logger.exception('live_url_filter failed for: ' + str(url))
            allowed = False

        if not allowed:
            logger.warning('live_url_filter blocked: ' + str(url))

        return allowed


# =============================================================================
class PublicUrlFilter(object):
    """Built-in live url filter, only allows connections to public addresses.

    The addresses are checked when connecting to the live web
    (see :class:`pywb.warcserver.http.GuardedConnectionMixin`):
    a connection is blocked if its address is not public (private networks,
    loopback, link-local, carrier-grade NAT, reserved, multicast, ...),
    including the IPv6 forms that embed one of those IPv4 addresses, or is in
    ``blocked_networks``, unless it is in ``allowed_networks``.

    The url itself is only checked against ``blocked_domains``: its host is
    blocked if it is one of them, or a subdomain of one of them.

    Loads from remote archives are not checked: their hosts are set in the
    config.

    Connections through a proxy (eg. ``SOCKS_HOST``) are made to the proxy,
    so their addresses are not checked.
    """
    NAT64_NETWORK = ipaddress.ip_network('64:ff9b::/96')

    OPTIONS = ('blocked_domains', 'blocked_networks', 'allowed_networks')

    def __init__(self, config=None):
        config = config or {}

        unknown = set(config) - set(self.OPTIONS)
        if unknown:
            raise ValueError('Unknown live_url_filter options: ' + ', '.join(sorted(unknown)))

        self.blocked_domains = [domain.strip('.').lower()
                                for domain in self._get_list(config, 'blocked_domains')]

        self.blocked_networks = [ipaddress.ip_network(network, strict=False)
                                 for network in self._get_list(config, 'blocked_networks')]

        self.allowed_networks = [ipaddress.ip_network(network, strict=False)
                                 for network in self._get_list(config, 'allowed_networks')]

    @staticmethod
    def _get_list(config, name):
        values = config.get(name) or []
        if isinstance(values, str):
            values = [values]

        return [str(value) for value in values]

    def __call__(self, url, cdx=None):
        """Return True if ``url`` is not a live web url in a blocked domain."""
        if not self.blocked_domains or not cdx or not cdx.get('is_live'):
            return True

        host = (parse_url(url).host or '').strip('[]').rstrip('.').lower()
        return not any(host == domain or host.endswith('.' + domain)
                       for domain in self.blocked_domains)

    def is_ip_blocked(self, addr):
        """Return True if ``addr`` is not a public IP address, or is in
        ``blocked_networks``, and is not in ``allowed_networks``."""
        ip = ipaddress.ip_address(addr.split('%', 1)[0])

        # an IPv4-mapped IPv6 address connects to the IPv4 address
        if ip.version == 6 and ip.ipv4_mapped:
            return self.is_ip_blocked(str(ip.ipv4_mapped))

        if any(ip in network for network in self.allowed_networks):
            return False

        if any(ip in network for network in self.blocked_networks):
            return True

        if ip.version == 6:
            embedded = ip.sixtofour or (ip.teredo and ip.teredo[1])
            if not embedded and ip in self.NAT64_NETWORK:
                embedded = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
            if embedded and self.is_ip_blocked(str(embedded)):
                return True

        if not ip.is_global or ip.is_multicast:
            return True

        # deprecated, but still used on some private networks
        if ip.version == 6 and ip.is_site_local:
            return True

        # is_global is True for some reserved IPv6 forms that embed an IPv4
        # address, like the deprecated IPv4-compatible ::a.b.c.d or the
        # IPv4-translated ::ffff:0:a.b.c.d, the NAT64 embedded address was checked
        if ip.is_reserved and ip not in self.NAT64_NETWORK:
            return True

        return False
