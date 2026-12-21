---
title: Firmware releases
tags: [hardware, firmware, releases]
lang: en
audience: public
---
# Firmware releases

Hub firmware updates install automatically between 02:00 and 04:00 local time unless automatic updates are turned off in the app.

## Current release: 5.1.3

Released on 17 March 2026.

- Fixes vents closing twice after a power cut
- Shortens the reconnect time after a Wi-Fi outage from about 90 to about 15 seconds
- Raises the sensor limit of the BH-3 from 20 to 24

## 5.1.0

Released on 9 December 2025.

- Adds frost protection mode, which opens heating relays when air temperature falls below 3 °C
- Adds support for the LightSense L1

## 5.0.0

Released on 2 June 2025 together with the BH-3.

- New scheduling engine with sunrise and sunset triggers
- Drops support for the BH-1

## Known issues

On BH-2 hubs, firmware 5.1.x can report CO2 values about 40 ppm too high. A fix is planned for 5.1.4.
