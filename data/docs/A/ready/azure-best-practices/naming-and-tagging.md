---
title: Develop your naming and tagging strategy for Azure resources
url: https://learn.microsoft.com/azure/cloud-adoption-framework/ready/azure-best-practices/naming-and-tagging
ms_date: 12/22/2021
snapshot: A
commit: e06616c02
---

# Develop your naming and tagging strategy for Azure resources

Organize your cloud assets to support governance, operational management, and accounting requirements. Well-defined naming and metadata tagging conventions help to quickly locate and manage resources. These conventions also help associate cloud usage costs with business teams via chargeback and showback accounting mechanisms.

Define your naming and tagging strategy as early as possible. Use the following links to help you define and implement your strategy:

- Define your naming convention
- Recommended abbreviations for Azure resource types
- Define your tagging strategy
- Resource naming and tagging decision guide
- Naming rules and restrictions for Azure resources

> Note:
> Every business has its own organizational and management requirements. These recommendations help start a discussion with your cloud adoption teams. As the discussion proceeds, use the tools below to document the naming and tagging decisions you make when aligning these recommendations to your specific business needs.
>
> Download the Azure Naming Tool to create an organizational naming reference and name generator.

## Purpose of naming and tagging

Accurately representing and naming your resources is essential for security purposes. If you come upon a security incident, it's critical to quickly identify affected systems, what functions those systems support, and the potential business impact. Security services such as Microsoft Defender for Cloud and Microsoft Sentinel reference resources and their associated logging and alert information by resource name.

Azure defines naming rules and restrictions for Azure resources. This guidance provides you with detailed recommendations to support enterprise cloud adoption efforts.

Changing resource names can be difficult. Establish a comprehensive naming convention before you begin any large cloud deployment.

## Naming and tagging strategy

A naming and tagging strategy includes business and operational details as components of resource names and metadata tags:

- The business side of this strategy ensures that resource names and tags include the organizational information you need to identify the teams. Use a resource along with the business owners who are responsible for resource costs.

- The operational side ensures that names and tags include necessary information. IT teams use this information to identify the workload, application, environment, criticality, and other information useful for managing resources.

## Next steps

Learn about the considerations for defining your naming convention of your Azure resources and assets, and review example names for resources and assets in Azure.

> Name your Azure resources and assets
