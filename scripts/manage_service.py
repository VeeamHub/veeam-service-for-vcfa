#!/usr/bin/env python3
"""Manage the Veeam Portal Helper VCF Service on VMware Cloud Foundation Automation (VCFA) 9.1.

Does through the API what Service Management does in the VCF Automation Provider
Management UI: upload a VCF Service package (.tar), install (activate) it, and upgrade,
uninstall or delete it. The installed service then registers the UI plugin, so
the result is the same as installing through the UI.

Uses the Service Manager v2 API documented in vmware/vcf-services
(documentation/lifecycle/api.md):
  /api/extension/broadcom/service-manager/v2/vcf-services

Commands:
  list [--all]                 List the uploaded versions of Veeam Portal Helper
                               (--all: every VCF Service)
  status  [SERVICE]            Show a service's status, resources and errors
  install [TAR|URL]            Upload a service package and install it
                               (default: newest veeam-portal-helper-*.tar in the current folder,
                               then the repository root; --upload-only to skip install).
                               Accepts the EULA, package signatures and access grants
                               automatically, as the UI's Install wizard asks you to.
  upgrade [SERVICE] [TAR|URL]  Upgrade: upload the new version, uninstall the old, install the new
                               (default: as for install)
  uninstall [SERVICE]          Deactivate a service (it stays uploaded)
  delete  [SERVICE]            Uninstall if needed, then delete the service
                               (--all-inactive: delete every version that is not installed)

SERVICE is a service ID (urn:vcloud:entity:...) or a package name such as
self-service-portal.veeam.com (add --version if several versions are uploaded).
It is optional: the default is Veeam Portal Helper (self-service-portal.veeam.com).
For upgrade, the default is the name inside the
package, and the installed version is the one replaced.

Package source: the API downloads the package from a URL (https:// or oci://).
Pass a URL VCFA can reach, or pass a local .tar and the script serves it
from this machine while VCFA downloads it. See --serve-host and
--serve-cert/--serve-key.

Connection settings come from a JSON config file. The default is
manage_service.json in the current directory, then next to this script, then in
the repository root. Start from scripts/manage_service.example.json.
Command-line options and environment variables override the file:

  {
    "vcfaUrlBase": "https://vcfa.example.com",
    "username": "admin",
    "org": "System",
    "password": "...",               # or VCFA_PASSWORD, or omit to be prompted
    "apiToken": "...",               # optional: API (refresh) token instead of a password
    "apiVersion": "41.0.0-alpha",    # optional: Accept header version
    "verifySsl": true                # optional: false for self-signed VCFA certificates
  }

Only the Python 3.8+ standard library is required.
"""

import argparse
import base64
import getpass
import glob
import http.server
import json
import os
import socket
import re
import ssl
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The service and UI plugin this repository ships.
SERVICE_NAME = "self-service-portal.veeam.com"
PLUGIN_NAME = "Veeam Portal Helper"
PLUGIN_VENDOR = "Veeam Community"
CONFIG_NAME = "manage_service.json"
DEFAULT_API_VERSION = "41.0.0-alpha"
SM_BASE = "/api/extension/broadcom/service-manager/v2"
SYSTEM_ORG = "system"
POLL_SECONDS = float(os.environ.get("VCFA_POLL_SECONDS", "5"))


