# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Article detail page: the article's CVE IDs and what the KEV catalog says about each."""

from flask import Blueprint, abort, render_template
from flask_login import current_user, login_required

from app.extensions import db
from app.forms import BookmarkForm
from app.models import Bookmark
from app.services.kev import kev_matches
from app.services.queries import get_visible_article, own_topics_of

bp = Blueprint("articles", __name__, url_prefix="/articles")


@bp.route("/<int:article_id>")
@login_required
def detail(article_id):
    article = get_visible_article(current_user.id, article_id)
    if article is None:
        # Same 404 whether the article doesn't exist or just isn't in your feed.
        abort(404)

    cve_ids = sorted(cve.cve_id for cve in article.cves)
    bookmark = db.session.scalar(
        db.select(Bookmark).filter_by(user_id=current_user.id, article_id=article.id)
    )
    form = BookmarkForm(note=bookmark.note if bookmark else "")
    return render_template(
        "article.html",
        article=article,
        cve_ids=cve_ids,
        kev=kev_matches(cve_ids),
        topics=own_topics_of(article, current_user),
        bookmark=bookmark,
        form=form,
    )
