# Skeletal mouse: a printable shell with a hand-wired electronics build

A wired, 5-button mouse with a scroll wheel and a PMW3360 sensor. The design is inspired by the skeletal-shell concept render. It is 125 × 69 × 38.5 mm and right-handed, with the thumb flare on the left.

![top](renders/top.png)
![exploded](renders/exploded.png)
![base layout](renders/base.png)

## Files (`stl/`)

| File | Print | Notes |
|---|---|---|
| `fit_test_coupon.stl` | **Print this first** (~30 min) | The front-left corner of the base: an L-switch cradle, the encoder bracket and half of the XIAO pocket. Check your parts against it before you print the rest. |
| `top_shell.stl` | Upright as modelled. Tree supports, touching the build plate only where possible | Has flexure buttons. Use PETG or PLA+, 0.2 mm layers, 4 walls. Don't use regular PLA: it fatigues at the hinges. |
| `base.stl` | Flat, as modelled, no supports | 100% infill under the screw pads is fine. |
| `sensor_bridge.stl` | Upright as modelled, supports under the beam | |
| `scroll_wheel.stl` | Flat, no supports | The D-bore is a light press fit on a 6 mm flatted shaft. |
| `assembly_preview.stl` | Don't print | All parts plus simplified electronics, for viewing only. |

`build.py` regenerates everything. Every dimension is a parameter at the top of the file. It also runs a fit check: no parts intersect, and the travel clearance for every moving button is at least 0.3 mm (see `fit_report.json`).

## Bill of materials

| Qty | Part | Notes |
|---|---|---|
| 1 | **Seeed XIAO RP2040** | 21 × 17.5 mm, USB-C. Don't solder headers. |
| 1 | **PMW3360 breakout board with LM19-LSI lens** | The board must be **≥ 26 mm wide in one direction** and no more than 32 × 30 mm. The lens must fit a 22.6 mm square window. Solder wires straight to the pads, without pin headers. |
| 3 | **Omron D2FC-F-7N** micro switch (or D2FC-F-K(50M) / any 12.8 × 5.8 × 6.5 mm clone) | Left, right and middle buttons |
| 2 | **6 × 6 × 5 mm THT tactile switch** (4-leg) | Side buttons. Lower force feels better; 100 gf is ideal. |
| 1 | **Bourns PEC11R-4215F-S0024** rotary encoder | 15 mm **flatted** shaft and M7×0.75 bushing. EC11-class parts with a 15 mm D-shaft also fit. |
| 1 | M7 × 0.75 hex nut | Panel nut for the encoder. Often included with it. |
| 7 | M2 × 8 mm pan-head self-tapping screws | 5 hold the shell to the base, 2 hold the bridge |
| 1 set | PTFE mouse skates, 0.6–0.8 mm thick (dots or strips) | The sensor height assumes 0.7 mm. |
| ~1 m | 30 AWG silicone or Kynar wire | |
| 1 | USB-C cable | The plug overmold must be ≤ 13 × 7.8 mm (most cables are). |

## Assembly

1. **Flash the firmware first** (see `firmware/`), with the XIAO plugged in bare.
2. **Wire the XIAO.** Solder ~8 cm leads to all 11 D-pads plus 3V3 and GND, then press the board into the base pocket. It goes in USB end first: the rear lip hooks over the back edge, and the USB-C port sits in the shell's nose hole, which holds it down.
3. **Main switches.** Drop the two D2FC switches into the cradles with the plunger up. The pins pass through the slot in the floor. Wire COM to GND and NO to the button pin.
4. **Encoder.** Push the shaft through the bracket hole from the left, so the body sits on the outboard side. Tighten the M7 nut, then press the wheel onto the flat. **Slide the wheel along the shaft until it is centred in the shell slot** (about 2.3 mm of play each way). Wire A → D5, B → D6, C → GND. The switch pins are not used.
5. **Sensor.** Drop the lens into the floor window so the PCB rests on the two rails. Put the bridge on top: its two fingers clamp the PCB edges. Fit the middle D2FC into the bridge pocket, then screw the bridge down with 2 × M2.
6. **Side buttons.** Press the two tact switches into the side block with the buttons facing the left wall. The legs pass through the slots to the back.
7. Lower the shell on, then fit 5 × M2 from underneath. Stick on the skates, keeping them clear of the lens window.

## Wiring

| XIAO | Goes to | | XIAO | Goes to |
|---|---|---|---|---|
| D0 | Left switch NO | | D7 | Sensor NCS / SS |
| D1 | Right switch NO | | D8 | Sensor SCK |
| D2 | Middle switch NO | | D9 | Sensor MISO |
| D3 | Back (rear side) | | D10 | Sensor MOSI |
| D4 | Forward (front side) | | 3V3 | Sensor VIN (and RESET if it has no pull-up) |
| D5 / D6 | Encoder A / B | | GND | All switch COMs, encoder C, sensor GND |

## Check these before printing

The model is only as good as the published dimensions it's built on. Datasheet values are used throughout, but I haven't held these parts. Measure your actual parts against these assumptions:

- **D2FC free height 7.3 mm.** The button nubs leave a 0.35 mm gap above the plunger. If your clones are taller or shorter by more than about 0.3 mm, change `SW_FREE`.
- **Sensor stack.** The model uses a 7.4 mm gap from the PCB bottom to the desk and a 1.6 mm PCB. If tracking is poor, put shims under the PCB or change `PCB_BOTTOM_TO_SURFACE`. Lift-off distance can also be tuned in firmware.
- **Encoder shaft length** (15 mm from the mounting face). Other lengths still work if the wheel can slide to the slot centre.
- **Printer tolerances.** Pockets have 0.1 mm clearance per side. That's why the fit coupon exists.

## Design notes and tradeoffs

- **There's no wheel-click.** The middle button is a flexure tab just behind the wheel. A pivoting wheel cradle would need tolerances I can't verify without a physical prototype, so I kept the wheel on a fixed encoder.
- **The EC11-class encoder is stiffer to scroll than a real mouse encoder.** I chose it because its dimensions are standardised, so the bracket will fit. Generic "mouse encoders" vary too much between sellers.
- **The buttons are flexures.** Each panel hangs on two thinned strips (1.2 mm thick) at y = 12–16 mm. The estimated click force is about 0.5 N of flexure plus 0.74 N from the switch. The side buttons are heavier (~2 N), which helps prevent accidental presses.
- **Estimated weight is ~85 g** with PETG and electronics.
