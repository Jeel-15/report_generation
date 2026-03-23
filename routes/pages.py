from flask import Blueprint, render_template

pages_bp = Blueprint('pages', __name__)

@pages_bp.route('/')
def home():
    # Typically would redirect to /login or student dashboard
    return render_template('login.html')

@pages_bp.route('/login')
def login():
    return render_template('login.html')

@pages_bp.route('/register')
def register():
    return render_template('register.html')

@pages_bp.route('/admin/dashboard')
def admin_dashboard():
    return render_template('admin/dashboard.html')

@pages_bp.route('/admin/majors')
def admin_majors():
    return render_template('admin/manage_majors.html')

@pages_bp.route('/admin/users')
def admin_users():
    return render_template('admin/manage_users.html')

@pages_bp.route('/admin/degrees')
def admin_degrees():
    return render_template('admin/manage_degrees.html')

@pages_bp.route('/admin/universities')
def admin_universities():
    return render_template('admin/manage_universities.html')

@pages_bp.route('/admin/colleges')
def admin_colleges():
    return render_template('admin/manage_colleges.html')

@pages_bp.route('/admin/industries')
def admin_industries():
    return render_template('admin/manage_industries.html')

@pages_bp.route('/admin/services')
def admin_services():
    return render_template('admin/manage_services.html')

@pages_bp.route('/admin/payments')
def admin_payments():
    return render_template('admin/manage_payments.html')

@pages_bp.route('/admin/reports')
def admin_reports():
    return render_template('admin/manage_reports.html')

@pages_bp.route('/admin/types')
def admin_types():
    return render_template('admin/manage_types.html')

@pages_bp.route('/student/dashboard')
def student_dashboard():
    return render_template('student/dashboard.html')

@pages_bp.route('/student/profile')
def student_profile():
    return render_template('student/profile.html')

@pages_bp.route('/student/create')
def student_create():
    return render_template('student/create_report.html')

@pages_bp.route('/student/report/<report_id>')
def student_report_view(report_id):
    return render_template('student/report_view.html')
