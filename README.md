# FraudLens — AI Investment Scam Detector

## Step 1 — Install Dependencies
pip install flask flask-mysqldb bcrypt requests

## Step 2 — Setup MySQL
- Open WAMP → make sure icon is green
- Go to http://localhost/phpmyadmin
- Click SQL tab → paste contents of schema.sql → click Go
- You should see scamguard_db in the left sidebar

## Step 3 — Add Groq API Key
- Go to https://console.groq.com
- Sign up → API Keys → Create Key
- Copy the key (starts with gsk_...)
- Open app.py → find line 19 → replace:
  GROQ_API_KEY = 'paste your key here'

## Step 4 — Update MySQL Password (if needed)
In app.py:
  app.config['MYSQL_PASSWORD'] = ''
If your MySQL has a password, add it inside the quotes.
WAMP default = leave empty.

## Step 5 — Run
python app.py
Open http://127.0.0.1:5000 in your browser

## Project Structure
```
scamguard/
├── app.py               ← Flask backend
├── schema.sql           ← MySQL tables
├── requirements.txt     ← Python packages
└── templates/
    ├── base.html        ← Shared layout
    ├── login.html       ← Login page
    ├── register.html    ← Register page
    ├── dashboard.html   ← Home after login
    ├── analyze.html     ← Main tool page
    ├── history.html     ← All past analyses
    └── detail.html      ← Single analysis report
```
