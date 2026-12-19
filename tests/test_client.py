import json
import unittest

from carissa_analytics import AnalyticsError, Client


class Fake:
    def __init__(self, status=200, body='{"status":200,"response":{"accepted":1}}'):
        self.status, self.body, self.calls = status, body, []

    def __call__(self, method, url, headers, data, timeout):
        self.calls.append({"method": method, "url": url, "headers": headers, "body": data})
        return self.status, self.body


def client(fake, **kwargs):
    return Client("ack_id", "acs_secret", host="https://api.test/", transport=fake, **kwargs)


class ClientTest(unittest.TestCase):
    def test_track_sends_the_event_with_the_credentials_as_headers(self):
        fake = Fake()
        self.assertTrue(client(fake).track("signup", {"plan": "pro", "key": "ignored", "n": 3}, user_id="u_1"))
        call = fake.calls[0]
        self.assertEqual((call["method"], call["url"]), ("POST", "https://api.test/api/v1/public/analytics/events"))
        self.assertEqual(call["headers"]["X-Client-Id"], "ack_id")
        self.assertEqual(call["headers"]["X-Client-Secret"], "acs_secret")
        self.assertEqual(json.loads(call["body"]), {"plan": "pro", "n": 3, "key": "signup", "user_id": "u_1"})

    def test_no_user_id_means_an_event_without_a_session(self):
        fake = Fake()
        client(fake).track("cron_ran")
        self.assertEqual(json.loads(fake.calls[0]["body"]), {"key": "cron_ran"})

    def test_track_many_accepts_both_shapes(self):
        fake = Fake()
        c = client(fake)
        self.assertTrue(c.track_many([{"key": "a", "fields": {"x": 1}, "user_id": "u"}, {"key": "b", "y": 2}]))
        self.assertEqual(fake.calls[0]["url"], "https://api.test/api/v1/public/analytics/events/batch")
        self.assertEqual(json.loads(fake.calls[0]["body"]), {"events": [{"x": 1, "key": "a", "user_id": "u"}, {"y": 2, "key": "b"}]})
        self.assertTrue(c.track_many([]))
        self.assertEqual(len(fake.calls), 1)
        self.assertFalse(c.track_many([{"key": "x"}] * 101))
        self.assertIn("At most 100", c.last_error)

    def test_a_failure_returns_false_and_says_why(self):
        c = client(Fake(402, '{"status":402,"errors":{"error":"analytics_no_credits"}}'))
        self.assertFalse(c.track("e"))
        self.assertIn("402", c.last_error)
        self.assertIn("analytics_no_credits", c.last_error)

    def test_raise_errors_mode_raises_with_the_status_and_code(self):
        c = client(Fake(402, '{"errors":{"error":"analytics_no_credits"}}'), raise_errors=True)
        with self.assertRaises(AnalyticsError) as caught:
            c.track("e")
        self.assertEqual((caught.exception.status, caught.exception.code), (402, "analytics_no_credits"))

    def test_missing_credentials_never_call_the_api(self):
        import os

        for name in ("CARISSA_ANALYTICS_CLIENT_ID", "CARISSA_ANALYTICS_CLIENT_SECRET"):
            os.environ.pop(name, None)
        fake = Fake()
        c = Client(transport=fake)
        self.assertFalse(c.track("e"))
        self.assertEqual(fake.calls, [])
        self.assertIn("credentials", c.last_error)

    def test_an_unreachable_api_does_not_break_the_caller(self):
        def down(*args):
            raise TimeoutError("timeout")

        c = Client("i", "s", transport=down)
        self.assertFalse(c.track("e"))
        self.assertIn("timeout", c.last_error)

    def test_values_that_json_cannot_encode_are_stringified(self):
        import datetime

        fake = Fake()
        self.assertTrue(client(fake).track("e", {"when": datetime.date(2026, 12, 18)}))
        self.assertEqual(json.loads(fake.calls[0]["body"])["when"], "2026-12-18")

    def test_check_reads_the_balance(self):
        fake = Fake(200, '{"status":200,"response":{"organization_id":1,"events_left":5}}')
        self.assertEqual(client(fake).check(), {"organization_id": 1, "events_left": 5})
        self.assertEqual((fake.calls[0]["method"], fake.calls[0]["url"]), ("GET", "https://api.test/api/v1/public/analytics"))
        self.assertIsNone(client(Fake(401, "{}")).check())


if __name__ == "__main__":
    unittest.main()
