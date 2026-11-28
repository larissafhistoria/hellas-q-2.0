"""HELLAS-Q (Flask) — busca de palavras gregas e comparação entre autores.
Para rodar:  flask --app app run --debug"""
import csv
import io
from functools import lru_cache

from flask import Flask, Response, render_template, request

from texto import AUTORES, analisar, carregar_autor

app = Flask(__name__)

MODOS = {"radical": "Radical (prefixo)", "variantes": "Variantes dialetais", "exata": "Forma exata"}


@lru_cache(maxsize=None)
def dados_do_autor(pasta: str):
    """Lê o corpus de um autor uma única vez e guarda em memória."""
    passagens, avisos = carregar_autor(pasta)
    return tuple(passagens), tuple(avisos)


def ler_parametros():
    busca = request.args.get("q", "ἔρως").strip()
    primeira_visita = "q" not in request.args
    escolhidos = [a for a in request.args.getlist("autor") if a in AUTORES]
    if primeira_visita:
        escolhidos = list(AUTORES)
    modo = request.args.get("modo", "radical")
    if modo not in MODOS:
        modo = "radical"
    try:
        janela = min(10, max(2, int(request.args.get("janela", 5))))
    except ValueError:
        janela = 5
    return busca, escolhidos, modo, janela


def calcular(busca, escolhidos, modo, janela):
    resumo, concordancias, avisos = [], {}, []
    for nome in escolhidos:
        passagens, avisos_autor = dados_do_autor(AUTORES[nome])
        avisos += [f"{nome}: {a}" for a in avisos_autor]
        total, achados, conc = analisar(list(passagens), busca, MODOS[modo], janela)
        freq = achados / total * 10_000 if total else 0
        resumo.append({"autor": nome, "total": total, "achados": achados,
                       "freq": round(freq, 2)})
        concordancias[nome] = conc
    maior = max((r["freq"] for r in resumo), default=0)
    for r in resumo:
        r["largura"] = round(r["freq"] / maior * 100) if maior else 0
    return resumo, concordancias, avisos


@app.route("/")
def index():
    busca, escolhidos, modo, janela = ler_parametros()
    resumo, concordancias, avisos = (calcular(busca, escolhidos, modo, janela)
                                     if busca else ([], {}, []))
    return render_template(
        "index.html", busca=busca, autores=list(AUTORES), escolhidos=escolhidos,
        modo=modo, janela=janela,
        resumo=resumo, concordancias=concordancias, avisos=avisos,
        sem_corpus=bool(resumo) and sum(r["total"] for r in resumo) == 0,
    )


@app.route("/csv")
def baixar_csv():
    busca, escolhidos, modo, janela = ler_parametros()
    resumo, _, _ = calcular(busca, escolhidos, modo, janela)
    saida = io.StringIO()
    escritor = csv.writer(saida)
    escritor.writerow(["Autor", "Palavras no corpus", "Ocorrências", "Freq. por 10 mil"])
    for r in resumo:
        escritor.writerow([r["autor"], r["total"], r["achados"], r["freq"]])
    # utf-8-sig para o Excel reconhecer os acentos
    return Response(saida.getvalue().encode("utf-8-sig"), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=hellas_q_frequencias.csv"})


if __name__ == "__main__":
    app.run(debug=True)
