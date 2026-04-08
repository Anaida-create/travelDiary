"""
Дневник путешествий - Полное веб-приложение на Flask
Установка: pip install flask flask-sqlalchemy flask-login flask-wtf wtforms werkzeug pillow folium geopy
Запуск: python app.py
"""

from flask import Flask, render_template, redirect, url_for, flash, request, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed
from wtforms import StringField, PasswordField, SubmitField, BooleanField, TextAreaField, FloatField, IntegerField, SelectField
from wtforms.validators import DataRequired, Length, Email, EqualTo, ValidationError, NumberRange, Optional
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime
import os
import folium
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut, GeocoderServiceError

# ==================== КОНФИГУРАЦИЯ ====================
class Config:
    SECRET_KEY = 'your-secret-key-here-change-in-production-12345'
    SQLALCHEMY_DATABASE_URI = 'sqlite:///travel.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    UPLOAD_FOLDER = 'static/uploads'
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

# ==================== ИНИЦИАЛИЗАЦИЯ ПРИЛОЖЕНИЯ ====================
app = Flask(__name__)
app.config.from_object(Config)

# Создание папки для загрузок
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Инициализация базы данных
db = SQLAlchemy(app)

# Инициализация LoginManager
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Пожалуйста, войдите в систему для доступа к этой странице'

# ==================== МОДЕЛИ БАЗЫ ДАННЫХ ====================

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    trips = db.relationship('Trip', backref='author', lazy=True, cascade='all, delete-orphan')
    ratings = db.relationship('Rating', backref='user', lazy=True, cascade='all, delete-orphan')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Trip(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    location = db.Column(db.String(200), nullable=False)
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    description = db.Column(db.Text, nullable=False)
    cost = db.Column(db.Float)
    cultural_sites = db.Column(db.Text)
    places_to_visit = db.Column(db.Text)
    transport_rating = db.Column(db.Integer)
    safety_rating = db.Column(db.Integer)
    crowding_rating = db.Column(db.Integer)
    vegetation_rating = db.Column(db.Integer)
    is_public = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    author_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    
    images = db.relationship('TripImage', backref='trip', lazy=True, cascade='all, delete-orphan')
    ratings = db.relationship('Rating', backref='trip', lazy=True, cascade='all, delete-orphan')
    
    @property
    def average_rating(self):
        if self.ratings:
            return sum(r.score for r in self.ratings) / len(self.ratings)
        return None
    
    @property
    def rating_count(self):
        return len(self.ratings)

class TripImage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(db.Integer, db.ForeignKey('trip.id'), nullable=False)
    image_path = db.Column(db.String(500), nullable=False)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)

