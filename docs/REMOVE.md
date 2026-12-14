# Remove

Removing the service takes up to three steps. Do them in this order: step 1 needs the service to
still be installed.

## 1. Remove the settings

The VSPC addresses are saved in VCFA and stay there after the service is uninstalled. To delete them:

1. In the VCF Automation Provider Management UI, open **Data Protection**.
2. Under **Remove settings**, click **Remove all settings**, then **Remove**.

This deletes the default address and every organization's login address, and disables the service for
every organization. It can't be undone.

Skip this step if you plan to install the service again and want to keep the settings.

## 2. Uninstall and delete the service

### VCF Automation Provider Management UI

These steps follow Broadcom's [Install a VCF Service or a Partner Service](https://techdocs.broadcom.com/us/en/vmware-cis/vcf/vcf-service-administration-and-development/9-1/using-solution-add-ons/deploy-an-instance-of-a-solution-add-on.html).

1. Click **Service Management**, then the **Partner Services** tab.
2. On the **Veeam Portal Helper** card, click **Actions → Uninstall** and wait until it finishes.
3. Click **Actions → Delete**.
4. Repeat **Delete** for any other uploaded version of the service.

### Command line

```bash
python3 scripts/manage_service.py delete --yes
```

This uninstalls the installed version, then deletes it. Then delete the other uploaded versions:

```bash
python3 scripts/manage_service.py delete --all-inactive --yes
```

Refresh the browser: **Data Protection** is gone from the navbar.

## 3. Remove the entity type (optional)

The first **Save** created an entity type, `urn:vcloud:type:veeam:sspVspcLogin:1.0.0`, and VCFA created
a rights bundle for it, **veeam:sspVspcLogin Entitlement**. They hold no data once step 1 is done, and
a later install reuses them. To remove them as well, as a provider administrator:

1. Delete the type through the VCFA API. It must have no entities left, so do step 1 first.
   ```
   DELETE /cloudapi/1.0.0/entityTypes/urn:vcloud:type:veeam:sspVspcLogin:1.0.0
   ```
2. In the Provider Management UI, go to **Administration → Rights Bundles**. If **veeam:sspVspcLogin
   Entitlement** is still listed, delete it.
