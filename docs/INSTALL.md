# Install

## Requirements

| Requirement | Details |
| --- | --- |
| VCFA | **9.1**. Later releases (9.1.1 and up) change the UI framework that plugins use and are not supported yet. |
| VCFA account | A provider (**System** organization) administrator |
| VSPC | Reachable from tenant users' browsers over `https://` |
| Single sign-on | VCFA and VSPC use the **same identity provider**, and VSPC companies are mapped to identity provider users or groups. See [How access works](ACCESS-CONTROL.md). |
| Command-line install only | Python 3.8 or later on a machine that VCFA can connect back to (see [Command line](COMMAND-LINE.md#how-vcfa-gets-the-package)) |

The service package is **not signed**, so VCFA shows it as unsigned during the install.

## Check the download

Download the `.tar` and its `.sha256` file from the [latest release](https://github.com/VeeamHub/veeam-service-for-vcfa/releases/latest) into the same
folder.
Then run this in that folder.

macOS and Linux:

```bash
shasum -a 256 -c veeam-portal-helper-0.1.0.0.38.tar.sha256
```

The output ends with `OK`.

Windows (PowerShell):

```powershell
(Get-FileHash .\veeam-portal-helper-0.1.0.0.38.tar -Algorithm SHA256).Hash -eq (Get-Content .\veeam-portal-helper-0.1.0.0.38.tar.sha256).Split(' ')[0]
```

The output is `True`. If it isn't, download the file again.

## Option 1: VCF Automation Provider Management UI

These steps follow Broadcom's [Upload a Partner Service](https://techdocs.broadcom.com/us/en/vmware-cis/vcf/vcf-service-administration-and-development/9-1/using-solution-add-ons/upload-a-solution-add-on.html) and
[Install a VCF Service or a Partner Service](https://techdocs.broadcom.com/us/en/vmware-cis/vcf/vcf-service-administration-and-development/9-1/using-solution-add-ons/deploy-an-instance-of-a-solution-add-on.html).

1. Download the newest `.tar` and its `.sha256` file, and [check the download](#check-the-download).
2. Sign in to the **VCF Automation Provider Management UI** (`https://<vcfa-address>/provider`) as a
   provider administrator.
3. In the left navigation pane, click **Service Management**, then the **Partner Services** tab.
4. Click **Upload**, select the `.tar` file and click **Upload**. When the upload finishes, click
   **Finish**.
5. On the **Veeam Portal Helper** card, click **Install**. If several versions are uploaded, choose
   the version first.
6. Follow the install wizard: accept the certificates or the unsigned package if asked, choose the
   deployment scope, keep the default service properties, review the resources and permissions, and
   click **Submit**.
7. Wait until the service is **Healthy**, then refresh the browser.

## Option 2: Command line

[scripts/manage_service.py](../scripts/manage_service.py) does the same through the VCFA API. It
accepts the license agreement, the unsigned package and the access grants for you, and waits until
the service is **Healthy**.

1. Download or clone this repository.
2. Download the `.tar` and its `.sha256` file from the [latest release](https://github.com/VeeamHub/veeam-service-for-vcfa/releases/latest) into the
   repository folder, and [check the download](#check-the-download).
3. Create the settings file and enter your VCFA address and user name:
   ```bash
   cp scripts/manage_service.example.json scripts/manage_service.json
   ```
4. Install the package:
   ```bash
   python3 scripts/manage_service.py install
   ```
   With no file named, the script installs the highest-version `veeam-portal-helper-*.tar` in the
   current folder, or else in the repository folder.
   The script asks for the password unless `manage_service.json` or `VCFA_PASSWORD` provides one.
   Add `-k` if VCFA uses a self-signed certificate.

See [Command line](COMMAND-LINE.md) for every option.

## After the install

The service is installed, but **no tenant has access yet**: every organization starts disabled.

1. Refresh the browser. In the **Provider Management UI**, **Data Protection** appears in the navbar.
2. Open it and follow [Configure and use](CONFIGURE.md) to set the VSPC address and enable
   organizations.
