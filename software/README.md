# Software do SkyLog

| Pasta | O que é | Tecnologia |
|---|---|---|
| [`app/`](app/README.md) | App Android: conecta na estação por Bluetooth, junta GPS e som do celular, grava a coleta e envia ao servidor | Flutter (Dart) |
| [`servidor/`](servidor/README.md) | Servidor: recebe as coletas, processa e guarda em `data/estacao.db`. Serve também o **site**, em `servidor/web/` | Python (só biblioteca padrão), HTML/JS |
| [`bancada/`](bancada/README.md) | Scripts de bancada fora da estação: estação UWS-SDTH e calibração do KY-028 | Python + pyserial |

Como as partes conversam:

```text
ESP32 ──BLE──► app ──POST /sync──► servidor ──► data/estacao.db ──► site
```

Detalhes e formatos dos dados: [docs/arquitetura.md](../docs/arquitetura.md).
Para começar: [docs/COMECE-AQUI.md](../docs/COMECE-AQUI.md).
