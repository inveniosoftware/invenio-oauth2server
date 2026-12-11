# SPDX-FileCopyrightText: 2015-2026 CERN.
# SPDX-FileCopyrightText: 2023-2024 Graz University of Technology.
# SPDX-License-Identifier: MIT

"""OAuth2Server models test cases."""

from datetime import datetime, timedelta, timezone

import pytest
from invenio_accounts.models import User
from invenio_db import db

from invenio_oauth2server.errors import ScopeDoesNotExists
from invenio_oauth2server.models import Client, Token
from invenio_oauth2server.proxies import current_oauth2server


def test_empty_redirect_uri_and_scope(models_fixture):
    app = models_fixture
    with app.app_context():
        client = Client(
            client_id="dev2",
            client_secret="dev2",
            name="dev2",
            description="",
            is_confidential=False,
            user=app.test_user(),
            _redirect_uris="",
            _default_scopes="",
        )
        with db.session.begin_nested():
            db.session.add(client)

        assert client.default_redirect_uri is None
        assert client.redirect_uris == []
        assert client.default_scopes == []

        client.default_scopes = [
            "test:scope1",
            "test:scope2",
            "test:scope2",
        ]

        assert set(client.default_scopes) == set(["test:scope1", "test:scope2"])
        with pytest.raises(ScopeDoesNotExists):
            client.default_scopes = ["invalid"]

        with db.session.begin_nested():
            db.session.delete(client)


def test_token_scopes(models_fixture):
    app = models_fixture
    with app.app_context():
        client = Client(
            client_id="dev2",
            client_secret="dev2",
            name="dev2",
            description="",
            is_confidential=False,
            user=app.test_user(),
            _redirect_uris="",
            _default_scopes="",
        )
        token = Token(
            client=client,
            user=app.test_user(),
            token_type="bearer",
            access_token="dev_access",
            refresh_token="dev_refresh",
            expires=None,
            is_personal=False,
            is_internal=False,
            _scopes="",
        )
        token.scopes = ["test:scope1", "test:scope2", "test:scope2"]
        with db.session.begin_nested():
            db.session.add(client)
            db.session.add(token)

        assert set(token.scopes) == set(["test:scope1", "test:scope2"])
        with pytest.raises(ScopeDoesNotExists):
            token.scopes = ["invalid"]
        assert token.get_visible_scopes() == ["test:scope1"]

        with db.session.begin_nested():
            db.session.delete(client)


def test_client_validation_scopes_internal(models_fixture):
    """ONly internal clients can request internal scopes."""
    app = models_fixture
    with app.app_context():
        client = Client(
            client_id="dev2",
            client_secret="dev2",
            name="dev2",
            description="",
            is_confidential=False,
            user=app.test_user(),
            _redirect_uris="",
            _default_scopes="",
        )

        assert client.validate_scopes(["test:scope1"])
        assert not client.validate_scopes(["test:scope2"])
        assert not client.validate_scopes(["test:scope2", "test:scope1"])
        assert not client.validate_scopes(["invalid"])

        client.is_internal = True
        assert client.validate_scopes(["test:scope2", "test:scope1"])
        assert not client.validate_scopes(["invalid"])


def test_registering_invalid_scope(models_fixture):
    app = models_fixture
    with app.app_context():
        with pytest.raises(TypeError):
            current_oauth2server.register_scope("test:scope")


def test_deletion_of_consumer_resource_owner(models_fixture):
    """Test deleting of connected user."""
    app = models_fixture
    with app.app_context():
        # delete consumer
        with db.session.begin_nested():
            db.session.delete(db.session.get(User, app.consumer_id))

            # assert that t2 deleted
            assert (
                db.session.query(
                    Token.query.filter(Token.id == app.u1c1u2t2_id).exists()
                ).scalar()
                is False
            )
            # still exist resource_owner and client_1 and token_1
            assert (
                db.session.query(
                    User.query.filter(User.id == app.resource_owner_id).exists()
                ).scalar()
                is True
            )

            assert (
                db.session.query(
                    Client.query.filter(Client.client_id == app.u1c1_id).exists()
                ).scalar()
                is True
            )

            assert (
                db.session.query(
                    Token.query.filter(Token.id == app.u1c1u1t1_id).exists()
                ).scalar()
                is True
            )

            # delete resource_owner
            db.session.delete(db.session.get(User, app.resource_owner_id))

            # still resource_owner and client_1 and token_1 deleted
            assert (
                db.session.query(
                    Client.query.filter(Client.client_id == app.u1c1_id).exists()
                ).scalar()
                is False
            )

            assert (
                db.session.query(
                    Token.query.filter(Token.id == app.u1c1u1t1_id).exists()
                ).scalar()
                is False
            )