class VcfaError(Exception):
    """An API call failed. Carries the HTTP status and the server's message."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


# --------------------------------------------------------------------------
# API client
# --------------------------------------------------------------------------

class VcfaClient:
    def __init__(self, base_url, api_version, verify_ssl=True, verbose=False):
        self.base_url = base_url.rstrip("/")
        self.api_version = api_version
        self.verbose = verbose
        self._auth_header = {}
        self._ssl = ssl.create_default_context()
        if not verify_ssl:
            self._ssl.check_hostname = False
            self._ssl.verify_mode = ssl.CERT_NONE

    def request(self, method, path, body=None, headers=None, raw=None, content_type=None, query=None):
        """Send a request. Returns (status, response headers, parsed body)."""
        url = path if path.startswith("http") else self.base_url + path
        if query:
            url += "?" + urllib.parse.urlencode(query)
        hdrs = {"Accept": "application/json;version={}".format(self.api_version)}
        hdrs.update(self._auth_header)
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        elif raw is not None:
            data = raw
            hdrs["Content-Type"] = content_type or "application/octet-stream"
        hdrs.update(headers or {})

        if self.verbose:
            print("  > {} {}".format(method, url), file=sys.stderr)
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, context=self._ssl) as resp:
                return resp.status, resp.headers, _parse_body(resp.read())
        except urllib.error.HTTPError as err:
            payload = _parse_body(err.read())
            msg = payload.get("message") if isinstance(payload, dict) else None
            raise VcfaError("{} {} failed: HTTP {}{}".format(
                method, url, err.code, " - " + msg if msg else ""), err.code)
        except urllib.error.URLError as err:
            raise VcfaError("Could not connect to {}: {}".format(url, err.reason))

    # -- authentication ----------------------------------------------------

    def login_password(self, username, org, password):
        provider = org.lower() == SYSTEM_ORG
        path = "/cloudapi/1.0.0/sessions/provider" if provider else "/cloudapi/1.0.0/sessions"
        creds = base64.b64encode("{}@{}:{}".format(username, org, password).encode("utf-8")).decode("ascii")
        _, headers, _ = self.request("POST", path, headers={"Authorization": "Basic " + creds})
        token = headers.get("X-VMWARE-VCLOUD-ACCESS-TOKEN")
        if not token:
            raise VcfaError("Login succeeded but no access token was returned")
        self._auth_header = {"Authorization": "Bearer " + token}

    def login_api_token(self, org, api_token):
        provider = org.lower() == SYSTEM_ORG
        path = "/oauth/provider/token" if provider else "/oauth/tenant/{}/token".format(urllib.parse.quote(org))
        form = urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": api_token}).encode("ascii")
        _, _, payload = self.request("POST", path, raw=form,
                                     content_type="application/x-www-form-urlencoded",
                                     headers={"Accept": "application/json"})
        if not isinstance(payload, dict) or "access_token" not in payload:
            raise VcfaError("API token exchange did not return an access_token")
        self._auth_header = {"Authorization": "Bearer " + payload["access_token"]}

    def logout(self):
        if not self._auth_header:
            return
        try:
            self.request("DELETE", "/cloudapi/1.0.0/sessions/current")
        except VcfaError:
            pass  # Best effort; API-token sessions may not support this.
        self._auth_header = {}

    # -- Service Manager v2 ------------------------------------------------

    def list_services(self):
        services, page = [], 1
        while True:
            _, _, rs = self.request("GET", SM_BASE + "/vcf-services", query={"page": page, "pageSize": 128})
            rs = rs or {}
            services.extend(rs.get("values") or [])
            if page >= (rs.get("pageCount") or 1):
                return services
            page += 1

    def get_service(self, service_id, state=False):
        query = {"state": "true"} if state else None
        return self.request("GET", "{}/vcf-services/{}".format(SM_BASE, service_id), query=query)[2]

    def create_service(self, source):
        """Create a service from a package URL. Returns the new service.

        The docs show the service in the response body, but VCFA 9.1 returns an empty
        body; fall back to the Location headers, then to matching the source URL.
        """
        _, headers, body = self.request("POST", SM_BASE + "/vcf-services", body={"source": source})
        if isinstance(body, dict) and body.get("id"):
            return body
        for header in ("Content-Location", "Location"):
            ref = headers.get(header) or ""
            last = ref.rstrip("/").rsplit("/", 1)[-1]
            if last.startswith("urn:"):
                return self.get_service(last)
        for _ in range(12):
            matches = [s for s in self.list_services() if s.get("source") == source]
            if matches:
                return matches[-1]
            time.sleep(POLL_SECONDS)
        raise VcfaError("The service was created but could not be found by its source URL: {}".format(source))

    def patch_service(self, service_id, body):
        return self.request("PATCH", "{}/vcf-services/{}".format(SM_BASE, service_id), body=body)[2]

    def delete_service(self, service_id, force=False):
        query = {"forceDelete": "true"} if force else None
        self.request("DELETE", "{}/vcf-services/{}".format(SM_BASE, service_id), query=query)

    def inventory(self, service_id):
        return self.request("GET", "{}/vcf-services/{}/inventory".format(SM_BASE, service_id))[2] or {}

    def access_grants(self, service_id, inventory):
        return self.request("POST", "{}/vcf-services/{}/render-access-grants".format(SM_BASE, service_id),
                            body={"inventory": inventory})[2] or {}


def _parse_body(payload):
    if not payload:
        return None
    text = payload.decode("utf-8", errors="replace")
    try:
        return json.loads(text)
    except ValueError:
        return text


# --------------------------------------------------------------------------
# Serving a local package to VCFA
# --------------------------------------------------------------------------

class PackageServer:
    """Serves a single .tar file over HTTP(S) so VCFA can download it."""

    def __init__(self, path, host, port, cert=None, key=None):
        self.path = path
        self.name = urllib.parse.quote(os.path.basename(path))
        self.downloads = 0
        server = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path.split("?")[0] != "/" + server.name:
                    self.send_error(404)
                    return
                size = os.path.getsize(server.path)
                self.send_response(200)
                self.send_header("Content-Type", "application/x-tar")
                self.send_header("Content-Length", str(size))
                self.end_headers()
                with open(server.path, "rb") as fh:
                    while True:
                        chunk = fh.read(1 << 20)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                server.downloads += 1
                print("  VCFA downloaded the package from {}".format(self.client_address[0]))

            do_HEAD = do_GET

        self.httpd = http.server.ThreadingHTTPServer(("0.0.0.0", port), Handler)
        scheme = "http"
        if cert:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(cert, key)
            self.httpd.socket = ctx.wrap_socket(self.httpd.socket, server_side=True)
            scheme = "https"
        self.url = "{}://{}:{}/{}".format(scheme, host, self.httpd.server_address[1], self.name)
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self._thread.start()
        print("Serving {} at {}".format(os.path.basename(self.path), self.url))
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()


def local_address_towards(url):
    """The local IP this machine would use to reach the VCFA host."""
    host = urllib.parse.urlparse(url).hostname
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect((host, 443))
            return s.getsockname()[0]
    except OSError:
        return socket.gethostbyname(socket.gethostname())


def looks_like_package(value):
    """True for a .tar path or a package URL, as opposed to a service ID or package name."""
    return value.endswith(".tar") or value.startswith(("https://", "http://", "oci://"))


RELEASES_URL = "https://github.com/VeeamHub/veeam-service-for-vcfa/releases"
PACKAGE_GLOB = "veeam-portal-helper-*.tar"


def package_version_key(path):
    """Sort key: the version in veeam-portal-helper-<version>.tar, compared number by number."""
    version = os.path.basename(path)[len("veeam-portal-helper-"):-len(".tar")]
    return [int(part) if part.isdigit() else -1 for part in version.split(".")]


def default_package():
    """The highest-version package in the current folder, else in the repository root."""
    for folder in (os.getcwd(), ROOT):
        tars = glob.glob(os.path.join(folder, PACKAGE_GLOB))
        if tars:
            return max(tars, key=package_version_key)
    raise SystemExit("No {} found in the current folder or {}. Download it from {}, "
                     "or pass a .tar path or URL.".format(PACKAGE_GLOB, ROOT, RELEASES_URL))


def read_package_info(tar_path):
    """(name, version) from package.yml inside an imgpkg bundle .tar, or None."""
    try:
        with tarfile.open(tar_path) as outer:
            for member in outer.getmembers():
                if not member.name.endswith(".tar.gz"):
                    continue
                with tarfile.open(fileobj=outer.extractfile(member), mode="r:gz") as layer:
                    for name in ("package.yml", "./package.yml"):
                        try:
                            text = layer.extractfile(name).read().decode("utf-8")
                        except KeyError:
                            continue
                        name, version = parse_package_yml(text)
                        if name and version:
                            return name, version
    except (tarfile.TarError, OSError):
        pass
    return None


def parse_package_yml(text):
    """(refName, version) of the Carvel Package in a package.yml; either can be None."""
    for doc in re.split(r"(?m)^---\s*$", text):
        if re.search(r"(?m)^kind:\s*Package\s*$", doc):
            ref = re.search(r"(?m)^\s+refName:\s*[\"']?([^\"'\s#]+)", doc)
            ver = re.search(r"(?m)^  version:\s*[\"']?([^\"'\s#]+)", doc)
            return (ref.group(1) if ref else None), (ver.group(1) if ver else None)
    return None, None


def project_service_name():
    """The package name of the service this repository ships."""
    return SERVICE_NAME


class PackageSource:
    """Resolves a .tar path or URL into the `source` URL the API needs."""

    def __init__(self, value, args, vcfa_url):
        self.value = value or default_package()
        self.is_url = self.value.startswith(("https://", "http://", "oci://"))
        if not self.is_url:
            self.value = os.path.abspath(self.value)
            if not os.path.isfile(self.value):
                raise SystemExit("Service package not found: {}".format(self.value))
            if not self.value.endswith(".tar"):
                raise SystemExit("VCFA expects a .tar service package, not {}".format(os.path.basename(self.value)))
            self.info = read_package_info(self.value)
        elif not self.value.endswith(".tar"):
            raise SystemExit("The package URL must end in .tar: {}".format(self.value))
        self.info = getattr(self, "info", None)
        self._args = args
        self._vcfa_url = vcfa_url
        self._server = None

    def __enter__(self):
        if self.is_url:
            print("Package source: {}".format(self.value))
            return self.value
        host = self._args.serve_host or local_address_towards(self._vcfa_url)
        self._server = PackageServer(self.value, host, self._args.serve_port,
                                     self._args.serve_cert, self._args.serve_key).__enter__()
        if not self._args.serve_cert:
            print("  Note: served over plain HTTP. If VCFA requires https://, pass --serve-cert and --serve-key.")
        return self._server.url

    def __exit__(self, *exc):
        if self._server:
            self._server.__exit__(*exc)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def resolve_service(client, ident, version=None, prefer_installed=False):
    """Find a service by ID or package name. With prefer_installed, several uploaded versions resolve
    to the installed one (only one version of a service can be installed)."""
    if ident.startswith("urn:"):
        return client.get_service(ident)
    matches = [s for s in client.list_services()
               if s.get("name") == ident and (version is None or s.get("version") == version)]
    if not matches:
        raise SystemExit("No VCF Service named {}{}.".format(ident, " version " + version if version else ""))
    if len(matches) > 1 and prefer_installed:
        installed = [s for s in matches if s.get("lifecycleState") in ("active", "paused")]
        if len(installed) == 1:
            return installed[0]
    if len(matches) > 1:
        raise SystemExit("Several versions of {} are uploaded ({}). Pass --version or the service ID.".format(
            ident, ", ".join("{} [{}]".format(s.get("version"), s.get("lifecycleState")) for s in matches)))
    return matches[0]


def describe(svc):
    # Name and version stay empty until VCFA has downloaded and resolved the package.
    label = " ".join(x for x in (svc.get("name"), svc.get("version")) if x) or "new service"
    return "{} ({})".format(label, svc.get("id"))


# The Provider API answers 403 for an entity that does not exist (as well as 404).
GONE = (403, 404)


def print_state(client, service_id):
    try:
        state = (client.get_service(service_id, state=True) or {}).get("state") or {}
    except VcfaError:
        return
    for res in state.get("resources") or []:
        print("  {:<22} {:<10} {}".format(res.get("type", ""), res.get("status", ""), res.get("message", "")))
    for err in state.get("errorDetails") or []:
        print("  [{}] {}: {}".format(err.get("severity"), err.get("type"), err.get("message")))


def wait_for(client, svc, done, timeout, what, rename_ok=False, fail_on=("Unhealthy", "Unavailable")):
    """Poll a service until done(svc) is true. Fails early when the status is in fail_on."""
    deadline = time.time() + timeout
    last = None
    service_id, name = svc["id"], svc.get("name")
    while True:
        try:
            svc = client.get_service(service_id)
        except VcfaError as err:
            # During an upgrade the old version entity is removed; follow the service by name.
            if err.status in GONE and rename_ok and name:
                newer = [s for s in client.list_services() if s.get("name") == name]
                if newer:
                    svc = newer[-1]
                    service_id = svc["id"]
                    continue
            raise
        current = (svc.get("status"), svc.get("lifecycleState"), svc.get("phase"))
        if current != last:
            print("  status={} lifecycleState={}{}".format(
                current[0], current[1], " phase=" + current[2] if current[2] else ""))
            last = current
        if done(svc):
            return svc
        if svc.get("status") in fail_on:
            print_state(client, service_id)
            raise VcfaError("Service is {} while waiting for {}.".format(svc.get("status"), what))
        if time.time() > deadline:
            print_state(client, service_id)
            raise VcfaError("Timed out after {}s waiting for {}.".format(timeout, what))
        time.sleep(POLL_SECONDS)


def confirm(question, assume_yes):
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        raise SystemExit("Confirmation needed but the shell is not interactive; pass --yes.")
    return input("{} [y/N] ".format(question)).strip().lower() in ("y", "yes")


# After an upload VCFA downloads and resolves the package (status Busy, phase Resolving) before
# it can be installed. The docs say this ends at Unresolved or Ready; VCFA 9.1 reports Ready.
# Only the status counts: `phase` can keep a stale value (e.g. Configuring) after an operation ends.
READY_STATUSES = ("Ready", "Unresolved")


def ready_to_install(svc):
    return svc.get("status") in READY_STATUSES


def wait_until_ready(client, svc, timeout):
    if ready_to_install(svc):
        return svc
    print("Waiting for VCFA to finish processing the package (this can take a few minutes)...")
    return wait_for(client, svc, ready_to_install, timeout, "the package to be ready for install")


def wait_for_pending_uploads(client, timeout):
    """Uploads still resolving have no name or version yet, so they can't be matched to a package.

    Wait for them (for example an upload just started in the UI) so a second copy of the same
    package isn't uploaded. Failures of unrelated uploads are ignored here.
    """
    pending = [s for s in client.list_services() if not s.get("name") and s.get("status") == "Busy"]
    if not pending:
        return
    print("Waiting for {} upload(s) still being processed by VCFA...".format(len(pending)))
    for svc in pending:
        try:
            wait_for(client, svc, lambda s: s.get("status") != "Busy", timeout, "a pending upload")
        except VcfaError as err:
            if err.status not in GONE + (None,):
                raise


def render_grants(client, svc):
    """What the UI's Install wizard shows: the access grants the service needs.

    Installs accept them, the EULA and the package signatures automatically, without asking. They
    are printed so the output records what was accepted.
    """
    print("Rendering the access grants {} requires...".format(describe(svc)))
    grants = client.access_grants(svc["id"], client.inventory(svc["id"]))
    print(json.dumps(grants, indent=2) if grants else "  (none)")
    print("Accepting the EULA, package signatures and these access grants.")
    return grants


def activate(client, svc, grants, timeout):
    """Accept the EULA, signatures and access grants, activate, and wait until Healthy."""
    client.patch_service(svc["id"], {
        "lifecycleState": "active",
        "accepted": {"eula": True, "signatures": True, "accessGrants": grants},
    })
    print("Installing {}...".format(describe(svc)))
    return wait_for(client, svc, lambda s: s.get("status") == "Healthy", timeout, "the install to finish")


def install_service(client, svc, args):
    # Always re-check: the service may have been uploaded moments ago (by this script or the UI).
    svc = wait_until_ready(client, client.get_service(svc["id"]), args.timeout)
    grants = render_grants(client, svc)
    return activate(client, svc, grants, args.timeout)


def ensure_uploaded(client, package, args):
    """Return the uploaded, ready-to-install service for a package, uploading it if needed."""
    if package.info:
        name, version = package.info
        uploaded = [s for s in client.list_services() if s.get("name") == name and s.get("version") == version]
        if uploaded:
            print("This version is already uploaded: {} [status={}]".format(
                describe(uploaded[0]), uploaded[0].get("status")))
            return wait_until_ready(client, uploaded[0], args.timeout)
    with package as source:
        print("Uploading the service package...")
        svc = client.create_service(source)
        print("Created {}".format(describe(svc)))
        # Keep serving until VCFA has downloaded and resolved the package.
        return wait_until_ready(client, svc, args.timeout)


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------

def cmd_list(client, args):
    services = client.list_services()
    # By default only Veeam Portal Helper; --all lists every VCF Service.
    name = None if args.all else project_service_name()
    if name:
        services = [s for s in services if s.get("name") == name]
    if args.json:
        print(json.dumps(services, indent=2))
        return
    if not services:
        print("No {} found.{}".format(name or "VCF Services", " Use --all to list every VCF Service." if name else ""))
        return
    print("{:<40} {:<14} {:<12} {:<10} {}".format("NAME", "VERSION", "STATUS", "STATE", "ID"))
    for s in services:
        print("{:<40} {:<14} {:<12} {:<10} {}".format(
            s.get("name", ""), s.get("version", ""), s.get("status", ""), s.get("lifecycleState", ""), s.get("id", "")))


def cmd_status(client, args):
    svc = resolve_service(client, args.service, args.version, prefer_installed=True)
    full = client.get_service(svc["id"], state=True)
    if args.json:
        print(json.dumps(full, indent=2))
        return
    print(describe(full))
    print("  status={} lifecycleState={} phase={}".format(
        full.get("status"), full.get("lifecycleState"), full.get("phase")))
    print_state(client, svc["id"])


def installed_versions(client, name):
    return [s for s in client.list_services()
            if s.get("name") == name and s.get("lifecycleState") in ("active", "paused")]


def cmd_install(client, args):
    package = PackageSource(args.package, args, client.base_url)
    if package.info:
        name, version = package.info
        print("Package: {} {}".format(name, version))
        wait_for_pending_uploads(client, args.timeout)
        for s in installed_versions(client, name):
            if s.get("version") == version:
                print("{} is already installed.".format(describe(s)))
                return
            if not args.upload_only:
                raise SystemExit("{} is installed. Use `upgrade {} {}` to move to {}.".format(
                    describe(s), name, args.package or "<package>", version))

    svc = ensure_uploaded(client, package, args)
    if args.upload_only:
        print("Uploaded. Run `install` again, or use the UI, to install it.")
        return
    others = [s for s in installed_versions(client, svc.get("name")) if s["id"] != svc["id"]]
    if others:
        print("Another version of {} is installed ({}). The new version stays uploaded; "
              "use `upgrade` to move to it.".format(svc.get("name"), ", ".join(describe(o) for o in others)))
        return
    install_service(client, svc, args)
    print("Done. Refresh the VCFA UI to load the plugin.")


def project_plugin():
    """(name, vendor) of the UI plugin the service registers."""
    return PLUGIN_NAME, PLUGIN_VENDOR


def plugin_ids(client):
    """IDs of the uploaded copies of the service's UI plugin."""
    name, vendor = project_plugin()
    if not name:
        return []
    _, _, plugins = client.request("GET", "/cloudapi/extensions/ui/")
    plugins = plugins.get("values", []) if isinstance(plugins, dict) else plugins or []
    return [p["id"] for p in plugins if p.get("pluginName") == name and p.get("vendor") == vendor]


