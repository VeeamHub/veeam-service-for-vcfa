# How access works

## Sign-in

VCFA and VSPC use the **same identity provider**. A tenant user who signed in to VCFA through it
already has a session at the identity provider. When VSPC sends them there, the identity provider
signs them straight back in without a prompt. VSPC then decides what the user can see.

The service does not authenticate anyone and sends nothing to VSPC. It only decides **which address**
each tenant opens, and opens it in a **new browser tab**.

Clicking **Data Protection** in the navbar opens that tab right away. Browsers only let a page open a
tab shortly after a click, so nothing opens when the page is reached by a refresh, a bookmark or the
back button. The page then still offers the **Open Veeam Service Provider Console** button.

Provider administrators who open **Data Protection** in the Provider Management UI see the **Service
configuration** page instead of the tenant page.

## Login addresses

| Setting | Used by |
| --- | --- |
| **Default address** (required) | Tenants whose company signs in to VSPC with the provider's identity provider |
| **Login address** of an organization (optional) | That organization only, when it uses its own identity provider |

An organization with no login address of its own uses the default address. Addresses must use
`https://` and must not contain a user name or password.

### Skipping the "Sign In with SSO" button

VSPC's login page asks users to click **Sign In with SSO**. To skip it, enter the identity provider's
**launch address** for the VSPC application instead of VSPC's own address: for example, the
application's **User access URL** in Microsoft Entra ID, or its embed link in Okta. The identity
provider then starts the sign-in and sends the user into VSPC.

This needs:

- VSPC to accept sign-ins started by the identity provider (IdP-initiated SAML). Test it with your
  identity provider before going live.
- A launch address that is the same for every user and contains no one-time token.

Use the same approach for companies with their own identity provider: enter their identity provider's
launch address for VSPC as their login address.

## Why a new tab and not a page inside VCFA

VCFA 9.1 sends `Content-Security-Policy: frame-src 'self'` and `X-Frame-Options: SAMEORIGIN` on every
portal page, so browsers refuse to show VSPC inside VCFA. Even where framing is allowed, most identity
providers refuse to show their sign-in pages in a frame, and many browsers block the third-party
cookies that a sign-in without a prompt needs. A new tab avoids both problems.

## Where the settings are stored

The settings are stored in VCFA as Runtime Defined Entities of the type
`urn:vcloud:type:veeam:sspVspcLogin:1.0.0`, all owned by the **System** organization:

| Entity | Holds | Readable by |
| --- | --- | --- |
| `default` | The default address | Every enabled organization |
| `org:<organization id>` | The organization's login address, or empty for the default | That organization only |
| `org:<organization id>`, disabled | The organization's login address, kept for when it is enabled again | No tenant |

Each tenant can read the default address and its own login address. It never learns which other
customers exist or which identity provider they use, and it can't change any address.

The first **Save** creates the entity type. VCFA then creates the **veeam:sspVspcLogin Entitlement**
rights bundle, which the service publishes to all tenants so their users can read the entities they
are given access to. No tenant role needs to change.

## Enabling and disabling organizations

Enabling an organization:

- gives it read access to its own entity and to `default`;
- publishes the UI plugin to it, so its users see **Data Protection** in the navbar.

Disabling an organization:

- removes its read access, keeping its own login address (marked disabled) if it has one;
- unpublishes the UI plugin from it, so its users get no navbar entry and no page.

The UI plugin is published to **no tenant** when the service is installed. Each new version of the
service registers a new copy of the plugin; `manage_service.py upgrade` publishes it to the same
organizations as before. After an upgrade done in the Provider Management UI, click **Save again** on the
**Service configuration** page (see [Upgrade](UPGRADE.md)).

## Security

| Topic | How it is handled |
| --- | --- |
| VCFA token | Never leaves VCFA. VSPC authenticates the user directly with the identity provider. |
| Where tenants are sent | Only to addresses saved by a provider administrator, stored in System-owned entities that tenants can read but not change. |
| Privacy between tenants | Each organization can read only its own login address. |
| Which company a user sees in VSPC | Decided by VSPC and the identity provider. The service does not map users to companies. |
| Users without the identity provider | Users who signed in to VCFA with a local account get VSPC's normal sign-in page. |
| Sign-out | Signing out of VCFA does not sign the user out of VSPC unless the identity provider's single sign-out is set up. |
| The VSPC tab | Opened with `noopener` and `noreferrer`: VSPC can't control the VCFA tab and doesn't learn its address. |

## What the service does not do

- **Map users to VSPC companies.** That is set up in the identity provider and VSPC. A wrong login
  address sends a company's users to an identity provider that doesn't know them, and they can't
  sign in.
- **Check access.** VSPC decides what each user can see, as it does for users who open VSPC directly.
