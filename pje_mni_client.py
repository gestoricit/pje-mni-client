"""
PJe MNI Client - Integração com webservice MNI da CNJ via certificado digital A1.
Permite download automático de processos e peças via SOAP + PKCS12.
"""

import base64
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass

try:
    from zeep import Client, Settings
    from zeep.transports import Transport
    from zeep.wsse.signature import BinarySignature
    import requests
    from requests_pkcs12 import Pkcs12Adapter
except ImportError as e:
    raise ImportError(
        "Instale dependências: pip install zeep requests requests-pkcs12"
    ) from e


logger = logging.getLogger(__name__)


@dataclass
class Documento:
    """Representa um documento/peça do processo."""
    id: str
    nome: str
    tipo_mime: str
    data_producao: Optional[str] = None
    conteudo_b64: Optional[str] = None

    @property
    def conteudo_bytes(self) -> bytes:
        """Decodifica base64 → bytes."""
        if not self.conteudo_b64:
            return b""
        return base64.b64decode(self.conteudo_b64)

    def salvar(self, dest: Path) -> None:
        """Salva documento em arquivo."""
        dest.parent.mkdir(parents=True, exist_ok=True)
        with open(dest, "wb") as f:
            f.write(self.conteudo_bytes)
        logger.info(f"Documento salvo: {dest}")


@dataclass
class Processo:
    """Representa um processo judicial."""
    numero: str
    situacao: str
    documentos: List[Documento]


