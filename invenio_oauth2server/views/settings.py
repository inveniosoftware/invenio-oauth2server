# SPDX-FileCopyrightText: 2015-2026 CERN.
# SPDX-FileCopyrightText: 2023 Graz University of Technology.
# SPDX-License-Identifier: MIT


"""OAuth Server Settings Blueprint."""

from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import (
    Blueprint,
    abort,
    current_app,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_required
from invenio_accounts.reauth import reauth_required
from invenio_db import db
from invenio_i18n import lazy_gettext as _

from ..forms import ClientForm, TokenForm, TokenNewForm
from ..models import Client, Token
from ..proxies import current_oauth2server

blueprint = Blueprint(
    "invenio_oauth2server_settings",
    __name__,
    url_prefix="/account/settings/applications",
    static_folder="../static",
    template_folder="../templates",
)


#
# Decorator
#
def client_getter():
    """Decorator to retrieve Client object and check user permission."""

    def wrapper(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if "client_id" not in kwargs:
                abort(500)

            client = Client.query.filter_by(
                client_id=kwargs.pop("client_id"),
                user_id=current_user.get_id(),
            ).first()

            if client is None:
                abort(404)

            return f(client, *args, **kwargs)

        return decorated

    return wrapper


def token_getter(is_personal=True, is_internal=False):
    """Decorator to retrieve Token object and check user permission.

    :param is_personal: Search for a personal token. (Default: ``True``)
    :param is_internal: Search for a internal token. (Default: ``False``)
    """

    def wrapper(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if "token_id" not in kwargs:
                abort(500)

            token = Token.query.filter_by(
                id=kwargs.pop("token_id"),
                user_id=current_user.get_id(),
                is_personal=is_personal,
                is_internal=is_internal,
            ).first()

            if token is None:
                abort(404)

            return f(token, *args, **kwargs)

        return decorated

    return wrapper


#
# Views
#
@blueprint.route("/", methods=["GET", "POST"])
@login_required
def index():
    """List user tokens."""
    clients = Client.query.filter_by(
        user_id=current_user.get_id(),
        is_internal=False,
    ).all()

    tokens = (
        Token.query.join(Client, isouter=True)
        .filter(
            Token.user_id == current_user.get_id(),
            Token.is_personal == True,  # noqa
            Token.is_internal == False,
            Client.is_internal == True,
        )
        .all()
    )

    authorized_apps = (
        Token.query.join(Client, isouter=True)
        .filter(
            Token.user_id == current_user.get_id(),
            Token.is_personal == False,  # noqa
            Token.is_internal == False,
            Client.is_internal == False,
        )
        .all()
    )

    return render_template(
        "invenio_oauth2server/settings/index.html",
        clients=clients,
        tokens=tokens,
        authorized_apps=authorized_apps,
    )


@blueprint.route("/clients/new/", methods=["GET", "POST"])
@login_required
@reauth_required(methods=["POST"])
def client_new():
    """Create new client."""
    form = ClientForm(request.form)

    if form.validate_on_submit():
        c = Client(user_id=current_user.get_id())
        c.gen_salt()
        form.populate_obj(c)
        db.session.add(c)
        db.session.commit()
        return redirect(url_for(".client_view", client_id=c.client_id))

    return render_template(
        "invenio_oauth2server/settings/client_new.html",
        form=form,
    )


@blueprint.route("/clients/<string:client_id>/", methods=["GET", "POST"])
@login_required
@reauth_required(methods=["POST"])
@client_getter()
def client_view(client):
    """Show client's detail."""
    if request.method == "POST" and "delete" in request.form:
        db.session.delete(client)
        db.session.commit()
        return redirect(url_for(".index"))

    form = ClientForm(request.form, obj=client)
    if form.validate_on_submit():
        form.populate_obj(client)
        db.session.commit()

    return render_template(
        "invenio_oauth2server/settings/client_view.html",
        client=client,
        form=form,
    )


@blueprint.route("/clients/<string:client_id>/reset/", methods=["POST"])
@login_required
@reauth_required()
@client_getter()
def client_reset(client):
    """Reset client's secret."""
    if request.form.get("reset") == "yes":
        client.reset_client_secret()
        db.session.commit()
    return redirect(url_for(".client_view", client_id=client.client_id))


#
# Token views
#
@blueprint.route("/tokens/new/", methods=["GET", "POST"])
@login_required
@reauth_required(methods=["POST"])
def token_new():
    """Create new token."""
    expires_in_choices = current_app.config[
        "OAUTH2SERVER_PERSONAL_TOKEN_EXPIRES_IN_CHOICES"
    ]
    form = TokenNewForm(
        request.form,
        expires_in=current_app.config["OAUTH2SERVER_PERSONAL_TOKEN_DEFAULT_EXPIRES_IN"],
    )
    form.scopes.choices = current_oauth2server.scope_choices()
    if expires_in_choices:
        form.expires_in.choices = [
            (days, _("%(days)s days", days=days)) for days in expires_in_choices
        ]
    else:
        del form.expires_in

    if form.validate_on_submit():
        expires = None
        if expires_in_choices:
            expires = datetime.now(timezone.utc) + timedelta(days=form.expires_in.data)
        t = Token.create_personal(
            form.data["name"],
            current_user.get_id(),
            scopes=form.scopes.data,
            expires=expires,
        )
        db.session.commit()
        session["show_personal_access_token"] = True
        return redirect(url_for(".token_view", token_id=t.id))

    if len(current_oauth2server.scope_choices()) == 0:
        del form.scopes

    return render_template(
        "invenio_oauth2server/settings/token_new.html",
        form=form,
    )


@blueprint.route("/tokens/<string:token_id>/", methods=["GET", "POST"])
@login_required
@reauth_required(methods=["POST"])
@token_getter()
def token_view(token):
    """Show token details."""
    if request.method == "POST" and "delete" in request.form:
        db.session.delete(token)
        db.session.commit()
        return redirect(url_for(".index"))

    show_token = session.pop("show_personal_access_token", False)

    form = TokenForm(request.form, name=token.client.name, scopes=token.scopes)
    form.scopes.choices = current_oauth2server.scope_choices()
    form.scopes.data = token.scopes

    if form.validate_on_submit():
        token.client.name = form.data["name"]
        token.scopes = form.data["scopes"]
        db.session.commit()

    if len(current_oauth2server.scope_choices()) == 0:
        del form.scopes

    return render_template(
        "invenio_oauth2server/settings/token_view.html",
        token=token,
        form=form,
        show_token=show_token,
    )


@blueprint.route(
    "/tokens/<string:token_id>/revoke/",
    methods=[
        "GET",
    ],
)
@login_required
@reauth_required()
@token_getter(is_personal=False, is_internal=False)
def token_revoke(token):
    """Revoke Authorized Application token."""
    db.session.delete(token)
    db.session.commit()
    return redirect(url_for(".index"))


@blueprint.route(
    "/tokens/<string:token_id>/view/",
    methods=[
        "GET",
    ],
)
@login_required
@token_getter(is_personal=False, is_internal=False)
def token_permission_view(token):
    """Show permission garanted to authorized application token."""
    scopes = [current_oauth2server.scopes[x] for x in token.scopes]
    return render_template(
        "invenio_oauth2server/settings/token_permission_view.html",
        token=token,
        scopes=scopes,
    )
