# VouSempre

Plataforma de geração de convites digitais personalizados para eventos.

## 🚀 Features

- **Editor de Convites** - Usuários podem subir foto e ajustar posição, zoom e rotação
- **Templates Personalizados** - Admin sobe PNG com transparência como overlay
- **Compartilhamento Nativo** - Web Share API para compartilhar direto no WhatsApp/Instagram
- **Painel Admin** - Gerenciamento de eventos com contagem de convites gerados
- **Autenticação JWT** - Login seguro com bcrypt

## 📋 Requisitos

- Python 3.9+
- pip

## ⚙️ Instalação

```bash
# Clonar repositório
git clone <repo-url>
cd euvou

# Criar ambiente virtual
python -m venv venv

# Ativar ambiente (Windows)
.\venv\Scripts\activate

# Ativar ambiente (Linux/Mac)
source venv/bin/activate

# Instalar dependências
pip install -r requirements.txt
```

## 🏃 Executar

```bash
uvicorn main:app --reload
```

Acesse: http://127.0.0.1:8000

## 🔐 Credenciais Padrão

- **Usuário:** admin
- **Senha:** admin123

⚠️ **Altere a senha em produção!**

## 📁 Estrutura

```
euvou/
├── main.py              # Backend FastAPI
├── requirements.txt     # Dependências Python
├── database.db          # SQLite (gerado automaticamente)
├── static/
│   └── uploads/         # Templates dos eventos
└── templates/
    ├── landing.html     # Página inicial pública
    ├── login.html       # Login admin
    ├── admin.html       # Painel administrativo
    └── index.html       # Editor de convites
```

## 🔧 Variáveis de Ambiente

| Variável | Descrição | Padrão |
|----------|-----------|--------|
| `JWT_SECRET` | Chave secreta para JWT | `your-secret-key-change-in-production` |

## 📱 URLs

| Rota | Descrição |
|------|-----------|
| `/` | Landing page com eventos |
| `/admin` | Painel administrativo |
| `/admin/login` | Login |
| `/{empresa}/{evento}` | Editor de convites |

## 🛠️ Stack

- **Backend:** FastAPI + SQLModel + SQLite
- **Frontend:** HTML5 + TailwindCSS + Vanilla JS
- **Auth:** JWT + bcrypt

---

Desenvolvido por **Captando**
