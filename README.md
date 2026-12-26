# Ford Focus Mk2.5 OBD field research

**Field testing, data collection and analysis by [Eduardo Duca](https://github.com/ducapedia).** Brazilian 2011 Focus Titanium 2.0 Flex, four-speed automatic. One vehicle, read-only observations. Independent research. Please credit Eduardo Duca and link to [this repository](https://github.com/ducapedia/ford-focus-mk25-obd-research) when using these findings.

**Main finding.** For this vehicle, prefer PCM `7E0 / 2216C1` for fuel level and instrument cluster `720 / 226180` for distance. Selecting the cluster for both signals produced misleading low-fuel readings. Confirm each signal on other vehicles before adopting this profile.

[Module-specific catalog](pids.csv) · [Offline regression tests](test_vectors.py)

## Automatic transmission

[Transmission logger v0.1 alpha](transmission/) · [25 acquisition entries](transmission/pids.csv) · [Aggregated field samples](transmission/samples/auditoria_captura.json). Offline tests and replay are available. Live collection still needs validation.

## Fuel level

The table shows two responses captured about 7.4 seconds apart. Headers and lengths are hexadecimal. A, B and C start after the positive response service and echoed identifier.

| Request header | Request | Response including CAN ID and length | Conversion | Result |
|---|---|---|---|---:|
| 720 | 226185 | `728 04 62 61 85 1D` | A × 100 / 255 | 11.37% |
| 7E0 | 2216C1 | `7E8 05 62 16 C1 31 C7` | (256 × A + B) × 100 / 32768 | 38.89% |

The first interpretation would trigger a 15% warning. The second agrees better with the dashboard observations. In earlier sessions the cluster candidate returned 0x2E and 0x32 (18.04% and 19.61%), while PCM samples included 0x51C7 and 0x5684 (63.89% and 67.59%). These earlier examples are session comparisons, without guaranteed synchronization.

The fields differ in address, identifier and width. Increasing decimal precision cannot reconcile them. Even tripling 11.37% gives only 34.11%. The meaning of 6185 on this calibration remains open. Keep it out of range and warning calculations pending independent validation.

## Distance and module selection

Cluster `720 / 226180` returned `728 06 62 61 80 16 F8 04`. Decode the three data bytes as an unsigned big-endian integer in tenths of a kilometre. This gives **150528.4 km**. A later reading of 150554.8 km agreed with the dashboard showing 150554 km to within 1 km. Preserve the fractional part for trip deltas.

Keep request, responder and service together. Functional requests for RPM, speed and coolant elicited replies from both 7E8 and 7E9. For load (0104), the respective data bytes were 8B and 00. Taking whichever reply arrives first can change the reported value.

## Transmission and negative results

- The PCM returned `7F 22 31` for the six extended queries marked rejected in the catalog. This result applies to 7E0 in the tested session. It leaves the TCM at 7E1 untested for those same requests.
- TCM `7E1 / 2211B3` returned 06. A proposed A / 2 conversion gives 3 even in selector states inconsistent with third gear. Keep the byte raw until a synchronized drive trace separates commanded gear, actual ratio and selector position.
- NO DATA records an adapter outcome. Repeat with known headers, filters and operating conditions before declaring a signal unavailable. A raw response alone does not establish its units.

## Trip efficiency when flow data are missing

One 155 km trip contained 1,545 points, including 1,382 RPM readings and no recorded MAF or fuel-rate samples. The recorded odometer samples covered only 141.8 km. A reported 44.9 km/L could not be verified. A second 152.66 km trip yielded another unverified estimate of 35.4 km/L. The dashboard average covered multiple journeys.

For a trip estimate, take stable readings at both ends on comparable ground. Use the same calibrated fuel source throughout. Litres used equal starting litres plus documented additions minus ending litres. Divide matched odometer distance by litres used. Reject missing endpoints, source changes, unrecorded refills and changes too small relative to sensor uncertainty. Keep full-to-full checks separate from individual trip estimates.

For illustration, a 25 percentage point drop on a linear 55 L scale implies 13.75 L and 155 / 13.75 = **11.27 km/L**. The recorded maximum may occur after departure. Neither that maximum nor the assumed linear tank curve establishes actual consumption.

## Reproduction and next checks

Run `python3 test_vectors.py` offline with Python 3. The tests check arithmetic and frame selection only. The decoder expects unpadded single frames. No vehicle connection is made.

1. Compare PCM and cluster values against measured fuel additions at several fill levels. Record settling time and repeatability.
2. Check for direct fuel rate or MAF under running conditions. Record the responding module and data units.
3. Compare transmission bytes with time-aligned input and output shaft speeds over steady gears and shifts.

Contributions should include model year, engine, transmission, adapter, operating state, request, response and independent reference. Remove VIN, routes, credentials and device identifiers. Share only short, relevant frames.

## Licensing and citation

- Documentation and original catalog content and arrangement — [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Code and tests — [MIT](LICENSE-MIT).

See [LICENSE](LICENSE) for scope and attribution. Individual facts, PID identifiers, readings and mathematical formulas carry no claim of exclusivity here.

**Suggested dataset citation** · Eduardo Duca (2026). *Ford Focus Mk2.5 OBD field research*. [GitHub](https://github.com/ducapedia/ford-focus-mk25-obd-research). [Citation metadata](CITATION.cff).
