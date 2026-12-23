# Radio-PLuto | RX LO tuning before and after the AD9364 override

**19 December 2026 · ADALM-Pluto Rev. B · Z7010 · firmware v0.37 · 1R1T**

## Objective

Check whether the Linux IIO driver accepts additional RX local oscillator (LO) settings after changing the boot configuration. The physical transceiver and FPGA design were unchanged.

## Procedure

1. Read the original AD9363A profile and back up the three U-Boot variables, all initially absent.
2. Run the four in-range points with `test-rx`. Test the remaining six points separately with the same `test_lo` shell function. Each sequence restores the previous RX LO.
3. Set `attr_name=compatible`, `attr_val=ad9364` and `compatible=ad9364`. Reboot, verify the active profile and read back the boot variables.
4. Repeat the test on the AD9364 profile for all ten points. The acceptance criterion is a successful readback within 1,000 Hz of the requested value.

## Results

The table transcribes the three terminal logs. ERR means a failed write or readback. The logs do not distinguish these two cases.

| Requested (MHz) | Original readback (Hz) | Extended readback (Hz) | Extended minus requested (Hz) |
|---:|---:|---:|---:|
| 70 | ERR | 70000000 | 0 |
| 100 | ERR | 100000000 | 0 |
| 325 | 325000000 | 325000000 | 0 |
| 1000 | 1000000000 | 1000000000 | 0 |
| 2400 | 2400000000 | 2400000000 | 0 |
| 3800 | 3800000000 | 3800000000 | 0 |
| 4500 | ERR | 4500000002 | +2 |
| 5000 | ERR | 5000000000 | 0 |
| 5800 | ERR | 5800000000 | 0 |
| 6000 | ERR | 6000000000 | 0 |

All six previously unsuccessful settings passed after the override. The four original settings still passed. Nine extended readbacks matched exactly. The largest absolute readback difference was 2 Hz at 4.5 GHz. The initial 2.4 GHz RX LO setting was restored after the tests.

## Scope and next experiment

This test covers ten discrete driver settings only. It does not measure a physical carrier, receiver sensitivity, PLL lock, transmitted power or instantaneous bandwidth. No custom FPGA logic was needed for this step.

A useful follow-up is to compare a known tone at 2.4 and 5.8 GHz through a suitably attenuated, verified coaxial path. Keep RX gain, tone level, sample rate and FFT settings fixed. Record the spectrum with the tone off, on and shifted in frequency. A single-board loopback tests the combined path. An independent calibrated RF source or instrument is needed to separate RX and TX performance or measure absolute accuracy.

## References

- [Analog Devices — Configuration via U-Boot](https://developer.analog.com/docs/system-level/tools/pluto/users/customizing/)
- [Analog Devices — Tuning range and limitations](https://developer.analog.com/docs/system-level/solutions/platforms/pluto/setup/hacking/)
- [Analog Devices — ADALM-PLUTO transmit and loopback precautions](https://developer.analog.com/docs/system-level/tools/pluto/users/transmit/)
