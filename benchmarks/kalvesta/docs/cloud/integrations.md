---
title: Integrations
tags: [cloud, integrations]
lang: en
audience: public
---
# Integrations

## Webhooks

Estate customers can send alerts to their own systems with webhooks. Kalvesta signs each webhook with an HMAC-SHA256 signature in the `X-Brim-Signature` header. Failed deliveries are retried 6 times over 2 hours.

## Pollenstack

Pollenstack is a farm management tool used by many Dutch growers. The Brimloop connector sends daily climate summaries to Pollenstack at 06:00. It is available on the Grower and Estate plans.

## Weather forecasts

Brimloop can close vents before a storm using forecasts from the Ilmari weather service. Forecast-based rules check for new forecasts every 30 minutes.
