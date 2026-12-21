from datetime import timedelta
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy import event
from sqlalchemy.exc import UnboundExecutionError
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
import pytest

from app.core.database import Base
from app.core.time import utc_now
from app.models.auth import Session as AuthSession
from app.models.notifications import (
    DeviceToken,
    Notification,
    NotificationOutbox,
    NotificationPreference,
    NotificationRecipient,
)
from app.models.users import User
from app.services.fcm_service import fcm_service
from app.workers.notification_outbox import (
    BASE_BACKOFF_SECONDS,
    LOCK_LEASE,
    MAX_ATTEMPTS,
    _renew_owned_delivery,
    claim_pending_deliveries,
    process_pending_deliveries,
)


class TestNotificationOutbox:
    def setup_method(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(
            self.engine,
            tables=[
                User.__table__,
                AuthSession.__table__,
                Notification.__table__,
                NotificationRecipient.__table__,
                DeviceToken.__table__,
                NotificationOutbox.__table__,
                NotificationPreference.__table__,
            ],
        )
        self.session_factory = sessionmaker(bind=self.engine, autoflush=False)
        self.db = self.session_factory()
        self.user = User(
            user_id="outbox-user",
            full_name="Outbox User",
            email="outbox@example.test",
            password_hash="unused",
            role="gym_user",
            status="active",
        )
        self.db.add(self.user)
        self.db.flush()
        self.token = DeviceToken(
            user_id=self.user.user_id,
            fcm_token="fcm-token",
            is_active=True,
        )
        self.db.add(self.token)
        self.db.commit()
        self.worker_enabled = fcm_service.enabled
        fcm_service.enabled = True

    def teardown_method(self):
        fcm_service.enabled = self.worker_enabled
        self.db.close()
        self.engine.dispose()

    def enqueue(self):
        return fcm_service.send(
            db=self.db,
            user_ids=[self.user.user_id],
            title="Title",
            body="Body",
            data={"source": "test"},
            send_push=True,
        )[0]

    def test_notification_and_push_delivery_are_enqueued_without_sending(self):
        with patch.object(fcm_service, "_send_fcm") as send:
            notification_id = self.enqueue()

        notification = self.db.get(Notification, notification_id)
        recipient = self.db.query(NotificationRecipient).filter_by(
            notification_id=notification_id
        ).one()
        outbox = self.db.query(NotificationOutbox).filter_by(
            recipient_id=recipient.recipient_id
        ).one()

        assert notification.title == "Title"
        assert recipient.data == {"source": "test"}
        assert outbox.channel == "push"
        assert outbox.device_token_id == self.token.token_id
        assert outbox.status == "pending"
        send.assert_not_called()

    def test_push_preference_skips_outbox_but_keeps_in_app_notification(self):
        preference = NotificationPreference(
            user_id=self.user.user_id,
            push_enabled=False,
            email_enabled=True,
        )
        self.db.add(preference)
        self.db.commit()

        notification_id = self.enqueue()

        recipient = self.db.query(NotificationRecipient).filter_by(
            notification_id=notification_id
        ).one()
        assert self.db.query(NotificationOutbox).filter_by(
            recipient_id=recipient.recipient_id
        ).count() == 0
        assert recipient.user_id == self.user.user_id

    def test_broadcast_loads_preferences_in_one_query_and_defaults_missing_rows_on(self):
        users = [
            User(
                user_id=f"broadcast-user-{index}",
                full_name=f"Broadcast User {index}",
                email=f"broadcast-{index}@example.test",
                password_hash="unused",
                role="gym_user",
                status="active",
            )
            for index in range(2)
        ]
        self.db.add_all(users)
        self.db.flush()
        tokens = [
            DeviceToken(user_id=user.user_id, fcm_token=f"broadcast-token-{index}")
            for index, user in enumerate(users)
        ]
        self.db.add_all(tokens)
        self.db.add(
            NotificationPreference(
                user_id=users[0].user_id,
                push_enabled=False,
                email_enabled=True,
            )
        )
        self.db.commit()
        preference_queries = []

        def count_preference_query(_connection, _cursor, statement, _parameters, _context, _many):
            if "FROM notification_preferences" in statement:
                preference_queries.append(statement)

        event.listen(self.engine, "before_cursor_execute", count_preference_query)
        try:
            notification_id = fcm_service.send(
                db=self.db,
                user_ids=[self.user.user_id, *(user.user_id for user in users)],
                title="Broadcast",
                body="Body",
                send_push=True,
            )[0]
        finally:
            event.remove(self.engine, "before_cursor_execute", count_preference_query)

        recipients = self.db.query(NotificationRecipient).filter_by(
            notification_id=notification_id
        ).all()
        deliveries = self.db.query(NotificationOutbox).join(
            NotificationRecipient
        ).filter(NotificationRecipient.notification_id == notification_id).all()
        assert len(recipients) == 3
        assert len(deliveries) == 2
        assert len(preference_queries) == 1

    def test_worker_sends_claimed_row_and_sets_delivery_time_on_success(self):
        notification_id = self.enqueue()
        with patch.object(
            fcm_service,
            "_send_fcm",
            return_value={
                "success": 1,
                "failed": 0,
                "results": [{"token": "fcm-token", "success": True, "error": None}],
            },
        ) as send:
            result = process_pending_deliveries(self.db)

        outbox = self.db.query(NotificationOutbox).one()
        recipient = self.db.query(NotificationRecipient).filter_by(
            notification_id=notification_id
        ).one()
        assert result == {"claimed": 1, "delivered": 1, "failed": 0, "deferred": 0}
        assert outbox.status == "delivered"
        assert outbox.delivered_at is not None
        assert recipient.delivered_at is not None
        send.assert_called_once()

        self.db.expire_all()
        with patch.object(fcm_service, "_send_fcm") as send_again:
            result_again = process_pending_deliveries(self.db)
        assert result_again == {"claimed": 0, "delivered": 0, "failed": 0, "deferred": 0}
        send_again.assert_not_called()

    def test_sqlite_claim_excludes_other_worker_and_recovers_expired_claim(self):
        self.enqueue()
        claimed = claim_pending_deliveries(self.db, worker_id="worker-one")
        assert len(claimed) == 1
        assert claimed[0].status == "processing"
        assert claim_pending_deliveries(self.db, worker_id="worker-two") == []

        claimed[0].locked_at = utc_now() - LOCK_LEASE - timedelta(seconds=1)
        self.db.commit()
        recovered = claim_pending_deliveries(self.db, worker_id="worker-two")
        assert len(recovered) == 1
        assert recovered[0].delivery_id == claimed[0].delivery_id
        assert recovered[0].worker_id == "worker-two"

    def test_claim_requires_a_bound_database_session(self):
        unbound_session = Session()
        try:
            with pytest.raises(UnboundExecutionError):
                claim_pending_deliveries(unbound_session)
        finally:
            unbound_session.close()

    def test_transient_failure_sets_exponential_backoff_then_fails_at_limit(self):
        self.enqueue()
        delivery = self.db.query(NotificationOutbox).one()
        with patch.object(
            fcm_service,
            "_send_fcm",
            return_value={
                "success": 0,
                "failed": 1,
                "results": [{"token": "fcm-token", "success": False, "error": "temporary"}],
            },
        ):
            result = process_pending_deliveries(self.db, limit=1)
        self.db.refresh(delivery)
        assert result["failed"] == 1
        assert delivery.status == "pending"
        assert delivery.attempt_count == 1
        assert delivery.last_error == "temporary"
        assert delivery.available_at >= utc_now() + timedelta(seconds=BASE_BACKOFF_SECONDS - 2)

        delivery.available_at = utc_now() - timedelta(seconds=1)
        delivery.attempt_count = MAX_ATTEMPTS - 1
        self.db.commit()
        with patch.object(
            fcm_service,
            "_send_fcm",
            return_value={
                "success": 0,
                "failed": 1,
                "results": [{"token": "fcm-token", "success": False, "error": "still failing"}],
            },
        ):
            process_pending_deliveries(self.db, limit=1)
        self.db.refresh(delivery)
        assert delivery.status == "failed"
        assert delivery.attempt_count == MAX_ATTEMPTS
        assert delivery.last_error == "still failing"
        assert delivery.delivered_at is None

    def test_invalid_fcm_token_is_deactivated_and_delivery_fails(self):
        self.enqueue()
        delivery = self.db.query(NotificationOutbox).one()
        with patch.object(
            fcm_service,
            "_send_fcm",
            return_value={
                "success": 0,
                "failed": 1,
                "results": [
                    {
                        "token": self.token.fcm_token,
                        "success": False,
                        "error": "unregistered",
                        "invalid_token": True,
                    }
                ],
            },
        ):
            process_pending_deliveries(self.db, limit=1)
        self.db.refresh(delivery)
        self.db.refresh(self.token)
        assert delivery.status == "failed"
        assert delivery.attempt_count == 1
        assert delivery.last_error == "unregistered"
        assert not self.token.is_active

    def test_disabled_push_does_not_consume_attempt(self):
        self.enqueue()
        delivery = self.db.query(NotificationOutbox).one()
        fcm_service.enabled = False
        with patch.object(fcm_service, "_send_fcm") as send:
            result = process_pending_deliveries(self.db, limit=1)
        self.db.refresh(delivery)
        assert result["deferred"] == 1
        assert delivery.status == "pending"
        assert delivery.attempt_count == 0
        assert delivery.delivered_at is None
        send.assert_not_called()

    def test_worker_cancels_already_queued_push_when_preference_is_disabled(self):
        self.enqueue()
        delivery = self.db.query(NotificationOutbox).one()
        self.db.add(
            NotificationPreference(
                user_id=self.user.user_id,
                push_enabled=False,
                email_enabled=True,
            )
        )
        self.db.commit()

        with patch.object(fcm_service, "_send_fcm") as send:
            result = process_pending_deliveries(self.db, limit=1)

        self.db.refresh(delivery)
        assert result["claimed"] == 1
        assert delivery.status == "cancelled"
        assert delivery.attempt_count == 0
        assert delivery.delivered_at is None
        assert delivery.last_error == "Push notifications are disabled by the user."
        send.assert_not_called()

    def test_worker_uses_preference_changed_after_claim_and_never_resends_cancelled_row(self):
        self.enqueue()
        delivery = self.db.query(NotificationOutbox).one()
        renew = _renew_owned_delivery

        def disable_after_claim(db, claimed_delivery):
            renewed = renew(db, claimed_delivery)
            db.add(
                NotificationPreference(
                    user_id=self.user.user_id,
                    push_enabled=False,
                    email_enabled=True,
                )
            )
            db.commit()
            return renewed

        with (
            patch(
                "app.workers.notification_outbox._renew_owned_delivery",
                side_effect=disable_after_claim,
            ),
            patch.object(fcm_service, "_send_fcm") as send,
        ):
            result = process_pending_deliveries(self.db, limit=1)

        self.db.refresh(delivery)
        assert result["claimed"] == 1
        assert delivery.status == "cancelled"
        send.assert_not_called()

        preference = self.db.get(NotificationPreference, self.user.user_id)
        preference.push_enabled = True
        self.db.commit()
        with patch.object(fcm_service, "_send_fcm") as send_after_reenable:
            later_result = process_pending_deliveries(self.db, limit=1)

        assert later_result == {"claimed": 0, "delivered": 0, "failed": 0, "deferred": 0}
        assert delivery.status == "cancelled"
        send_after_reenable.assert_not_called()

    def test_push_disabled_during_send_does_not_consume_attempt(self):
        self.enqueue()
        delivery = self.db.query(NotificationOutbox).one()
        with patch.object(
            fcm_service,
            "_send_fcm",
            return_value={
                "success": 0,
                "failed": 1,
                "results": [
                    {"token": "fcm-token", "success": False, "error": "push_disabled"}
                ],
            },
        ):
            result = process_pending_deliveries(self.db, limit=1)
        self.db.refresh(delivery)
        assert result["deferred"] == 1
        assert delivery.status == "pending"
        assert delivery.attempt_count == 0
        assert delivery.delivered_at is None

    def test_missing_or_inactive_token_fails_without_sending(self):
        self.enqueue()
        delivery = self.db.query(NotificationOutbox).one()
        self.token.is_active = False
        self.db.commit()
        with patch.object(fcm_service, "_send_fcm") as send:
            process_pending_deliveries(self.db, limit=1)
        self.db.refresh(delivery)
        assert delivery.status == "failed"
        assert delivery.attempt_count == 0
        assert delivery.delivered_at is None
        send.assert_not_called()

    def test_each_delivery_is_committed_before_the_next_send(self):
        self.enqueue()
        self.token2 = DeviceToken(
            user_id=self.user.user_id,
            fcm_token="fcm-token-two",
            is_active=True,
        )
        self.db.add(self.token2)
        self.db.commit()
        # Add an outbox row for the second token to the same recipient.
        recipient = self.db.query(NotificationRecipient).one()
        self.db.add(
            NotificationOutbox(
                recipient_id=recipient.recipient_id,
                channel="push",
                device_token_id=self.token2.token_id,
            )
        )
        self.db.commit()
        responses = []

        def send_one(**kwargs):
            if responses:
                assert commit.call_count > responses[-1]
            responses.append(commit.call_count)
            return {
                "success": 1,
                "failed": 0,
                "results": [{"token": kwargs["tokens"][0], "success": True, "error": None}],
            }

        with (
            patch.object(self.db, "commit", wraps=self.db.commit) as commit,
            patch.object(fcm_service, "_send_fcm", side_effect=send_one),
        ):
            result = process_pending_deliveries(self.db, limit=2)
        assert result["delivered"] == 2
        assert len(responses) == 2

    def test_worker_does_not_send_delivery_after_losing_ownership(self):
        self.enqueue()

        def lose_ownership(db, delivery):
            previous_worker_id = delivery.worker_id
            db.query(NotificationOutbox).filter_by(
                delivery_id=delivery.delivery_id
            ).update(
                {"worker_id": "replacement-worker"},
                synchronize_session=False,
            )
            db.commit()
            set_committed_value(delivery, "worker_id", previous_worker_id)
            return _renew_owned_delivery(db, delivery)

        with (
            patch(
                "app.workers.notification_outbox._renew_owned_delivery",
                side_effect=lose_ownership,
            ),
            patch.object(fcm_service, "_send_fcm") as send,
        ):
            process_pending_deliveries(self.db, limit=1)
        send.assert_not_called()
        delivery = self.db.query(NotificationOutbox).one()
        assert delivery.worker_id == "replacement-worker"

    def test_missing_device_token_fails_immediately(self):
        self.enqueue()
        delivery = self.db.query(NotificationOutbox).one()
        delivery.device_token_id = None
        self.db.commit()
        with patch.object(fcm_service, "_send_fcm") as send:
            process_pending_deliveries(self.db, limit=1)
        self.db.refresh(delivery)
        assert delivery.status == "failed"
        assert delivery.attempt_count == 0
        assert delivery.last_error == "Device token is missing or inactive."
        send.assert_not_called()
