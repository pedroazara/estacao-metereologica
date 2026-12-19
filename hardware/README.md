# Hardware — SkyLog

A placa de interface do SkyLog reúne o ESP32, o conversor RS485, a entrada de
alimentação e os conectores dos sensores. Os sensores ficam fora da placa,
ligados por cabos. Tudo está em [placa/](placa/README.md).

| Item | Onde |
|---|---|
| [Projeto em desenvolvimento](placa/projetos/desenvolvimento/skylog.kicad-pedro_sch.kicad_pro) | Variante atual, face única (B.Cu), 100 × 100 mm |
| [Referência bicamada](placa/projetos/referencia-bicamada/skylog.kicad_pro) | Proposta anterior, duas faces |
| [Bibliotecas](placa/bibliotecas/README.md) | Símbolos, footprints e modelos 3D próprios |
| [Fabricação](placa/fabricacao/README.md) | Exportações (Gerber, DXF para laser de fibra) e estado de validação |
| [Documentação](placa/documentacao/conversor-rs485.md) | Conversor RS485 e footprint do sensor |

## Como abrir

1. Instale o **KiCad 10**.
2. Abra o arquivo `.kicad_pro` da variante desejada (normalmente a de desenvolvimento).
3. As bibliotecas próprias carregam sozinhas, por caminho relativo. Por isso,
   **mova ou copie a pasta `placa/` inteira**, nunca só a pasta do projeto.

Para conferir se nenhuma biblioteca ou modelo 3D ficou com caminho quebrado:

```bash
python3 ferramentas/verificar_estrutura.py
```

Quais sensores ligam em quais pinos: [docs/sensores.md](../docs/sensores.md).
Nenhuma variante foi liberada para fabricação ainda; ver
[roteiro para o futuro](../docs/roteiro-futuro.md).
