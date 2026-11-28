"""Leitura, normalização e contagem de textos gregos (HELLAS-Q)."""
import json
import re
import unicodedata
from pathlib import Path

from lxml import etree

PASTA_CORPUS = Path(__file__).parent / "corpus"
TEI = "http://www.tei-c.org/ns/1.0"

# Nome exibido -> pasta dentro de corpus/
AUTORES = {
    "Safo de Lesbos": "safo",
    "Anacreonte": "anacreonte",
    "Cáriton de Afrodísias": "cariton",
    "Xenofonte de Éfeso": "xenofonte_efeso",
}

# Letras gregas (básicas, estendidas/politônicas) e sinais combinantes
PALAVRA_GREGA = re.compile(r"[\u0300-\u036F\u0370-\u03FF\u1F00-\u1FFF]+")


def normalizar(palavra: str) -> str:
    """Tira acentos/espíritos, passa para minúsculas e unifica o sigma final.
    Ex.: 'ἔρως' -> 'ερωσ'; 'Ἔρωτος' -> 'ερωτοσ'."""
    decomposta = unicodedata.normalize("NFD", palavra)
    sem_marcas = "".join(c for c in decomposta if unicodedata.category(c) != "Mn")
    return sem_marcas.lower().replace("ς", "σ")


GREGO = r"[\u0300-\u036F\u0370-\u03FF\u1F00-\u1FFF]"
SINAIS_EDITORIAIS = "[]⟨⟩†*"


def limpar_editorial(texto: str) -> str:
    """Tira as marcas de edição crítica (comuns em fragmentos de Safo, Anacreonte etc.)
    para não partir as palavras: ἐπ[ὶ τόνδ]ε -> ἐπὶ τόνδε; ἴθε-⏎ρος -> ἴθερος;
    πόλ{ε}ις -> πόλις ({...} = letras que o editor manda apagar)."""
    texto = re.sub(r"-[ \t]*\n[ \t]*", "", texto)            # palavra quebrada no fim do verso
    texto = re.sub(r"\{[^}]*\}", "", texto)                     # letras apagadas pelo editor
    sinais = "".join(re.escape(c) for c in SINAIS_EDITORIAIS)
    texto = re.sub(rf"(?<={GREGO})[{sinais}]+(?={GREGO})", "", texto)  # dentro da palavra: junta
    return re.sub(rf"[{sinais}]", " ", texto)                   # fora: vira espaço


def tokenizar(texto: str) -> list[str]:
    texto = limpar_editorial(unicodedata.normalize("NFC", texto))
    return PALAVRA_GREGA.findall(texto)


MISTURA_NO_MEIO = re.compile(rf"\S*{GREGO}[A-Za-z0-9]+{GREGO}\S*")


def suspeitos(texto: str) -> list[str]:
    """Palavras com letra latina ou número NO MEIO de letras gregas
    (ex.: 'ἀρις1τεὺς'): quase sempre erro de digitação ou de cópia.
    Números de verso no começo ('4.τοὶς') e notas no fim ('ἔνη1') são ignorados."""
    return [m.group(0).strip(".,;:·[]()‘’“”") for m in MISTURA_NO_MEIO.finditer(texto)]


def passagem(obra: str, texto: str, genero: str = "") -> dict:
    return {"obra": obra, "genero": genero, "tokens": tokenizar(texto),
            "suspeitos": suspeitos(texto)}


def _carregar_json_tolerante(bruto: str):
    """Aceita JSON correto e também dois jeitos comuns de 'quase JSON':
    textos entre aspas triplas (\"\"\"...\"\"\") e objetos soltos sem o [ ] em volta."""
    try:
        return json.loads(bruto)
    except json.JSONDecodeError:
        pass
    bruto = re.sub(r'"""(.*?)"""', lambda m: json.dumps(m.group(1), ensure_ascii=False),
                   bruto, flags=re.S)
    try:
        return json.loads(bruto)
    except json.JSONDecodeError:
        return json.loads("[" + bruto.strip().rstrip(",") + "]")


def ler_json(caminho: Path) -> list[dict]:
    """Lê um JSON com uma lista de passagens: [{"obra": ..., "texto": ...}, ...]."""
    dados = _carregar_json_tolerante(caminho.read_text(encoding="utf-8-sig"))
    if isinstance(dados, dict):
        dados = dados.get("passagens", [dados])
    return [passagem(item.get("obra") or caminho.stem, item.get("texto", ""),
                     item.get("genero", "")) for item in dados]


