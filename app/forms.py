# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""WTForms forms. Every FlaskForm includes a hidden CSRF token automatically."""

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    PasswordField,
    SelectChoice,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import DataRequired, EqualTo, Length, Optional, Regexp, ValidationError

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


# Rules for topic names, also used to check the suggestions (services/suggestions.py).
# The allowed characters matter for security: topics are put inside quotes in the
# news API query (see build_query), so quotes and brackets are not allowed.
TOPIC_PATTERN = r"^[a-z0-9 .+-]+$"
TOPIC_MIN_LENGTH = 2
TOPIC_MAX_LENGTH = 40


def clean_topic(value):
    """Lowercase and collapse repeated spaces: "  Palo   Alto " -> "palo alto"."""
    return " ".join(value.split()).lower() if value else value


class TopicForm(FlaskForm):
    name = StringField(
        "Topic or vendor",
        filters=[clean_topic],
        validators=[
            DataRequired(),
            Length(min=TOPIC_MIN_LENGTH, max=TOPIC_MAX_LENGTH),
            Regexp(TOPIC_PATTERN, message="Use letters, numbers, spaces and . + - only."),
        ],
    )
    submit = SubmitField("Follow")


class FeedFilterForm(FlaskForm):
    """Search/filter form for the feed. It is submitted with GET (the filters end up
    in the URL, so results can be bookmarked and shared), and GET requests never
    change data, so it has no CSRF token. CSRF protects every POST form."""

    class Meta:
        csrf = False

    q = StringField("Search", filters=[lambda v: v.strip() if v else v],
                    validators=[Optional(), Length(max=100)])
    topic = SelectField("Topic", coerce=int, default=0)  # choices set in the route
    days = SelectField(
        "Published",
        coerce=int,
        default=30,
        choices=[SelectChoice(1, "Last 24 hours"), SelectChoice(7, "Last 7 days"),
                 SelectChoice(30, "Last 30 days"), SelectChoice(0, "Any time")],
    )
    exploited = BooleanField("Actively exploited only")


class BookmarkForm(FlaskForm):
    note = TextAreaField(
        "Note (optional)",
        filters=[lambda v: v.strip() if v else v],
        validators=[Optional(), Length(max=500)],
    )
    submit = SubmitField("Save bookmark")


class LoginForm(FlaskForm):
    username = StringField(
        "Username", filters=[_clean_username], validators=[DataRequired(), Length(max=30)]
    )
    password = PasswordField("Password", validators=[DataRequired(), Length(max=128)])
    submit = SubmitField("Log in")
