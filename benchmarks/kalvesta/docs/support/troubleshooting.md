---
title: Troubleshooting
tags: [support, troubleshooting]
lang: en
audience: public
---
# Troubleshooting

## Hub is offline

### Check the status light

#### Blinking amber

The hub has power but cannot reach Brimloop Cloud. Schedules keep running locally. Check the router first; most cases are caused by a changed Wi-Fi password.

#### No light at all

The hub has no power. Measure the adapter output; it must be between 22 and 26 V.

### Check the network

Brimloop needs outgoing access on port 8883. Guest networks often block it.

## Sensor readings stop

### Single sensor

Replace the battery, then press the sensor's button once. It reconnects within 2 minutes.

### All sensors

The Thread network has probably restarted. Wait 10 minutes before pairing anything again; sensors usually come back on their own.

## Vents do not move

Check that the vent rule is not paused. Rules pause automatically for 4 hours when someone switches a relay by hand in the app.
