# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""WTForms forms. Every FlaskForm includes a hidden CSRF token automatically."""

from flask_wtf import FlaskForm
from wtforms import PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, EqualTo, Length, Regexp, ValidationError

from app.extensions import db
from app.models import User


def _clean_username(value):
    """Trim spaces and lowercase, so "Alex" and "alex" can't be two accounts."""
    return value.strip().lower() if value else value


class RegisterForm(FlaskForm):
    username = StringField(
        "Username",
        filters=[_clean_username],
        validators=[
            DataRequired(),
            Length(min=3, max=30),
            Regexp(r"^[a-z0-9_]+$", message="Use only letters, numbers and underscores."),
        ],
    )
    # Upper limit stops someone sending a huge string to make hashing slow.
    password = PasswordField("Password", validators=[DataRequired(), Length(min=8, max=128)])
    confirm = PasswordField(
        "Confirm password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )
    submit = SubmitField("Create account")

    def validate_username(self, field):
        # WTForms calls validate_<fieldname> methods automatically.
        if db.session.scalar(db.select(User).filter_by(username=field.data)):
            raise ValidationError("That username is taken.")


class LoginForm(FlaskForm):
    username = StringField(
        "Username", filters=[_clean_username], validators=[DataRequired(), Length(max=30)]
    )
    password = PasswordField("Password", validators=[DataRequired(), Length(max=128)])
    submit = SubmitField("Log in")
