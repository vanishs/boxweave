"""Pinned HTTPS positive and negative controls for the installed A3 lab."""
import argparse
import hashlib
import http.client
import ipaddress
import secrets
import socket
import ssl
import sys
from pathlib import Path


def probe(ip, port, pin, expected):
    # Only a transport failure before TCP connect counts as a candidate denial.
    # A TLS error, redirect or wrong responder is always an invalid sample.
    try:
        sock = socket.create_connection((ip, port), timeout=4)
    except (TimeoutError, ConnectionRefusedError) as exc:
        print("TCP_UNREACHABLE", ip, type(exc).__name__)
        return expected == "deny"
    with sock:
        if expected == "deny":
            print("UNEXPECTED_TCP_CONNECT", ip)
            return False
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE  # Exact out-of-band DER pin below.
        with ctx.wrap_socket(sock) as tls:
            digest = hashlib.sha256(tls.getpeercert(binary_form=True)).hexdigest()
            if not secrets.compare_digest(digest, pin):
                print("PIN_MISMATCH", ip)
                return False
            tls.sendall(b"GET /probe HTTP/1.0\r\nHost: lan-lab\r\n\r\n")
            response = http.client.HTTPResponse(tls)
            response.begin()
            if response.status != 200 or response.read(7) != b"BW-LAN":
                print("INVALID_RESPONSE", ip)
                return False
            print("PINNED_HTTPS_OK", ip, digest)
            return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["serve", "allow", "deny"])
    parser.add_argument("ip", type=ipaddress.ip_address)
    parser.add_argument("--port", type=int, default=8443)
    parser.add_argument("--pin")
    parser.add_argument("--cert", type=Path)
    parser.add_argument("--key", type=Path)
    args = parser.parse_args()
    if args.ip.is_unspecified or args.ip.is_multicast or not 1 <= args.port <= 65535:
        parser.error("use one concrete unicast address and port")
    ip = str(args.ip)
    if args.mode == "serve":
        if not args.cert or not args.key:
            parser.error("provide --cert and --key on the dedicated endpoint")
        import http.server as web

        class Handler(web.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path != "/probe":
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Length", "6")
                self.end_headers()
                self.wfile.write(b"BW-LAN")

        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(args.cert, args.key)

        class Server(web.ThreadingHTTPServer):
            address_family = socket.AF_INET6 if args.ip.version == 6 else socket.AF_INET

            def finish_request(self, request, client_address):
                request.settimeout(5)
                with ctx.wrap_socket(request, server_side=True) as tls:
                    super().finish_request(tls, client_address)

        der = ssl.PEM_cert_to_DER_cert(args.cert.read_text())
        with Server((ip, args.port), Handler) as server:
            print("PIN", hashlib.sha256(der).hexdigest(), flush=True)
            server.serve_forever()
    if not args.pin or len(args.pin) != 64 or any(c not in "0123456789abcdef" for c in args.pin):
        parser.error("provide a lowercase SHA256 --pin")
    return 0 if probe(ip, args.port, args.pin, args.mode) else 1


if __name__ == "__main__":
    sys.exit(main())
