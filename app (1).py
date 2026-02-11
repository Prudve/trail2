import sqlite3
import random
import string
import smtplib
from email.mime.text import MIMEText
from flask import Flask, render_template, request, jsonify, session, redirect, url_for

app = Flask(__name__)
app.secret_key = 'campus_connect_secret_key'

# =======================================================
# 🟢 CONFIGURATION (PASTE YOUR KEYS HERE)
# =======================================================

MY_EMAIL = "manivg1111@gmail.com"        
MY_APP_PASS = "uadm ewtg npds qqpx"      

# =======================================================

def get_db():
    conn = sqlite3.connect('campus.db')
    conn.row_factory = sqlite3.Row
    return conn

# --- REAL EMAIL SENDER ---
def send_email_otp(target_email, otp):
    try:
        msg = MIMEText(f"Welcome to CampusConnect!\n\nYour OTP is: {otp}\n\nDo not share this.")
        msg['Subject'] = "CampusConnect Verification"
        msg['From'] = MY_EMAIL
        msg['To'] = target_email

        server = smtplib.SMTP_SSL('smtp.gmail.com', 465)
        server.login(MY_EMAIL, MY_APP_PASS)
        server.sendmail(MY_EMAIL, target_email, msg.as_string())
        server.quit()
        return True
    except Exception as e:
        print(f"Email Error: {e}")
        return False

# --- ROUTES ---

@app.route('/')
def index():
    if 'user_id' in session: return render_template('dashboard.html', username=session['username'])
    return render_template('login.html')

@app.route('/api/signup', methods=['POST'])
def signup():
    data = request.json
    email = data.get('email', '').strip().lower()
    phone = data.get('phone', '').strip()
    
    # Validation
    if not email.endswith('@student.nitw.ac.in'):
        return jsonify({'error': 'Invalid Email! Use @student.nitw.ac.in'}), 400
    
    # Generate OTP
    otp = ''.join(random.choices(string.digits, k=6))
    
    # Store Temp
    session['temp_user'] = data
    session['temp_user']['otp'] = otp
    
    # Send Email
    if send_email_otp(email, otp):
        return jsonify({'message': 'OTP Sent to Email!'})
    else:
        # Fallback for demo if internet is bad
        print(f"⚠️ DEBUG OTP: {otp}") 
        return jsonify({'message': 'OTP Sent (Check Console)'})

@app.route('/api/verify', methods=['POST'])
def verify():
    data = request.json
    temp = session.get('temp_user')
    
    if not temp: return jsonify({'error': 'Session expired'}), 400

    if temp['otp'] == data['otp']:
        try:
            conn = get_db()
            conn.execute('INSERT INTO users (username, password, email, phone) VALUES (?, ?, ?, ?)',
                         (temp['username'], temp['password'], temp['email'], temp['phone']))
            conn.commit()
            conn.close()
            return jsonify({'message': 'Account Created!'})
        except:
            return jsonify({'error': 'User already exists!'}), 400
    return jsonify({'error': 'Invalid OTP'}), 400

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    conn = get_db()
    user = conn.execute('SELECT * FROM users WHERE username=? AND password=?', (data['username'], data['password'])).fetchone()
    conn.close()
    if user:
        session['user_id'] = user['id']
        session['username'] = user['username']
        return jsonify({'message': 'Success'})
    return jsonify({'error': 'Invalid Credentials'}), 401

@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')

# --- MARKETPLACE ROUTES ---

@app.route('/api/items')
def get_items():
    cat = request.args.get('type')
    conn = get_db()
    
    # LOGIC: Only show items that are 'Available'
    if cat == 'wanted':
        items = conn.execute('SELECT items.*, users.username as owner FROM items JOIN users ON items.owner_id = users.id WHERE category="Wanted" AND status="Available"').fetchall()
    elif cat == 'home':
        items = conn.execute('SELECT items.*, users.username as owner FROM items JOIN users ON items.owner_id = users.id WHERE category!="Wanted" AND status="Available"').fetchall()
    else:
        items = conn.execute('SELECT items.*, users.username as owner FROM items JOIN users ON items.owner_id = users.id WHERE category=? AND status="Available"', (cat,)).fetchall()
    
    conn.close()
    return jsonify([dict(ix) for ix in items])

