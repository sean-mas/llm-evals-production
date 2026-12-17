---
title: Define Microsoft Entra tenants
url: https://learn.microsoft.com/azure/cloud-adoption-framework/ready/landing-zone/design-area/azure-ad-define
ms_date: 12/18/2025
snapshot: B
commit: 0b1ab7ca7
---

# Define Microsoft Entra tenants

A Microsoft Entra tenant provides identity and access management, which is an important part of your security posture. A Microsoft Entra tenant ensures that authenticated and authorized users only access the resources to which they have permissions. Microsoft Entra ID provides these services to applications and services deployed in and outside of Azure (such as on-premises or third-party cloud providers).

Microsoft Entra ID is also used by software as a service (SaaS) applications such as Microsoft 365 and Microsoft Marketplace. Organizations already using on-premises AD can integrate it with their current infrastructure and extend cloud authentication. Each Microsoft Entra directory has one or more domains. A directory can have many subscriptions associated with it but only one Microsoft Entra tenant.

Ask basic security questions during the design phase, such as how your organization manages credentials and how it controls human, application, and programmatic access.

> Tip:
> If you have multiple Microsoft Entra tenants, review Azure landing zones and multiple Microsoft Entra tenants and its associated content.

**Design considerations:**

- An Azure subscription can only trust one Microsoft Entra tenant at a time, further information can be found at Associate or add an Azure subscription to your Microsoft Entra tenant

- Multiple Microsoft Entra tenants can function in the same enrollment. Review Azure landing zones and multiple Microsoft Entra tenants

- Azure Lighthouse only supports delegation at the subscription and resource group scopes.

- The `*.onmicrosoft.com` domain name created for each Microsoft Entra tenant must be globally unique as per the terminology section in what is Microsoft Entra ID?
  
  - The `*.onmicrosoft.com` domain name for each Microsoft Entra tenant cannot be changed once created.

- Review Compare self-managed Active Directory Domain Services, Microsoft Entra ID, and managed Microsoft Entra Domain Services to fully understand the differences between all the options and how they relate

- Explore the authentication methods offered by Microsoft Entra ID as part of your Microsoft Entra tenant planning

- If using Azure Government review the guidance around Microsoft Entra tenants in Planning identity for Azure Government applications

- If using Azure Government or Azure China 21Vianet, review National/Regional clouds for further guidance around Microsoft Entra ID

**Design recommendations:**

- Add one or more custom domains to your Microsoft Entra tenant as per Add your custom domain name using the Microsoft Entra admin center

  - Review Microsoft Entra UserPrincipalName population if planning to or using Microsoft Entra Connect to ensure custom domain names are reflected in your on-premises Active Directory Domain Services environment.

- Define your Azure single sign-on strategy, using Microsoft Entra Connect, based on one of the supported topologies.

- If your organization doesn't have an identity infrastructure, start by implementing a Microsoft Entra-only identity deployment. Deployment with Microsoft Entra Domain Services and Microsoft Enterprise Mobility + Security provides end-to-end protection for SaaS applications, enterprise applications, and devices.

- Microsoft Entra multifactor authentication provides another layer of security and authentication. For more security, also enforce Conditional Access policies for all privileged accounts.

- Plan for emergency access or break-glass accounts to prevent tenant-wide account lockout.

- Use Microsoft Entra Privileged Identity Management to manage identities and access.

- Send all Microsoft Entra diagnostic logs to a central Azure Monitor Log Analytics workspace following the guidance here: Integrate Microsoft Entra logs with Azure Monitor Logs

- Avoid creating multiple Microsoft Entra tenants for the same organization unless there is a specific business requirement. Multiple tenants can lead to increased complexity in management and increased security risks. See Azure landing zones and multiple Microsoft Entra tenants for more information.

  - Also review Testing approach for Azure landing zone if you are considering multiple Microsoft Entra tenants for testing purposes for the Azure landing zone.

- Use Azure Lighthouse to grant third parties/partners access to Azure resources in customer Microsoft Entra tenants and centralized access to Azure resources in multitenant Microsoft Entra architectures.
