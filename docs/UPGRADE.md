# Upgrade

The VSPC addresses and the enabled organizations are kept in VCFA, not in the service, so they carry
over to the new version.

While the upgrade runs, the old version is uninstalled and the new one installed, so **Data
Protection** is unavailable for a few minutes. Plan it for a quiet time.

> Don't use the in-place **Upgrade** action in **Service Management**. On VCFA 9.1 it fails with
> `UserInterfacePlugin ... already exists` and can leave a resource behind that blocks every later
> install (see [Troubleshooting](TROUBLESHOOTING.md)).

## Option 1: Command line (recommended)

1. Download the new `.tar` and its `.sha256` file from the [latest release](https://github.com/VeeamHub/veeam-service-for-vcfa/releases/latest) into the
   repository folder, and [check the download](INSTALL.md#check-the-download). Pull or download
   the repository again too, for the newest script.
2. Run:
   ```bash
   python3 scripts/manage_service.py upgrade
   ```

The script:

1. uploads the new version;
2. asks for confirmation (skip it with `--yes`), then uninstalls the old version;
3. installs the new version and waits until it is **Healthy**. If that fails, it reinstalls the old
   version;
4. gives **Data Protection** back to the organizations that had it before.

The old version stays uploaded. To delete old versions afterwards:

```bash
python3 scripts/manage_service.py delete --all-inactive
```

## Option 2: VCF Automation Provider Management UI

1. Click **Service Management**, then the **Partner Services** tab. Click **Upload** and upload the
   new `.tar`, as in [Install](INSTALL.md#option-1-vcf-automation-provider-management-ui).
2. On the **Veeam Portal Helper** card, click **Actions → Uninstall**. Wait until it finishes.
3. On the card, choose the new version and click **Install**. Complete the wizard as in
   [Install](INSTALL.md#option-1-vcf-automation-provider-management-ui), and wait until the service
   is **Healthy**.
4. Refresh the browser and open **Data Protection** in the Provider Management UI. Each new version
   starts with no organization in the navbar, so enabled organizations are marked **No access yet**.
   Click **Save again** to give them **Data Protection** back.
5. Optionally, delete the old version: on the card, choose it and click **Actions → Delete**.

## Check the version

The **Service configuration** page shows the **Installed service version** under **This VCF
Automation instance**. With the command line:

```bash
python3 scripts/manage_service.py list
```
