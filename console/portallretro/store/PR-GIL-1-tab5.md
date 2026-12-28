Two fixes for the M5Stack Tab5, one commit each.

**What changes**

- **It charges only while a battery is fitted.** The charger went on at every start, also on a Tab5 without its battery. The pack has two cells and reads over 5 V even when it is empty; without it, the same place read 2.17 V and 0 mA with the charger on. The launcher now decides at start, after half a second with the charger on to wake a pack whose own protection has cut in, then looks again every 5 s, as the pack clips on and off while the Tab5 runs. Without a battery, the information panel of Settings says "No battery, on a computer's USB" or "No battery, on a charger" in place of a voltage.
- **The USB port's 5 V comes on once the USB host listens.** The reset of the second I/O expander cuts the port's 5 V at every start, and it came back within a millisecond, long before the USB host was up. After my Tab5 had been without power, its Bluetooth dongle (TP-Link UB500) was not seen until I unplugged it and plugged it in again. The 5 V now stays off during the start and comes on when the USB host and its drivers are ready, as if the dongle had just been plugged in. A new board function does it, `bsp_usb_power(bool)`. The other boards do not have it and behave as before.

What is in the port, a USB drive for example, therefore comes up a moment later than before. The first-start setup and the app started at boot already wait for a drive.

**Tested**

- On my Tab5 V1, without a battery, with these two changes on top of 0.52.1: after a power cut the launcher finds the dongle without anyone touching it. The code that switches the 5 V and the charger is the same here.
- `tests/host/tab5_battery_test.c` (new) passes on a PC. This branch alone builds for every board: [the four images](https://github.com/youkorr/ESP32_P4_Launcher/actions/runs/52211638229).
- **Not tested: a Tab5 with its battery. I do not have one.** That part only ran on a PC, with a simulated pack. Could you check on yours that Settings still shows the voltage and a charging current?

Known limit: a pack whose protection has cut in, clipped on while the Tab5 already runs, is recognised at the next start only.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

https://claude.ai/code/session_01TUymkKUisR6ULg2D425VJu
