---
title: Encryption and key management in Azure
url: https://learn.microsoft.com/azure/cloud-adoption-framework/ready/landing-zone/design-area/encryption-and-keys
ms_date: 12/18/2025
snapshot: B
commit: 0b1ab7ca7
---

# Encryption and key management in Azure

Encryption is a vital step toward ensuring data privacy, compliance, and data residency in Microsoft Azure. It's also one of the most important security concerns of many enterprises. This section covers design considerations and recommendations for encryption and key management.

## Design considerations

- Set subscription and scale limits as they apply to Azure Key Vault.

   Key Vault has transaction limits for keys and secrets. To throttle transactions per vault for a certain period of time, see Azure limits.

   Key Vault serves a security boundary because access permissions for keys, secrets, and certificates are at the vault level. Key Vault access policy assignments grant permissions separately to keys, secrets, or certificates. They don't support granular, object-level permissions like a specific key, secret, or certificate key management.

- Isolate application-specific and workload-specific secrets and shared secrets, as necessary, to control access.

- Optimize Premium SKUs where HSM-protected (Hardware Security Module) keys are required.

   Underlying HSMs are FIPS 140-2 Level 2 compliant. Manage Azure dedicated HSM for FIPS 140-2 Level 3 compliance by considering the supported scenarios.

- Manage key rotation and secret expiration.

- Use Key Vault certificates to manage certificate procurement and signing. Set alerting, notifications, and automated certificate renewals.

- Set disaster recovery requirements for keys, certificates, and secrets.

- Set Key Vault service replication and failover capabilities. Set availability and redundancy.

- Monitor key, certificate, and secret usage.

  Detect unauthorized access by using a key vault or Azure Monitor Log Analytics workspace. For more information, see Monitoring and alerting for Azure Key Vault.

- Delegate Key Vault instantiation and privileged access. For more information, see Azure Key Vault security.

- Set requirements for using customer-managed keys for native encryption mechanisms, such as Azure Storage encryption:

  - Customer-managed keys
  - Whole-disk encryption for virtual machines (VMs)
  - Data-in-transit encryption
  - Data-at-rest encryption

- Review How to choose the right Azure key management solution to choose the right key management approach for your organization and applications.

## Design recommendations

- Use a federated Azure Key Vault model to avoid transaction scale limits.

- Azure RBAC is the recommended authorization system for the Azure Key Vault data plane. See Azure role-based access control (Azure RBAC) vs. access policies (legacy) for more information.

- Provision Azure Key Vault with the soft delete and purge policies enabled to allow retention protection for deleted objects.

- Follow a least-privilege model by limiting the authorization to permanently delete keys, secrets, and certificates to specialized custom Microsoft Entra roles.

- Automate the certificate management and renewal process with public certificate authorities to ease administration.

- Establish an automated process for key and certificate rotation.

- Enable firewall and virtual network service endpoints on the vault to control access to the key vault.

- Use the platform-central Azure Monitor Log Analytics workspace to audit key, certificate, and secret usage within each instance of Key Vault.

- Delegate Key Vault instantiation and privileged access, and use Azure Policy to enforce a consistent compliant configuration.

- Default to Microsoft-managed keys for principal encryption functionality, and use customer-managed keys when required.

- Don't use centralized instances of Key Vault for application keys or secrets, unless utilizing a Managed HSM instance.

  - Having multiple key vaults:
    - Reduces blast radius in the event of a compromise and reduces the risk of misconfiguration.
    - Improves performance by reducing latency for applications accessing keys and secrets and reducing chances of throttling from noisy neighbors.
    - Simplifies management by aligning key vaults to application or workload boundaries.

- To avoid secret sharing across environments, don't share Key Vault instances between applications.
