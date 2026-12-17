---
title: Create your initial Azure subscriptions
url: https://learn.microsoft.com/azure/cloud-adoption-framework/ready/azure-best-practices/initial-subscriptions
ms_date: 05/11/2022
snapshot: A
commit: e06616c02
---

# Create your initial Azure subscriptions

Begin your Azure adoption process by creating a set of subscriptions based on your organization's initial requirements.

> Note:
>
> Use the Azure landing zone guidance for resource organization as a first step towards planning subscriptions within your Azure environment to ensure you consider environment scaling.

## Create subscriptions

Create two Azure subscriptions:

- A subscription that contains your production workloads.
- A subscription that serves as your non-production environment, using an Azure Dev/Test offer for lower pricing.

*Figure 1: An initial subscription model with keys next to boxes labeled "production" and "nonproduction".*

A two-subscription approach offers many benefits:

- The use of separate subscriptions for production and non-production environments creates a boundary that makes resource management simpler and safer.
- Azure Dev/Test subscription offerings are available for non-production workloads. These offerings provide discounted rates on Azure services and software licensing.
- Production and non-production environments often have different sets of Azure policies. Placing each environment in its own subscription makes it simple for you to apply different policies to them at the subscription level.
- You can place certain types of Azure resources in a non-production subscription for testing purposes. You can enable resource providers for these test resources in your non-production subscription without ever exposing them to your production environment.
- You can use Azure dev/test subscriptions as isolated sandbox environments. These sandboxes allow administrators and developers to rapidly create and tear down entire sets of Azure resources and help with data protection and security concerns.
- Acceptable cost thresholds often vary between production and non-production environments.

## Sandbox subscriptions

If you know your organization's cloud adoption strategy requires innovation, consider creating one or more sandbox subscriptions. In sandbox subscriptions, you can experiment with Azure capabilities and apply security policies to keep test subscriptions isolated from your production and non-production environments, Use an Azure Dev/Test offer to create these subscriptions.

- *Figure 2: A subscription model with sandbox subscriptions.*

## Shared services subscriptions

If your organization plans to host **more than 1,000 VMs or compute instances in the cloud within 24 months**, you should create another Azure subscription to host shared services. This strategy helps prepare you to support your end-state enterprise architecture.

*Figure 3: A subscription model with shared services.*

## Next steps

Scale your Azure environment with additional subscriptions
