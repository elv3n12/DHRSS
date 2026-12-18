"""Relayer uniquement la découverte Spotify Connect du moteur sur le LAN du lecteur."""
import contextlib
import ipaddress
import re
import select
import socket
import socketserver
import subprocess as sp
import threading
import time

from upnp import bridge_name, private_ip, require


def endpoint(address, port, interfaces):
    guest = ipaddress.IPv4Interface(address)
    private_ip(str(guest.ip))
    number = int(port, 16)
    require(guest.network.prefixlen >= 24 and 1024 < number <= 65535,
            "Invalid audio engine address.")
    for name, body in re.findall(r"^(\w+):([^\n]*(?:\n[ \t][^\n]*)*)", interfaces, re.M):
        if not name.startswith("bridge") or "member: vmenet" not in body:
            continue
        for ip in re.findall(r"\binet ([\d.]+)\s", body):
            if ipaddress.IPv4Address(ip) in guest.network and ip != str(guest.ip):
                return str(guest.ip), number
    raise ValueError("The audio engine network is unreachable.")


class Forward(socketserver.BaseRequestHandler):
    def handle(self):
        # Un port de destination fixe, aucun décodage ni journalisation des requêtes.
        try:
            with socket.create_connection(self.server.guest, 3) as guest:
                self.request.settimeout(4)
                guest.settimeout(4)
                deadline = time.monotonic() + 20
                while not self.server.done.is_set() and time.monotonic() < deadline:
                    for source in select.select([self.request, guest], [], [], 0.3)[0]:
                        data = source.recv(8192)
                        if not data:
                            return
                        dest = guest if source is self.request else self.request
                        dest.sendall(data)
        except OSError:
            return


class Pairing(socketserver.ThreadingTCPServer):
    daemon_threads = True

    def __init__(self, local, guest):
        self.network = ipaddress.ip_network(private_ip(local) + "/24", strict=False)
        self.done = threading.Event()
        self.slots = threading.BoundedSemaphore(6)
        self.guest = guest
        super().__init__((local, 0), Forward)

    def verify_request(self, request, address):
        return ipaddress.ip_address(address[0]) in self.network

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        super().process_request(request, address)

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()


@contextlib.contextmanager
def publish(local, name, address, port):
    interfaces = sp.check_output(["/sbin/ifconfig", "-a"], text=True, timeout=4)
    with Pairing(local, endpoint(address, port, interfaces)) as server:
        cmd = ["/usr/bin/dns-sd", "-R", bridge_name(name), "_spotify-connect._tcp", "local.",
               str(server.server_address[1]), "CPath=/zc", "VERSION=1.0", "Stack=SP"]
        with sp.Popen(cmd, stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL) as registration:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                yield registration
            finally:
                server.done.set()
                registration.terminate()
                server.shutdown()
                worker.join(timeout=1)
                try:
                    registration.wait(timeout=2)
                except sp.TimeoutExpired:
                    registration.kill()
