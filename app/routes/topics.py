# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Follow and unfollow topics. Users only ever see and change their own list."""

from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.forms import TopicForm
from app.models import Topic
from app.services.suggestions import starter_topics, topic_suggestions

bp = Blueprint("topics", __name__, url_prefix="/topics")

MAX_TOPICS_PER_USER = 20  # keeps total API use inside the free daily quota


@bp.route("/", methods=["GET", "POST"])
@login_required
def index():
    form = TopicForm()
    if form.validate_on_submit():
        name = form.name.data
        if any(topic.name == name for topic in current_user.topics):
            flash(f"You already follow \"{name}\".", "error")
        elif len(current_user.topics) >= MAX_TOPICS_PER_USER:
            flash(f"You can follow up to {MAX_TOPICS_PER_USER} topics. Unfollow one first.", "error")
        else:
            # Topics are shared: reuse the row if another user already follows this name.
            topic = db.session.scalar(db.select(Topic).filter_by(name=name)) or Topic(name=name)
            current_user.topics.append(topic)
            db.session.commit()
            flash(f"Now following \"{name}\". New articles arrive with the next "
                  "scheduled fetch (within an hour).", "success")
        # Redirect after POST so refreshing the page doesn't submit the form again.
        return redirect(url_for("topics.index"))

    topics = sorted(current_user.topics, key=lambda topic: topic.name)
    followed = [topic.name for topic in topics]
    return render_template(
        "topics.html",
        form=form,
        topics=topics,
        max_topics=MAX_TOPICS_PER_USER,
        suggestions=topic_suggestions(exclude=followed),
        starters=starter_topics(exclude=followed),
    )


@bp.route("/<int:topic_id>/unfollow", methods=["POST"])
@login_required
def unfollow(topic_id):
    topic = db.session.get(Topic, topic_id)
    # 404 (not 403) if it isn't one of YOUR topics, so other users' data isn't revealed.
    if topic is None or topic not in current_user.topics:
        abort(404)
    current_user.topics.remove(topic)
    db.session.commit()
    flash(f"Stopped following \"{topic.name}\".", "success")
    return redirect(url_for("topics.index"))
