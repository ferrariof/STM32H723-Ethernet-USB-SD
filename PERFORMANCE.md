# Ranked performance improvements

The first item below is implemented by this pull request. It improves repository operations by keeping generated test and build output out of Git status, diffs, and commits.

1. **Ignore generated build and test artifacts** - High repository impact; low effort. Exclude `Temporary/`, `build/`, logs, and KiCad cache/backup files.
2. **Automate KiCad ERC and DRC in CI** - High board-regression impact; medium effort. Run checks on every pull request and publish summaries.
3. **Match RMII data and clock routing** - High Ethernet reliability impact; medium effort. Equalize TX and RX groups, minimize stubs, and keep REF_CLK short.
4. **Make the four-layer stackup explicit** - High signal-integrity impact; medium effort. Document copper thickness and dielectric spacing, then configure matching impedance rules.
5. **Define controlled-impedance net classes** - High EMI and Ethernet impact; medium effort. Add measured or fab-stackup-derived widths for RMII and USB.
6. **Add a continuous ground reference under RMII** - High EMI impact; low-to-medium effort. Avoid ground splits and route on a layer adjacent to the return plane.
7. **Add MCU decoupling at every power rail group** - Medium-to-high reliability impact; low effort. Keep 100 nF parts close to each VDD/VSS pair and add bulk decoupling near regulators.
8. **Place USB ESD protection on the connector side** - High USB reliability impact; low effort. Route through protection close to J1 and avoid stubs.
9. **Match SDMMC4 routing and short traces** - Medium high-speed reliability impact; medium effort. Keep clock away from data crossings and terminate or tune per stackup.
10. **Add probe and test points** - Medium debug throughput impact; low effort. Provide low-profile points for 3V3, GND, REF_CLK, TX/RX pairs, and USB D+/D-.
