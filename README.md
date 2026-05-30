# PJe MNI Client

Cliente Python para integração com webservice MNI (Modelo Nacional de Interoperabilidade) da CNJ.

Permite download automático de processos e peças judiciais via SOAP + certificado digital A1, contornando bloqueios PDPJ que afetam acesso via datacenter/VPS.

## Instalação

```bash
pip install -r requirements_mni.txt
```

## Uso Rápido

```python
from pje_mni_client import PJeMNIClient
from pathlib import Path

# Inicializar cliente
client = PJeMNIClient(
    cert_path="/caminho/seu/certificado.pfx",
    cert_password="sua_senha_aqui"
)

# Consultar processo
processo = client.consultar_processo("0001234567890123456789")
print(f"Documentos encontrados: {len(processo.documentos)}")

# Baixar todos os documentos
client.baixar_processo_completo(
    "0001234567890123456789",
    dest_dir=Path("./downloads")
)
```

## Operações Disponíveis

### `consultar_processo(nr_processo: str) -> Processo`
Retorna processo com lista de documentos (IDs, nomes, tipos MIME).

### `baixar_documento(id_documento: str) -> Documento`
Baixa conteúdo de um documento específico em base64.

### `baixar_processo_completo(nr_processo: str, dest_dir: Path) -> None`
Baixa processo e salva todos os documentos em pasta local como PDF.

### `consultar_avisos_pendentes() -> List[Dict]`
Retorna notificações pendentes do PJe.

## Ambiente

Configure via variáveis de ambiente:

```bash
export PJE_CERT_PATH="/caminho/cert.pfx"
export PJE_CERT_PWD="senha"
```

Ou passe diretamente no construtor do `PJeMNIClient`.

## Endpoints

- **Produção**: `https://mni-client.prd.cnj.cloud/` (padrão)
- **Staging**: `https://mni-client.stg.cnj.cloud/`

Altere via parâmetro `endpoint` no construtor.

## Peculiaridades TRT-1

- `consultarProcesso` retorna metadados, mas documentos são vazios até o primeiro acesso
- `consultarTeorComunicacao` às vezes falha em base64 malformado — implementa retry automático
- IP/sessão pode ser throttled após 50 reqs/min

## Troubleshooting

**Erro de certificado inválido:**
Verifique se o `.pfx` é PKCS12 e a senha está correta.

**Bloqueio IP:**
Erro 403 no endpoint MNI indica que o IP foi flagado. Espere 30min ou use IP diferente.

**Documento com conteúdo vazio:**
Normal se documento foi produzido há menos de 10 min. MNI propaga com lag.

## Referências

- [Documentação PJe MNI](https://docs.pje.jus.br/servicos-auxiliares/servico-mni-client/)
- [CNJ Integração](https://www.cnj.jus.br/integracao-para-os-tribunais/)
- [TRT-1 Acesso Automatizado](https://www.trt1.jus.br/acesso-automatizado-por-sistemas-externos)
