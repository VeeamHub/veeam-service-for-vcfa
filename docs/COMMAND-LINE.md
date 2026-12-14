# Command line: `manage_service.py`

[scripts/manage_service.py](../scripts/manage_service.py) does through the VCFA API what **Service
Management** does in the VCF Automation Provider Management UI. It uses the Service Manager v2 API
(`/api/extension/broadcom/service-manager/v2/vcf-services`), documented in
[vmware/vcf-services](https://github.com/vmware/vcf-services/blob/main/documentation/lifecycle/api.md).

It needs only **Python 3.8 or later**, with no extra packages.

## Settings

```bash
cp scripts/manage_service.example.json scripts/manage_service.json
```

```json
{
  "vcfaUrlBase": "https://vcfa.example.com",
  "username": "administrator",
  "org": "System",
  "password": "",
  "apiVersion": "9.1.0",
  "verifySsl": true
}
```

| Setting | Meaning |
| --- | --- |
| `vcfaUrlBase` | VCFA address |
| `username`, `org` | A provider administrator; `org` is `System` |
| `password` | Optional. Leave it empty to be prompted. |
| `apiToken` | Optional: a VCFA API token instead of a password |
| `apiVersion` | API version sent in the `Accept` header |
| `verifySsl` | `false` for a self-signed VCFA certificate |

The script looks for `manage_service.json` in the current folder, then in `scripts/`, then in the
repository root. Use `-c` to choose another file. `manage_service.json` is ignored by git because it
can contain credentials.

These override the file:

- the options `--url`, `--username`, `--org` and `--api-version`;
- the environment variables `VCFA_URL`, `VCFA_USERNAME`, `VCFA_ORG`, `VCFA_PASSWORD`,
  `VCFA_API_TOKEN` and `VCFA_API_VERSION`.

`-k` skips VCFA certificate checks; `-v` prints each API call.

## Commands

| Command | What it does |
| --- | --- |
| `list [--all] [--json]` | Lists the uploaded versions of Veeam Portal Helper: version, status and state. `--all` lists every VCF service. |
| `status [SERVICE] [--json]` | Shows the installed version's status, resources and errors. |
| `install [TAR\|URL] [--upload-only]` | Uploads the package and installs it, accepting the license agreement, the unsigned package and the access grants. Waits until the service is **Healthy**. With no argument it uses the highest-version `veeam-portal-helper-*.tar` in the current folder, or else in the repository folder. Download packages from [Releases](https://github.com/VeeamHub/veeam-service-for-vcfa/releases). |
| `upgrade [SERVICE] [TAR\|URL] [--yes]` | Uploads the new version, uninstalls the old one and installs the new one; reinstalls the old one if that fails. Then gives **Data Protection** back to the organizations that had it. Asks before uninstalling unless `--yes`. See [Upgrade](UPGRADE.md). |
| `uninstall [SERVICE] [--yes]` | Uninstalls the service. It stays uploaded. |
| `delete [SERVICE] [--force] [--yes]` | Deletes an uploaded version, uninstalling it first if needed. |
| `delete --all-inactive [--yes]` | Deletes every uploaded version that is not installed. |

`SERVICE` is optional. The default is Veeam Portal Helper (`self-service-portal.veeam.com`). You can
also pass a service ID. If several versions are uploaded, `status`, `uninstall` and `upgrade` act on
the installed one, and `delete` asks you to choose one with `--version`.

`install` reads the name and version inside the `.tar`. If that version is already installed it does
nothing; if it is already uploaded it installs that copy; if another version is installed it tells
you to use `upgrade`.

## How VCFA gets the package

The VCFA API downloads the package from a URL; it has no file upload. You can pass:

- an `https://` or `oci://` URL that VCFA can reach; or
- a local `.tar`, the default. The script then serves the file from your machine until VCFA has
  downloaded it, by default over HTTP on port **8443**, at the address your machine uses to reach
  VCFA. **VCFA must be able to connect to that address and port**, so allow it through your
  firewall.

| Option | Use |
| --- | --- |
| `--serve-host`, `--serve-port` | The address and port VCFA connects to |
| `--serve-cert`, `--serve-key` | Serve the file over HTTPS with this certificate and key (PEM). Optional: VCFA 9.1 accepts `http://`. |

## Examples

```bash
python3 scripts/manage_service.py install
```

```bash
python3 scripts/manage_service.py status
```

```bash
python3 scripts/manage_service.py upgrade --yes
```

Install a specific package, served from this machine's address `192.0.2.10` (put the package's
version in place of `x.x.x.x.x`):

```bash
python3 scripts/manage_service.py install veeam-portal-helper-x.x.x.x.x.tar --serve-host 192.0.2.10
```
