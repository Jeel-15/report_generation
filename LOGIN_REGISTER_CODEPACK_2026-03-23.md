# Login and Registration Logic - Code Pack

This file contains all key login and registration logic from backend and frontend templates.

## 1) Auth API Logic
Source: flask_app/routes/auth.py

```python
import os
import jwt
import datetime
from flask import Blueprint, request, jsonify
from functools import wraps
from models.user import User

auth_bp = Blueprint('auth', __name__)

def generate_token(user_id, role):
    payload = {
        'userId': str(user_id),
        'role': role,
        'exp': datetime.datetime.utcnow() + datetime.timedelta(days=7),
        'iat': datetime.datetime.utcnow()
    }
    secret = os.getenv('JWT_SECRET', 'fallback_secret')
    return jwt.encode(payload, secret, algorithm='HS256')

def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None
        if 'Authorization' in request.headers:
            parts = request.headers['Authorization'].split(" ")
            if len(parts) == 2 and parts[0] == 'Bearer':
                token = parts[1]

        if not token:
            return jsonify({'message': 'Authorization token is missing!'}), 401

        try:
            secret = os.getenv('JWT_SECRET', 'fallback_secret')
            data = jwt.decode(token, secret, algorithms=['HS256'])
            current_user = User.objects(id=data['userId']).first()
            if not current_user:
                return jsonify({'message': 'User no longer exists'}), 401
        except Exception as e:
            return jsonify({'message': 'Token is invalid!', 'error': str(e)}), 401

        return f(current_user, *args, **kwargs)
    return decorated

@auth_bp.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    if not data or not data.get('email') or not data.get('password'):
        return jsonify({'message': 'Please provide email and password'}), 400

    user = User.objects(email=data.get('email').strip().lower()).first()
    if not user:
        return jsonify({'message': 'Invalid credentials'}), 401

    if not user.isActive:
        return jsonify({'message': 'Account is disabled. Contact admin.'}), 401

    if not user.check_password(data.get('password')):
        return jsonify({'message': 'Invalid credentials'}), 401

    token = generate_token(user.id, user.role)

    user_dict = {
        '_id': str(user.id),
        'email': user.email,
        'name': user.name,
        'role': user.role,
        'profileCompleted': user.profileCompleted
    }

    return jsonify({
        'token': token,
        'user': user_dict
    }), 200

@auth_bp.route('/register', methods=['POST'])
def register():
    data = request.get_json()
    if not data:
        return jsonify({'message': 'Request body is required'}), 400

    name = str(data.get('name', '')).strip()
    email = str(data.get('email', '')).strip().lower()
    password = str(data.get('password', ''))

    if not name or not email or not password:
        return jsonify({'message': 'Name, email and password are required'}), 400

    if User.objects(email=email).first():
        return jsonify({'message': 'Email already registered'}), 400

    user = User(
        name=name,
        email=email,
        role='student',
        profileCompleted=False
    )
    user.set_password(password)
    user.save()

    token = generate_token(user.id, user.role)
    return jsonify({
        'token': token,
        'user': {
            '_id': str(user.id),
            'email': user.email,
            'name': user.name,
            'role': user.role,
            'profileCompleted': user.profileCompleted
        }
    }), 201

@auth_bp.route('/me', methods=['GET'])
@token_required
def get_me(current_user):
    user_dict = {
        '_id': str(current_user.id),
        'email': current_user.email,
        'name': current_user.name,
        'role': current_user.role,
        'profileCompleted': current_user.profileCompleted,
        'isActive': current_user.isActive,
        'villageCityName': current_user.villageCityName,
        'tehsil': current_user.tehsil,
        'district': current_user.district,
        'state': current_user.state,
        'phone': current_user.phone,
        'whatsapp': current_user.whatsapp,
        'rollNumber': current_user.rollNumber,
        'enrollmentNumber': current_user.enrollmentNumber,
        'supervisorName': current_user.supervisorName,
        'supervisorContact': current_user.supervisorContact,
        'degree': {
            '_id': str(current_user.degree.id),
            'name': current_user.degree.name,
        } if current_user.degree else None,
        'major': {
            '_id': str(current_user.major.id),
            'name': current_user.major.name,
            'reportLanguage': current_user.major.reportLanguage,
        } if current_user.major else None,
        'college': {
            '_id': str(current_user.college.id),
            'name': current_user.college.name,
            'logo': current_user.college.logo,
        } if current_user.college else None,
        'university': {
            '_id': str(current_user.university.id),
            'name': current_user.university.name,
        } if current_user.university else None,
        'industry': {
            '_id': str(current_user.industry.id),
            'name': current_user.industry.name,
            'logo': current_user.industry.logo,
        } if current_user.industry else None,
    }
    return jsonify(user_dict), 200
```

---

## 2) User Model Password Logic
Source: flask_app/models/user.py

