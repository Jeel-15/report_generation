import os
import jwt
import datetime
import re
from flask import Blueprint, request, jsonify
from functools import wraps
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from models.user import User

auth_bp = Blueprint('auth', __name__)
limiter = Limiter(key_func=get_remote_address)


def _validate_password(password):
    if len(password) < 8:
        return 'Password must be at least 8 characters'
    if not re.search(r'[A-Z]', password):
        return 'Password must contain at least one uppercase letter'
    if not re.search(r'[0-9]', password):
        return 'Password must contain at least one number'
    return None


def _validate_email(email):
    pattern = r'^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, email))

def generate_token(user_id, role):
    payload = {
        'userId': str(user_id),
        'role': role,
        'exp': datetime.datetime.utcnow() + datetime.timedelta(days=7),
        'iat': datetime.datetime.utcnow()
    }
    secret = os.getenv('JWT_SECRET')
    if not secret:
        raise RuntimeError('JWT_SECRET environment variable is not set')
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

        secret = os.getenv('JWT_SECRET')
        if not secret:
            raise RuntimeError('JWT_SECRET environment variable is not set')
            
        try:
            data = jwt.decode(token, secret, algorithms=['HS256'])
            current_user = User.objects(id=data['userId']).first()
            if not current_user:
                return jsonify({'message': 'User no longer exists'}), 401
        except Exception as e:
            return jsonify({'message': 'Token is invalid!', 'error': str(e)}), 401
            
        return f(current_user, *args, **kwargs)
    return decorated

@auth_bp.route('/login', methods=['POST'])
@limiter.limit("10 per minute")
def login():
    data = request.get_json()
    if not data or not data.get('email') or not data.get('password'):
        return jsonify({'message': 'Please provide email and password'}), 400

    email = data.get('email').strip().lower()
    if not _validate_email(email):
        return jsonify({'message': 'Invalid email format'}), 400
        
    user = User.objects(email=email).first()
    if not user:
        return jsonify({'message': 'Invalid credentials'}), 401
        
    if not user.isActive:
        return jsonify({'message': 'Account is disabled. Contact admin.'}), 401
        
    if not user.check_password(data.get('password')):
        return jsonify({'message': 'Invalid credentials'}), 401
        
    token = generate_token(user.id, user.role)
    
    # Exclude password from the returned user object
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

    if not _validate_email(email):
        return jsonify({'message': 'Invalid email format'}), 400

    password_error = _validate_password(password)
    if password_error:
        return jsonify({'message': password_error}), 400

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


@auth_bp.route('/logout', methods=['POST'])
def logout():
    response = jsonify({'message': 'Logged out successfully'})
    response.delete_cookie('token')
    return response, 200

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
