from flask import Flask, render_template, request, jsonify, session, redirect, url_for, flash
from flask_mysqldb import MySQL
import bcrypt
import base64
import json
import requests
from functools import wraps

app = Flask(__name__)
app.secret_key = 'scamguard_secret_2024_change_in_production'

import os

GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# ── MySQL Config ──────────────────────────────────────────────
app.config['MYSQL_HOST'] = 'localhost'
app.config['MYSQL_USER'] = 'root'
app.config['MYSQL_PASSWORD'] = ''
app.config['MYSQL_DB'] = 'scamguard_db'
app.config['MYSQL_CURSORCLASS'] = 'DictCursor'

mysql = MySQL(app)

# ── Groq Config ───────────────────────────────────────────────

GROQ_URL = 'https://api.groq.com/openai/v1/chat/completions'

# ── Auth Decorator ────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

# ══════════════════════════════════════════════════════════════
# AUTH ROUTES
# ══════════════════════════════════════════════════════════════

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name     = request.form['name'].strip()
        email    = request.form['email'].strip()
        password = request.form['password']

        cur = mysql.connection.cursor()
        cur.execute("SELECT id FROM users WHERE email = %s", (email,))
        if cur.fetchone():
            flash('Email already registered.', 'error')
            return render_template('register.html')

        hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        cur.execute("INSERT INTO users (name, email, password) VALUES (%s, %s, %s)",
                    (name, email, hashed))
        mysql.connection.commit()
        cur.close()
        flash('Account created! Please login.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email    = request.form['email'].strip()
        password = request.form['password']

        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM users WHERE email = %s", (email,))
        user = cur.fetchone()
        cur.close()

        if user and bcrypt.checkpw(password.encode(), user['password'].encode()):
            session['user_id']   = user['id']
            session['user_name'] = user['name']
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid email or password.', 'error')

    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ══════════════════════════════════════════════════════════════
# DASHBOARD
# ══════════════════════════════════════════════════════════════

@app.route('/dashboard')
@login_required
def dashboard():
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT id, pitch_text, score, risk_level, created_at
        FROM analyses WHERE user_id = %s
        ORDER BY created_at DESC LIMIT 10
    """, (session['user_id'],))
    analyses = cur.fetchall()

    cur.execute("SELECT COUNT(*) as total FROM analyses WHERE user_id = %s", (session['user_id'],))
    total = cur.fetchone()['total']

    cur.execute("SELECT COUNT(*) as high FROM analyses WHERE user_id = %s AND risk_level IN ('HIGH','CRITICAL')", (session['user_id'],))
    high_risk = cur.fetchone()['high']

    cur.execute("SELECT AVG(score) as avg_score FROM analyses WHERE user_id = %s", (session['user_id'],))
    row = cur.fetchone()
    avg_score = round(row['avg_score']) if row['avg_score'] else 0

    cur.close()
    return render_template('dashboard.html',
        analyses=analyses, total=total,
        high_risk=high_risk, avg_score=avg_score)

# ══════════════════════════════════════════════════════════════
# ANALYZE
# ══════════════════════════════════════════════════════════════

@app.route('/analyze', methods=['GET'])
@login_required
def analyze_page():
    return render_template('analyze.html')

@app.route('/analyze', methods=['POST'])
@login_required
def analyze():
    pitch_text = request.form.get('pitch_text', '').strip()
    image_file = request.files.get('image')

    if not pitch_text and not image_file:
        return jsonify({'error': 'Provide pitch text or an image.'}), 400

    prompt = f"""You are ScamGuard, an AI specialized in detecting investment scams targeting Indian retail investors.
Detect red flags: guaranteed returns, pyramid/MLM, chit fund fraud, urgency tactics, unregistered entities, SEBI/RBI violations.

Analyze this investment pitch:
{f'Pitch text: "{pitch_text}"' if pitch_text else 'No text provided.'}

Respond ONLY in this exact JSON format (no markdown, no backticks, no extra text):
{{
  "score": <0-100 integer, 100 = definite scam>,
  "level": "<LOW|MEDIUM|HIGH|CRITICAL>",
  "summary": "<2-3 sentence plain English summary>",
  "flags": [
    {{
      "phrase": "<risky phrase>",
      "reason": "<why this is a red flag>",
      "severity": "<danger|warn|safe>"
    }}
  ],
  "verdict": "<one clear actionable sentence for the investor>"
}}"""

    try:
        headers = {
            'Authorization': f'Bearer {GROQ_API_KEY}',
            'Content-Type': 'application/json'
        }

        payload = {
            "model": "llama-3.1-8b-instant",
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.3,
            "max_tokens": 1000
        }

        response = requests.post(GROQ_URL, headers=headers, json=payload)
        response.raise_for_status()

        raw = response.json()['choices'][0]['message']['content']
        raw = raw.replace('```json', '').replace('```', '').strip()
        result = json.loads(raw)

        # Save to DB
        cur = mysql.connection.cursor()
        cur.execute("""
            INSERT INTO analyses (user_id, pitch_text, score, risk_level, summary, flags, verdict)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (
            session['user_id'],
            pitch_text[:1000] if pitch_text else '[Image only]',
            result['score'],
            result['level'],
            result['summary'],
            json.dumps(result['flags']),
            result['verdict']
        ))
        mysql.connection.commit()
        result['id'] = cur.lastrowid
        cur.close()

        return jsonify(result)

    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ══════════════════════════════════════════════════════════════
# HISTORY / DETAIL
# ══════════════════════════════════════════════════════════════

@app.route('/history')
@login_required
def history():
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT * FROM analyses WHERE user_id = %s
        ORDER BY created_at DESC
    """, (session['user_id'],))
    analyses = cur.fetchall()
    cur.close()
    return render_template('history.html', analyses=analyses)

@app.route('/analysis/<int:aid>')
@login_required
def analysis_detail(aid):
    cur = mysql.connection.cursor()
    cur.execute("SELECT * FROM analyses WHERE id = %s AND user_id = %s", (aid, session['user_id']))
    analysis = cur.fetchone()
    cur.close()
    if not analysis:
        return redirect(url_for('history'))
    analysis['flags'] = json.loads(analysis['flags'])
    return render_template('detail.html', analysis=analysis)

if __name__ == '__main__':
    app.run(debug=True)