def ler_xml(caminho: Path) -> str:
    """Extrai o texto grego de um arquivo TEI, ignorando notas."""
    arvore = etree.parse(str(caminho))
    etree.strip_elements(arvore, f"{{{TEI}}}note", with_tail=False)
    ns = {"tei": TEI}
    # Muitos arquivos trazem edição e tradução; ficamos só com a edição grega.
    partes = arvore.xpath("//tei:div[@type='edition']", namespaces=ns)
    if not partes:
        partes = arvore.xpath("//tei:text", namespaces=ns) or [arvore.getroot()]
    return " ".join(" ".join(p.itertext()) for p in partes)


def carregar_autor(pasta: str):
    """Lê todos os arquivos da pasta de um autor.
    Devolve (passagens, avisos): cada passagem tem obra, gênero e tokens."""
    passagens, avisos = [], []
    for arq in sorted((PASTA_CORPUS / pasta).glob("*")):
        sufixo = arq.suffix.lower()
        inicio = len(passagens)
        try:
            if sufixo == ".txt" and arq.name != "LEIA-ME.txt":
                texto = arq.read_text(encoding="utf-8-sig", errors="ignore")
                passagens.append(passagem(arq.stem, texto))
            elif sufixo == ".xml":
                passagens.append(passagem(arq.stem, ler_xml(arq)))
            elif sufixo == ".json":
                passagens += ler_json(arq)
            novos = passagens[inicio:]
            for p in novos:
                if p["suspeitos"]:
                    avisos.append(f"{arq.name} · {p['obra']}: possível erro de digitação em "
                                  + ", ".join(p["suspeitos"][:5]))
        except Exception as erro:  # arquivo malformado: avisa e segue
            avisos.append(f"Não consegui ler {arq.name}: {erro}")
    return passagens, avisos


# Famílias de formas que "valem como a mesma palavra" no modo Variantes.
# "formas": comparadas sem acentos, espíritos ou maiúsculas.
# "exatas": comparadas COM acentos (para separar homógrafos, ex.: ἔρῳ 'ao amor' x ἐρῶ 'amo').
# Para incluir outra palavra e seus dialetos, copie o bloco e edite as formas.
FAMILIAS = [
    {
        "nome": "ἔρως",
        "formas": {"ερωσ", "ερωτοσ", "ερωτι", "ερωτα", "ερωτεσ", "ερωτασ",  # ático/jônico/dórico
                   "εροσ", "ερον", "εροι"},                               # eólico (Safo)
        "exatas": {"ἔρῳ"},                                                 # dativo eólico
        # Ficam de fora de propósito: ἐρωτικός, ἐρώμενος, ἐρᾶν/ἐρῶ... (outras palavras da
        # família) e ἐρωτῶν/ἐρώτων (confundem com ἐρωτάω, 'perguntar').
    },
]


def achar_familia(alvo_norm: str):
    for familia in FAMILIAS:
        if alvo_norm in familia["formas"]:
            return familia
    return None


def montar_testes(busca: str, modo: str):
    """Cria, para cada forma digitada (separadas por espaço, vírgula ou |),
    uma função que diz se um token corresponde.
    Modos: 'Forma exata', 'Variantes dialetais' e radical (qualquer outro valor)."""
    testes = []
    for palavra in re.split(r"[\s,;|]+", busca):
        alvo = normalizar(palavra)
        if not alvo:
            continue
        if modo == "Forma exata":
            testes.append(lambda tok, norm, alvo=alvo: norm == alvo)
            continue
        if modo == "Variantes dialetais":
            familia = achar_familia(alvo)
            if familia:
                testes.append(lambda tok, norm, f=familia: norm in f["formas"]
                              or unicodedata.normalize("NFC", tok).lower() in f["exatas"])
                continue
            # palavra sem família cadastrada: cai no radical
        radical = alvo[:-1] if alvo.endswith("σ") else alvo  # 'ἔρως' -> 'ερω'
        testes.append(lambda tok, norm, radical=radical: norm.startswith(radical))
    return testes


def analisar(passagens: list[dict], busca: str, modo: str, janela: int):
    """Conta ocorrências e monta as concordâncias (palavra com contexto).
    O contexto nunca atravessa o limite de uma passagem."""
    testes = montar_testes(busca, modo)
    total, achados, linhas = 0, 0, []
    for p in passagens:
        tokens = p["tokens"]
        total += len(tokens)
        for i, tok in enumerate(tokens):
            norm = normalizar(tok)
            if any(teste(tok, norm) for teste in testes):
                achados += 1
                linhas.append({
                    "Obra": p["obra"],
                    "Esquerda": " ".join(tokens[max(0, i - janela):i]),
                    "Palavra": tok,
                    "Direita": " ".join(tokens[i + 1:i + 1 + janela]),
                })
    return total, achados, linhas
