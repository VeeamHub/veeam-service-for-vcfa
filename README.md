# Veeam Portal Helper

Veeam Portal Helper is a service for **VMware Cloud Foundation Automation (VCFA) 9.1** that gives
tenants one-click access to the **Veeam Service Provider Console (VSPC)**.

- Tenant users click **Data Protection** in the VCFA navbar. VSPC opens in a new browser tab, and
  they are signed in through the identity provider that VCFA and VSPC share.
- Provider administrators choose which organizations get the service and which VSPC address each
  one opens, on a **Service configuration** page in the VCF Automation Provider Management UI.
- Organizations start **disabled**. A disabled organization has no **Data Protection** entry in its
  navbar.

The service only decides which address each tenant opens. It never sees passwords or tokens: VSPC
and the identity provider sign the user in, and VSPC decides what each user can see.

## 🚀 Quick start

1. [Install](docs/INSTALL.md) the `.tar` in the VCF Automation Provider Management UI: **Service
   Management → Partner Services → Upload**, then **Install** on the service card.
2. In the Provider Management UI, open **Data Protection**, enter the **Default address** (your VSPC
   address, or your identity provider's launch address for VSPC) and click **Save**.
3. Turn on the **Service** switch for each organization that should have access, or click **Enable
   all**.

See [Configure and use](docs/CONFIGURE.md) for the details.

## 📦 Download

Download the service package and its SHA-256 file from the [latest release](https://github.com/VeeamHub/veeam-service-for-vcfa/releases/latest). Older
versions are under [Releases](https://github.com/VeeamHub/veeam-service-for-vcfa/releases).

| Version | Files | VCFA |
| --- | --- | --- |
| 0.1.0.0.38 | [veeam-portal-helper-0.1.0.0.38.tar](https://github.com/VeeamHub/veeam-service-for-vcfa/releases/download/v0.1.0.0.38/veeam-portal-helper-0.1.0.0.38.tar), [veeam-portal-helper-0.1.0.0.38.tar.sha256](https://github.com/VeeamHub/veeam-service-for-vcfa/releases/download/v0.1.0.0.38/veeam-portal-helper-0.1.0.0.38.tar.sha256) | 9.1 |

Check the download before you install it: see [Install](docs/INSTALL.md#check-the-download).

## 📗 Documentation

| Guide | Covers |
| --- | --- |
| [Install](docs/INSTALL.md) | Requirements, and installing the service from the VCFA UI or the command line |
| [Configure and use](docs/CONFIGURE.md) | Setting VSPC addresses, enabling organizations, and what tenants see |
| [Upgrade](docs/UPGRADE.md) | Moving to a new version of the service |
| [Remove](docs/REMOVE.md) | Uninstalling the service and cleaning up its settings |
| [Command line](docs/COMMAND-LINE.md) | Reference for `scripts/manage_service.py` |
| [How access works](docs/ACCESS-CONTROL.md) | Sign-in flow, where settings are stored, security |
| [Troubleshooting](docs/TROUBLESHOOTING.md) | Known problems and fixes |

## ✍ Contributions

We welcome contributions from the community! We encourage you to create [issues](https://github.com/VeeamHub/veeam-service-for-vcfa/issues/new/choose) for Bugs & Feature Requests and submit Pull Requests. For more detailed information, refer to our [Contributing Guide](CONTRIBUTING.md).

## 🤝🏾 License

* [MIT License](LICENSE)

## 🤔 Questions

If you have any questions or something is unclear, please don't hesitate to [create an issue](https://github.com/VeeamHub/veeam-service-for-vcfa/issues/new/choose) and let us know!
