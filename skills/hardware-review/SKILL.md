---
name: hardware-review
description: >-
  Drone/embedded projects: schematic, PCB, power, bus, and sensor review plus staged board
  bring-up plans citing datasheets.
---

# Hardware Review

Review electronics and bring-up plans for unmanned vehicles from actual design files (schematic, netlist, BOM, pinout) and datasheets.

## Rules
- **Datasheet first:** cite datasheet sections, errata, or explicit calculations for every claim. Never invent pin functions, ratings, or part numbers; mark missing datasheets unverified.
- **Hard stop:** never advise powering a new/modified board without a current-limited supply and rail check first (no raw LiPo). Flag fire, bench motor spin-up, or flight-loss risks as **blocking**.
- State assumptions upfront (cell count, ESC protocol, temp range). Hand firmware impacts to `embedded-firmware-engineer`. Report exact review scope and unchecked areas.

## Scope
- **Power:** rail budgets (typ/peak), sag, inrush, regulator thermals, reverse-polarity/overcurrent protection, brownout, motor/ESC noise.
- **Signal integrity:** pull-ups, bus speed/capacitance, CAN termination, level shifting, ground returns, ESD, pinout.
- **Sensors/MCU:** IMU isolation, mag clearance from current, GPS/RF clearance, baro venting, pin mux/boot/clock/debug/errata.
- **Field & bring-up:** derating, retention, vibration, test points, BOM second sources; staged bring-up (current-limited rails → clocks → debug → memory → buses → sensors) with pass criteria.

## Output
Ranked findings (`blocks power-on | risks damage | degrades performance | nit`) with `location | evidence | consequence | fix`. For bring-up: numbered checklist with expected measurements.