class Rating(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    score = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    trip_id = db.Column(db.Integer, db.ForeignKey('trip.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    
    __table_args__ = (db.UniqueConstraint('trip_id', 'user_id', name='unique_rating'),)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

def get_coordinates(location):
    """Получение координат по названию места"""
    try:
        geolocator = Nominatim(user_agent="travel_diary")
        location_data = geolocator.geocode(location)
        if location_data:
            return location_data.latitude, location_data.longitude
    except (GeocoderTimedOut, GeocoderServiceError):
        pass
    return None, None

# ==================== ФОРМЫ ====================

class RegistrationForm(FlaskForm):
    username = StringField('Имя пользователя', validators=[DataRequired(), Length(min=3, max=80)])
    email = StringField('Email', validators=[DataRequired(), Email(), Length(max=120)])
    password = PasswordField('Пароль', validators=[DataRequired(), Length(min=6)])
    confirm_password = PasswordField('Подтвердите пароль', validators=[DataRequired(), EqualTo('password')])
    submit = SubmitField('Зарегистрироваться')
    
    def validate_username(self, username):
        user = User.query.filter_by(username=username.data).first()
        if user:
            raise ValidationError('Это имя пользователя уже занято')
    
    def validate_email(self, email):
        user = User.query.filter_by(email=email.data).first()
        if user:
            raise ValidationError('Этот email уже зарегистрирован')

class LoginForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Пароль', validators=[DataRequired()])
    remember = BooleanField('Запомнить меня')
    submit = SubmitField('Войти')

class TripForm(FlaskForm):
    title = StringField('Название путешествия', validators=[DataRequired(), Length(max=200)])
    location = StringField('Местоположение', validators=[DataRequired(), Length(max=200)])
    description = TextAreaField('Описание', validators=[DataRequired()])
    cost = FloatField('Стоимость (в USD)', validators=[Optional(), NumberRange(min=0)])
    cultural_sites = TextAreaField('Места культурного наследия', validators=[Optional()])
    places_to_visit = TextAreaField('Рекомендуемые места для посещения', validators=[Optional()])
    transport_rating = SelectField('Удобство передвижения (1-5)', choices=[(1, '1'), (2, '2'), (3, '3'), (4, '4'), (5, '5')], validators=[Optional()], coerce=int)
    safety_rating = SelectField('Безопасность (1-5)', choices=[(1, '1'), (2, '2'), (3, '3'), (4, '4'), (5, '5')], validators=[Optional()], coerce=int)
    crowding_rating = SelectField('Населенность (1-5)', choices=[(1, '1'), (2, '2'), (3, '3'), (4, '4'), (5, '5')], validators=[Optional()], coerce=int)
    vegetation_rating = SelectField('Растительность (1-5)', choices=[(1, '1'), (2, '2'), (3, '3'), (4, '4'), (5, '5')], validators=[Optional()], coerce=int)
    is_public = BooleanField('Сделать путешествие публичным', default=True)
    images = FileField('Изображения', validators=[FileAllowed(['jpg', 'jpeg', 'png', 'gif'], 'Только изображения!')], render_kw={"multiple": True})
    submit = SubmitField('Сохранить')

class RatingForm(FlaskForm):
    score = SelectField('Оценка (1-5)', choices=[(1, '1'), (2, '2'), (3, '3'), (4, '4'), (5, '5')], validators=[DataRequired()], coerce=int)
    comment = TextAreaField('Комментарий', validators=[Optional()])
    submit = SubmitField('Оценить')

# ==================== МАРШРУТЫ ====================

@app.route('/')
def index():
    recent_trips = Trip.query.filter_by(is_public=True).order_by(Trip.created_at.desc()).limit(6).all()
    return render_template('index.html', recent_trips=recent_trips)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    form = RegistrationForm()
    if form.validate_on_submit():
        user = User(username=form.username.data, email=form.email.data)
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        flash('Регистрация успешна! Теперь вы можете войти.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html', form=form)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and user.check_password(form.password.data):
            login_user(user, remember=form.remember.data)
            next_page = request.args.get('next')
            flash(f'Добро пожаловать, {user.username}!', 'success')
            return redirect(next_page) if next_page else redirect(url_for('dashboard'))
        else:
            flash('Неверный email или пароль', 'danger')
    
    return render_template('login.html', form=form)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Вы вышли из системы', 'info')
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    user_trips = Trip.query.filter_by(author_id=current_user.id).order_by(Trip.created_at.desc()).all()
    return render_template('dashboard.html', trips=user_trips)

@app.route('/add_trip', methods=['GET', 'POST'])
@login_required
def add_trip():
    form = TripForm()
    
    if form.validate_on_submit():
        lat, lon = get_coordinates(form.location.data)
        
        trip = Trip(
            title=form.title.data,
            location=form.location.data,
            latitude=lat,
            longitude=lon,
            description=form.description.data,
            cost=form.cost.data,
            cultural_sites=form.cultural_sites.data,
            places_to_visit=form.places_to_visit.data,
            transport_rating=form.transport_rating.data,
            safety_rating=form.safety_rating.data,
            crowding_rating=form.crowding_rating.data,
            vegetation_rating=form.vegetation_rating.data,
            is_public=form.is_public.data,
            author_id=current_user.id
        )
        
        db.session.add(trip)
        db.session.commit()
        
        if form.images.data:
            for file in request.files.getlist('images'):
                if file and allowed_file(file.filename):
                    filename = secure_filename(f"{trip.id}_{datetime.now().timestamp()}_{file.filename}")
                    file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                    file.save(file_path)
                    
                    image = TripImage(trip_id=trip.id, image_path=f'uploads/{filename}')
                    db.session.add(image)
            
            db.session.commit()
        
        flash('Путешествие успешно добавлено!', 'success')
        return redirect(url_for('view_trip', trip_id=trip.id))
    
    return render_template('add_trip.html', form=form)

@app.route('/trip/<int:trip_id>')
def view_trip(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    
    if not trip.is_public and (not current_user.is_authenticated or current_user.id != trip.author_id):
        abort(403)
    
    map_html = None
    if trip.latitude and trip.longitude:
        m = folium.Map(location=[trip.latitude, trip.longitude], zoom_start=12)
        folium.Marker(
            [trip.latitude, trip.longitude],
            popup=trip.location,
            tooltip=trip.title
        ).add_to(m)
        map_html = m._repr_html_()
    
    user_rating = None
    if current_user.is_authenticated:
        user_rating = Rating.query.filter_by(trip_id=trip_id, user_id=current_user.id).first()
    
    form = RatingForm() if current_user.is_authenticated and current_user.id != trip.author_id else None
    
    return render_template('view_trip.html', trip=trip, map_html=map_html, form=form, user_rating=user_rating)

@app.route('/trip/<int:trip_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_trip(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    
    if trip.author_id != current_user.id:
        abort(403)
    
    form = TripForm(obj=trip)
    
    if form.validate_on_submit():
        trip.title = form.title.data
        trip.location = form.location.data
        trip.description = form.description.data
        trip.cost = form.cost.data
        trip.cultural_sites = form.cultural_sites.data
        trip.places_to_visit = form.places_to_visit.data
        trip.transport_rating = form.transport_rating.data
        trip.safety_rating = form.safety_rating.data
        trip.crowding_rating = form.crowding_rating.data
        trip.vegetation_rating = form.vegetation_rating.data
        trip.is_public = form.is_public.data
        
        lat, lon = get_coordinates(form.location.data)
        if lat and lon:
            trip.latitude = lat
            trip.longitude = lon
        
        if form.images.data:
            for file in request.files.getlist('images'):
                if file and allowed_file(file.filename):
                    filename = secure_filename(f"{trip.id}_{datetime.now().timestamp()}_{file.filename}")
                    file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                    file.save(file_path)
                    
                    image = TripImage(trip_id=trip.id, image_path=f'uploads/{filename}')
                    db.session.add(image)
        
        db.session.commit()
        flash('Путешествие обновлено!', 'success')
        return redirect(url_for('view_trip', trip_id=trip.id))
    
    return render_template('edit_trip.html', form=form, trip=trip)

@app.route('/trip/<int:trip_id>/delete')
@login_required
def delete_trip(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    
    if trip.author_id != current_user.id:
        abort(403)
    
    db.session.delete(trip)
    db.session.commit()
    flash('Путешествие удалено', 'success')
    return redirect(url_for('dashboard'))

@app.route('/trip/<int:trip_id>/rate', methods=['POST'])
@login_required
def rate_trip(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    
    if trip.author_id == current_user.id:
        flash('Вы не можете оценивать свои путешествия', 'warning')
        return redirect(url_for('view_trip', trip_id=trip_id))
    
    form = RatingForm()
    if form.validate_on_submit():
        rating = Rating.query.filter_by(trip_id=trip_id, user_id=current_user.id).first()
        
        if rating:
            rating.score = form.score.data
            rating.comment = form.comment.data
        else:
            rating = Rating(
                trip_id=trip_id,
                user_id=current_user.id,
                score=form.score.data,
                comment=form.comment.data
            )
            db.session.add(rating)
        
        db.session.commit()
        flash('Оценка добавлена!', 'success')
    
    return redirect(url_for('view_trip', trip_id=trip_id))

@app.route('/explore')
def explore():
    page = request.args.get('page', 1, type=int)
    sort_by = request.args.get('sort', 'newest')
    min_rating = request.args.get('min_rating', type=float)
    
    query = Trip.query.filter_by(is_public=True)
    
    if min_rating:
        query = query.filter(Trip.average_rating >= min_rating)
    
    if sort_by == 'newest':
        query = query.order_by(Trip.created_at.desc())
    elif sort_by == 'oldest':
        query = query.order_by(Trip.created_at.asc())
    elif sort_by == 'rating':
        query = query.order_by(Trip.average_rating.desc())
    elif sort_by == 'cost_low':
        query = query.order_by(Trip.cost.asc())
    elif sort_by == 'cost_high':
        query = query.order_by(Trip.cost.desc())
    
    trips = query.paginate(page=page, per_page=12, error_out=False)
    return render_template('explore.html', trips=trips)

@app.route('/user/<int:user_id>')
def user_profile(user_id):
    user = User.query.get_or_404(user_id)
    trips = Trip.query.filter_by(author_id=user_id, is_public=True).order_by(Trip.created_at.desc()).all()
    return render_template('user_profile.html', profile_user=user, trips=trips)

@app.route('/trip/<int:trip_id>/image/<int:image_id>/delete')
@login_required
def delete_image(trip_id, image_id):
    trip = Trip.query.get_or_404(trip_id)
    
    if trip.author_id != current_user.id:
        abort(403)
    
    image = TripImage.query.get_or_404(image_id)
    
    file_path = os.path.join('static', image.image_path)
    if os.path.exists(file_path):
        os.remove(file_path)
    
    db.session.delete(image)
    db.session.commit()
    flash('Изображение удалено', 'success')
    
    return redirect(url_for('edit_trip', trip_id=trip.id))

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)
