# app.py

from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import os
from datetime import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = 'erasmus_selection_secret_key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///erasmus.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# Models
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
        
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def __repr__(self):
        return f'<User {self.username}>'

class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    evaluations = db.relationship('Evaluation', backref='student', lazy=True)
    
    def __repr__(self):
        return f'<Student {self.name}>'
    
    def get_average_scores(self):
        if not self.evaluations:
            return {
                'english': 0,
                'school_participation': 0,
                'software': 0,
                'hardware': 0,
                'originality': 0,
                'total': 0
            }
        
        english = sum(e.english for e in self.evaluations) / len(self.evaluations)
        school = sum(e.school_participation for e in self.evaluations) / len(self.evaluations)
        software = sum(e.software for e in self.evaluations) / len(self.evaluations)
        hardware = sum(e.hardware for e in self.evaluations) / len(self.evaluations)
        originality = sum(e.originality for e in self.evaluations) / len(self.evaluations)
        
        # Calculate weighted total based on importance
        total = (hardware * 0.3) + (english * 0.25) + (originality * 0.2) + (school * 0.15) + (software * 0.1)
        
        return {
            'english': round(english, 2),
            'school_participation': round(school, 2),
            'software': round(software, 2),
            'hardware': round(hardware, 2),
            'originality': round(originality, 2),
            'total': round(total, 2)
        }
    
    def get_jury_count(self):
        return len(self.evaluations)

class Evaluation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('student.id'), nullable=False)
    jury_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    english = db.Column(db.Integer, nullable=False)
    school_participation = db.Column(db.Integer, nullable=False)
    software = db.Column(db.Integer, nullable=False)
    hardware = db.Column(db.Integer, nullable=False)
    originality = db.Column(db.Integer, nullable=False)
    comments = db.Column(db.Text)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    
    jury = db.relationship('User', backref='evaluations')
    
    def __repr__(self):
        return f'<Evaluation {self.id} for Student {self.student_id} by Jury {self.jury_id}>'

