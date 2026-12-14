# Troubleshooting

## A tenant doesn't see Data Protection

1. On the provider's **Service configuration** page, check that the organization's **Service** switch
   is on.
2. If the organization is marked **No access yet**, click **Save again**.
3. Ask the user to refresh the browser.

After an upgrade done in the Provider Management UI, every enabled organization is marked **No access yet**
until you click **Save again** (see [Upgrade](UPGRADE.md)).

## A disabled tenant still sees Data Protection

The organization is marked **Still in navbar**. Click **Save again**, then ask the user to refresh the
browser.

## "This service has not been set up for your organization yet"

The organization is disabled, or no default address has been saved. Enable the organization and save
a default address on the **Service configuration** page.

## VSPC opens but asks the user to sign in

- The user signed in to VCFA with a local account, not through the identity provider. VSPC shows its
  normal sign-in page.
- The address is VSPC's own address: users click **Sign In with SSO**. To skip it, use the identity
  provider's launch address (see [How access works](ACCESS-CONTROL.md#skipping-the-sign-in-with-sso-button)).
- The organization's company uses its own identity provider, but has no **Login address** of its own.

## Clicking Data Protection doesn't open a new tab

The browser blocked the tab, or the page was reached without a click (refresh, bookmark, back
button). Click **Open Veeam Service Provider Console** on the page. Allowing pop-ups for the VCFA
address stops the browser from blocking it.

## Install fails: `UserInterfacePlugin ... already exists`

### Symptom

Installing the service, from Service Management or with `manage_service.py install`,
fails with an error like this:

```
1 Installation error(s); Details: [Failed to submit resources: failed to validate create for
services.vcfa.broadcom.com/v2/UserInterfacePlugin/prelude/57cf45f3-2920-5304-86a9-47bb47f2ac95:
userinterfaceplugins.services.vcfa.broadcom.com "57cf45f3-2920-5304-86a9-47bb47f2ac95" already exists]
```

The service then shows as **Unhealthy**. "Veeam Portal Helper" may still be listed under
**Customize Portal** even though no installed service owns it.

### Cause

The service package creates one Kubernetes resource, a `UserInterfacePlugin` in the `prelude`
namespace. VCFA names it with a fixed ID derived from the package, so **every version of the
package uses the same resource name**. The error message gives it (`57cf45f3-2920-5304-86a9-47bb47f2ac95`
in the example above; yours will differ).

If a service is removed without cleaning that resource up, it is left behind with no owner. Every
later install then tries to create it again and fails. On VCFA 9.1 this has happened after:

- an in-place upgrade (the **Upgrade** action, or PATCH `source` in the Service Manager API) that
  failed partway;
- uninstalling and deleting the service after that failure.

Upgrade as described in [Upgrade](UPGRADE.md) instead: uninstall the old version, then install the new
one. `manage_service.py upgrade` does this.

### Fix

Delete the orphaned resource on the VCFA appliance.

> **Before you start:** take a snapshot of the VCFA appliance VM (all nodes in a cluster). You
> need SSH access to the appliance and root through `sudo`. If you don't have that, open a
> Broadcom support case with the error above. Broadcom KB 458325 describes a similar cleanup.

#### 1. Get a shell with kubectl

```bash
ssh vmware-system-user@<vcfa-appliance-fqdn>
```

```bash
sudo -i
```

```bash
kubectl get nodes
```

If kubectl reports that it has no configuration, set this and try again:

```bash
export KUBECONFIG=/etc/kubernetes/admin.conf
```

On a cluster, any one node is enough.

#### 2. Inspect the resource

Take the resource name from the error message. It is the same for every version of this package.

```bash
kubectl get userinterfaceplugins.services.vcfa.broadcom.com -n prelude
```

```bash
kubectl get userinterfaceplugins.services.vcfa.broadcom.com <name> -n prelude -o yaml
```

Check that:

- `spec` references the `veeam-self-service-portal-ui` image, so the resource belongs to this plugin;
- the labels (`services.vcfa.broadcom.com/name: veeam-self-service-portal`, `kapp.k14s.io/app`) match;
- `metadata.finalizers` is noted. With a normal delete, the finalizer lets the controller
  unregister the UI plugin.

Make sure no kapp App still owns it:

```bash
kubectl get apps.kappctrl.k14s.io -A | grep -i veeam-self-service-portal
```

If an App for `veeam-self-service-portal` is listed, **stop**. The service is not fully removed, and the
App would recreate the resource. Uninstall and delete the service first (step 5), then check again.

#### 3. Delete the resource

```bash
kubectl delete userinterfaceplugins.services.vcfa.broadcom.com <name> -n prelude --wait=true --timeout=120s
```

**Only if the delete hangs** past the timeout, remove its finalizers. This skips the controller's
cleanup, so also do step 4.

```bash
kubectl patch userinterfaceplugins.services.vcfa.broadcom.com <name> -n prelude --type=merge -p '{"metadata":{"finalizers":null}}'
```

Confirm it is gone:

```bash
kubectl get userinterfaceplugins.services.vcfa.broadcom.com -n prelude
```

#### 4. Check the UI plugin registration

In the Provider Management UI, open **Customize Portal**, or call `GET /cloudapi/extensions/ui`.
"Veeam Portal Helper" should no longer be listed. If it is, delete it there, or call
`DELETE /cloudapi/extensions/ui/<plugin id>`.

#### 5. Remove the failed service and reinstall

From this repository's folder:

```bash
python3 scripts/manage_service.py delete --yes
```

```bash
python3 scripts/manage_service.py install
```

Or, in **Service Management → Partner Services**, delete the failed service, then upload and install the `.tar` again.

The install should reach **Healthy**, and the plugin appears after a browser refresh.