def plugin_tenants(client, plugin_id):
    _, _, rs = client.request("GET", "/cloudapi/extensions/ui/{}/tenants".format(plugin_id))
    rs = rs.get("values", []) if isinstance(rs, dict) else rs or []
    return [{"id": t["id"], "name": t.get("name")} for t in rs if t.get("id")]


def published_orgs(client):
    """The organizations that see the plugin now (the provider page publishes it per organization).
    Returns (plugin ids, org refs), or None when it can't be read."""
    try:
        ids = plugin_ids(client)
        orgs = {}
        for pid in ids:
            for t in plugin_tenants(client, pid):
                orgs[t["id"]] = t
        return ids, list(orgs.values())
    except VcfaError as err:
        print("Warning: could not read which organizations see the plugin ({}).".format(err), file=sys.stderr)
        return None


def restore_published(client, before):
    """Publishes the plugin of the version now installed to the organizations that had it before.

    The service declares the plugin for no tenant, and each version uploads a new plugin, so without
    this every enabled organization would lose the Data Protection navbar entry after an upgrade.
    """
    if before is None:
        print("Open the provider page and click Save again to give enabled organizations the plugin.", file=sys.stderr)
        return
    old_ids, orgs = before
    try:
        new_ids = [pid for pid in plugin_ids(client) if pid not in old_ids]
        if not new_ids:
            print("Warning: the new plugin was not found; open the provider page and click Save again.", file=sys.stderr)
            return
        for pid in new_ids:
            have = {t["id"] for t in plugin_tenants(client, pid)}
            add = [o for o in orgs if o["id"] not in have]
            if add:
                client.request("POST", "/cloudapi/extensions/ui/{}/tenants/publish".format(pid), body=add)
        print("Published the plugin to the {} organization(s) that had it before.".format(len(orgs)))
    except VcfaError as err:
        print("Warning: could not publish the plugin to the organizations that had it ({}). "
              "Open the provider page and click Save again.".format(err), file=sys.stderr)