# Login manager setup
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Routes
@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        user = User.query.filter_by(username=username).first()
        
        if user and user.check_password(password):
            login_user(user)
            next_page = request.args.get('next')
            return redirect(next_page or url_for('dashboard'))
        else:
            flash('Invalid username or password', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.is_admin:
        students = Student.query.all()
        return render_template('admin_dashboard.html', students=students)
    else:
        # Get students that the current jury hasn't evaluated yet
        evaluated_students = [e.student_id for e in Evaluation.query.filter_by(jury_id=current_user.id).all()]
        students_to_evaluate = Student.query.filter(~Student.id.in_(evaluated_students) if evaluated_students else True).all()
        
        # Get evaluated students
        evaluated_students = Student.query.join(Evaluation).filter(Evaluation.jury_id == current_user.id).all()
        
        return render_template('jury_dashboard.html', 
                            students_to_evaluate=students_to_evaluate,
                            evaluated_students=evaluated_students)

@app.route('/evaluate/<int:student_id>', methods=['GET', 'POST'])
@login_required
def evaluate(student_id):
    if current_user.is_admin:
        return redirect(url_for('dashboard'))
    
    student = Student.query.get_or_404(student_id)
    
    # Check if this jury has already evaluated this student
    existing_evaluation = Evaluation.query.filter_by(student_id=student_id, jury_id=current_user.id).first()
    if existing_evaluation:
        flash('You have already evaluated this student.', 'warning')
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        english = int(request.form.get('english', 0))
        school_participation = int(request.form.get('school_participation', 0))
        software = int(request.form.get('software', 0))
        hardware = int(request.form.get('hardware', 0))
        originality = int(request.form.get('originality', 0))
        comments = request.form.get('comments', '')
        
        evaluation = Evaluation(
            student_id=student_id,
            jury_id=current_user.id,
            english=english,
            school_participation=school_participation,
            software=software,
            hardware=hardware,
            originality=originality,
            comments=comments
        )
        
        db.session.add(evaluation)
        db.session.commit()
        
        flash('Evaluation submitted successfully!', 'success')
        return redirect(url_for('dashboard'))
    
    return render_template('evaluate.html', student=student)

@app.route('/view_evaluation/<int:student_id>')
@login_required
def view_evaluation(student_id):
    student = Student.query.get_or_404(student_id)
    evaluation = Evaluation.query.filter_by(student_id=student_id, jury_id=current_user.id).first_or_404()
    
    return render_template('view_evaluation.html', student=student, evaluation=evaluation)

@app.route('/admin/student/add', methods=['GET', 'POST'])
@login_required
def add_student():
    if not current_user.is_admin:
        flash('You do not have permission to access this page.', 'danger')
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        name = request.form.get('name')
        
        if name:
            student = Student(name=name)
            db.session.add(student)
            db.session.commit()
            flash('Student added successfully!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Please enter a name for the student.', 'danger')
    
    return render_template('add_student.html')

@app.route('/admin/student/<int:student_id>/details')
@login_required
def student_details(student_id):
    if not current_user.is_admin:
        flash('You do not have permission to access this page.', 'danger')
        return redirect(url_for('dashboard'))
    
    student = Student.query.get_or_404(student_id)
    evaluations = Evaluation.query.filter_by(student_id=student_id).all()
    
    return render_template('student_details.html', student=student, evaluations=evaluations)

@app.route('/admin/user/add', methods=['GET', 'POST'])
@login_required
def add_user():
    if not current_user.is_admin:
        flash('You do not have permission to access this page.', 'danger')
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        is_admin = 'is_admin' in request.form
        
        if username and password:
            # Check if username already exists
            existing_user = User.query.filter_by(username=username).first()
            if existing_user:
                flash('Username already exists. Please choose a different one.', 'danger')
                return render_template('add_user.html')
            
            user = User(username=username, is_admin=is_admin)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            flash('User added successfully!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Username and password are required.', 'danger')
    
    return render_template('add_user.html')

@app.route('/admin/results')
@login_required
def view_results():
    if not current_user.is_admin:
        flash('You do not have permission to access this page.', 'danger')
        return redirect(url_for('dashboard'))
    
    students = Student.query.all()
    results = []
    
    for student in students:
        avg_scores = student.get_average_scores()
        jury_count = student.get_jury_count()
        
        results.append({
            'id': student.id,
            'name': student.name,
            'scores': avg_scores,
            'jury_count': jury_count
        })
    
    # Sort by total score (descending)
    results.sort(key=lambda x: x['scores']['total'], reverse=True)
    
    return render_template('results.html', results=results)

# Initialize the database
@app.cli.command('init-db')
def init_db_command():
    """Create new tables and initial data."""
    db.create_all()
    
    # Check if admin user exists
    admin = User.query.filter_by(username='admin').first()
    if not admin:
        admin = User(username='admin', is_admin=True)
        admin.set_password('admin')
        db.session.add(admin)
        
        # Create default jury users
        for i in range(1, 9):
            jury = User(username=f'jury{i}')
            jury.set_password(f'jury{i}')
            db.session.add(jury)
            
        db.session.commit()
    
    print('Database initialized!')


@app.route('/admin/jury_comments/<int:evaluation_id>')
@login_required
def view_jury_comments(evaluation_id):
    if not current_user.is_admin:
        flash('You do not have permission to access this page.', 'danger')
        return redirect(url_for('dashboard'))
    
    evaluation = Evaluation.query.get_or_404(evaluation_id)
    student = Student.query.get_or_404(evaluation.student_id)
    
    return render_template('jury_comments.html', evaluation=evaluation, student=student)


@app.route('/update_evaluation/<int:student_id>', methods=['POST'])
@login_required
def update_evaluation(student_id):
    if current_user.is_admin:
        return redirect(url_for('dashboard'))
    
    student = Student.query.get_or_404(student_id)
    evaluation = Evaluation.query.filter_by(student_id=student_id, jury_id=current_user.id).first_or_404()
    
    # Update evaluation values
    evaluation.english = int(request.form.get('english', 0))
    evaluation.school_participation = int(request.form.get('school_participation', 0))
    evaluation.software = int(request.form.get('software', 0))
    evaluation.hardware = int(request.form.get('hardware', 0))
    evaluation.originality = int(request.form.get('originality', 0))
    evaluation.comments = request.form.get('comments', '')
    
    db.session.commit()
    
    flash('Evaluation updated successfully!', 'success')
    return redirect(url_for('view_evaluation', student_id=student_id))

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        
        # Check if admin user exists
        admin = User.query.filter_by(username='admin').first()
        if not admin:
            admin = User(username='admin', is_admin=True)
            admin.set_password('admin')
            db.session.add(admin)
            
            # Create default jury users
            for i in range(1, 9):
                jury = User(username=f'jury{i}')
                jury.set_password(f'jury{i}')
                db.session.add(jury)
                
            db.session.commit()
            
    app.run(host="172.20.10.2",port=5000,debug=True)