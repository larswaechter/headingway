---
title: Error codes
tags: [support, errors]
lang: en
audience: public
---
# Error codes

Error codes appear in the app and on the hub's status page. Codes starting with BL-1 concern power, BL-2 connectivity, BL-3 sensors and BL-5 relays.

## Power

| Code | Meaning | What to do |
|---|---|---|
| BL-101 | Supply voltage below 21 V | Check the power adapter and cable length |
| BL-104 | Hub restarted after a power cut | No action needed; check that schedules resumed |

## Connectivity

| Code | Meaning | What to do |
|---|---|---|
| BL-202 | Wi-Fi password rejected | Re-enter the password in the app |
| BL-204 | Brimloop Cloud not reachable | Check that the router allows outgoing port 8883 |
| BL-211 | Thread network lost | Restart the hub; if it repeats, move it closer to the sensors |

## Sensors

| Code | Meaning | What to do |
|---|---|---|
| BL-301 | Sensor battery below 10 % | Replace the CR123A battery |
| BL-307 | Too many sensors paired | Remove a sensor, or update the firmware |
| BL-312 | Sensor reading out of range | Recalibrate the sensor |

## Relays

| Code | Meaning | What to do |
|---|---|---|
| BL-503 | Relay drew more than 10 A | Check the connected motor or pump for a short circuit |
| BL-512 | Relay switched more than 200 times in an hour | Widen the hysteresis of the rule controlling it |