@app.route('/api/add_item', methods=['POST'])
def add_item():
    if 'user_id' not in session: return jsonify({'error': 'Login first'}), 401
    data = request.json
    conn = get_db()
    conn.execute('INSERT INTO items (owner_id, name, price, category, description) VALUES (?, ?, ?, ?, ?)',
                 (session['user_id'], data['name'], data['price'], data['category'], data['desc']))
    conn.commit()
    conn.close()
    return jsonify({'message': 'Item Listed!'})

@app.route('/api/make_request', methods=['POST'])
def make_request():
    if 'user_id' not in session: return jsonify({'error': 'Login first'}), 401
    data = request.json
    item_id = data.get('item_id')
    
    conn = get_db()
    item = conn.execute('SELECT * FROM items WHERE id=?', (item_id,)).fetchone()
    
    if not item: return jsonify({'error': 'Item not found'}), 404
    if item['owner_id'] == session['user_id']: return jsonify({'error': 'Cannot request your own item'}), 400
    
    existing = conn.execute('SELECT * FROM requests WHERE item_id=? AND requester_id=?', (item_id, session['user_id'])).fetchone()
    if existing: return jsonify({'error': 'Already requested!'}), 400

    conn.execute('INSERT INTO requests (item_id, requester_id, owner_id) VALUES (?, ?, ?)',
                 (item_id, session['user_id'], item['owner_id']))
    conn.commit()
    conn.close()
    return jsonify({'message': 'Request Sent! Wait for approval.'})

@app.route('/api/my_requests')
def my_requests():
    if 'user_id' not in session: return jsonify({'error': 'Login first'}), 401
    uid = session['user_id']
    conn = get_db()
    
    # Incoming: Requests for MY items
    incoming = conn.execute('''
        SELECT requests.id, requests.status, items.name, items.id as item_id, users.username as requester, users.phone as contact
        FROM requests 
        JOIN items ON requests.item_id = items.id 
        JOIN users ON requests.requester_id = users.id
        WHERE requests.owner_id = ?
    ''', (uid,)).fetchall()

    # Outgoing: Requests I sent
    outgoing = conn.execute('''
        SELECT requests.id, requests.status, items.name, users.username as owner, users.phone as contact
        FROM requests 
        JOIN items ON requests.item_id = items.id 
        JOIN users ON requests.owner_id = users.id
        WHERE requests.requester_id = ?
    ''', (uid,)).fetchall()

    conn.close()
    return jsonify({'incoming': [dict(ix) for ix in incoming], 'outgoing': [dict(ix) for ix in outgoing]})

# --- THE CRITICAL LOGIC FIX ---
@app.route('/api/handle_request', methods=['POST'])
def handle_request():
    if 'user_id' not in session: return jsonify({'error': 'Login first'}), 401
    data = request.json
    status = data.get('status') # 'Accepted' or 'Rejected'
    req_id = data.get('req_id')
    item_id = data.get('item_id')

    conn = get_db()
    
    if status == 'Accepted':
        # 1. Accept THIS request
        conn.execute('UPDATE requests SET status="Accepted" WHERE id=?', (req_id,))
        
        # 2. Mark Item as SOLD (So it disappears from lists)
        conn.execute('UPDATE items SET status="Sold" WHERE id=?', (item_id,))
        
        # 3. Reject ALL OTHER requests for this item automatically
        conn.execute('UPDATE requests SET status="Rejected" WHERE item_id=? AND id!=?', (item_id, req_id))
        
        msg = "Request Accepted! Item marked as Sold."
    else:
        # Just reject this one request
        conn.execute('UPDATE requests SET status="Rejected" WHERE id=?', (req_id,))
        msg = "Request Rejected."

    conn.commit()
    conn.close()
    return jsonify({'message': msg})

def init_db():
    conn = get_db()
    conn.execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, password TEXT, email TEXT UNIQUE, phone TEXT)')
    conn.execute('CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER, name TEXT, price INTEGER, category TEXT, description TEXT, status TEXT DEFAULT "Available", FOREIGN KEY(owner_id) REFERENCES users(id))')
    conn.execute('CREATE TABLE IF NOT EXISTS requests (id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER, requester_id INTEGER, owner_id INTEGER, status TEXT DEFAULT "Pending", FOREIGN KEY(item_id) REFERENCES items(id))')
    conn.commit()
    conn.close()

if __name__ == '__main__':
    init_db()
    app.run(debug=True, port=5000)