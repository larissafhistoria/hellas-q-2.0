# HELLAS-Q (Flask)

1. Python 3.10+ e `pip install -r requirements.txt`
2. Coloque os textos gregos (.txt UTF-8 ou .xml TEI) em `corpus/<autor>/`
3. `flask --app app run --debug` e abra http://127.0.0.1:5000

Estrutura: `app.py` (rotas), `texto.py` (leitura e análise), `templates/index.html`, `static/style.css`.