def cmd_upgrade(client, args):
    """Move an installed service to a new package version.

    The documented in-place upgrade (PATCH `source`) does not work for this service on VCFA 9.1: the
    new version tries to create the UserInterfacePlugin again and fails with "already exists". So the
    upgrade is done with documented lifecycle calls instead: upload the new version, uninstall the old
    one, install the new one, and reinstall the old one if that fails. The plugin is unavailable
    for a few minutes while this runs.
    """
    package = PackageSource(args.package, args, client.base_url)
    if not args.package:
        print("Package: {} (newest found)".format(os.path.relpath(package.value)))
    # Default: the service the package itself names, else Veeam Portal Helper.
    service = args.service or (package.info[0] if package.info else None) or project_service_name()
    old = resolve_service(client, service, args.version, prefer_installed=True)
    if old.get("lifecycleState") not in ("active", "paused"):
        raise SystemExit("{} is not installed (lifecycleState={}). Use `install`.".format(
            describe(old), old.get("lifecycleState")))
    if package.info:
        if package.info[0] != old.get("name"):
            raise SystemExit("The package is {}, not {}.".format(package.info[0], old.get("name")))
        if package.info[1] == old.get("version"):
            raise SystemExit("{} is already at version {}. Raise the version (manifest.json or BUILD_NUMBER) "
                             "and rebuild the package.".format(describe(old), old.get("version")))
        wait_for_pending_uploads(client, args.timeout)

    new = ensure_uploaded(client, package, args)
    if new.get("name") != old.get("name"):
        raise SystemExit("The uploaded package is {}, not {}. It stays uploaded; nothing else was changed.".format(
            describe(new), old.get("name")))
    if new["id"] == old["id"]:
        raise SystemExit("VCFA returned the installed service for the new package; nothing was changed.")

    grants = render_grants(client, new)
    if not confirm("Upgrade: uninstall {} and install {}? The plugin is unavailable for a few minutes.".format(
            describe(old), describe(new)), args.yes):
        raise SystemExit("Cancelled. {} stays uploaded; nothing else was changed.".format(describe(new)))
    before = published_orgs(client)
    uninstall(client, old, args.timeout)
    try:
        new = activate(client, new, grants, args.timeout)
    except (VcfaError, KeyboardInterrupt) as err:
        print("Install of {} failed ({}). Rolling back to {}...".format(describe(new), err, describe(old)),
              file=sys.stderr)
        try:
            uninstall(client, new, args.timeout)
            old_grants = client.access_grants(old["id"], client.inventory(old["id"]))
            activate(client, old, old_grants, args.timeout)
            print("Rolled back: {} is installed again.".format(describe(old)), file=sys.stderr)
            restore_published(client, before)
        except VcfaError as rollback_err:
            print("Rollback failed: {}. Check Service Management.".format(rollback_err), file=sys.stderr)
        raise
    restore_published(client, before)
    print("Upgraded to {}. {} stays uploaded; remove it with `delete {} --version {}` if no longer needed.".format(
        describe(new), old.get("version"), old.get("name"), old.get("version")))
    print("Refresh the VCFA UI to load the new plugin version.")


