# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""The personal news feed. Reads only from the database (never calls a news API)."""

from flask import Blueprint, render_template, request
from flask_login import current_user, login_required
from sqlalchemy.orm import selectinload
from wtforms import SelectChoice

from app.extensions import db
from app.forms import FeedFilterForm
from app.models import Article
from app.services.queries import (
    count_rows,
    exploited_cves_for,
    feed_query,
    last_successful_fetch,
    own_topics_of,
)

bp = Blueprint("feed", __name__, url_prefix="/feed")

PER_PAGE = 25


@bp.route("/")
@login_required
def index():
    form = FeedFilterForm(formdata=request.args)
    topics = sorted(current_user.topics, key=lambda t: t.name)
    # Only the user's own topics can be picked; anything else fails validation.
    form.topic.choices = [SelectChoice(0, "All my topics")] + [
        SelectChoice(topic.id, topic.name) for topic in topics
    ]

    if request.args and not form.validate():
        # Bad filter values (e.g. a topic id that isn't yours): show errors, apply no filters.
        filters = {}
    else:
        filters = {
            "search": form.q.data or None,
            "topic_id": form.topic.data or None,
            "exploited_only": form.exploited.data,
            "days": form.days.data or None,
        }

    query = feed_query(current_user.id, **filters).options(
        selectinload(Article.cves), selectinload(Article.topics)  # load these in 2 queries, not 1 per article
    )
    page = db.paginate(query, page=request.args.get("page", 1, type=int), per_page=PER_PAGE,
                       error_out=False)
    exploited = exploited_cves_for([article.id for article in page.items])
    # For the summary tiles: how many of ALL matching articles (not just this page) are flagged.
    exploited_total = count_rows(feed_query(current_user.id, **{**filters, "exploited_only": True}))

    # For pagination links: carry over only the known filter fields (not arbitrary
    # URL parameters, which url_for could treat specially, e.g. "_external").
    filter_args = {key: request.args[key] for key in ("q", "topic", "days", "exploited")
                   if key in request.args}

    return render_template(
        "feed.html",
        form=form,
        page=page,
        exploited=exploited,
        own_topics={article.id: own_topics_of(article, current_user) for article in page.items},
        filter_args=filter_args,
        last_fetch=last_successful_fetch(),
        topics=topics,
        active_topic_id=filters.get("topic_id"),
        exploited_total=exploited_total,
    )
