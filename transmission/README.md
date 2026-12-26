# Focus automatic transmission logger · v0.1 alpha

[Português](#português) · [Catalog](pids.csv) · [Aggregated observations](samples/auditoria_captura.json)

Eduardo Duca · Brazilian Focus Mk2.5 2.0 Flex AT, 2011. Read-only field research. Python 3.10+, standard library. This port preserves the original decoding and polling logic. Imports now use the repository root. The adapter address must be provided via `--host`. The original archive SHA-256 is `a2b9d77ad1b424e1c42b57b14e83e15199786ee4a575543f2ca8b020f6c05fb5`.

## Evidence and limits

Offline replay of December 2026 FORScan records yielded 3,823 positive exchanges across 21 module/request pairs. The captures used hidden response headers, so module assignment follows ATSH. The logger requires visible response headers. **Live operation and sampling rates remain unverified.** The aggregate preserves value counts without timestamps or ordering. It cannot reconstruct shifts.

The executable [catalog](logger/catalog.py) defines 13 TCM entries at 7E1, eight PCM/cluster entries and four Mode 01 context queries. In the CSV, period and burst are target seconds. Identity and scale are independent. “ordem” means inferred from selection order, “corroborada” means supported by observations, and “pendente” means unresolved.

| Request at 7E1 | Observation | Open question |
|---|---|---|
| 2211B6 / 2211B3 | Selector and gear candidates | Does 11B3 represent a command or actual engagement? A/2 is provisional. |
| 2211B4 / 2211B5 | TSS / OSS | Compare raw/4 and raw/8 with independent shaft speeds. |
| 2211B7 / 22163B | Ratio candidates | Compare with matched TSS and nonzero OSS during steady operation. |
| 221674 / 22180B | Two TFT candidates, two bytes and one byte respectively | Check both against a temperature reference over warm-up. |
| 2211B0 / 2216B7 | TCC and slip candidates | Establish units and signedness before comparing. |
| 2211C0 / 22090B / 220926 | EPC, PCA current and harsh shift labels | Verify labels independently of selection order. |

The analyzer pairs selected signals within 150 ms. Gear changes are candidate events. No automatic fault diagnosis. For reproducibility this alpha retains the original PCM fuel multiplier 0.0030518509. The root comparison uses 100/32768. Do not combine the two scales silently.

## Offline use

Run from the repository root. The first command runs all transmission tests. The other commands show the two input formats. Replace the example paths with your own private files.

```sh
python3 -m unittest discover -s transmission/tests -v
python3 -m transmission.analysis.replay private/capture.zip --out private/audit.json
python3 -m transmission.analysis.analyze private/logger.jsonl --out private/report
```

Replay expects ZIP members named forscan_tcp_*.jsonl with TCP direction and raw fields. Analyze expects logger events and produces HTML, CSV and JSON. The archived aggregate is exercised directly by the tests.

## Português

O catálogo contém 25 consultas, incluindo 13 da transmissão. Os 3.823 retornos vieram de capturas anteriores. A versão alfa foi testada offline. Ainda falta validar a aquisição física, a cadência e as escalas de rotação e temperatura. Execute os comandos acima na raiz do repositório. O primeiro dispensa arquivos privados.

O [coletor](logger/logger.py) usa um ELM327 Wi-Fi na porta 35000. Informe o endereço do adaptador com `--host`. A configuração AT atua no adaptador. As consultas ao veículo usam somente os serviços 01 e 22. A opção de movimento continua experimental. Mantenha-a desativada até validar uma sessão estacionária e revisar a cobertura temporal.

**Live acquisition remains experimental.** Keep drive mode disabled until stationary preflight and timing have been reviewed. Keep raw logs private. For contributions, provide sanitized frames, module, selector state, timing offset and an independent reference.

[Research and software licenses](../LICENSE) · [Citation](../CITATION.cff)