def cmd_uninstall(client, args):
    svc = resolve_service(client, args.service, args.version, prefer_installed=True)
    if svc.get("lifecycleState") == "inactive":
        print("{} is not installed.".format(describe(svc)))
        return
    if not confirm("Uninstall {}? Its UI plugin is removed from VCFA.".format(describe(svc)), args.yes):
        return
    uninstall(client, svc, args.timeout)
    print("Uninstalled {}. It stays uploaded; use `delete` to remove it.".format(describe(svc)))


def uninstall(client, svc, timeout):
    """Deactivate a service and wait until its resources (the UI plugin) are removed."""
    client.patch_service(svc["id"], {"lifecycleState": "inactive"})
    print("Uninstalling {}...".format(describe(svc)))
    # An Unhealthy service is a common reason to uninstall, so only a timeout counts as failure here.
    wait_for(client, svc, lambda s: s.get("lifecycleState") == "inactive"
             and s.get("status") not in ("Busy", "Unhealthy"),
             timeout, "the uninstall to finish", fail_on=())
    # A resource left behind blocks the next install ("already exists"), so check it is gone.
    deadline = time.time() + timeout
    while True:
        resources = ((client.get_service(svc["id"], state=True) or {}).get("state") or {}).get("resources") or []
        if not resources:
            return
        if time.time() > deadline:
            print_state(client, svc["id"])
            raise VcfaError("{} is inactive but still owns {} resource(s). Delete the service to remove them."
                            .format(describe(svc), len(resources)))
        time.sleep(POLL_SECONDS)