```python
from mongoengine import Document, StringField, BooleanField, DateTimeField, ReferenceField
import datetime
import bcrypt

class User(Document):
    meta = {'collection': 'users', 'strict': False}

    email = StringField(required=True, unique=True)
    password = StringField(required=True)
    role = StringField(choices=('student', 'admin'), default='student')
    isActive = BooleanField(default=True)

    name = StringField(required=True)
    villageCityName = StringField(default='')
    tehsil = StringField(default='')
    district = StringField(default='')
    state = StringField(default='')
    phone = StringField(default='')
    whatsapp = StringField(default='')

    university = ReferenceField('University')
    college = ReferenceField('College')
    degree = ReferenceField('Degree')
    major = ReferenceField('Major')
    rollNumber = StringField(default='')
    enrollmentNumber = StringField(default='')

    industry = ReferenceField('Industry')
    supervisorName = StringField(default='')
    supervisorContact = StringField(default='')

    profileCompleted = BooleanField(default=False)

    createdAt = DateTimeField(default=datetime.datetime.utcnow)
    updatedAt = DateTimeField(default=datetime.datetime.utcnow)

    def set_password(self, password):
        salt = bcrypt.gensalt(12)
        self.password = bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')

    def check_password(self, password):
        return bcrypt.checkpw(password.encode('utf-8'), self.password.encode('utf-8'))
```

---

## 3) Login Page UI + API Call
Source: flask_app/templates/login.html

```html
<form id="loginForm">
    <div class="mb-3">
        <label for="email" class="form-label">Email address</label>
        <input type="email" class="form-control" id="email" required>
    </div>

    <div class="mb-3">
        <label for="password" class="form-label">Password</label>
        <input type="password" class="form-control" id="password" required>
    </div>

    <button type="submit" class="btn btn-primary w-100 mt-3" id="loginBtn">Login</button>
</form>
```

```javascript
document.getElementById('loginForm').addEventListener('submit', async (e) => {
    e.preventDefault();

    const email = document.getElementById('email').value;
    const password = document.getElementById('password').value;
    const btn = document.getElementById('loginBtn');
    const alertBox = document.getElementById('loginAlert');

    btn.disabled = true;
    btn.innerHTML = '<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span> Logging in...';
    alertBox.classList.add('d-none');

    try {
        const res = await fetch('/api/auth/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email, password })
        });

        const data = await res.json();

        if (res.ok) {
            localStorage.setItem('token', data.token);
            localStorage.setItem('user', JSON.stringify(data.user));

            if (data.user.role === 'admin') {
                window.location.href = '/admin/dashboard';
            } else {
                window.location.href = '/student/dashboard';
            }
        } else {
            alertBox.textContent = data.message || 'Login failed';
            alertBox.classList.remove('d-none');
        }
    } catch (err) {
        alertBox.textContent = 'Network error occurred. Please check server.';
        alertBox.classList.remove('d-none');
    } finally {
        btn.disabled = false;
        btn.innerHTML = 'Login';
    }
});
```

---

## 4) Registration Page UI + API Call
Source: flask_app/templates/register.html

```html
<form id="registerForm">
    <div class="mb-3">
        <label for="name" class="form-label">Full Name</label>
        <input type="text" class="form-control" id="name" required>
    </div>

    <div class="mb-3">
        <label for="email" class="form-label">Email address</label>
        <input type="email" class="form-control" id="email" required>
    </div>

    <div class="mb-3">
        <label for="password" class="form-label">Password</label>
        <input type="password" class="form-control" id="password" minlength="6" required>
    </div>

    <button type="submit" class="btn btn-primary w-100" id="registerBtn">Create Account</button>
</form>
```

```javascript
document.getElementById('registerForm').addEventListener('submit', async (e) => {
    e.preventDefault();

    const payload = {
        name: document.getElementById('name').value.trim(),
        email: document.getElementById('email').value.trim(),
        password: document.getElementById('password').value
    };

    const btn = document.getElementById('registerBtn');
    const alertBox = document.getElementById('registerAlert');

    btn.disabled = true;
    btn.innerHTML = '<span class="spinner-border spinner-border-sm" role="status"></span> Creating account...';
    alertBox.classList.add('d-none');

    try {
        const res = await fetch('/api/auth/register', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        const data = await res.json();

        if (!res.ok) {
            alertBox.textContent = data.message || 'Registration failed';
            alertBox.classList.remove('d-none');
            return;
        }

        localStorage.setItem('token', data.token);
        localStorage.setItem('user', JSON.stringify(data.user));
        window.location.href = '/student/profile';
    } catch (error) {
        alertBox.textContent = 'Network error. Please try again.';
        alertBox.classList.remove('d-none');
    } finally {
        btn.disabled = false;
        btn.innerHTML = 'Create Account';
    }
});
```

---

## 5) Blueprint and Page Routing for Auth Screens

### 5.1 auth blueprint registration
Source: flask_app/app.py

```python
from routes.auth import auth_bp
app.register_blueprint(auth_bp, url_prefix='/api/auth')
```

### 5.2 page routes serving login/register templates
Source: flask_app/routes/pages.py

```python
@pages_bp.route('/')
def home():
    return render_template('login.html')

@pages_bp.route('/login')
def login():
    return render_template('login.html')

@pages_bp.route('/register')
def register():
    return render_template('register.html')
```

---

Prepared for handoff.
Date: 2026-03-23