def test_deletion_of_resource_owner_consumer(models_fixture):
    """Test deleting of connected user."""
    app = models_fixture

    with app.app_context():
        with db.session.begin_nested():
            db.session.delete(db.session.get(User, app.resource_owner_id))

        # assert that c1, t1, t2 deleted
        assert (
            db.session.query(
                Client.query.filter(Client.client_id == app.u1c1_id).exists()
            ).scalar()
            is False
        )

        assert (
            db.session.query(
                Token.query.filter(Token.id == app.u1c1u1t1_id).exists()
            ).scalar()
            is False
        )

        assert (
            db.session.query(
                Token.query.filter(Token.id == app.u1c1u2t2_id).exists()
            ).scalar()
            is False
        )

        # still exist consumer
        assert (
            db.session.query(
                User.query.filter(User.id == app.consumer_id).exists()
            ).scalar()
            is True
        )

        # delete consumer
        db.session.delete(db.session.get(User, app.consumer_id))


def test_deletion_of_client1(models_fixture):
    """Test deleting of connected user."""
    app = models_fixture

    # delete client_1
    with app.app_context():
        with db.session.begin_nested():
            db.session.delete(db.session.get(Client, app.u1c1_id))

            # assert that token_1, token_2 deleted
            assert (
                db.session.query(
                    Token.query.filter(Token.id == app.u1c1u1t1_id).exists()
                ).scalar()
                is False
            )

            assert (
                db.session.query(
                    Token.query.filter(Token.id == app.u1c1u2t2_id).exists()
                ).scalar()
                is False
            )

            # still exist resource_owner, consumer
            assert (
                db.session.query(
                    User.query.filter(User.id == app.resource_owner_id).exists()
                ).scalar()
                is True
            )

            assert (
                db.session.query(
                    User.query.filter(User.id == app.consumer_id).exists()
                ).scalar()
                is True
            )

            # delete consumer
            db.session.delete(db.session.get(User, app.consumer_id))


def test_deletion_of_token1(models_fixture):
    """Test deleting of connected user."""
    app = models_fixture

    # delete token_1
    with app.app_context():
        with db.session.begin_nested():
            db.session.delete(db.session.get(Token, app.u1c1u1t1_id))

        # still exist resource_owner, consumer, client_1, token_2
        assert (
            db.session.query(
                User.query.filter(User.id == app.resource_owner_id).exists()
            ).scalar()
            is True
        )

        assert (
            db.session.query(
                User.query.filter(User.id == app.consumer_id).exists()
            ).scalar()
            is True
        )

        assert (
            db.session.query(
                Client.query.filter(Client.client_id == app.u1c1_id).exists()
            ).scalar()
            is True
        )

        assert (
            db.session.query(
                Token.query.filter(Token.id == app.u1c1u2t2_id).exists()
            ).scalar()
            is True
        )

        # delete consumer
        db.session.delete(db.session.get(User, app.consumer_id))


def test_deletion_of_token2(models_fixture):
    """Test deleting of connected user."""
    app = models_fixture

    # delete token_2
    with app.app_context():
        with db.session.begin_nested():
            db.session.delete(db.session.get(Token, app.u1c1u2t2_id))

        # still exist resource_owner, consumer, client_1, token_1
        assert (
            db.session.query(
                User.query.filter(User.id == app.resource_owner_id).exists()
            ).scalar()
            is True
        )

        assert (
            db.session.query(
                User.query.filter(User.id == app.consumer_id).exists()
            ).scalar()
            is True
        )

        assert (
            db.session.query(
                Client.query.filter(Client.client_id == app.u1c1_id).exists()
            ).scalar()
            is True
        )

        assert (
            db.session.query(
                Token.query.filter(Token.id == app.u1c1u1t1_id).exists()
            ).scalar()
            is True
        )

        # delete consumer
        db.session.delete(db.session.get(User, app.consumer_id))


def test_create_personal_token_expires(models_fixture):
    """Test that personal tokens accept an expiry date."""
    app = models_fixture
    with app.app_context():
        # By default, personal tokens do not expire
        token = Token.create_personal("no-expiry", app.resource_owner_id)
        db.session.commit()
        assert token.expires is None
        assert not token.is_expired

        expires = datetime.now(timezone.utc) + timedelta(days=30)
        token = Token.create_personal(
            "with-expiry", app.resource_owner_id, expires=expires
        )
        db.session.commit()
        assert db.session.get(Token, token.id).expires == expires
        assert not token.is_expired

        token.expires = datetime.now(timezone.utc) - timedelta(days=1)
        db.session.commit()
        assert token.is_expired
