# SPDX-FileCopyrightText: 2026 CERN.
# SPDX-License-Identifier: MIT

"""Test that Applications pages are locked until the user confirms it's them."""

import re
from urllib.parse import urlsplit

from flask import url_for
from helpers import login, parse_redirect
from invenio_accounts.reauth import SESSION_REAUTH_AT_KEY
from invenio_accounts.testutils import reauth_user_via_session

from invenio_oauth2server.models import Client, Token

CLIENT_DATA = dict(
    name="Test",
    description="desc",
    website="http://inveniosoftware.org",
    redirect_uris="http://localhost/oauth/authorized/",
    is_confidential=True,
)


def _post_from(client, url, page_url, data):
    """Submit a form found on ``page_url`` to ``url``."""
    return client.post(
        url, data=data, headers={"Referer": f"http://localhost{page_url}"}
    )


def _lock_again(client):
    """Forget that the user confirmed it's them, like after the time runs out."""
    with client.session_transaction() as sess:
        sess.pop(SESSION_REAUTH_AT_KEY)


def _is_sent_back_to(response, page_url):
    """Return whether a locked request was sent back to the page with the box."""
    if response.status_code != 302:
        return False
    return urlsplit(response.location).path == urlsplit(page_url).path


def test_index_shows_the_box_and_disables_buttons(settings_fixture):
    app = settings_fixture
    with app.test_request_context():
        index_url = url_for("invenio_oauth2server_settings.index")
        with app.test_client() as client:
            login(client, reauth=False)

            page = client.get(index_url).get_data(as_text=True)
            assert "Manage applications" in page
            assert "disabled" in page

            reauth_user_via_session(client)
            page = client.get(index_url).get_data(as_text=True)
            assert "Manage applications" not in page
            assert "disabled" not in page


def test_new_token_is_locked(settings_fixture):
    app = settings_fixture
    with app.test_request_context():
        token_new_url = url_for("invenio_oauth2server_settings.token_new")
        with app.test_client() as client:
            login(client, reauth=False)

            # The form page shows, with the form disabled
            page = client.get(token_new_url).get_data(as_text=True)
            assert "<fieldset disabled>" in page

            response = _post_from(
                client, token_new_url, token_new_url, {"name": "Test_Token"}
            )
            assert _is_sent_back_to(response, token_new_url)
            assert Token.query.count() == 0

            reauth_user_via_session(client)
            client.post(token_new_url, data={"name": "Test_Token"})
            assert Token.query.count() == 1


def test_editing_and_deleting_a_token_are_locked(settings_fixture):
    app = settings_fixture
    with app.test_request_context():
        with app.test_client() as client:
            login(client)
            client.post(
                url_for("invenio_oauth2server_settings.token_new"),
                data={"name": "Test_Token"},
            )
            token = Token.query.one()
            token_url = url_for(
                "invenio_oauth2server_settings.token_view", token_id=token.id
            )

            _lock_again(client)
            assert client.get(token_url).status_code == 200

            response = _post_from(client, token_url, token_url, {"name": "Renamed"})
            assert _is_sent_back_to(response, token_url)
            assert Token.query.one().client.name == "Test_Token"

            response = _post_from(client, token_url, token_url, {"delete": True})
            assert _is_sent_back_to(response, token_url)
            assert Token.query.count() == 1

            reauth_user_via_session(client)
            client.post(token_url, data={"delete": True})
            assert Token.query.count() == 0


def test_client_management_is_locked(settings_fixture):
    app = settings_fixture
    with app.test_request_context():
        client_new_url = url_for("invenio_oauth2server_settings.client_new")
        with app.test_client() as client:
            login(client, reauth=False)

            assert client.get(client_new_url).status_code == 200
            response = _post_from(client, client_new_url, client_new_url, CLIENT_DATA)
            assert _is_sent_back_to(response, client_new_url)
            assert Client.query.count() == 0

            reauth_user_via_session(client)
            client.post(client_new_url, data=CLIENT_DATA)
            oauth_client = Client.query.one()
            secret = oauth_client.client_secret
            view_url = url_for(
                "invenio_oauth2server_settings.client_view",
                client_id=oauth_client.client_id,
            )
            reset_url = url_for(
                "invenio_oauth2server_settings.client_reset",
                client_id=oauth_client.client_id,
            )

            _lock_again(client)
            assert client.get(view_url).status_code == 200

            changed_data = dict(CLIENT_DATA, redirect_uris="https://evil.org/")
            response = _post_from(client, view_url, view_url, changed_data)
            assert _is_sent_back_to(response, view_url)

            response = _post_from(client, reset_url, view_url, {"reset": "yes"})
            assert _is_sent_back_to(response, view_url)

            response = _post_from(client, view_url, view_url, {"delete": True})
            assert _is_sent_back_to(response, view_url)

            oauth_client = Client.query.one()
            assert oauth_client.client_secret == secret
            assert "evil.org" not in oauth_client._redirect_uris

            reauth_user_via_session(client)
            client.post(view_url, data={"delete": True})
            assert Client.query.count() == 0


def test_revoking_an_authorized_application_is_locked(developer_app_fixture):
    app = developer_app_fixture
    with app.test_request_context():
        index_url = url_for("invenio_oauth2server_settings.index")
        revoke_url = url_for("invenio_oauth2server_settings.token_revoke", token_id=1)
        with app.test_client() as client:
            login(client, reauth=False)

            response = client.get(
                revoke_url, headers={"Referer": f"http://localhost{index_url}"}
            )
            assert _is_sent_back_to(response, index_url)
            assert Token.query.count() == 1

            reauth_user_via_session(client)
            client.get(revoke_url)
            assert Token.query.count() == 0


def test_authorizing_an_application_is_locked(provider_fixture):
    app = provider_fixture
    with app.test_request_context():
        redirect_uri = url_for("oauth2test.authorized", _external=True)
        with app.test_client() as client:
            login(client, reauth=False)
            data = dict(
                redirect_uri=redirect_uri,
                scope="test:scope",
                response_type="code",
                client_id="confidential",
                state="mystate",
            )
            consent_url = url_for("invenio_oauth2server.authorize", **data)

            # The consent page shows the box, with Authorize disabled
            response = client.get(consent_url)
            assert response.status_code == 200
            page = response.get_data(as_text=True)
            assert "reauth-box" in page
            assert re.search(r'<button[^>]*value="yes"[^>]*disabled', page)

            # Authorizing sends the user back to the same consent page
            response = client.post(consent_url, data={"confirm": "yes"})
            assert response.status_code == 302
            next_url, next_data = parse_redirect(response.location)
            assert next_url.endswith(url_for("invenio_oauth2server.authorize"))
            assert next_data["client_id"] == ["confidential"]
            assert next_data["state"] == ["mystate"]

            # Rejecting still works
            response = client.post(consent_url, data={"confirm": "no"})
            next_url, response_data = parse_redirect(response.location)
            assert next_url == redirect_uri
            assert response_data["error"] == ["access_denied"]

            reauth_user_via_session(client)
            response = client.post(consent_url, data={"confirm": "yes"})
            assert response.status_code == 302
            next_url, response_data = parse_redirect(response.location)
            assert next_url == redirect_uri
            assert response_data["code"]