def cmd_delete(client, args):
    if args.all_inactive:
        return delete_all_inactive(client, args)
    svc = resolve_service(client, args.service, args.version)
    if not confirm("Delete {}{}?".format(describe(svc), " (force)" if args.force else ""), args.yes):
        return
    if svc.get("lifecycleState") in ("active", "paused") and not args.force:
        uninstall(client, svc, args.timeout)
    delete_and_wait(client, svc, args.force, args.timeout)


def delete_all_inactive(client, args):
    """Deletes every uploaded version of the service that is not installed. The installed version, and
    versions VCFA is still processing (status Busy, for example an upload in progress), are kept."""
    name = args.service
    if name.startswith("urn:"):
        name = client.get_service(name).get("name")
    versions = [s for s in client.list_services() if s.get("name") == name]
    if not versions:
        raise SystemExit("No VCF Service named {}.".format(name))
    inactive = sorted((s for s in versions if s.get("lifecycleState") == "inactive" and s.get("status") != "Busy"),
                      key=lambda s: [int(p) if p.isdigit() else p for p in str(s.get("version", "")).split(".")])
    kept = [s for s in versions if s not in inactive]
    for s in kept:
        reason = "installed" if s.get("lifecycleState") in ("active", "paused") else "status {}".format(s.get("status"))
        print("Keeping {} ({}).".format(describe(s), reason))
    if not inactive:
        print("No inactive versions of {} to delete.".format(name))
        return
    print("Inactive versions of {}:".format(name))
    for s in inactive:
        print("  {}".format(describe(s)))
    if not confirm("Delete these {} version(s){}?".format(len(inactive), " (force)" if args.force else ""), args.yes):
        return
    failed = []
    for s in inactive:
        try:
            delete_and_wait(client, s, args.force, args.timeout)
        except VcfaError as err:
            print("Could not delete {}: {}".format(describe(s), err), file=sys.stderr)
            failed.append(s)
    if failed:
        raise VcfaError("{} of {} version(s) could not be deleted.".format(len(failed), len(inactive)))
    print("Deleted {} inactive version(s) of {}.".format(len(inactive), name))