class PJeMNIClient:
    """Cliente SOAP para integração com MNI PJe da CNJ."""

    # Endpoints oficiais CNJ
    ENDPOINT_PRD = "https://mni-client.prd.cnj.cloud/"
    ENDPOINT_STG = "https://mni-client.stg.cnj.cloud/"
    WSDL_CNJ = "https://www.cnj.jus.br/images/dti/Comite_Gestao_TIC/Modelo_Nacional_Interoperabilidade/versao_07_07_2014/servico-intercomunicacao-2.2.2.wsdl"

    def __init__(
        self,
        cert_path: str,
        cert_password: str,
        endpoint: str = ENDPOINT_PRD,
        wsdl_url: str = WSDL_CNJ,
        timeout: int = 30,
    ):
        """
        Inicializa cliente MNI.

        Args:
            cert_path: Caminho para arquivo .pfx (certificado A1)
            cert_password: Senha do certificado (str ou bytes)
            endpoint: URL base do MNI (padrão: produção)
            wsdl_url: URL do WSDL da CNJ
            timeout: Timeout para requisições (segundos)
        """
        self.cert_path = Path(cert_path)
        if not self.cert_path.exists():
            raise FileNotFoundError(f"Certificado não encontrado: {cert_path}")

        if isinstance(cert_password, str):
            cert_password = cert_password.encode()
        self.cert_password = cert_password

        self.endpoint = endpoint.rstrip("/")
        self.timeout = timeout

        # Configurar sessão requests com cert PKCS12
        self._session = self._build_session()

        # Cliente SOAP com transporte autenticado
        settings = Settings(strict=False, xml_huge_tree=True)
        transport = Transport(session=self._session, timeout=timeout)
        self.client = Client(wsdl=wsdl_url, settings=settings, transport=transport)

        logger.info(f"PJeMNIClient inicializado: {endpoint}")

    def _build_session(self) -> requests.Session:
        """Constrói sessão requests com certificado PKCS12."""
        session = requests.Session()
        adapter = Pkcs12Adapter(
            pkcs12_filename=str(self.cert_path),
            pkcs12_password=self.cert_password,
        )
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    def consultar_processo(self, nr_processo: str) -> Processo:
        """
        Consulta informações de um processo.

        Args:
            nr_processo: Número do processo (ex: '0001234567890123456789')

        Returns:
            Objeto Processo com lista de documentos
        """
        logger.info(f"Consultando processo: {nr_processo}")

        try:
            resultado = self.client.service.consultarProcesso(
                nrProcesso=nr_processo
            )
        except Exception as e:
            logger.error(f"Erro ao consultar processo {nr_processo}: {e}")
            raise

        # Parse resposta SOAP
        documentos = []
        if resultado and hasattr(resultado, "documentos"):
            for doc in resultado.documentos:
                documentos.append(
                    Documento(
                        id=doc.get("id", ""),
                        nome=doc.get("nome", ""),
                        tipo_mime=doc.get("tipoMime", "application/pdf"),
                        data_producao=doc.get("dataProducao"),
                    )
                )

        processo = Processo(
            numero=nr_processo,
            situacao=resultado.get("situacao", "") if resultado else "",
            documentos=documentos,
        )

        logger.info(f"Processo carregado: {len(documentos)} documento(s)")
        return processo

    def baixar_documento(self, id_documento: str) -> Documento:
        """
        Baixa conteúdo de um documento específico.

        Args:
            id_documento: ID do documento (retornado por consultarProcesso)

        Returns:
            Objeto Documento com conteudo_b64 preenchido
        """
        logger.info(f"Baixando documento: {id_documento}")

        try:
            resultado = self.client.service.consultarTeorComunicacao(
                idDocumento=id_documento
            )
        except Exception as e:
            logger.error(f"Erro ao baixar documento {id_documento}: {e}")
            raise

        # Assume que retorna base64 direto ou em campo específico
        conteudo_b64 = (
            resultado
            if isinstance(resultado, str)
            else resultado.get("conteudo", "")
        )

        doc = Documento(
            id=id_documento,
            nome=f"doc_{id_documento}",
            tipo_mime="application/pdf",
            conteudo_b64=conteudo_b64,
        )

        logger.info(f"Documento baixado: {len(doc.conteudo_bytes)} bytes")
        return doc

    def baixar_processo_completo(self, nr_processo: str, dest_dir: Path) -> None:
        """
        Baixa processo e salva todos os documentos em pasta local.

        Args:
            nr_processo: Número do processo
            dest_dir: Diretório destino
        """
        processo = self.consultar_processo(nr_processo)
        dest_dir = Path(dest_dir) / nr_processo
        dest_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"Baixando {len(processo.documentos)} documento(s) em {dest_dir}")

        for doc in processo.documentos:
            try:
                doc_com_conteudo = self.baixar_documento(doc.id)
                # Sanitizar nome do arquivo
                nome_seguro = "".join(
                    c if c.isalnum() or c in "._- " else "_"
                    for c in doc_com_conteudo.nome
                )
                dest_file = dest_dir / f"{nome_seguro}.pdf"
                doc_com_conteudo.salvar(dest_file)
            except Exception as e:
                logger.error(f"Erro ao baixar {doc.id}: {e}")

        logger.info(f"Processo {nr_processo} baixado completamente")

    def consultar_avisos_pendentes(self) -> List[Dict]:
        """Consulta notificações pendentes."""
        logger.info("Consultando avisos pendentes")
        try:
            resultado = self.client.service.consultarAvisosPendentes()
            return resultado.get("avisos", []) if resultado else []
        except Exception as e:
            logger.error(f"Erro ao consultar avisos: {e}")
            return []


if __name__ == "__main__":
    # Exemplo de uso
    import os

    logging.basicConfig(level=logging.INFO)

    # Credentials
    CERT_PATH = os.getenv("PJE_CERT_PATH", "/caminho/cert.pfx")
    CERT_PWD = os.getenv("PJE_CERT_PWD", "senha")
    NR_PROCESSO = "0001234567890123456789"

    try:
        client = PJeMNIClient(CERT_PATH, CERT_PWD)
        processo = client.consultar_processo(NR_PROCESSO)
        print(f"\nProcesso: {processo.numero}")
        print(f"Documentos: {len(processo.documentos)}")
        for doc in processo.documentos:
            print(f"  - {doc.nome} ({doc.tipo_mime})")

        # Baixar tudo
        client.baixar_processo_completo(NR_PROCESSO, Path("./downloads"))
    except Exception as e:
        logger.error(f"Erro: {e}", exc_info=True)
