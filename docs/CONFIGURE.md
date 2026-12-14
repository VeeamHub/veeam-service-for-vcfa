# Configure and use

## Provider: Service configuration

As a provider administrator, open the **VCF Automation Provider Management UI** and click **Data
Protection** in the navbar. The **Service configuration** page opens.

### 1. Set the default address

Enter the **Default address** and click **Save**. Tenants whose company signs in to VSPC through your
identity provider open this address.

The address can be:

- your **VSPC address**, for example `https://vspc.example.com`. Users then click **Sign In with SSO**
  on the VSPC login page; or
- your **identity provider's launch address for VSPC**, which signs users in to VSPC without that
  extra click. See [Skipping the "Sign In with SSO" button](ACCESS-CONTROL.md#skipping-the-sign-in-with-sso-button).

Addresses must start with `https://` and must not contain a user name or password.

#### Finding the launch address in Microsoft Entra ID

1. In the Entra admin center, open **Enterprise applications** and select your VSPC application.
2. Open **Properties** and copy **User access URL**.

The application must allow sign-ins started by the identity provider (IdP-initiated SAML). Test the
address in a private browser window before you save it.

### 2. Set addresses for organizations with their own identity provider (optional)

The **Organizations** table lists every tenant organization. If an organization's company signs in to
VSPC through **its own** identity provider, enter that identity provider's address for VSPC under
**Login address**, then click **Save**. Leave it empty to use the default address.

### 3. Enable organizations

Every organization starts **disabled**: its users have no **Data Protection** entry and can't open VSPC
from VCFA.

- Turn on the **Service** switch of an organization to enable it.
- Click **Enable all** or **Disable all** to change every organization at once (you are asked to
  confirm).

Switches take effect **right away**; you don't need to click **Save**. Tenant users may need to
refresh their browser to see the navbar change.

### Status at the top of the page

| Shown | Meaning |
| --- | --- |
| **Organizations configured** | Enabled organizations that can open VSPC |
| **Organizations not configured** | Enabled organizations that can't open VSPC yet |
| **Organizations disabled** | Organizations without the service |
| **No access yet** (next to an organization) | Enabled, but the organization can't read its address or has no navbar entry. Click **Save again** to fix it. |
| **Still in navbar** (next to an organization) | Disabled, but its users still see **Data Protection**. Click **Save again** to hide it. |

### New organizations

A new organization starts disabled. Enable it with its **Service** switch.

### Several administrators

If another administrator changes the settings after you opened the page, **Save** refuses to
overwrite them. Reload the page and make your change again.

## Tenant users

Tenant users of an enabled organization see **Data Protection** in the VCFA navbar (also under
**Manage & Govern**).

- Clicking it opens VSPC in a **new browser tab**. If they are signed in to VCFA through the shared
  identity provider, they are signed in to VSPC without a prompt.
- The **Data Protection** page stays open in VCFA with an **Open Veeam Service Provider Console**
  button, in case the browser blocked the new tab or the user wants to open VSPC again.
- Users who signed in to VCFA with a local account see the normal VSPC sign-in page.
- Signing out of VCFA does not sign the user out of VSPC unless the identity provider's single
  sign-out is set up.

If the page says **This service has not been set up for your organization yet**, the provider has
not saved a default address, or the organization is disabled.
