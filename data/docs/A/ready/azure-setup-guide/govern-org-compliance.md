---
title: Governance, security, and compliance in Azure
url: https://learn.microsoft.com/azure/cloud-adoption-framework/ready/azure-setup-guide/govern-org-compliance
ms_date: 05/07/2024
snapshot: A
commit: e06616c02
---

# Governance, security, and compliance in Azure

You can use tools and services like Azure Policy and Microsoft Defender for Cloud to establish corporate policy and plan your governance strategies. These tools and services enforce and automate your organization's governance decisions. Use the governance benchmark tool before you start your governance planning to identify potential gaps in your organization's cloud governance approach. For more information about how to develop governance processes, see Govern methodology.

## Azure Policy

Azure Policy helps you create, assign, and manage policies. These policies enforce rules on your resources so those resources stay compliant with your corporate standards and service-level agreements. Azure Policy scans your resources to identify resources that aren't compliant with corporate policies. For example, you can have a policy that lets only a specific virtual machine (VM) size to run in your environment. When you implement this policy, Azure Policy evaluates existing VMs in your environment and any new VMs that are deployed. The policy evaluation generates compliance events to use for monitoring and reporting.

Use common policies to:

- Enforce tagging for resources and resource groups.
- Restrict regions for deployed resources.
- Restrict expensive SKUs for specific resources.
- Audit the use of important optional features like Azure-managed disks.

### Apply a policy

To apply a policy to a resource group:

1. Go to Azure Policy.
1. Select **Assign a policy**.

### Learn more

To learn more, see:

- Azure Policy
- Cloud Adoption Framework: Define corporate policy 
- Microsoft Cloud for Sovereignty policy portfolio

## Microsoft Defender for Cloud

Microsoft Defender for Cloud plays an important part in your governance strategy. It helps you stay on top of security, because it:

- Provides a unified view of security across your workloads
- Collects, searches, and analyzes security data from various sources, which includes firewalls and other partner solutions
- Provides actionable security recommendations to fix issues before they can be exploited
- Applies security policies across your hybrid cloud workloads to ensure compliance with security standards

Many security features, like security policy and recommendations, are available for free. Some of the more advanced features, like just-in-time VM access and hybrid workload support, are available under the Defender for Cloud Standard tier. Just-in-time VM access can help reduce the network attack surface by controlling access to management ports on Azure VMs.

> Tip:
> Defender for Cloud is enabled by default in each subscription. We recommend that you enable data collection from virtual machines to allow Defender for Cloud to install its agent and begin gathering data.

To explore Defender for Cloud, go to the Azure portal.

### Learn more

For more information, see the following resources:

- Microsoft Defender for Cloud
- Just-in-time VM access
- Defender for Cloud pricing tiers
- Cloud Adoption Framework: Security Baseline discipline