def delete_and_wait(client, svc, force, timeout):
    client.delete_service(svc["id"], force=force)
    print("Deleting {}...".format(describe(svc)))
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            client.get_service(svc["id"])
        except VcfaError as err:
            # 403 can also mean "denied", so confirm through the list before reporting success.
            if err.status in GONE and not any(s.get("id") == svc["id"] for s in client.list_services()):
                print("Deleted {}.".format(describe(svc)))
                return
            if err.status not in GONE:
                raise
        time.sleep(POLL_SECONDS)
    raise VcfaError("Timed out waiting for {} to be deleted.".format(describe(svc)))


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def find_config(path):
    if path:
        if not os.path.exists(path):
            raise SystemExit("Configuration file not found: {}".format(path))
        return path
    script_dir = os.path.dirname(os.path.abspath(__file__))
    for candidate in (os.path.join(os.getcwd(), CONFIG_NAME), os.path.join(script_dir, CONFIG_NAME),
                      os.path.join(ROOT, CONFIG_NAME)):
        if os.path.exists(candidate):
            return candidate
    return None


def load_settings(args):
    config_path = find_config(args.config)
    config = {}
    if config_path:
        with open(config_path, "r", encoding="utf-8") as fh:
            config = json.load(fh)

    def pick(cli, key, env=None, default=None):
        if cli is not None:
            return cli
        if env and os.environ.get(env):
            return os.environ[env]
        return config.get(key, default)

    s = {
        "url": pick(args.url, "vcfaUrlBase", "VCFA_URL"),
        "username": pick(args.username, "username", "VCFA_USERNAME"),
        "org": pick(args.org, "org", "VCFA_ORG", "System"),
        "password": pick(None, "password", "VCFA_PASSWORD"),
        "api_token": pick(None, "apiToken", "VCFA_API_TOKEN"),
        "api_version": pick(args.api_version, "apiVersion", "VCFA_API_VERSION", DEFAULT_API_VERSION),
        "verify_ssl": False if args.insecure else bool(config.get("verifySsl", True)),
    }
    where = config_path or CONFIG_NAME
    if not s["url"]:
        raise SystemExit("No VCFA URL configured. Set vcfaUrlBase in {} or pass --url.".format(where))
    if not s["api_token"]:
        if not s["username"]:
            raise SystemExit("No username configured. Set username in {} or pass --username.".format(where))
        if not s["password"]:
            s["password"] = getpass.getpass("Password for {}@{}: ".format(s["username"], s["org"]))
    return s


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Manage the Veeam Portal Helper VCF Service on VMware Cloud Foundation Automation "
                    "(upload, install, upgrade, uninstall, delete), as Service Management does in the UI.")
    parser.add_argument("-c", "--config", help="JSON config file (default: ./%s, then the scripts folder, then the repository root)" % CONFIG_NAME)
    parser.add_argument("--url", help="VCFA base URL, e.g. https://vcfa.example.com")
    parser.add_argument("--username", help="provider administrator user name")
    parser.add_argument("--org", help="organization to log in to (default: System)")
    parser.add_argument("--api-version", help="Accept header version (default: %s)" % DEFAULT_API_VERSION)
    parser.add_argument("-k", "--insecure", action="store_true", help="skip TLS verification of the VCFA certificate")
    parser.add_argument("-v", "--verbose", action="store_true", help="print each API call")
    sub = parser.add_subparsers(dest="command", metavar="command")

    def common(p, service=True, wait=True, yes=False):
        if service:
            p.add_argument("service", nargs="?", help="service ID or package name (default: {})".format(
                project_service_name()))
            p.add_argument("--version", help="package version, when several are uploaded")
        if wait:
            p.add_argument("--timeout", type=int, default=900, help="seconds to wait (default: %(default)s)")
        if yes:
            p.add_argument("-y", "--yes", action="store_true", help="do not ask for confirmation")

    def serving(p):
        p.add_argument("--serve-host", help="address VCFA uses to reach this machine when serving a local "
                                            ".tar (default: auto-detected)")
        p.add_argument("--serve-port", type=int, default=8443, help="port for serving a local .tar (default: %(default)s)")
        p.add_argument("--serve-cert", help="TLS certificate (PEM) to serve the local .tar over HTTPS")
        p.add_argument("--serve-key", help="TLS private key (PEM) for --serve-cert")

    p = sub.add_parser("list", help="list the uploaded versions of Veeam Portal Helper (--all: every service)")
    p.add_argument("--all", action="store_true", help="list every VCF Service, not only {}".format(
        project_service_name()))
    p.add_argument("--json", action="store_true", help="print the raw API response")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("status", help="show a service's status, resources and errors")
    common(p, wait=False)
    p.add_argument("--json", action="store_true", help="print the raw API response")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("install", help="upload a service package and install it")
    p.add_argument("package", nargs="?", help="local .tar or https:// / oci:// URL (default: newest veeam-portal-helper-*.tar here, then in the repository root)")
    p.add_argument("--upload-only", action="store_true", help="upload the package but do not install it")
    common(p, service=False)
    # install asks nothing (the EULA, signatures and access grants are accepted automatically);
    # --yes is still accepted so existing command lines keep working.
    p.add_argument("-y", "--yes", action="store_true", help=argparse.SUPPRESS)
    serving(p)
    p.set_defaults(func=cmd_install)

    p = sub.add_parser("upgrade", help="upload a new version, uninstall the old one, install the new one",
                       usage="%(prog)s [options] [SERVICE] [TAR|URL]")
    common(p, service=False, yes=True)
    p.add_argument("--version", help="installed version to replace (default: the installed one)")
    # None: the default package. One: the package if it looks like one (.tar or URL), else SERVICE.
    # Two: SERVICE and package. (Two optional positionals are ambiguous to argparse.)
    p.add_argument("targets", nargs="*", metavar="[SERVICE] [TAR|URL]",
                   help="optional service ID or package name (default: the package's own name), then the "
                        "local .tar or https:// / oci:// URL of the new version (default: as for install)")
    serving(p)
    p.set_defaults(func=cmd_upgrade)

    p = sub.add_parser("uninstall", help="deactivate a service; it stays uploaded")
    common(p, yes=True)
    p.set_defaults(func=cmd_uninstall)

    p = sub.add_parser("delete", help="uninstall if needed, then delete a service")
    common(p, yes=True)
    p.add_argument("--force", action="store_true", help="force delete (skips graceful cleanup)")
    p.add_argument("--all-inactive", action="store_true",
                   help="delete every uploaded version of the service that is not installed; "
                        "the installed version is kept")
    p.set_defaults(func=cmd_delete)

    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        sys.exit(1)
    if args.command == "upgrade":
        if len(args.targets) > 2:
            parser.error("upgrade takes at most two arguments: [SERVICE] [TAR|URL]")
        if len(args.targets) == 1 and not looks_like_package(args.targets[0]):
            args.service, args.package = args.targets[0], None
        else:
            args.service, args.package = ([None, None] + args.targets)[-2:]
    elif hasattr(args, "service") and not args.service:
        args.service = project_service_name()
    if getattr(args, "all_inactive", False) and args.version:
        parser.error("--all-inactive deletes every inactive version; leave out --version")
    if getattr(args, "serve_cert", None) and not args.serve_key:
        parser.error("--serve-cert requires --serve-key")
    return args


def main(argv=None):
    args = parse_args(argv)
    settings = load_settings(args)
    client = VcfaClient(settings["url"], settings["api_version"], settings["verify_ssl"], args.verbose)
    try:
        if settings["api_token"]:
            print("Logging in to {} with an API token for {}".format(settings["url"], settings["org"]), file=sys.stderr)
            client.login_api_token(settings["org"], settings["api_token"])
        else:
            print("Logging in to {} as {}@{}".format(settings["url"], settings["username"], settings["org"]),
                  file=sys.stderr)
            client.login_password(settings["username"], settings["org"], settings["password"])
        args.func(client, args)
    except VcfaError as err:
        print("Error: {}".format(err), file=sys.stderr)
        if err.status == 401:
            print("Check the credentials. Service Management requires a provider (System) administrator.",
                  file=sys.stderr)
        elif err.status == 406:
            print("The server rejected the API version; try --api-version (e.g. 9.1.0).", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        sys.exit(130)
    finally:
        client.logout()


if __name__ == "__main__":
    main()
