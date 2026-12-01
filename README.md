# Kaneki Downloader

Backend Flask + frontend HTML para baixar vídeos do YouTube.

## Estrutura

```
kaneki-downloader/
├── app.py           # backend Flask
├── index.html       # frontend
├── kaneki.png       # logo (adicione você mesmo)
├── requirements.txt
├── Procfile         # para o Render
└── .gitignore
```

## Como subir no Render

1. Suba este repositório no GitHub
2. Acesse https://render.com e crie um novo **Web Service**
3. Conecte o repositório
4. Configurações:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn app:app`
   - **Environment:** Python 3
5. Deploy

## Depois do deploy

Abra `index.html` e troque a linha:

```js
const API_BASE = "https://SEU-APP.onrender.com";
```

...pela URL real que o Render te deu.

## Como hospedar o frontend

- GitHub Pages (grátis)
- Netlify Drop (arrasta a pasta)
- Ou só abre o index.html localmente mesmo

## Teste local

```bash
pip install flask flask-cors yt-dlp gunicorn
python app.py
```

Acessa http://localhost:5000
