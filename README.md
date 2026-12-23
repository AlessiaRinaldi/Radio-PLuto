# Radio-PLuto

An FPGA and RF course project built around the **ADALM-Pluto Rev. B**. The first experiment asks how changing the Linux driver profile affects the frequencies that software can request from the receiver. The next phase will move I/Q waveform generation into the Zynq programmable logic.

**[RX experiment and data](Pluto_6GHz/documenti/Confronto_RX.md)** · [Lab guide in Italian](Pluto_6GHz/documenti/Guida_Pluto_6GHz.pdf) · [Python CLI](Pluto_6GHz/pluto.py) · [Tests](Pluto_6GHz/tests/)

## Experiment 1 · Receiver tuning

The board ran firmware v0.37 in 1R1T mode on a Zynq-7010. The experiment changed three U-Boot variables to select the AD9364 driver profile. The physical AD9363A transceiver and the FPGA bitstream stayed unchanged.

| Requested RX local oscillator frequency | Original AD9363A profile | AD9364 profile |
|---|---:|---:|
| 70 and 100 MHz | 0/2 passed | 2/2 passed |
| 325 MHz, 1 GHz, 2.4 GHz and 3.8 GHz | 4/4 passed | 4/4 passed |
| 4.5, 5, 5.8 and 6 GHz | 0/4 passed | 4/4 passed |
| **Total** | **4/10** | **10/10** |

A request passed when the driver accepted the setting and the absolute readback error was at most 1 kHz. Nine extended-profile readbacks matched exactly. At 4.5 GHz the driver returned 4,500,000,002 Hz, a difference of **+2 Hz**. The script restored the original 2.4 GHz setting.

The stock-profile run combined four standard points with six additional requests made separately. The six errors do not distinguish between a failed write and a failed read. The [full results](Pluto_6GHz/documenti/Confronto_RX.md) include all ten values.

> These measurements describe driver readback at ten discrete settings. Actual carrier frequency, PLL lock, receiver sensitivity, usable bandwidth and TX performance remain unverified. Analog Devices does not guarantee performance outside the original specifications.

## Run the offline tests

Use Python 3.10 or later. The tests use the standard library and require no board or SSH connection. From the repository root in Windows PowerShell, run the following commands.

```powershell
Set-Location .\Pluto_6GHz
py -3 -m unittest discover -s tests -v
```

| Environment | Passed | Skipped | Failed |
|---|---:|---:|---:|
| Windows, Python 3.14.5 | 25 | 5 | 0 |
| Linux, Python 3.12 | 30 | 0 | 0 |

The five Linux tests run the [board-side shell script](Pluto_6GHz/scheda.sh) against temporary files and simulated U-Boot commands. The tests validate the software independently of the physical radio.

## Work with a connected board

Keep PowerShell in `Pluto_6GHz`. Connect the data USB port, close other applications controlling the radio and use the OpenSSH client. The default USB address is `192.168.2.1`. Start with a read-only inspection.

```powershell
py -3 pluto.py stato
```

| Goal | CLI action | Effect |
|---|---|---|
| Save the original settings | `backup` | Creates a board-specific JSON file before any profile change. |
| Check the extended profile | `verifica` | Reads the active profile and all three boot variables. |
| Check backup compatibility | `verifica-backup` | Compares the original JSON with the current board without writing to flash. |
| Test RX tuning | `test-rx` | Temporarily changes RX LO, checks readbacks and attempts to restore the previous setting. |
| Compare after restoration | `confronta` | Checks the boot configuration and profile against the backup after reboot. |

**Before writing to flash**, read the [lab guide](Pluto_6GHz/documenti/Guida_Pluto_6GHz.pdf). Only `estendi` and `ripristina` write boot variables. Both require explicit confirmation. The backup covers the relevant variables only. Keep a separate copy of the original JSON. If the SSH host key changes after reboot, verify the new fingerprint through the USB serial console before trusting it.

Version 1.1 accounts for the Rev. B model name changing from `Z7010-AD9363A` to `Z7010-AD9364`. The [regression tests](Pluto_6GHz/tests/test_backup_revb.py) cover this transition. Physical restoration is still pending.

Generated reports and backups contain board identifiers. Keep `risultati/` and `backup/` local.

## Next experiments

- **Offline FPGA work** — Build a MATLAB reference for a quadrature DDS, implement it in VHDL and compare the I/Q samples in simulation before synthesis for the Zynq-7010.
- **RF bench work** — Compare a known tone at 2.4 and 5.8 GHz through a verified, attenuated coaxial path. Record tone-off and tone-on spectra with fixed receiver gain and FFT settings.

## Analog Devices references

- [Configuring the transceiver profile](https://developer.analog.com/docs/system-level/tools/pluto/users/customizing/)
- [Frequency range and operating limits](https://developer.analog.com/docs/system-level/solutions/platforms/pluto/setup/hacking/)
- [Transmit power and loopback precautions](https://developer.analog.com/docs/system-level/tools/pluto/users/transmit/)
