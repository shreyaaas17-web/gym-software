import json
from unittest.mock import Mock, patch

from firebase_admin import messaging

from app.services.fcm_service import FCMService


def test_fcm_uses_string_data_and_batches_at_500_tokens():
    service = object.__new__(FCMService)
    service.enabled = True
    tokens = [f"token-{index}" for index in range(1101)]
    responses = []
    for count in (500, 500, 101):
        response = Mock()
        response.success_count = count
        response.responses = [Mock(success=True, exception=None) for _ in range(count)]
        responses.append(response)

    with patch(
        "app.services.fcm_service.messaging.send_each_for_multicast",
        side_effect=responses,
    ) as send:
        result = service._send_fcm(
            tokens,
            "Title",
            "Body",
            data={
                "text": "unchanged",
                "object": {"count": 7},
                "items": [1, "two"],
                "enabled": True,
                "missing": None,
                "count": 7,
            },
        )

    assert result["success"] == 1101
    assert result["failed"] == 0
    assert len(result["results"]) == 1101
    assert [len(call.args[0].tokens) for call in send.call_args_list] == [500, 500, 101]
    assert all(
        isinstance(value, str)
        for call in send.call_args_list
        for value in call.args[0].data.values()
    )
    assert send.call_args_list[0].args[0].data == {
        "text": "unchanged",
        "object": json.dumps({"count": 7}),
        "items": json.dumps([1, "two"]),
        "enabled": "true",
        "count": "7",
    }


def test_fcm_keeps_successes_when_a_later_batch_raises():
    service = object.__new__(FCMService)
    service.enabled = True
    tokens = [f"token-{index}" for index in range(501)]
    first_response = Mock()
    first_response.success_count = 500
    first_response.responses = [Mock(success=True, exception=None) for _ in range(500)]

    with patch(
        "app.services.fcm_service.messaging.send_each_for_multicast",
        side_effect=[first_response, RuntimeError("batch unavailable")],
    ) as send:
        result = service._send_fcm(tokens, "Title", "Body")

    assert [len(call.args[0].tokens) for call in send.call_args_list] == [500, 1]
    assert result["success"] == 500
    assert result["failed"] == 1
    assert len(result["results"]) == 501
    assert all(item["success"] for item in result["results"][:500])
    assert result["results"][-1] == {
        "token": "token-500",
        "success": False,
        "error": "batch unavailable",
        "invalid_token": False,
    }


def test_fcm_skips_empty_tokens():
    service = object.__new__(FCMService)
    service.enabled = True

    with patch("app.services.fcm_service.messaging.send_each_for_multicast") as send:
        result = service._send_fcm(["", None], "Title", "Body")

    assert result["success"] == 0
    assert result["failed"] == 2
    assert len(result["results"]) == 2
    send.assert_not_called()


def test_fcm_marks_unregistered_tokens_as_invalid():
    service = object.__new__(FCMService)
    service.enabled = True
    response = Mock()
    response.success_count = 0
    response.responses = [
        Mock(success=False, exception=messaging.UnregisteredError("token expired"))
    ]

    with patch(
        "app.services.fcm_service.messaging.send_each_for_multicast",
        return_value=response,
    ):
        result = service._send_fcm(["expired-token"], "Title", "Body")

    assert result["results"] == [
        {
            "token": "expired-token",
            "success": False,
            "error": "token expired",
            "invalid_token": True,
        }
    ]
